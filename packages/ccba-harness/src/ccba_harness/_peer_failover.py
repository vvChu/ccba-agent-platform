"""_peer_failover.py - 4-tier peer failover, quota cooldown, and reasoning recovery helpers."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import quote as _url_quote

from ._mutex import FileMutexLock

DEFAULT_LOCAL_PROMPT_MAX_BYTES = 40_960
DEFAULT_COOLDOWN_TTL_SECONDS = 1800.0
DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS = 7200.0
DEFAULT_ERROR_SNIPPET_MAX_CHARS = 280
DEFAULT_STDERR_SNIPPET_MAX_CHARS = 240
_SUBSCRIPTION_EXHAUSTION_RE = re.compile(
    r"subscription:free-usage-exhausted|rolling\s+24-?hour\s+window",
    re.IGNORECASE,
)
_LOCAL_MODEL_PREFIXES: tuple[str, ...] = ("qwen-local", "local-")  # ccba:allow-raw-model
_SAME_FAMILY_PREFIXES: tuple[str, ...] = ("gemini-",)  # ccba:allow-raw-model
_SAFE_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_PREFIX_BOUNDARY_CHARS: tuple[str, ...] = ("-", ".", "_")
_SIGNOFF_TRIAGE_TAGS: tuple[str, ...] = ("ADOPT_AS_IS", "ADOPT_ADAPTED", "REBUT_WITH_EVIDENCE")
_QUOTA_PATTERNS = re.compile(
    r"subscription:free-usage-exhausted|"
    r'"stop_reason"\s*:\s*"rate_limit"|"is_rate_limited"\s*:\s*true|'
    r"\b(?:status\s+)?(?:402|429)\b|rate.?limit|usage.?limit|quota|"
    r"budget\s+exceeded|insufficient.*(?:credit|quota|balance)|billing|spending.?limit",
    re.IGNORECASE,
)


def is_local_model(model: str) -> bool:
    """Return True when the model slug targets a local DGX GPU model."""
    return str(model or "").strip().lower().startswith(_LOCAL_MODEL_PREFIXES)


def is_same_family_model(model: str) -> bool:
    """Return True when the model slug belongs to the same Gemini family as Antigravity."""
    return str(model or "").strip().lower().startswith(_SAME_FAMILY_PREFIXES)


def _env_float(name: str, default: float) -> float:
    """Read a non-negative float from an environment variable with safe fallback."""
    try:
        raw = os.getenv(name, "").strip()
        return max(0.0, float(raw)) if raw else default
    except ValueError:
        return default


def is_cooldown_ignored() -> bool:
    """Return True when CCBA_PEER_IGNORE_COOLDOWN disables cooldown filtering."""
    return os.getenv("CCBA_PEER_IGNORE_COOLDOWN", "").strip().lower() in ("1", "true", "yes", "on")


def resolve_cooldown_path() -> Path | None:
    """Resolve user-level quota cooldown file path, isolated under pytest unless overridden."""
    override = os.getenv("CCBA_PEER_COOLDOWN_FILE", "").strip()
    if override:
        return Path(override)
    return (
        None
        if os.getenv("PYTEST_CURRENT_TEST")
        else (Path.home() / ".grok" / ".ccba_quota_cooldown.json")
    )


def load_active_cooldowns(now: float | None = None) -> dict[str, dict[str, Any]]:
    """Load non-expired model quota cooldown records from disk."""
    path = resolve_cooldown_path()
    if (
        path is None
        or _env_float("CCBA_PEER_COOLDOWN_TTL", DEFAULT_COOLDOWN_TTL_SECONDS) <= 0
        or not path.is_file()
    ):
        return {}
    now_ts = time.time() if now is None else float(now)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        k: v
        for k, v in data.items()
        if isinstance(v, dict) and float(v.get("expires_at", 0.0) or 0.0) > now_ts
    }


def _resolve_cooldown_ttl(reason: str) -> float:
    """Resolve cooldown TTL, applying a longer tiered TTL for 24h subscription exhaustion."""
    base_raw = os.getenv("CCBA_PEER_COOLDOWN_TTL", "").strip()
    base_ttl = _env_float("CCBA_PEER_COOLDOWN_TTL", DEFAULT_COOLDOWN_TTL_SECONDS)
    if base_ttl <= 0:
        return 0.0
    if _SUBSCRIPTION_EXHAUSTION_RE.search(reason or ""):
        sub_raw = os.getenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", "").strip()
        if sub_raw:
            return _env_float(
                "CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL",
                DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS,
            )
        if base_raw:
            return base_ttl
        return DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS
    return base_ttl


def record_quota_cooldown(model: str, reason: str, now: float | None = None) -> None:
    """Persist a quota cooldown record for a model under FileMutexLock."""
    path, ttl = resolve_cooldown_path(), _resolve_cooldown_ttl(reason)
    if path is None or ttl <= 0 or not model:
        return
    now_ts = time.time() if now is None else float(now)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileMutexLock(path.with_name(f"{path.name}.lock"), timeout=5.0):
        active = load_active_cooldowns(now=now_ts)
        active[model] = {
            "reason": reason.strip()[:DEFAULT_ERROR_SNIPPET_MAX_CHARS],
            "recorded_at": now_ts,
            "expires_at": now_ts + ttl,
        }
        tmp = path.with_suffix(f"{path.suffix}.tmp_{os.getpid()}_{time.time_ns()}")
        try:
            tmp.write_text(json.dumps(active, indent=2, ensure_ascii=False), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise


class UpdatesFailureSignals(NamedTuple):
    """Structured failure and wasted-usage signals extracted from updates.jsonl."""

    is_quota: bool = False
    message: str = ""
    wasted_tokens: int = 0
    wasted_cost_usd: float = 0.0


def _clean_error_message(upd: dict[str, Any]) -> str:
    """Extract a clean single-line error message from a structured update or envelope dict."""
    err = upd.get("error")
    data = err.get("data") if isinstance(err, dict) else None
    candidates: list[str] = []
    if isinstance(data, dict) and data.get("message") is not None:
        candidates.append(str(data["message"]))
    elif isinstance(data, str):
        candidates.append(data)
    if upd.get("reason") is not None:
        candidates.append(str(upd["reason"]))
    if isinstance(err, dict) and err.get("message") is not None:
        candidates.append(str(err["message"]))
    elif isinstance(err, str):
        candidates.append(err)
    for raw in candidates:
        cleaned = " ".join(raw.split())
        if cleaned:
            return cleaned[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    return ""


def _read_jsonl_tail_events(
    session_id: str | None, session_root: Path | None = None, max_bytes: int = 131_072
) -> list[dict[str, Any]]:
    """Read bounded binary tail (128 KB) of updates.jsonl and parse structured update dicts."""
    root = session_root or (Path.home() / ".grok" / "sessions")
    if not session_id or not root.is_dir():
        return []
    events: list[dict[str, Any]] = []
    try:
        for p in sorted(root.rglob(f"{session_id}/updates.jsonl")):
            if not p.is_file():
                continue
            with p.open("rb") as f:
                if (sz := p.stat().st_size) > max_bytes:
                    f.seek(sz - max_bytes)
                    f.readline()
                for raw_b in f:
                    if not (line := raw_b.decode("utf-8", errors="replace").strip(" \t\r\n\x00")):
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and isinstance(params := obj.get("params"), dict):
                        upd = params.get("update")
                        if isinstance(upd, dict):
                            events.append(upd)
            break
    except OSError:
        pass
    return events


def _slice_current_turn(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Slice parsed update events to the active turn using user_* and turn_completed boundaries."""
    last_user_idx = -1
    turn_completed_indices: list[int] = []
    for idx, evt in enumerate(events):
        su = evt.get("sessionUpdate")
        if isinstance(su, str) and su.startswith("user_"):
            last_user_idx = idx
        elif su == "turn_completed":
            turn_completed_indices.append(idx)
    second_last_turn_idx = turn_completed_indices[-2] if len(turn_completed_indices) >= 2 else -1
    boundary = max(last_user_idx, second_last_turn_idx)
    return events[boundary + 1 :]


