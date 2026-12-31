# Copyright (c) 2026 CCBA. All rights reserved.
"""Specialized Heading & Annotation Handler for Technical Standards (OKF v2.4)."""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from ccba_legal.converters.standard.preprocessor import parse_part_number


def slugify_vietnamese(text: str) -> str:
    """Convert Vietnamese unicode string into clean semantic ASCII slug."""
    text = unicodedata.normalize("NFD", text)
    text = re.sub(r"[\u0300-\u036f]", "", text)
    text = text.replace("đ", "d").replace("Đ", "D")
    text = re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()
    return text[:45].rstrip("_")


def compose_standard_clause_anchor(ctx: Any, raw_num: str) -> str:
    """Compose collision-free anchor ID across `(multipart × annex)` namespaces (OKF v2.5)."""
    part_prefix = (
        f"{ctx.current_part}-"
        if (getattr(ctx, "is_multipart_doc", False) and getattr(ctx, "current_part", None))
        else ""
    )
    cleaned_parts: list[str] = []
    for tok in re.split(r"[.\-_]+", raw_num.strip()):
        if not tok:
            continue
        if tok.upper() == "Đ":
            cleaned_parts.append("dd")
        else:
            cleaned_parts.append(slugify_vietnamese(tok).replace("_", "-").lower())
    num_slug = "-".join(p for p in cleaned_parts if p)

    target = str(getattr(ctx, "current_target", "main") or "main")
    if target == "main":
        return f"muc-{part_prefix}{num_slug}"

    letter_slug = "dd" if target.upper() == "Đ" else slugify_vietnamese(target).lower()
    lead_tok = raw_num.split(".")[0].strip()
    lead_slug = "dd" if lead_tok.upper() == "Đ" else slugify_vietnamese(lead_tok).lower()
    if lead_tok.isalpha() and lead_slug == letter_slug:
        return f"muc-{part_prefix}{num_slug}"
    return f"phu-luc-{letter_slug}-{part_prefix}muc-{num_slug}"


_BOUNDARY_HDR_RE = re.compile(
    r"^(?:Bảng|BẢNG|Phụ\s+lục|PHỤ\s+LỤC|Chương|CHƯƠNG|Điều|ĐIỀU|PHẦN|Phần)\b"
)
_FIG_CAP_HEAD_RE = re.compile(
    r"^(?:Hình|HÌNH)\s+[0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*\s*(?:[\-–—:]|\.\s+[A-ZÀ-ỸĐ]|\((?:tiếp|kết))"
)
_MULTICOL_CALLOUT_RE = re.compile(r"(?:\t+|\s{3,})(?=[0-9]{1,2}\s{1,3}[A-ZÀ-ỸĐ“‟\"\(])")
FIGURE_LEGEND_SCAN_WINDOW = 32


def is_formula_frame_table_obj(tbl: Any) -> bool:
    """Return True when every row of `tbl` carries a parenthesized formula tag `(X.Y)`."""
    rows = list(getattr(tbl, "rows", []))
    return bool(rows) and all(
        any(re.match(r"^\([0-9A-Za-zĐđ\.]+\)$", c.text.strip()) for c in r.cells) for r in rows
    )


def block_has_figure_image(blk: tuple[str, Any]) -> bool:
    """Return True if a DOCX paragraph/table block carries a non-formula drawing/image."""
    el_obj = getattr(blk[1], "_element", getattr(blk[1], "_p", None))
    xml_s = getattr(el_obj, "xml", "") if el_obj is not None else ""
    if "blip" not in xml_s and "imagedata" not in xml_s:
        return False
    if blk[0] == "tbl":
        for r in blk[1].rows:
            if any(re.match(r"^\([0-9A-Za-zĐđ\.]+\)$", c.text.strip()) for c in r.cells):
                return False
    return True


_block_has_figure_image = block_has_figure_image


