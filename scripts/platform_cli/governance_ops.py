"""Governance, validation, catalog, and seam-query handlers for `ccba-platform`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parents[2]


def handle_validate_docs(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Dispatch `validate-docs` (and alias `doc-audit`) to `DocumentAuditor`."""
    from scripts.doc_auditor import DocumentAuditor

    root = Path(args.root) if getattr(args, "root", None) else hub_root
    auditor = DocumentAuditor(project_root=root)
    cli_args: list[str] = []
    if getattr(args, "docs_dir", None):
        cli_args.append(str(args.docs_dir))
    if getattr(args, "src", None):
        cli_args.extend(["--src", str(args.src)])
    if getattr(args, "fix", False):
        cli_args.append("--fix")
    if getattr(args, "changed", False):
        cli_args.append("--changed")
    if getattr(args, "include_archive", False):
        cli_args.append("--include-archive")
    cli_args.extend(["--root", str(root)])
    return int(auditor.run_docs_validation_cli(cli_args))


def _build_validate_skills_argv(args: argparse.Namespace) -> list[str]:
    """Build argv for `DocumentAuditor.run_skills_validation_cli` from parsed args."""
    cli_args: list[str] = []
    if getattr(args, "file", None):
        cli_args.extend(["--file", str(args.file)])
    if getattr(args, "strict", False):
        cli_args.append("--strict")
    if getattr(args, "enforce_gpi", False):
        cli_args.append("--enforce-gpi")
    if getattr(args, "check", False):
        cli_args.append("--check")
    cli_args.extend(str(p) for p in (getattr(args, "paths", None) or ()))
    return cli_args


def _fail_skill_gate(title: str, detail: str, hint: str) -> int:
    """Emit standard `[ERROR]` + `[INFO]` remediation hint matching `validate_skills.py`."""
    print(f"\n[ERROR] {title}:\n  {detail}\n\n[INFO] {hint}", file=sys.stderr)
    return 1


def handle_validate_skills(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Run the 4-gate skill validation pipeline mirroring `scripts/validate_skills.py`."""
    from scripts.doc_auditor import DocumentAuditor
    from scripts.governance.audit_skills_hygiene import check_skills_hygiene
    from scripts.governance.compile_catalog import check_catalog_in_sync
    from scripts.governance.compile_skills_docs import check_skills_docs_in_sync

    project_root = Path(args.root) if getattr(args, "root", None) else hub_root
    auditor = DocumentAuditor(project_root=project_root)
    exit_code = int(auditor.run_skills_validation_cli(_build_validate_skills_argv(args)))
    if exit_code != 0:
        return exit_code

    in_sync, msg = check_catalog_in_sync(project_root)
    if not in_sync:
        return _fail_skill_gate(
            "[Catalog Compiler] catalog.yaml is OUT OF SYNC with frontmatters",
            msg,
            "Run 'python scripts/governance/compile_catalog.py' to regenerate catalog.yaml.",
        )

    docs_in_sync, docs_msg = check_skills_docs_in_sync(project_root)
    if not docs_in_sync:
        return _fail_skill_gate(
            "[Skills Docs Compiler] Documentation/Web assets are OUT OF SYNC with SKILL.md",
            docs_msg,
            "Run 'python scripts/governance/compile_skills_docs.py --write' to regenerate.",
        )

    hygiene_ok, hygiene_msg = check_skills_hygiene(
        project_root, target_path=getattr(args, "file", None)
    )
    if not hygiene_ok:
        return _fail_skill_gate(
            "[Skills Hygiene Auditor] Skill hygiene violations detected",
            hygiene_msg,
            "Run 'python scripts/governance/audit_skills_hygiene.py' for full diagnostic report.",
        )
    return 0


def handle_compile_catalog(args: argparse.Namespace) -> int:
    """Delegate `compile-catalog` subcommand to `scripts.governance.compile_catalog.main`."""
    from scripts.governance.compile_catalog import main as compile_catalog_main

    cli_args: list[str] = []
    if getattr(args, "check", False):
        cli_args.append("--check")
    if getattr(args, "stdout", False):
        cli_args.append("--stdout")
    if getattr(args, "query", None) is not None:
        cli_args.extend(["--query", str(args.query)])
    if getattr(args, "in_types", None):
        cli_args.extend(["--in", *[str(x) for x in args.in_types]])
    if getattr(args, "out_types", None):
        cli_args.extend(["--out", *[str(x) for x in args.out_types]])
    if getattr(args, "hardware", None):
        cli_args.extend(["--hardware", str(args.hardware)])
    if getattr(args, "json", False):
        cli_args.append("--json")
    if getattr(args, "write", False):
        cli_args.append("--write")
    return int(compile_catalog_main(cli_args))


def handle_validate_cross_ref(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Dispatch `validate-cross-ref` subcommand."""
    from scripts.governance.cross_ref_validator import validate_cross_references

    return validate_cross_references(
        yaml_path=Path(args.matrix), project_root=hub_root, auto_fix=args.fix
    )


def handle_protect_repo(args: argparse.Namespace) -> int:
    """Dispatch `protect-repo` subcommand."""
    from scripts.governance.protect_repo import protect_repository

    return protect_repository(
        args.repo,
        args.branch,
        args.checks,
        args.approvals,
        args.no_dependabot,
        args.ruleset_name,
        args.dry_run,
    )


def handle_find_seam(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Dispatch `find-seam` subcommand (ADR-0061)."""
    if getattr(args, "check", False):
        from scripts.governance.compile_catalog import validate_seam_contracts

        errors = validate_seam_contracts(hub_root=hub_root)
        for err in errors:
            print(f"❌ {err}", file=sys.stderr)
        if not errors:
            print("✅ [OK] seam-contracts.yaml is valid.")
        return 1 if errors else 0

    from scripts.governance.compile_catalog import query_seam_contracts

    cwd = Path.cwd()
    has_local = (cwd / ".agents" / "cache" / "hub-catalog").exists() or (
        cwd / "seam-contracts.yaml"
    ).exists()
    exit_code, _ = query_seam_contracts(
        cwd if has_local else hub_root,
        args.in_types,
        args.out_types,
        args.hardware,
        args.keyword,
        args.json,
    )
    return exit_code