def _safe_int(value: Any) -> int:
    """Convert raw numeric usage field to int, returning 0 on bool or malformed values."""
    if isinstance(value, bool) or value is None:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _extract_wasted_usage(tc: dict[str, Any], candidate: str) -> tuple[int, float]:
    """Extract wasted tokens and USD cost from turn_completed.usage or error.data.promptUsage."""
    err = tc.get("error")
    err_data = err.get("data") if isinstance(err, dict) else None
    usage = tc.get("usage") if isinstance(tc.get("usage"), dict) else None
    if not usage or not _safe_int(usage.get("totalTokens")):
        pu = err_data.get("promptUsage") if isinstance(err_data, dict) else None
        if isinstance(pu, dict):
            usage = pu
    if not isinstance(usage, dict):
        return 0, 0.0
    inp = _safe_int(usage.get("inputTokens"))
    outp = _safe_int(usage.get("outputTokens"))
    cached = _safe_int(usage.get("cachedReadTokens"))
    total = _safe_int(usage.get("totalTokens")) or (inp + outp)
    if total <= 0:
        return 0, 0.0
    from ._peer_telemetry import _compute_session_cost

    cost, _ = _compute_session_cost(usage, candidate or "unknown", inp, outp, cached=cached)
    return total, cost


def _is_quota_update(evt: dict[str, Any], msg: str) -> bool:
    """Return True when a structured control event indicates rate-limit or quota exhaustion."""
    return (
        evt.get("stop_reason") == "rate_limit"
        or evt.get("stopReason") == "rate_limit"
        or evt.get("is_rate_limited") is True
        or bool(msg and _QUOTA_PATTERNS.search(msg))
    )