def has_upcoming_figure_caption(
    blocks: list[tuple[str, Any]], idx: int, window: int = FIGURE_LEGEND_SCAN_WINDOW
) -> bool:
    """Return True when a `Hình <tag>` caption follows `blocks[idx]` before any section/table boundary."""
    for f in range(idx + 1, min(len(blocks), idx + window)):
        if blocks[f][0] == "p":
            ft = blocks[f][1].text.strip()
            if _FIG_CAP_HEAD_RE.match(ft):
                return True
            if _BOUNDARY_HDR_RE.match(ft):
                return False
    return False


def is_between_figure_image_and_caption(blocks: list[tuple[str, Any]], idx: int) -> bool:
    """Return True when `blocks[idx]` is sandwiched between a figure's image and its `Hình` caption."""
    if not has_upcoming_figure_caption(blocks, idx):
        return False
    for b in range(idx - 1, max(-1, idx - FIGURE_LEGEND_SCAN_WINDOW), -1):
        if block_has_figure_image(blocks[b]):
            return True
        if blocks[b][0] == "p":
            bt = blocks[b][1].text.strip()
            if _FIG_CAP_HEAD_RE.match(bt) or _BOUNDARY_HDR_RE.match(bt):
                return False
    return False


def format_callout_columns(line_s: str) -> str:
    """Format single- or multi-column tab/space-aligned legend callout paragraph as clean bullet."""
    cols = [" ".join(c.split()) for c in _MULTICOL_CALLOUT_RE.split(line_s.strip()) if c.strip()]
    if len(cols) >= 2:
        return "- " + "; ".join(cols)
    s = cols[0] if cols else " ".join(line_s.split())
    return s if s.startswith(("-", "•", "\\-")) else f"- {s}"


