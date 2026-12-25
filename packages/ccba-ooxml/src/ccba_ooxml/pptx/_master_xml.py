"""Low-level OOXML XML builders and patchers for CCBA Master PowerPoint Template."""

from __future__ import annotations

import io
import zipfile

from lxml import etree

from .executive import FONT_EXEC_BLACK, FONT_EXEC_REG, FONT_EXEC_SEMI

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
        lvl1.set("marL", "0")
        lvl1.set("indent", "0")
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
