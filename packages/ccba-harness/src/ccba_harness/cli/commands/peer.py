"""commands/peer.py - CLI handlers for Level-2 peer agent collaboration, co-review, watch, and anchor patch (ADR-0063 / ADR-0065)."""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def find_workspace_root(start_dir: Path | None = None) -> Path:
    """Finds workspace root by walking upwards via shared workspace_roots seam."""
    from ..._workspace_roots import resolve_workspace_and_hub_roots

    return resolve_workspace_and_hub_roots(
        start_dir, include_pyproject=False, include_agents_dir=False
    ).workspace_root


def resolve_peer_exchange_dir(
    dir_arg: str | None = None,
    root_arg: str | None = None,
) -> Path:
    """Resolves target peer_exchange directory with upward discovery (ADR-0007 / ADR-0061)."""
    if dir_arg:
        target = Path(dir_arg).resolve()
        target.mkdir(parents=True, exist_ok=True)
        return target
    root = Path(root_arg).resolve() if root_arg else find_workspace_root()
    target = root / ".md" / "peer_exchange"
    target.mkdir(parents=True, exist_ok=True)
    return target


def run_peer_gate_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for automated 6-stage implementation gate (`ccba-harness peer-gate`)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-gate",
        description="Automated 6-stage post-implementation gate verification (ADR-0007 / ADR-0009).",
    )
    parser.add_argument(
        "--branch", type=str, default=None, help="Target git branch to diff against"
    )
    parser.add_argument(
        "--file", action="append", default=None, help="Specific files to gate-check"
    )
    parser.add_argument(
        "--pytest-target",
        dest="pytest_target",
        action="extend",
        nargs="+",
        default=None,
        help="Explicit pytest target path(s) to run in pytest_suite stage",
    )
    parser.add_argument("--root", type=str, default=None, help="Project workspace root directory")
    parser.add_argument(
        "--output-verdict",
        action="store_true",
        help="Write YAML frontmatter verdict to .md/peer_exchange/",
    )
    parser.add_argument(
        "--json", action="store_true", help="Output full gate result in JSON format"
    )

    args = parser.parse_args(args_list)
    root_p = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    from ccba_harness.peer_gate import print_summary_table, run_full_gate, write_verdict_file

    result = run_full_gate(
        workspace_dir=root_p,
        branch=args.branch,
        changed_files=args.file,
        pytest_targets=args.pytest_target,
    )

    if args.output_verdict:
        peer_dir = root_p / ".md" / "peer_exchange"
        out_file = write_verdict_file(result, peer_dir)
        print(f"Saved gate verdict to: {out_file.name}")

    if args.json:
        print(json.dumps(result.model_dump(), indent=2, ensure_ascii=False))
    else:
        print_summary_table(result)

    return 0 if result.gate == "PASS" else 1


def run_peer_watch_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for peer exchange watcher (`ccba-harness peer-watch`)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-watch",
        description="Peer Agent Bridge Watcher and delta synchronizer (ADR-0007 / ADR-0009 / Issue #467).",
    )
    parser.add_argument(
        "--once", action="store_true", help="Run a single delta sync cycle and exit (default)."
    )
    parser.add_argument(
        "-w", "--watch", action="store_true", help="Run continuous polling watch loop."
    )
    parser.add_argument(
        "-i", "--interval", type=int, default=5, help="Polling interval in seconds (default: 5)."
    )
    parser.add_argument(
        "--auto-gate", action="store_true", help="Trigger peer implementation gate on new code."
    )
    parser.add_argument(
        "--auto-grok", action="store_true", help="Automatically invoke Grok CLI on new prompts."
    )
    parser.add_argument(
        "--dir",
        type=str,
        default=None,
        help="Target peer exchange directory (default: ./.md/peer_exchange/).",
    )
    parser.add_argument("--root", type=str, default=None, help="Project workspace root directory.")

    args = parser.parse_args(args_list)
    peer_dir = resolve_peer_exchange_dir(args.dir, args.root)

    from ccba_harness.peer import (
        flush_pending_peer_triggers,
        recover_pending_anchor_transactions,
        run_sync_cycle,
    )

    try:
        recover_pending_anchor_transactions(root=args.root)
    except Exception as exc:
        logger.debug("Failed startup transaction recovery: %s", exc)

    if args.once or not args.watch:
        changes = run_sync_cycle(peer_dir, auto_gate=args.auto_gate, auto_grok=args.auto_grok)
        for c in changes:
            print(f"[{c.role}] Detected change in: {c.path.name}")
        print(f"[OK] Bridge sync completed. Detected {len(changes)} change(s).")
        return 0

    print(
        f"🚀 Starting Peer Bridge Watcher on {peer_dir} (interval={args.interval}s)... Press Ctrl+C to stop."
    )
    try:
        while True:
            changes = run_sync_cycle(peer_dir, auto_gate=args.auto_gate, auto_grok=args.auto_grok)
            for c in changes:
                print(f"[{c.role}] Detected change in: {c.path.name}")
            time.sleep(args.interval)
    except (KeyboardInterrupt, SystemExit):
        flush_pending_peer_triggers(timeout=2.0)
        print("\n[OK] Peer watcher stopped cleanly.")
    return 0