def handle_structural_heading(
    ctx: Any,
    blocks: list[tuple[str, Any]],
    i: int,
    text: str,
    rendered_p: str,
    obj: Any,
) -> int | None:
    """Handle structural headings (Table, Annex, Section, Clause, Notes, Guides).

    Returns:
        Next block index if handled, or None to continue downstream processing.
    """
    from ccba_legal.converters.standard.strategy import render_paragraph_with_runs

    # 0. Multi-Part Standard Headings (e.g. PHẦN 1, PHẦN 2, or QCVN 07-1, QCVN 07-2) - ADR 0044
    m_part_phan = re.match(
        r"^\*{0,2}(?:PHẦN|Phần)\s+([0-9]+|[IVXLCDM]+)\b(?:\s*[:–—\-]\s*(.*))?$",
        text.strip(),
        re.IGNORECASE,
    )
    m_part_qcvn = re.match(
        r"^\*{0,2}(?:QCVN|TCVN)\s+[0-9]+-(\d+):[0-9]+(?:\/[A-Z0-9]+)?\*{0,2}$",
        text.strip(),
        re.IGNORECASE,
    )
    if m_part_phan:
        raw_num = m_part_phan.group(1)
        part_num = parse_part_number(raw_num)
        if part_num is not None:
            ctx.current_part = f"p{part_num:02d}"
            ctx.current_target = "main"
            ctx.current_article_num = ""
            ctx.prev_para_opens_list = False
            part_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
            clean_title = re.sub(
                r"^\*{0,2}(?:PHẦN|Phần)\s+(?:[0-9]+|[IVXLCDM]+)\s*[:–—\-]*\s*",
                "",
                part_rendered,
                flags=re.IGNORECASE,
            ).strip()
            hdr_text = f"PHẦN {part_num}" + (f" — {clean_title}" if clean_title else "")
            ctx.emit(f'\n<a id="phan-{ctx.current_part}"></a>\n# {hdr_text.upper()}\n\n')
            ctx.state_mgr.reset()
            return i + 1
    elif m_part_qcvn:
        part_num = int(m_part_qcvn.group(1))
        ctx.current_part = f"p{part_num:02d}"
        ctx.current_target = "main"
        ctx.current_article_num = ""
        ctx.prev_para_opens_list = False

    # 0B. Hybrid Administrative Chapter / Article Headings inside QCVN (e.g. Chương I, Điều 1.)
    m_chap_qcvn = re.match(
        r"^\*{0,2}(?:CHƯƠNG|Chương)\s+([IVXLCDM0-9]+)\b[\.\:\s\-–—]*(.*)$",
        text.strip(),
    )
    if m_chap_qcvn:
        ctx.current_article_num = ""
        ctx.prev_para_opens_list = False
        chap_id = slugify_vietnamese(m_chap_qcvn.group(1)).lower()
        chap_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex).strip("* ")
        ctx.emit(f'\n<a id="chuong-{chap_id}"></a>\n## {chap_rendered.upper()}\n\n')
        ctx.state_mgr.reset()
        return i + 1

    m_art_qcvn = re.match(
        r"^\*{0,2}Điều\s+([0-9]+[a-zA-ZđĐ]?)\b[\.\:\s\-–—]*(.*)$",
        text.strip(),
        re.IGNORECASE,
    )
    if m_art_qcvn:
        art_num = m_art_qcvn.group(1).lower()
        ctx.current_article_num = art_num
        ctx.prev_para_opens_list = text.rstrip().endswith(":")
        art_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex).strip("* ")
        ctx.emit(f'\n<a id="dieu-{art_num}"></a>\n### {art_rendered}\n\n')
        ctx.state_mgr.reset()
        return i + 1

    # 1. Table Caption
    m_tbl = re.match(
        r"^(?:Bảng|BẢNG)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*(?:[\.\-–—:]\s*(.+))?$", text
    )
    if m_tbl:
        ctx.last_table_caption_num = m_tbl.group(1)
        cap_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        clean_cap = re.sub(
            r"^(?:Bảng|BẢNG)\s+[0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*\s*[\.\-–—:]*\s*",
            "",
            cap_rendered,
        ).strip()
        if clean_cap:
            ctx.last_table_caption = f"Bảng {ctx.last_table_caption_num} - {clean_cap}"
        else:
            ctx.last_table_caption = f"Bảng {ctx.last_table_caption_num}"
        ctx.state_mgr.reset()
        return i + 1

    # Ignore continuation markers like "Phụ lục 3 - (kết thúc)"
    if re.search(r"\(kết\s+thúc\)", text, re.IGNORECASE):
        return i + 1

    # 2. Annex Heading (strip leading markdown symbols/whitespace)
    clean_annex_candidate = re.sub(r"^[#*_>\s\-]+", "", text).strip()
    m_annex = re.match(
        r"^(?:Phụ\s+lục|PHỤ\s+LỤC)(?:\s+([A-ZĐ]|[IVXLCDM]+|[0-9]+))?\b(?:\s*[\.\-–—:])?(?:\s*\(([^)]+)\))?(?:\s*[\.\-–—:])?\s*(.*)$",
        clean_annex_candidate,
        re.IGNORECASE,
    )
    if m_annex:
        raw_num = m_annex.group(1)
        a_letter = raw_num.upper() if raw_num else "1"
        a_type = (m_annex.group(2) or "").strip()
        a_title = (m_annex.group(3) or "").strip()
        m_trailing_type = re.search(
            r"\((Tham khảo|Quy định|tham khảo|quy định)\)\s*$", a_title, re.IGNORECASE
        )
        if m_trailing_type:
            if not a_type:
                a_type = m_trailing_type.group(1).capitalize()
            a_title = a_title[: m_trailing_type.start()].strip()

        if not a_type and i + 1 < len(blocks) and blocks[i + 1][0] == "p":
            ntxt = blocks[i + 1][1].text.strip()
            if ntxt.startswith("(") and ntxt.endswith(")"):
                a_type = ntxt.strip("() ").capitalize()
                i += 1
        if not a_title and i + 1 < len(blocks) and blocks[i + 1][0] == "p":
            ntxt2 = blocks[i + 1][1].text.strip()
            if not re.match(r"^[0-9A-Z]+\.", ntxt2) and not ntxt2.startswith(
                ("Bảng", "Hình", "Phụ lục", "PHỤ LỤC")
            ):
                a_title = ntxt2
                i += 1

        # Prevent duplicate annex headings (e.g. trailing Table of Contents) from wiping existing populated buffer
        if a_letter in ctx.annex_buffers and len(ctx.annex_buffers[a_letter].get("parts", [])) > 1:
            ctx.current_target = "main"
            return i + 1

        # Standardize subscripts and KaTeX in annex title
        clean_title = a_title
        clean_title = re.sub(r"\bR0\b", "$R_0$", clean_title)
        clean_title = re.sub(r"\bRa\b", "$R_a$", clean_title)
        clean_title = re.sub(
            r"\(\s*m2[\.\s]*K/W\s*\)", r"($m^2$.K/W)", clean_title, flags=re.IGNORECASE
        )
        clean_title = re.sub(r"\bm2\b", r"$m^2$", clean_title)

        clean_title_slug = slugify_vietnamese(a_title)
        letter_slug = "dd" if a_letter.upper() == "Đ" else slugify_vietnamese(a_letter).lower()
        slug = (
            f"phu_luc_{letter_slug}_{clean_title_slug}"
            if clean_title_slug
            else f"phu_luc_{letter_slug}"
        )
        ctx.current_target = a_letter
        ctx.current_article_num = ""
        ctx.prev_para_opens_list = False
        anchor = f"phu-luc-{letter_slug}"
        hdr = (
            "## PHỤ LỤC"
            + (f" {a_letter}" if raw_num else "")
            + (f" ({a_type})" if a_type else "")
            + (f" — {clean_title}" if clean_title else "")
        )
        ctx.annex_buffers[a_letter] = {
            "slug": slug,
            "title": clean_title,
            "type": a_type or "Quy định",
            "anchor": anchor,
            "parts": [f'\n<a id="{anchor}"></a>\n{hdr}\n\n'],
        }
        ctx.state_mgr.reset()
        return i + 1

    # 3. Standard Footnotes (e.g. 1 $^{1}$ TCVN... or $^{1}$ TCVN...)
    if rendered_p.startswith(("$^{", "^")) or re.match(r"^[0-9]+\s+(?:TCVN|QCVN|ISO)\b", text):
        ctx.emit(f"\n- {rendered_p}\n\n")
        ctx.state_mgr.reset()
        return i + 1

    in_fig_sandwich = is_between_figure_image_and_caption(blocks, i)
    if in_fig_sandwich and re.match(r"^(?:[1-9][0-9]?|[A-Z])(?:\.[0-9]+)*\.?\s+\S", text):
        raw_p = (
            obj.text
            if hasattr(obj, "text") and _MULTICOL_CALLOUT_RE.search(obj.text)
            else rendered_p
        )
        ctx.emit(f"{format_callout_columns(raw_p)}\n\n")
        ctx.state_mgr.reset()
        return i + 1

    # 3B. Numbered Clause inside `Điều X` (Hybrid Administrative QCVN) or Enumerated List after `:`
    m_sec = re.match(r"^([1-9][0-9]?)\.?\s+([^\s][^\n]*)", text)
    if m_sec is not None and bool(getattr(ctx, "current_article_num", "")):
        k_num = m_sec.group(1)
        k_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        k_body = re.sub(rf"^{re.escape(k_num)}\.?\s+", "", k_rendered).strip()
        art_id = ctx.current_article_num
        ctx.prev_para_opens_list = text.rstrip().endswith(":")
        ctx.emit(f'\n<a id="dieu-{art_id}-khoan-{k_num}"></a>\n**{k_num}.** {k_body}\n\n')
        ctx.state_mgr.reset()
        return i + 1

    if m_sec is not None and bool(getattr(ctx, "prev_para_opens_list", False)):
        k_num = m_sec.group(1)
        k_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        k_body = re.sub(rf"^{re.escape(k_num)}\.?\s+", "", k_rendered).strip()
        if not text.rstrip().endswith(";"):
            ctx.prev_para_opens_list = text.rstrip().endswith(":")
        ctx.emit(f"{k_num}. {k_body}\n\n")
        ctx.state_mgr.reset()
        return i + 1

    # 4. Section Heading (1 to 99)
    if (
        m_sec
        and m_sec.group(2)[0].isupper()
        and not text.rstrip().endswith((";", ":"))
        and not re.search(
            r"\b(?:phải\s+đảm\s+bảo|chịu\s+sự\s+kiểm\s+tra|có\s+hiệu\s+lực\s+thi\s+hành|"
            r"thay\s+thế\s+cho|được\s+quy\s+định\s+trong\s+bảng)\b",
            text,
            re.IGNORECASE,
        )
        and "…" not in text
        and "..." not in text
        and not _MULTICOL_CALLOUT_RE.search(getattr(obj, "text", text))
        and not m_sec.group(2).startswith(("-", "–", "—", ":", "$^", "^"))
        and not re.match(
            r"^(?:TCVN|QCVN|ISO|mm|cm|dm|km|m|kg|kn|mpa|gpa|kpa|pa|và)\b",
            m_sec.group(2).strip(),
            re.IGNORECASE,
        )
        and len(m_sec.group(2).split()) < 18
        and not m_sec.group(2)
        .lower()
        .startswith(
            (
                "đối với",
                "khi",
                "lấy",
                "tính",
                "theo",
                "như",
                "nếu",
                "ở",
                "trong",
                "trường hợp",
                "thời gian",
                "tiêu chuẩn nước",
                "lưu lượng nước",
                "nước làm nguội",
                "trên đường",
                "các van",
                "máy bơm",
                "bán kính",
                "áp lực",
                "không được",
                "cho phép",
                "mặt ngoài",
                "tủ chữa cháy",
                "chỉ được",
                "các mối liên kết",
                "số lượng phương tiện",
            )
        )
    ):
        sec_num = m_sec.group(1)
        sec_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        sec_title = re.sub(rf"^{re.escape(sec_num)}\.?\s+", "", sec_rendered).strip().rstrip(".")
        anchor_id = compose_standard_clause_anchor(ctx, sec_num)
        ctx.prev_para_opens_list = False
        ctx.emit(f'\n<a id="{anchor_id}"></a>\n## {sec_num}  {sec_title.upper()}\n\n')
        ctx.state_mgr.reset()
        return i + 1

    # 4. Clause Heading (e.g. 1.1, 10.2.1, F.1, G.2.1)
    m_clause = re.match(r"^([A-ZĐ]|[1-9][0-9]?)\.([0-9]+(?:\.[0-9]+)*)\.?\s+([^\n]+)", text)
    if m_clause:
        cl_num = f"{m_clause.group(1)}.{m_clause.group(2)}"
        cl_rendered = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        cl_title = re.sub(
            rf"^{re.escape(m_clause.group(1))}\.{re.escape(m_clause.group(2))}\.?\s+",
            "",
            cl_rendered,
        ).strip()
        anchor = compose_standard_clause_anchor(ctx, cl_num)
        ctx.prev_para_opens_list = text.rstrip().endswith(":")
        ctx.emit(f'\n<a id="{anchor}"></a>\n### {cl_num}  {cl_title}\n\n')
        ctx.state_mgr.reset()
        return i + 1

    # 5. Technical Notes (CHÚ THÍCH)
    if re.match(r"^(?:\*\*)?(?:CHÚ\s+THÍCH|Chú\s+thích)", text, re.IGNORECASE):
        m_num = re.search(r"^(?:\*\*)?(?:CHÚ\s+THÍCH|Chú\s+thích)\s*([0-9]+)", text, re.IGNORECASE)
        prefix = (
            f"**CHÚ THÍCH {m_num.group(1)}:**" if m_num and m_num.group(1) else "**CHÚ THÍCH:**"
        )
        rendered_note = render_paragraph_with_runs(obj, rid_to_katex=ctx.rid_to_katex)
        rendered_note_clean = re.sub(
            r"^(?:\*\*)?(?:CHÚ\s+THÍCH|Chú\s+thích)\s*([0-9]+)?\s*[:–-]\s*(?:\*\*)?\s*",
            "",
            rendered_note,
            flags=re.IGNORECASE,
        ).strip()
        ctx.emit(f"{prefix} {rendered_note_clean}\n\n")
        ctx.state_mgr.reset()
        return i + 1

    # 6. Diagram Guides (CHÚ DẪN)
    if re.match(r"^(?:\*\*)?(?:CHÚ\s+DẪN|Chú\s+dẫn)\b", text, re.IGNORECASE):
        ctx.state_mgr.reset()
        rest_cd = re.sub(
            r"^(?:\*\*)?(?:CHÚ\s+DẪN|Chú\s+dẫn)\s*[:–-]?\s*(?:\*\*)?\s*",
            "",
            rendered_p,
            flags=re.IGNORECASE,
        ).strip()
        ctx.emit(f"**CHÚ DẪN:** {rest_cd}\n\n" if rest_cd else "**CHÚ DẪN:**\n\n")
        return i + 1

    # 7. Numbered guide list (e.g. 1 - Cốt thép dọc; 2 - Dầm phụ)
    if re.match(r"^[0-9]+\s*[-–—]\s*", text) and not re.match(r"^[0-9]+\.[0-9]+", text):
        ctx.state_mgr.reset()
        ctx.emit(f"{rendered_p}\n\n")
        return i + 1

    # 8. Unit Note right before table (Single-Emit with transparent empty <w:p> lookahead)
    if re.match(r"^(?:\t|\s)*(?:Đơn vị tính(?:\s+bằng)?|ĐƠN VỊ TÍNH)\s*(.+)$", text, re.IGNORECASE):
        unit_txt = re.sub(
            r"^(?:Đơn vị tính(?:\s+bằng)?|ĐƠN VỊ TÍNH)\s*", "", text.strip(), flags=re.IGNORECASE
        ).strip()
        unit_txt = re.sub(r"^[:–—\-]\s*", "", unit_txt).strip()
        unit_line = f"Đơn vị tính bằng {unit_txt}"

        def _is_transparent_empty_p(blk: tuple[str, Any]) -> bool:
            if blk[0] != "p":
                return False
            p_obj = blk[1]
            if p_obj.text.strip():
                return False
            xml_s = p_obj._p.xml
            return not any(tok in xml_s for tok in ("imagedata", "blip", "oMath", "OLEObject"))

        def _is_data_table_idx(idx_t: int) -> bool:
            return (
                idx_t < len(blocks)
                and blocks[idx_t][0] == "tbl"
                and not is_formula_frame_table_obj(blocks[idx_t][1])
                and not is_between_figure_image_and_caption(blocks, idx_t)
            )

        j = i + 1
        while j < len(blocks) and _is_transparent_empty_p(blocks[j]):
            j += 1
        attaches_to_table = False
        if j < len(blocks):
            if _is_data_table_idx(j):
                attaches_to_table = True
            elif blocks[j][0] == "p" and re.match(
                r"^(?:Bảng|BẢNG)\s+[0-9A-Za-zĐđ]+", blocks[j][1].text.strip()
            ):
                k = j + 1
                while k < len(blocks) and _is_transparent_empty_p(blocks[k]):
                    k += 1
                attaches_to_table = _is_data_table_idx(k)

        if attaches_to_table:
            ctx.last_table_unit = unit_line
        else:
            ctx.emit(f"{rendered_p}\n\n")
        ctx.state_mgr.reset()
        return i + 1

    return None
