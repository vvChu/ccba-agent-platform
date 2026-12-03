"""_peer_watchdog.py - Execution profiles, liveness watchdog, and stdout/history helpers (ADR-0063..0067)."""

from __future__ import annotations

import datetime
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

AgentIdentity = Literal["antigravity", "grok"]
PeerExecutionProfile = Literal[
    "audit_plan",
    "agentic_code",
    "patch_fast",
    "code_review",
    "arch_audit",
    "audit_direct",
    "deep_spec_audit",
    "signoff_diff",
]
ModelTier = Literal["local", "gateway", "cloud"]
RequestType = Literal[
    "review",
    "implement",
    "verify",
    "consult",
    "research",
    "audit",
    "incident",
    "discuss",
    "plan",
]
VerdictType = Literal[
    "APPROVE",
    "APPROVE_WITH_CONDITIONS",
    "APPROVE_WITH_RESERVATIONS",
    "APPROVE_PLAN",
    "REVISE_PLAN",
    "REJECT_PLAN",
    "REJECT",
    "FINAL_ACCEPT",
    "GATE_PASS",
    "GATE_FAIL",
    "HANDOFF",
]
EffortType = Literal["XS", "S", "M", "L", "XL"]
CostMode = Literal["exact", "estimated", "unknown"]

VERDICT_LATTICE_RANK: dict[VerdictType, int] = {
    "REJECT": 100,
    "REJECT_PLAN": 95,
    "GATE_FAIL": 90,
    "REVISE_PLAN": 80,
    "HANDOFF": 70,
    "APPROVE_WITH_CONDITIONS": 60,
    "APPROVE_WITH_RESERVATIONS": 55,
    "APPROVE_PLAN": 40,
    "FINAL_ACCEPT": 35,
    "GATE_PASS": 30,
    "APPROVE": 20,
}

DEFAULT_PRIMARY_AUDITOR_MODEL = "grok-4.7"  # ccba:allow-raw-model
DEFAULT_FALLBACK_AUDITOR_MODEL = "claude-opus-5-5-high"  # ccba:allow-raw-model

TIER_DEFAULT_MODELS: dict[str, str] = {
    "local": "qwen-local",  # ccba:allow-raw-model
    "gateway": "gemini-4-neon-xhigh",  # ccba:allow-raw-model
    "cloud": "grok-4.7",  # ccba:allow-raw-model
}

READ_ONLY_DISALLOW_LIST: list[str] = [
    "Agent",
    "run_terminal_command",
    "search_replace",
    "write_file",
    "write",
    "spawn_subagent",
    "search_tool",
    "use_tool",
    "image_gen",
    "image_edit",
    "image_to_video",
    "reference_to_video",
]
DEFAULT_GROK_SPEC: dict[str, Any] = {
    "model": DEFAULT_PRIMARY_AUDITOR_MODEL,
    "fallback_model": DEFAULT_FALLBACK_AUDITOR_MODEL,
    "max_turns": 9,
    "tools": ["read_file", "grep", "list_dir"],
    "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
    "deny": ["Bash", "Write", "Edit", "WebFetch"],
    "disable_web_search": True,
    "verbatim": True,
    "reasoning_effort": "xhigh",
    "timeout": 600.0,
}

NO_TOOLS_DISALLOW_LIST: list[str] = [
    "read_file",
    "grep",
    "list_dir",
    "glob",
    "bash",
    "run_terminal_command",
    "edit_file",
    "search_replace",
    "write_file",
    "write",
    "spawn_subagent",
    "todo_write",
    "monitor",
    "search_tool",
    "use_tool",
    "workflow",
    "enter_plan_mode",
    "exit_plan_mode",
    "ask_user_question",
    "send_feedback",
    "web_fetch",
    "image_gen",
    "image_edit",
    "image_to_video",
    "reference_to_video",
]

VERDICT_RESERVE_TURNS: int = 2

BOUNDED_TOOL_BUDGET_PROMPT: str = (
    "You have read-only tools (read_file, grep, list_dir) to inspect cross-file invariants, "
    "AST structures, and linters. Batch multiple parallel read_file/grep calls in the same turn "
    "(target 3-5 files per turn to finish exploration in 4-5 tool turns), and rely on supplied file:line anchors first. "
    "Budget your tool usage strictly: complete repository exploration "
    f"with at least {VERDICT_RESERVE_TURNS} turns remaining before max_turns (if max_turns is reached, "
    "an intentional 2-phase Explore-Then-Synthesize turn will collect your final verdict), "
    "and in your final synthesis turn (containing zero tool calls) emit your complete YAML "
    "frontmatter verdict enclosed in '---' with risk_score as an integer 1..5 and conditions "
    "items containing id, description, and blocking."
)