def _resolve_dry_run_chain_and_lines(
    models: list[str],
    content: str | None,
    explicit_model: bool,
    eff_resume: str | None,
    cwd: Path | None = None,
    profile: str | None = None,
) -> tuple[list[str], list[str]]:
    """Resolve effective dry-run candidate chain (size-guard, cooldown, sticky) and diagnostic lines."""
    from ccba_harness._peer_failover import (
        _apply_local_size_guard,
        apply_session_sticky_affinity,
        is_cooldown_ignored,
        load_active_cooldowns,
    )
    from ccba_harness._peer_refusal_guard import (
        format_dry_run_diag_lines,
        resolve_candidate_cooldown,
    )

    p_bytes = len(content.encode("utf-8")) if content else None
    sized = _apply_local_size_guard(
        models,
        prompt_bytes=p_bytes,
        explicit_model=explicit_model,
        resume_session_id=eff_resume,
        cwd=cwd,
    )
    dropped = [m for m in models if m not in sized]
    cooldowns = {} if (explicit_model or is_cooldown_ignored()) else load_active_cooldowns()
    active_cd: list[tuple[str, dict[str, Any], str]] = []
    effective: list[str] = []
    for m in sized:
        rec, matched_key = resolve_candidate_cooldown(cooldowns, m, profile)
        if rec is not None and matched_key is not None:
            active_cd.append((m, rec, matched_key))
        else:
            effective.append(m)
    effective, sticky_model = apply_session_sticky_affinity(
        effective or sized, eff_resume, explicit_model=explicit_model, emit_log=False, cwd=cwd
    )
    lines = format_dry_run_diag_lines(
        dropped, active_cd, len(sized), sticky_model, effective, eff_resume, profile
    )
    return effective, lines


def _emit_dispatch_dry_run_lines(
    active_profile: str | None,
    model: str,
    models: list[str],
    filter_lines: list[str],
    max_turns: Any,
    out_p: Path,
    workspace_root: Path | None,
    cmd: list[str],
) -> int:
    """Prints formatted dry-run lines for peer-dispatch."""
    lines = [
        f"[DRY-RUN] Profile: {active_profile}",
        f"[DRY-RUN] Model: {model}",
        f"[DRY-RUN] Fallback Chain: {' -> '.join(models)}",
        *filter_lines,
        f"[DRY-RUN] Max Turns: {max_turns}",
        f"[DRY-RUN] Expected Output: {out_p}",
        f"[DRY-RUN] Working Dir: {workspace_root or Path.cwd()}",
        f"[DRY-RUN] Command: {' '.join(cmd)}",
    ]
    print("\n".join(lines))
    return 0


