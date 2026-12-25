"""_peer_watchdog.py - Execution profiles, liveness watchdog, and stdout/history helpers (ADR-0063..0067)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ._peer_failover_signals import format_liveness_state, is_refusal_stop
from ._peer_profiles import (
    _VERDICT_ALIASES,
    AUDIT_BASE_SYSTEM_PROMPT,
    BOUNDED_TOOL_BUDGET_PROMPT,
    CODE_REVIEW_SYSTEM_PROMPT,
    DEFAULT_FALLBACK_AUDITOR_MODEL,
    DEFAULT_GROK_SPEC,
    DEFAULT_PRIMARY_AUDITOR_MODEL,
    NO_TOOLS_DISALLOW_LIST,
    PROFILE_SPECS,
    READ_ONLY_DISALLOW_LIST,
    SYNTHESIS_FALLBACK_PROMPT,
    TIER_DEFAULT_MODELS,
    VERDICT_LATTICE_RANK,
    VERDICT_RESERVE_TURNS,
    AgentIdentity,
    CostMode,
    EffortType,
    ModelTier,
    PeerExecutionProfile,
    RequestType,
    VerdictType,
    adapt_system_prompt_for_no_tools,
    inject_turn_budget_guidance,
)
from ._peer_progress import (  # noqa: F401
    PeerProgressTracker,
    is_peer_shutdown_requested,
    wait_peer_shutdown,
)
from ._peer_progress import (
    _parse_event_timestamp as _parse_event_timestamp,
)
from ._peer_progress import (
    _terminate_proc_tree as _terminate_proc_tree,
)

__all__ = [
    "AUDIT_BASE_SYSTEM_PROMPT",
    "AgentIdentity",
    "BOUNDED_TOOL_BUDGET_PROMPT",
    "CODE_REVIEW_SYSTEM_PROMPT",
    "CostMode",
    "DEFAULT_FALLBACK_AUDITOR_MODEL",
    "DEFAULT_GROK_SPEC",
    "DEFAULT_PRIMARY_AUDITOR_MODEL",
    "EffortType",
    "ModelTier",
    "NO_TOOLS_DISALLOW_LIST",
    "PROFILE_SPECS",
    "PeerExecutionProfile",
    "READ_ONLY_DISALLOW_LIST",
    "RequestType",
    "SYNTHESIS_FALLBACK_PROMPT",
    "TIER_DEFAULT_MODELS",
    "VERDICT_LATTICE_RANK",
    "VERDICT_RESERVE_TURNS",
    "VerdictType",
    "_VERDICT_ALIASES",
    "_build_synthesis_opts",
    "_fallback_phase_prompt_from_envelope",
    "_is_preamble_only_chat_tail",
    "_parse_event_timestamp",
    "_poll_grok_process_with_watchdog",
    "_recover_verdict_from_chat_history",
    "_resolve_grok_profile_options",
    "_resolve_phase_system_prompt",
    "_resolve_profile_tool_policy",
    "_resolve_target_models",
    "_should_abort_liveness_state",
    "_terminate_proc_tree",
    "_unwrap_and_recover_stdout",
    "_unwrap_grok_json_stdout",
    "inject_turn_budget_guidance",
    "inspect_session_liveness",
    "is_max_turns_exhausted",
    "prepare_effective_prompt_file",
    "write_synthesis_prompt_file",
]


def _unwrap_grok_json_stdout(stdout_text: str) -> tuple[str, str | None, bool]:
    """Unwraps `--output-format json` stdout from Grok CLI and checks `stopReason == 'end_turn'`.

    Args:
        stdout_text: Raw stdout captured from Grok CLI.

    Returns:
        Tuple of (extracted_markdown_text, session_id_from_json, is_aborted_json).
    """
    stripped = stdout_text.strip()
    if not stripped.startswith("{"):
        return stdout_text, None, False
    try:
        payload = json.loads(stripped)
    except Exception:
        return stdout_text, None, False
    if not isinstance(payload, dict) or ("text" not in payload and "stopReason" not in payload):
        return stdout_text, None, False
    stop_reason = payload.get("stopReason")
    sid = str(payload["sessionId"]) if isinstance(payload.get("sessionId"), str) else None
    if stop_reason is not None and stop_reason != "end_turn":
        return "", sid, True
    return str(payload.get("text") or ""), sid, False


def _unwrap_and_recover_stdout(
    stdout_text: str,
    session_id: str | None,
    parse_fn: Callable[[str], Any],
    diag_out: dict[str, Any] | None = None,
) -> tuple[str, str | None]:
    """Unwrap JSON stdout and fall back to chat_history.jsonl recovery when needed."""
    text, json_sid, is_aborted = _unwrap_grok_json_stdout(stdout_text)
    eff_sid = session_id or json_sid
    if diag_out is not None and eff_sid:
        diag_out["session_id"] = eff_sid
    if not is_aborted and eff_sid and (not text.strip() or parse_fn(text) is None):
        text = _recover_verdict_from_chat_history(eff_sid, parse_fn) or text
    return text, eff_sid


def inspect_session_liveness(
    session_id: str,
    session_root: Path | None = None,
    min_timestamp: float | None = None,
    *,
    events_path: Path | None = None,
) -> tuple[str | None, float | None]:
    """Inspects the latest event in ~/.grok/sessions/**/<session_id>/events.jsonl."""
    if not session_id:
        return None, None
    candidates: list[Path] = []
    if events_path is not None and events_path.is_file():
        candidates = [events_path]
    else:
        env_root = os.getenv("CCBA_PEER_SESSION_ROOT", "").strip()
        root = session_root or (
            Path(env_root) if env_root else (Path.home() / ".grok" / "sessions")
        )
        if not root.exists():
            return None, None
        try:
            candidates = [p for p in root.rglob(f"{session_id}/events.jsonl") if p.is_file()]
        except Exception:
            return None, None
    try:
        for p in candidates:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            for raw in reversed(lines):
                cleaned = raw.strip(" \t\r\n\x00")
                if not cleaned:
                    continue
                try:
                    evt = json.loads(cleaned)
                except Exception:
                    continue
                if not isinstance(evt, dict):
                    continue
                ts = _parse_event_timestamp(evt.get("ts"), p.stat().st_mtime)
                if min_timestamp is not None and ts < min_timestamp:
                    return None, None
                return format_liveness_state(evt), max(0.0, time.time() - ts)
    except Exception:
        pass
    return None, None


def _is_preamble_only_chat_tail(chat_file: Path) -> bool:
    """Checks if chat_history.jsonl exists and the latest assistant turn lacks a verdict block."""
    if not chat_file.is_file():
        return False
    try:
        lines = chat_file.read_text(encoding="utf-8", errors="replace").splitlines()[-20:]
    except OSError:
        return False
    for raw in reversed(lines):
        if '"assistant"' in raw:
            return "verdict:" not in raw.lower()
        if '"user"' in raw:
            break
    return False


def is_max_turns_exhausted(
    session_id: str,
    session_root: Path | None = None,
) -> bool:
    """Checks if a Grok session's latest turn needs synthesis due to max_turns_reached or preamble-only stop."""
    if not session_id:
        return False
    root = session_root or (Path.home() / ".grok" / "sessions")
    if not root.exists():
        return False
    try:
        for p in root.rglob(f"{session_id}/events.jsonl"):
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8", errors="replace")
            for raw in reversed(text.splitlines()):
                cleaned = raw.strip(" \t\r\n\x00")
                if not cleaned:
                    continue
                try:
                    evt = json.loads(cleaned)
                except Exception:
                    continue
                if isinstance(evt, dict) and evt.get("type") == "turn_ended":
                    if "max_turns_reached" in cleaned:
                        return True
                    if evt.get("outcome") != "completed":
                        return False
                    if is_refusal_stop(session_id, session_root=root):
                        return False
                    return _is_preamble_only_chat_tail(p.parent / "chat_history.jsonl")
            if "max_turns_reached" in text:
                return True
    except Exception:
        pass
    return False


