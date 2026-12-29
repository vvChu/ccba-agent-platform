"""_peer_telemetry.py - Telemetry extraction and aggregation helpers for Grok sessions (ADR-0064 / ADR-0065)."""

from __future__ import annotations

import datetime
import json
import subprocess
import time
from pathlib import Path
from typing import Any

from ._peer_failover_signals import (  # noqa: F401
    resolve_verdict_model_flags as resolve_verdict_model_flags,
)
from ._peer_models import (
    PeerCondition,
    PeerVerdictBlock,
    PeerVerdictTelemetry,
    _sort_key_latest_exchange,
    extract_env_conversation_id,
    parse_envelope_from_md,
    parse_verdict_from_md,
    resolve_spoke_slug_from_path,
)
from ._peer_profiles import GUARDRAIL_DEFS, CostMode, is_non_reasoning_model
from ._peer_session_discovery import (  # noqa: F401
    _CODE_AUDIT_PROFILES as _CODE_AUDIT_PROFILES,
)
from ._peer_session_discovery import (
    _MAX_RESUME_AGE_SECONDS as _MAX_RESUME_AGE_SECONDS,
)
from ._peer_session_discovery import (
    _NON_PHASE_PLAN_RE as _NON_PHASE_PLAN_RE,
)
from ._peer_session_discovery import (
    _OPT_OUT_RESUME_TOKENS as _OPT_OUT_RESUME_TOKENS,
)
from ._peer_session_discovery import (
    _PLAN_AUDIT_PROFILES as _PLAN_AUDIT_PROFILES,
)
from ._peer_session_discovery import (
    _PLAN_PHASE_RE as _PLAN_PHASE_RE,
)
from ._peer_session_discovery import (
    _PREFIX_ROLE_RE as _PREFIX_ROLE_RE,
)
from ._peer_session_discovery import (
    _RESUMED_BLOAT_MAX_BYTES as _RESUMED_BLOAT_MAX_BYTES,
)
from ._peer_session_discovery import (
    _RESUMED_BLOAT_MAX_LINES as _RESUMED_BLOAT_MAX_LINES,
)
from ._peer_session_discovery import (
    _ROUND_SUFFIX_RE as _ROUND_SUFFIX_RE,
)
from ._peer_session_discovery import (
    _STAGE_PREFIX_RE as _STAGE_PREFIX_RE,
)
from ._peer_session_discovery import (
    _VERDICT_FILE_PREFIXES as _VERDICT_FILE_PREFIXES,
)
from ._peer_session_discovery import (
    _auto_discover_resume_session_id as _auto_discover_resume_session_id,
)
from ._peer_session_discovery import (
    _check_resumed_payload_bloat as _check_resumed_payload_bloat,
)
from ._peer_session_discovery import (
    _collect_prior_verdict_sessions as _collect_prior_verdict_sessions,
)
from ._peer_session_discovery import (
    _extract_clean_doc_set as _extract_clean_doc_set,
)
from ._peer_session_discovery import (
    _has_plan_phase_token as _has_plan_phase_token,
)
from ._peer_session_discovery import (
    _has_round_suffix as _has_round_suffix,
)
from ._peer_session_discovery import (
    _is_code_phase_target as _is_code_phase_target,
)
from ._peer_session_discovery import (
    _is_plan_phase_target as _is_plan_phase_target,
)
from ._peer_session_discovery import (
    _is_prior_plan_session as _is_prior_plan_session,
)
from ._peer_session_discovery import (
    _is_stale_prompt as _is_stale_prompt,
)
from ._peer_session_discovery import (
    _match_tier1_stem_session as _match_tier1_stem_session,
)
from ._peer_session_discovery import (
    _match_tier2_doc_session as _match_tier2_doc_session,
)
from ._peer_session_discovery import (
    _normalize_thread_stem as _normalize_thread_stem,
)
from ._peer_session_discovery import (
    _parse_iso_ts as _parse_iso_ts,
)
from ._peer_session_discovery import (
    _resolve_effective_resume_session as _resolve_effective_resume_session,
)

_PASS_VERDICTS: frozenset[str] = frozenset(
    {"APPROVE", "APPROVE_PLAN", "FINAL_ACCEPT", "GATE_PASS", "APPROVE_WITH_RESERVATIONS"}
)


