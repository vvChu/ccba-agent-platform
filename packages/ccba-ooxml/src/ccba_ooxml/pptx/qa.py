"""Deterministic PPTX Quality Gate & Safe Windows PowerPoint COM Visual Exporter.

Unifies OOXML XSD/relationship validation (`OOXMLValidator`), geometric
overflow/overlap auditing (`extract_text_inventory(issues_only=True)`), and
stale-cache-safe PNG slide export via Windows PowerPoint COM.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..unpack import unpack_document
from ..validation import OOXMLValidator
from .inventory import extract_text_inventory, save_inventory


@dataclass
class PPTXQAReport:
    """Structured result of deterministic OOXML + geometric inventory QA."""

    pptx_path: Path
    ooxml_valid: bool
    schema_issues: list[str] = field(default_factory=list)
    inventory_issue_count: int = 0
    inventory_issues: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        """Return True only when both schema validation and geometry audit are clean."""
        return self.ooxml_valid and self.inventory_issue_count == 0


def audit_and_validate_pptx(
    pptx_path: str | Path,
    *,
    inventory_output: str | Path | None = None,
) -> PPTXQAReport:
    """Run OOXML schema validation and geometric overflow/overlap audit on a PPTX file.

    Args:
        pptx_path: Path to the target `.pptx` file.
        inventory_output: Optional path to persist `issues_only=True` inventory JSON.

    Returns:
        Structured ``PPTXQAReport`` summarizing schema and layout diagnostics.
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
    return PPTXQAReport(
        pptx_path=target,
        ooxml_valid=val_report.is_valid,
        schema_issues=schema_issues,
        inventory_issue_count=issue_count,
        inventory_issues=issues_dict,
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

    Args:
        pptx_path: Source `.pptx` file path.
        output_dir: Destination folder for rendered PNG files.
        slide_indices: Optional 1-based slide numbers to export; exports all if None.
        width: Output PNG width in pixels (default 1280).
        height: Output PNG height in pixels (default 720).

    Returns:
        List of exported PNG file paths in slide order.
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
