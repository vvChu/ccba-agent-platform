# Copyright (c) 2026 CCBA. All rights reserved.
"""OpenXML-to-Markdown 2D Appendix & Form Template Renderer for VBPL Bundles (OKF v2.5 / ADR 0046)."""

from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import Path
from typing import Any, BinaryIO

from docx import Document
from lxml import etree

from ccba_legal.constants import DIR_TEMPLATES
from ccba_legal.converters._docx_zones import (
    is_admin_quoc_hieu_table,
    is_tvpl_attachment_banner,
)
from ccba_legal.converters._vbpl_openxml_helpers import (
    QN_W_P,
    QN_W_TBL,
    QN_W_VAL,
    _elem_plain_text,
    _elem_text_lines,
    _is_admin_frame_in_template,
    _render_admin_frame_md,
    _render_paragraph_md,
)
from ccba_legal.converters.table_extractor import (
    _extract_clean_tc_text,
    resolve_hierarchical_headers,
)
from ccba_legal.packager.slug_utils import sanitize_slug

_APPENDIX_HEAD_RE = re.compile(
    r"^(?:PHỤ\s+LỤC|Phụ\s+lục)(?:\s+([IVXLCDM0-9]+)\b)?\s*(?:[:\-–—\.]\s*(.*))?$",
    re.IGNORECASE,
)
_FORM_NUM_RE = re.compile(
    r"^(?:Mẫu\s+số|MẪU\s+SỐ|Biểu\s+số)\s+([0-9]+[a-zA-Z]?(?:/[A-Za-z0-9\-]+)?)(?:\b|\s|$)[\s:\-–—\.]*(.*)$",
    re.IGNORECASE,
)
_FORM_SIGNALS_RE = re.compile(
    r"(?:cộng\s+hòa\s+xã\s+hội\s+chủ\s+nghĩa\s+việt\s+nam|kính\s+gửi\s*:|"
    r"người\s+làm\s+đơn|thủ\s+trưởng\s+đơn\s+vị|kính\s+đơn|đại\s+diện\s+nhà\s+thầu|"
    r"người\s+đứng\s+đầu\s+cơ\s+quan\s+có\s+thẩm\s+quyền|đơn\s+đề\s+nghị)",
    re.IGNORECASE,
)
_FOOTNOTE_PREFIX_RE = re.compile(
    r"^[\s\*_]*(?:ghi\s+chú|chú\s+thích|chú\s+dẫn)\s*[:\.]?", re.IGNORECASE
)


