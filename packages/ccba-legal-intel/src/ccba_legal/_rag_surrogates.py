# Copyright (c) 2026 CCBA. All rights reserved.
"""Compact Surrogate Card Builders for `FederatedLegalEngine` (OKF v2.5 GAP-06B).

Extracts compact semantic cards (`<= 450` chars) from `templates_catalog.json` and
`tables_catalog.json` while stripping administrative boilerplate (`CỘNG HÒA...`,
`Căn cứ...`, dotted fill-in lines `......`, and raw numeric grids) to prevent
BM25/IDF ranking dilution of statutory clauses.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ASSET_INTENT_KEYWORDS: tuple[str, ...] = (
    "mẫu",
    "biểu mẫu",
    "đơn",
    "tờ khai",
    "biên bản",
    "hồ sơ",
    "phụ lục",
    "bảng",
    "định mức",
    "hệ số",
)
_BOILERPLATE_LINE_RE = re.compile(
    r"^(?:CỘNG\s+HÒA\s+XÃ\s+HỘI|Độc\s+lập\s*-\s*Tự\s+do|Căn\s+cứ\s+|Kính\s+gửi\s*:|"
    r"Nơi\s+nhận\s*:|KT\.\s+|ĐẠI\s+DIỆN|Ký,\s*ghi\s+rõ|[\._\-=\*]{4,})",
    re.IGNORECASE,
)


def extract_template_surrogate_fields(tpl_path: Path) -> str:
    """Extract compact field-heading cues (`<= 240` chars) from a template Markdown."""
    try:
        raw = tpl_path.read_text(encoding="utf-8")
    except OSError:
        return ""
    if raw.startswith("---"):
        end_fm = raw.find("\n---", 3)
        if end_fm != -1:
            raw = raw[end_fm + 4 :]
    cues: list[str] = []
    for ln in raw.splitlines():
        clean = re.sub(r"[#*>`_|]+|\.{3,}|_{3,}", " ", ln).strip()
        clean = " ".join(clean.split())
        if len(clean) < 5 or _BOILERPLATE_LINE_RE.search(clean):
            continue
        cues.append(clean)
        if sum(len(x) for x in cues) >= 220:
            break
    return " | ".join(cues)[:240]


def build_bundle_surrogate_chunks(
    bundle_dir: Path,
    bundle_resolved: Path,
    base_meta: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Build deterministic surrogate chunks and hash records for `templates/` and `tables/`."""
    chunks: list[dict[str, Any]] = []
    hash_records: list[str] = []
    doc_id = base_meta["doc_id"]

    tpl_cat_p = bundle_dir / "templates" / "templates_catalog.json"
    if (
        not tpl_cat_p.is_symlink()
        and tpl_cat_p.is_file()
        and tpl_cat_p.resolve().is_relative_to(bundle_resolved)
    ):
        try:
            tpl_cat = json.loads(tpl_cat_p.read_text(encoding="utf-8"))
            tpl_items = tpl_cat.get("templates", []) if isinstance(tpl_cat, dict) else []
            for tp in sorted(
                (x for x in tpl_items if isinstance(x, dict)),
                key=lambda d: str(d.get("template_id") or ""),
            ):
                tpid = str(tp.get("template_id") or "").strip()
                if not tpid:
                    continue
                t_title = str(tp.get("title") or tpid).strip()
                t_code = str(tp.get("code") or "").strip()
                t_app = str(tp.get("appendix_id") or "").strip()
                t_refs = ", ".join(str(r) for r in (tp.get("referenced_by_clauses") or [])[:6])
                rel_p = str(tp.get("rel_path") or "").replace("\\", "/").lstrip("/")
                cues = ""
                if rel_p and ".." not in rel_p:
                    cand_tp = bundle_dir / rel_p
                    if (
                        not cand_tp.is_symlink()
                        and cand_tp.is_file()
                        and cand_tp.resolve().is_relative_to(bundle_resolved)
                    ):
                        cues = extract_template_surrogate_fields(cand_tp)
                bc_tpl = " > ".join(p for p in (doc_id, t_app, t_code, t_title) if p)
                card_txt = (
                    f"[BIỂU MẪU HÀNH CHÍNH: {bc_tpl}]\n"
                    f"Mã biểu mẫu: {t_code} ({tpid}) | Tên: {t_title}"
                    + (f" | Tham chiếu: {t_refs}" if t_refs else "")
                    + (f"\nTrường thông tin: {cues}" if cues else "")
                )[:450]
                chunks.append(
                    {
                        "chunk_type": "template",
                        "asset_id": tpid,
                        "clause_id": f"template:{tpid}",
                        "document_id": doc_id,
                        "article_num": t_code or tpid,
                        "title": t_title,
                        "breadcrumb": bc_tpl,
                        "pdf_page_start": tp.get("pdf_page_start"),
                        "pdf_page_end": tp.get("pdf_page_end"),
                        "text": card_txt,
                        **base_meta["common"],
                    }
                )
                hash_records.append(f"template\x1f{card_txt}")
        except (OSError, json.JSONDecodeError):
            pass

    tbl_cat_p = bundle_dir / "tables" / "tables_catalog.json"
    if (
        not tbl_cat_p.is_symlink()
        and tbl_cat_p.is_file()
        and tbl_cat_p.resolve().is_relative_to(bundle_resolved)
    ):
        try:
            tbl_cat = json.loads(tbl_cat_p.read_text(encoding="utf-8"))
            tbl_items = tbl_cat.get("tables", []) if isinstance(tbl_cat, dict) else []
            for tb in sorted(
                (x for x in tbl_items if isinstance(x, dict)),
                key=lambda d: str(d.get("table_id") or ""),
            ):
                tid = str(tb.get("table_id") or "").strip()
                if not tid:
                    continue
                tb_title = str(tb.get("title") or tid).strip()
                tb_headers = ", ".join(
                    str(h) for h in (tb.get("headers") or [])[:12] if str(h).strip()
                )
                tb_unit = str(tb.get("unit") or "").strip()
                tb_fns = " ".join(str(fn) for fn in (tb.get("footnotes") or [])[:3])[:140]
                bc_tbl = f"{doc_id} > {tb_title}"
                card_txt = (
                    f"[BẢNG TRA CỨU: {bc_tbl}]\n"
                    f"Mã bảng: {tid} | Tên bảng: {tb_title}"
                    + (f" | Cột: {tb_headers}" if tb_headers else "")
                    + (f" | Đơn vị: {tb_unit}" if tb_unit else "")
                    + (f" | Chú thích: {tb_fns}" if tb_fns else "")
                )[:450]
                chunks.append(
                    {
                        "chunk_type": "table",
                        "asset_id": tid,
                        "clause_id": f"table:{tid}",
                        "document_id": doc_id,
                        "article_num": str(tb.get("table_number") or tid),
                        "title": tb_title,
                        "breadcrumb": bc_tbl,
                        "pdf_page_start": tb.get("pdf_page_start"),
                        "pdf_page_end": tb.get("pdf_page_end"),
                        "text": card_txt,
                        **base_meta["common"],
                    }
                )
                hash_records.append(f"table\x1f{card_txt}")
        except (OSError, json.JSONDecodeError):
            pass

    return chunks, hash_records
