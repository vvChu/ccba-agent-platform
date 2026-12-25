"""PPTX CLI subcommands (`pptx-qa`, `pptx-template`, `pptx-pdf`, `exec-deck`, `source-audit`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def register_pptx_subparsers(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
) -> None:
    """Register all CCBA PPTX executive automation subcommands on the CLI parser."""
    qa_p = subparsers.add_parser(
        "pptx-qa",
        help="Run deterministic OOXML, geometry, title-wrap & CCBA Brand v3.4 QA on a .pptx",
    )
    qa_p.add_argument("input", type=str, help="Path to target .pptx presentation")
    qa_p.add_argument(
        "--no-brand", action="store_true", help="Skip CCBA Brand v3.4 / RULE-6.1 checks"
    )
    qa_p.add_argument(
        "--max-words", type=int, default=None, help="Optional word-count warning limit per slide"
    )
    qa_p.add_argument(
        "--export-pngs", type=str, default=None, help="Optional PNG output dir via PowerPoint COM"
    )
    qa_p.add_argument(
        "--slides",
        type=str,
        default=None,
        help="Comma-separated 1-based slide indices for PNG export",
    )
    qa_p.add_argument("--json", type=str, default=None, help="Optional JSON report output path")

    tpl_p = subparsers.add_parser(
        "pptx-template",
        help="Export CCBA Master Template (.potx), Component Kit (.pptx), 1-click PS1 installer & guide",
    )
    tpl_p.add_argument(
        "-o",
        "--output-dir",
        type=str,
        default="Templates",
        help="Target directory (default: Templates)",
    )
    tpl_p.add_argument(
        "--no-installer", action="store_true", help="Export only .potx and Component Kit"
    )

    pdf_p = subparsers.add_parser(
        "pptx-pdf",
        help="Export a .pptx deck to Presentation PDF or Speaker-Notes PDF via PowerPoint COM",
    )
    pdf_p.add_argument("input", type=str, help="Path to target .pptx presentation")
    pdf_p.add_argument("-o", "--output", type=str, default=None, help="Optional output PDF path")
    pdf_p.add_argument(
        "--with-notes", action="store_true", help="Export Speaker Notes pages instead of slides"
    )

    exec_p = subparsers.add_parser(
        "exec-deck",
        help="Build a CCBA Executive Presentation (.pptx) from a declarative YAML-IR file",
    )
    exec_p.add_argument("config", type=str, help="Path to YAML executive deck specification")
    exec_p.add_argument("-o", "--output", type=str, default=None, help="Optional output .pptx path")
    exec_p.add_argument("--no-qa", action="store_true", help="Skip post-build QA audit")
    exec_p.add_argument("--no-brand", action="store_true", help="Skip CCBA Brand v3.4 checks")
    exec_p.add_argument(
        "--export-pngs", type=str, default=None, help="Optional PNG output dir via PowerPoint COM"
    )
    exec_p.add_argument(
        "--pdf", type=str, default=None, help="Optional PDF output path via PowerPoint COM"
    )
    exec_p.add_argument("--with-notes", action="store_true", help="Export PDF with Speaker Notes")
    exec_p.add_argument("--json", type=str, default=None, help="Optional JSON summary path")

    aud_p = subparsers.add_parser(
        "source-audit",
        help="Phase 1 pre-audit: reconcile table totals & year consistency in .docx / .xlsx reports",
    )
    aud_p.add_argument("input", type=str, help="Path to source .docx or .xlsx report")
    aud_p.add_argument(
        "--target-year",
        type=int,
        default=None,
        help="Expected reporting year for header verification",
    )
    aud_p.add_argument("--json", type=str, default=None, help="Optional JSON audit report path")


def dispatch_pptx_command(args: argparse.Namespace) -> bool:
    """Handle PPTX CLI subcommands; return True if handled."""
    cmd = getattr(args, "command", None)
    if cmd == "pptx-qa":
        _run_pptx_qa(args)
        return True
    if cmd == "pptx-template":
        _run_pptx_template(args)
        return True
    if cmd == "pptx-pdf":
        _run_pptx_pdf(args)
        return True
    if cmd == "exec-deck":
        _run_exec_deck(args)
        return True
    if cmd == "source-audit":
        _run_source_audit(args)
        return True
    return False


def _run_pptx_qa(args: argparse.Namespace) -> None:
    from .pptx import audit_and_validate_pptx, export_slides_com_safe

    report = audit_and_validate_pptx(
        args.input, check_brand=not args.no_brand, max_words_per_slide=args.max_words
    )
    payload = {
        "pptx_path": str(report.pptx_path),
        "passed": report.passed,
        "ooxml_valid": report.ooxml_valid,
        "schema_issues": report.schema_issues,
        "inventory_issue_count": report.inventory_issue_count,
        "brand_issues": report.brand_issues,
        "density_warnings": report.density_warnings,
        "word_counts": report.word_counts,
    }
    if args.export_pngs:
        indices = (
            [int(x.strip()) for x in args.slides.split(",") if x.strip()] if args.slides else None
        )
        pngs = export_slides_com_safe(args.input, args.export_pngs, slide_indices=indices)
        payload["exported_pngs"] = [str(p) for p in pngs]
    if args.json:
        out_j = Path(args.json)
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"OOXML_VALID: {report.ooxml_valid} (schema_issues={len(report.schema_issues)})")
    print(f"INVENTORY_ISSUES: {report.inventory_issue_count}")
    print(f"BRAND_ISSUES: {len(report.brand_issues)}")
    for iss in report.brand_issues[:20]:
        print(f"  [BRAND] {iss}")
    for warn in report.density_warnings[:10]:
        print(f"  [DENSITY] {warn}")
    print(f"OVERALL_QA_PASSED: {report.passed}")
    sys.exit(0 if report.passed else 1)


def _run_pptx_template(args: argparse.Namespace) -> None:
    from .pptx import export_ccba_template_bundle

    results = export_ccba_template_bundle(args.output_dir, include_installer=not args.no_installer)
    print(f"SUCCESS: Exported CCBA Master Template bundle to '{Path(args.output_dir).resolve()}':")
    for key, path in results.items():
        print(f"  - [{key}]: {path}")


def _run_pptx_pdf(args: argparse.Namespace) -> None:
    from .pptx import export_pptx_to_pdf_com

    out_pdf = export_pptx_to_pdf_com(args.input, args.output, with_notes=args.with_notes)
    print(f"SUCCESS: Exported PDF to '{out_pdf}'")


def _run_exec_deck(args: argparse.Namespace) -> None:
    from .pptx import build_exec_deck_from_yaml

    summary = build_exec_deck_from_yaml(
        args.config,
        args.output,
        run_qa=not args.no_qa,
        check_brand=False if args.no_brand else None,
        export_pngs_dir=args.export_pngs,
        export_pdf=args.pdf,
        pdf_with_notes=args.with_notes,
    )
    if args.json:
        out_j = Path(args.json)
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"EXEC_DECK: {summary['pptx_path']} ({summary['slide_count']} slides)")
    if "qa" in summary:
        print(f"OVERALL_QA_PASSED: {summary['qa']['passed']}")
    sys.exit(0 if summary.get("success", False) else 1)


def _run_source_audit(args: argparse.Namespace) -> None:
    from .pptx import audit_source_tables

    report = audit_source_tables(args.input, target_year=args.target_year)
    if args.json:
        out_j = Path(args.json)
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
    print(f"TABLES_SCANNED: {report.tables_scanned} | ISSUES: {len(report.issues)}")
    for iss in report.issues:
        print(f"  [{iss.kind.upper()}] {iss.message}")
    sys.exit(0 if report.clean else 1)