def _signals_from_turn_events(
    events: list[dict[str, Any]], *, candidate: str = ""
) -> UpdatesFailureSignals:
    """Derive failure signals from current-turn control events (ignoring tool/agent payloads)."""
    turn_completed, exhausted_retries, legacy_evts = [], [], []
    retrying_idx = -1
    for idx, evt in enumerate(events):
        su = evt.get("sessionUpdate")
        if su == "turn_completed":
            turn_completed.append(evt)
        elif su == "retry_state" and evt.get("type") == "exhausted":
            exhausted_retries.append(evt)
        elif su == "retry_state" and evt.get("type") == "retrying":
            retrying_idx = idx
        elif su is None and any(
            k in evt for k in ("stop_reason", "is_rate_limited", "error", "reason")
        ):
            legacy_evts.append(evt)
    if turn_completed:
        tc = turn_completed[-1]
        w_tok, w_cost = _extract_wasted_usage(tc, candidate)
        msg = _clean_error_message(tc)
        tc_quota = _is_quota_update(tc, msg)
        if tc_quota and not msg and exhausted_retries:
            msg = _clean_error_message(exhausted_retries[-1])
        return UpdatesFailureSignals(tc_quota, msg, w_tok, w_cost)
    if exhausted_retries:
        ex = exhausted_retries[-1]
        msg = _clean_error_message(ex)
        return UpdatesFailureSignals(_is_quota_update(ex, msg), msg, 0, 0.0)
    if retrying_idx >= 0 and retrying_idx == len(events) - 1:
        rt = events[retrying_idx]
        msg = _clean_error_message(rt)
        return UpdatesFailureSignals(_is_quota_update(rt, msg), msg, 0, 0.0)
    if legacy_evts:
        lg = legacy_evts[-1]
        msg = _clean_error_message(lg)
        return UpdatesFailureSignals(_is_quota_update(lg, msg), msg, 0, 0.0)
    return UpdatesFailureSignals()


def _extract_updates_failure_signals(
    session_id: str | None,
    session_root: Path | None = None,
    max_bytes: int = 131_072,
    *,
    candidate: str = "",
) -> UpdatesFailureSignals:
    """Extract structured current-turn failure and usage signals from updates.jsonl."""
    events = _read_jsonl_tail_events(session_id, session_root, max_bytes=max_bytes)
    if not events:
        return UpdatesFailureSignals()
    return _signals_from_turn_events(_slice_current_turn(events), candidate=candidate)


def _extract_stdout_json_quota(stdout_text: str) -> str | None:
    """Check structured JSON-profile stdout fields (stopReason / error) for quota exhaustion."""
    stripped = stdout_text.strip()
    if not stripped.startswith("{"):
        return None
    try:
        payload = json.loads(stripped)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    msg = _clean_error_message(payload)
    if (
        payload.get("stopReason") == "rate_limit"
        or payload.get("stop_reason") == "rate_limit"
        or payload.get("is_rate_limited") is True
    ):
        return msg or "rate_limit"
    if msg and _QUOTA_PATTERNS.search(msg):
        return msg
    return None


