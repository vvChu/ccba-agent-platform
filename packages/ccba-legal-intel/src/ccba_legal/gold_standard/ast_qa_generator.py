"""AST Clause, Hierarchical Breadcrumb, PDF Page Locator & 1-Hop Adjacency Generator (OKF v2.5 / ADR 0046)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from ccba_legal._pdf_span_locator import (
    PdfPageIndex,
    locate_clause_spans_v25,
    locate_pdf_page_spans_v25,
    locate_table_spans_v25,
    locate_template_spans_v25,
    norm_vi_tokens,
    sort_annex_paths_v25,
)
from ccba_legal.packager.slug_utils import sanitize_slug
from ccba_legal.provenance import classify_pdf_origin

_PART_OR_CHAPTER_RE = re.compile(
    r"^(?:PHẦN|CHƯƠNG|PHỤ\s+LỤC)\s+[IVXLCDM0-9A-Z]+\b|^[0-9]+\.\s+[A-ZÀ-ỸĐ]{2,}",
    re.IGNORECASE,
)
_SECTION_MUC_RE = re.compile(r"^MỤC\s+[0-9IVXLCDM]+\b|^[0-9]+\.[0-9]+\s+\S+", re.IGNORECASE)
_ARTICLE_HEAD_RE = re.compile(r"^Điều\s+[0-9]+[a-zđ]?\b", re.IGNORECASE)

_TABLE_REF_RE = re.compile(
    r"\b(?:Bảng|Biểu)\s+(?:số\s+)?([0-9]+(?:[.\-_][0-9A-Za-z]+)*|[A-Z](?:\.[0-9]+)+)\b"
    r"|tables/(?:csv|json)/(bang_[a-z0-9_]+)\.(?:csv|json)"
    r"|#(bang-[a-z0-9\-]+)",
    re.IGNORECASE,
)
_TEMPLATE_REF_RE = re.compile(
    r"\bMẫu\s+số\s+([0-9]+[a-zA-Z]?)\b|\bPhụ\s+lục\s+([IVXLCDM0-9]+)\b",
    re.IGNORECASE,
)
_INTERNAL_ART_REF_RE = re.compile(
    r"(?:khoản\s+([0-9]+)\s+)?Điều\s+([0-9]+[a-zđ]?)\b",
    re.IGNORECASE,
)
_EXTERNAL_DOC_REF_RE = re.compile(
    r"\b(\d{1,4}/\d{4}/(?:QH\d+|NĐ-CP|TT-[A-ZĐ]+|QĐ-TTg|NQ-CP|UBTVQH\d+))\b"
    r"|\b((?:QCVN|TCVN)\s+\d+(?:[\-:]\d+)?(?:/[A-Z]+)?)\b",
)
_ASSET_ANCHOR_ID_RE = re.compile(r"^(?:formula|hinh|bang)-", re.IGNORECASE)
_VBHN_AMEND_MARKER_RE = re.compile(
    r"[\[(](?:Sửa\s+đổi|SĐ\s+\d|Bổ\s+sung|Bãi\s+bỏ|Thay\s+thế)[^\]\)]*[\])]",
    re.IGNORECASE,
)


def _attach_vbhn_amendment_pdf_spans(
    out_dir: Path, clauses: list[dict[str, Any]], clause_slices: list[str]
) -> None:
    """Link VBHN amended clauses to `sources/sd*_*.pdf` page spans when available."""
    sources_dir = out_dir / "sources"
    if not sources_dir.is_dir():
        return
    amend_pdfs = sorted(
        (p for p in sources_dir.glob("sd*_*.pdf") if not p.name.endswith("_raw_scan.pdf")),
        key=lambda p: p.name,
    )
    if not amend_pdfs:
        return
    amend_pdf = amend_pdfs[0]
    amend_idx = PdfPageIndex.from_pdf(amend_pdf)
    rel_pdf = f"sources/{amend_pdf.name}"
    target_indices: list[int] = []
    queries: list[str] = []
    for idx, (clause, sl) in enumerate(zip(clauses, clause_slices, strict=True)):
        title = str(clause.get("title") or "")
        if _VBHN_AMEND_MARKER_RE.search(title) or _VBHN_AMEND_MARKER_RE.search(sl):
            target_indices.append(idx)
            queries.append(f"{title}\n{sl[:500]}")
    if not queries:
        return
    if amend_idx is None:
        for c_idx in target_indices:
            clauses[c_idx]["amendment_pdf_path"] = rel_pdf
            clauses[c_idx]["amendment_pdf_pages"] = []
        return
    spans = locate_pdf_page_spans_v25(
        None,
        queries,
        normalize_fn=lambda s: " ".join(norm_vi_tokens(s)),
        monotonic=False,
        preloaded_pages=amend_idx.raw_pages,
    )
    for c_idx, (a_start, a_end) in zip(target_indices, spans, strict=True):
        if a_start is not None:
            clauses[c_idx]["amendment_pdf_path"] = rel_pdf
            clauses[c_idx]["amendment_pdf_pages"] = (
                [a_start] if (a_end is None or a_end == a_start) else [a_start, a_end]
            )


def _clean_markdown_syntax(text: str) -> str:
    """Remove markdown bold/italic syntax (** and __), HTML tags, and excessive markers."""
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"^[#\s]+", "", text)
    return text.strip(" *_\t\r\n")


def _load_bundle_pdf_info(bundle_dir: Path, meta_dict: dict[str, Any]) -> tuple[Path | None, str]:
    """Locate primary PDF path and classify 4-tier `pdf_origin` for page span grounding."""
    raw_pdf_path = str(meta_dict.get("pdf_path") or f"sources/{bundle_dir.name}.pdf").replace(
        "\\", "/"
    )
    candidates = [
        bundle_dir / raw_pdf_path.lstrip("./"),
        bundle_dir / "sources" / Path(raw_pdf_path).name,
        bundle_dir / "sources" / f"{bundle_dir.name}.pdf",
    ]
    if (bundle_dir / "sources").is_dir():
        candidates.extend(
            sorted(
                (
                    p
                    for p in (bundle_dir / "sources").glob("*.pdf")
                    if not p.name.endswith("_raw_scan.pdf")
                ),
                key=lambda p: p.name,
            )
        )
    pdf_path = next((c for c in candidates if c.is_file()), None)
    raw_scans = (
        sorted((bundle_dir / "sources").glob("*_raw_scan.pdf"), key=lambda p: p.name)
        if (bundle_dir / "sources").is_dir()
        else []
    )
    declared_origin = str(meta_dict.get("pdf_origin") or "").strip() or None
    pdf_origin = classify_pdf_origin(
        pdf_path,
        raw_scans[0] if raw_scans else None,
        declared_origin,
    )
    return pdf_path, pdf_origin


def _build_catalog_lookups(
    bundle_dir: Path,
) -> tuple[
    dict[str, Any] | None,
    dict[str, str],
    dict[str, Any] | None,
    dict[str, list[str]],
]:
    """Load `tables_catalog.json` and `templates_catalog.json` into lookup dictionaries."""
    tables_payload: dict[str, Any] | None = None
    table_lookup: dict[str, str] = {}
    tbl_cat_path = bundle_dir / "tables" / "tables_catalog.json"
    if tbl_cat_path.is_file():
        try:
            loaded = json.loads(tbl_cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("tables"), list):
                tables_payload = loaded
                for item in loaded["tables"]:
                    if not isinstance(item, dict):
                        continue
                    tid = str(item.get("table_id") or "")
                    if not tid:
                        continue
                    table_lookup[tid.lower()] = tid
                    table_lookup[tid.lower().replace("_", "-")] = tid
                    tnum = str(item.get("table_number") or "").strip().lower()
                    if tnum:
                        table_lookup.setdefault(tnum, tid)
                        if tnum.isdigit():
                            table_lookup.setdefault(str(int(tnum)), tid)
                            table_lookup.setdefault(f"{int(tnum):02d}", tid)
        except (OSError, json.JSONDecodeError):
            tables_payload = None

    templates_payload: dict[str, Any] | None = None
    template_lookup: dict[str, list[str]] = {}
    tpl_cat_path = bundle_dir / "templates" / "templates_catalog.json"
    if tpl_cat_path.is_file():
        try:
            loaded = json.loads(tpl_cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("templates"), list):
                templates_payload = loaded
                for item in loaded["templates"]:
                    if not isinstance(item, dict):
                        continue
                    tpid = str(item.get("template_id") or "")
                    if not tpid:
                        continue
                    code = str(item.get("code") or "").strip().lower()
                    m_code = re.search(r"mẫu\s+số\s+([0-9a-z]+)", code)
                    if m_code:
                        raw_c = m_code.group(1)
                        template_lookup.setdefault(f"mau:{raw_c}", []).append(tpid)
                        if raw_c.isdigit():
                            template_lookup.setdefault(f"mau:{int(raw_c)}", []).append(tpid)
                            template_lookup.setdefault(f"mau:{int(raw_c):02d}", []).append(tpid)
                    app_id = str(item.get("appendix_id") or "").strip().lower()
                    if app_id.startswith("phu_luc_"):
                        rom = app_id.removeprefix("phu_luc_")
                        template_lookup.setdefault(f"pl:{rom}", []).append(tpid)
        except (OSError, json.JSONDecodeError):
            templates_payload = None

    return tables_payload, table_lookup, templates_payload, template_lookup


def generate_bundle_ast_and_qa(
    bundle_dir: Path | str,
    output_dir: Path | None = None,
    doc_title: str | None = None,
    cong_bao_number: str | None = None,
    *,
    registry_lookup: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract OKF v2.5 `clauses.json` (`list[dict]`) + `qa_benchmark.json` with breadcrumbs, PDF pages & 1-hop adjacency."""
    target_bundle = Path(bundle_dir)
    if not target_bundle.is_dir() and target_bundle.is_file():
        target_bundle = target_bundle.parent
    out_dir = output_dir or target_bundle

    meta_dict: dict[str, Any] = {}
    meta_file = target_bundle / "metadata.yaml"
    if meta_file.exists():
        try:
            loaded_meta = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
            if isinstance(loaded_meta, dict):
                meta_dict = loaded_meta
                if not cong_bao_number and meta_dict.get("cong_bao_number"):
                    cong_bao_number = str(meta_dict["cong_bao_number"])
                if not doc_title and meta_dict.get("title"):
                    doc_title = str(meta_dict["title"])
        except Exception:
            meta_dict = {}

    self_doc_id = str(meta_dict.get("id") or target_bundle.name)
    doc_short = str(meta_dict.get("document_number") or doc_title or target_bundle.name).strip()
    core_files = sorted(
        (
            f
            for f in target_bundle.glob("*.md")
            if f.name not in ("index.md", "dead_ends.md", "log.md", "bang_so_sanh_thay_doi.md")
        ),
        key=lambda p: p.name,
    )
    annexes_dir = target_bundle / "annexes"
    annex_files = (
        sort_annex_paths_v25(list(annexes_dir.glob("*.md"))) if annexes_dir.exists() else []
    )
    all_files = core_files + annex_files

    seen_anchors: set[str] = set()
    clauses: list[dict[str, Any]] = []
    clause_slices: list[str] = []
    qa_list: list[dict[str, Any]] = []
    anchor_pattern = re.compile(r'<a\s+[^>]*?\b(?:id|name)=["\']([^"\']+)["\']', re.IGNORECASE)
    title_prefix = doc_title or target_bundle.name
    clean_prefix = _clean_markdown_syntax(title_prefix)

    for md_path in all_files:
        rel_path = str(md_path.relative_to(target_bundle)).replace("\\", "/")
        content = md_path.read_text(encoding="utf-8")
        lines = content.splitlines()
        num_lines = len(lines)
        in_toc = False
        in_fm = False

        # Precompute active Chapter/Section breadcrumb per 1-indexed line
        line_chapter: dict[int, str] = {}
        line_muc: dict[int, str] = {}
        line_article: dict[int, str] = {}
        cur_chap = f"Phụ lục ({md_path.stem})" if rel_path.startswith("annexes/") else ""
        cur_muc = ""
        cur_art = ""

        file_anchors: list[tuple[int, str, str, list[str]]] = []
        file_asset_anchors: list[tuple[int, str, str]] = []
        for idx, line in enumerate(lines, 1):
            stripped = line.strip()
            if idx == 1 and stripped == "---":
                in_fm = True
                continue
            if in_fm:
                if stripped == "---":
                    in_fm = False
                continue
            if re.match(r"^##\s+MỤC\s+LỤC\s*$", stripped, re.IGNORECASE):
                in_toc = True
                continue
            if in_toc and (
                (stripped.startswith("#") and "MỤC LỤC" not in stripped.upper())
                or anchor_pattern.search(stripped)
            ):
                in_toc = False
            if in_toc:
                continue

            clean_line = _clean_markdown_syntax(stripped)
            if clean_line:
                if stripped.startswith("#") and _PART_OR_CHAPTER_RE.match(clean_line):
                    cur_chap = clean_line[:90]
                    cur_muc = ""
                    cur_art = ""
                elif stripped.startswith("#") and _SECTION_MUC_RE.match(clean_line):
                    cur_muc = clean_line[:90]
                    cur_art = ""
                elif _ARTICLE_HEAD_RE.match(clean_line):
                    cur_art = clean_line[:90]

            line_chapter[idx] = cur_chap
            line_muc[idx] = cur_muc
            line_article[idx] = cur_art

            line_norm_ancs: list[str] = []
            for m_anc in anchor_pattern.finditer(stripped):
                anc_id = m_anc.group(1)
                if _ASSET_ANCHOR_ID_RE.match(anc_id):
                    file_asset_anchors.append((idx, anc_id, stripped))
                    continue
                if anc_id in seen_anchors:
                    continue
                seen_anchors.add(anc_id)
                line_norm_ancs.append(anc_id)
            if line_norm_ancs:
                file_anchors.append((idx, line_norm_ancs[0], stripped, line_norm_ancs[1:]))

        if not file_anchors and file_asset_anchors:
            synth_id = f"annex-{md_path.stem.replace('_', '-')}"
            if synth_id not in seen_anchors:
                seen_anchors.add(synth_id)
                first_heading = next(
                    (ln.strip() for ln in lines[:30] if ln.strip().startswith("#")),
                    md_path.stem,
                )
                file_anchors.append((1, synth_id, first_heading, []))

        child_asset_anchors = list(file_asset_anchors)

        for f_pos, (idx, anc_id, stripped, same_line_aliases) in enumerate(file_anchors):
            next_norm_idx = (
                file_anchors[f_pos + 1][0] if (f_pos + 1 < len(file_anchors)) else (num_lines + 1)
            )
            line_end = next_norm_idx - 1
            for next_idx in range(idx + 1, next_norm_idx):
                cur_line = lines[next_idx - 1].strip()
                if next_idx > idx + 1 and (cur_line.startswith("# ") or cur_line.startswith("## ")):
                    line_end = next_idx - 1
                    break

            while line_end > idx and not lines[line_end - 1].strip():
                line_end -= 1

            asset_low_bound = 1 if f_pos == 0 else idx
            enclosed_formulas: list[str] = []
            enclosed_figures: list[str] = []
            enclosed_table_anchors: list[str] = []
            for a_idx, a_id, _a_str in child_asset_anchors:
                if asset_low_bound <= a_idx < next_norm_idx:
                    low_aid = a_id.lower()
                    if low_aid.startswith("formula-"):
                        enclosed_formulas.append(a_id)
                    elif low_aid.startswith("hinh-"):
                        enclosed_figures.append(a_id)
                    elif low_aid.startswith("bang-"):
                        enclosed_table_anchors.append(a_id)

            clean_title = _clean_markdown_syntax(stripped)
            if not clean_title:
                for lookahead in range(idx, min(idx + 5, num_lines)):
                    candidate = lines[lookahead].strip()
                    if anchor_pattern.search(candidate):
                        break
                    candidate_clean = _clean_markdown_syntax(candidate)
                    if candidate_clean:
                        clean_title = candidate_clean
                        break
            if not clean_title:
                clean_title = anc_id

            issued_by_low = str(meta_dict.get("issued_by") or "").lower()
            doc_id_low = self_doc_id.lower()
            is_bca_doc = "bca" in doc_id_low or "công an" in issued_by_low
            is_fire_qcvn = "qcvn_06" in doc_id_low or "pccc" in doc_id_low
            jurisdiction = "CONG_AN" if is_bca_doc else "CQXD"
            if is_fire_qcvn and any(
                k in anc_id.lower()
                for k in ("chua-chay", "cuu-nan", "cap-nuoc", "muc-5", "muc-6", "phu-luc-i")
            ):
                jurisdiction = "CONG_AN"

            bc_parts = [doc_short]
            if line_chapter.get(idx) and line_chapter[idx] != clean_title:
                bc_parts.append(line_chapter[idx])
            if line_muc.get(idx) and line_muc[idx] not in (clean_title, line_chapter.get(idx)):
                bc_parts.append(line_muc[idx])
            if "-khoan-" in anc_id and line_article.get(idx) and line_article[idx] != clean_title:
                bc_parts.append(line_article[idx])
            bc_parts.append(clean_title[:100])
            breadcrumb = " > ".join(p for p in bc_parts if p)

            clause_item: dict[str, Any] = {
                "clause_id": anc_id,
                "anchor": anc_id,
                "title": clean_title,
                "breadcrumb": breadcrumb,
                "source_file": rel_path,
                "jurisdiction": jurisdiction,
                "line_start": idx,
                "line_end": line_end,
                "pdf_page_start": None,
                "pdf_page_end": None,
                "adjacency": {
                    "tables": [],
                    "templates": [],
                    "annexes": [],
                    "formulas": sorted(dict.fromkeys(enclosed_formulas)),
                    "figures": sorted(dict.fromkeys(enclosed_figures)),
                    "_table_anchors": sorted(dict.fromkeys(enclosed_table_anchors)),
                    "internal_refs": [],
                    "external_refs": [],
                },
            }
            if same_line_aliases:
                clause_item["aliases"] = list(same_line_aliases)
            if cong_bao_number:
                clause_item["cong_bao_number"] = cong_bao_number
            clauses.append(clause_item)
            clause_slices.append("\n".join(lines[idx - 1 : line_end]))
            qa_list.append(
                {
                    "question": f"Quy định tại {clean_title} của {clean_prefix} là gì?",
                    "answer": f"Xem chi tiết nội dung quy chuẩn tại {clean_title} ({rel_path}#{anc_id}).",
                    "anchor": anc_id,
                    "source_file": rel_path,
                    "jurisdiction": jurisdiction,
                }
            )

    # Pass 2A: Ground 1:1 PDF page spans across vector/OCR-text PDFs
    pdf_path, pdf_origin = _load_bundle_pdf_info(target_bundle, meta_dict)
    pdf_index = PdfPageIndex.from_pdf(pdf_path, pdf_origin=pdf_origin)
    clause_page_spans = locate_clause_spans_v25(pdf_index, clauses, clause_slices)
    for c_item, (p_start, p_end) in zip(clauses, clause_page_spans, strict=True):
        c_item["pdf_page_start"] = p_start
        c_item["pdf_page_end"] = p_end

    # Pass 2B: Compute bidirectional 1-Hop Adjacency (Clause <-> Table / Template / Clause / Doc)
    tables_payload, table_lookup, templates_payload, template_lookup = _build_catalog_lookups(
        out_dir
        if (out_dir / "tables").exists() or (out_dir / "templates").exists()
        else target_bundle
    )
    table_rev_refs: dict[str, set[str]] = {}
    template_rev_refs: dict[str, set[str]] = {}
    reg_map = registry_lookup or {}

    annex_lookup: dict[str, list[str]] = {}
    annexes_dir_scan = (
        out_dir / "annexes" if (out_dir / "annexes").is_dir() else (target_bundle / "annexes")
    )
    if annexes_dir_scan.is_dir():
        for af in sorted(annexes_dir_scan.glob("*.md"), key=lambda p: p.name):
            astem = af.stem
            m_pl = re.match(r"^phu_luc_([ivxlcdm0-9a-z]+)(?:_|$)", astem, re.IGNORECASE)
            if m_pl:
                annex_lookup.setdefault(f"pl:{m_pl.group(1).lower()}", []).append(astem)
            annex_lookup.setdefault(astem.lower(), []).append(astem)

    for c_item, raw_slice in zip(clauses, clause_slices, strict=True):
        cid = str(c_item["clause_id"])
        adj_tables: set[str] = set()
        for m_tbl in _TABLE_REF_RE.finditer(raw_slice):
            tbl_ref = (m_tbl.group(1) or m_tbl.group(2) or m_tbl.group(3) or "").strip().lower()
            resolved_tid = table_lookup.get(tbl_ref) or table_lookup.get(
                f"bang_{tbl_ref.replace('.', '_')}"
            )
            if resolved_tid:
                adj_tables.add(resolved_tid)
                table_rev_refs.setdefault(resolved_tid, set()).add(cid)

        adj_templates: set[str] = set()
        adj_annexes: set[str] = set()
        for m_tpl in _TEMPLATE_REF_RE.finditer(raw_slice):
            if m_tpl.group(1):
                key = f"mau:{m_tpl.group(1).lower()}"
                for tpid in template_lookup.get(key, []):
                    adj_templates.add(tpid)
                    template_rev_refs.setdefault(tpid, set()).add(cid)
            elif m_tpl.group(2):
                key = f"pl:{sanitize_slug(m_tpl.group(2), max_len=16)}"
                for tpid in template_lookup.get(key, []):
                    adj_templates.add(tpid)
                    template_rev_refs.setdefault(tpid, set()).add(cid)
                for anx_id in annex_lookup.get(key, []):
                    adj_annexes.add(anx_id)

        internal_refs: set[str] = set()
        for m_int in _INTERNAL_ART_REF_RE.finditer(raw_slice):
            khoan_num = m_int.group(1)
            art_num = sanitize_slug(m_int.group(2), max_len=8)
            cand_k = f"dieu-{art_num}-khoan-{khoan_num}" if khoan_num else ""
            cand_d = f"dieu-{art_num}"
            if cand_k and cand_k in seen_anchors and cand_k != cid:
                internal_refs.add(cand_k)
            elif cand_d in seen_anchors and cand_d != cid and not cid.startswith(f"{cand_d}-"):
                internal_refs.add(cand_d)

        external_refs: set[str] = set()
        for m_ext in _EXTERNAL_DOC_REF_RE.finditer(raw_slice):
            ext_num = (m_ext.group(1) or m_ext.group(2) or "").strip()
            if not ext_num:
                continue
            resolved_doc = reg_map.get(ext_num, ext_num)
            if resolved_doc != self_doc_id and ext_num != doc_short:
                external_refs.add(resolved_doc)

        prev_adj = c_item.get("adjacency") or {}
        enc_formulas = list(prev_adj.get("formulas") or [])
        enc_figures = list(prev_adj.get("figures") or [])
        for raw_ta in prev_adj.get("_table_anchors") or []:
            ta_clean = str(raw_ta).lower()
            ta_stem = ta_clean.removeprefix("bang-").replace("-", "_")
            resolved_ta = (
                table_lookup.get(ta_clean)
                or table_lookup.get(ta_stem)
                or table_lookup.get(f"bang_{ta_stem}")
                or str(raw_ta)
            )
            adj_tables.add(resolved_ta)
            if resolved_ta != str(raw_ta):
                adj_tables.add(str(raw_ta))
            table_rev_refs.setdefault(resolved_ta, set()).add(cid)

        c_item["adjacency"] = {
            "tables": sorted(adj_tables),
            "templates": sorted(adj_templates),
            "annexes": sorted(adj_annexes),
            "formulas": sorted(set(enc_formulas)),
            "figures": sorted(set(enc_figures)),
            "internal_refs": sorted(internal_refs),
            "external_refs": sorted(external_refs),
        }

    # Write reverse `referenced_by_clauses` + 1:1 `pdf_page_start/end` back to catalogs
    if out_dir.exists():
        tbl_items: list[dict[str, Any]] = []
        if tables_payload is not None and (out_dir / "tables" / "tables_catalog.json").is_file():
            tbl_items = [t for t in tables_payload["tables"] if isinstance(t, dict)]
            for t_obj in tbl_items:
                tid = str(t_obj.get("table_id") or "")
                t_obj["referenced_by_clauses"] = sorted(table_rev_refs.get(tid, set()))
            tbl_spans = locate_table_spans_v25(pdf_index, out_dir, tbl_items, clauses)
            for t_obj, (ps, pe) in zip(tbl_items, tbl_spans, strict=True):
                if ps is not None:
                    t_obj["pdf_page_start"] = ps
                    t_obj["pdf_page_end"] = pe
                else:
                    t_obj.setdefault("pdf_page_start", None)
                    t_obj.setdefault("pdf_page_end", None)
            (out_dir / "tables" / "tables_catalog.json").write_text(
                json.dumps(tables_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        if (
            templates_payload is not None
            and (out_dir / "templates" / "templates_catalog.json").is_file()
        ):
            tpl_items = [t for t in templates_payload["templates"] if isinstance(t, dict)]
            for tp_obj in tpl_items:
                tpid = str(tp_obj.get("template_id") or "")
                tp_obj["referenced_by_clauses"] = sorted(template_rev_refs.get(tpid, set()))
            tpl_spans = locate_template_spans_v25(pdf_index, out_dir, tpl_items)
            for tp_obj, (ps, pe) in zip(tpl_items, tpl_spans, strict=True):
                if ps is not None:
                    tp_obj["pdf_page_start"] = ps
                    tp_obj["pdf_page_end"] = pe
                else:
                    tp_obj.setdefault("pdf_page_start", None)
                    tp_obj.setdefault("pdf_page_end", None)
            (out_dir / "templates" / "templates_catalog.json").write_text(
                json.dumps(templates_payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

        _attach_vbhn_amendment_pdf_spans(out_dir, clauses, clause_slices)

        (out_dir / "clauses.json").write_text(
            json.dumps(clauses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (out_dir / "qa_benchmark.json").write_text(
            json.dumps(qa_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        from ccba_legal.packager.compartment_catalogs_v25 import (
            sync_bundle_figures_catalog_v25,
            write_annexes_catalog_v25,
        )

        write_annexes_catalog_v25(
            out_dir,
            clauses=clauses,
            pdf_path=pdf_path,
            pdf_origin=pdf_origin,
            pdf_index=pdf_index,
        )
        sync_bundle_figures_catalog_v25(
            out_dir,
            clauses=clauses,
            tables_list=tbl_items,
            pdf_index=pdf_index,
        )
    return clauses, qa_list


def generate_clauses_ast(text: str) -> list[dict[str, Any]]:
    """Extract AST clauses list from anchored Markdown text."""
    anchor_pattern = re.compile(r'<a\s+[^>]*?\b(?:id|name)=["\']([^"\']+)["\']', re.IGNORECASE)
    lines = text.splitlines()
    num_lines = len(lines)
    clauses: list[dict[str, Any]] = []
    seen: set[str] = set()
    file_anchors: list[tuple[int, str, str]] = []
    for idx, line in enumerate(lines, 1):
        m = anchor_pattern.search(line)
        if m:
            anc_id = m.group(1)
            if _ASSET_ANCHOR_ID_RE.match(anc_id) or anc_id in seen:
                continue
            seen.add(anc_id)
            file_anchors.append((idx, anc_id, line.strip()))

    for idx, anc_id, stripped in file_anchors:
        line_end = num_lines
        for next_idx in range(idx + 1, num_lines + 1):
            cur_line = lines[next_idx - 1].strip()
            m_next = anchor_pattern.search(cur_line)
            if m_next and not _ASSET_ANCHOR_ID_RE.match(m_next.group(1)):
                line_end = next_idx - 1
                break
            if next_idx > idx + 1 and (cur_line.startswith("# ") or cur_line.startswith("## ")):
                line_end = next_idx - 1
                break

        while line_end > idx and not lines[line_end - 1].strip():
            line_end -= 1

        title = _clean_markdown_syntax(stripped)
        if not title:
            for lookahead in range(idx, min(idx + 5, num_lines)):
                candidate = lines[lookahead].strip()
                if anchor_pattern.search(candidate):
                    break
                candidate_clean = _clean_markdown_syntax(candidate)
                if candidate_clean:
                    title = candidate_clean
                    break
        if not title:
            title = anc_id

        clauses.append(
            {
                "clause_id": anc_id,
                "anchor": anc_id,
                "title": title,
                "line_start": idx,
                "line_end": line_end,
            }
        )
    return clauses


def extract_tables_and_formulas(text: str) -> dict[str, Any]:
    """Extract tables and formula references from text."""
    tables = re.findall(r"###\s*Bảng\s+([A-Z0-9\.\-]+)\s*[-–:]\s*([^\n]+)", text)
    formulas = re.findall(r"\(([A-Z0-9\.\-]+)\)\s*$", text, re.MULTILINE)
    return {
        "tables": [{"table_id": t[0], "title": t[1]} for t in tables],
        "formulas": formulas,
    }
