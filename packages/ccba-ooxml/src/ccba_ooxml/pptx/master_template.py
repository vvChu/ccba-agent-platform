"""CCBA Official Master PowerPoint Template (.potx) Builder, Loader & Component Kit.

Provides a single source of truth for both human PowerPoint authors and AI
automation pipelines (`ccba-ooxml`).

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

from ._master_layouts import CCBA_LAYOUT_NAMES, CCBALayout, _build_layout_xml
from ._master_xml import (
    _NS_A,
    _NS_R,
    _patch_content_types,
    _patch_rels_xml,
    _patch_slide_master_xml,
    _patch_theme_xml,
    _swap_zip_main_content_type,
)
from .executive import (
    EXEC_BODY,
    EXEC_CHROME,
    EXEC_DARK,
    EXEC_MUTED,
    EXEC_NAVY,
    FONT_EXEC_BLACK,
    FONT_EXEC_REG,
    FONT_EXEC_SEMI,
    append_ooxml_bullet,
)
from .templates import SLIDE_HEIGHT_16_9, SLIDE_WIDTH_16_9, get_logo_asset_path

MASTER_TEMPLATE_FILENAME = "CCBA_Master_Template_v3.4.potx"


def _create_master_pptx_bytes(
    logo_path: Path | None = None, include_starter_cover: bool = True
) -> bytes:
    """Construct the raw `.pptx` bytes containing the CCBA Master Theme and 10 Layouts."""
    resolved_logo = logo_path or get_logo_asset_path("logo_ccba_full.png")
    if resolved_logo is None or not resolved_logo.exists():
        raise FileNotFoundError("Bundled logo_ccba_full.png not found for CCBA Master Template.")

    base = Presentation()
    base.slide_width = SLIDE_WIDTH_16_9
    base.slide_height = SLIDE_HEIGHT_16_9
    base_buf = io.BytesIO()
    base.save(base_buf)

    patched_buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(base_buf.getvalue()), "r") as zin:
        with zipfile.ZipFile(patched_buf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                fn = item.filename
                if fn in (
                    "ppt/slideLayouts/slideLayout11.xml",
                    "ppt/slideLayouts/_rels/slideLayout11.xml.rels",
                ):
                    continue
                data = zin.read(fn)
                if fn == "ppt/theme/theme1.xml":
                    data = _patch_theme_xml(data)
                elif fn == "ppt/slideMasters/slideMaster1.xml":
                    data = _patch_slide_master_xml(data, logo_rel_id="rId13")
                elif fn == "ppt/slideMasters/_rels/slideMaster1.xml.rels":
                    data = _patch_rels_xml(data, add_logo_id="rId13", drop_rid="rId11")
                elif fn == "ppt/slideLayouts/_rels/slideLayout2.xml.rels":
                    data = _patch_rels_xml(data, add_logo_id="rId2")
                elif fn.startswith("ppt/slideLayouts/slideLayout") and fn.endswith(".xml"):
                    idx = int(fn.rsplit("slideLayout", 1)[1].split(".", 1)[0]) - 1
                    data = _build_layout_xml(idx)
                elif fn == "[Content_Types].xml":
                    data = _patch_content_types(data, as_potx=False)
                zout.writestr(item, data)
            zout.writestr("ppt/media/image1.png", resolved_logo.read_bytes())

    if not include_starter_cover:
        return patched_buf.getvalue()

    prs = Presentation(io.BytesIO(patched_buf.getvalue()))
    cover = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_COVER])
    _set_ph_text(
        cover,
        13,
        "BÁO CÁO / TRÌNH BÀY CCBA",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(cover, 14, "THÁNG MM NĂM YYYY  ·  HÀ NỘI", 15.0, EXEC_MUTED, FONT_EXEC_SEMI, True)
    _set_ph_text(cover, 0, "TIÊU ĐỀ BÁO CÁO / HỘI NGHỊ", 44.0, EXEC_NAVY, FONT_EXEC_BLACK, False)
    _set_ph_text(
        cover,
        1,
        "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)\nViện Khoa học Công nghệ Xây dựng (IBST)",
        18.0,
        EXEC_DARK,
        FONT_EXEC_SEMI,
        True,
    )
    final_buf = io.BytesIO()
    prs.save(final_buf)
    return final_buf.getvalue()


def _set_ph_text(
    slide: Any,
    idx: int,
    text: str,
    size_pt: float,
    color: RGBColor,
    font_name: str = FONT_EXEC_REG,
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> None:
    """Populate a layout placeholder by `idx` with explicit brand typography (no bullets)."""
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            tf = ph.text_frame
            tf.clear()
            for line_idx, line in enumerate(text.split("\n")):
                p = append_ooxml_bullet(
                    tf,
                    [(line, size_pt, color, font_name, bold)],
                    bullet_char=None,
                    space_after=4.0,
                    align=align,
                    first=(line_idx == 0),
                )
                p_pr = p._p.get_or_add_pPr()
                p_pr.append(etree.Element(f"{{{_NS_A}}}buNone"))
            return


def _set_ph_card_bullets(
    slide: Any,
    idx: int,
    heading: str,
    items: tuple[str, ...],
    *,
    heading_color: RGBColor = EXEC_NAVY,
    body_size: float = 13.0,
) -> None:
    """Populate a card placeholder with a bold non-bullet heading and native OOXML bullets."""
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            tf = ph.text_frame
            tf.clear()
            p0 = append_ooxml_bullet(
                tf,
                [(heading, body_size, heading_color, FONT_EXEC_SEMI, True)],
                bullet_char=None,
                space_after=8.0,
                first=True,
            )
            p0._p.get_or_add_pPr().append(etree.Element(f"{{{_NS_A}}}buNone"))
            for item in items:
                append_ooxml_bullet(
                    tf,
                    [(item, body_size, EXEC_BODY, FONT_EXEC_REG, False)],
                    bullet_char="•",
                    bullet_color=heading_color,
                    space_after=6.0,
                )
            return


def get_master_template_path() -> Path | None:
    """Return the path to the bundled `CCBA_Master_Template_v3.4.potx` asset if present."""
    pkg_dir = Path(__file__).resolve().parent.parent
    candidate = pkg_dir / "templates" / "assets" / MASTER_TEMPLATE_FILENAME
    return candidate if candidate.is_file() else None


def build_ccba_master_template(
    output_path: str | Path,
    *,
    logo_path: str | Path | None = None,
    include_starter_cover: bool = True,
) -> Path:
    """Generate the official `CCBA_Master_Template_v3.4.potx` (or `.pptx`) file."""
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    pptx_bytes = _create_master_pptx_bytes(
        logo_path=Path(logo_path) if logo_path else None,
        include_starter_cover=include_starter_cover,
    )
    payload = (
        _swap_zip_main_content_type(pptx_bytes, as_potx=True)
        if target.suffix.lower() == ".potx"
        else pptx_bytes
    )
    target.write_bytes(payload)
    return target


def load_ccba_master_template(
    template_path: str | Path | None = None,
    *,
    keep_starter_slide: bool = False,
) -> Any:
    """Load `CCBA_Master_Template_v3.4.potx` into a `python-pptx` `Presentation`.

    Handles `.potx` -> `.pptx` Content-Type normalization in memory and optionally
    strips the starter cover slide cleanly so scripts start from `0` slides while
    retaining the full CCBA Theme, Slide Master chrome, and all 10 Slide Layouts.
    """
    src = Path(template_path) if template_path else get_master_template_path()
    if src is not None and src.is_file():
        raw = src.read_bytes()
        pptx_bytes = (
            _swap_zip_main_content_type(raw, as_potx=False)
            if src.suffix.lower() == ".potx"
            else raw
        )
    else:
        pptx_bytes = _create_master_pptx_bytes(include_starter_cover=keep_starter_slide)

    prs = Presentation(io.BytesIO(pptx_bytes))
    if not keep_starter_slide and len(prs.slides) > 0:
        sld_id_lst = prs.slides._sldIdLst
        for sld_id in list(sld_id_lst):
            r_id = sld_id.get(f"{{{_NS_R}}}id")
            if r_id:
                prs.part.drop_rel(r_id)
            sld_id_lst.remove(sld_id)
    return prs


def build_ccba_component_kit(
    output_path: str | Path,
    *,
    template_path: str | Path | None = None,
) -> Path:
    """Build the 12-slide `CCBA_Component_Kit_v3.4.pptx` built atop the Master Template."""
    from ._component_kit import build_ccba_component_kit as _build_kit

    return _build_kit(output_path, template_path=template_path)


__all__ = [
    "CCBA_LAYOUT_NAMES",
    "CCBALayout",
    "MASTER_TEMPLATE_FILENAME",
    "build_ccba_component_kit",
    "build_ccba_master_template",
    "get_master_template_path",
    "load_ccba_master_template",
]