def _build_synthesis_opts(opts: dict[str, Any], eff_sid: str) -> dict[str, Any]:
    """Constructs KV-cache-preserving in-place synthesis options after max_turns exploration."""
    return {
        **opts,
        "max_turns": 2,
        "timeout": max(float(opts.get("timeout") or 180.0), 180.0),
        "resume_session_id": eff_sid,
        "fork_session": False,
        "is_synthesis_turn": True,
    }


def write_synthesis_prompt_file(prompt_path: Path, request_id: str | None = None) -> Path:
    """Writes a temporary user-turn synthesis prompt file preserving Turn 1 KV-cache prefix."""
    req_id = request_id
    if not req_id and prompt_path.exists():
        raw = prompt_path.read_text(encoding="utf-8", errors="replace")
        for line in raw.splitlines()[:30]:
            if line.strip().startswith("request_id:"):
                req_id = line.split(":", 1)[1].strip().strip("'\"")
                break
    req_clause = f"\nTarget request_id: {req_id}\n" if req_id else "\n"
    fd, tmp_name = tempfile.mkstemp(prefix="grok_synth_", suffix=".md")
    tmp_path = Path(tmp_name)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"{SYNTHESIS_FALLBACK_PROMPT}{req_clause}")
    return tmp_path


def prepare_effective_prompt_file(
    prompt_path: Path, opts: dict[str, Any], *, is_local: bool = False
) -> tuple[Path, Path | None]:
    """Build ephemeral synthesis or turn-budget prompt file without mutating prompt_path."""
    if opts.get("is_synthesis_turn"):
        tmp = write_synthesis_prompt_file(prompt_path)
        return tmp, tmp
    max_turns = opts.get("max_turns")
    if (
        bool(opts.get("tools"))
        and bool(opts.get("system_prompt"))
        and not isinstance(max_turns, bool)
        and isinstance(max_turns, int)
        and max_turns >= 3
        and prompt_path.exists()
    ):
        raw = prompt_path.read_text(encoding="utf-8", errors="replace")
        from ._peer_prompt_context import render_prompt_with_context_and_budget

        rendered = render_prompt_with_context_and_budget(raw, prompt_path, opts, is_local=is_local)
        if rendered != raw:
            fd, tmp_name = tempfile.mkstemp(prefix="grok_budget_", suffix=".md")
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(rendered)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise
            return tmp_path, tmp_path
    return prompt_path, None