AUDIT_BASE_SYSTEM_PROMPT: str = (
    "You are an expert software, architecture, and specification peer auditor. "
    "In your final synthesis turn (containing zero tool calls), start your response with YAML frontmatter "
    "enclosed in '---' containing request_id, verdict "
    "(APPROVE | APPROVE_WITH_CONDITIONS | APPROVE_PLAN | REVISE_PLAN | REJECT_PLAN | REJECT | FINAL_ACCEPT | HANDOFF), "
    "risk_score (integer 1..5), conditions (list of {id, description, blocking}), and summary, "
    "followed by your structured audit findings. "
    "Double-quote YAML string values containing ': ' or backslashes. "
    "Mark a condition blocking: true ONLY for 4 real defect classes: (1) logic or data-contract error, "
    "(2) security, data-loss, or PII leak, (3) CI/linter/OS compatibility breakage, or "
    "(4) false codebase assumption; style polish, optional hardening, or out-of-scope suggestions "
    "MUST use blocking: false. "
    "Within those 4 classes, keep prose and YAML consistent: set blocking: true when another review pass is genuinely required before proceeding (e.g., missing safe rollback/cutover steps, broken AuthZ/security boundaries, or contradicting a core plan invariant); "
    "if a minor 1-3 line mechanical fix is safe to verify in PR code review without another plan pass, set blocking: false. "
    "Do not attempt to write files to disk or fabricate telemetry.session_id; "
    "the harness saves your stdout to output_path and stamps real session telemetry automatically. "
    + BOUNDED_TOOL_BUDGET_PROMPT
)

SYNTHESIS_FALLBACK_PROMPT: str = (
    "You are synthesizing the final peer audit verdict from evidence already gathered in this session. "
    "Emit zero tool calls. Start your response with YAML frontmatter enclosed in '---' containing "
    "request_id, verdict (APPROVE | APPROVE_WITH_CONDITIONS | APPROVE_PLAN | REVISE_PLAN | REJECT_PLAN | REJECT | FINAL_ACCEPT | HANDOFF), "
    "risk_score (integer 1..5), conditions (list of items with id, description, and blocking), and summary, "
    "followed by your structured findings. "
    "Double-quote YAML string values containing ': ' or backslashes. "
    "Do not attempt to write files to disk or fabricate telemetry.session_id; "
    "the harness saves your stdout to output_path and stamps real session telemetry automatically."
)

PROFILE_SPECS: dict[str, dict[str, Any]] = {
    "audit_plan": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "gemini-4-carbon-high",
            "qwen-local",
        ],  # ccba:allow-raw-model
        "max_turns": 9,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "xhigh",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 900.0,
    },
    "agentic_code": {
        "model": "claude-sonnet-5-5-high",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": ["claude-opus-5-5-high", "local-coder"],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "search_replace", "list_dir"],
        "disallowed_tools": [
            "spawn_subagent",
            "run_terminal_command",
            "image_gen",
            "image_edit",
            "image_to_video",
            "reference_to_video",
        ],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "timeout": 600.0,
    },
    "patch_fast": {
        "model": "qwen-local",  # ccba:allow-raw-model
        "fallback_model": "gemini-4-neon-xhigh",  # ccba:allow-raw-model
        "fallback_models": ["gemini-4-neon-xhigh", "claude-sonnet-5-5"],  # ccba:allow-raw-model
        "max_turns": 1,
        "tools": None,
        "disallowed_tools": list(NO_TOOLS_DISALLOW_LIST),
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": None,
        "timeout": 120.0,
        "deny": ["*"],
        "system_prompt": (
            "You are a pure JSON and markdown patch generator. "
            "You MUST start your response with YAML frontmatter enclosed in --- containing request_id, verdict: HANDOFF, and summary, "
            "followed directly by a ```json block containing the AnchorPatchPayload. "
            "DO NOT chat, DO NOT explain, DO NOT output introductory prose. "
            "Respond immediately with the required formatted blocks."
        ),
    },
    "code_review": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "gemini-4-hydrogen-xhigh",
            "local-coder",
        ],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
    "arch_audit": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "gemini-4-carbon-high",
            "qwen-local",
        ],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "xhigh",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
    "audit_direct": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "gemini-4-neon-xhigh",
            "local-coder",
        ],  # ccba:allow-raw-model
        "max_turns": 3,
        "tools": None,
        "disallowed_tools": list(NO_TOOLS_DISALLOW_LIST),
        "deny": ["*"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": (
            "You are an expert software and system architecture auditor. Start your response "
            "immediately with YAML frontmatter enclosed in '---' containing request_id, verdict "
            "(APPROVE | APPROVE_WITH_CONDITIONS | REVISE_PLAN | REJECT | HANDOFF), risk_score (integer 1..5), "
            "conditions (list of {id, description, blocking}), and summary, followed by your architectural audit findings. "
            "All tools (including local read_file, grep, list_dir, and bash) are disabled in this profile; "
            "rely strictly on the code excerpts and context supplied in the prompt and do NOT output a preamble "
            "stating that you will read files."
        ),
        "timeout": 120.0,
    },
    "deep_spec_audit": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": ["claude-opus-5-5-high", "gemini-4-carbon-high"],  # ccba:allow-raw-model
        "max_turns": 25,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "output_format": "json",
        "reasoning_effort": "xhigh",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 900.0,
    },
    "signoff_diff": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "gemini-4-carbon-high",
            "gemini-4-hydrogen-xhigh",
            "local-coder",
        ],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "fork_session": True,
        "output_format": "json",
        "reasoning_effort": "high",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
}

