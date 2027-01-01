"""ccba_harness.peer - Structured Peer Exchange Protocol & Grok CLI Dispatcher (ADR-0007 / ADR-0063..0065)."""

# flake8: noqa: F401
# ruff: noqa: F401, I001
# isort: skip_file
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ._door_evidence import attach_post_review_sha256
from ._mutex import FileMutexLock

# fmt: off
from ._peer_anchor import (
    apply_anchor_patch, auto_apply_and_verify_patch, extract_anchor_payload,
    get_git_toplevel, recover_pending_anchor_transactions,
)
from ._peer_co_review import (
    orchestrate_peer_co_review, render_consensus_report_markdown, synthesize_verdicts,
)
from ._peer_failover import (
    is_local_model, is_same_family_model, populate_diag_out, prepare_invoke_context,
    run_candidates_with_failover, sync_peer_exchange_dirs,
)
from ._peer_failover_signals import (
    build_verdict_ctx, strip_internal_grok_opts,
)
from ._peer_models import (
    FRONTMATTER_PATTERN, AnchorPatchPayload, AutoApplyResult, CombinedTelemetry, FileChange,
    FilePatch, PatchReplacement, PeerCondition, PeerConsensusReport, PeerPromptEnvelope,
    PeerVerdictBlock, PeerVerdictTelemetry, ProfileTelemetryItem, _registry_timestamp,
    _sort_key_latest_exchange, build_anchor_handoff_verdict, extract_env_conversation_id,
    extract_frontmatter, parse_envelope_from_md, parse_verdict_from_md, render_prompt_header,
    render_verdict_header, resolve_spoke_slug_from_path,
)
from ._peer_dedup import execute_grok_invoke
from ._peer_progress import (
    _safe_write_stderr,
    append_live_progress_line,
    extract_cmd_model,
    is_peer_shutdown_requested,
    peer_sigterm_guard,
    track_active_grok_proc_spawn,
    warn_if_workspace_escaped,
)
from ._peer_refusal_guard import (
    apply_local_failover_turn_cap,
    atomic_write_bytes as atomic_write_bytes,
    atomic_write_text as atomic_write_text,
    safe_read_and_hash as safe_read_and_hash,
)
from ._peer_sync import (
    PENDING_QUEUE_TTL_SECONDS, classify_file_role, compute_pending_queues,
    infer_workspace_root_from_prompt, load_cache, mirror_worktree_peer_artifacts, save_cache,
    scan_peer_exchange, update_live_summary, update_status_json,
)
from ._peer_telemetry import (
    _VERDICT_FILE_PREFIXES, _aggregate_registry_telemetry, _attach_verdict_lineage,
    _build_latest_verdict, _enforce_single_verdict_guardrails, _format_peer_auditor_name,
    _is_stale_prompt, extract_grok_session_telemetry, merge_overwritten_telemetry,
    resolve_verdict_model_flags,
)
from ._peer_profiles import (
    _VERDICT_ALIASES, AUDIT_BASE_SYSTEM_PROMPT, DEFAULT_FALLBACK_AUDITOR_MODEL,
    DEFAULT_GROK_SPEC, DEFAULT_PRIMARY_AUDITOR_MODEL, NO_TOOLS_DISALLOW_LIST, PROFILE_SPECS,
    READ_ONLY_DISALLOW_LIST, TIER_DEFAULT_MODELS, VERDICT_LATTICE_RANK, AgentIdentity,
    CostMode, EffortType, ModelTier, PeerExecutionProfile, RequestType, VerdictType,
)
from ._peer_watchdog import (
    _build_synthesis_opts, _poll_grok_process_with_watchdog, _recover_verdict_from_chat_history,
    _resolve_grok_profile_options, _resolve_target_models, _terminate_proc_tree,
    _unwrap_and_recover_stdout, _unwrap_grok_json_stdout, inspect_session_liveness,
    is_max_turns_exhausted, prepare_effective_prompt_file, write_synthesis_prompt_file,
)
# fmt: on
from .verifier import resolve_preset_commands, verify_patch_execution