def _recover_verdict_from_chat_history(
    session_id: str,
    parse_fn: Callable[[str], Any],
    session_root: Path | None = None,
) -> str:
    """Recovers assistant markdown containing a valid verdict from chat_history.jsonl.

    Args:
        session_id: UUID of the Grok session to inspect.
        parse_fn: Callable (`parse_verdict_from_md`) used to validate candidate content.
        session_root: Optional override root directory for sessions.

    Returns:
        Recovered markdown string if found, or empty string.
    """
    root = session_root or (Path.home() / ".grok" / "sessions")
    max_bytes = 2 * 1024 * 1024
    try:
        for p in root.glob(f"**/{session_id}/chat_history.jsonl"):
            if not p.exists():
                continue
            file_size = p.stat().st_size
            with p.open("r", encoding="utf-8", errors="replace") as f:
                if file_size > max_bytes:
                    f.seek(file_size - max_bytes)
                    f.readline()
                lines = f.readlines()
            for line in reversed(lines):
                cleaned = line.strip(" \t\r\n\x00")
                if not cleaned:
                    continue
                try:
                    d = json.loads(cleaned)
                except Exception:
                    continue
                if not isinstance(d, dict):
                    continue
                if d.get("type") == "user":
                    break
                cand = d.get("content") if d.get("type") == "assistant" else None
                if isinstance(cand, str) and cand and parse_fn(cand) is not None:
                    return cand
    except Exception:
        pass
    return ""


ACCOUNT_FORBIDDEN_ABORT_AGE_SECONDS = 3.0
STUCK_QUOTA_RETRY_AGE_SECONDS = 15.0
_STREAM_STATES = ("phase_changed:streaming_text", "phase_changed:streaming_reasoning")