_VERDICT_ALIASES: dict[str, str] = {
    "CONDITIONAL_APPROVAL": "APPROVE_WITH_CONDITIONS",
    "CONDITIONAL_APPROVE": "APPROVE_WITH_CONDITIONS",
    "APPROVE_CONDITIONAL": "APPROVE_WITH_CONDITIONS",
    "APPROVED_WITH_CONDITIONS": "APPROVE_WITH_CONDITIONS",
    "APPROVED_WITH_RESERVATIONS": "APPROVE_WITH_RESERVATIONS",
    "APPROVED": "APPROVE",
    "APPROVED_PLAN": "APPROVE_PLAN",
    "IMPLEMENTATION_READY": "APPROVE",
    "PLAN_SUBMITTED": "APPROVE_PLAN",
    "REJECTED": "REJECT",
    "REJECTED_PLAN": "REJECT_PLAN",
    "REVISE": "REVISE_PLAN",
    "REVISE_IMPL": "REVISE_PLAN",
    "REVISE_CODE": "REVISE_PLAN",
    "NEEDS_REVISION": "REVISE_PLAN",
    "REQUEST_CHANGES": "REVISE_PLAN",
    "CHANGES_REQUESTED": "REVISE_PLAN",
    "CONDITIONAL": "APPROVE_WITH_CONDITIONS",
    "CONDITIONAL_PASS": "APPROVE_WITH_CONDITIONS",
    "ACCEPTED_WITH_REVISED_CONDITIONS": "APPROVE_WITH_CONDITIONS",
    "PASS": "GATE_PASS",
    "FAIL": "GATE_FAIL",
    "APPROVE_CODE": "FINAL_ACCEPT",
    "CONDITIONAL_GO": "APPROVE_WITH_CONDITIONS",
    "APPROVE_WITH_CORRECTIONS": "APPROVE_WITH_CONDITIONS",
}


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


def _terminate_proc_tree(proc: subprocess.Popen[Any]) -> None:
    """Terminates a process and its child process group safely (COND-03 / ADR-0065)."""
    pid = proc.pid
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        elif hasattr(os, "killpg") and hasattr(os, "getpgid"):
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except OSError:
                proc.terminate()
        else:
            proc.terminate()
        proc.wait(timeout=2.0)
    except Exception:
        try:
            if sys.platform != "win32" and hasattr(os, "killpg") and hasattr(os, "getpgid"):
                try:
                    os.killpg(os.getpgid(pid), signal.SIGKILL)
                except OSError:
                    proc.kill()
            else:
                proc.kill()
            proc.wait(timeout=2.0)
        except Exception:
            pass


def _parse_event_timestamp(raw_ts: Any, fallback_mtime: float) -> float:
    """Parses ISO-8601 or numeric timestamp from an events.jsonl record."""
    if isinstance(raw_ts, (int, float)):
        return float(raw_ts) if raw_ts < 1e11 else float(raw_ts) / 1000.0
    if isinstance(raw_ts, str) and raw_ts.strip():
        try:
            return datetime.datetime.fromisoformat(
                raw_ts.strip().replace("Z", "+00:00")
            ).timestamp()
        except ValueError:
            pass
    return fallback_mtime