def _print_dispatch_dry_run(
    prompt_path: Path,
    args: argparse.Namespace,
    *,
    output_path: Path | None = None,
    workspace_root: Path | None = None,
) -> int:
    """Resolves profile options via shared peer helpers and prints dry-run summary."""
    from ccba_harness import peer as _peer
    from ccba_harness._peer_failover import _check_signoff_triage_tags
    from ccba_harness._peer_failover_signals import strip_internal_grok_opts
    from ccba_harness._peer_refusal_guard import warn_future_envelope_timestamp

    content, _ = _peer.safe_read_and_hash(prompt_path)
    envelope = _peer.parse_envelope_from_md(content or "", prompt_path=prompt_path)
    warn_future_envelope_timestamp(prompt_path, envelope)
    active_profile = args.profile or (envelope.profile if envelope else None)
    eff_prof = str(active_profile or "").strip() or None
    spec = _peer.PROFILE_SPECS.get(str(active_profile), _peer.DEFAULT_GROK_SPEC)
    models = _peer._resolve_target_models(args.model, args.tier, spec)
    opts = _peer._resolve_grok_profile_options(
        spec,
        envelope,
        args.max_turns,
        args.timeout,
        args.no_tools,
        args.resume_session_id,
        args.fork_session,
        prompt_path,
        effective_profile=active_profile,
    )
    eff_res = opts.get("resume_session_id")
    _check_signoff_triage_tags(prompt_path, content or "", eff_prof, eff_res)
    effective, flines = _resolve_dry_run_chain_and_lines(
        models, content, bool(args.model), eff_res, cwd=workspace_root, profile=eff_prof
    )
    model = effective[0] if effective else models[0]
    from ccba_harness._peer_prompt_context import preview_dry_run_opts

    p_opts = preview_dry_run_opts(opts, prompt_path, content or "", model, workspace_root)
    cmd = _peer.build_grok_cmd(
        prompt_path, model, worktree=args.worktree, **strip_internal_grok_opts(p_opts)
    )
    out_arg = getattr(args, "output_file", None)
    out_name = Path(envelope.output_path).name if envelope and envelope.output_path else "stdout"
    out_p = output_path or (Path(out_arg).resolve() if out_arg else (prompt_path.parent / out_name))
    return _emit_dispatch_dry_run_lines(
        active_profile, model, models, flines, p_opts["max_turns"], out_p, workspace_root, cmd
    )


def run_peer_dispatch_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for peer prompt dispatch (`ccba-harness peer-dispatch` - ADR-0063)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-dispatch",
        description="Level-2 Peer Agent Dispatcher and budget guardrail (ADR-0063).",
    )
    parser.add_argument(
        "-p",
        "--prompt-file",
        "--prompt",
        dest="prompt_file",
        type=str,
        required=True,
        help="Path to markdown prompt file containing PeerPromptEnvelope.",
    )
    parser.add_argument(
        "-o",
        "--output-file",
        "--output",
        "--response-file",
        dest="output_file",
        type=str,
        default=None,
        help="Explicit output file path (overrides frontmatter output_path).",
    )
    parser.add_argument(
        "--profile",
        type=str,
        choices=[
            "audit_plan",
            "agentic_code",
            "patch_fast",
            "code_review",
            "arch_audit",
            "audit_direct",
            "deep_spec_audit",
            "signoff_diff",
        ],
        default=None,
        help="Execution profile ('audit_plan', 'agentic_code', 'patch_fast', 'code_review', 'arch_audit', 'audit_direct', 'deep_spec_audit', 'signoff_diff').",
    )
    parser.add_argument(
        "--resume",
        "--session-id",
        "--session",
        dest="resume_session_id",
        type=str,
        default=None,
        help="Prior Grok session UUID to resume for KV-cache inheritance (Stage 3 sign-off).",
    )
    parser.add_argument(
        "--fork-session",
        action="store_true",
        default=None,
        help="Fork into a new session ID when resuming so original Stage 1 session remains intact.",
    )
    parser.add_argument(
        "--no-tools",
        action="store_true",
        help="Force direct reasoning response by disallowing all tools.",
    )
    parser.add_argument(
        "--tier",
        type=str,
        choices=["local", "gateway", "cloud"],
        default=None,
        help="Model infrastructure tier ('local' DGX, 'gateway' Spark, 'cloud' xAI).",
    )
    parser.add_argument(
        "-m",
        "--model",
        type=str,
        default=None,
        help="Explicit model slug override (e.g. qwen-local, grok-4.7).",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=None,
        help="Hard cap on agent turns (overrides profile defaults).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Execution timeout in seconds.",
    )
    parser.add_argument(
        "--worktree",
        action="store_true",
        help="Execute agent in an isolated git worktree.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print constructed command and parameters without executing.",
    )
    parser.add_argument(
        "--auto-apply",
        action="store_true",
        help="Automatically apply and verify patch if output contains valid AnchorPatchPayload (Level-3 / ADR-0065).",
    )
    parser.add_argument(
        "--verify-preset",
        type=str,
        choices=["code", "doc", "skill", "adr", "telemetry", "ci", "eval", "lexicon"],
        default="ci",
        help="Verification preset to run upon auto-apply (default: ci).",
    )
    parser.add_argument(
        "--keep-backups",
        action="store_true",
        help="Preserve transaction backup directories under .md/backups/anchor-txn/.",
    )
    parser.add_argument(
        "--root",
        type=str,
        default=None,
        help="Root directory for workspace (default: git rev-parse --show-toplevel).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Bypass duplicate-dispatch receipt cache and force a fresh peer run.",
    )

    args = parser.parse_args(args_list)
    from ccba_harness._peer_sync import resolve_peer_cli_paths

    try:
        prompt_path, output_path, _patch, eff_root = resolve_peer_cli_paths(
            args.prompt_file, args.output_file, args.root
        )
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    if not prompt_path.exists():
        print(f"[FAIL] Prompt file not found: {prompt_path}", file=sys.stderr)
        return 1
    if args.dry_run:
        return _print_dispatch_dry_run(
            prompt_path, args, output_path=output_path, workspace_root=eff_root
        )
    from ._peer_auto_apply import execute_peer_dispatch_cli

    return execute_peer_dispatch_cli(
        prompt_path, output_path, eff_root, args, _print_dispatch_verdict_summary
    )