def _should_abort_liveness_state(
    last_state: str,
    age_s: float,
    session_id: str | None,
    *,
    session_root: Path | None = None,
) -> bool:
    """Return True when events.jsonl or updates.jsonl signals an unrecoverable stall/quota retry."""
    if last_state in ("turn_ended:error", "turn_ended:cancelled"):
        return True
    if last_state == "mcp_init_completed:" and age_s > 90.0:
        return True
    if session_id and last_state == "phase_changed:waiting_for_model":
        if age_s >= ACCOUNT_FORBIDDEN_ABORT_AGE_SECONDS:
            from ._peer_failover import has_account_forbidden_retry
            from ._peer_failover_signals import has_terminal_quota_retry

            if has_account_forbidden_retry(session_id, session_root=session_root):
                return True
            if age_s >= STUCK_QUOTA_RETRY_AGE_SECONDS:
                return has_terminal_quota_retry(session_id, session_root=session_root)
    return False


def _read_finished_proc_stdout(proc: subprocess.Popen[Any], temp_out: Any) -> str:
    """Read stdout from temp_out or fallback communicate() after process completion."""
    temp_out.seek(0)
    stdout_text = temp_out.read()
    if not stdout_text and hasattr(proc, "communicate"):
        comm_out, _ = proc.communicate()
        stdout_text = comm_out or ""
    return str(stdout_text or "")


def _poll_grok_process_with_watchdog(
    proc: subprocess.Popen[Any],
    temp_out: Any,
    output_file: Path,
    start_time: float,
    timeout: float,
    session_id: str | None,
    has_valid_output_fn: Callable[[Path], str | None],
    *,
    candidate_model: str = "unknown",
) -> tuple[str, bool]:
    """Polls Grok CLI subprocess with liveness-aware grace window, progress, and stall fail-fast."""
    deadline, grace_granted = start_time + timeout, False
    tracker = PeerProgressTracker(session_id, candidate_model, start_time)
    while True:
        if is_peer_shutdown_requested():
            _terminate_proc_tree(proc, grace_timeout=0.5)
            return "", False
        if proc.poll() is not None:
            return _read_finished_proc_stdout(proc, temp_out), True
        if output_file.exists() and output_file.stat().st_mtime >= start_time:
            if valid_content := has_valid_output_fn(output_file):
                _terminate_proc_tree(proc)
                return valid_content, True
        ev_path = tracker.resolve_events_path()
        last_state, age_s = inspect_session_liveness(
            session_id or "", min_timestamp=start_time, events_path=ev_path
        )
        tracker.poll(last_state, age_s)
        if last_state and age_s is not None:
            if _should_abort_liveness_state(last_state, age_s, session_id):
                _terminate_proc_tree(proc)
                return "", False
            if last_state.startswith("turn_ended:") and (age_s > 5.0 or time.time() >= deadline):
                temp_out.seek(0)
                stdout_text = temp_out.read()
                _terminate_proc_tree(proc)
                return str(stdout_text or ""), True
        if time.time() >= deadline:
            if (
                not grace_granted
                and last_state in _STREAM_STATES
                and age_s is not None
                and age_s < 5.0
            ):
                deadline, grace_granted = deadline + 45.0, True
            else:
                _terminate_proc_tree(proc)
                return "", False
        wait_peer_shutdown(1.0)


def _resolve_target_models(
    model: str | None,
    tier: ModelTier | str | None,
    spec: dict[str, Any],
) -> list[str]:
    """Resolves ordered list of candidate Grok models (primary + fallback chain)."""
    if model:
        return [model]
    if tier and str(tier) in TIER_DEFAULT_MODELS:
        return [TIER_DEFAULT_MODELS[str(tier)]]
    if os.getenv("CCBA_GROK_MODEL"):
        return [os.environ["CCBA_GROK_MODEL"]]
    targets = [spec["model"]]
    for fb in spec.get("fallback_models") or ():
        if fb and fb not in targets:
            targets.append(fb)
    fallback = spec.get("fallback_model")
    if fallback and fallback not in targets:
        targets.append(fallback)
    return targets