def _is_degraded_reasoning(
    expected_effort: str | None,
    reasoning_tokens: int,
    primary_model: str = "",
) -> bool:
    """Checks whether a high/xhigh reasoning profile silently returned 0 reasoning tokens."""
    if is_non_reasoning_model(primary_model):
        return False
    return bool(expected_effort in ("high", "xhigh") and reasoning_tokens <= 0)


def _enforce_single_verdict_guardrails(
    verdict: PeerVerdictBlock,
    *,
    same_family_fallback: bool = False,
    unexpected_local_fallback: bool = False,
) -> bool:
    """Applies degraded reasoning, same-family advisory, unexpected-local, and blocking downgrades."""
    modified = False
    telemetry = verdict.telemetry
    has_degraded = bool(telemetry and getattr(telemetry, "degraded_reasoning", False))
    actual_pm = str(getattr(telemetry, "primary_model", "") or "")
    existing_ids = {c.id for c in verdict.conditions}
    active_map = (
        ("COND-DEGRADED-REASONING", has_degraded),
        ("COND-SAME-FAMILY-REVIEW", same_family_fallback),
        ("COND-UNEXPECTED-LOCAL-FALLBACK", unexpected_local_fallback),
        ("COND-NON-REASONING-FALLBACK", is_non_reasoning_model(actual_pm)),
    )
    for cid, active in active_map:
        if active and cid not in existing_ids:
            desc, blocking, src = GUARDRAIL_DEFS[cid]
            verdict.conditions.append(
                PeerCondition(
                    id=cid,
                    description=desc,
                    blocking=blocking,
                    source_profile=src,
                    source_profiles=[src],
                )
            )
            modified = True
    if verdict.verdict in _PASS_VERDICTS and (
        any(c.blocking for c in verdict.conditions) or (verdict.risk_score or 1) >= 4
    ):
        verdict.verdict = "APPROVE_WITH_CONDITIONS"
        modified = True
    return modified


def _compute_session_cost(
    s_data: dict[str, Any], primary_model: str, inp: int, outp: int, cached: int = 0
) -> tuple[float, CostMode]:
    """Computes normalized USD cost and cost mode from session usage dictionary."""
    from .telemetry import resolve_model_token_rates_detailed

    rate_in, rate_cached, rate_out = resolve_model_token_rates_detailed(primary_model)
    if "costUsdTicks" in s_data:
        cost = (
            0.0
            if (rate_in == 0.0 and rate_out == 0.0)
            else round(float(s_data["costUsdTicks"]) / 1e10, 4)
        )
        return cost, "exact"
    eff_cached = min(max(cached, 0), max(inp, 0))
    uncached_in = max(0, inp - eff_cached)
    est = round(
        (uncached_in / 1e6 * rate_in) + (eff_cached / 1e6 * rate_cached) + (outp / 1e6 * rate_out),
        4,
    )
    return est, "estimated"


_SUMMABLE_TURN_KEYS: tuple[str, ...] = (
    "inputTokens",
    "outputTokens",
    "reasoningTokens",
    "cachedReadTokens",
    "totalTokens",
    "costUsdTicks",
    "modelCalls",
)


def _merge_synthesis_turns(
    s_data: dict[str, Any],
    turns_list: Any,
    synthesize_turns: int,
    parent_data: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], int, int]:
    """Resolves turn counters, session turn_count, and last-turn reasoning tokens."""
    t_list = [t for t in turns_list if isinstance(t, dict)] if isinstance(turns_list, list) else []
    turn_count = int(s_data.get("turnCount") or (len(t_list) if t_list else 1))
    base_s_data = {k: v for k, v in s_data.items() if k != "costUsdTicks"} if t_list else s_data
    if synthesize_turns <= 1:
        if t_list:
            s_data = base_s_data | t_list[-1]
            if "primaryModelId" in t_list[-1]:
                s_data["primaryModelId"] = t_list[-1]["primaryModelId"]
        return s_data, turn_count, int(s_data.get("reasoningTokens", 0))

    last_turn = t_list[-1] if t_list else s_data
    last_rsn = int(last_turn.get("reasoningTokens", s_data.get("reasoningTokens", 0)))
    window = (
        list(t_list[-synthesize_turns:]) if len(t_list) >= 2 else (list(t_list) or [dict(s_data)])
    )
    if len(window) == 1 and isinstance(parent_data, dict):
        p_sess = dict(parent_data.get("session") or {})
        p_turns = parent_data.get("turns")
        p_last = (
            p_turns[-1]
            if isinstance(p_turns, list) and p_turns and isinstance(p_turns[-1], dict)
            else p_sess
        )
        if p_last:
            window.insert(0, p_last)
            p_tc = int(p_sess.get("turnCount") or 1)
            turn_count = max(turn_count + 1, p_tc + 1)
    merged = {**base_s_data, **(t_list[-1] if t_list else {})}
    for key in _SUMMABLE_TURN_KEYS:
        if any(key in t for t in window):
            merged[key] = sum(int(t.get(key, 0) or 0) for t in window)
    return merged, turn_count, last_rsn