# fmt: off
__all__ = [
    "AUDIT_BASE_SYSTEM_PROMPT", "AgentIdentity", "AnchorPatchPayload", "AutoApplyResult",
    "CombinedTelemetry", "CostMode", "DEFAULT_FALLBACK_AUDITOR_MODEL", "DEFAULT_GROK_SPEC",
    "DEFAULT_PRIMARY_AUDITOR_MODEL", "EffortType", "FRONTMATTER_PATTERN", "FileChange",
    "FilePatch", "ModelTier", "NO_TOOLS_DISALLOW_LIST", "PROFILE_SPECS", "PatchReplacement",
    "PeerCondition", "PeerConsensusReport", "PeerExecutionProfile", "PeerPromptEnvelope",
    "PeerVerdictBlock", "PeerVerdictTelemetry", "ProfileTelemetryItem", "READ_ONLY_DISALLOW_LIST",
    "RequestType", "TIER_DEFAULT_MODELS", "VERDICT_LATTICE_RANK", "VerdictType",
    "_resolve_grok_profile_options", "_resolve_target_models", "_unwrap_grok_json_stdout",
    "apply_anchor_patch", "atomic_write_text", "auto_apply_and_verify_patch", "build_grok_cmd",
    "classify_file_role", "compute_pending_queues", "extract_anchor_payload",
    "extract_frontmatter", "extract_grok_session_telemetry", "flush_pending_peer_triggers",
    "get_git_toplevel", "inspect_session_liveness", "invoke_grok_cli", "is_max_turns_exhausted",
    "orchestrate_peer_co_review", "parse_envelope_from_md", "parse_verdict_from_md",
    "publish_peer_message", "recover_pending_anchor_transactions",
    "render_consensus_report_markdown", "render_prompt_header", "render_verdict_header",
    "run_sync_cycle", "safe_read_and_hash", "scan_peer_exchange", "synthesize_verdicts",
    "verify_patch_execution",
]
# fmt: on

_SYNC_MUTEX = threading.Lock()
_PENDING_THREADS: list[threading.Thread] = []


def _clean_completed_threads() -> None:
    """Prunes completed threads from the global pending list to prevent memory bloat."""
    global _PENDING_THREADS
    _PENDING_THREADS = [t for t in _PENDING_THREADS if t.is_alive()]


def flush_pending_peer_triggers(timeout: float = 5.0) -> None:
    """Waits for all pending asynchronous peer sync threads to finish before process exit."""
    deadline = time.time() + timeout
    for thread in list(_PENDING_THREADS):
        remaining = max(0.001, deadline - time.time())
        thread.join(timeout=remaining)
    _PENDING_THREADS.clear()


def run_sync_cycle(
    peer_exchange_dir: Path,
    auto_gate: bool = False,
    auto_grok: bool = False,
    *,
    active_model: str | None = None,
) -> list[FileChange]:
    """Executes a single serialized observation and synchronization cycle."""
    actions_to_run: list[tuple[str, Path]] = []
    changes: list[FileChange] = []

    sync_lock = peer_exchange_dir / ".sync.lock"
    with _SYNC_MUTEX, FileMutexLock(sync_lock, timeout=10.0):
        cache_file = peer_exchange_dir / ".bridge_cache.json"
        status_file = peer_exchange_dir / "status.json"
        summary_file = peer_exchange_dir / "grok_live_summary.md"
        cache = load_cache(cache_file)
        changes, new_cache, registry = scan_peer_exchange(peer_exchange_dir, cache)
        stale_dropped: list[str] = []
        pending_anti, pending_grok = compute_pending_queues(
            registry, now_ts=time.time(), stale_dropped_out=stale_dropped
        )
        update_status_json(
            status_file,
            registry,
            pending_anti,
            pending_grok,
            len(stale_dropped),
            active_model=active_model,
        )
        update_live_summary(summary_file, registry, pending_anti, pending_grok)
        if changes or new_cache != cache or not cache_file.exists():
            save_cache(cache_file, new_cache)
        for change in changes:
            if auto_grok and change.role == "PROMPT_TO_GROK":
                actions_to_run.append(("grok", change.path))
            elif auto_gate and change.role == "GROK_IMPLEMENTATION":
                actions_to_run.append(("gate", change.path))

    for action_type, path in actions_to_run:
        if action_type == "grok":
            invoke_grok_cli(path)
        elif action_type == "gate":
            from .peer_gate import run_full_gate, write_verdict_file

            result = run_full_gate(peer_exchange_dir.parent.parent)
            write_verdict_file(result, peer_exchange_dir)
    return changes