def _fallback_phase_prompt_from_envelope(env: Any, prompt_path: Path | None) -> str:
    """Selects AUDIT_BASE vs CODE_REVIEW prompt from envelope metadata when lineage is missing."""
    from ._peer_telemetry import _has_plan_phase_token  # noqa: PLC0415

    if env is None:
        return AUDIT_BASE_SYSTEM_PROMPT
    req_type = str(getattr(env, "request_type", "") or "").strip().lower()
    if req_type not in ("review", "verify", "audit", "implement"):
        return AUDIT_BASE_SYSTEM_PROMPT
    is_plan = _has_plan_phase_token(
        str(getattr(env, "request_id", "") or ""),
        str(getattr(env, "output_path", "") or ""),
        prompt_path.name if prompt_path is not None else "",
    )
    return AUDIT_BASE_SYSTEM_PROMPT if is_plan else CODE_REVIEW_SYSTEM_PROMPT


def _build_prior_session_index(envelope: Any, prompt_path: Path) -> dict[str, tuple[Any, Any, str]]:
    """Collects prior session verdicts in prompt_path.parent once per dispatch."""
    from ._peer_telemetry import _collect_prior_verdict_sessions, _parse_iso_ts  # noqa: PLC0415

    p_iso = _parse_iso_ts(getattr(envelope, "timestamp", None)) if envelope else None
    p_mtime = prompt_path.stat().st_mtime if prompt_path.is_file() else time.time()
    out_name = Path(str(getattr(envelope, "output_path", "") or "")).name
    prompts_by_req, verdicts = _collect_prior_verdict_sessions(
        prompt_path.parent, str(getattr(envelope, "request_id", "") or ""), out_name, p_iso, p_mtime
    )
    return {sid: (prompts_by_req.get(v.request_id), v, v_name) for _, _, v_name, v, sid in verdicts}


def _resolve_phase_system_prompt(
    eff_resume: str | None,
    envelope: Any,
    prompt_path: Path | None,
    *,
    default_prompt: str = AUDIT_BASE_SYSTEM_PROMPT,
    fallback_on_missing_lineage: bool = True,
) -> str:
    """Resolves AUDIT_BASE vs CODE_REVIEW system prompt via prior session lineage (COND-01/06/07/08)."""
    top_env = envelope
    if eff_resume and prompt_path is not None:
        from ._peer_telemetry import _CODE_AUDIT_PROFILES, _is_prior_plan_session  # noqa: PLC0415

        by_sid = _build_prior_session_index(envelope, prompt_path)
        cur_sid: str | None = str(eff_resume).strip()
        visited: set[str] = set()
        while cur_sid and cur_sid not in visited and cur_sid in by_sid:
            visited.add(cur_sid)
            p_env, p_verdict, p_vname = by_sid[cur_sid]
            p_prof = getattr(p_env, "profile", None) if p_env is not None else None
            if p_prof in _CODE_AUDIT_PROFILES:
                return CODE_REVIEW_SYSTEM_PROMPT
            next_sid = getattr(p_env, "resume_session_id", None) if p_env is not None else None
            if p_prof == "signoff_diff":
                top_env = p_env or top_env
                if next_sid:
                    cur_sid = str(next_sid).strip()
                    continue
                break
            if _is_prior_plan_session(p_env, p_verdict, p_vname):
                return AUDIT_BASE_SYSTEM_PROMPT
            top_env = p_env or top_env
            cur_sid = str(next_sid).strip() if next_sid else None
    if not fallback_on_missing_lineage:
        return default_prompt
    return _fallback_phase_prompt_from_envelope(
        top_env, prompt_path if top_env is envelope else None
    )


def _resolve_profile_tool_policy(
    spec: dict[str, Any],
    no_tools: bool,
    eff_resume: str | None,
    *,
    lineage_prompt: str | None = None,
    is_signoff: bool = False,
) -> tuple[Any, Any, Any, Any]:
    """Resolves tool allow/deny lists and system prompt for a profile invocation."""
    tools, disallowed, deny = spec.get("tools"), spec.get("disallowed_tools"), spec.get("deny")
    sys_prompt = spec.get("system_prompt")
    if no_tools:
        eff_sys = sys_prompt if eff_resume else adapt_system_prompt_for_no_tools(sys_prompt)
        return None, list(NO_TOOLS_DISALLOW_LIST), ["*"], eff_sys
    if eff_resume and tools is None and deny == ["*"]:
        return (
            ["read_file", "grep", "list_dir"],
            list(READ_ONLY_DISALLOW_LIST),
            ["Bash", "Write", "Edit", "WebFetch"],
            lineage_prompt or AUDIT_BASE_SYSTEM_PROMPT,
        )
    if is_signoff and sys_prompt == AUDIT_BASE_SYSTEM_PROMPT and lineage_prompt:
        sys_prompt = lineage_prompt
    return tools, disallowed, deny, sys_prompt