def _build_telemetry_from_usage_json(
    session_id: str,
    data: dict[str, Any],
    duration_seconds: float,
    fallback_model: str,
    expected_reasoning_effort: str | None = None,
    synthesize_turns: int = 1,
    parent_data: dict[str, Any] | None = None,
) -> PeerVerdictTelemetry:
    """Constructs PeerVerdictTelemetry from parsed `grok usage <session_id>` JSON output."""
    s_data, turn_count, last_rsn = _merge_synthesis_turns(
        dict(data.get("session") or {}),
        data.get("turns"),
        synthesize_turns,
        parent_data=parent_data,
    )
    primary_model = str(s_data.get("primaryModelId") or fallback_model)
    inp, outp = int(s_data.get("inputTokens", 0)), int(s_data.get("outputTokens", 0))
    rsn, cached = int(s_data.get("reasoningTokens", 0)), int(s_data.get("cachedReadTokens", 0))
    if (
        expected_reasoning_effort in ("high", "xhigh")
        and last_rsn <= 0
        and not is_non_reasoning_model(primary_model)
    ):
        from ._peer_failover import recover_session_reasoning_tokens

        recovered = recover_session_reasoning_tokens(session_id, min_tokens=50)
        if recovered > 0:
            last_rsn, rsn = recovered, max(rsn, recovered)
    total = int(s_data.get("totalTokens", inp + outp))
    calls = int(s_data.get("modelCalls", 1))
    cost_usd, mode_typed = _compute_session_cost(s_data, primary_model, inp, outp, cached=cached)

    return PeerVerdictTelemetry(
        session_id=session_id,
        primary_model=primary_model,
        input_tokens=inp,
        output_tokens=outp,
        reasoning_tokens=rsn,
        cached_read_tokens=cached,
        total_tokens=total,
        model_calls=calls,
        turn_count=turn_count,
        cost_usd=cost_usd,
        cost_mode=mode_typed,
        duration_seconds=round(duration_seconds, 2),
        degraded_reasoning=_is_degraded_reasoning(
            expected_reasoning_effort, last_rsn, primary_model=primary_model
        ),
    )


def _build_fallback_telemetry(
    session_id: str,
    fallback_prompt_text: str | None,
    fallback_resp_text: str | None,
    duration_seconds: float,
    fallback_model: str,
    expected_reasoning_effort: str | None = None,
) -> PeerVerdictTelemetry | None:
    """Constructs heuristic fallback PeerVerdictTelemetry when `grok usage` fails."""
    try:
        from .telemetry import TokenEstimator, resolve_model_token_rates

        est_inp = TokenEstimator.estimate_text(fallback_prompt_text or "")
        est_out = TokenEstimator.estimate_text(fallback_resp_text or "")
        rate_in, rate_out = resolve_model_token_rates(fallback_model)
        est_cost = round((est_inp / 1_000_000 * rate_in) + (est_out / 1_000_000 * rate_out), 4)
        return PeerVerdictTelemetry(
            session_id=session_id,
            primary_model=fallback_model,
            input_tokens=est_inp,
            output_tokens=est_out,
            reasoning_tokens=0,
            cached_read_tokens=0,
            total_tokens=est_inp + est_out,
            model_calls=1,
            turn_count=1,
            cost_usd=est_cost,
            cost_mode="estimated",
            duration_seconds=round(duration_seconds, 2),
            degraded_reasoning=False,
        )
    except Exception:
        return None


def _fetch_usage_json(session_id: str, timeout: float) -> dict[str, Any] | None:
    """Queries `grok usage <session_id>` with up to 3 bounded attempts."""
    cmd = ["grok", "usage", session_id]
    deadline = time.time() + timeout
    for attempt in range(3):
        remaining = max(0.2, deadline - time.time())
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=remaining,
                check=False,
                stdin=subprocess.DEVNULL,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                parsed = json.loads(proc.stdout)
                if isinstance(parsed, dict):
                    return parsed
        except Exception:
            pass
        if attempt < 2 and time.time() < deadline:
            time.sleep(0.1)
    return None