def _print_dispatch_verdict_summary(
    prompt_path: Path,
    output_file: str | Path | None = None,
    profile: str | None = None,
    model: str | None = None,
) -> None:
    """Prints a concise one-line summary of verdict, risk, conditions, model, and session ID."""
    from ccba_harness._peer_sync import format_peer_summary_lines
    from ccba_harness.peer import (
        DEFAULT_GROK_SPEC,
        PROFILE_SPECS,
        parse_envelope_from_md,
        parse_verdict_from_md,
        safe_read_and_hash,
    )

    prompt_content, _ = safe_read_and_hash(prompt_path)
    envelope = parse_envelope_from_md(prompt_content or "", prompt_path=prompt_path)
    if output_file:
        out_file = Path(output_file).resolve()
    elif envelope and envelope.output_path:
        out_file = prompt_path.parent / Path(envelope.output_path).name
    else:
        return
    if not out_file.exists():
        return
    text, _ = safe_read_and_hash(out_file)
    verdict = parse_verdict_from_md(text or "")
    if not verdict:
        return
    sess_id = getattr(verdict.telemetry, "session_id", "none") if verdict.telemetry else "none"
    actual_model = (
        str(getattr(verdict.telemetry, "primary_model", "unknown") or "unknown")
        if verdict.telemetry
        else "unknown"
    )
    eff_prof = str(profile or (envelope.profile if envelope else "") or "").strip()
    expected_primary = str(
        model or PROFILE_SPECS.get(eff_prof, DEFAULT_GROK_SPEC).get("model") or ""
    )
    for summary_line in format_peer_summary_lines(
        verdict, str(sess_id), actual_model, expected_primary
    ):
        print(summary_line)


def _print_co_review_dry_run(
    prompt_path: Path,
    args: argparse.Namespace,
    *,
    output_path: Path | None = None,
    workspace_root: Path | None = None,
) -> int:
    """Prints planned co-review execution summary for --dry-run."""
    from ccba_harness import peer as _peer
    from ccba_harness._peer_refusal_guard import refusal_scope_key, warn_future_envelope_timestamp
    from ccba_harness._peer_telemetry import _OPT_OUT_RESUME_TOKENS

    content, _ = _peer.safe_read_and_hash(prompt_path)
    envelope = _peer.parse_envelope_from_md(content or "", prompt_path=prompt_path)
    warn_future_envelope_timestamp(prompt_path, envelope)
    raw_res = str(envelope.resume_session_id or "").strip() if envelope else ""
    eff_resume = None if (not raw_res or raw_res.lower() in _OPT_OUT_RESUME_TOKENS) else raw_res
    print(f"[DRY-RUN] Request ID: {envelope.request_id if envelope else 'unknown'}")
    print(f"[DRY-RUN] Profiles: {', '.join(args.profiles)}")
    diag_lines: list[str] = []
    chain_lines: list[str] = []
    for p in args.profiles:
        spec = _peer.PROFILE_SPECS.get(p, _peer.DEFAULT_GROK_SPEC)
        models = _peer._resolve_target_models(None, None, spec)
        effective, flines = _resolve_dry_run_chain_and_lines(
            models, content, False, eff_resume, cwd=workspace_root, profile=p
        )
        model = effective[0] if effective else models[0]
        timeout = args.timeout if args.timeout is not None else spec.get("timeout", 180.0)
        print(f"  - Profile: {p:12s} | Model: {model:20s} | Timeout: {timeout}s")
        canon_p = refusal_scope_key("x", p).split("::", 1)[-1]
        for ln in flines:
            if ln.startswith("[DRY-RUN] Effective Chain: "):
                chain_lines.append(ln.replace("Effective Chain:", f"Effective Chain ({p}):", 1))
            elif ln.startswith("[DRY-RUN] Active Cooldowns: ") and f"[{canon_p}]" in ln:
                diag_lines.append(ln.replace("Active Cooldowns:", f"Active Cooldowns ({p}):", 1))
            elif ln not in diag_lines:
                diag_lines.append(ln)
    for ln in (*diag_lines, *chain_lines):
        print(ln)
    stem = prompt_path.stem.replace("prompt_", "")
    out_target = output_path or (
        Path(args.output_file)
        if args.output_file
        else (prompt_path.parent / f"grok_consensus_{stem}.md")
    )
    print(f"[DRY-RUN] Working Dir: {workspace_root or Path.cwd()}")
    print(f"[DRY-RUN] Consensus Output: {out_target}")
    return 0