def inspect_session_liveness(
    session_id: str,
    session_root: Path | None = None,
    min_timestamp: float | None = None,
) -> tuple[str | None, float | None]:
    """Inspects the latest event in ~/.grok/sessions/**/<session_id>/events.jsonl.

    Args:
        session_id: UUID of the active Grok session.
        session_root: Optional override root directory for sessions.
        min_timestamp: Optional lower-bound epoch timestamp for current-turn events.

    Returns:
        Tuple of (state_string 'type:phase_or_outcome', age_seconds) or (None, None).
    """
    if not session_id:
        return None, None
    env_root = os.getenv("CCBA_PEER_SESSION_ROOT", "").strip()
    root = session_root or (Path(env_root) if env_root else (Path.home() / ".grok" / "sessions"))
    if not root.exists():
        return None, None
    try:
        for p in root.rglob(f"{session_id}/events.jsonl"):
            if not p.is_file():
                continue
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
                etype = str(evt.get("type") or "")
                detail = str(evt.get("phase") or evt.get("outcome") or "")
                return f"{etype}:{detail}", max(0.0, time.time() - ts)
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
                    return evt.get("outcome") == "completed" and _is_preamble_only_chat_tail(
                        p.parent / "chat_history.jsonl"
                    )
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


STUCK_QUOTA_RETRY_AGE_SECONDS = 15.0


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
    if (
        session_id
        and last_state == "phase_changed:waiting_for_model"
        and age_s >= STUCK_QUOTA_RETRY_AGE_SECONDS
    ):
        from ._peer_failover_signals import has_terminal_quota_retry

        return has_terminal_quota_retry(session_id, session_root=session_root)
    return False


def _poll_grok_process_with_watchdog(
    proc: subprocess.Popen[Any],
    temp_out: Any,
    output_file: Path,
    start_time: float,
    timeout: float,
    session_id: str | None,
    has_valid_output_fn: Callable[[Path], str | None],
) -> tuple[str, bool]:
    """Polls Grok CLI subprocess with liveness-aware grace window and stall fail-fast."""
    deadline, grace_granted = start_time + timeout, False
    stream_states = ("phase_changed:streaming_text", "phase_changed:streaming_reasoning")
    while True:
        if proc.poll() is not None:
            temp_out.seek(0)
            stdout_text = temp_out.read()
            if not stdout_text and hasattr(proc, "communicate"):
                comm_out, _ = proc.communicate()
                stdout_text = comm_out or ""
            return stdout_text, True
        if output_file.exists() and output_file.stat().st_mtime >= start_time:
            valid_content = has_valid_output_fn(output_file)
            if valid_content:
                _terminate_proc_tree(proc)
                return valid_content, True
        last_state, age_s = inspect_session_liveness(session_id or "", min_timestamp=start_time)
        if last_state and age_s is not None:
            if _should_abort_liveness_state(last_state, age_s, session_id):
                _terminate_proc_tree(proc)
                return "", False
            if last_state.startswith("turn_ended:") and (age_s > 5.0 or time.time() >= deadline):
                temp_out.seek(0)
                stdout_text = temp_out.read()
                _terminate_proc_tree(proc)
                return stdout_text, True
        if time.time() >= deadline:
            if (
                not grace_granted
                and last_state in stream_states
                and age_s is not None
                and age_s < 5.0
            ):
                deadline, grace_granted = deadline + 45.0, True
            else:
                _terminate_proc_tree(proc)
                return "", False
        time.sleep(1.0)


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


def _resolve_profile_tool_policy(
    spec: dict[str, Any], no_tools: bool, eff_resume: str | None
) -> tuple[Any, Any, Any, Any]:
    """Resolves tool allow/deny lists and system prompt for a profile invocation."""
    tools, disallowed, deny = spec.get("tools"), spec.get("disallowed_tools"), spec.get("deny")
    sys_prompt = spec.get("system_prompt")
    if no_tools:
        return None, list(NO_TOOLS_DISALLOW_LIST), ["*"], sys_prompt
    if eff_resume and tools is None and deny == ["*"]:
        return (
            ["read_file", "grep", "list_dir"],
            list(READ_ONLY_DISALLOW_LIST),
            ["Bash", "Write", "Edit", "WebFetch"],
            AUDIT_BASE_SYSTEM_PROMPT,
        )
    return tools, disallowed, deny, sys_prompt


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

    env_turns = envelope.max_turns if envelope is not None else None
    eff_turns = (
        max_turns
        if max_turns is not None
        else (env_turns if env_turns is not None else spec.get("max_turns"))
    )
    if no_tools and max_turns is None and (eff_turns is None or eff_turns > 3):
        eff_turns = 3
    eff_resume = _resolve_effective_resume_session(
        resume_session_id, envelope, prompt_path, effective_profile=effective_profile
    )
    tools, disallowed, deny, sys_prompt = _resolve_profile_tool_policy(spec, no_tools, eff_resume)
    env_fork = envelope.fork_session if envelope is not None else None
    eff_fork = (
        fork_session
        if fork_session is not None
        else (env_fork if env_fork is not None else bool(spec.get("fork_session", False)))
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
    }