def extract_grok_session_telemetry(
    session_id: str,
    timeout: float = 3.0,
    fallback_prompt_text: str | None = None,
    fallback_resp_text: str | None = None,
    duration_seconds: float = 0.0,
    fallback_model: str = "unknown",
    expected_reasoning_effort: str | None = None,
    synthesize_turns: int = 1,
    parent_session_id: str | None = None,
) -> PeerVerdictTelemetry | None:
    """Safely extracts telemetry metrics from grok usage CLI with bounded retry & fallback (ADR-0064)."""
    data = _fetch_usage_json(session_id, timeout)
    if data is not None:
        parent_data: dict[str, Any] | None = None
        turns = data.get("turns")
        if (
            synthesize_turns >= 2
            and parent_session_id
            and parent_session_id != session_id
            and (not isinstance(turns, list) or len(turns) <= 1)
        ):
            parent_data = _fetch_usage_json(parent_session_id, max(0.5, timeout / 2))
        return _build_telemetry_from_usage_json(
            session_id,
            data,
            duration_seconds,
            fallback_model,
            expected_reasoning_effort,
            synthesize_turns=synthesize_turns,
            parent_data=parent_data,
        )

    return _build_fallback_telemetry(
        session_id,
        fallback_prompt_text,
        fallback_resp_text,
        duration_seconds,
        fallback_model,
        expected_reasoning_effort,
    )


def merge_overwritten_telemetry(
    output_file: Path | None, current: PeerVerdictTelemetry | None
) -> PeerVerdictTelemetry | None:
    """Accumulates prior round telemetry when overwriting an existing verdict file on disk."""
    if current is None or output_file is None or not output_file.is_file():
        return current
    try:
        prior_verdict = parse_verdict_from_md(output_file.read_text(encoding="utf-8"))
    except OSError:
        return current
    prior = getattr(prior_verdict, "telemetry", None) if prior_verdict else None
    if not isinstance(prior, PeerVerdictTelemetry):
        return current
    if not prior.session_id or prior.session_id.lower() in ("none", "unknown"):
        return current
    if prior.session_id == current.session_id and prior.turn_count >= current.turn_count:
        return current
    new_turns = (
        current.turn_count
        if prior.session_id == current.session_id
        else (prior.turn_count + current.turn_count)
    )
    return PeerVerdictTelemetry(
        session_id=current.session_id,
        primary_model=current.primary_model,
        input_tokens=prior.input_tokens + current.input_tokens,
        output_tokens=prior.output_tokens + current.output_tokens,
        reasoning_tokens=prior.reasoning_tokens + current.reasoning_tokens,
        cached_read_tokens=prior.cached_read_tokens + current.cached_read_tokens,
        total_tokens=prior.total_tokens + current.total_tokens,
        model_calls=prior.model_calls + current.model_calls,
        turn_count=new_turns,
        cost_usd=round(prior.cost_usd + current.cost_usd, 4),
        cost_mode=(
            "exact" if prior.cost_mode == "exact" and current.cost_mode == "exact" else "estimated"
        ),
        duration_seconds=round(prior.duration_seconds + current.duration_seconds, 2),
        failover_overhead_seconds=round(
            prior.failover_overhead_seconds + current.failover_overhead_seconds, 2
        ),
        degraded_reasoning=current.degraded_reasoning,
    )