def publish_peer_message(
    envelope: PeerPromptEnvelope,
    body_text: str,
    target_path: Path,
    on_publish_hook: Callable[[Path], None] | None = None,
    auto_grok: bool = False,
) -> Path:
    """Atomically publishes a peer exchange envelope and asynchronously syncs state."""
    env_cid = extract_env_conversation_id()
    now_ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    eff_envelope = envelope.model_copy(
        update={
            "timestamp": envelope.timestamp or now_ts,
            "conversation_id": envelope.conversation_id or env_cid,
            "spoke_name": envelope.spoke_name
            or resolve_spoke_slug_from_path(target_path, allow_ancestor_walk=bool(env_cid)),
        }
    )
    atomic_write_text(target_path, render_prompt_header(eff_envelope) + body_text.lstrip())
    if on_publish_hook:
        on_publish_hook(target_path)
    _clean_completed_threads()

    def _async_sync() -> None:
        try:
            run_sync_cycle(target_path.parent, auto_grok=auto_grok)
            if auto_grok:
                run_sync_cycle(target_path.parent, auto_grok=False)
        except Exception:
            pass

    thread = threading.Thread(target=_async_sync, daemon=True)
    _PENDING_THREADS.append(thread)
    thread.start()
    return target_path


def build_grok_cmd(
    prompt_path: Path,
    model: str,
    max_turns: int | None = None,
    tools: list[str] | None = None,
    disallowed_tools: list[str] | None = None,
    reasoning_effort: str | None = None,
    output_format: str | None = "plain",
    worktree: bool = False,
    session_id: str | None = None,
    system_prompt: str | None = None,
    deny: list[str] | str | None = None,
    resume_session_id: str | None = None,
    fork_session: bool = False,
    verbatim: bool = False,
    disable_web_search: bool = False,
) -> list[str]:
    """Constructs canonical grok CLI command list for headless execution (ADR-0063 / ADR-0064)."""
    cmd = ["grok", "-m", model, "--always-approve", "--no-subagents", "--no-memory"]
    if resume_session_id:
        cmd.extend(["--resume", resume_session_id])
        if fork_session:
            cmd.append("--fork-session")
            if session_id:
                cmd.extend(["--session-id", session_id])
    elif session_id:
        cmd.extend(["--session-id", session_id])
    for flag, enabled in (("--verbatim", verbatim), ("--disable-web-search", disable_web_search)):
        if enabled:
            cmd.append(flag)
    if system_prompt:
        cmd.extend(["--system-prompt-override", system_prompt])
    if deny:
        for d in deny if isinstance(deny, (list, tuple)) else [deny]:
            cmd.extend(["--deny", str(d)])
    for flag, val in (
        ("--reasoning-effort", reasoning_effort),
        ("--max-turns", str(max_turns) if max_turns is not None else None),
        ("--tools", ",".join(tools) if tools else None),
        ("--disallowed-tools", ",".join(disallowed_tools) if disallowed_tools else None),
        ("--output-format", output_format),
    ):
        if val:
            cmd.extend([flag, val])
    if worktree:
        cmd.append("--worktree")
    cmd.extend(["--prompt-file", str(prompt_path)])
    return cmd


def _check_valid_output_file(output_file: Path) -> str | None:
    """Checks if output_file contains a valid PeerVerdictBlock or AnchorPatchPayload."""
    content, _ = safe_read_and_hash(output_file)
    if content and (parse_verdict_from_md(content) or extract_anchor_payload(content)):
        return content
    return None


def _apply_verdict_guardrails(
    verdict: PeerVerdictBlock,
    candidate_model: str,
    verdict_ctx: dict[str, Any] | None,
    same_family_fallback: bool | None,
) -> None:
    """Resolve model flags from telemetry and enforce single-verdict guardrails."""
    eff_sf, unexp_local = resolve_verdict_model_flags(
        verdict.telemetry,
        candidate_model,
        verdict_ctx=verdict_ctx,
        same_family_fallback=same_family_fallback,
    )
    _enforce_single_verdict_guardrails(
        verdict, same_family_fallback=eff_sf, unexpected_local_fallback=unexp_local
    )