def _escape_gfm_cell(text: str) -> str:
    """Normalize and escape cell text for single-line GFM table rendering."""
    if not text:
        return ""
    lines = [" ".join(ln.split()) for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    joined = "<br>".join(lines)
    return re.sub(r"(?<!\\)\|", r"\\|", joined)


def _format_detached_footnotes(footnotes: list[str]) -> str:
    """Format detached table footnotes into clean Markdown bullets below a GFM table."""
    if not footnotes:
        return ""
    out_lines: list[str] = []
    for raw_fn in footnotes:
        for sub_ln in [ln.strip() for ln in raw_fn.splitlines() if ln.strip()]:
            cleaned = re.sub(r"^\*+\s*", "", sub_ln).strip()
            if _FOOTNOTE_PREFIX_RE.match(cleaned):
                out_lines.append(f"**{cleaned.rstrip(':')}:**")
            elif cleaned.startswith(("-", "–", "•")):
                out_lines.append(f"\\- {cleaned.lstrip('-–• ').strip()}")
            else:
                out_lines.append(cleaned)
    return "\n\n".join(out_lines)


def _extract_table_grid_for_gfm(
    tbl_el: etree._Element,
) -> tuple[list[list[str]], list[list[tuple[int, int]]], list[str]]:
    """Build 2D cell matrix with `vMerge` forward-fill, per-row `gridSpan` metadata, and footnotes."""
    rows_xml = tbl_el.xpath("./w:tr")
    grid_cols = tbl_el.xpath("./w:tblGrid/w:gridCol")
    max_tr_cols = max((len(tr.xpath("./w:tc")) for tr in rows_xml), default=0)
    num_cols = len(grid_cols) if grid_cols else max_tr_cols
    if not rows_xml or num_cols == 0:
        return [], [], []

    grid: list[list[str]] = []
    row_spans_list: list[list[tuple[int, int]]] = []
    detached_footnotes: list[str] = []
    v_merge_vals: dict[int, str] = {}

    for tr in rows_xml:
        raw_tcs = tr.xpath("./w:tc")
        row_cells: list[str] = []
        spans: list[int] = []
        row_span_bounds: list[tuple[int, int]] = []
        c_idx = 0
        for tc in raw_tcs:
            span_nodes = tc.xpath("./w:tcPr/w:gridSpan/@w:val")
            g_span = int(span_nodes[0]) if span_nodes and span_nodes[0].isdigit() else 1
            vmerge_nodes = tc.xpath("./w:tcPr/w:vMerge")
            cell_txt = _extract_clean_tc_text(tc)

            if vmerge_nodes:
                v_val = vmerge_nodes[0].get(QN_W_VAL, "")
                if v_val == "restart":
                    v_merge_vals[c_idx] = cell_txt
                else:
                    cell_txt = v_merge_vals.get(c_idx, cell_txt)
            else:
                v_merge_vals[c_idx] = cell_txt

            row_cells.append(cell_txt)
            spans.append(g_span)
            if g_span >= 2:
                row_span_bounds.append((c_idx, g_span))
            for _ in range(1, g_span):
                row_cells.append(cell_txt)
            c_idx += g_span

        if len(row_cells) < num_cols:
            row_cells.extend([""] * (num_cols - len(row_cells)))
        elif len(row_cells) > num_cols:
            row_cells = row_cells[:num_cols]

        if not any(c.strip() for c in row_cells):
            continue

        non_empty = [c.strip() for c in row_cells if c.strip()]
        if len(set(non_empty)) == 1 and _FOOTNOTE_PREFIX_RE.match(non_empty[0]):
            detached_footnotes.append(non_empty[0])
            continue

        # Detect full-width category banner row (e.g. `1` + merged title spanning remaining cols)
        cat_banner = (
            len(raw_tcs) == 2
            and num_cols >= 4
            and spans[0] == 1
            and spans[1] >= num_cols - 1
            and bool(row_cells[0].strip())
            and bool(row_cells[1].strip())
        )
        if cat_banner:
            grid.append(
                [f"**{row_cells[0].strip()}**", f"**{row_cells[1].strip()}**"]
                + [""] * (num_cols - 2)
            )
            row_spans_list.append([])
        else:
            grid.append(row_cells)
            row_spans_list.append(row_span_bounds)

    return grid, row_spans_list, detached_footnotes


def _render_table_to_gfm(tbl_el: etree._Element) -> str:
    """Render a 2D OpenXML data/declaration table to a clean GFM pipe table + detached footnotes."""
    grid, row_spans_list, footnotes = _extract_table_grid_for_gfm(tbl_el)
    if not grid:
        return ""
    norm_grid, headers = resolve_hierarchical_headers(grid)
    if not norm_grid or not headers:
        return ""

    num_cols = len(headers)
    # Exact consumed header tier count so body rows align 1:1 with `row_spans_list` (R2-2-GFMS-DUP-SCOPE)
    hdr_cnt = max(0, len(grid) - (len(norm_grid) - 1))
    md_lines = [
        "| " + " | ".join(_escape_gfm_cell(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in range(num_cols)) + " |",
    ]
    for b_i, row in enumerate(norm_grid[1:]):
        padded = list(row) + [""] * (num_cols - len(row))
        src_r_idx = hdr_cnt + b_i
        if src_r_idx < len(row_spans_list):
            for c_start, g_span in row_spans_list[src_r_idx]:
                if c_start < num_cols:
                    anchor_val = padded[c_start].strip()
                    for k in range(1, g_span):
                        if c_start + k < num_cols and padded[c_start + k].strip() == anchor_val:
                            padded[c_start + k] = ""
        md_lines.append("| " + " | ".join(_escape_gfm_cell(c) for c in padded[:num_cols]) + " |")

    result = "\n".join(md_lines)
    if footnotes:
        result += "\n\n" + _format_detached_footnotes(footnotes)
    return result


def _classify_appendix_zone(elements: list[etree._Element], title: str) -> str:
    """Classify an appendix element slice into `FORM_TEMPLATES` vs `TECHNICAL_ANNEX`."""
    form_markers = 0
    has_quoc_hieu = False
    sample_texts: list[str] = [title]
    for el in elements:
        if el.tag == QN_W_TBL and is_admin_quoc_hieu_table(el):
            has_quoc_hieu = True
        txt = _elem_plain_text(el)
        if txt:
            if _FORM_NUM_RE.match(txt):
                form_markers += 1
            if len(sample_texts) < 40:
                sample_texts.append(txt[:200])

    if form_markers >= 1 or has_quoc_hieu:
        return "FORM_TEMPLATES"
    joined = " ".join(sample_texts)
    if _FORM_SIGNALS_RE.search(joined):
        return "FORM_TEMPLATES"
    return "TECHNICAL_ANNEX"


def _render_element_slice(
    elements: list[etree._Element],
    rels: dict[str, Any],
    zip_media: dict[str, bytes],
    figures_images_dir: Path,
    slug_prefix: str,
    img_counter: list[int],
    rel_depth_prefix: str,
) -> str:
    """Render a list of `<w:p>` and `<w:tbl>` elements cleanly to Markdown."""
    chunks: list[str] = []
    for el in elements:
        if is_tvpl_attachment_banner(el):
            continue
        if el.tag == QN_W_P:
            rendered = _render_paragraph_md(
                el, rels, zip_media, figures_images_dir, slug_prefix, img_counter, rel_depth_prefix
            )
            if rendered:
                chunks.append(rendered)
        elif el.tag == QN_W_TBL:
            rendered = (
                _render_admin_frame_md(
                    el,
                    rels,
                    zip_media,
                    figures_images_dir,
                    slug_prefix,
                    img_counter,
                    rel_depth_prefix,
                )
                if _is_admin_frame_in_template(el)
                else _render_table_to_gfm(el)
            )
            if rendered:
                chunks.append(rendered)
    joined_md = "\n\n".join(chunks).strip()
    return re.sub(r"(\[[^\]\n]+\])\((\d{1,2}|\*+)\)", r"\1 (\2)", joined_md)


_GENERIC_FORM_HEADS = {
    "đơn đề nghị",
    "quyết định",
    "thông báo",
    "báo cáo",
    "tờ trình",
    "giấy đề nghị",
    "biên bản",
}


def _extract_form_toc_titles(elements: list[etree._Element]) -> dict[str, str]:
    """Harvest official `Mẫu số XX -> Title` map from an appendix's leading directory table or TOC list."""
    toc_map: dict[str, str] = {}
    for el in elements[:12]:
        if el.tag != QN_W_TBL:
            continue
        rows = el.xpath("./w:tr")
        if len(rows) < 2:
            continue
        matched_rows = 0
        cand_map: dict[str, str] = {}
        for tr in rows:
            tcs = tr.xpath("./w:tc")
            if len(tcs) != 2:
                continue
            c0 = _extract_clean_tc_text(tcs[0])
            c1 = " ".join(_extract_clean_tc_text(tcs[1]).split()).strip()
            m_num = _FORM_NUM_RE.match(c0)
            if m_num and c1:
                raw_n = m_num.group(1)
                norm_n = raw_n.zfill(2) if raw_n.isdigit() else raw_n
                cand_map[norm_n] = c1[:160]
                matched_rows += 1
        if matched_rows >= 2:
            toc_map.update(cand_map)
            break
    if not toc_map:
        for el in elements:
            if el.tag != QN_W_P:
                continue
            txt = _elem_plain_text(el)
            m_p = _FORM_NUM_RE.match(txt)
            if m_p and m_p.group(2).strip() and len(txt) <= 160:
                raw_n = m_p.group(1)
                norm_n = raw_n.zfill(2) if raw_n.isdigit() else raw_n
                toc_map.setdefault(norm_n, m_p.group(2).strip()[:160])
    return toc_map


def _extract_title_from_elements(elements: list[etree._Element], fallback: str) -> str:
    """Extract clean Vietnamese heading title for an appendix or form from its top paragraphs."""
    from ccba_legal.converters._vbpl_template_helpers import extract_clean_template_title

    lines: list[str] = []
    for el in elements[:18]:
        if el.tag == QN_W_P:
            for ln in _elem_text_lines(el):
                clean_ln = re.sub(r"\s*\(Kèm\s+theo\s+[^)]+\)\s*$", "", ln, flags=re.I).strip()
                if clean_ln and not clean_ln.lower().startswith("(kèm theo"):
                    lines.append(clean_ln)
        elif el.tag == QN_W_TBL and not is_admin_quoc_hieu_table(el):
            break
    if not lines:
        return fallback
    if len(lines) >= 2 and _APPENDIX_HEAD_RE.match(lines[0]):
        m_app = _APPENDIX_HEAD_RE.match(lines[0])
        grp2 = (m_app.group(2) or "").strip() if m_app else ""
        if len(grp2) >= 6:
            return grp2[:160]
        cand = lines[1].strip(" :-–—.")
        if len(cand) >= 6:
            return cand[:160]
    filtered = [
        ln
        for ln in lines
        if not re.match(r"^(?:tôi\s*:|văn\s+bản\s+số\s*:|[ivx]+\.\s*tên\s+công\s+ty)", ln, re.I)
    ]
    title = extract_clean_template_title("\n".join(filtered or lines), fallback)
    if title.lower() in _GENERIC_FORM_HEADS:
        for idx, ln in enumerate(filtered):
            if ln.lower() == title.lower() and idx + 1 < len(filtered):
                nxt = filtered[idx + 1]
                if not re.match(r"^(?:kính\s+gửi|văn\s+bản\s+số|ngày\s+\.)", nxt, re.I):
                    title = f"{title} {nxt}".strip()[:160]
                break
    return title


_PROSE_AFTER_FORM_NUM_RE = re.compile(
    r"^(?:\([a-z0-9]+\)/|"
    r"(?:lập|được|quy\s+định|nêu|tại|theo|kèm|áp\s+dụng|dùng|sử\s+dụng|như|của|phải|"
    r"có|là|bao\s+gồm|để|trên|dưới|trong|về|khi|nếu|cho)\b)",
    re.IGNORECASE,
)


def _is_structural_form_header(txt: str, match: re.Match[str]) -> bool:
    """Distinguish real `Mẫu số XX` form headers (up to 380 chars) from inline prose mentions."""
    if len(txt) > 380:
        return False
    tail = (match.group(2) or "").strip()
    if not tail:
        return True
    if _PROSE_AFTER_FORM_NUM_RE.match(tail):
        return False
    if len(txt) > 140 and txt.endswith((",", ";")):
        return False
    return True


def _split_forms_in_appendix(
    elements: list[etree._Element],
) -> list[tuple[str, list[etree._Element]]]:
    """Split a multi-form appendix (`Mẫu số 01..N`) into ordered `(form_num, elements)` slices."""
    raw_starts: list[tuple[int, str]] = []
    for idx, el in enumerate(elements):
        if el.tag != QN_W_P:
            continue
        txt = _elem_plain_text(el)
        m_f = _FORM_NUM_RE.match(txt)
        if m_f and _is_structural_form_header(txt, m_f):
            raw_num = m_f.group(1)
            norm_num = raw_num.zfill(2) if raw_num.isdigit() else raw_num
            raw_starts.append((idx, norm_num))

    if len(raw_starts) < 2:
        return []

    future_counts: dict[str, int] = {}
    for _idx, f_n in raw_starts:
        future_counts[f_n] = future_counts.get(f_n, 0) + 1

    form_starts: list[tuple[int, str]] = []
    for r_i, (s_idx, f_n) in enumerate(raw_starts):
        future_counts[f_n] -= 1
        nxt_idx = raw_starts[r_i + 1][0] if r_i + 1 < len(raw_starts) else len(elements)
        span = elements[s_idx:nxt_idx]
        is_toc_bullet = (nxt_idx - s_idx) <= 4 and not any(e.tag == QN_W_TBL for e in span)
        if is_toc_bullet and (
            future_counts[f_n] > 0
            or (r_i + 1 < len(raw_starts) and (raw_starts[r_i + 1][0] - s_idx) <= 2)
        ):
            continue
        form_starts.append((s_idx, f_n))

    if len(form_starts) < 2:
        return []

    slices: list[tuple[str, list[etree._Element]]] = []
    first_idx = form_starts[0][0]
    if first_idx > 12:
        slices.append(("00", elements[:first_idx]))
    for f_i, (start_idx, f_num) in enumerate(form_starts):
        end_idx = form_starts[f_i + 1][0] if f_i + 1 < len(form_starts) else len(elements)
        slices.append((f_num, elements[start_idx:end_idx]))
    return slices


def _write_appendix_markdown(
    out_path: Path,
    *,
    fm_title: str,
    doc_num_str: str,
    roman_num: str,
    doc_type: str,
    h1_line: str,
    rendered_body: str,
    form_number: str = "",
    anchor_id: str = "",
) -> str:
    """Write standardized YAML frontmatter + heading + 2D body and return SHA-256 hex."""
    if out_path.parent.is_symlink() or out_path.is_symlink():
        raise ValueError(f"Symlink appendix markdown path rejected: {out_path}")
    app_label = f"Phụ lục {roman_num}".strip()
    fm_lines = [
        "---",
        f'title: "{fm_title.replace(chr(34), chr(39))}"',
        f'document: "{doc_num_str}"',
        f'appendix: "{app_label}"',
    ]
    if form_number:
        fm_lines.append(f'form_number: "{form_number}"')
    fm_lines.extend([f"type: {doc_type}", "---", ""])
    if anchor_id:
        fm_lines.append(f'<a id="{anchor_id}"></a>')
    fm_lines.extend([h1_line, f"*(Kèm theo {doc_num_str})*", "", "---", "", rendered_body, ""])
    full_md = "\n".join(fm_lines)
    out_path.write_text(full_md, encoding="utf-8")
    return hashlib.sha256(full_md.encode("utf-8")).hexdigest()


def extract_vbpl_appendices_from_docx(
    docx_input: Path | BinaryIO,
    bundle_dir: Path,
    doc_num_str: str,
    *,
    templates_dir: Path | None = None,
    annexes_dir: Path | None = None,
    figures_dir: Path | None = None,
) -> dict[str, Any]:
    """Extract VBPL appendices from OpenXML directly into `templates/` and `annexes/` (5-Zone OKF v2.5)."""
    from ccba_legal.converters._vbpl_template_helpers import (
        _allocate_unique_md_path,
        write_templates_catalog_v25,
    )

    docx_bytes = (
        docx_input.read_bytes()
        if isinstance(docx_input, Path)
        else (docx_input.seek(0), docx_input.read())[1]
    )
    zip_media: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        for name in zf.namelist():
            if name.startswith(("word/media/", "word/embeddings/")):
                zip_media[name] = zf.read(name)

    doc = Document(io.BytesIO(docx_bytes))
    rels = doc.part.rels
    body_children = [el for el in doc.element.body.iterchildren() if el.tag in (QN_W_P, QN_W_TBL)]

    app_starts: list[tuple[int, str, str]] = []
    for idx, el in enumerate(body_children):
        if el.tag != QN_W_P:
            continue
        txt = _elem_plain_text(el)
        m_app = _APPENDIX_HEAD_RE.match(txt)
        if m_app and len(txt) <= 180:
            if "...." in txt or re.search(r"\b(?:quy định tại|nêu tại|theo)\b", txt, re.I):
                continue
            r_num = (m_app.group(1) or "").strip().upper()
            in_title = (m_app.group(2) or "").strip()
            if app_starts:
                prev_r, prev_t = app_starts[-1][1], app_starts[-1][2]
                if r_num and prev_r == r_num:
                    continue
                if not r_num and not prev_r and in_title and prev_t == in_title:
                    continue
            app_starts.append((idx, r_num, in_title))

    if not app_starts:
        return {"templates": [], "annexes": [], "figures_count": 0, "appendix_links_md": ""}

    out_templates_dir = templates_dir if templates_dir is not None else (bundle_dir / DIR_TEMPLATES)
    out_annexes_dir = annexes_dir if annexes_dir is not None else (bundle_dir / "annexes")
    for chk_dir in (out_templates_dir, out_annexes_dir):
        if chk_dir.is_symlink():
            raise ValueError(f"Symlink output compartment directory rejected: {chk_dir}")
    out_figures_images_dir = (
        (figures_dir / "images") if figures_dir is not None else (bundle_dir / "figures" / "images")
    )

    tpl_records: list[dict[str, Any]] = []
    annex_records: list[dict[str, Any]] = []
    link_lines: list[str] = []
    root_tpl_stems: dict[str, int] = {}
    annex_stems: dict[str, int] = {}
    unnumbered_seq = 0
    img_counter = [0]

    for a_i, (start_idx, roman_num, inline_title) in enumerate(app_starts):
        end_idx = app_starts[a_i + 1][0] if a_i + 1 < len(app_starts) else len(body_children)
        app_elems = body_children[start_idx:end_idx]
        app_label = f"Phụ lục {roman_num}".strip()
        if roman_num:
            appendix_id = f"phu_luc_{sanitize_slug(roman_num, max_len=16)}"
        else:
            unnumbered_seq += 1
            appendix_id = "phu_luc" if unnumbered_seq == 1 else f"phu_luc_unnum_{unnumbered_seq}"
        app_title = inline_title or _extract_title_from_elements(app_elems, app_label)
        zone = _classify_appendix_zone(app_elems, app_title)

        if zone == "FORM_TEMPLATES":
            out_templates_dir.mkdir(parents=True, exist_ok=True)
            if out_templates_dir.is_symlink():
                raise ValueError(f"Symlink templates directory rejected: {out_templates_dir}")
            form_toc_titles = _extract_form_toc_titles(app_elems)
            form_slices = _split_forms_in_appendix(app_elems)
            if form_slices:
                sub_dir = out_templates_dir / appendix_id
                sub_dir.mkdir(parents=True, exist_ok=True)
                if sub_dir.is_symlink():
                    raise ValueError(f"Symlink templates subdirectory rejected: {sub_dir}")
                sub_stems: dict[str, int] = {}
                for f_num, f_elems in form_slices:
                    is_preamble = f_num == "00"
                    f_title = (
                        f"Quy định chung — {app_title}"
                        if is_preamble
                        else (
                            form_toc_titles.get(f_num)
                            or _extract_title_from_elements(f_elems, f"Biểu mẫu số {f_num}")
                        )
                    )
                    f_code = app_label if is_preamble else f"Mẫu số {f_num}"
                    f_num_slug = sanitize_slug(f_num, max_len=12)
                    stem_pref = "quy_dinh_chung" if is_preamble else f"mau_{f_num_slug}"
                    form_path = _allocate_unique_md_path(
                        sub_dir, f"{stem_pref}_{sanitize_slug(f_title, max_len=44)}", sub_stems
                    )
                    rendered = _render_element_slice(
                        f_elems,
                        rels,
                        zip_media,
                        out_figures_images_dir,
                        f"{appendix_id}_{stem_pref}",
                        img_counter,
                        "../../",
                    )
                    h1_str = (
                        f"# {app_label} — {f_title}"
                        if is_preamble
                        else f"# {app_label} — Mẫu số {f_num}: {f_title}"
                    )
                    digest = _write_appendix_markdown(
                        form_path,
                        fm_title=f"{f_code} - {f_title}",
                        doc_num_str=doc_num_str,
                        roman_num=roman_num,
                        doc_type="form_template",
                        h1_line=h1_str,
                        rendered_body=rendered,
                        form_number=("" if is_preamble else f_code),
                    )
                    rel_p = f"{DIR_TEMPLATES}/{appendix_id}/{form_path.name}"
                    tpl_records.append(
                        {
                            "template_id": f"{appendix_id}_{form_path.stem}",
                            "code": f_code,
                            "title": f_title,
                            "appendix_id": appendix_id,
                            "rel_path": rel_p,
                            "sha256": digest,
                        }
                    )
                    link_lines.append(
                        f"- 📄 **[{app_label} - {f_title if is_preamble else f'{f_code}: {f_title}'}](./{rel_p})**"
                    )
            else:
                slug_title = sanitize_slug(app_title, max_len=44)
                base_stem = (
                    f"{appendix_id}_{slug_title}"
                    if slug_title and not slug_title.startswith("phu_luc_")
                    else appendix_id
                )
                tpl_path = _allocate_unique_md_path(out_templates_dir, base_stem, root_tpl_stems)
                rendered = _render_element_slice(
                    app_elems,
                    rels,
                    zip_media,
                    out_figures_images_dir,
                    appendix_id,
                    img_counter,
                    "../",
                )
                digest = _write_appendix_markdown(
                    tpl_path,
                    fm_title=app_title,
                    doc_num_str=doc_num_str,
                    roman_num=roman_num,
                    doc_type="form_template",
                    h1_line=f"# {app_label} — {app_title}",
                    rendered_body=rendered,
                )
                rel_p = f"{DIR_TEMPLATES}/{tpl_path.name}"
                tpl_records.append(
                    {
                        "template_id": tpl_path.stem,
                        "code": app_label,
                        "title": app_title,
                        "appendix_id": appendix_id,
                        "rel_path": rel_p,
                        "sha256": digest,
                    }
                )
                link_lines.append(f"- 📄 **[{app_label}: {app_title}](./{rel_p})**")
        else:
            out_annexes_dir.mkdir(parents=True, exist_ok=True)
            if out_annexes_dir.is_symlink():
                raise ValueError(f"Symlink annexes directory rejected: {out_annexes_dir}")
            slug_title = sanitize_slug(app_title, max_len=44)
            base_stem = (
                f"{appendix_id}_{slug_title}"
                if slug_title and not slug_title.startswith("phu_luc_")
                else appendix_id
            )
            annex_path = _allocate_unique_md_path(out_annexes_dir, base_stem, annex_stems)
            rendered = _render_element_slice(
                app_elems, rels, zip_media, out_figures_images_dir, appendix_id, img_counter, "../"
            )
            digest = _write_appendix_markdown(
                annex_path,
                fm_title=f"{app_label} — {app_title}",
                doc_num_str=doc_num_str,
                roman_num=roman_num,
                doc_type="normative_annex",
                h1_line=f"# {app_label} — {app_title}",
                rendered_body=rendered,
                anchor_id=appendix_id.replace("_", "-"),
            )
            rel_p = f"annexes/{annex_path.name}"
            annex_records.append(
                {
                    "annex_id": annex_path.stem,
                    "code": app_label,
                    "title": app_title,
                    "appendix_id": appendix_id,
                    "rel_path": rel_p,
                    "sha256": digest,
                }
            )
            link_lines.append(f"- 📊 **[{app_label}: {app_title}](./{rel_p})**")

    if tpl_records:
        write_templates_catalog_v25(
            bundle_dir, tpl_records, doc_id=bundle_dir.name, target_dir=out_templates_dir
        )

    appendix_links_md = ""
    if link_lines:
        comp_links = [
            lbl
            for cond, lbl in (
                (bool(annex_records), "[`./annexes/`](./annexes/)"),
                (bool(tpl_records), "[`./templates/`](./templates/)"),
                ((bundle_dir / "tables").is_dir(), "[`./tables/`](./tables/)"),
            )
            if cond
        ]
        comp_text = ", ".join(comp_links) if comp_links else "các ngăn kéo chuẩn hóa"
        appendix_links_md = (
            "\n\n---\n\n## 📑 HỆ THỐNG PHỤ LỤC BIỂU MẪU & BẢNG BIỂU KÈM THEO\n\n"
            f"> [!TIP]\n> Các Phụ lục quy phạm và Biểu mẫu hành chính của văn bản đã được chuẩn hóa 2D nguyên bản tại {comp_text}:\n\n"
            + "\n".join(link_lines)
            + "\n"
        )

    return {
        "templates": tpl_records,
        "annexes": annex_records,
        "figures_count": img_counter[0],
        "appendix_links_md": appendix_links_md,
    }
