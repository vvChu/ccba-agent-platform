"""3-Tier Semantic Table Classifier and Canonical 2D Grid Extractor (OKF v2.5 / ADR 0041, ADR 0046)."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from docx.table import Table
from docx.text.paragraph import Paragraph

from ccba_legal.constants import (
    CURRENT_OKF_SPEC,
    DIR_TABLES,
    TABLES_CATALOG_SCHEMA_VERSION,
)
from ccba_legal.converters._docx_zones import (
    CCBA_ZONE_ATTR,
    ZONE_ADMIN_HEADER,
    ZONE_ADMIN_SIGNATURE,
    ZONE_FORM_TEMPLATES,
    is_tvpl_attachment_banner,
    partition_docx_zones,
)
from ccba_legal.converters._table_grid_topology_v25 import (
    coalesce_same_leaf_header_subcolumns_v25,
    detect_and_merge_multirow_headers_v25,
    is_section_banner_span_text,
    order_and_normalize_footnotes_v25,
)
from ccba_legal.converters._table_schema_v25 import (
    build_table_rows_dicts,
    write_table_json_v25,
)
from ccba_legal.packager.slug_utils import sanitize_slug

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

NUMERIC_CELL_PATTERN = re.compile(
    r"(?:^\s*[\+\-]?\d+(?:[\.,]\d+)?\s*$)|"
    r"(?:\d+\s*(?:[\-–—~÷]|đến)\s*\d+)|"
    r"(?:\d+\s*%(?!\w))|"
    r"(?:\d+\s*(?:m[23²³]|mm[2²]|cm[23²³]|m/s|km/h|l/s|m3/h|m3/s|kg/m3|g/cm3|N/mm2|kN/m2|kN/m|daN/m2|m|cm|mm|km|kg|tấn|kN|MPa|kPa|Pa|bar|daN|ha|°C|s|h|W|kW|kVA|V|A|dB|lux)\b)|"
    r"(?:[\=\<\>\±\×\÷\≤\≥])"
)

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
    "đơn vị tính",
    "đường kính",
    "loại ống",
    "bội số",
]

_CAPTION_HEAD_RE = re.compile(
    r"^(?:Bảng|Biểu|Table)\s+(?:số\s+)?([0-9]+(?:[.\-_][0-9A-Za-z]+)*|[IVXLCDM]+|[A-Z](?:\.[0-9]+)+)"
    r"(?:\s*[-–—:\.]\s*(.+))?$",
    re.IGNORECASE,
)
_SECTION_HEADING_RE = re.compile(
    r"^(?:PHỤ\s+LỤC|PHẦN|CHƯƠNG|MỤC|Điều)\s+[0-9IVXLCDMA-Z]+",
    re.IGNORECASE,
)
_BARE_TABLE_TITLE_RE = re.compile(
    r"^(?:Bảng|Biểu|Table)\s+(?:số\s+)?[0-9A-Za-z.\-_]+\.?$",
    re.IGNORECASE,
)


def _extract_clean_tc_text(tc: Any, *, media_overrides: dict[str, str] | None = None) -> str:
    """Extract clean cell text directly owned by `tc`, excluding nested `<w:tbl>` and `<mc:Fallback>`."""
    qn_tc = f"{{{W_NS}}}tc"
    qn_p = f"{{{W_NS}}}p"
    qn_t = f"{{{W_NS}}}t"
    qn_sym = f"{{{W_NS}}}sym"
    qn_br = f"{{{W_NS}}}br"
    qn_tab = f"{{{W_NS}}}tab"
    qn_type = f"{{{W_NS}}}type"
    qn_del = f"{{{W_NS}}}del"
    qn_move_from = f"{{{W_NS}}}moveFrom"
    qn_instr = f"{{{W_NS}}}instrText"
    qn_fallback = f"{{{MC_NS}}}Fallback"
    qn_choice = f"{{{MC_NS}}}Choice"

    def _in_excluded_ancestor(el: Any) -> bool:
        for anc in el.iterancestors():
            if anc is tc:
                return False
            if anc.tag == qn_tc:
                return True
            if anc.tag in (qn_del, qn_move_from, qn_instr):
                return True
            if anc.tag == qn_fallback:
                parent_ac = anc.getparent()
                if parent_ac is not None:
                    choices = parent_ac.findall(f"./{qn_choice}")
                    if any(len(c) > 0 or bool("".join(c.itertext()).strip()) for c in choices):
                        return True
        return False

    p_lines: list[str] = []
    for p in tc.iter(qn_p):
        if _in_excluded_ancestor(p):
            continue
        chunks: list[str] = []
        for node in p.iter():
            if node is p or _in_excluded_ancestor(node):
                continue
            if node.tag == qn_t and node.text:
                chunks.append(node.text.replace("\xa0", " "))
            elif node.tag == qn_sym:
                from ccba_legal.converters._openxml_sym_decoder import decode_sym_char

                chunks.append(
                    decode_sym_char(node.get(f"{{{W_NS}}}font"), node.get(f"{{{W_NS}}}char")) or ""
                )
            elif node.tag == qn_tab:
                chunks.append(" ")
            elif node.tag == qn_br and node.get(qn_type) not in ("page", "column"):
                chunks.append("\n")
            elif (
                media_overrides
                and isinstance(node.tag, str)
                and node.tag.endswith(("}blip", "}imagedata"))
            ):
                rid = node.get(f"{{{R_NS}}}embed") or node.get(f"{{{R_NS}}}id")
                if rid and rid in media_overrides:
                    chunks.append(f" {media_overrides[rid]} ")
        raw_p = "".join(chunks)
        sub_lines = [" ".join(ln.split()) for ln in raw_p.splitlines()]
        sub_lines = [ln for ln in sub_lines if ln]
        if sub_lines:
            p_lines.append("\n".join(sub_lines))
    return "\n".join(p_lines).strip()


def _is_admin_layout_table(text: str, rows: int, cols: int, num_density: float = 0.0) -> bool:
    """Detect whether a small table is administrative header or signature block."""
    from ccba_legal.converters._openxml_sym_decoder import is_signature_block_table_v25

    if is_signature_block_table_v25(text, rows, cols, num_density):
        return True
    if num_density >= 0.30:
        return False
    if "nơi nhận:" in text and (
        "lưu: vt" in text
        or "kt." in text
        or "thủ tướng" in text
        or "bộ trưởng" in text
        or "chủ tịch" in text
    ):
        return True
    if rows <= 8 and cols <= 3:
        if any(k in text for k in LAYOUT_KEYWORDS) and not any(
            k in text for k in NORMATIVE_KEYWORDS
        ):
            return True
    return False


def _is_formula_frame_table(cell_texts: list[str], rows: int, cols: int) -> bool:
    """Detect 2-column formula frames with formula tags (e.g. '(1)', '(B.1)')."""
    if rows <= 2 and cols == 2:
        has_tag = any(re.match(r"^\(\d+[a-z]?\)$|^\([A-Z]\.\d+\)$", t) for t in cell_texts)
        has_empty = any(t == "" for t in cell_texts)
        if has_tag and (has_empty or len(cell_texts) <= 2):
            return True
    return False


def _dedupe_repeated_footnote(text: str) -> str:
    """Collapse verbatim repeated footnote strings produced by colSpan-merged footnote rows."""
    cleaned = " ".join(text.split()).strip()
    if len(cleaned) < 40:
        return cleaned
    for prefix_len in (40, 32, 24):
        if len(cleaned) < prefix_len * 2:
            continue
        prefix = cleaned[:prefix_len]
        second = cleaned.find(prefix, prefix_len)
        if second != -1:
            unit = cleaned[:second].strip()
            if unit and cleaned.replace(unit, "").strip() == "":
                return unit
    return cleaned


def _find_preceding_caption(
    blocks: list[tuple[str, Any]], block_idx: int
) -> tuple[str | None, str | None]:
    """Look backwards 1-5 paragraphs to find a table caption or `Phụ lục X` title."""
    trailing_subtitle: str | None = None
    for prev_idx in range(block_idx - 1, max(-1, block_idx - 6), -1):
        b_type, b_obj = blocks[prev_idx]
        if b_type != "p":
            break
        p_txt = " ".join(b_obj.text.replace("\xa0", " ").split()).strip()
        if not p_txt:
            continue
        if p_txt.lower().startswith("(kèm theo "):
            continue
        m_cap = _CAPTION_HEAD_RE.match(p_txt)
        if m_cap:
            cap_num = m_cap.group(1)
            inline_desc = (m_cap.group(2) or "").strip()
            if inline_desc:
                return cap_num, p_txt
            if trailing_subtitle:
                return cap_num, f"{p_txt.rstrip('.:')} — {trailing_subtitle}"
            return cap_num, p_txt
        m_app = re.match(r"^PHỤ\s+LỤC\s+([IVXLCDM0-9]+)\b[\s:\-–—\.]*(.*)$", p_txt, re.IGNORECASE)
        if m_app:
            app_num = m_app.group(1).upper()
            inline_desc = m_app.group(2).strip()
            desc = re.sub(
                r"\s*\(Kèm\s+theo\s+[^)]+\)\s*$",
                "",
                inline_desc or trailing_subtitle or "",
                flags=re.I,
            ).strip()
            full = f"Phụ lục {app_num} — {desc}" if desc else f"Phụ lục {app_num}"
            return f"pl_{app_num.lower()}", full[:160]
        if trailing_subtitle is None and len(p_txt) <= 200 and not p_txt.endswith((";", ":")):
            trailing_subtitle = p_txt
            continue
        break
    return None, None


def _enrich_table_title(
    raw_title: str,
    grid: list[list[str]],
    section_context: str,
) -> tuple[str, str]:
    """Apply 3-tier deterministic title enrichment (`caption` -> `banner_row` -> `section_context`)."""
    cleaned = " ".join(raw_title.split()).strip()
    if cleaned and not _BARE_TABLE_TITLE_RE.match(cleaned):
        return cleaned, "caption"

    base_label = cleaned.rstrip(".") if cleaned else "Bảng"
    if len(grid) >= 2:
        non_empty_r0 = [c.strip() for c in grid[0] if c.strip()]
        if (
            non_empty_r0
            and len(set(non_empty_r0)) == 1
            and len(non_empty_r0[0]) >= 8
            and non_empty_r0[0].lower() not in ("stt", "tt", "hạng mục")
        ):
            banner = " ".join(non_empty_r0[0].split())[:140]
            return f"{base_label} — {banner}", "banner_row"

    if section_context:
        ctx_clean = " ".join(section_context.split())[:120]
        return f"{base_label} ({ctx_clean})", "section_context"

    return base_label, "caption"


def _is_glossary_table(
    blocks: list[tuple[str, Any]], block_idx: int, cols: int, caption_num: str | None
) -> bool:
    """Detect 2-column symbol and abbreviation tables."""
    if cols == 2 and not caption_num:
        prev_context = " ".join(
            blocks[p_i][1].text.lower()
            for p_i in range(max(0, block_idx - 3), block_idx)
            if blocks[p_i][0] == "p"
        )
        if any(
            k in prev_context
            for k in ["ký hiệu", "chữ viết tắt", "từ viết tắt", "symbols", "abbreviations"]
        ):
            return True
    return False


_FORM_OR_STRUCT_STOP_RE = re.compile(
    r"^(?:Mẫu\s+số|MẪU\s+SỐ|Biểu\s+số|Chương|Mục|Phần|Phụ\s+lục|Điều)\s+",
    re.IGNORECASE,
)
_NUMBERED_NOTE_RE = re.compile(
    r"^(?:\(\d+\)|\d+\)|\(\*+\)|\[\d+\]|[a-zđ]\)|\([ivx]+\))\s*\S", re.IGNORECASE
)


def _harvest_table_footnotes(blocks: list[tuple[str, Any]], block_idx: int) -> list[str]:
    """Harvest footnote, numbered `(1)..(N)` note blocks, and symbol-legend lines below a table."""
    footnotes: list[str] = []
    in_legend = False
    in_numbered_notes = False
    next_idx = block_idx + 1
    while next_idx < len(blocks):
        next_type, next_obj = blocks[next_idx]
        if next_type == "tbl":
            break
        from ccba_legal.converters._openxml_sym_decoder import extract_paragraph_text_with_sym

        p_text = extract_paragraph_text_with_sym(next_obj)
        if not p_text:
            next_idx += 1
            continue
        low = p_text.lower()
        if (
            _SECTION_HEADING_RE.match(p_text)
            or _CAPTION_HEAD_RE.match(p_text)
            or _FORM_OR_STRUCT_STOP_RE.match(p_text)
        ):
            break
        if re.match(r"^[0-9A-ZĐ]+(?:\.[0-9]+)+\s+\S", p_text):
            break
        if low.startswith(("các ký hiệu trong bảng", "ký hiệu trong bảng")):
            footnotes.append(p_text)
            in_legend = True
            in_numbered_notes = False
            next_idx += 1
            continue
        if low.startswith(("chú thích", "ghi chú", "chú dẫn")):
            footnotes.append(p_text)
            in_legend = False
            in_numbered_notes = len(p_text) <= 28 and p_text.rstrip().endswith(":")
            next_idx += 1
            continue
        if footnotes and (p_text.startswith(("-", "+", "*")) or _NUMBERED_NOTE_RE.match(p_text)):
            if _NUMBERED_NOTE_RE.match(p_text):
                in_numbered_notes = True
            footnotes.append(p_text)
            next_idx += 1
            continue
        if in_numbered_notes and footnotes and len(footnotes) < 40:
            # Prose continuation paragraph inside active numbered footnote `(k)`
            footnotes[-1] = f"{footnotes[-1]} {p_text}".strip()
            next_idx += 1
            continue
        if in_legend and footnotes:
            footnotes[-1] = f"{footnotes[-1]} {p_text}".strip()
            next_idx += 1
            continue
        break
    return footnotes


def normalize_table_catalog_entry_v25(entry: dict[str, Any]) -> dict[str, Any]:
    """Normalize a table metadata entry into the single canonical OKF v2.5 schema."""
    table_id = str(entry.get("table_id") or entry.get("file_stem") or "bang_01").strip()
    file_stem = str(entry.get("file_stem") or table_id).strip()
    raw_num = entry.get("table_number")
    if not raw_num:
        raw_num = table_id.removeprefix("bang_")
    csv_path = str(
        entry.get("csv_path")
        or entry.get("csv_file")
        or entry.get("csv")
        or f"tables/csv/{file_stem}.csv"
    ).replace("\\", "/")
    json_path = str(
        entry.get("json_path")
        or entry.get("json_file")
        or entry.get("json")
        or f"tables/json/{file_stem}.json"
    ).replace("\\", "/")
    footnotes_raw = entry.get("footnotes")
    raw_fn_list = (
        [str(fn) for fn in footnotes_raw]
        if isinstance(footnotes_raw, list)
        else (list(footnotes_raw.values()) if isinstance(footnotes_raw, dict) else [])
    )
    footnotes_list = list(
        dict.fromkeys(_dedupe_repeated_footnote(fn) for fn in raw_fn_list if fn.strip())
    )
    headers_raw = entry.get("headers")
    headers_list = [str(h) for h in headers_raw] if isinstance(headers_raw, list) else []
    rows_count = int(entry.get("rows_count") or entry.get("rows") or 0)
    cols_count = int(entry.get("columns_count") or entry.get("cols") or len(headers_list))
    refs_raw = entry.get("referenced_by_clauses")
    refs_list = sorted({str(r) for r in refs_raw if r}) if isinstance(refs_raw, list) else []

    out_entry: dict[str, Any] = {
        "table_id": table_id,
        "file_stem": file_stem,
        "table_number": str(raw_num),
        "part_id": entry.get("part_id"),
        "archetype": str(entry.get("archetype") or "FLAT_MATRIX"),
        "title": str(entry.get("title") or table_id.replace("_", " ").title()),
        "title_source": str(entry.get("title_source") or "caption"),
        "rows_count": rows_count,
        "columns_count": cols_count,
        "headers": headers_list,
        "csv_path": csv_path,
        "json_path": json_path,
        "footnotes_count": int(entry.get("footnotes_count", len(footnotes_list))),
        "footnotes": footnotes_list,
        "pdf_page_start": entry.get("pdf_page_start"),
        "pdf_page_end": entry.get("pdf_page_end"),
        "referenced_by_clauses": refs_list,
    }
    if entry.get("unit"):
        out_entry["unit"] = str(entry["unit"])
    keep_br = entry.get("keep_soft_br_rows")
    if isinstance(keep_br, list) and keep_br:
        out_entry["keep_soft_br_rows"] = [int(x) for x in keep_br]
    return out_entry


def write_tables_catalog_v25(
    bundle_dir: Path,
    tables: list[dict[str, Any]],
    *,
    doc_id: str | None = None,
    target_dir: Path | None = None,
) -> dict[str, Any]:
    """Write the single canonical OKF v2.5 `tables/tables_catalog.json` dictionary."""
    tables_dir = target_dir if target_dir is not None else (bundle_dir / DIR_TABLES)
    tables_dir.mkdir(parents=True, exist_ok=True)
    normalized = [normalize_table_catalog_entry_v25(t) for t in tables]
    payload: dict[str, Any] = {
        "schema_version": TABLES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "doc_id": doc_id or bundle_dir.name,
        "total_tables": len(normalized),
        "tables": normalized,
    }
    (tables_dir / "tables_catalog.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def _export_table_files(
    grid: list[list[str]],
    headers: list[str],
    footnotes: list[str],
    table_slug: str,
    table_number: str,
    archetype: str,
    csv_dir: Path,
    json_dir: Path,
    bundle_dir: Path,
    title: str = "",
    title_source: str = "caption",
) -> dict[str, Any]:
    """Export 2D table grid to CSV and JSON files and return canonical v2.5 catalog entry."""
    csv_file = csv_dir / f"{table_slug}.csv"
    with open(csv_file, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerows(grid)

    row_dicts = build_table_rows_dicts(headers, grid[1:] if len(grid) > 1 else [])
    resolved_title = title or table_slug.replace("_", " ").title()
    json_file = json_dir / f"{table_slug}.json"
    written_json = write_table_json_v25(
        json_file,
        table_id=table_slug,
        table_number=table_number,
        title=resolved_title,
        headers=headers,
        rows=row_dicts,
        footnotes=footnotes,
        title_source=title_source,
        archetype=archetype,
    )

    return normalize_table_catalog_entry_v25(
        {
            "table_id": table_slug,
            "file_stem": table_slug,
            "table_number": table_number,
            "part_id": None,
            "archetype": archetype,
            "title": resolved_title,
            "title_source": title_source,
            "rows_count": written_json["rows_count"],
            "columns_count": len(headers),
            "headers": headers,
            "csv_path": f"tables/csv/{table_slug}.csv",
            "json_path": f"tables/json/{table_slug}.json",
            "footnotes_count": len(written_json["footnotes"]),
            "footnotes": written_json["footnotes"],
            "pdf_page_start": None,
            "pdf_page_end": None,
            "referenced_by_clauses": [],
        }
    )


def resolve_hierarchical_headers(grid: list[list[str]]) -> tuple[list[list[str]], list[str]]:
    """Combine 1..4-tier table headers into structured single-row composite headers."""
    return detect_and_merge_multirow_headers_v25(grid, max_tiers=4)


def _build_unique_table_slug(
    caption_num: str | None, table_counter: int, used_slugs: dict[str, int]
) -> tuple[str, str]:
    """Generate unique ASCII `bang_<id>` slug with collision suffix `_2`, `_3`."""
    clean_cap = caption_num.strip(".- \t") if caption_num else ""
    if clean_cap and clean_cap.isdigit():
        base_num = f"{int(clean_cap):02d}"
        base_slug = f"bang_{base_num}"
    elif clean_cap:
        base_num = clean_cap
        base_slug = f"bang_{sanitize_slug(clean_cap, max_len=24)}"
    else:
        base_num = f"{table_counter:02d}"
        base_slug = f"bang_{base_num}"

    count = used_slugs.get(base_slug, 0) + 1
    used_slugs[base_slug] = count
    final_slug = base_slug if count == 1 else f"{base_slug}_{count}"
    return final_slug, base_num


def classify_and_extract_tables(
    docx_path: Path | str | Any, bundle_dir: Path
) -> list[dict[str, Any]]:
    """Extract 2D data tables into `tables/csv`, `tables/json`, and `tables/tables_catalog.json` v2.5."""
    import docx.oxml
    import docx.oxml.table
    import docx.oxml.text.paragraph
    from docx import Document

    if hasattr(docx_path, "seek"):
        docx_path.seek(0)
    doc = Document(docx_path if not isinstance(docx_path, Path) else str(docx_path))

    # Ensure 5-Zone DOM tags exist even when invoked directly on an unsanitized DOCX
    has_zone_tags = any(
        child.get(CCBA_ZONE_ATTR) is not None for child in doc.element.body.iterchildren()
    )
    if not has_zone_tags:
        partition_docx_zones(doc.element, tag_dom=True)

    tables_dir = bundle_dir / DIR_TABLES
    staging_root = bundle_dir / ".tables_staging"
    if staging_root.exists():
        shutil.rmtree(staging_root)
    csv_dir = staging_root / "csv"
    json_dir = staging_root / "json"

    from ccba_legal.converters.technical_formulas import load_bundle_formula_overrides

    ov_root = bundle_dir.parent if bundle_dir.name.startswith(".") else bundle_dir
    raw_overrides = load_bundle_formula_overrides(ov_root)
    rid_to_latex: dict[str, str] = {}
    if raw_overrides:
        for rel_id, rel in doc.part.rels.items():
            hit = raw_overrides.get(rel_id) or raw_overrides.get(rel_id.lower())
            if not hit and getattr(rel, "is_external", False) is False:
                tgt_part = getattr(rel, "_target", None)
                blob = getattr(tgt_part, "blob", None)
                if isinstance(blob, (bytes, bytearray)):
                    sha = hashlib.sha256(blob).hexdigest().lower()
                    hit = raw_overrides.get(sha[:8]) or raw_overrides.get(sha)
            if hit and hit[1] and not hit[1].strip().startswith("DIAGRAM:"):
                val_s = hit[1].strip()
                rid_to_latex[rel_id] = (
                    val_s.removeprefix("TEXT:").strip()
                    if val_s.startswith("TEXT:")
                    else f"${val_s.strip('$').strip()}$"
                )

    blocks: list[tuple[str, Any]] = []
    for child in doc.element.body.iterchildren():
        if isinstance(child, docx.oxml.text.paragraph.CT_P):
            blocks.append(("p", Paragraph(child, doc)))
        elif isinstance(child, docx.oxml.table.CT_Tbl):
            blocks.append(("tbl", Table(child, doc)))

    extracted_tables: list[dict[str, Any]] = []
    used_slugs: dict[str, int] = {}
    table_counter = 0
    current_section_context = ""

    try:
        for block_idx, (b_type, obj) in enumerate(blocks):
            if b_type == "p":
                p_txt = " ".join(obj.text.replace("\xa0", " ").split()).strip()
                if p_txt and _SECTION_HEADING_RE.match(p_txt):
                    current_section_context = p_txt[:140]
                continue

            table = obj
            tbl_element = table._element
            zone = tbl_element.get(CCBA_ZONE_ATTR, "")
            if zone in (ZONE_ADMIN_HEADER, ZONE_ADMIN_SIGNATURE, ZONE_FORM_TEMPLATES):
                continue
            if is_tvpl_attachment_banner(tbl_element):
                continue

            rows_xml = tbl_element.xpath("./w:tr")
            rows_cnt = len(rows_xml)
            grid_cols = tbl_element.xpath("./w:tblGrid/w:gridCol")
            max_tr_cols = max((len(tr.xpath("./w:tc")) for tr in rows_xml), default=0)
            num_grid_cols = len(grid_cols) if grid_cols else max_tr_cols
            if rows_cnt == 0 or num_grid_cols == 0:
                continue

            # Scope-safe cell reading (never invokes python-docx cell.text / CT_Tc.itertext())
            direct_cell_texts = [
                _extract_clean_tc_text(tc, media_overrides=rid_to_latex)
                for tr in rows_xml
                for tc in tr.xpath("./w:tc")
            ]
            num_density = 0.0
            if direct_cell_texts:
                num_cells = sum(1 for txt in direct_cell_texts if NUMERIC_CELL_PATTERN.search(txt))
                num_density = num_cells / len(direct_cell_texts)
            table_text = " ".join(txt.lower() for txt in direct_cell_texts)

            if _is_admin_layout_table(
                table_text, rows_cnt, num_grid_cols, num_density
            ) or _is_formula_frame_table(direct_cell_texts, rows_cnt, num_grid_cols):
                continue

            # Skip 2-column Form Directory TOC tables (e.g. `Mẫu số 01 | Đơn đề nghị...`)
            if num_grid_cols == 2 and rows_cnt >= 2 and direct_cell_texts:
                if re.match(r"^(?:Mẫu|Biểu)\s+số\s+0?1\b", direct_cell_texts[0], re.IGNORECASE):
                    continue

            caption_num, caption_title = _find_preceding_caption(blocks, block_idx)
            if _is_glossary_table(blocks, block_idx, num_grid_cols, caption_num):
                continue

            grid: list[list[str]] = []
            v_merge_col_values: dict[int, str] = {}
            internal_footnotes: list[str] = []

            for tr in rows_xml:
                row_cells: list[str] = []
                c_idx = 0
                for tc in tr.xpath("./w:tc"):
                    span_nodes = tc.xpath("./w:tcPr/w:gridSpan/@w:val")
                    grid_span = int(span_nodes[0]) if span_nodes and span_nodes[0].isdigit() else 1
                    vmerge_nodes = tc.xpath("./w:tcPr/w:vMerge")
                    cell_text = _extract_clean_tc_text(tc, media_overrides=rid_to_latex)

                    if vmerge_nodes:
                        v_val = vmerge_nodes[0].get(f"{{{W_NS}}}val", "")
                        if v_val == "restart":
                            v_merge_col_values[c_idx] = cell_text
                        else:
                            cell_text = v_merge_col_values.get(c_idx, cell_text)
                    else:
                        for k_clr in range(grid_span):
                            v_merge_col_values.pop(c_idx + k_clr, None)

                    if grid and is_section_banner_span_text(cell_text, grid_span, num_grid_cols):
                        row_cells.append(f"**{cell_text.strip('*')}**")
                        row_cells.extend([""] * (grid_span - 1))
                    else:
                        row_cells.extend([cell_text] * grid_span)
                    c_idx += grid_span

                if len(row_cells) < num_grid_cols:
                    row_cells.extend([""] * (num_grid_cols - len(row_cells)))
                elif len(row_cells) > num_grid_cols:
                    row_cells = row_cells[:num_grid_cols]

                if row_cells and any(row_cells):
                    non_empty = [c.strip() for c in row_cells if c.strip()]
                    first_text = non_empty[0] if non_empty else ""
                    first_clean = re.sub(r"^[\s\*_]+", "", first_text).lower()
                    if len(set(non_empty)) == 1 and first_clean.startswith(
                        ("ghi chú:", "chú thích:", "chú dẫn:", "ghi chú", "chú thích")
                    ):
                        internal_footnotes.append(_dedupe_repeated_footnote(first_text))
                        continue
                    grid.append(row_cells)

            if not grid:
                continue

            csv_dir.mkdir(parents=True, exist_ok=True)
            json_dir.mkdir(parents=True, exist_ok=True)

            table_counter += 1
            table_slug, table_number = _build_unique_table_slug(
                caption_num, table_counter, used_slugs
            )
            raw_title = caption_title or f"Bảng {table_number}"
            enriched_title, title_source = _enrich_table_title(
                raw_title, grid, current_section_context
            )
            norm_grid, headers = resolve_hierarchical_headers(grid)
            is_hier = len(norm_grid) < len(grid)
            if len(norm_grid) >= 2:
                from ccba_legal.converters._table_headerless_guard_v25 import (
                    dedupe_footnote_entries_v25,
                    prune_trailing_orphan_columns_v25,
                )

                headers, coalesced_data = coalesce_same_leaf_header_subcolumns_v25(
                    headers, norm_grid[1:]
                )
                headers, coalesced_data = prune_trailing_orphan_columns_v25(headers, coalesced_data)
                norm_grid = [headers, *coalesced_data]
            else:
                from ccba_legal.converters._table_headerless_guard_v25 import (
                    dedupe_footnote_entries_v25,
                )
            footnotes = dedupe_footnote_entries_v25(
                order_and_normalize_footnotes_v25(
                    internal_footnotes + _harvest_table_footnotes(blocks, block_idx)
                )
            )
            archetype = (
                "HIERARCHICAL_GRID"
                if is_hier
                else ("FOOTNOTE_RICH" if footnotes else "FLAT_MATRIX")
            )
            extracted_tables.append(
                _export_table_files(
                    norm_grid,
                    headers,
                    footnotes,
                    table_slug,
                    table_number,
                    archetype,
                    csv_dir,
                    json_dir,
                    bundle_dir,
                    title=enriched_title,
                    title_source=title_source,
                )
            )

        backup_dir = bundle_dir / ".tables_prev"
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)

        if extracted_tables:
            write_tables_catalog_v25(
                bundle_dir,
                extracted_tables,
                doc_id=bundle_dir.name,
                target_dir=staging_root,
            )

        if tables_dir.exists():
            tables_dir.rename(backup_dir)
        try:
            if extracted_tables:
                staging_root.rename(tables_dir)
            elif staging_root.exists():
                shutil.rmtree(staging_root, ignore_errors=True)
        except Exception:
            if backup_dir.exists() and not tables_dir.exists():
                backup_dir.rename(tables_dir)
            raise
        else:
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)
    except Exception:
        if staging_root.exists():
            shutil.rmtree(staging_root, ignore_errors=True)
        raise

    return extracted_tables