def _finalize_grok_verdict_and_telemetry(
    stdout_text: str,
    prompt_path: Path,
    output_file: Path,
    duration: float,
    session_id: str | None,
    candidate_model: str,
    expected_reasoning_effort: str | None,
    synthesize_turns: int = 1,
    parent_session_id: str | None = None,
    *,
    same_family_fallback: bool | None = None,
    verdict_ctx: dict[str, Any] | None = None,
    cwd: Path | None = None,
) -> bool:
    """Validates parsed verdict or anchor patch, attaches session telemetry, and writes output_file."""
    verdict = parse_verdict_from_md(stdout_text)
    prompt_content: str | None = None
    if verdict is None:
        if extract_anchor_payload(stdout_text) is None:
            return False
        prompt_content, _ = safe_read_and_hash(prompt_path)
        verdict = build_anchor_handoff_verdict(prompt_content)

    if session_id:
        if prompt_content is None:
            prompt_content, _ = safe_read_and_hash(prompt_path)
        telemetry = extract_grok_session_telemetry(
            session_id=session_id,
            timeout=3.0,
            fallback_prompt_text=prompt_content,
            fallback_resp_text=stdout_text,
            duration_seconds=duration,
            fallback_model=candidate_model,
            expected_reasoning_effort=expected_reasoning_effort,
            synthesize_turns=synthesize_turns,
            parent_session_id=parent_session_id,
        )
        if telemetry:
            fo = round(float((verdict_ctx or {}).get("failover_overhead_seconds") or 0.0), 2)
            telemetry.failover_overhead_seconds = fo
            verdict.telemetry = merge_overwritten_telemetry(output_file, telemetry)

    _attach_verdict_lineage(verdict, prompt_path, prompt_content)
    _apply_verdict_guardrails(verdict, candidate_model, verdict_ctx, same_family_fallback)
    attach_post_review_sha256(verdict, cwd, prompt_path, prompt_content, verdict_ctx)
    _, body = extract_frontmatter(stdout_text)
    atomic_write_text(output_file, render_verdict_header(verdict) + "\n" + body.lstrip())
    return True


def _spawn_and_poll_grok(
    cmd: list[str],
    output_file: Path,
    start_time: float,
    timeout: float,
    session_id: str | None,
    *,
    diag_out: dict[str, Any] | None = None,
    cwd: Path | None = None,
) -> tuple[str, bool]:
    """Spawns grok subprocess with temp stdout/stderr and runs watchdog poll loop."""
    with (
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as temp_out,
        tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as temp_err,
    ):
        popen_kw: dict[str, Any] = {
            "stdout": temp_out,
            "stderr": temp_err,
            "stdin": subprocess.DEVNULL,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "env": {
                **os.environ,
                "GROK_BACKEND_SEARCH": "0",
                "GROK_CLAUDE_MCPS_ENABLED": "0",
                "GROK_CURSOR_MCPS_ENABLED": "0",
            },
        }
        if cwd is not None:
            popen_kw["cwd"] = str(cwd)
        if sys.platform != "win32":
            popen_kw["start_new_session"] = True
        with track_active_grok_proc_spawn(lambda: subprocess.Popen(cmd, **popen_kw)) as proc:
            if proc is None:
                return "", False
            stdout_text, ok = _poll_grok_process_with_watchdog(
                proc,
                temp_out,
                output_file,
                start_time,
                timeout,
                session_id,
                _check_valid_output_file,
                candidate_model=extract_cmd_model(cmd),
            )
            if not is_peer_shutdown_requested():
                populate_diag_out(
                    diag_out, temp_err, stdout_text, proc, start_time, timeout, ok, session_id
                )
        return stdout_text, ok


