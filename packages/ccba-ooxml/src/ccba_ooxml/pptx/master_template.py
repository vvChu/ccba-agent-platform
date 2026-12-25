"""CCBA Official Master PowerPoint Template (.potx) Builder, Loader & Component Kit.

Provides a single source of truth for both human PowerPoint authors and AI
automation pipelines (`ccba-ooxml`):
- Genuine OOXML Theme (`CCBA Brand v3.4` color scheme + `Segoe UI` font scheme)
- Locked Slide Master chrome (IBST-BIM logo, top-right red rule, bottom hairline,
  centered tri-color slogan `Smarter · Faster · Better`, native Footer & Slide Number)
- 10 named Slide Layouts (`01_Title_Cover` through `10_Blank_Chrome`), including
  a full-bleed `#363883` `02_Section_Divider_Dark` layout
- Runtime loader (`load_ccba_master_template`) that reads `.potx` seamlessly into
  `python-pptx` by normalizing `[Content_Types].xml` in memory
- 12-slide `CCBA_Component_Kit_v3.4.pptx` builder for quick human copy-paste

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

import io
import zipfile
from enum import IntEnum
from pathlib import Path
from typing import Any

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from .deck_builder import _save_presentation_safe
from .executive import (
    EXEC_BLUE,
    EXEC_BODY,
    EXEC_BORDER,
    EXEC_CARD,
    EXEC_CHROME,
    EXEC_DARK,
    EXEC_GREEN,
    EXEC_LINE,
    EXEC_MUTED,
    EXEC_NAVY,
    EXEC_RED,
    EXEC_SOFT_GRAY,
    EXEC_WHITE,
    FONT_EXEC_BLACK,
    FONT_EXEC_REG,
    FONT_EXEC_SEMI,
    ChartSeriesSpec,
    GalleryTileSpec,
    add_executive_chrome,
    add_native_chart,
    add_photo_gallery_grid,
    append_ooxml_bullet,
)
from .templates import (
    SLIDE_HEIGHT_16_9,
    SLIDE_WIDTH_16_9,
    get_logo_asset_path,
)

MASTER_TEMPLATE_FILENAME = "CCBA_Master_Template_v3.4.potx"
_CT_PPTX_MAIN = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
_CT_POTX_MAIN = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"

_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"
_IMG_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
_EMU_PER_IN = 914400

_THEME_COLORS: dict[str, str] = {
    "dk1": "111827",
    "lt1": "FFFFFF",
    "dk2": "363883",
    "lt2": "F9FAFB",
    "accent1": "363883",
    "accent2": "DA251C",
    "accent3": "005A9C",
    "accent4": "0093DD",
    "accent5": "16A34A",
    "accent6": "D97706",
    "hlink": "005A9C",
    "folHlink": "363883",
}


class CCBALayout(IntEnum):
    """Canonical 0-indexed Slide Layout positions inside `CCBA_Master_Template_v3.4.potx`."""

    TITLE_COVER = 0
    SECTION_DIVIDER_DARK = 1
    TITLE_AND_CONTENT = 2
    TWO_COLUMN_SPLIT = 3
    THREE_COLUMN_KPI = 4
    DATA_AND_CHART_FOCUS = 5
    IMAGE_DEMO_SHOWCASE = 6
    FOUR_GRID_PILLARS = 7
    CLOSING_SLOGAN = 8
    BLANK_CHROME = 9


CCBA_LAYOUT_NAMES: tuple[str, ...] = (
    "01_Title_Cover",
    "02_Section_Divider_Dark",
    "03_Title_and_Content",
    "04_Two_Column_Split",
    "05_Three_Column_KPI",
    "06_Data_and_Chart_Focus",
    "07_Image_and_Demo_Showcase",
    "08_Four_Grid_Pillars",
    "09_Closing_Slogan",
    "10_Blank_Chrome",
)


def _emu(inches: float) -> str:
    """Convert inches to an OOXML integer EMU string."""
    return str(int(round(inches * _EMU_PER_IN)))


def _el(ns: str, tag: str, **attrib: str) -> etree._Element:
    """Create an lxml element in namespace `ns`."""
    return etree.Element(f"{{{ns}}}{tag}", attrib)


def _sub(parent: etree._Element, ns: str, tag: str, **attrib: str) -> etree._Element:
    """Append a child lxml element in namespace `ns`."""
    return etree.SubElement(parent, f"{{{ns}}}{tag}", attrib)


def _build_rect_xml(
    shape_id: int,
    name: str,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_hex: str,
    *,
    rounded: bool = False,
    border_hex: str | None = None,
) -> etree._Element:
    """Build a static rectangle `<p:sp>` element for Slide Master / Layout graphics."""
    sp = _el(_NS_P, "sp")
    nv = _sub(sp, _NS_P, "nvSpPr")
    _sub(nv, _NS_P, "cNvPr", id=str(shape_id), name=name)
    _sub(nv, _NS_P, "cNvSpPr")
    _sub(nv, _NS_P, "nvPr")

    sp_pr = _sub(sp, _NS_P, "spPr")
    xfrm = _sub(sp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x=_emu(x), y=_emu(y))
    _sub(xfrm, _NS_A, "ext", cx=_emu(w), cy=_emu(h))
    prst = _sub(sp_pr, _NS_A, "prstGeom", prst="roundRect" if rounded else "rect")
    av = _sub(prst, _NS_A, "avLst")
    if rounded:
        _sub(av, _NS_A, "gd", name="adj", fmla="val 12000")
    sf = _sub(sp_pr, _NS_A, "solidFill")
    _sub(sf, _NS_A, "srgbClr", val=fill_hex)
    ln = _sub(sp_pr, _NS_A, "ln", w="12700")
    if border_hex:
        lsf = _sub(ln, _NS_A, "solidFill")
        _sub(lsf, _NS_A, "srgbClr", val=border_hex)
    else:
        _sub(ln, _NS_A, "noFill")

    tx = _sub(sp, _NS_P, "txBody")
    _sub(tx, _NS_A, "bodyPr", rtlCol="0", anchor="ctr")
    _sub(tx, _NS_A, "lstStyle")
    _sub(tx, _NS_A, "p")
    return sp


def _build_pic_xml(
    shape_id: int, name: str, rel_id: str, x: float, y: float, w: float, h: float
) -> etree._Element:
    """Build a `<p:pic>` element referencing an embedded media relationship."""
    pic = _el(_NS_P, "pic")
    nv = _sub(pic, _NS_P, "nvPicPr")
    _sub(nv, _NS_P, "cNvPr", id=str(shape_id), name=name)
    c_pic = _sub(nv, _NS_P, "cNvPicPr")
    _sub(c_pic, _NS_A, "picLocks", noChangeAspect="1")
    _sub(nv, _NS_P, "nvPr")

    bf = _sub(pic, _NS_P, "blipFill")
    blip = _sub(bf, _NS_A, "blip")
    blip.set(f"{{{_NS_R}}}embed", rel_id)
    stretch = _sub(bf, _NS_A, "stretch")
    _sub(stretch, _NS_A, "fillRect")

    sp_pr = _sub(pic, _NS_P, "spPr")
    xfrm = _sub(sp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x=_emu(x), y=_emu(y))
    _sub(xfrm, _NS_A, "ext", cx=_emu(w), cy=_emu(h))
    prst = _sub(sp_pr, _NS_A, "prstGeom", prst="rect")
    _sub(prst, _NS_A, "avLst")
    return pic


def _build_static_textbox_xml(
    shape_id: int,
    name: str,
    x: float,
    y: float,
    w: float,
    h: float,
    runs: list[tuple[str, int, str, str, bool]],
    *,
    align: str = "ctr",
) -> etree._Element:
    """Build a static styled `<p:sp>` textbox with multi-color runs."""
    sp = _el(_NS_P, "sp")
    nv = _sub(sp, _NS_P, "nvSpPr")
    _sub(nv, _NS_P, "cNvPr", id=str(shape_id), name=name)
    _sub(nv, _NS_P, "cNvSpPr", txBox="1")
    _sub(nv, _NS_P, "nvPr")

    sp_pr = _sub(sp, _NS_P, "spPr")
    xfrm = _sub(sp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x=_emu(x), y=_emu(y))
    _sub(xfrm, _NS_A, "ext", cx=_emu(w), cy=_emu(h))
    prst = _sub(sp_pr, _NS_A, "prstGeom", prst="rect")
    _sub(prst, _NS_A, "avLst")
    _sub(sp_pr, _NS_A, "noFill")

    tx = _sub(sp, _NS_P, "txBody")
    _sub(tx, _NS_A, "bodyPr", wrap="square", lIns="0", tIns="0", rIns="0", bIns="0", anchor="ctr")
    _sub(tx, _NS_A, "lstStyle")
    p = _sub(tx, _NS_A, "p")
    _sub(p, _NS_A, "pPr", algn=align)
    for text, sz_hundredths, color_hex, font_name, bold in runs:
        r = _sub(p, _NS_A, "r")
        rpr = _sub(
            r,
            _NS_A,
            "rPr",
            lang="vi-VN",
            sz=str(sz_hundredths),
            b="1" if bold else "0",
            dirty="0",
        )
        sf = _sub(rpr, _NS_A, "solidFill")
        _sub(sf, _NS_A, "srgbClr", val=color_hex)
        _sub(rpr, _NS_A, "latin", typeface=font_name)
        t = _sub(r, _NS_A, "t")
        t.text = text
    return sp


def _build_placeholder_xml(
    shape_id: int,
    name: str,
    ph_type: str | None,
    ph_idx: int | None,
    x: float,
    y: float,
    w: float,
    h: float,
    prompt: str,
    *,
    sz: int = 1400,
    color_hex: str = "4B5563",
    font_name: str = FONT_EXEC_REG,
    bold: bool = False,
    align: str = "l",
    anchor: str = "t",
    bullet: bool = False,
    card_bg: str | None = None,
    card_border: str | None = None,
    is_slidenum: bool = False,
) -> etree._Element:
    """Build a fully styled `<p:sp>` placeholder for Slide Layouts & Slide Master."""
    sp = _el(_NS_P, "sp")
    nv = _sub(sp, _NS_P, "nvSpPr")
    _sub(nv, _NS_P, "cNvPr", id=str(shape_id), name=name)
    c_sp = _sub(nv, _NS_P, "cNvSpPr")
    _sub(c_sp, _NS_A, "spLocks", noGrp="1")
    nv_pr = _sub(nv, _NS_P, "nvPr")
    ph_attrib: dict[str, str] = {}
    if ph_type:
        ph_attrib["type"] = ph_type
    if ph_idx is not None:
        ph_attrib["idx"] = str(ph_idx)
    _sub(nv_pr, _NS_P, "ph", **ph_attrib)

    sp_pr = _sub(sp, _NS_P, "spPr")
    xfrm = _sub(sp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x=_emu(x), y=_emu(y))
    _sub(xfrm, _NS_A, "ext", cx=_emu(w), cy=_emu(h))
    prst = _sub(sp_pr, _NS_A, "prstGeom", prst="rect")
    _sub(prst, _NS_A, "avLst")
    if card_bg:
        sf = _sub(sp_pr, _NS_A, "solidFill")
        _sub(sf, _NS_A, "srgbClr", val=card_bg)
    if card_border:
        ln = _sub(sp_pr, _NS_A, "ln", w="12700")
        lsf = _sub(ln, _NS_A, "solidFill")
        _sub(lsf, _NS_A, "srgbClr", val=card_border)

    ins = "146304" if card_bg else "36576"
    tx = _sub(sp, _NS_P, "txBody")
    _sub(tx, _NS_A, "bodyPr", wrap="square", lIns=ins, tIns=ins, rIns=ins, bIns=ins, anchor=anchor)
    lst = _sub(tx, _NS_A, "lstStyle")
    lvl1 = _sub(lst, _NS_A, "lvl1pPr", algn=align)
    if bullet:
        lvl1.set("marL", "228600")
        lvl1.set("indent", "-228600")
        bclr = _sub(lvl1, _NS_A, "buClr")
        _sub(bclr, _NS_A, "srgbClr", val="363883")
        _sub(lvl1, _NS_A, "buChar", char="•")
    else:
        _sub(lvl1, _NS_A, "buNone")
    def_rpr = _sub(lvl1, _NS_A, "defRPr", sz=str(sz), b="1" if bold else "0")
    dsf = _sub(def_rpr, _NS_A, "solidFill")
    _sub(dsf, _NS_A, "srgbClr", val=color_hex)
    _sub(def_rpr, _NS_A, "latin", typeface=font_name)

    p = _sub(tx, _NS_A, "p")
    _sub(p, _NS_A, "pPr", lvl="0", algn=align)
    if is_slidenum:
        fld = _sub(p, _NS_A, "fld", id="{C1FF6DA9-008F-8B48-92A6-B652298478BF}", type="slidenum")
        rpr = _sub(fld, _NS_A, "rPr", lang="vi-VN", sz=str(sz), b="1" if bold else "0")
        fsf = _sub(rpr, _NS_A, "solidFill")
        _sub(fsf, _NS_A, "srgbClr", val=color_hex)
        _sub(rpr, _NS_A, "latin", typeface=font_name)
        t = _sub(fld, _NS_A, "t")
        t.text = "‹#›"
    else:
        r = _sub(p, _NS_A, "r")
        rpr = _sub(r, _NS_A, "rPr", lang="vi-VN", sz=str(sz), b="1" if bold else "0")
        rsf = _sub(rpr, _NS_A, "solidFill")
        _sub(rsf, _NS_A, "srgbClr", val=color_hex)
        _sub(rpr, _NS_A, "latin", typeface=font_name)
        t = _sub(r, _NS_A, "t")
        t.text = prompt
    return sp


def _patch_theme_xml(raw_xml: bytes) -> bytes:
    """Apply CCBA Brand v3.4 color scheme and Segoe UI Vietnamese font scheme."""
    root = etree.fromstring(raw_xml)
    root.set("name", "CCBA Brand v3.4")

    clr = root.find(f".//{{{_NS_A}}}clrScheme")
    if clr is not None:
        clr.set("name", "CCBA Brand v3.4")
        for key, hex_val in _THEME_COLORS.items():
            node = clr.find(f"{{{_NS_A}}}{key}")
            if node is not None:
                node.clear()
                _sub(node, _NS_A, "srgbClr", val=hex_val)

    fnt = root.find(f".//{{{_NS_A}}}fontScheme")
    if fnt is not None:
        fnt.set("name", "CCBA Segoe UI")
        for branch in ("majorFont", "minorFont"):
            node = fnt.find(f"{{{_NS_A}}}{branch}")
            if node is None:
                continue
            latin = node.find(f"{{{_NS_A}}}latin")
            if latin is not None:
                latin.set("typeface", FONT_EXEC_REG)
            for script_el in node.findall(f"{{{_NS_A}}}font"):
                if script_el.get("script") == "Viet":
                    script_el.set("typeface", FONT_EXEC_REG)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _patch_slide_master_xml(raw_xml: bytes, logo_rel_id: str) -> bytes:
    """Customize Slide Master chrome, default text styles, and remove layout 11."""
    root = etree.fromstring(raw_xml)
    c_sld = root.find(f"{{{_NS_P}}}cSld")
    assert c_sld is not None
    c_sld.set("name", "CCBA Executive v3.4")

    sp_tree = c_sld.find(f"{{{_NS_P}}}spTree")
    assert sp_tree is not None
    for child in list(sp_tree)[2:]:
        sp_tree.remove(child)

    # Fixed Master Chrome (locked in Normal View, inherited by all light layouts)
    sp_tree.append(_build_pic_xml(2, "IBST-BIM Logo", logo_rel_id, 0.167, 0.167, 1.009, 0.550))
    sp_tree.append(_build_rect_xml(3, "Header Red Rule", 11.404, 0.74, 1.20, 0.028, "DA251C"))
    sp_tree.append(_build_rect_xml(4, "Footer Hairline", 0.729, 6.82, 11.875, 0.015, "E5E7EB"))
    sp_tree.append(
        _build_static_textbox_xml(
            5,
            "CCBA Tri-Color Slogan",
            5.05,
            6.91,
            3.25,
            0.30,
            [
                ("Smarter", 900, "363883", FONT_EXEC_SEMI, True),
                ("  ·  ", 900, "9CA3AF", FONT_EXEC_SEMI, True),
                ("Faster", 900, "DA251C", FONT_EXEC_SEMI, True),
                ("  ·  ", 900, "9CA3AF", FONT_EXEC_SEMI, True),
                ("Better", 900, "0093DD", FONT_EXEC_SEMI, True),
            ],
            align="ctr",
        )
    )
    sp_tree.append(
        _build_placeholder_xml(
            6,
            "Master Title",
            "title",
            None,
            0.729,
            0.98,
            11.875,
            0.62,
            "Tiêu đề chuẩn CCBA",
            sz=3000,
            color_hex="363883",
            font_name=FONT_EXEC_BLACK,
        )
    )
    sp_tree.append(
        _build_placeholder_xml(
            7,
            "Master Body",
            "body",
            1,
            0.729,
            2.16,
            11.875,
            4.44,
            "Nội dung chuẩn CCBA",
            sz=1400,
            color_hex="4B5563",
            bullet=True,
        )
    )
    sp_tree.append(
        _build_placeholder_xml(
            8,
            "Footer Placeholder",
            "ftr",
            11,
            0.729,
            6.92,
            4.25,
            0.30,
            "IBST · CCBA",
            sz=860,
            color_hex="9CA3AF",
            font_name=FONT_EXEC_SEMI,
            anchor="ctr",
        )
    )
    sp_tree.append(
        _build_placeholder_xml(
            9,
            "Slide Number Placeholder",
            "sldNum",
            12,
            11.804,
            6.88,
            0.80,
            0.34,
            "‹#›",
            sz=1200,
            color_hex="111827",
            font_name=FONT_EXEC_SEMI,
            bold=True,
            align="r",
            anchor="ctr",
            is_slidenum=True,
        )
    )

    # Remove unused 11th layout reference from sldLayoutIdLst
    id_lst = root.find(f"{{{_NS_P}}}sldLayoutIdLst")
    if id_lst is not None:
        for item in list(id_lst):
            if item.get(f"{{{_NS_R}}}id") == "rId11":
                id_lst.remove(item)

    # Set CCBA Segoe UI default styles in txStyles
    tx_styles = root.find(f"{{{_NS_P}}}txStyles")
    if tx_styles is not None:
        for def_rpr in tx_styles.findall(f".//{{{_NS_A}}}defRPr"):
            for tag in ("latin", "ea", "cs"):
                f_el = def_rpr.find(f"{{{_NS_A}}}{tag}")
                if f_el is not None and f_el.get("typeface", "").startswith("+"):
                    f_el.set("typeface", FONT_EXEC_REG)
        for bu_fnt in tx_styles.findall(f".//{{{_NS_A}}}buFont"):
            bu_fnt.set("typeface", FONT_EXEC_REG)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _new_layout_shell(
    name: str,
    layout_type: str = "cust",
    *,
    show_master_sp: bool = True,
    bg_hex: str | None = None,
) -> tuple[etree._Element, etree._Element]:
    """Create a clean XSD-compliant `<p:sldLayout>` shell returning `(root, spTree)`."""
    attrib = {"type": layout_type, "preserve": "1"}
    if not show_master_sp:
        attrib["showMasterSp"] = "0"
    nsmap = {"a": _NS_A, "r": _NS_R, "p": _NS_P}
    root = etree.Element(f"{{{_NS_P}}}sldLayout", attrib=attrib, nsmap=nsmap)
    c_sld = _sub(root, _NS_P, "cSld", name=name)
    if bg_hex:
        bg = _sub(c_sld, _NS_P, "bg")
        bg_pr = _sub(bg, _NS_P, "bgPr")
        sf = _sub(bg_pr, _NS_A, "solidFill")
        _sub(sf, _NS_A, "srgbClr", val=bg_hex)
        _sub(bg_pr, _NS_A, "effectLst")
    sp_tree = _sub(c_sld, _NS_P, "spTree")
    nv_grp = _sub(sp_tree, _NS_P, "nvGrpSpPr")
    _sub(nv_grp, _NS_P, "cNvPr", id="1", name="")
    _sub(nv_grp, _NS_P, "cNvGrpSpPr")
    _sub(nv_grp, _NS_P, "nvPr")
    grp_pr = _sub(sp_tree, _NS_P, "grpSpPr")
    xfrm = _sub(grp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x="0", y="0")
    _sub(xfrm, _NS_A, "ext", cx="0", cy="0")
    _sub(xfrm, _NS_A, "chOff", x="0", y="0")
    _sub(xfrm, _NS_A, "chExt", cx="0", cy="0")
    clr_ovr = _sub(root, _NS_P, "clrMapOvr")
    _sub(clr_ovr, _NS_A, "masterClrMapping")
    return root, sp_tree


def _append_standard_header(
    sp_tree: etree._Element, start_id: int = 2, *, include_title: bool = True
) -> int:
    """Append Kicker, Title, Subtitle, Footer, and Slide Number placeholders."""
    nid = start_id
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Kicker",
            "body",
            13,
            7.604,
            0.44,
            5.00,
            0.28,
            "PHẦN · NHÃN CHƯƠNG",
            sz=1050,
            color_hex="9CA3AF",
            font_name=FONT_EXEC_SEMI,
            bold=True,
            align="r",
            anchor="ctr",
        )
    )
    nid += 1
    if include_title:
        sp_tree.append(
            _build_placeholder_xml(
                nid,
                "Title",
                "title",
                None,
                0.729,
                0.98,
                11.875,
                0.62,
                "Nhập tiêu đề chính của slide",
                sz=3000,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
            )
        )
        nid += 1
        sp_tree.append(
            _build_placeholder_xml(
                nid,
                "Subtitle",
                "body",
                14,
                0.729,
                1.62,
                11.875,
                0.38,
                "Nhập 01 dòng tóm tắt thông điệp chính của slide.",
                sz=1400,
                color_hex="4B5563",
            )
        )
        nid += 1
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Footer",
            "ftr",
            11,
            0.729,
            6.92,
            4.25,
            0.30,
            "IBST · CCBA",
            sz=860,
            color_hex="9CA3AF",
            font_name=FONT_EXEC_SEMI,
            anchor="ctr",
        )
    )
    nid += 1
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Slide Number",
            "sldNum",
            12,
            11.804,
            6.88,
            0.80,
            0.34,
            "‹#›",
            sz=1200,
            color_hex="111827",
            font_name=FONT_EXEC_SEMI,
            bold=True,
            align="r",
            anchor="ctr",
            is_slidenum=True,
        )
    )
    return nid + 1


def _build_layout_xml(index: int) -> bytes:
    """Generate the exact OOXML bytes for one of the 10 canonical CCBA layouts."""
    if index == CCBALayout.TITLE_COVER:
        root, tree = _new_layout_shell("01_Title_Cover", "title")
        nid = _append_standard_header(tree, include_title=False)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Date & Location",
                "body",
                14,
                0.729,
                1.75,
                8.00,
                0.42,
                "THÁNG 12 NĂM 2026  ·  HÀ NỘI",
                sz=1500,
                color_hex="6B7280",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Cover Title",
                "ctrTitle",
                None,
                0.729,
                2.25,
                11.875,
                1.90,
                "TIÊU ĐỀ BÁO CÁO CHÍNH",
                sz=4400,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
            )
        )
        tree.append(
            _build_rect_xml(nid + 2, "Cover Navy Accent", 0.729, 4.32, 1.15, 0.085, "363883")
        )
        tree.append(
            _build_placeholder_xml(
                nid + 3,
                "Cover Subtitle",
                "subTitle",
                1,
                0.729,
                4.62,
                11.00,
                1.20,
                "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)\nViện Khoa học Công nghệ Xây dựng (IBST)",
                sz=1800,
                color_hex="111827",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
    elif index == CCBALayout.SECTION_DIVIDER_DARK:
        root, tree = _new_layout_shell(
            "02_Section_Divider_Dark", "secHead", show_master_sp=False, bg_hex="363883"
        )
        tree.append(
            _build_rect_xml(2, "Logo Badge BG", 0.729, 0.48, 1.38, 0.76, "FFFFFF", rounded=True)
        )
        tree.append(_build_pic_xml(3, "IBST-BIM Logo", "rId2", 0.915, 0.585, 1.009, 0.550))
        tree.append(_build_rect_xml(4, "Section Red Bar", 0.729, 4.46, 1.15, 0.085, "DA251C"))
        tree.append(_build_rect_xml(5, "Section Cyan Bar", 1.879, 4.46, 0.95, 0.085, "0093DD"))
        tree.append(_build_rect_xml(6, "Dark Footer Rule", 0.729, 6.82, 11.875, 0.015, "005A9C"))
        tree.append(
            _build_placeholder_xml(
                7,
                "Section Kicker",
                "body",
                13,
                0.729,
                1.82,
                8.00,
                0.48,
                "PHẦN I · CHƯƠNG TRỌNG TÂM",
                sz=1500,
                color_hex="93C5FD",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
        tree.append(
            _build_placeholder_xml(
                8,
                "Section Title",
                "title",
                None,
                0.729,
                2.38,
                11.875,
                1.92,
                "Tiêu Đề Phần Chuyển Chương",
                sz=4400,
                color_hex="FFFFFF",
                font_name=FONT_EXEC_BLACK,
            )
        )
        tree.append(
            _build_placeholder_xml(
                9,
                "Section Summary",
                "body",
                1,
                0.729,
                4.78,
                10.50,
                1.20,
                "Tóm tắt ngắn gọn 1–2 dòng định hướng nội dung của phần tiếp theo.",
                sz=1600,
                color_hex="BFDBFE",
            )
        )
        tree.append(
            _build_placeholder_xml(
                10,
                "Footer Dark",
                "ftr",
                11,
                0.729,
                6.92,
                5.00,
                0.30,
                "IBST · CCBA",
                sz=860,
                color_hex="BFDBFE",
                font_name=FONT_EXEC_SEMI,
                anchor="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                11,
                "Slide Number Dark",
                "sldNum",
                12,
                11.804,
                6.88,
                0.80,
                0.34,
                "‹#›",
                sz=1200,
                color_hex="FFFFFF",
                font_name=FONT_EXEC_SEMI,
                bold=True,
                align="r",
                anchor="ctr",
                is_slidenum=True,
            )
        )
    elif index == CCBALayout.TITLE_AND_CONTENT:
        root, tree = _new_layout_shell("03_Title_and_Content", "obj")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Main Content",
                None,
                1,
                0.729,
                2.16,
                11.875,
                4.44,
                "Nhập nội dung, bảng hoặc biểu đồ...",
                sz=1400,
                color_hex="4B5563",
                bullet=True,
            )
        )
    elif index == CCBALayout.TWO_COLUMN_SPLIT:
        root, tree = _new_layout_shell("04_Two_Column_Split", "twoObj")
        nid = _append_standard_header(tree)
        for idx, x in enumerate((0.729, 6.854), start=1):
            tree.append(
                _build_placeholder_xml(
                    nid + idx - 1,
                    f"Column {idx}",
                    None,
                    idx,
                    x,
                    2.16,
                    5.75,
                    4.44,
                    f"Nội dung cột {idx}...",
                    sz=1350,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
    elif index == CCBALayout.THREE_COLUMN_KPI:
        root, tree = _new_layout_shell("05_Three_Column_KPI", "cust")
        nid = _append_standard_header(tree)
        for idx, (x, top_hex) in enumerate(
            ((0.729, "363883"), (4.792, "DA251C"), (8.854, "005A9C")), start=1
        ):
            tree.append(_build_rect_xml(nid, f"Card {idx} Top Bar", x, 2.18, 3.75, 0.08, top_hex))
            nid += 1
            tree.append(
                _build_placeholder_xml(
                    nid,
                    f"KPI Card {idx}",
                    None,
                    idx,
                    x,
                    2.26,
                    3.75,
                    4.34,
                    f"Thẻ KPI / Trụ cột {idx}...",
                    sz=1300,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
            nid += 1
    elif index == CCBALayout.DATA_AND_CHART_FOCUS:
        root, tree = _new_layout_shell("06_Data_and_Chart_Focus", "objTx")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Key Insights",
                "body",
                1,
                0.729,
                2.16,
                4.45,
                4.44,
                "Điểm nhấn số liệu & phân tích...",
                sz=1350,
                color_hex="4B5563",
                bullet=True,
                card_bg="F9FAFB",
                card_border="E5E7EB",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Chart or Table Area",
                None,
                2,
                5.45,
                2.16,
                7.15,
                4.44,
                "Chèn biểu đồ hoặc bảng dữ liệu...",
                sz=1300,
                color_hex="6B7280",
            )
        )
    elif index == CCBALayout.IMAGE_DEMO_SHOWCASE:
        root, tree = _new_layout_shell("07_Image_and_Demo_Showcase", "picTx")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Showcase Notes",
                "body",
                1,
                0.729,
                2.16,
                4.25,
                4.44,
                "Mô tả tính năng, ảnh công trình hoặc giao diện hệ thống...",
                sz=1300,
                color_hex="4B5563",
                bullet=True,
                card_bg="F9FAFB",
                card_border="E5E7EB",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Showcase Picture",
                "pic",
                2,
                5.22,
                2.16,
                7.38,
                4.44,
                "Bấm để chèn hình ảnh / ảnh màn hình",
                sz=1300,
                color_hex="6B7280",
                align="ctr",
                anchor="ctr",
                card_bg="F3F4F6",
                card_border="D1D5DB",
            )
        )
    elif index == CCBALayout.FOUR_GRID_PILLARS:
        root, tree = _new_layout_shell("08_Four_Grid_Pillars", "cust")
        nid = _append_standard_header(tree)
        quads = (
            (1, 0.729, 2.16, "363883"),
            (2, 6.854, 2.16, "DA251C"),
            (3, 0.729, 4.46, "005A9C"),
            (4, 6.854, 4.46, "16A34A"),
        )
        for q_idx, x, y, top_hex in quads:
            tree.append(_build_rect_xml(nid, f"Grid {q_idx} Top Bar", x, y, 5.75, 0.065, top_hex))
            nid += 1
            tree.append(
                _build_placeholder_xml(
                    nid,
                    f"Grid Card {q_idx}",
                    "body",
                    q_idx,
                    x,
                    y + 0.065,
                    5.75,
                    2.05,
                    f"Nội dung nhóm 0{q_idx}...",
                    sz=1250,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
            nid += 1
    elif index == CCBALayout.CLOSING_SLOGAN:
        root, tree = _new_layout_shell("09_Closing_Slogan", "title")
        nid = _append_standard_header(tree, include_title=False)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Closing Headline",
                "ctrTitle",
                None,
                0.729,
                1.95,
                11.875,
                2.05,
                "TRÂN TRỌNG CẢM ƠN",
                sz=4800,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
                align="ctr",
                anchor="ctr",
            )
        )
        tree.append(_build_rect_xml(nid + 1, "Slogan Bar Navy", 5.77, 4.24, 0.60, 0.08, "363883"))
        tree.append(_build_rect_xml(nid + 2, "Slogan Bar Red", 6.37, 4.24, 0.60, 0.08, "DA251C"))
        tree.append(_build_rect_xml(nid + 3, "Slogan Bar Bright", 6.97, 4.24, 0.60, 0.08, "0093DD"))
        tree.append(
            _build_static_textbox_xml(
                nid + 4,
                "Closing Tri-Color Slogan",
                0.729,
                4.52,
                11.875,
                0.55,
                [
                    ("SMARTER", 2000, "363883", FONT_EXEC_BLACK, False),
                    ("  ·  ", 2000, "9CA3AF", FONT_EXEC_SEMI, True),
                    ("FASTER", 2000, "DA251C", FONT_EXEC_BLACK, False),
                    ("  ·  ", 2000, "9CA3AF", FONT_EXEC_SEMI, True),
                    ("BETTER", 2000, "0093DD", FONT_EXEC_BLACK, False),
                ],
                align="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 5,
                "Closing Unit Info",
                "subTitle",
                1,
                0.729,
                5.18,
                11.875,
                0.90,
                "TRUNG TÂM TƯ VẤN VÀ ỨNG DỤNG BIM TRONG XÂY DỰNG (CCBA) — VIỆN KHCN XÂY DỰNG",
                sz=1250,
                color_hex="6B7280",
                font_name=FONT_EXEC_SEMI,
                align="ctr",
            )
        )
    else:  # CCBALayout.BLANK_CHROME
        root, tree = _new_layout_shell("10_Blank_Chrome", "blank")
        tree.append(
            _build_placeholder_xml(
                2,
                "Footer",
                "ftr",
                11,
                0.729,
                6.92,
                4.25,
                0.30,
                "IBST · CCBA",
                sz=860,
                color_hex="9CA3AF",
                font_name=FONT_EXEC_SEMI,
                anchor="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                3,
                "Slide Number",
                "sldNum",
                12,
                11.804,
                6.88,
                0.80,
                0.34,
                "‹#›",
                sz=1200,
                color_hex="111827",
                font_name=FONT_EXEC_SEMI,
                bold=True,
                align="r",
                anchor="ctr",
                is_slidenum=True,
            )
        )

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _patch_rels_xml(
    raw_xml: bytes, *, add_logo_id: str | None = None, drop_rid: str | None = None
) -> bytes:
    """Update a `.rels` XML part to attach the shared logo image or prune a layout rel."""
    root = etree.fromstring(raw_xml)
    if drop_rid:
        for rel in list(root):
            if rel.get("Id") == drop_rid:
                root.remove(rel)
    if add_logo_id:
        _sub(
            root,
            _NS_REL,
            "Relationship",
            Id=add_logo_id,
            Type=_IMG_REL_TYPE,
            Target="../media/image1.png",
        )
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _patch_content_types(raw_xml: bytes, *, as_potx: bool = False) -> bytes:
    """Update `[Content_Types].xml`: ensure PNG default, drop layout 11, toggle `.potx` type."""
    root = etree.fromstring(raw_xml)
    has_png = any(el.tag == f"{{{_NS_CT}}}Default" and el.get("Extension") == "png" for el in root)
    if not has_png:
        root.insert(0, _el(_NS_CT, "Default", Extension="png", ContentType="image/png"))
    for el in list(root):
        if el.get("PartName") == "/ppt/slideLayouts/slideLayout11.xml":
            root.remove(el)
        elif el.get("PartName") == "/ppt/presentation.xml":
            el.set("ContentType", _CT_POTX_MAIN if as_potx else _CT_PPTX_MAIN)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _swap_zip_main_content_type(raw_bytes: bytes, *, as_potx: bool) -> bytes:
    """Return a ZIP payload with `/ppt/presentation.xml` Content-Type toggled cleanly."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zin:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "[Content_Types].xml":
                    data = _patch_content_types(data, as_potx=as_potx)
                zout.writestr(item, data)
    return out.getvalue()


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


