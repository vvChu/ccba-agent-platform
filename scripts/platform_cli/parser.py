"""Argument parser builders for the unified `ccba-platform` CLI launcher."""

from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    _SubParsers = argparse._SubParsersAction[argparse.ArgumentParser]


def _add_init_spoke_parser(subparsers: _SubParsers) -> None:
    """Register `init-spoke` subcommand arguments."""
    init_p = subparsers.add_parser("init-spoke", help="Initialize a deterministic CCBA Spoke")
    archetypes = [
        "project_delivery",
        "enterprise_governance",
        "knowledge_corpus",
        "specialized_extension",
    ]
    init_p.add_argument("spoke_path", nargs="?", default=None, help="Path to target spoke")
    init_p.add_argument("-p", "--path", dest="path_opt", default=None, help="Alternative path")
    init_p.add_argument("--name", default=None, help="Project name")
    init_p.add_argument("--archetype", default=None, choices=archetypes, help="Spoke Archetype")
    init_p.add_argument("--type", dest="project_type", default=None, help="CCBA project type")
    init_p.add_argument("--mode", default=None, help="Execution mode")
    init_p.add_argument("--sub-type", default=None, help="Sub-type for specialized_extension")
    for flag, help_text in (
        ("--dry-run", "Preview initialization steps"),
        ("--force", "Overwrite existing workspace_context.yaml"),
        ("--sync", "Synchronize skills immediately"),
        ("--bootstrap", "Bootstrap Python venv"),
        ("--init-git", "Initialize git repository if missing"),
    ):
        init_p.add_argument(flag, action="store_true", help=help_text)


def _add_adopt_and_bootstrap_parsers(subparsers: _SubParsers) -> None:
    """Register `adopt-spoke`, `bootstrap-spoke`, and `spoke-status` subcommands."""
    adopt_p = subparsers.add_parser("adopt-spoke", help="Adopt an existing codebase as a Spoke")
    adopt_p.add_argument("spoke_path", nargs="?", default=".", help="Path to target spoke")
    adopt_p.add_argument("--archetype", default=None, help="Explicit CCBA Spoke Archetype")
    adopt_p.add_argument("--type", dest="project_type", default=None, help="Explicit project type")
    adopt_p.add_argument("--mode", default=None, help="Execution mode (software/delivery/hybrid)")
    adopt_p.add_argument("--dry-run", action="store_true", help="Display discovery matrix")
    adopt_p.add_argument("--force", action="store_true", help="Force re-adoption")

    boot_p = subparsers.add_parser("bootstrap-spoke", help="Bootstrap editable Hub package links")
    boot_p.add_argument("spoke_path", nargs="?", default=".", help="Path to target spoke")
    for flag, help_text in (
        ("--create-venv", "Automatically create .venv if missing"),
        ("--check-only", "Check status without installing"),
        ("--dry-run", "Preview changes without modifying files"),
        ("--force", "Force bootstrap on non-main Hub branch"),
    ):
        boot_p.add_argument(flag, action="store_true", help=help_text)
    subparsers.add_parser("spoke-status", help="Display CCBA Spoke Health Dashboard")


def _add_sync_spoke_parser(subparsers: _SubParsers) -> None:
    """Register `sync-spoke` with full parity against `scripts.spoke.sync.cli`."""
    sync_p = subparsers.add_parser("sync-spoke", help="Synchronize skills to a spoke")
    sync_p.add_argument("spoke_path", nargs="?", default=None, help="Path to target spoke")
    sync_p.add_argument("--spoke", default=None, help="Explicit path to target spoke")
    sync_p.add_argument("--sync-item", default=None, help="Specific skill or workflow name")
    sync_p.add_argument("--apply", "-y", action="store_true", help="Apply changes to disk")
    sync_p.add_argument("--bootstrap", "-b", action="store_true", help="Bootstrap Python packages")
    sync_p.add_argument(
        "--verify-timeout",
        type=str,
        default=None,
        metavar="SECONDS",
        help="Per-command timeout in seconds for --verify",
    )
    sync_p.add_argument(
        "--force",
        "--ignore-dirty",
        action="store_true",
        dest="force",
        help="Ignore uncommitted changes warning",
    )
    sync_p.add_argument(
        "--rollback",
        "--undo",
        action="store_true",
        dest="rollback",
        help="Restore .agents/ directory from the latest backup snapshot",
    )
    for flag, help_text in (
        ("--all", "Batch sync all registered Spokes"),
        ("--dry-run", "Preview changes without modifying files"),
        ("--include-sandboxes", "Include personal sandboxes"),
        ("--verify", "Run deterministic verify-patch post-sync"),
        ("--no-backup", "Disable automatic snapshot backup of .agents/"),
        ("--list-backups", "List available snapshot backups for the target Spoke"),
        ("--pull-assets", "Physically copy OKF legal document bundles into Spoke"),
        ("--allow-stale-catalog", "Emergency override to proceed when catalog.yaml is stale"),
        ("--prune-unscoped", "Opt-in: prune Spoke skills tagged scope: hub in catalog.yaml"),
    ):
        sync_p.add_argument(flag, action="store_true", help=help_text)


def _add_ingest_legal_parser(subparsers: _SubParsers) -> None:
    """Register `ingest-legal` subcommand arguments."""
    ingest_p = subparsers.add_parser("ingest-legal", help="Autonomous TVPL VIP Crawler to Spoke")
    ingest_p.add_argument("url", help="Target TVPL URL or Document Identifier")
    ingest_p.add_argument("--spoke", default=None, help="Path to legal spoke")
    ingest_p.add_argument(
        "-c",
        "--category",
        default="01_vbpl",
        choices=["01_vbpl", "02_qcvn", "03_tcvn"],
        help="Document category",
    )
    ingest_p.add_argument("-t", "--doc-type", "--type", default="vbpl", help="Profile type")
    ingest_p.add_argument("--sync-cloud", action="store_true", help="Trigger cloud sync")
    ingest_p.add_argument("--mock", action="store_true", help="Use mock crawler")
    ingest_p.add_argument("--docx", default=None, help="Path to local DOCX file")
    ingest_p.add_argument("--pdf", default=None, help="Path to local PDF file")
    ingest_p.add_argument("--slug", default=None, help="Explicit canonical document slug")
    ingest_p.add_argument("--cdp-port", default=None, type=int, help="Chrome DevTools port")