def _run_single_grok_attempt(
    cmd: list[str],
    prompt_path: Path,
    output_file: Path,
    timeout: float,
    session_id: str | None = None,
    candidate_model: str = "unknown",
    expected_reasoning_effort: str | None = None,
    prior_duration: float = 0.0,
    synthesize_turns: int = 1,
    parent_session_id: str | None = None,
    *,
    diag_out: dict[str, Any] | None = None,
    same_family_fallback: bool | None = None,
    verdict_ctx: dict[str, Any] | None = None,
    cwd: Path | None = None,
) -> bool:
    """Executes a single invocation of grok CLI and verifies output verdict (ADR-0064 / ADR-0065)."""
    start_time = time.time()
    try:
        kw: dict[str, Any] = {"diag_out": diag_out, **({"cwd": cwd} if cwd is not None else {})}
        stdout_text, ok = _spawn_and_poll_grok(
            cmd, output_file, start_time, timeout, session_id, **kw
        )
        if synthesize_turns <= 1 and not is_peer_shutdown_requested():
            warn_if_workspace_escaped(session_id, cwd)
        if not ok:
            return False
        stdout_text, session_id = _unwrap_and_recover_stdout(
            stdout_text, session_id, parse_verdict_from_md, diag_out
        )
        if not stdout_text.strip():
            return False
        dur = (time.time() - start_time) + max(0.0, prior_duration)
        return _finalize_grok_verdict_and_telemetry(
            stdout_text,
            prompt_path,
            output_file,
            dur,
            session_id,
            candidate_model,
            expected_reasoning_effort,
            synthesize_turns,
            parent_session_id,
            same_family_fallback=same_family_fallback,
            verdict_ctx=verdict_ctx,
            cwd=cwd,
        )
    except Exception:
        return False


def _execute_candidate_once(
    prompt_path: Path,
    output_file: Path,
    candidate: str,
    opts: dict[str, Any],
    worktree: bool,
    eff_sid: str,
    *,
    diag_out: dict[str, Any] | None,
    is_fallback: bool,
    cwd: Path | None = None,
) -> bool:
    """Builds CLI command and executes one single attempt for a candidate model."""
    is_synth = bool(opts.get("is_synthesis_turn"))
    eff_opts = {
        **apply_local_failover_turn_cap(opts, candidate, is_fallback=is_fallback),
        "workspace_root": cwd,
    }
    tmp_prompt: Path | None = None
    try:
        eff_prompt, tmp_prompt = prepare_effective_prompt_file(
            prompt_path, eff_opts, is_local=is_local_model(candidate)
        )
    except Exception as exc:
        if diag_out is not None:
            diag_out["error"] = f"{type(exc).__name__}: {exc}"
        return False
    cmd_kw = strip_internal_grok_opts(eff_opts)
    verdict_ctx = build_verdict_ctx(eff_opts, is_fallback)
    if diag_out and diag_out.get("failover_overhead_seconds"):
        verdict_ctx["failover_overhead_seconds"] = float(diag_out["failover_overhead_seconds"])
    try:
        cmd = build_grok_cmd(eff_prompt, candidate, worktree=worktree, session_id=eff_sid, **cmd_kw)
        return _run_single_grok_attempt(
            cmd,
            prompt_path,
            output_file,
            eff_opts["timeout"],
            session_id=eff_sid,
            candidate_model=candidate,
            expected_reasoning_effort=eff_opts["reasoning_effort"],
            prior_duration=float(eff_opts.get("prior_duration", 0.0)),
            synthesize_turns=2 if is_synth else 1,
            parent_session_id=eff_opts.get("resume_session_id") if is_synth else None,
            diag_out=diag_out,
            verdict_ctx=verdict_ctx,
            cwd=cwd,
        )
    finally:
        if tmp_prompt is not None:
            tmp_prompt.unlink(missing_ok=True)


def _emit_auto_synthesis_notice(candidate: str, eff_sid: str) -> None:
    """Emit a single-writer progress marker before launching Turn 2 Auto-Synthesis."""
    state, _ = inspect_session_liveness(eff_sid)
    reason = (
        "max_turns_reached" if "max_turns_reached" in str(state or "") else "preamble_only_stop"
    )
    msg = (
        f"[PEER-AUTO-SYNTHESIS] model={candidate} sid={eff_sid[:8]} "
        f"reason={reason} -> turn2_synthesis"
    )
    _safe_write_stderr(f"{msg}\n")
    append_live_progress_line(msg)