def _render_co_review_cli_result(report: Any, as_json: bool) -> int:
    """Prints co-review consensus summary and maps verdict to canonical exit code."""
    if as_json:
        print(report.model_dump_json(indent=2))
    else:
        print(f"[OK] Consensus Verdict: {report.verdict} (Risk: {report.risk_score}/5)")
        print(
            f"Quorum: {len(report.completed_profiles)}/{len(report.expected_profiles)} completed."
        )
        if report.conditions:
            print(f"Conditions ({len(report.conditions)}):")
            for c in report.conditions:
                tag = "[BLOCKING]" if c.blocking else "[ADVISORY]"
                print(f"  - {c.id} {tag}: {c.description}")

    if report.verdict in ("APPROVE", "APPROVE_PLAN", "FINAL_ACCEPT", "GATE_PASS"):
        return 0
    if report.verdict in ("APPROVE_WITH_CONDITIONS", "APPROVE_WITH_RESERVATIONS"):
        return 2
    if report.verdict == "REVISE_PLAN":
        return 3
    if report.verdict in ("REJECT", "REJECT_PLAN", "GATE_FAIL"):
        return 4
    if report.verdict == "HANDOFF":
        return 5
    return 1


def _validate_co_review_preconditions(
    prompt_path: Path,
    args: argparse.Namespace,
    *,
    patch_path: Path | None = None,
) -> bool:
    """Validates prompt existence and --auto-apply patch-file requirement before co-review."""
    if not prompt_path.exists():
        print(f"[FAIL] Prompt file not found: {prompt_path}", file=sys.stderr)
        return False
    if args.auto_apply:
        if not args.patch_file:
            print(
                "[FAIL] --auto-apply on co-review requires an explicit --patch-file (COND-LEVEL3-TRUST).",
                file=sys.stderr,
            )
            return False
        resolved_patch = patch_path if patch_path is not None else Path(args.patch_file).resolve()
        if not resolved_patch.exists():
            print(f"[FAIL] Specified patch file not found: {resolved_patch}", file=sys.stderr)
            return False
    return True


def run_peer_co_review_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for parallel multi-agent co-review orchestration (`ccba-harness peer-co-review` - ADR-0065)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-co-review",
        description="Parallel Multi-Agent Co-Review Orchestration and Consensus Engine (Level-2.5 / ADR-0065).",
    )
    parser.add_argument(
        "--prompt-file",
        type=str,
        required=True,
        help="Path to markdown prompt file containing PeerPromptEnvelope.",
    )
    parser.add_argument(
        "--profiles",
        type=str,
        nargs="+",
        default=["code_review", "arch_audit"],
        help="Profiles to dispatch in parallel (default: code_review arch_audit).",
    )
    parser.add_argument(
        "-o",
        "--output-file",
        type=str,
        default=None,
        help="Path for saving the consolidated consensus markdown report.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=None,
        help="Hard cap on parallel worker threads.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Execution timeout override per profile in seconds.",
    )
    parser.add_argument(
        "--worktree",
        action="store_true",
        help="Execute agents in isolated git worktrees.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned co-review dispatch plan and exit without executing.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output consensus report as JSON to stdout.",
    )
    parser.add_argument(
        "--auto-apply",
        action="store_true",
        help="Automatically apply and verify patch if consensus is APPROVE and --patch-file is provided (Level-3 / ADR-0065).",
    )
    parser.add_argument(
        "--patch-file",
        type=str,
        default=None,
        help="Explicit path to patch file containing AnchorPatchPayload (COND-LEVEL3-TRUST).",
    )
    parser.add_argument(
        "--verify-preset",
        type=str,
        choices=["code", "doc", "skill", "adr", "telemetry", "ci", "eval", "lexicon"],
        default="ci",
        help="Verification preset to run upon auto-apply (default: ci).",
    )
    parser.add_argument(
        "--keep-backups",
        action="store_true",
        help="Preserve transaction backup directories under .md/backups/anchor-txn/.",
    )
    parser.add_argument(
        "--root",
        type=str,
        default=None,
        help="Root directory for workspace (default: git rev-parse --show-toplevel).",
    )

    args = parser.parse_args(args_list)
    from ccba_harness._peer_sync import resolve_peer_cli_paths

    try:
        prompt_path, output_path, patch_path, eff_root = resolve_peer_cli_paths(
            args.prompt_file, args.output_file, args.root, args.patch_file
        )
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    if not _validate_co_review_preconditions(prompt_path, args, patch_path=patch_path):
        return 1
    if args.dry_run:
        return _print_co_review_dry_run(
            prompt_path, args, output_path=output_path, workspace_root=eff_root
        )
    from ._peer_auto_apply import execute_co_review_cli

    return execute_co_review_cli(
        prompt_path, output_path, patch_path, eff_root, args, _render_co_review_cli_result
    )


