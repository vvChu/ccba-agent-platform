"""_peer_failover.py - 4-tier peer failover, quota cooldown, and reasoning recovery helpers."""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote as _url_quote

from ._mutex import FileMutexLock
from ._peer_refusal_guard import (
    _env_float as _env_float,
    atomic_write_json,
    clear_model_refusals,
    record_model_refusal,
)

# isort: skip_file
from ._peer_failover_signals import (  # noqa: F401
    DEFAULT_ERROR_SNIPPET_MAX_CHARS as DEFAULT_ERROR_SNIPPET_MAX_CHARS,
    DEFAULT_STDERR_SNIPPET_MAX_CHARS as DEFAULT_STDERR_SNIPPET_MAX_CHARS,
    UpdatesFailureSignals as UpdatesFailureSignals,
    _GATEWAY_COOLDOWN_WAIT_RE as _GATEWAY_COOLDOWN_WAIT_RE,
    _QUOTA_PATTERNS as _QUOTA_PATTERNS,
    _SUBSCRIPTION_EXHAUSTION_RE as _SUBSCRIPTION_EXHAUSTION_RE,
    _clean_error_message as _clean_error_message,
    _extract_stdout_json_quota as _extract_stdout_json_quota,
    _extract_updates_failure_signals as _extract_updates_failure_signals,
    _extract_wasted_usage as _extract_wasted_usage,
    _is_cloud_grok_model as _is_cloud_grok_model,
    _is_quota_update as _is_quota_update,
    _read_jsonl_tail_events as _read_jsonl_tail_events,
    _safe_int as _safe_int,
    _signals_from_turn_events as _signals_from_turn_events,
    _slice_current_turn as _slice_current_turn,
    classify_dispatch_failure as classify_dispatch_failure,
    recover_session_reasoning_tokens as recover_session_reasoning_tokens,
)

DEFAULT_LOCAL_PROMPT_MAX_BYTES = 40_960
DEFAULT_LOCAL_RESUME_MAX_TOKENS = 18_000
DEFAULT_COOLDOWN_TTL_SECONDS = 1800.0
DEFAULT_MIN_DYNAMIC_COOLDOWN_TTL_SECONDS = 60.0
DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS = 14400.0
DEFAULT_GATEWAY_COOLDOWN_MAX_TTL_SECONDS = 21600.0
_LOCAL_MODEL_PREFIXES: tuple[str, ...] = tuple(  # ccba:allow-raw-model
    "qwen-local local- rag-core rag-light qwen-3. qwen3. tier-local".split()
)
_SAME_FAMILY_PREFIXES: tuple[str, ...] = ("gemini-",)  # ccba:allow-raw-model
_SAFE_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
_PREFIX_BOUNDARY_CHARS: tuple[str, ...] = ("-", ".", "_")
_SIGNOFF_TRIAGE_TAGS: tuple[str, ...] = ("ADOPT_AS_IS", "ADOPT_ADAPTED", "REBUT_WITH_EVIDENCE")
_LINE_ANCHOR_RE = re.compile(r"[\w./-]+\.\w+:\d+|#L\d+")


def is_local_model(model: str) -> bool:
    """Return True when the model slug targets a local DGX GPU model."""
    return str(model or "").strip().lower().startswith(_LOCAL_MODEL_PREFIXES)


def is_same_family_model(model: str) -> bool:
    """Return True when the model slug belongs to the same Gemini family as Antigravity."""
    return str(model or "").strip().lower().startswith(_SAME_FAMILY_PREFIXES)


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
    """Resolve cooldown TTL, handling 24h subscription exhaustion and gateway Cooldown wait."""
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
    if not base_raw and (match := _GATEWAY_COOLDOWN_WAIT_RE.search(reason or "")):
        wait_s = float(match.group(1))
        if wait_s > 0:
            fallback_cap = _env_float(
                "CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL",
                DEFAULT_GATEWAY_COOLDOWN_MAX_TTL_SECONDS,
            )
            cap = _env_float("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", fallback_cap)
            if cap <= 0:
                return base_ttl
            return min(max(DEFAULT_MIN_DYNAMIC_COOLDOWN_TTL_SECONDS, wait_s), cap)
    return base_ttl


def record_quota_cooldown(
    model: str, reason: str, now: float | None = None, *, ttl_override: float | None = None
) -> bool:
    """Persist a quota cooldown record for a model under FileMutexLock."""
    if _env_float("CCBA_PEER_COOLDOWN_TTL", DEFAULT_COOLDOWN_TTL_SECONDS) <= 0:
        return False
    eff_ttl = float(ttl_override) if ttl_override is not None else _resolve_cooldown_ttl(reason)
    path = resolve_cooldown_path()
    if path is None or eff_ttl <= 0 or not model:
        return False
    now_ts = time.time() if now is None else float(now)
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileMutexLock(path.with_name(f"{path.name}.lock"), timeout=5.0):
        active = load_active_cooldowns(now=now_ts)
        exp = now_ts + eff_ttl
        if ttl_override is not None and model in active:
            exp = max(exp, float(active[model].get("expires_at", 0.0) or 0.0))
        active[model] = {
            "reason": reason.strip()[:DEFAULT_ERROR_SNIPPET_MAX_CHARS],
            "recorded_at": now_ts,
            "expires_at": exp,
        }
        atomic_write_json(path, active)
    return True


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