def _dispatch_grok_candidate(
    prompt_path: Path,
    output_file: Path,
    candidate: str,
    opts: dict[str, Any],
    worktree: bool,
    *,
    diag_out: dict[str, Any] | None = None,
    is_fallback: bool = False,
    cwd: Path | None = None,
) -> bool:
    """Dispatches candidate model and triggers in-place synthesis turn on max_turns exhaustion."""
    is_synth = bool(opts.get("is_synthesis_turn"))
    eff_sid = (
        str(uuid.uuid4())
        if (not opts["resume_session_id"] or opts["fork_session"])
        else opts["resume_session_id"]
    )
    t0 = time.time()
    ok = _execute_candidate_once(
        prompt_path,
        output_file,
        candidate,
        opts,
        worktree,
        eff_sid,
        diag_out=diag_out,
        is_fallback=is_fallback,
        cwd=cwd,
    )
    if diag_out is not None and not diag_out.get("session_id"):
        diag_out["session_id"] = eff_sid
    if ok or is_synth or is_peer_shutdown_requested() or not is_max_turns_exhausted(eff_sid):
        return ok
    _emit_auto_synthesis_notice(candidate, eff_sid)
    synth_opts = {
        **_build_synthesis_opts(opts, eff_sid),
        "prior_duration": max(0.0, time.time() - t0),
    }
    return _dispatch_grok_candidate(
        prompt_path,
        output_file,
        candidate,
        synth_opts,
        worktree,
        diag_out=diag_out,
        is_fallback=is_fallback,
        cwd=cwd,
    )


def _sync_if_peer_exchange_dir(directory: Path, extra_dir: Path | None = None) -> None:
    """Runs best-effort sync cycle when directory is peer_exchange or tracks status.json."""
    sync_peer_exchange_dirs(directory, extra_dir)


def _run_failover_with_mirror(
    prompt_path: Path,
    target_out: Path,
    cands: list[str],
    primary_model: str,
    explicit_model: bool,
    opts: dict[str, Any],
    worktree: bool,
    eff_cwd: Path | None,
) -> bool:
    """Runs candidate failover loop, mirrors worktree artifacts on success, and syncs exchange."""
    eff_opts = {
        **opts,
        "allow_local": any(is_local_model(m) for m in cands),
        "primary_model": primary_model,
        "explicit_model": explicit_model,
    }
    try:
        ok = run_candidates_with_failover(
            cands,
            primary_model,
            explicit_model,
            lambda c, d, fb: _dispatch_grok_candidate(
                prompt_path,
                target_out,
                c,
                eff_opts,
                worktree,
                diag_out=d,
                is_fallback=fb,
                cwd=eff_cwd,
            ),
            on_candidate_start=lambda c: sync_peer_exchange_dirs(
                prompt_path.parent, target_out.parent, active_model=c
            ),
            profile=opts.get("effective_profile"),
        )
        if ok:
            mirror_worktree_peer_artifacts(eff_cwd, prompt_path, target_out)
        return ok
    finally:
        if not is_peer_shutdown_requested():
            sync_peer_exchange_dirs(prompt_path.parent, target_out.parent)


def invoke_grok_cli(
    prompt_path: Path,
    model: str | None = None,
    profile: PeerExecutionProfile | str | None = None,
    tier: ModelTier | str | None = None,
    max_turns: int | None = None,
    timeout: float | None = None,
    worktree: bool = False,
    no_tools: bool = False,
    resume_session_id: str | None = None,
    fork_session: bool | None = None,
    output_file: str | Path | None = None,
    workspace_root: Path | None = None,
    force: bool = False,
) -> bool:
    """Invokes Grok CLI with Level-2 execution profile mapping and budget guardrails (ADR-0063 / ADR-0064)."""
    with peer_sigterm_guard():
        return execute_grok_invoke(
            prompt_path,
            model,
            profile,
            tier,
            max_turns,
            timeout,
            worktree,
            no_tools,
            resume_session_id,
            fork_session,
            output_file,
            workspace_root,
            force,
        )
