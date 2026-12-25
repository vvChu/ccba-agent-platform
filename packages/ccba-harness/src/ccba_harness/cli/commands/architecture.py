"""commands/architecture.py - CLI handlers for blast-radius and why commands (ADR-0009)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ccba_harness.cli._envelope import (
    enrich_door_triage_dict,
    parse_with_json_envelope,
    resolve_exit_code,
)


def run_blast_radius_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for cross-boundary blast radius scanner (`ccba-harness blast-radius`)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness blast-radius",
        description="Analyze cross-boundary blast radius and impacted test suites (ADR-0009).",
    )
    parser.add_argument("targets", nargs="+", help="Module, skill, or symbol names changed")
    parser.add_argument("--root", type=str, default=None, help="Workspace root directory to scan")
    parser.add_argument("--json", action="store_true", help="Output report in JSON format")

    args = parser.parse_args(args_list)
    root_p = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    from ccba_harness.blast_radius import analyze_blast_radius

    report = analyze_blast_radius(set(args.targets), root_p)

    if args.json:
        print(json.dumps(report.model_dump(), indent=2, ensure_ascii=False))
    else:
        print("\n" + "=" * 65)
        print(f"💥 BLAST RADIUS REPORT — Risk Level: [{report.risk_level}]")
        print("=" * 65)
        print(f"Targets Analyzed : {', '.join(report.targets)}")
        print(f"Affected Files   : {report.affected_file_count}")
        for f in report.affected_files[:10]:
            print(f"  - {f}")
        if len(report.affected_files) > 10:
            print(f"  ... and {len(report.affected_files) - 10} more files.")
        print(f"Recommended Tests: {len(report.recommended_tests)}")
        for t in report.recommended_tests:
            print(f"  - pytest {t}")
        print("=" * 65 + "\n")

    return 0 if report.risk_level != "CRITICAL" else 1


def run_explain_why_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for architecture why explainer (`ccba-harness why`)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness why",
        description="Query architectural rationale from ADRs, git logs & peer exchanges (ADR-0009).",
    )
    parser.add_argument("query", type=str, help="Architectural question or topic keyword")
    parser.add_argument("--root", type=str, default=None, help="Workspace root directory")
    parser.add_argument("--json", action="store_true", help="Output result in JSON format")

    args = parser.parse_args(args_list)
    root_p = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    from ccba_harness.architecture import explain_architecture_why

    explanation = explain_architecture_why(args.query, root_dir=root_p)

    if args.json:
        print(json.dumps(explanation.model_dump(), indent=2, ensure_ascii=False))
    else:
        print("\n" + "=" * 65)
        print(f"🏛️ ARCHITECTURE WHY: '{explanation.query}'")
        print("=" * 65)
        print(f"Synthesis:\n{explanation.synthesis}\n")
        if explanation.adr_matches:
            print("Matched ADRs:")
            for m in explanation.adr_matches:
                print(f"  - ADR-{m.adr_id} ({m.title}) [{m.status}]: {m.decision_summary}")
        if explanation.git_commits:
            print("\nRelated Git Commits:")
            for c in explanation.git_commits:
                print(f"  - {c.get('hash')}: {c.get('message')}")
        print("=" * 65 + "\n")

    return 0


def _evaluate_one_way_card(pr_body_file: str | None, enforce: bool) -> list[str]:
    """Validate Tradeoff Card for ONE_WAY_DOOR PRs with fail-closed missing/OSError guard."""
    from ccba_harness.backpressure import validate_tradeoff_card

    if not pr_body_file:
        return (
            ["Missing --pr-body-file for --enforce-tradeoff-card on ONE_WAY_DOOR."]
            if enforce
            else []
        )
    try:
        body_text = Path(pr_body_file).read_text(encoding="utf-8")
    except OSError as exc:
        return [f"Cannot read --pr-body-file '{pr_body_file}': {exc}"] if enforce else []
    return validate_tradeoff_card(body_text)


def _is_explicit_public_visibility(root_p: Path, explicit: str | None) -> bool:
    """Return True only when repo_visibility is explicitly configured or passed as 'public'."""
    if explicit is not None:
        return explicit.strip().lower() == "public"
    ctx_file = root_p / ".md" / "workspace_context.yaml"
    if not ctx_file.is_file():
        return False
    import yaml  # noqa: PLC0415

    try:
        data = yaml.safe_load(ctx_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return False
    if not isinstance(data, dict):
        return False
    raw = data.get("repo_visibility")
    if raw is None and isinstance(data.get("project"), dict):
        raw = data["project"].get("repo_visibility")
    return isinstance(raw, str) and raw.strip().lower() == "public"


def _apply_implicit_post_impl_escalation(
    args: argparse.Namespace,
    res: Any,
    root_p: Path,
    post_req: bool,
    rec_prof: str | None,
) -> tuple[bool, str | None, str | None]:
    """Escalate implicit visibility to 'private' when --require-post-impl-review is set."""
    from ccba_harness.door_policy import evaluate_post_impl_review_policy

    if not args.require_post_impl_review:
        return post_req, rec_prof, None
    if not post_req and not _is_explicit_public_visibility(root_p, args.repo_visibility):
        esc_req, esc_prof = evaluate_post_impl_review_policy(
            res, repo_visibility="private", wave_mode=args.wave_mode, logic_loc=args.logic_loc
        )
        if esc_req:
            print(
                "[WARN] --require-post-impl-review escalated implicit repo_visibility to 'private'.",
                file=sys.stderr,
            )
            return esc_req, esc_prof, None
    if post_req:
        return True, rec_prof, None
    if res.door_type == "TWO_WAY_DOOR":
        skip_reason = f"Exempt door_type={res.door_type}"
    elif args.wave_mode == "mid-wave":
        skip_reason = f"Exempt wave_mode={args.wave_mode}"
    elif res.door_type == "PAVED_ROAD" and args.wave_mode == "standalone":
        skip_reason = "Exempt standalone PAVED_ROAD"
    elif _is_explicit_public_visibility(root_p, args.repo_visibility):
        skip_reason = "Explicit repo_visibility=public"
    else:
        skip_reason = f"Exempt standalone {res.door_type}"
    print(f"[INFO] --require-post-impl-review skipped: {skip_reason}", file=sys.stderr)
    return False, rec_prof, skip_reason


def _load_post_impl_evidence(args: argparse.Namespace, root_p: Path) -> dict[str, Any]:
    """Load and validate local Post-Impl review evidence for the current git diff."""
    from ccba_harness._door_evidence import resolve_changed_files_freshness
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    since_epoch, target_hashes, dirty_mtimes, clean_epochs, err_reason = (
        resolve_changed_files_freshness(root_p, args.files or [], since_ref=args.since_ref)
    )
    if err_reason is not None:
        return {"valid": False, "reason": err_reason, "matched_file": None, "session_id": None}
    pe_dir = (
        Path(args.peer_exchange_dir).resolve()
        if args.peer_exchange_dir
        else (root_p / ".md" / "peer_exchange")
    )
    return verify_post_impl_review_evidence(
        pe_dir,
        since_epoch=since_epoch,
        target_files_sha256=target_hashes,
        dirty_mtimes=dirty_mtimes,
        clean_commit_epochs=clean_epochs,
    )


def _resolve_triage_post_impl(
    args: argparse.Namespace,
    res: Any,
    root_p: Path,
) -> tuple[bool, str | None, dict[str, Any] | None, str | None]:
    """Evaluates Post-Impl review policy and optional local pre-live evidence."""
    from ccba_harness.door_policy import evaluate_post_impl_review_policy, resolve_repo_visibility

    visibility, vis_warn = resolve_repo_visibility(root_p, args.repo_visibility)
    if vis_warn:
        print(vis_warn, file=sys.stderr)
    post_req, rec_prof = evaluate_post_impl_review_policy(
        res, repo_visibility=visibility, wave_mode=args.wave_mode, logic_loc=args.logic_loc
    )
    eff_req, eff_prof, skip_reason = _apply_implicit_post_impl_escalation(
        args, res, root_p, post_req, rec_prof
    )
    evidence = (
        _load_post_impl_evidence(args, root_p)
        if (args.require_post_impl_review and eff_req)
        else None
    )
    return eff_req, eff_prof, evidence, skip_reason


def _warn_door_triage_evidence_flags(evidence: dict[str, Any] | None, err_code: str | None) -> None:
    """Emit advisory stderr warnings for local-only or non-reasoning Post-Impl review evidence."""
    if not (isinstance(evidence, dict) and evidence.get("valid") is True) or (
        err_code == "POST_IMPL_REVIEW_MISSING"
    ):
        return
    matched = evidence.get("matched_file")
    model = evidence.get("primary_model")
    if evidence.get("local_only_review") is True:
        print(
            f"[WARN-LOCAL-ONLY-REVIEW] Post-Impl evidence '{matched}' "
            f"(model={model}) ran on local-only model; Taste-Holder review advised.",
            file=sys.stderr,
        )
    if evidence.get("non_reasoning_review") is True:
        print(
            f"[WARN-NON-REASONING-REVIEW] Post-Impl evidence '{matched}' "
            f"(model={model}) ran on a non-reasoning fallback model; Taste-Holder review advised.",
            file=sys.stderr,
        )


def _print_door_triage_output(
    args: argparse.Namespace,
    res: Any,
    payload: dict[str, Any],
    card_errors: list[str],
    err_code: str | None,
    evidence: dict[str, Any] | None,
) -> None:
    """Prints JSON or human-readable door-triage summary and failure diagnostics."""
    _warn_door_triage_evidence_flags(evidence, err_code)
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    cats = ", ".join(c.value for c in res.matched_categories) or "NONE"
    print(
        f"Door: {res.door_type} | Categories: {cats} | Streak: {res.cumulative_streak} | Sampled: {res.sampled_for_audit}"
    )
    if args.enforce_tradeoff_card and card_errors:
        print("Tradeoff Card validation failed:", file=sys.stderr)
        for err in card_errors:
            print(f"  - {err}", file=sys.stderr)
        print(
            "Required Tradeoff Card fields: Core Invariant, Invalidation Condition, Git Hunk Reference.",
            file=sys.stderr,
        )
    elif err_code == "POST_IMPL_REVIEW_MISSING":
        reason = (evidence or {}).get("reason") or "Missing Post-Impl peer review verdict"
        print(f"Post-Impl Peer Review gate failed: {reason}", file=sys.stderr)


def _execute_door_triage(args: argparse.Namespace) -> int:
    """Executes door policy classification and optional Tradeoff Card / Post-Impl validation."""
    from ccba_harness.door_policy import classify_pr_door, load_recent_merges_from_git

    root_p = Path(args.root).resolve() if args.root else Path.cwd().resolve()
    merges = load_recent_merges_from_git(root_p)
    res = classify_pr_door(
        changed_files=args.files or [],
        logic_loc=args.logic_loc,
        recent_merges=merges,
        repo=args.repo,
        pr_number=args.pr_number,
    )
    card_errors = (
        _evaluate_one_way_card(args.pr_body_file, args.enforce_tradeoff_card)
        if res.door_type == "ONE_WAY_DOOR"
        else []
    )
    post_req, rec_prof, evidence, skip_reason = _resolve_triage_post_impl(args, res, root_p)
    base_payload: dict[str, Any] = {
        **res.model_dump(mode="json"),
        "tradeoff_card_errors": card_errors,
        "tradeoff_card_valid": len(card_errors) == 0,
        "post_impl_review_required": post_req,
        "recommended_review_profile": rec_prof,
    }
    if skip_reason is not None:
        base_payload["post_impl_gate_skipped_reason"] = skip_reason
    if evidence is not None:
        base_payload["post_impl_review_evidence"] = evidence
    payload, err_code = enrich_door_triage_dict(
        base_payload,
        res.door_type,
        args.enforce_tradeoff_card,
        require_post_impl=args.require_post_impl_review,
    )
    _print_door_triage_output(args, res, payload, card_errors, err_code, evidence)
    passed = err_code not in {"TRADEOFF_CARD_INVALID", "POST_IMPL_REVIEW_MISSING"}
    return resolve_exit_code(passed=passed, semantic=args.semantic_exit_codes, error_code=err_code)


def _build_door_triage_parser() -> argparse.ArgumentParser:
    """Builds the argparse parser for `ccba-harness door-triage`."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness door-triage",
        description="Classify PR into TWO_WAY_DOOR, PAVED_ROAD, or ONE_WAY_DOOR (Issue #519).",
    )
    parser.add_argument("files", nargs="*", help="Modified repository-relative file paths")
    parser.add_argument("--logic-loc", type=int, default=0, help="Total logic LOC diff")
    parser.add_argument("--pr-number", type=int, default=0, help="Pull request number")
    parser.add_argument("--repo", type=str, default="vvChu/ccba-agent-platform", help="Repo slug")
    parser.add_argument("--pr-body-file", type=str, default=None, help="Path to PR body file")
    parser.add_argument(
        "--enforce-tradeoff-card", action="store_true", help="Enforce Tradeoff Card"
    )
    parser.add_argument(
        "--repo-visibility", choices=["private", "public"], default=None, help="Repo visibility"
    )
    parser.add_argument(
        "--wave-mode",
        choices=["standalone", "mid-wave", "pre-live"],
        default="standalone",
        help="Wave lifecycle stage for Hybrid Post-Impl review policy",
    )
    parser.add_argument(
        "--require-post-impl-review", action="store_true", help="Require local Post-Impl review"
    )
    parser.add_argument(
        "--peer-exchange-dir", type=str, default=None, help="Override peer_exchange"
    )
    parser.add_argument("--since-ref", type=str, default=None, help="Git ref lower bound")
    parser.add_argument("--root", type=str, default=None, help="Workspace root directory")
    parser.add_argument("--json", action="store_true", help="Output result in JSON format")
    parser.add_argument("--semantic-exit-codes", action="store_true", help="Semantic exit codes")
    return parser


def run_door_triage_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for 3-tier PR door classification (`ccba-harness door-triage`)."""
    args, parse_err = parse_with_json_envelope(_build_door_triage_parser(), args_list)
    if args is None:
        return parse_err if parse_err is not None else 2
    return _execute_door_triage(args)
