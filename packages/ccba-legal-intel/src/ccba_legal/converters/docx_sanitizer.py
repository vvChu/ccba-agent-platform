# Copyright (c) 2026 CCBA. All rights reserved.
"""Canonical OpenXML DOM Pre-Sanitization Engine v2.0 (ADR 0042, ADR 0046 / OKF v2.5).

Performs 100% in-memory structural normalization and 5-Zone partitioning on DOCX archives:
- Strips TVPL injected attachment banners ("FILE ĐƯỢC ĐÍNH KÈM THEO VĂN BẢN").
- Unwraps `thuvienphapluat.vn` hyperlinks via `word/_rels/document.xml.rels` while keeping child runs.
- Purges direct `<w:bookmarkStart>` / `<w:bookmarkEnd>` tags outside complex field ranges (`w:fldChar`
  `begin`..`end`) BEFORE run consolidation, eliminating TVPL fragmented-run bold-glue.
- Prunes `<mc:Fallback>` ONLY when sibling `<mc:Choice>` is non-empty; removes `<w:del>`, `<w:moveFrom>`,
  and empty `<w:vanish/>` runs while strictly protecting `w:object`, `m:oMath`, `w:drawing`,
  `w:instrText`, `w:fldChar`, and `w:footnoteReference`.
- Normalizes `\xa0` and zero-width noise; converts soft `<w:br/>` to `\n` ONLY inside simple runs in `<w:tc>`.
- Tags 5 canonical structural zones (`_docx_zones.py`) and unwraps borderless layout/signature tables
  using direct cell paragraphs (`./w:tr/w:tc/w:p`) while skipping `ZONE_FORM_TEMPLATES`.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from pathlib import Path
from typing import BinaryIO

from lxml import etree

from ccba_legal.converters._docx_zones import (
    CCBA_ZONE_ATTR,
    ZONE_ADMIN_HEADER,
    ZONE_ADMIN_SIGNATURE,
    ZONE_FORM_TEMPLATES,
    ZONE_NORMATIVE_BODY,
    ZONE_TECHNICAL_ANNEX,
    DocxZoneSummary,
    is_admin_signature_table,
    is_tvpl_attachment_banner,
    normalize_legacy_doc_to_docx,
    partition_docx_zones,
)
from ccba_legal.converters._openxml_sym_decoder import (
    decode_openxml_sym_nodes,
    is_signature_block_table_v25,
)

# OpenXML Namespaces
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
XML_NS = "http://www.w3.org/XML/1998/namespace"
V_NS = "urn:schemas-microsoft-com:vml"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"

NAMESPACES = {
    "w": W_NS,
    "m": M_NS,
    "mc": MC_NS,
    "xml": XML_NS,
    "v": V_NS,
    "wp": WP_NS,
    "a": A_NS,
    "r": R_NS,
}

# Qualified Tag Names
QN_W_P = f"{{{W_NS}}}p"
QN_W_R = f"{{{W_NS}}}r"
QN_W_T = f"{{{W_NS}}}t"
QN_W_RPR = f"{{{W_NS}}}rPr"
QN_W_PPR = f"{{{W_NS}}}pPr"
QN_W_PSTYLE = f"{{{W_NS}}}pStyle"
QN_W_VAL = f"{{{W_NS}}}val"
QN_W_B = f"{{{W_NS}}}b"
QN_W_BCS = f"{{{W_NS}}}bCs"
QN_W_VANISH = f"{{{W_NS}}}vanish"
QN_W_TBL = f"{{{W_NS}}}tbl"
QN_W_TBLBORDERS = f"{{{W_NS}}}tblBorders"
QN_W_TR = f"{{{W_NS}}}tr"
QN_W_TC = f"{{{W_NS}}}tc"
QN_W_TAB = f"{{{W_NS}}}tab"
QN_W_BR = f"{{{W_NS}}}br"
QN_W_TYPE = f"{{{W_NS}}}type"
QN_W_OBJECT = f"{{{W_NS}}}object"
QN_W_DRAWING = f"{{{W_NS}}}drawing"
QN_W_FLDCHAR = f"{{{W_NS}}}fldChar"
QN_W_FLDCHARTYPE = f"{{{W_NS}}}fldCharType"
QN_W_BOOKMARK_START = f"{{{W_NS}}}bookmarkStart"
QN_W_BOOKMARK_END = f"{{{W_NS}}}bookmarkEnd"
QN_R_ID = f"{{{R_NS}}}id"
QN_M_OMATH = f"{{{M_NS}}}oMath"
QN_M_OMATHPARA = f"{{{M_NS}}}oMathPara"
QN_MC_CHOICE = f"{{{MC_NS}}}Choice"
QN_MC_FALLBACK = f"{{{MC_NS}}}Fallback"
QN_XML_SPACE = f"{{{XML_NS}}}space"

_ZERO_WIDTH_RE = re.compile(r"[\u200b\ufeff\xad]")

# Layout keywords for borderless table detection
LAYOUT_KEYWORDS = [
    "cộng hòa xã hội chủ nghĩa",
    "độc lập - tự do",
    "nơi nhận:",
    "tm. chính phủ",
    "kt. thủ tướng",
    "phó thủ tướng",
    "bộ trưởng",
    "chủ tịch ủy ban",
    "ký, ghi rõ họ tên",
    "ký, đóng dấu",
    "lưu: vt",
]

NORMATIVE_KEYWORDS = [
    "nguy cơ",
    "phân loại",
    "phụ lục",
    "quy định",
    "mã hiệu",
    "định mức",
    "công năng",
    "tải trọng",
    "chi phí",
    "áp lực",
    "lưu lượng",
    "khoảng cách",
    "nhiệt độ",
    "cường độ",
    "đơn vị",
    "đường kính",
    "loại ống",
    "bội số",
]

NUMERIC_CELL_PATTERN = re.compile(
    r"(?:^\s*[\+\-]?\d+(?:[\.,]\d+)?\s*$)|"
    r"(?:\d+\s*(?:[\-–—~÷]|đến)\s*\d+)|"
    r"(?:\d+\s*%(?!\w))|"
    r"(?:\d+\s*(?:m[23²³]|mm[2²]|cm[23²³]|m/s|km/h|l/s|m3/h|m3/s|kg/m3|g/cm3|N/mm2|kN/m2|kN/m|daN/m2|m|cm|mm|km|kg|tấn|kN|MPa|kPa|Pa|bar|daN|ha|°C|s|h|W|kW|kVA|V|A|dB|lux)\b)|"
    r"(?:[\=\<\>\±\×\÷\≤\≥])"
)


def _calculate_numeric_density(tbl: etree._Element) -> float:
    """Calculate ratio of cells containing numbers, mathematical formulas, or technical units."""
    cells = tbl.xpath(".//w:tc", namespaces=NAMESPACES)
    if not cells:
        return 0.0
    numeric_cells = 0
    for c in cells:
        text = "".join(c.itertext()).strip()
        has_math = bool(c.xpath(".//m:oMath | .//w:object", namespaces=NAMESPACES))
        if has_math or NUMERIC_CELL_PATTERN.search(text):
            numeric_cells += 1
    return numeric_cells / len(cells)


def _is_simple_text_run(r: etree._Element) -> bool:
    """Check whether a run contains only rPr, t, or tab elements (protects OLE, math, fields, footnotes)."""
    for child in r:
        tag = child.tag
        if tag in (QN_W_OBJECT, QN_W_DRAWING, QN_M_OMATH, QN_M_OMATHPARA):
            return False
        if tag not in (QN_W_RPR, QN_W_T, QN_W_TAB):
            return False
    return True


def _is_cell_soft_break_run(r: etree._Element) -> bool:
    """Return True if a run contains only rPr, t, tab, and soft line-break w:br (not page/column break)."""
    has_br = False
    for child in r:
        tag = child.tag
        if tag == QN_W_BR:
            if child.get(QN_W_TYPE) in ("page", "column"):
                return False
            has_br = True
        elif tag not in (QN_W_RPR, QN_W_T, QN_W_TAB):
            return False
    return has_br


def _clean_run_text(text: str) -> str:
    """Normalize NFC, convert non-breaking space to standard space, and drop zero-width noise."""
    cleaned = _ZERO_WIDTH_RE.sub("", text).replace("\xa0", " ")
    return unicodedata.normalize("NFC", cleaned)


def _rpr_canonical(r: etree._Element) -> str:
    """Compute canonical string representation of run properties for exact comparison."""
    rpr = r.find(QN_W_RPR)
    if rpr is None:
        return ""
    try:
        return str(etree.tostring(rpr, method="c14n").decode("utf-8"))
    except Exception:
        return str(etree.tostring(rpr).decode("utf-8"))


def _is_run_bold(r: etree._Element) -> bool:
    """Check whether a run has bold formatting."""
    rpr = r.find(QN_W_RPR)
    if rpr is None:
        return False
    b = rpr.find(QN_W_B)
    b_cs = rpr.find(QN_W_BCS)
    if b is not None and b.get(QN_W_VAL, "1") not in ("0", "false", "none"):
        return True
    if b_cs is not None and b_cs.get(QN_W_VAL, "1") not in ("0", "false", "none"):
        return True
    return False


def _is_paragraph_bold(p: etree._Element) -> bool:
    """Check whether the paragraph is predominantly bold."""
    ppr = p.find(QN_W_PPR)
    if ppr is not None:
        rpr = ppr.find(QN_W_RPR)
        if rpr is not None and rpr.find(QN_W_B) is not None:
            return True
    runs = p.findall(QN_W_R)
    if not runs:
        return False
    text_runs = [
        r for r in runs if r.find(QN_W_T) is not None and (r.find(QN_W_T).text or "").strip()
    ]
    if not text_runs:
        return False
    return all(_is_run_bold(r) for r in text_runs)


def _parse_rels_targets(rels_xml_bytes: bytes) -> dict[str, str]:
    """Parse `word/_rels/document.xml.rels` into `{rId: Target}` dictionary."""
    rels_map: dict[str, str] = {}
    try:
        parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
        rels_root = etree.fromstring(rels_xml_bytes, parser=parser)
        for rel in rels_root.findall(f"{{{PKG_REL_NS}}}Relationship"):
            r_id = rel.get("Id")
            target = rel.get("Target")
            if r_id and target:
                rels_map[r_id] = target
    except etree.XMLSyntaxError:
        return {}
    return rels_map


class DocxCanonicalSanitizer:
    """Canonical OpenXML DOM Pre-Sanitization Engine v2.0 (ADR 0042, ADR 0046)."""

    def __init__(self) -> None:
        """Initialize sanitizer with last computed 5-Zone summary."""
        self.last_zone_summary: DocxZoneSummary = DocxZoneSummary()

    def sanitize(self, docx_input: Path | str | bytes | BinaryIO) -> io.BytesIO:
        """Sanitize OpenXML DOM of a DOCX document 100% in-memory.

        If `docx_input` is a filesystem Path pointing to a legacy `.doc` (OLE2 or TVPL
        HTML-doc), Stage 0 normalizes it via `normalize_legacy_doc_to_docx` first.
        """
        in_buffer: io.BytesIO
        if isinstance(docx_input, (str, Path)):
            src_path = Path(docx_input)
            if src_path.suffix.lower() == ".doc":
                src_path = normalize_legacy_doc_to_docx(src_path)
            with open(src_path, "rb") as f:
                in_buffer = io.BytesIO(f.read())
        elif isinstance(docx_input, bytes):
            in_buffer = io.BytesIO(docx_input)
        elif hasattr(docx_input, "read"):
            in_buffer = io.BytesIO(docx_input.read())
        else:
            raise TypeError(f"Unsupported docx_input type: {type(docx_input)}")

        out_buffer = io.BytesIO()
        with zipfile.ZipFile(in_buffer, "r") as in_zip:
            rels_map: dict[str, str] = {}
            if "word/_rels/document.xml.rels" in in_zip.namelist():
                rels_map = _parse_rels_targets(in_zip.read("word/_rels/document.xml.rels"))

            with zipfile.ZipFile(out_buffer, "w", compression=zipfile.ZIP_DEFLATED) as out_zip:
                for item in in_zip.infolist():
                    content = in_zip.read(item.filename)
                    if item.filename == "word/document.xml":
                        content = self._sanitize_document_xml(content, rels_map=rels_map)
                    out_zip.writestr(item, content)

        out_buffer.seek(0)
        return out_buffer

    def _sanitize_document_xml(
        self, xml_bytes: bytes, *, rels_map: dict[str, str] | None = None
    ) -> bytes:
        """Apply Stage 1A OpenXML hygiene + Stage 1B 5-Zone partitioning to `word/document.xml`."""
        parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
        root = etree.fromstring(xml_bytes, parser=parser)

        self._strip_tvpl_banners_and_fallbacks(root, rels_map=rels_map or {})
        decode_openxml_sym_nodes(root)
        self._purge_markup_and_consolidate_runs(root)
        self.last_zone_summary = partition_docx_zones(root, tag_dom=True)
        self._unwrap_borderless_layout_tables(root)
        self._normalize_whitespace_and_tabs(root)
        self._promote_structural_headings(root)

        return bytes(
            etree.tostring(
                root,
                xml_declaration=True,
                encoding="utf-8",
                standalone="yes",
            )
        )

    def _strip_tvpl_banners_and_fallbacks(
        self, root: etree._Element, *, rels_map: dict[str, str]
    ) -> None:
        """Stage 1A pre-pass: remove TVPL attachment banners, non-empty Choice fallbacks, deletions, and TVPL links."""
        # 1. Strip TVPL "FILE ĐƯỢC ĐÍNH KÈM THEO VĂN BẢN" banner blocks
        body = root.find(f".//{{{W_NS}}}body")
        for container in list(body) if body is not None else list(root):
            if container.tag in (QN_W_P, QN_W_TBL) and is_tvpl_attachment_banner(container):
                parent = container.getparent()
                if parent is not None:
                    parent.remove(container)

        # 2. Remove mc:Fallback ONLY when sibling mc:Choice has content
        for ac in root.xpath(".//mc:AlternateContent", namespaces=NAMESPACES):
            choices = ac.findall(f"./{QN_MC_CHOICE}")
            choice_non_empty = any(
                len(c) > 0 or bool("".join(c.itertext()).strip()) for c in choices
            )
            if choice_non_empty:
                for fb in ac.findall(f"./{QN_MC_FALLBACK}"):
                    ac.remove(fb)

        # 3. Remove tracked deletions and moveFrom blocks
        for tag_name in ("del", "moveFrom"):
            for el in root.xpath(f".//w:{tag_name}", namespaces=NAMESPACES):
                parent = el.getparent()
                if parent is not None:
                    parent.remove(el)

        # 4. Unwrap w:hyperlink ONLY when resolved r:id target points to thuvienphapluat.vn
        for hl in root.xpath(".//w:hyperlink", namespaces=NAMESPACES):
            r_id = hl.get(QN_R_ID, "")
            target = rels_map.get(r_id, "").lower()
            if "thuvienphapluat.vn" in target:
                parent = hl.getparent()
                if parent is not None:
                    idx = parent.index(hl)
                    for child in list(hl):
                        parent.insert(idx, child)
                        idx += 1
                    parent.remove(hl)

    def _purge_bookmarks_outside_fields(self, container: etree._Element) -> None:
        """Remove direct child bookmarkStart/bookmarkEnd elements outside w:fldChar begin..end spans."""
        field_depth = 0
        for child in list(container):
            if child.tag == QN_W_R:
                for fc in child.findall(f"./{QN_W_FLDCHAR}"):
                    ftype = fc.get(QN_W_FLDCHARTYPE, "")
                    if ftype == "begin":
                        field_depth += 1
                    elif ftype == "end":
                        field_depth = max(0, field_depth - 1)
            elif child.tag in (QN_W_BOOKMARK_START, QN_W_BOOKMARK_END) and field_depth == 0:
                container.remove(child)

    def _normalize_cell_soft_breaks(self, root: etree._Element) -> None:
        """Convert soft `<w:br/>` inside pure-text runs in `<w:tc>` to `\\n` without touching formulas."""
        for tc in root.xpath(".//w:tc", namespaces=NAMESPACES):
            self._purge_bookmarks_outside_fields(tc)
            for p in tc.findall(f"./{QN_W_P}"):
                for r in list(p.findall(f"./{QN_W_R}")):
                    if not _is_cell_soft_break_run(r):
                        continue
                    pieces: list[str] = []
                    for child in list(r):
                        if child.tag == QN_W_T:
                            pieces.append(child.text or "")
                            r.remove(child)
                        elif child.tag == QN_W_TAB:
                            pieces.append("    ")
                            r.remove(child)
                        elif child.tag == QN_W_BR:
                            pieces.append("\n")
                            r.remove(child)
                    new_t = etree.SubElement(r, QN_W_T)
                    new_t.text = _clean_run_text("".join(pieces))
                    new_t.set(QN_XML_SPACE, "preserve")

    def _purge_markup_and_consolidate_runs(self, root: etree._Element) -> None:
        """Pass 1: Purge revision/proof/bookmark noise and consolidate identical simple runs."""
        for el in root.iter():
            for attr in list(el.attrib.keys()):
                if "rsid" in attr.lower():
                    del el.attrib[attr]

        for tag_name in ("proofErr", "lastRenderedPageBreak"):
            for el in root.xpath(f".//w:{tag_name}", namespaces=NAMESPACES):
                parent = el.getparent()
                if parent is not None:
                    parent.remove(el)

        for el in root.xpath(".//w:smartTag", namespaces=NAMESPACES):
            parent = el.getparent()
            if parent is not None:
                idx = parent.index(el)
                for child in list(el):
                    parent.insert(idx, child)
                    idx += 1
                parent.remove(el)

        # Normalize cell soft <w:br/> -> \n and strip direct bookmarks outside complex fields
        self._normalize_cell_soft_breaks(root)
        for p in root.xpath(".//w:p", namespaces=NAMESPACES):
            self._purge_bookmarks_outside_fields(p)
            # Prune empty vanished simple runs
            for r in list(p.findall(f"./{QN_W_R}")):
                if not _is_simple_text_run(r):
                    continue
                rpr = r.find(QN_W_RPR)
                vanish = rpr.find(QN_W_VANISH) if rpr is not None else None
                if vanish is not None and vanish.get(QN_W_VAL, "1") not in ("0", "false", "none"):
                    t_el = r.find(QN_W_T)
                    if t_el is None or not (t_el.text or "").strip():
                        p.remove(r)
            self._consolidate_runs_in_paragraph(p)

    def _consolidate_runs_in_paragraph(self, p: etree._Element) -> None:
        """Consolidate adjacent simple text runs in a paragraph if their rPr matches."""
        children = list(p)
        i = 0
        while i < len(children) - 1:
            curr = children[i]
            nxt = children[i + 1]

            if (
                curr.tag == QN_W_R
                and nxt.tag == QN_W_R
                and _is_simple_text_run(curr)
                and _is_simple_text_run(nxt)
                and _rpr_canonical(curr) == _rpr_canonical(nxt)
            ):
                curr_t = curr.find(QN_W_T)
                nxt_t = nxt.find(QN_W_T)

                txt1 = curr_t.text if (curr_t is not None and curr_t.text) else ""
                txt2 = nxt_t.text if (nxt_t is not None and nxt_t.text) else ""
                combined_txt = _clean_run_text(txt1 + txt2)

                if curr_t is None:
                    curr_t = etree.SubElement(curr, QN_W_T)
                curr_t.text = combined_txt

                if (
                    combined_txt.startswith(" ")
                    or combined_txt.endswith(" ")
                    or "\t" in combined_txt
                    or "\n" in combined_txt
                ):
                    curr_t.set(QN_XML_SPACE, "preserve")
                elif QN_XML_SPACE in curr_t.attrib:
                    del curr_t.attrib[QN_XML_SPACE]

                p.remove(nxt)
                children.pop(i + 1)
            else:
                if curr.tag == QN_W_R and _is_simple_text_run(curr):
                    curr_t = curr.find(QN_W_T)
                    if curr_t is not None and curr_t.text:
                        norm_t = _clean_run_text(curr_t.text)
                        curr_t.text = norm_t
                        if (
                            norm_t.startswith(" ")
                            or norm_t.endswith(" ")
                            or "\t" in norm_t
                            or "\n" in norm_t
                        ):
                            curr_t.set(QN_XML_SPACE, "preserve")
                i += 1

        if children and children[-1].tag == QN_W_R and _is_simple_text_run(children[-1]):
            last_t = children[-1].find(QN_W_T)
            if last_t is not None and last_t.text:
                norm_t = _clean_run_text(last_t.text)
                last_t.text = norm_t
                if (
                    norm_t.startswith(" ")
                    or norm_t.endswith(" ")
                    or "\t" in norm_t
                    or "\n" in norm_t
                ):
                    last_t.set(QN_XML_SPACE, "preserve")

    def _unwrap_borderless_layout_tables(self, root: etree._Element) -> None:
        """Pass 2: Unwrap borderless layout/signature tables using direct cell paragraphs (skipping FORM_TEMPLATES)."""
        body = root.find(f".//{{{W_NS}}}body")
        body_children = list(body) if body is not None else list(root)
        total_elements = len(body_children)

        tables = root.xpath(".//w:tbl", namespaces=NAMESPACES)
        for tbl in tables:
            zone = tbl.get(CCBA_ZONE_ATTR, "")
            if zone == ZONE_FORM_TEMPLATES:
                continue
            # Also skip nested tables whose ancestor table is inside FORM_TEMPLATES
            anc_zones = [anc.get(CCBA_ZONE_ATTR, "") for anc in tbl.iterancestors(QN_W_TBL)]
            if ZONE_FORM_TEMPLATES in anc_zones:
                continue

            tbl_idx_in_body = total_elements // 2
            try:
                tbl_idx_in_body = body_children.index(tbl)
            except ValueError:
                tbl_idx_in_body = total_elements // 2

            if not self._is_layout_table(
                tbl, tbl_index=tbl_idx_in_body, total_elements=total_elements
            ):
                continue

            parent = tbl.getparent()
            if parent is None:
                continue

            # Refuse to unwrap if any direct cell holds a nested w:tbl (protect nested data grids)
            if tbl.xpath("./w:tr/w:tc/w:tbl", namespaces=NAMESPACES):
                continue

            tbl_idx = parent.index(tbl)
            # Extract ONLY direct cell paragraphs (./w:tr/w:tc/w:p), never .//w:p across nested w:tbl
            direct_paras = tbl.xpath("./w:tr/w:tc/w:p", namespaces=NAMESPACES)
            for p in direct_paras:
                if zone:
                    p.set(CCBA_ZONE_ATTR, zone)
                parent.insert(tbl_idx, p)
                tbl_idx += 1
            parent.remove(tbl)

    def _is_layout_table(
        self, tbl: etree._Element, tbl_index: int = 0, total_elements: int = 1
    ) -> bool:
        """Determine whether a table is an administrative layout or signature table (Multi-Factor Scoring Engine)."""
        rows = tbl.findall(f"./{QN_W_TR}")
        if not rows:
            return False

        max_cols = 0
        for r in rows:
            cells = r.findall(f"./{QN_W_TC}")
            max_cols = max(max_cols, len(cells))
        if max_cols > 3:
            return False

        tbl_text = "".join(tbl.itertext()).lower().strip()
        if not tbl_text:
            return True

        zone = tbl.get(CCBA_ZONE_ATTR, "")
        is_sig_tbl, _ = is_admin_signature_table(tbl)
        relative_pos = tbl_index / max(1, total_elements)
        is_boundary_zone = (
            (relative_pos <= 0.12)
            or (relative_pos >= 0.88)
            or (zone == ZONE_ADMIN_SIGNATURE)
            or is_sig_tbl
        )
        has_layout_kw = any(k in tbl_text for k in LAYOUT_KEYWORDS)

        norm_keywords = [k for k in NORMATIVE_KEYWORDS if k in tbl_text]
        if norm_keywords:
            if is_boundary_zone and has_layout_kw and norm_keywords == ["đơn vị"]:
                pass
            elif is_sig_tbl and "nơi nhận:" in tbl_text:
                pass
            else:
                return False

        borders = tbl.xpath("./w:tblPr/w:tblBorders", namespaces=NAMESPACES)
        is_borderless = False
        if borders:
            border_children = list(borders[0])
            if border_children and all(
                b.get(QN_W_VAL) in ("none", "nil", "0") for b in border_children
            ):
                is_borderless = True
        else:
            tbl_style = tbl.xpath("./w:tblPr/w:tblStyle", namespaces=NAMESPACES)
            if tbl_style:
                style_val = tbl_style[0].get(QN_W_VAL, "")
                if style_val in ("TableNormal", "NormalTable", "TableGridLight"):
                    is_borderless = True
            else:
                is_borderless = True

        if is_borderless and len(rows) <= 2 and max_cols == 2:
            cell_texts = [
                "".join(c.itertext()).strip() for r in rows for c in r.findall(f"./{QN_W_TC}")
            ]
            has_tag = any(re.match(r"^\(\d+[a-z]?\)$|^\([A-Z]\.\d+\)$", t) for t in cell_texts)
            if has_tag:
                return True

        num_density = _calculate_numeric_density(tbl)
        if is_signature_block_table_v25(tbl_text, len(rows), max_cols, num_density):
            return True
        if num_density >= 0.30 and not is_sig_tbl:
            return False

        max_allowed_rows = 10 if is_boundary_zone else 3
        if len(rows) > max_allowed_rows:
            return False

        if has_layout_kw:
            return True

        if is_borderless and is_boundary_zone and has_layout_kw and num_density < 0.10:
            return True

        return False

    def _normalize_whitespace_and_tabs(self, root: etree._Element) -> None:
        """Pass 3: Normalize tabs and spaces, preserving normative bullet characters."""
        for p in root.xpath(".//w:p", namespaces=NAMESPACES):
            runs = p.findall(QN_W_R)
            for r in runs:
                tabs = r.findall(QN_W_TAB)
                if tabs and _is_simple_text_run(r):
                    t = r.find(QN_W_T)
                    if t is None:
                        t = etree.SubElement(r, QN_W_T)
                        t.text = "    " * len(tabs)
                    else:
                        t.text = ("    " * len(tabs)) + (t.text or "")
                    t.set(QN_XML_SPACE, "preserve")
                    for tab_el in tabs:
                        r.remove(tab_el)

                t = r.find(QN_W_T)
                if t is not None and t.text:
                    text = t.text
                    if text.startswith(" ") or text.endswith(" ") or "\t" in text or "\n" in text:
                        t.set(QN_XML_SPACE, "preserve")

    def _promote_structural_headings(self, root: etree._Element) -> None:
        """Pass 4: Detect unstyled structural headings and promote to standard w:pStyle."""
        heading_patterns = [
            (re.compile(r"^(?:PHẦN|CHƯƠNG)\s+[IVXLCDM0-9]+", re.IGNORECASE), "Heading1"),
            (re.compile(r"^\d+\.\s+[A-ZÀ-Ỹ\s]{3,}", re.UNICODE), "Heading1"),
            (re.compile(r"^(?:MỤC|ĐIỀU)\s+[0-9]+", re.IGNORECASE), "Heading2"),
            (re.compile(r"^\d+\.\d+\s+[A-ZÀ-Ỹ]", re.UNICODE), "Heading2"),
            (re.compile(r"^\d+\.\d+\.\d+\s+[A-ZÀ-Ỹ]", re.UNICODE), "Heading3"),
        ]

        for p in root.xpath(".//w:p", namespaces=NAMESPACES):
            text = "".join(p.itertext()).strip()
            if not text:
                continue

            for pattern, target_style in heading_patterns:
                if pattern.match(text):
                    if _is_paragraph_bold(p) or pattern.pattern.startswith("^(?:PHẦN|CHƯƠNG|ĐIỀU)"):
                        ppr = p.find(QN_W_PPR)
                        if ppr is None:
                            ppr = etree.Element(QN_W_PPR)
                            p.insert(0, ppr)

                        pstyle = ppr.find(QN_W_PSTYLE)
                        curr_style = pstyle.get(QN_W_VAL, "") if pstyle is not None else ""
                        if not curr_style or curr_style.lower() in ("normal", "bodytext", "text"):
                            if pstyle is None:
                                pstyle = etree.SubElement(ppr, QN_W_PSTYLE)
                            pstyle.set(QN_W_VAL, target_style)
                    break


__all__ = [
    "CCBA_ZONE_ATTR",
    "DocxCanonicalSanitizer",
    "DocxZoneSummary",
    "NAMESPACES",
    "QN_W_T",
    "ZONE_ADMIN_HEADER",
    "ZONE_ADMIN_SIGNATURE",
    "ZONE_FORM_TEMPLATES",
    "ZONE_NORMATIVE_BODY",
    "ZONE_TECHNICAL_ANNEX",
    "normalize_legacy_doc_to_docx",
    "partition_docx_zones",
]