def _accumulate_verdict_telemetry(
    t: Any,
    by_model: dict[str, dict[str, Any]],
    seen_snapshots: set[tuple[str, int, int, float]] | None = None,
) -> tuple[int, float]:
    """Accumulates either PeerVerdictTelemetry or CombinedTelemetry into status.json by_model map."""
    if hasattr(t, "profile_breakdown") and isinstance(getattr(t, "profile_breakdown", None), dict):
        for item in t.profile_breakdown.values():
            m = getattr(item, "model", None) or "unknown"
            entry = by_model.setdefault(m, {"calls": 0, "tokens": 0, "cost_usd": 0.0})
            entry["calls"] += 1
            entry["tokens"] += int(getattr(item, "total_tokens", 0))
            entry["cost_usd"] = round(entry["cost_usd"] + float(getattr(item, "cost_usd", 0.0)), 4)
        return int(getattr(t, "total_tokens", 0)), float(getattr(t, "cost_usd", 0.0))

    if hasattr(t, "primary_model"):
        sid = str(getattr(t, "session_id", "") or "").strip()
        tc = int(getattr(t, "turn_count", 1) or 1)
        tot = int(getattr(t, "total_tokens", 0) or 0)
        cost = float(getattr(t, "cost_usd", 0.0) or 0.0)
        if seen_snapshots is not None and sid and sid.lower() not in ("none", "unknown"):
            snap_key = (sid, tc, tot, round(cost, 4))
            if snap_key in seen_snapshots:
                return 0, 0.0
            seen_snapshots.add(snap_key)
        m = str(getattr(t, "primary_model", "unknown"))
        entry = by_model.setdefault(m, {"calls": 0, "tokens": 0, "cost_usd": 0.0})
        entry["calls"] += 1
        entry["tokens"] += tot
        entry["cost_usd"] = round(entry["cost_usd"] + cost, 4)
        return tot, cost

    return 0, 0.0


def _build_latest_verdict(registry: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Extracts the most recent Grok verdict details from registry."""
    grok_resps = [
        item
        for item in registry.values()
        if item["role"] in ("GROK_RESPONSE", "GROK_IMPLEMENTATION") and item["verdict"]
    ]
    if not grok_resps:
        return None
    grok_resps.sort(key=_sort_key_latest_exchange, reverse=True)
    top = grok_resps[0]
    verdict = top["verdict"]
    raw_model = getattr(verdict.telemetry, "primary_model", None) if verdict.telemetry else None
    clean_model = (
        raw_model if isinstance(raw_model, str) and raw_model not in ("", "unknown") else None
    )
    return {
        "request_id": verdict.request_id,
        "verdict": verdict.verdict,
        "blocking_conditions": len([c for c in verdict.conditions if c.blocking]),
        "output_path": top["path"].name,
        "model": clean_model,
        "summary": verdict.summary,
    }


def _format_peer_auditor_name(
    latest_verdict: dict[str, Any] | None, *, active_model: str | None = None
) -> str:
    """Format dynamic peer auditor display name from active_model or latest verdict model."""
    clean_active = str(active_model or "").strip()
    if clean_active and clean_active != "unknown":
        return f"Peer Auditor & Gatekeeper ({clean_active})"
    model = latest_verdict.get("model") if isinstance(latest_verdict, dict) else None
    return f"Peer Auditor & Gatekeeper ({model})" if model else "Peer Auditor & Gatekeeper"


def _aggregate_registry_telemetry(
    registry: dict[str, dict[str, Any]],
) -> tuple[int, float, dict[str, dict[str, Any]]]:
    """Aggregates token and cost telemetry across all registry verdict entries."""
    total_tokens = 0
    total_cost_usd = 0.0
    by_model: dict[str, dict[str, Any]] = {}
    seen_snapshots: set[tuple[str, int, int, float]] = set()
    for item in registry.values():
        v = item.get("verdict")
        if v and getattr(v, "telemetry", None):
            tok_delta, cost_delta = _accumulate_verdict_telemetry(
                v.telemetry, by_model, seen_snapshots
            )
            total_tokens += tok_delta
            total_cost_usd += cost_delta
    return total_tokens, total_cost_usd, by_model


def _attach_verdict_lineage(
    verdict: PeerVerdictBlock,
    prompt_path: Path,
    prompt_content: str | None,
) -> None:
    """Populates verdict lineage in-memory from prompt envelope and runtime env without rewriting prompt."""
    content = prompt_content
    if content is None:
        try:
            content = prompt_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            content = ""
    envelope = parse_envelope_from_md(content or "", prompt_path=prompt_path)
    if envelope and envelope.request_id:
        verdict.request_id = envelope.request_id
    env_cid = extract_env_conversation_id()
    verdict.conversation_id = (
        verdict.conversation_id or (envelope.conversation_id if envelope else None) or env_cid
    )
    verdict.task_id = verdict.task_id or (envelope.task_id if envelope else None)
    verdict.spoke_name = (
        verdict.spoke_name
        or (envelope.spoke_name if envelope else None)
        or resolve_spoke_slug_from_path(prompt_path, allow_ancestor_walk=bool(env_cid))
    )
    verdict.tags = verdict.tags or ((envelope.tags or None) if envelope else None)
    verdict.timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