def _emit_patch_cli_error(err_msg: str, as_json: bool) -> int:
    """Outputs a formatted error message for apply-anchor-patch CLI and returns 1."""
    if as_json:
        print(json.dumps({"status": "ERROR", "error": err_msg}))
    else:
        print(f"[FAIL] {err_msg}", file=sys.stderr)
    return 1


def _emit_patch_cli_success(
    modified_paths: list[Path],
    root_path: Path,
    dry_run: bool,
    as_json: bool,
    quiet: bool,
) -> int:
    """Outputs formatted success result for apply-anchor-patch CLI and returns 0."""
    rel_paths = [
        str(p.relative_to(root_path)) if p.is_relative_to(root_path) else str(p)
        for p in modified_paths
    ]
    if as_json:
        print(
            json.dumps(
                {
                    "status": "DRY_RUN_OK" if dry_run else "APPLIED",
                    "count": len(rel_paths),
                    "files": rel_paths,
                    "dry_run": dry_run,
                }
            )
        )
    elif not quiet:
        verb = "Validated" if dry_run else "Successfully applied"
        print(f"[OK] {verb} {len(rel_paths)} file(s):")
        for f in rel_paths:
            print(f"  - {f}")
    return 0


def run_apply_anchor_patch_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for applying anchor patches (`ccba-harness apply-anchor-patch` - ADR-0063)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness apply-anchor-patch",
        description="Apply Level-2 anchor patches with two-phase commit and transactional rollback (ADR-0063).",
    )
    parser.add_argument(
        "--patch-file",
        "-f",
        type=str,
        required=True,
        help="Path to patch markdown/JSON file, or '-' to read from standard input.",
    )
    parser.add_argument(
        "--root",
        "-r",
        type=str,
        default=None,
        help="Project workspace root directory (default: current working directory).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate patch integrity and check target anchors without writing changes to disk.",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        help="Create .bak backups before overwriting target files.",
    )
    parser.add_argument(
        "--quiet",
        "-q",
        action="store_true",
        help="Suppress informational stdout output (only errors will be emitted).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON results instead of human-readable text.",
    )

    args = parser.parse_args(args_list)
    if args.patch_file == "-":
        raw_content = sys.stdin.read()
    else:
        patch_path = Path(args.patch_file).resolve()
        if not patch_path.exists():
            return _emit_patch_cli_error(f"Patch file not found: {patch_path}", args.json)
        raw_content = patch_path.read_text(encoding="utf-8")

    from ccba_harness.peer import apply_anchor_patch, extract_anchor_payload

    payload = extract_anchor_payload(raw_content)
    if payload is None:
        return _emit_patch_cli_error("No valid AnchorPatchPayload found in input", args.json)

    root_path = Path(args.root).resolve() if args.root else Path.cwd()
    try:
        modified_paths = apply_anchor_patch(
            root=root_path,
            payload=payload,
            dry_run=args.dry_run,
            backup=args.backup,
        )
    except Exception as exc:
        return _emit_patch_cli_error(f"Failed to apply anchor patch: {exc}", args.json)

    return _emit_patch_cli_success(modified_paths, root_path, args.dry_run, args.json, args.quiet)