def _resolve_lineage_prompt_for_profile(
    spec: dict[str, Any],
    effective_profile: str | None,
    eff_resume: str | None,
    envelope: Any,
    prompt_path: Path | None,
    no_tools: bool,
) -> tuple[bool, str | None]:
    """Computes lineage-aware system prompt override once for signoff_diff or resumed no-tools."""
    is_signoff = effective_profile == "signoff_diff" or spec is PROFILE_SPECS.get("signoff_diff")
    if is_signoff:
        return True, _resolve_phase_system_prompt(
            eff_resume, envelope, prompt_path, fallback_on_missing_lineage=True
        )
    if eff_resume and not no_tools and spec.get("tools") is None and spec.get("deny") == ["*"]:
        return False, _resolve_phase_system_prompt(
            eff_resume, envelope, prompt_path, fallback_on_missing_lineage=False
        )
    return False, None


def _resolve_turns_and_fork(
    spec: dict[str, Any],
    envelope: Any,
    max_turns: int | None,
    fork_session: bool | None,
    no_tools: bool,
) -> tuple[Any, bool]:
    """Resolves effective max_turns and fork_session with envelope/no-tools defaults."""
    env_turns = envelope.max_turns if envelope is not None else None
    eff_turns = (
        max_turns
        if max_turns is not None
        else (env_turns if env_turns is not None else spec.get("max_turns"))
    )
    if no_tools and max_turns is None and (eff_turns is None or eff_turns > 3):
        eff_turns = 3
    env_fork = envelope.fork_session if envelope is not None else None
    eff_fork = (
        fork_session
        if fork_session is not None
        else (env_fork if env_fork is not None else bool(spec.get("fork_session", False)))
    )
    return eff_turns, bool(eff_fork)


def _resolve_grok_profile_options(
    spec: dict[str, Any],
    envelope: Any,
    max_turns: int | None,
    timeout: float | None,
    no_tools: bool,
    resume_session_id: str | None,
    fork_session: bool | None,
    prompt_path: Path | None = None,
    *,
    effective_profile: str | None = None,
) -> dict[str, Any]:
    """Resolves effective CLI options from profile spec, prompt envelope, and caller overrides."""
    from ._peer_telemetry import _resolve_effective_resume_session

    eff_turns, eff_fork = _resolve_turns_and_fork(spec, envelope, max_turns, fork_session, no_tools)
    eff_resume = _resolve_effective_resume_session(
        resume_session_id, envelope, prompt_path, effective_profile=effective_profile
    )
    is_signoff, lineage_prompt = _resolve_lineage_prompt_for_profile(
        spec, effective_profile, eff_resume, envelope, prompt_path, no_tools
    )
    tools, disallowed, deny, sys_prompt = _resolve_profile_tool_policy(
        spec, no_tools, eff_resume, lineage_prompt=lineage_prompt, is_signoff=is_signoff
    )
    return {
        "max_turns": eff_turns,
        "tools": tools,
        "disallowed_tools": disallowed,
        "deny": deny,
        "reasoning_effort": spec.get("reasoning_effort"),
        "system_prompt": sys_prompt,
        "timeout": timeout if timeout is not None else spec.get("timeout", 180.0),
        "resume_session_id": eff_resume,
        "fork_session": eff_fork,
        "verbatim": bool(spec.get("verbatim", False)),
        "disable_web_search": bool(spec.get("disable_web_search", False)),
        "output_format": str(spec.get("output_format") or "plain"),
        "effective_profile": "signoff_diff" if is_signoff else effective_profile,
        "explicit_max_turns": (
            max_turns is not None or (envelope is not None and envelope.max_turns is not None)
        ),
    }