def _add_docs_and_skills_parsers(subparsers: _SubParsers) -> None:
    """Register `validate-docs`, `doc-audit`, `validate-skills`, and `compile-catalog`."""
    for cmd_name, help_msg in (
        ("validate-docs", "Validate documentation accuracy and links"),
        ("doc-audit", "Alias for validate-docs (5-axis documentation audit)"),
    ):
        doc_p = subparsers.add_parser(cmd_name, help=help_msg)
        doc_p.add_argument("docs_dir", nargs="?", default=None, help="Markdown directory to audit")
        doc_p.add_argument("--src", default=None, help="Comma-separated source search directories")
        doc_p.add_argument("--fix", action="store_true", help="Auto-fix trivial link issues")
        doc_p.add_argument("--root", default=None, help="Custom project root directory")
        doc_p.add_argument("--changed", action="store_true", help="Only validate changed files")
        doc_p.add_argument(
            "--include-archive", action="store_true", help="Include archive/ directories"
        )

    skills_p = subparsers.add_parser(
        "validate-skills", help="Run 4-gate skill schema, catalog, docs, and hygiene validation"
    )
    skills_p.add_argument("paths", nargs="*", default=[], help="Skill dirs or SKILL.md files")
    skills_p.add_argument("--file", "-f", default=None, help="Validate a single SKILL.md file")
    skills_p.add_argument("--root", default=None, help="Custom project root directory")
    skills_p.add_argument("--strict", action="store_true", help="Treat warnings as hard errors")
    skills_p.add_argument(
        "--enforce-gpi", action="store_true", help="Enforce mandatory GPI metrics (ADR-0057)"
    )
    skills_p.add_argument("--check", action="store_true", help="Verify catalog and docs sync")

    cat_p = subparsers.add_parser(
        "compile-catalog", help="Compile, check, or query catalog.yaml and seam contracts"
    )
    cat_p.add_argument("--check", action="store_true", help="Verify catalog.yaml is in sync")
    cat_p.add_argument("--write", action="store_true", help="Regenerate catalog.yaml on disk")
    cat_p.add_argument("--stdout", action="store_true", help="Print compiled YAML to stdout")
    cat_p.add_argument("--query", "-q", default=None, help="Search seams and skills")
    cat_p.add_argument("--in", dest="in_types", nargs="+", default=None, help="Input types")
    cat_p.add_argument("--out", dest="out_types", nargs="+", default=None, help="Output types")
    cat_p.add_argument("--hardware", default=None, help="Hardware constraint")
    cat_p.add_argument("--json", action="store_true", help="Output JSON receipt")


def _add_governance_misc_parsers(subparsers: _SubParsers) -> None:
    """Register `validate-cross-ref`, `protect-repo`, and `find-seam` subcommands."""
    cross_p = subparsers.add_parser("validate-cross-ref", help="Validate traceability matrix")
    cross_p.add_argument("--matrix", default=".md/data/cross_references.yaml", help="Matrix path")
    cross_p.add_argument("--fix", action="store_true", help="Auto-fix heading anchor drifts")

    protect_p = subparsers.add_parser("protect-repo", help="Automated GitHub repository protection")
    protect_p.add_argument("--repo", "-r", default=None, help="Target repository 'owner/repo'")
    protect_p.add_argument("--branch", "-b", default=None, help="Branch to protect")
    protect_p.add_argument("--checks", "-c", nargs="*", default=None, help="Required CI checks")
    protect_p.add_argument("--approvals", "-a", type=int, default=0, help="Required PR approvals")
    protect_p.add_argument("--ruleset-name", default="Protect Main Branch", help="Ruleset name")
    protect_p.add_argument("--no-dependabot", action="store_true", help="Skip Dependabot")
    protect_p.add_argument("--dry-run", action="store_true", help="Preview planned API calls")

    find_seam_p = subparsers.add_parser("find-seam", help="Search Public Deep Seams (ADR-0061)")
    find_seam_p.add_argument("keyword", nargs="?", default=None, help="Optional search keyword")
    find_seam_p.add_argument("--in", dest="in_types", nargs="+", default=None, help="Input types")
    find_seam_p.add_argument("--out", dest="out_types", nargs="+", default=None, help="Output")
    find_seam_p.add_argument("--hardware", type=str, default=None, help="Hardware constraint")
    find_seam_p.add_argument("--json", action="store_true", help="Output JSON receipt")
    find_seam_p.add_argument("--check", action="store_true", help="Validate seam-contracts.yaml")


def build_parser() -> argparse.ArgumentParser:
    """Build unified argument parser for `ccba-platform`."""
    parser = argparse.ArgumentParser(
        prog="ccba-platform",
        description="CCBA Agent Services Platform — Central Unified CLI Launcher",
    )
    subparsers = parser.add_subparsers(dest="command", help="Platform commands")
    _add_init_spoke_parser(subparsers)
    _add_adopt_and_bootstrap_parsers(subparsers)
    _add_sync_spoke_parser(subparsers)
    _add_ingest_legal_parser(subparsers)
    _add_docs_and_skills_parsers(subparsers)
    _add_governance_misc_parsers(subparsers)
    return parser