def _add_card_box(slide: Any, x: float, y: float, w: float, h: float, accent: RGBColor) -> Any:
    """Add a standard light card with top color accent stripe."""
    card = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = EXEC_CARD
    card.line.color.rgb = EXEC_BORDER
    card.line.width = Pt(1.0)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()
    return card


def _add_section_divider(prs: Any, kicker: str, title: str, summary: str) -> Any:
    """Add a full-bleed `#363883` dark section divider slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.SECTION_DIVIDER_DARK])
    _set_ph_text(s, 13, kicker.upper(), 15.0, RGBColor(0x93, 0xC5, 0xFD), FONT_EXEC_SEMI, True)
    _set_ph_text(s, 0, title, 44.0, EXEC_WHITE, FONT_EXEC_BLACK, False)
    _set_ph_text(s, 1, summary, 16.0, RGBColor(0xBF, 0xDB, 0xFE), FONT_EXEC_REG, False)
    return s


def _add_kit_sample_slides(prs: Any) -> None:
    """Populate the 12 reusable showcase slides inside the CCBA Component Kit."""
    # 01 Cover
    s1 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_COVER])
    _set_ph_text(
        s1,
        13,
        "CCBA MASTER COMPONENT KIT v3.4",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s1,
        14,
        "BỘ THƯ VIỆN COMPONENT MẪU  ·  CHUẨN NHẬN DIỆN v3.4",
        15.0,
        EXEC_MUTED,
        FONT_EXEC_SEMI,
        True,
    )
    _set_ph_text(
        s1,
        0,
        "CCBA SLIDE COMPONENT KIT\n& MASTER TEMPLATE v3.4",
        42.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s1,
        1,
        "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)\nViện Khoa học Công nghệ Xây dựng (IBST)",
        18.0,
        EXEC_DARK,
        FONT_EXEC_SEMI,
        True,
    )

    # 02 Section Divider Dark
    _add_section_divider(
        prs,
        "PHẦN I · MẪU CHUYỂN CHƯƠNG NỀN ĐẬM",
        "Nhịp Nghỉ Thị Giác\nCho Báo Cáo Quản Trị",
        "Sử dụng Layout 02_Section_Divider_Dark giữa các chương lớn để người nghe định vị mạch trình bày.",
    )

    # 03 Standard Title & Content
    s3 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_AND_CONTENT])
    _set_ph_text(
        s3,
        13,
        "LAYOUT 03 · NỘI DUNG TIÊU CHUẨN",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s3, 0, "Nguyên Tắc Trình Bày Chuẩn CCBA Brand v3.4", 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False
    )
    _set_ph_text(
        s3,
        14,
        "Mỗi slide tập trung 01 thông điệp chính, bảng màu chuẩn #363883 / #005A9C / #DA251C và font Segoe UI.",
        14.0,
        EXEC_BODY,
    )
    for ph in s3.placeholders:
        if ph.placeholder_format.idx == 1:
            ph.text_frame.clear()
            for i, (lead, txt) in enumerate(
                (
                    (
                        "Màu chủ đạo (#363883): ",
                        "Tiêu đề, khung dữ liệu chính và sắc xanh đồng nhất với logo IBST-BIM.",
                    ),
                    (
                        "Xanh UI chuẩn WCAG AA (#005A9C): ",
                        "Dùng cho nhãn phụ, liên kết và thẻ thứ cấp trên nền sáng.",
                    ),
                    (
                        "Đỏ nhấn (#DA251C) & Xanh sáng (#0093DD): ",
                        "Đỏ nhấn chỉ tiêu nổi bật; #0093DD chỉ dùng cho đồ họa và chữ Better.",
                    ),
                    (
                        "Danh xưng chuẩn RULE-6.1: ",
                        "Dùng IBST và CCBA độc lập theo quy chuẩn, không lặp thừa tiền tố hành chính.",
                    ),
                )
            ):
                append_ooxml_bullet(
                    ph.text_frame,
                    [
                        (lead, 14.0, EXEC_DARK, FONT_EXEC_SEMI, True),
                        (txt, 14.0, EXEC_BODY, FONT_EXEC_REG, False),
                    ],
                    bullet_color=EXEC_NAVY,
                    space_after=10.0,
                    first=(i == 0),
                )

    # 04 Two-Column Split
    s4 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TWO_COLUMN_SPLIT])
    _set_ph_text(
        s4,
        13,
        "LAYOUT 04 · CHIA HAI CỘT 50/50",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s4, 0, "Bố Cục So Sánh & Phân Tích Hai Cột", 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False
    )
    _set_ph_text(
        s4,
        14,
        "Phù hợp cho cấu trúc Hiện trạng vs Đề xuất, Tổ chức bộ máy hoặc Phân tích hai nhóm nội dung.",
        14.0,
        EXEC_BODY,
    )
    _set_ph_card_bullets(
        s4,
        1,
        "CỘT TRÁI — ĐIỂM NHẤN HIỆN TRẠNG",
        (
            "Trình bày 3–4 ý súc tích.",
            "Mỗi ý ≤ 2 dòng để giữ khoảng trắng thoáng.",
            "Ưu tiên con số thực chứng.",
        ),
        heading_color=EXEC_NAVY,
        body_size=13.5,
    )
    _set_ph_card_bullets(
        s4,
        2,
        "CỘT PHẢI — GIẢI PHÁP / HÀNH ĐỘNG",
        (
            "Đối chiếu trực tiếp với cột bên trái.",
            "Gắn mốc thời gian và đơn vị chủ trì.",
            "Dễ dàng dán bảng hoặc biểu đồ vào khung.",
        ),
        heading_color=EXEC_RED,
        body_size=13.5,
    )

    # 05 Three-Column KPI Dashboard
    s5 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s5,
        "LAYOUT 05 · KPI DASHBOARD",
        "Mẫu Dashboard 03 Thẻ Chỉ Số Chính (KPI)",
        "COMPONENT KIT · KPI CARDS",
        5,
        subtitle="Sao chép cụm 3 thẻ KPI chuẩn màu CCBA cho trang tổng quan tài chính hoặc tiến độ dự án.",
        master_backed=True,
    )
    for x, acc, lbl, val, delta in (
        (0.729, EXEC_NAVY, "CHỈ TIÊU 01 · KÝ MỚI", "143,9 Tỷ", "▲  200,4% Kế hoạch năm"),
        (4.792, EXEC_GREEN, "CHỈ TIÊU 02 · THỰC HIỆN", "74,4 Tỷ", "▲  103,6% Kế hoạch giao"),
        (8.854, EXEC_RED, "CHỈ TIÊU 03 · TIỀN VỀ", "75,9 Tỷ", "▲  102,0% Doanh thu"),
    ):
        _add_card_box(s5, x, 2.30, 3.75, 3.40, acc)
        tb = s5.shapes.add_textbox(Inches(x + 0.22), Inches(2.58), Inches(3.31), Inches(2.90))
        tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            tb.text_frame,
            [(lbl, 10.5, EXEC_MUTED, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=10.0,
            first=True,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(val, 38.0, acc, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=8.0,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(delta, 12.5, acc, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=0.0,
        )

    # 06 Native Chart Focus
    s6 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s6,
        "LAYOUT 06 · BIỂU ĐỒ NATIVE",
        "Mẫu Biểu Đồ Cột Ghép Sửa Trực Tiếp Trong PowerPoint",
        "COMPONENT KIT · NATIVE CHARTS",
        6,
        subtitle="Mọi số liệu biểu đồ đều là native OOXML — nhấp chuột phải -> Edit Data để thay số liệu nhanh.",
        master_backed=True,
    )
    _add_card_box(s6, 0.729, 2.20, 4.40, 4.32, EXEC_NAVY)
    tb6 = s6.shapes.add_textbox(Inches(0.95), Inches(2.48), Inches(3.95), Inches(3.85))
    tb6.text_frame.word_wrap = True
    append_ooxml_bullet(
        tb6.text_frame,
        [("CÁCH DÙNG BIỂU ĐỒ MẪU", 11.0, EXEC_NAVY, FONT_EXEC_SEMI, True)],
        bullet_char=None,
        space_after=10.0,
        first=True,
    )
    append_ooxml_bullet(
        tb6.text_frame,
        [
            (
                "Bấm phải vào biểu đồ → chọn Edit Data để cập nhật bảng Excel nhúng.",
                13.0,
                EXEC_BODY,
                FONT_EXEC_REG,
                False,
            )
        ],
        bullet_color=EXEC_NAVY,
        space_after=10.0,
    )
    append_ooxml_bullet(
        tb6.text_frame,
        [
            (
                "Nhãn số liệu trên đỉnh cột đã bật sẵn (showVal=1), không bị ẩn khi trình chiếu.",
                13.0,
                EXEC_BODY,
                FONT_EXEC_REG,
                False,
            )
        ],
        bullet_color=EXEC_NAVY,
        space_after=0.0,
    )
    add_native_chart(
        s6,
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        5.42,
        2.20,
        7.18,
        4.32,
        ["2023", "2024", "2025", "2026"],
        [
            ChartSeriesSpec("Ký mới", (37.0, 50.0, 128.3, 143.9), color=EXEC_NAVY),
            ChartSeriesSpec("Thực hiện", (27.4, 44.6, 77.3, 74.4), color=EXEC_BLUE),
        ],
        show_legend=True,
    )

    # 07 Table + Doughnut Mix
    s7 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s7,
        "LAYOUT 06B · BẢNG & CƠ CẤU",
        "Mẫu Bảng Số Liệu Chuẩn CCBA (#363883)",
        "COMPONENT KIT · NATIVE TABLE",
        7,
        subtitle="Header nền #363883 chữ trắng, dòng xen kẽ sáng #F9FAFB và dòng tổng cộng nổi bật.",
        master_backed=True,
    )
    tbl = s7.shapes.add_table(5, 4, Inches(0.729), Inches(2.26), Inches(11.875), Inches(3.60)).table
    rows = [
        ("Hạng mục / Nhóm dịch vụ", "Kế hoạch", "Thực hiện", "Tỷ lệ đạt"),
        ("Tư vấn Giám sát & QLDA", "25,00", "30,27", "121,1%"),
        ("Tư vấn Thiết kế", "22,00", "20,85", "94,8%"),
        ("Tư vấn BIM & Chuyển đổi số", "0,80", "4,16", "520,2%"),
        ("TỔNG CỘNG MẪU", "47,80", "55,28", "115,6%"),
    ]
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = EXEC_NAVY
                col = EXEC_WHITE
            elif r_i == 4:
                cell.fill.fore_color.rgb = RGBColor(0xEF, 0xF6, 0xFF)
                col = EXEC_NAVY
            else:
                cell.fill.fore_color.rgb = EXEC_CARD if r_i % 2 == 0 else EXEC_WHITE
                col = EXEC_DARK
            append_ooxml_bullet(
                cell.text_frame,
                [
                    (
                        val,
                        12.0,
                        col,
                        FONT_EXEC_SEMI if r_i in (0, 4) else FONT_EXEC_REG,
                        r_i in (0, 4),
                    )
                ],
                bullet_char=None,
                align=PP_ALIGN.LEFT if c_i == 0 else PP_ALIGN.RIGHT,
                space_after=0.0,
                first=True,
            )

    # 08 Image / Demo Showcase
    s8 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.IMAGE_DEMO_SHOWCASE])
    _set_ph_text(
        s8,
        13,
        "LAYOUT 07 · MINH HỌA HỆ THỐNG / ẢNH",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s8,
        0,
        "Mẫu Giới Thiệu Phần Mềm, CDE Hoặc Công Trình",
        30.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s8,
        14,
        "Bấm biểu tượng ảnh ở khung bên phải để chèn trực tiếp ảnh màn hình web hoặc ảnh thực tế.",
        14.0,
        EXEC_BODY,
    )
    _set_ph_card_bullets(
        s8,
        1,
        "ĐIỂM NỔI BẬT",
        (
            "Tỷ lệ 38% mô tả trái · 62% hình ảnh phải.",
            "Luôn cắt bỏ thanh tab/bookmark cá nhân trước khi chèn ảnh web.",
            "Không hiển thị mật khẩu hay tài khoản nhạy cảm.",
        ),
        heading_color=EXEC_NAVY,
        body_size=13.0,
    )

    # 09 Four-Grid Pillars
    s9 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.FOUR_GRID_PILLARS])
    _set_ph_text(
        s9,
        13,
        "LAYOUT 08 · LƯỚI 2×2 BỐN NHÓM",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s9,
        0,
        "Mẫu Lưới 2×2 Cho 04 Trọng Tâm / Nhóm Giải Pháp",
        30.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s9,
        14,
        "Tự động phân bổ 04 ô cân bằng với 04 thanh màu thương hiệu ở đỉnh mỗi ô.",
        14.0,
        EXEC_BODY,
    )
    grid_colors = (EXEC_NAVY, EXEC_RED, EXEC_BLUE, EXEC_GREEN)
    for idx, g_col in enumerate(grid_colors, start=1):
        _set_ph_card_bullets(
            s9,
            idx,
            f"NHÓM 0{idx} · TIÊU ĐỀ NGẮN",
            (f"Tóm tắt trọng tâm hành động 0{idx} trong 2–3 dòng súc tích.",),
            heading_color=g_col,
            body_size=12.5,
        )

    # 10 Chevron Progression + Strategic Gap Bar
    s10 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s10,
        "COMPONENT · LỘ TRÌNH & CHÊNH LỆCH",
        "Mẫu Tiến Trình 04 Mũi Tên (Chevron) & Khoảng Cách",
        "COMPONENT KIT · CHEVRON & GAP",
        10,
        subtitle="Sao chép khối Chevron cho định hướng chiến lược 4 giai đoạn hoặc 4 nhóm dịch vụ trọng tâm.",
        master_backed=True,
    )
    chev_fills = (EXEC_SOFT_GRAY, RGBColor(0xEF, 0xF6, 0xFF), RGBColor(0xDB, 0xEA, 0xFE), EXEC_NAVY)
    for idx, (x, fill_c) in enumerate(
        zip((0.729, 3.737, 6.745, 9.753), chev_fills, strict=True), start=1
    ):
        shp = s10.shapes.add_shape(
            MSO_SHAPE.CHEVRON, Inches(x), Inches(2.28), Inches(2.852), Inches(2.75)
        )
        shp.adjustments[0] = 0.14
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_c
        shp.line.fill.background()
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left, tf.margin_right = Inches(0.32), Inches(0.24)
        txt_c = EXEC_WHITE if fill_c == EXEC_NAVY else EXEC_DARK
        append_ooxml_bullet(
            tf,
            [
                (
                    f"TRỤ CỘT 0{idx}",
                    10.5,
                    RGBColor(0x93, 0xC5, 0xFD) if fill_c == EXEC_NAVY else EXEC_NAVY,
                    FONT_EXEC_SEMI,
                    True,
                )
            ],
            bullet_char=None,
            space_after=6.0,
            first=True,
        )
        append_ooxml_bullet(
            tf,
            [(f"Nhóm Dịch Vụ 0{idx}", 15.0, txt_c, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=6.0,
        )
        append_ooxml_bullet(
            tf,
            [
                (
                    "Mô tả ngắn định hướng mũi nhọn 2027.",
                    11.0,
                    RGBColor(0xBF, 0xDB, 0xFE) if fill_c == EXEC_NAVY else EXEC_BODY,
                    FONT_EXEC_REG,
                    False,
                )
            ],
            bullet_char=None,
            space_after=0.0,
        )

    # Bottom Gap Pill component
    bar = s10.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(2.50), Inches(5.78), Inches(8.33), Inches(0.05)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = EXEC_LINE
    bar.line.fill.background()
    pill = s10.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(4.15), Inches(5.40), Inches(5.03), Inches(0.82)
    )
    pill.adjustments[0] = 0.25
    pill.fill.solid()
    pill.fill.fore_color.rgb = RGBColor(0xFE, 0xE2, 0xE2)
    pill.line.color.rgb = EXEC_RED
    pill.line.width = Pt(1.4)
    ptf = pill.text_frame
    ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
    append_ooxml_bullet(
        ptf,
        [("CHÊNH LỆCH CHIẾN LƯỢC:  +69,5 TỶ", 13.5, EXEC_RED, FONT_EXEC_BLACK, False)],
        bullet_char=None,
        align=PP_ALIGN.CENTER,
        space_after=0.0,
        first=True,
    )

    # 11 Appendix 3x2 Photo Gallery
    s11 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s11,
        "COMPONENT · PHỤ LỤC ẢNH 3×2",
        "Mẫu Thư Viện Hình Ảnh Hoạt Động (Phụ Lục)",
        "COMPONENT KIT · PHOTO GALLERY",
        11,
        subtitle="Giữ slide chính luôn sạch đẹp; đặt khung chờ ảnh vào Phụ lục theo lưới 3×2 chuẩn.",
        master_backed=True,
    )
    add_photo_gallery_grid(
        s11,
        [
            GalleryTileSpec("01 · Hợp tác Quốc tế", "Lễ ký MOU & Tọa đàm công nghệ", EXEC_NAVY),
            GalleryTileSpec(
                "02 · Hội thảo Khoa học", "Trình bày Keynote & bài báo chuyên đề", EXEC_RED
            ),
            GalleryTileSpec(
                "03 · Dự án Trọng điểm", "Ảnh công trình thực tế đang triển khai", EXEC_BLUE
            ),
            GalleryTileSpec("04 · Đào tạo Địa phương", "Tập huấn BIM cho cán bộ QLNN", EXEC_NAVY),
            GalleryTileSpec(
                "05 · Seminar Nội bộ", "Sinh hoạt chuyên môn & thử nghiệm AI", EXEC_BLUE
            ),
            GalleryTileSpec(
                "06 · Văn thể & Gắn kết", "Hoạt động công đoàn & tập thể Trung tâm", EXEC_GREEN
            ),
        ],
    )

    # 12 Closing Slide
    s12 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.CLOSING_SLOGAN])
    _set_ph_text(s12, 13, "KẾT THÚC", 10.5, EXEC_CHROME, FONT_EXEC_SEMI, True, PP_ALIGN.RIGHT)
    _set_ph_text(
        s12, 0, "TRÂN TRỌNG CẢM ƠN", 52.0, EXEC_NAVY, FONT_EXEC_BLACK, False, PP_ALIGN.CENTER
    )
    _set_ph_text(
        s12,
        1,
        "TRUNG TÂM TƯ VẤN VÀ ỨNG DỤNG BIM TRONG XÂY DỰNG (CCBA) — VIỆN KHCN XÂY DỰNG",
        12.5,
        EXEC_MUTED,
        FONT_EXEC_SEMI,
        False,
        PP_ALIGN.CENTER,
    )


def build_ccba_component_kit(
    output_path: str | Path,
    *,
    template_path: str | Path | None = None,
) -> Path:
    """Build the 12-slide `CCBA_Component_Kit_v3.4.pptx` built atop the Master Template."""
    prs = load_ccba_master_template(template_path, keep_starter_slide=False)
    _add_kit_sample_slides(prs)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return _save_presentation_safe(prs, target)


__all__ = [
    "CCBA_LAYOUT_NAMES",
    "CCBALayout",
    "MASTER_TEMPLATE_FILENAME",
    "build_ccba_component_kit",
    "build_ccba_master_template",
    "get_master_template_path",
    "load_ccba_master_template",
]
