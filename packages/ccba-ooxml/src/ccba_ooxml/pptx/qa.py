"""Deterministic PPTX Quality Gate & Safe Windows PowerPoint COM Visual Exporter.

Unifies OOXML XSD/relationship validation (`OOXMLValidator`), geometric
overflow/overlap auditing (`extract_text_inventory(issues_only=True)`),
CCBA Brand v3.4 & RULE-6.1 compliance auditing (`check_brand_compliance`),
and stale-cache-safe PNG slide export via Windows PowerPoint COM.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

import re
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pptx import Presentation

from ..unpack import unpack_document
from ..validation import OOXMLValidator
from .inventory import extract_text_inventory, save_inventory

_FORBIDDEN_NAMING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Viện IBST", re.compile(r"\bviện\s+ibst\b", re.IGNORECASE)),
    ("Trung tâm CCBA", re.compile(r"\btrung\s+tâm\s+ccba\b", re.IGNORECASE)),
    ("IBST / CCBA", re.compile(r"\bibst\s*/\s*ccba\b", re.IGNORECASE)),
)
_APPROVED_FONT_PREFIXES = ("segoe ui", "consolas")
_DRIFT_BLUE_HEXES = frozenset({"1E3A8A", "3B82F6"})
_BRIGHT_BLUE_HEX = "0093DD"


@dataclass
class PPTXQAReport:
    """Structured result of deterministic OOXML, geometry, and brand QA."""

    pptx_path: Path
    ooxml_valid: bool
    schema_issues: list[str] = field(default_factory=list)
    inventory_issue_count: int = 0
    inventory_issues: dict[str, dict[str, Any]] = field(default_factory=dict)
    brand_issues: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """Return True only when schema, geometry, and brand checks are all clean."""
        return self.ooxml_valid and self.inventory_issue_count == 0 and len(self.brand_issues) == 0


def _audit_text_frame_brand(slide_num: int, text_frame: Any, issues: list[str]) -> None:
    """Inspect a single shape or cell text frame for RULE-6.1, font, and palette issues."""
    full_text = text_frame.text or ""
    for label, pattern in _FORBIDDEN_NAMING_PATTERNS:
        if pattern.search(full_text):
            issues.append(f"Slide {slide_num:02d}: RULE-6.1 forbidden naming '{label}'")

    for para in text_frame.paragraphs:
        for run in para.runs:
            txt = run.text.strip()
            if not txt:
                continue
            fname = run.font.name
            if fname and not fname.lower().startswith(_APPROVED_FONT_PREFIXES):
                issues.append(f"Slide {slide_num:02d}: non-brand font '{fname}' on '{txt[:24]}'")
            if run.font.color and run.font.color.type is not None:
                try:
                    rgb_hex = str(run.font.color.rgb).upper()
                except AttributeError:
                    rgb_hex = ""
                if rgb_hex in _DRIFT_BLUE_HEXES:
                    issues.append(
                        f"Slide {slide_num:02d}: legacy Tailwind color '#{rgb_hex}' "
                        f"(use Brand v3.4 '#363883' or '#005A9C')"
                    )
                elif rgb_hex == _BRIGHT_BLUE_HEX and txt.lower() != "better":
                    issues.append(
                        f"Slide {slide_num:02d}: WCAG AA violation '#0093DD' used on "
                        f"non-slogan text '{txt[:24]}' (use '#005A9C')"
                    )


def check_brand_compliance(pptx_path: str | Path) -> list[str]:
    """Audit a PPTX deck against CCBA Brand v3.4 and RULE-6.1 naming invariants.

    Enforces 4 deterministic checks across all text shapes and table cells:
    1. Forbidden RULE-6.1 naming (`Viện IBST`, `Trung tâm CCBA`, `IBST / CCBA`).
    2. Approved font families (`Segoe UI*` and `Consolas`).
    3. WCAG AA guard: `#0093DD` text allowed exclusively on the slogan word `Better`.
    4. No legacy Tailwind blue drift (`#1E3A8A`, `#3B82F6`).
    """
    target = Path(pptx_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"PPTX file not found: {target}")

    prs = Presentation(str(target))
    issues: list[str] = []
    for s_idx, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            if shape.has_text_frame:
                _audit_text_frame_brand(s_idx, shape.text_frame, issues)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        _audit_text_frame_brand(s_idx, cell.text_frame, issues)
    return issues


def audit_and_validate_pptx(
    pptx_path: str | Path,
    *,
    inventory_output: str | Path | None = None,
    check_brand: bool = True,
) -> PPTXQAReport:
    """Run OOXML schema validation, geometry audit, and optional CCBA brand audit.

    Args:
        pptx_path: Path to the target `.pptx` file.
        inventory_output: Optional path to persist `issues_only=True` inventory JSON.
        check_brand: Enforce CCBA Brand v3.4 & RULE-6.1 compliance (default True;
            pass False for non-CCBA external decks).

    Returns:
        Structured ``PPTXQAReport`` summarizing schema, layout, and brand diagnostics.
    """
    target = Path(pptx_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"PPTX file not found: {target}")

    tmp_dir = Path(tempfile.mkdtemp(prefix="ccba_pptx_qa_"))
    try:
        unpack_document(target, tmp_dir)
        val_report = OOXMLValidator(tmp_dir, target, verbose=False).validate_report()
        schema_issues = [
            f"[{iss.severity}] {iss.file_path}: {iss.message}" for iss in val_report.issues
        ]
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    inv_data = extract_text_inventory(target, issues_only=True)
    if inventory_output is not None:
        save_inventory(inv_data, Path(inventory_output))

    issues_dict: dict[str, dict[str, Any]] = {
        s_key: {sh_key: sh_val.to_dict() for sh_key, sh_val in shapes.items()}
        for s_key, shapes in inv_data.items()
    }
    issue_count = sum(len(shapes) for shapes in inv_data.values())
    brand_issues = check_brand_compliance(target) if check_brand else []
    return PPTXQAReport(
        pptx_path=target,
        ooxml_valid=val_report.is_valid,
        schema_issues=schema_issues,
        inventory_issue_count=issue_count,
        inventory_issues=issues_dict,
        brand_issues=brand_issues,
    )


def export_slides_com_safe(
    pptx_path: str | Path,
    output_dir: str | Path,
    *,
    slide_indices: Sequence[int] | None = None,
    width: int = 1280,
    height: int = 720,
) -> list[Path]:
    """Export PPTX slides to PNG via Windows PowerPoint COM using a temp copy.

    Copying the source `.pptx` to an isolated temporary file prevents PowerPoint
    from returning a stale cached presentation if the user currently has the
    target file open in the desktop UI.
    """
    try:
        import win32com.client  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "pywin32 (win32com.client) is required for PowerPoint COM export on Windows."
        ) from exc

    target = Path(pptx_path).resolve()
    if not target.is_file():
        raise FileNotFoundError(f"PPTX file not found: {target}")

    out_path = Path(output_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="ccba_pptx_com_"))
    tmp_copy = tmp_dir / f"qa_copy_{target.name}"
    shutil.copy2(target, tmp_copy)

    exported: list[Path] = []
    ppt_app = win32com.client.Dispatch("PowerPoint.Application")
    pres = ppt_app.Presentations.Open(
        str(tmp_copy), ReadOnly=True, Untitled=False, WithWindow=False
    )
    try:
        total = int(pres.Slides.Count)
        indices = list(slide_indices) if slide_indices is not None else list(range(1, total + 1))
        for idx in indices:
            if idx < 1 or idx > total:
                raise IndexError(f"Slide index {idx} out of range 1..{total}")
            png_file = out_path / f"slide_{idx:02d}.png"
            pres.Slides(idx).Export(str(png_file), "PNG", width, height)
            exported.append(png_file)
    finally:
        try:
            pres.Close()
        except Exception:  # noqa: BLE001 — PowerPoint COM may block Close when modal dialog is open
            pass
        shutil.rmtree(tmp_dir, ignore_errors=True)
    return exported