def classify_dispatch_failure(
    stderr_text: str,
    stdout_text: str,
    returncode: int | None,
    timed_out: bool,
    session_id: str | None = None,
    session_root: Path | None = None,
    *,
    signals: UpdatesFailureSignals | None = None,
) -> tuple[str, str]:
    """Classify failed Grok CLI candidate dispatch into a reason code and concise snippet."""
    eff = (
        signals
        if signals is not None
        else (
            _extract_updates_failure_signals(session_id, session_root)
            if session_id
            else UpdatesFailureSignals()
        )
    )
    if eff.is_quota:
        return "QUOTA_EXHAUSTED", (eff.message or "rate_limit")[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    if stderr_text and (match := _QUOTA_PATTERNS.search(stderr_text)):
        hit = next(
            (ln.strip() for ln in stderr_text.splitlines() if _QUOTA_PATTERNS.search(ln)),
            match.group(0),
        )
        return "QUOTA_EXHAUSTED", hit[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    if json_quota := _extract_stdout_json_quota(stdout_text):
        return "QUOTA_EXHAUSTED", json_quota[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    snippet = " ".join((stderr_text or eff.message or stdout_text or "").split())[
        :DEFAULT_ERROR_SNIPPET_MAX_CHARS
    ]
    if timed_out:
        return "TIMEOUT", snippet or "subprocess timed out"
    if returncode not in (None, 0):
        return "PROCESS_ERROR", snippet or f"exit code {returncode}"
    return "INVALID_VERDICT", snippet or "missing/invalid PeerVerdictBlock"


def sync_peer_exchange_dirs(
    directory: Path, extra_dir: Path | None = None, *, active_model: str | None = None
) -> None:
    """Run best-effort sync cycle when directory is peer_exchange or tracks status.json."""
    from .peer import run_sync_cycle

    same = extra_dir is None or extra_dir.resolve() == directory.resolve()
    for d in [directory] if same else [directory, extra_dir]:
        if d is None:
            continue
        is_pe = d.name == "peer_exchange" or (d / "status.json").exists()
        target = d if is_pe else (d.parent / "peer_exchange")
        if target.is_dir():
            try:
                if active_model is None:
                    run_sync_cycle(target, auto_grok=False)
                else:
                    run_sync_cycle(target, auto_grok=False, active_model=active_model)
            except Exception:
                pass


def populate_diag_out(
    diag_out: dict[str, Any] | None,
    temp_err: Any,
    stdout_text: str,
    proc: Any,
    start_time: float,
    timeout: float,
    ok: bool,
    session_id: str | None,
) -> None:
    """Populate failure diagnostics dict from subprocess stderr, returncode, and timeout state."""
    if diag_out is None:
        return
    temp_err.seek(0)
    diag_out.update(
        {
            "stderr": temp_err.read(),
            "stdout": stdout_text,
            "returncode": getattr(proc, "returncode", None),
            "timed_out": (not ok) and (time.time() >= start_time + timeout),
            "session_id": session_id,
        }
    )


def handle_candidate_failure(candidate: str, diag_out: dict[str, Any]) -> None:
    """Classify failed candidate, record quota cooldown if exhausted, and emit stderr diagnostic."""
    sid = diag_out.get("session_id")
    sess_root = diag_out.get("session_root")
    signals = (
        _extract_updates_failure_signals(sid, sess_root, candidate=candidate)
        if sid
        else UpdatesFailureSignals()
    )
    reason, snippet = classify_dispatch_failure(
        str(diag_out.get("stderr") or ""),
        str(diag_out.get("stdout") or ""),
        diag_out.get("returncode"),
        bool(diag_out.get("timed_out")),
        session_id=sid,
        session_root=sess_root,
        signals=signals,
    )
    if reason == "QUOTA_EXHAUSTED":
        record_quota_cooldown(candidate, snippet)
    wasted = (
        f", wasted {signals.wasted_tokens} tok / ${signals.wasted_cost_usd:.4f}"
        if signals.wasted_tokens > 0
        else ""
    )
    sys.stderr.write(
        f"[PEER-FAILOVER] {candidate} failed ({reason}{wasted}): "
        f"{snippet[:DEFAULT_STDERR_SNIPPET_MAX_CHARS]}\n"
    )
    sys.stderr.flush()


def _load_validated_envelope(
    prompt_path: Path, output_file: str | Path | None
) -> tuple[str, Any, Path] | None:
    """Read prompt markdown, validate YAML envelope, and resolve target output path."""
    from .peer import parse_envelope_from_md, safe_read_and_hash

    content, _ = safe_read_and_hash(prompt_path)
    envelope = parse_envelope_from_md(content or "", prompt_path=prompt_path)
    if not envelope or (not envelope.output_path and not output_file):
        sys.stderr.write(
            f"[PREFLIGHT-ENVELOPE-ERROR] Prompt '{prompt_path.name}' lacks valid YAML frontmatter (--- ... ---).\n"
        )
        return None
    target_out = (
        Path(output_file).resolve()
        if output_file
        else (prompt_path.parent / Path(envelope.output_path).name)
    )
    return (content or ""), envelope, target_out


def prepare_invoke_context(
    prompt_path: Path,
    model: str | None,
    profile: Any,
    tier: Any,
    max_turns: int | None,
    timeout: float | None,
    no_tools: bool,
    resume_session_id: str | None,
    fork_session: bool | None,
    output_file: str | Path | None,
) -> tuple[Path, dict[str, Any], list[str], str] | None:
    """Validate prompt envelope and resolve target path, CLI options, and filtered candidates."""
    from .peer import (
        DEFAULT_GROK_SPEC,
        PROFILE_SPECS,
        _resolve_grok_profile_options,
        _resolve_target_models,
    )

    loaded = _load_validated_envelope(prompt_path, output_file)
    if not loaded:
        return None
    content, envelope, target_out = loaded
    eff_prof = str(profile or envelope.profile or "").strip() or None
    spec = PROFILE_SPECS.get(str(eff_prof), DEFAULT_GROK_SPEC)
    opts = _resolve_grok_profile_options(
        spec,
        envelope,
        max_turns,
        timeout,
        no_tools,
        resume_session_id,
        fork_session,
        prompt_path,
        effective_profile=eff_prof,
    )
    raw_cands = _resolve_target_models(model, tier, spec)
    p_bytes = len(content.encode("utf-8")) if content else None
    exp = bool(model)
    eff_resume = opts.get("resume_session_id")
    _check_signoff_triage_tags(prompt_path, content, eff_prof, eff_resume)
    sized = _apply_local_size_guard(raw_cands, prompt_bytes=p_bytes, explicit_model=exp)
    _emit_cooldown_logs(sized, explicit_model=exp)
    cands = filter_candidates_for_dispatch(raw_cands, prompt_bytes=p_bytes, explicit_model=exp)
    cands, _ = apply_session_sticky_affinity(cands, eff_resume, explicit_model=exp, emit_log=True)
    return target_out, opts, cands, str(spec.get("model") or "")


def _resolve_session_root(session_root: Path | None = None) -> Path | None:
    """Resolve Grok session root directory, isolated under pytest unless overridden."""
    if session_root is not None:
        return session_root
    if override := os.getenv("CCBA_PEER_SESSION_ROOT", "").strip():
        return Path(override)
    return None if os.getenv("PYTEST_CURRENT_TEST") else (Path.home() / ".grok" / "sessions")


def _find_session_usage_file(root: Path, session_id: str) -> Path | None:
    """Locate <session_id>/usage.json via direct encoded-cwd lookup first, then sorted rglob."""
    try:
        direct = root / _url_quote(str(Path.cwd()), safe="") / session_id / "usage.json"
        if direct.is_file():
            return direct
    except OSError:
        pass
    try:
        for p in sorted(root.rglob(f"{session_id}/usage.json")):
            if p.is_file():
                return p
    except OSError:
        pass
    return None


def resolve_parent_session_model(
    session_id: str | None, session_root: Path | None = None
) -> str | None:
    """Read primaryModelId from a parent session's usage.json, returning None if absent/invalid."""
    sid = str(session_id or "").strip()
    if not sid or not _SAFE_SESSION_ID_RE.fullmatch(sid):
        return None
    root = _resolve_session_root(session_root)
    if root is None or not root.is_dir():
        return None
    usage_path = _find_session_usage_file(root, sid)
    if usage_path is None:
        return None
    try:
        data = json.loads(usage_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    turns = data.get("turns")
    last_turn = (
        turns[-1] if isinstance(turns, list) and turns and isinstance(turns[-1], dict) else None
    )
    sess = data.get("session") if isinstance(data.get("session"), dict) else None
    raw_model = (last_turn.get("primaryModelId") if last_turn else None) or (
        sess.get("primaryModelId") if sess else None
    )
    return str(raw_model).strip() or None if raw_model else None


def _match_sticky_candidate(parent_model: str, candidates: list[str]) -> str | None:
    """Match parent model to candidate slug using longest prefix with delimiter boundary checks."""
    pm = parent_model.strip().lower()
    matches: list[str] = []
    for cand in candidates:
        cl = cand.strip().lower()
        if not cl:
            continue
        if pm == cl or (
            pm.startswith(cl) and len(pm) > len(cl) and pm[len(cl)] in _PREFIX_BOUNDARY_CHARS
        ):
            matches.append(cand)
    return max(matches, key=lambda c: len(c.strip())) if matches else None


def apply_session_sticky_affinity(
    candidates: list[str],
    resume_session_id: str | None,
    *,
    explicit_model: bool,
    session_root: Path | None = None,
    emit_log: bool = False,
) -> tuple[list[str], str | None]:
    """Promote cross-family Tier 1-2 parent session model to the front of candidates on resume."""
    sid = str(resume_session_id or "").strip()
    if explicit_model or not sid or len(candidates) <= 1:
        return list(candidates), None
    parent_model = resolve_parent_session_model(sid, session_root=session_root)
    if not parent_model or is_same_family_model(parent_model) or is_local_model(parent_model):
        return list(candidates), None
    matched = _match_sticky_candidate(parent_model, candidates)
    if not matched or is_same_family_model(matched) or is_local_model(matched):
        return list(candidates), None
    if matched == candidates[0]:
        return list(candidates), None
    reordered = [matched, *(c for c in candidates if c != matched)]
    if emit_log:
        sys.stderr.write(f"[PEER-STICKY] Preferring {matched} for resumed session {sid[:8]}\n")
        sys.stderr.flush()
    return reordered, matched


def _check_signoff_triage_tags(
    prompt_path: Path,
    content: str,
    effective_profile: str | None,
    eff_resume: str | None,
) -> bool:
    """Advisory non-blocking keyword check for 3-way triage tags on resumed signoff_diff prompts.

    Placed in _peer_failover.py instead of _peer_telemetry.py (near 800-LOC cap) to preserve
    headroom and avoid cross-module private imports.
    """
    if effective_profile != "signoff_diff" or not eff_resume:
        return False
    from ._peer_models import extract_frontmatter

    _, body = extract_frontmatter(content)
    if any(tag in body for tag in _SIGNOFF_TRIAGE_TAGS):
        return False
    sys.stderr.write(
        f"[WARN-SIGNOFF-MISSING-TRIAGE] Prompt '{prompt_path.name}' (signoff_diff) lacks "
        "3-way triage tags ([ADOPT_AS_IS] / [ADOPT_ADAPTED] / [REBUT_WITH_EVIDENCE]); "
        "verify call-sites on code before sending.\n"
    )
    sys.stderr.flush()
    return True


def run_candidates_with_failover(
    candidates: list[str],
    primary_model: str,
    explicit_model: bool,
    dispatch_fn: Any,
    *,
    on_candidate_start: Any = None,
) -> bool:
    """Iterate candidate models, calling dispatch_fn(cand, diag_out, is_fb) until success."""
    for cand in candidates:
        if on_candidate_start is not None:
            try:
                on_candidate_start(cand)
            except Exception:
                pass
        diag_out: dict[str, Any] = {}
        is_fb = (not explicit_model) and bool(primary_model) and (cand != primary_model)
        if dispatch_fn(cand, diag_out, is_fb):
            return True
        handle_candidate_failure(cand, diag_out)
    return False


def _apply_local_size_guard(
    candidates: list[str], *, prompt_bytes: int | None, explicit_model: bool
) -> list[str]:
    """Drop local models when prompt exceeds byte budget unless all candidates are local."""
    if not candidates:
        return []
    max_bytes = int(
        _env_float("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", float(DEFAULT_LOCAL_PROMPT_MAX_BYTES))
    )
    if not explicit_model and prompt_bytes is not None and prompt_bytes > max_bytes:
        return [c for c in candidates if not is_local_model(c)] or list(candidates)
    return list(candidates)


def _emit_cooldown_logs(
    sized: list[str], *, explicit_model: bool, now: float | None = None
) -> None:
    """Emit [PEER-COOLDOWN] diagnostics to stderr for active cooldown skips or fail-open."""
    if not sized or explicit_model or is_cooldown_ignored():
        return
    now_ts = time.time() if now is None else float(now)
    cooldowns = load_active_cooldowns(now=now_ts)
    active = [(c, cooldowns[c]) for c in sized if c in cooldowns]
    if not active:
        return
    if len(active) == len(sized):
        sys.stderr.write(
            f"[PEER-COOLDOWN] All candidates in cooldown ({', '.join(sized)}); failing open.\n"
        )
        sys.stderr.flush()
        return
    for cand, rec in active:
        rem = max(0, int(float(rec.get("expires_at", 0.0) or 0.0) - now_ts))
        why = (" ".join(str(rec.get("reason") or "").split()) or "quota")[
            :DEFAULT_STDERR_SNIPPET_MAX_CHARS
        ]
        sys.stderr.write(f"[PEER-COOLDOWN] Skipping {cand} ({rem}s remaining, reason: {why})\n")
    sys.stderr.flush()


def filter_candidates_for_dispatch(
    candidates: list[str],
    *,
    prompt_bytes: int | None,
    explicit_model: bool,
    now: float | None = None,
) -> list[str]:
    """Filter candidate models by prompt byte budget (local 40KB guard) and active cooldowns."""
    sized = _apply_local_size_guard(
        candidates, prompt_bytes=prompt_bytes, explicit_model=explicit_model
    )
    if not sized or explicit_model or is_cooldown_ignored():
        return sized
    cooldowns = load_active_cooldowns(now=now)
    return [c for c in sized if c not in cooldowns] or sized


def format_summary_model_suffix(actual_model: str, spec_primary: str) -> str:
    """Format model and fallback/same-family tags for [PEER-SUMMARY] output."""
    is_fb = bool(
        actual_model != "unknown" and spec_primary and not actual_model.startswith(spec_primary)
    )
    tags = "".join(
        t
        for t, f in (
            (" [FALLBACK]", is_fb),
            (" [SAME-FAMILY]", is_fb and is_same_family_model(actual_model)),
        )
        if f
    )
    return f" | Model: {actual_model}{tags}"


def recover_session_reasoning_tokens(
    session_id: str, session_root: Path | None = None, *, min_tokens: int = 50
) -> int:
    """Recover estimated reasoning tokens from chat_history.jsonl when usage.json reports 0."""
    root = session_root or (Path.home() / ".grok" / "sessions")
    if not session_id or not root.is_dir():
        return 0
    texts: list[str] = []
    try:
        for p in root.rglob(f"{session_id}/chat_history.jsonl"):
            if not p.is_file():
                continue
            with p.open("r", encoding="utf-8", errors="replace") as f:
                if (sz := p.stat().st_size) > 2 * 1024 * 1024:
                    f.seek(sz - 2 * 1024 * 1024)
                    f.readline()
                lines = f.readlines()
            for raw in reversed(lines):
                if not (cleaned := raw.strip(" \t\r\n\x00")):
                    continue
                try:
                    d = json.loads(cleaned)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("type") == "user":
                    break
                if isinstance(d, dict) and d.get("type") == "reasoning":
                    sum_t = "\n".join(
                        str(i["text"])
                        for i in (d.get("summary") or [])
                        if isinstance(i, dict) and i.get("text")
                    )
                    joined = "\n".join(
                        s
                        for s in (sum_t, d.get("text"), d.get("content"))
                        if isinstance(s, str) and s
                    )
                    if joined:
                        texts.append(joined)
            break
    except OSError:
        return 0
    if not texts:
        return 0
    from .telemetry import TokenEstimator

    est = TokenEstimator.estimate_text("\n".join(texts))
    return est if est >= min_tokens else 0