def handle_candidate_failure(candidate: str, diag_out: dict[str, Any]) -> str:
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
        candidate=candidate,
        env=diag_out.get("env"),
    )
    if reason == "QUOTA_EXHAUSTED":
        record_quota_cooldown(candidate, snippet)
    elif reason == "MODEL_REFUSAL":
        record_model_refusal(candidate, cooldown_fn=record_quota_cooldown, reason=snippet)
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
    return reason


def _load_validated_envelope(
    prompt_path: Path,
    output_file: str | Path | None,
    workspace_root: Path | None = None,
) -> tuple[str, Any, Path] | None:
    """Read prompt markdown, validate YAML envelope, and resolve target output path."""
    from ._peer_sync import resolve_path_against_root
    from .peer import parse_envelope_from_md, safe_read_and_hash

    content, _ = safe_read_and_hash(prompt_path)
    envelope = parse_envelope_from_md(content or "", prompt_path=prompt_path)
    if not envelope or (not envelope.output_path and not output_file):
        sys.stderr.write(
            f"[PREFLIGHT-ENVELOPE-ERROR] Prompt '{prompt_path.name}' lacks valid YAML frontmatter (--- ... ---).\n"
        )
        return None
    target_out = (
        resolve_path_against_root(output_file, workspace_root)
        if output_file
        else (prompt_path.parent / Path(envelope.output_path).name)
    )
    return (content or ""), envelope, target_out


def _select_dispatch_candidates(
    raw_cands: list[str],
    *,
    prompt_bytes: int | None,
    explicit_model: bool,
    eff_resume: str | None,
    cwd: Path | None,
) -> list[str]:
    """Applies local size guard, logs cooldowns, filters candidates, and applies sticky affinity."""
    sized = _apply_local_size_guard(
        raw_cands,
        prompt_bytes=prompt_bytes,
        explicit_model=explicit_model,
        resume_session_id=eff_resume,
        cwd=cwd,
    )
    _emit_cooldown_logs(sized, explicit_model=explicit_model)
    cands = filter_candidates_for_dispatch(
        raw_cands,
        prompt_bytes=prompt_bytes,
        explicit_model=explicit_model,
        resume_session_id=eff_resume,
        cwd=cwd,
    )
    selected, _ = apply_session_sticky_affinity(
        cands, eff_resume, explicit_model=explicit_model, emit_log=True, cwd=cwd
    )
    return selected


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
    workspace_root: Path | None = None,
) -> tuple[Path, dict[str, Any], list[str], str] | None:
    """Validate prompt envelope and resolve target path, CLI options, and filtered candidates."""
    from .peer import DEFAULT_GROK_SPEC, PROFILE_SPECS
    from .peer import _resolve_grok_profile_options, _resolve_target_models

    if not (loaded := _load_validated_envelope(prompt_path, output_file, workspace_root)):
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
    exp, eff_resume = bool(model), opts.get("resume_session_id")
    _check_signoff_triage_tags(prompt_path, content, eff_prof, eff_resume)
    cands = _select_dispatch_candidates(
        raw_cands,
        prompt_bytes=p_bytes,
        explicit_model=exp,
        eff_resume=eff_resume,
        cwd=workspace_root,
    )
    return target_out, opts, cands, str(spec.get("model") or "")


def _resolve_session_root(session_root: Path | None = None) -> Path | None:
    """Resolve Grok session root directory, isolated under pytest unless overridden."""
    if session_root is not None:
        return session_root
    if override := os.getenv("CCBA_PEER_SESSION_ROOT", "").strip():
        return Path(override)
    return None if os.getenv("PYTEST_CURRENT_TEST") else (Path.home() / ".grok" / "sessions")


def _find_session_usage_file(root: Path, session_id: str, cwd: Path | None = None) -> Path | None:
    """Locate <session_id>/usage.json via encoded-cwd O(1) lookup first, then sorted rglob."""
    probes: list[Path] = []
    for candidate in (cwd, Path.cwd()):
        if candidate is not None and candidate not in probes:
            probes.append(candidate)
    for probe in probes:
        try:
            direct = root / _url_quote(str(probe), safe="") / session_id / "usage.json"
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


