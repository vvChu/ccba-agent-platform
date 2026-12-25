"""Declarative YAML-IR Executive Deck Builder (`ccba-ooxml exec-deck`).

Separates report content/metrics (`.yaml`) cleanly from slide layout code,
compiling directly onto `CCBA_Master_Template_v3.4.potx` with automatic slide
numbering, Speaker Notes, native editable charts/tables, and deterministic QA.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from ._exec_deck_render import (
    render_agenda,
    render_browser_showcase,
    render_chart_focus,
    render_chevrons,
    render_closing,
    render_cover,
    render_four_grid,
    render_kpi_cards,
    render_photo_gallery,
    render_section_divider,
    render_table_focus,
    render_two_column,
)
from .deck_builder import _save_presentation_safe
from .master_template import load_ccba_master_template
from .qa import (
    PPTXQAReport,
    audit_and_validate_pptx,
    export_pptx_to_pdf_com,
    export_slides_com_safe,
)

SUPPORTED_SLIDE_TYPES: frozenset[str] = frozenset(
    {
        "cover",
        "section_divider",
        "agenda",
        "kpi_cards",
        "chart_focus",
        "table_focus",
        "two_column",
        "four_grid",
        "chevrons",
        "browser_showcase",
        "photo_gallery",
        "closing",
    }
)


def _render_slide(
    prs: Any,
    slide_cfg: dict[str, Any],
    page_num: int,
    footer_default: str,
    base_dir: Path,
) -> Any:
    """Dispatch a single YAML slide dictionary to its executive renderer."""
    s_type = str(slide_cfg.get("type", "")).strip().lower()
    if s_type not in SUPPORTED_SLIDE_TYPES:
        raise ValueError(
            f"Slide {page_num:02d}: unsupported slide type '{s_type}'. "
            f"Expected one of: {sorted(SUPPORTED_SLIDE_TYPES)}"
        )

    if s_type == "cover":
        slide = render_cover(prs, slide_cfg, page_num, footer_default)
    elif s_type == "section_divider":
        slide = render_section_divider(prs, slide_cfg, page_num, footer_default)
    elif s_type == "agenda":
        slide = render_agenda(prs, slide_cfg, page_num, footer_default)
    elif s_type == "kpi_cards":
        slide = render_kpi_cards(prs, slide_cfg, page_num, footer_default)
    elif s_type == "chart_focus":
        slide = render_chart_focus(prs, slide_cfg, page_num, footer_default)
    elif s_type == "table_focus":
        slide = render_table_focus(prs, slide_cfg, page_num, footer_default)
    elif s_type == "two_column":
        slide = render_two_column(prs, slide_cfg, page_num, footer_default)
    elif s_type == "four_grid":
        slide = render_four_grid(prs, slide_cfg, page_num, footer_default)
    elif s_type == "chevrons":
        slide = render_chevrons(prs, slide_cfg, page_num, footer_default)
    elif s_type == "browser_showcase":
        slide = render_browser_showcase(prs, slide_cfg, page_num, footer_default, base_dir)
    elif s_type == "photo_gallery":
        slide = render_photo_gallery(prs, slide_cfg, page_num, footer_default)
    else:
        slide = render_closing(prs, slide_cfg, page_num, footer_default)

    notes = slide_cfg.get("speaker_notes")
    if notes and hasattr(slide, "notes_slide"):
        slide.notes_slide.notes_text_frame.text = str(notes).strip()
    return slide


def build_exec_deck_from_yaml(
    yaml_path: str | Path,
    output_path: str | Path | None = None,
    *,
    template_path: str | Path | None = None,
    run_qa: bool = True,
    check_brand: bool | None = None,
    export_pngs_dir: str | Path | None = None,
    export_pdf: str | Path | None = None,
    pdf_with_notes: bool = False,
) -> dict[str, Any]:
    """Compile a CCBA Executive Deck YAML specification into a native `.pptx`.

    Args:
        yaml_path: Path to the YAML deck IR file.
        output_path: Target `.pptx` output path (defaults to `<yaml_stem>.pptx`).
        template_path: Optional override `.potx` path (defaults to bundled CCBA Master).
        run_qa: Run `audit_and_validate_pptx()` after build (default True).
        check_brand: Override `meta.check_brand` from YAML when set explicitly.
        export_pngs_dir: Optional directory to export slide PNGs via PowerPoint COM.
        export_pdf: Optional PDF output path via PowerPoint COM.
        pdf_with_notes: When `export_pdf` is set, export Speaker Notes pages.

    Returns:
        Structured summary dictionary containing `pptx_path`, `slide_count`, and QA details.
    """
    cfg_file = Path(yaml_path).resolve()
    if not cfg_file.is_file():
        raise FileNotFoundError(f"YAML deck spec not found: {cfg_file}")

    raw = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("slides"), list):
        raise ValueError("Exec-deck YAML must be a mapping containing a 'slides' list.")

    meta = raw.get("meta", {}) if isinstance(raw.get("meta"), dict) else {}
    footer_default = str(meta.get("footer_default", "IBST · CCBA"))
    enforce_brand = bool(meta.get("check_brand", True)) if check_brand is None else check_brand

    prs = load_ccba_master_template(template_path, keep_starter_slide=False)
    slides_cfg: list[dict[str, Any]] = raw["slides"]
    for idx, slide_cfg in enumerate(slides_cfg, start=1):
        _render_slide(prs, slide_cfg, idx, footer_default, cfg_file.parent)

    target = Path(output_path) if output_path else cfg_file.with_suffix(".pptx")
    target.parent.mkdir(parents=True, exist_ok=True)
    saved_path = _save_presentation_safe(prs, target)

    summary: dict[str, Any] = {
        "success": True,
        "pptx_path": str(saved_path),
        "slide_count": len(slides_cfg),
    }
    if run_qa:
        report: PPTXQAReport = audit_and_validate_pptx(saved_path, check_brand=enforce_brand)
        summary["qa"] = {
            "passed": report.passed,
            "ooxml_valid": report.ooxml_valid,
            "schema_issues": report.schema_issues,
            "inventory_issue_count": report.inventory_issue_count,
            "brand_issues": report.brand_issues,
            "word_counts": report.word_counts,
        }
        summary["success"] = report.passed

    if export_pngs_dir is not None:
        pngs = export_slides_com_safe(saved_path, export_pngs_dir)
        summary["exported_pngs"] = [str(p) for p in pngs]
    if export_pdf is not None:
        pdf_out = export_pptx_to_pdf_com(saved_path, export_pdf, with_notes=pdf_with_notes)
        summary["pdf_path"] = str(pdf_out)
    return summary


__all__ = [
    "SUPPORTED_SLIDE_TYPES",
    "build_exec_deck_from_yaml",
]