def _load_session_usage_data(
    session_id: str | None, session_root: Path | None = None, cwd: Path | None = None
) -> dict[str, Any] | None:
    """Load parsed usage.json payload for a prior Grok session, returning None if absent/invalid."""
    sid = str(session_id or "").strip()
    if not sid or not _SAFE_SESSION_ID_RE.fullmatch(sid):
        return None
    root = _resolve_session_root(session_root)
    if root is None or not root.is_dir():
        return None
    usage_path = _find_session_usage_file(root, sid, cwd=cwd)
    if usage_path is None:
        return None
    try:
        data = json.loads(usage_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def resolve_parent_session_model(
    session_id: str | None, session_root: Path | None = None, cwd: Path | None = None
) -> str | None:
    """Read primaryModelId from a parent session's usage.json, returning None if absent/invalid."""
    data = _load_session_usage_data(session_id, session_root=session_root, cwd=cwd)
    if data is None:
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


def estimate_parent_session_context_tokens(
    session_id: str | None, session_root: Path | None = None, cwd: Path | None = None
) -> int | None:
    """Estimate latest-turn context tokens from parent session usage.json (fail-open None)."""
    data = _load_session_usage_data(session_id, session_root=session_root, cwd=cwd)
    if data is None:
        return None
    turns = data.get("turns")
    src = (
        turns[-1]
        if isinstance(turns, list) and turns and isinstance(turns[-1], dict)
        else (data.get("session") if isinstance(data.get("session"), dict) else None)
    )
    if src is None:
        return None
    inp = _safe_int(src.get("inputTokens"))
    outp = _safe_int(src.get("outputTokens"))
    if inp <= 0 and outp <= 0:
        return None
    calls = max(1, _safe_int(src.get("modelCalls")))
    return (inp // calls) + outp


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
    cwd: Path | None = None,
) -> tuple[list[str], str | None]:
    """Promote cross-family Tier 1-2 parent session model to the front of candidates on resume."""
    sid = str(resume_session_id or "").strip()
    if explicit_model or not sid or len(candidates) <= 1:
        return list(candidates), None
    parent_model = resolve_parent_session_model(sid, session_root=session_root, cwd=cwd)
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
        if not _LINE_ANCHOR_RE.search(body):
            sys.stderr.write(
                f"[WARN-SIGNOFF-MISSING-LINE-ANCHOR] Prompt '{prompt_path.name}' (signoff_diff) "
                "has triage tags without file:line anchors (e.g. module.py:42 or #L42); "
                "verify call-sites on codebase.\n"
            )
            sys.stderr.flush()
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
    sandbox_blocked = False
    for idx, cand in enumerate(candidates):
        if sandbox_blocked and not _is_cloud_grok_model(cand):
            continue
        if on_candidate_start is not None:
            try:
                on_candidate_start(cand)
            except Exception:
                pass
        diag_out: dict[str, Any] = {}
        is_fb = (not explicit_model) and bool(primary_model) and (cand != primary_model)
        if dispatch_fn(cand, diag_out, is_fb):
            clear_model_refusals(cand)
            return True
        if handle_candidate_failure(cand, diag_out) == "SANDBOX_PROXY_BLOCKED":
            sandbox_blocked = True
            skipped = [c for c in candidates[idx + 1 :] if not _is_cloud_grok_model(c)]
            if skipped:
                sys.stderr.write(
                    f"[PEER-FAILOVER] Fast-aborting {len(skipped)} remaining local/gateway "
                    f"candidate(s) ({', '.join(skipped)}) due to SANDBOX_PROXY_BLOCKED.\n"
                )
                sys.stderr.flush()
    return False


def _apply_local_size_guard(
    candidates: list[str],
    *,
    prompt_bytes: int | None,
    explicit_model: bool,
    resume_session_id: str | None = None,
    session_root: Path | None = None,
    cwd: Path | None = None,
) -> list[str]:
    """Drop local models when prompt bytes or resumed parent context exceed local safety limits."""
    if not candidates or explicit_model:
        return list(candidates)
    max_bytes = int(
        _env_float("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", float(DEFAULT_LOCAL_PROMPT_MAX_BYTES))
    )
    over_prompt = prompt_bytes is not None and prompt_bytes > max_bytes
    over_resume = False
    if not over_prompt and resume_session_id:
        max_resume_tokens = int(
            _env_float("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", float(DEFAULT_LOCAL_RESUME_MAX_TOKENS))
        )
        if max_resume_tokens > 0:
            est = estimate_parent_session_context_tokens(
                resume_session_id, session_root=session_root, cwd=cwd
            )
            over_resume = est is not None and est > max_resume_tokens
    if over_prompt or over_resume:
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
    resume_session_id: str | None = None,
    session_root: Path | None = None,
    cwd: Path | None = None,
) -> list[str]:
    """Filter candidate models by prompt/resume size guards and active cooldowns."""
    sized = _apply_local_size_guard(
        candidates,
        prompt_bytes=prompt_bytes,
        explicit_model=explicit_model,
        resume_session_id=resume_session_id,
        session_root=session_root,
        cwd=cwd,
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
    tags = (" [FALLBACK]" if is_fb else "") + (
        " [SAME-FAMILY]" if is_fb and is_same_family_model(actual_model) else ""
    )
    return f" | Model: {actual_model}{tags}"
