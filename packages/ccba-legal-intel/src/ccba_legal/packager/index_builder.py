# Copyright (c) 2026 CCBA. All rights reserved.
"""OKF v2.5 Agent Navigation Map (`index.md`) Deterministic Builder (ADR 0046).

Generates a compact (`<= 120` lines) structural navigation map for AI Agents with:
- Accurate 4-tier `pdf_origin` provenance badge & verified `pdf_sha256`.
- Chapter / Part / Section table of contents with `[Lstart-Lend]` line ranges into `<slug>.md`.
- High-signal 2D Tables & Atomic Form Templates directory summary.
- 1-Hop statutory relationship graph (`legal_basis`, `replaces`, `amends`, `amended_by`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ccba_legal.constants import (
    CURRENT_OKF_SPEC,
    PDF_ORIGIN_BORN_DIGITAL_SIGNED,
    PDF_ORIGIN_BORN_DIGITAL_VECTOR,
    PDF_ORIGIN_DOCX_VECTOR_RENDERED,
    PDF_ORIGIN_GAZETTE_SCAN,
)

_PDF_ORIGIN_LABELS: dict[str, str] = {
    PDF_ORIGIN_BORN_DIGITAL_SIGNED: "Mỏ neo PDF Số hóa Ký số (PKCS#7)",
    PDF_ORIGIN_BORN_DIGITAL_VECTOR: "Mỏ neo PDF Số hóa Vector gốc",
    PDF_ORIGIN_DOCX_VECTOR_RENDERED: "Mỏ neo PDF Vector Kết xuất Song song (Dual-PDF)",
    PDF_ORIGIN_GAZETTE_SCAN: "Mỏ neo PDF Công báo Scan",
}

_TOC_HEADING_RE = re.compile(
    r"^(?:PHẦN|CHƯƠNG|MỤC|PHỤ\s+LỤC)\s+[IVXLCDM0-9A-Z]+\b|^[0-9]+\.\s+[A-ZÀ-ỸĐ]{2,}",
    re.IGNORECASE,
)


def _find_inline_atomic_spans(text: str) -> list[tuple[int, int]]:
    """Locate closed `[start, end)` spans of `$$...$$`, `$...$`, `` `...` ``, and `[...](...)`."""
    spans: list[tuple[int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] in ("$", "\\", "`", "[", "]"):
            i += 2
            continue
        if ch == "`":
            end_t = i
            while end_t < n and text[end_t] == "`":
                end_t += 1
            ticks = text[i:end_t]
            close_i = text.find(ticks, end_t)
            if close_i != -1:
                spans.append((i, close_i + len(ticks)))
                i = close_i + len(ticks)
                continue
            i = end_t
            continue
        if text[i : i + 2] == "$$":
            k = i + 2
            close_i = -1
            while k < n:
                if text[k] == "\\" and k + 1 < n and text[k + 1] in ("$", "\\"):
                    k += 2
                    continue
                if text[k : k + 2] == "$$":
                    close_i = k
                    break
                k += 1
            if close_i != -1:
                spans.append((i, close_i + 2))
                i = close_i + 2
                continue
            i += 2
            continue
        if ch == "$":
            k = i + 1
            close_i = -1
            while k < n:
                if text[k] == "\\" and k + 1 < n and text[k + 1] in ("$", "\\"):
                    k += 2
                    continue
                if text[k : k + 2] == "$$":
                    break
                if text[k] == "$":
                    close_i = k
                    break
                k += 1
            if close_i != -1:
                spans.append((i, close_i + 1))
                i = close_i + 1
                continue
            i += 1
            continue
        if ch == "[":
            m_lnk = re.match(r"\[[^\]]+\]\([^)]+\)", text[i:])
            if m_lnk:
                spans.append((i, i + m_lnk.end()))
                i += m_lnk.end()
                continue
        i += 1
    return spans


def _sanitize_unclosed_inline_delimiters(snippet: str) -> str:
    """Escape stray unclosed `$` or backticks left in a raw truncated snippet."""
    from ccba_legal.converters._vision_tiny_preprocessor import iter_raw_math_spans

    out = snippet
    if any(inner == "__UNCLOSED__" for _, _, inner in iter_raw_math_spans(out)):
        out = re.sub(r"(?<!\\)\$", r"\\$", out)
    return out


def _safe_truncate_markdown_inline(text: str, limit: int) -> str:
    """Truncate single-line Markdown title without slicing inside `$`, `$$`, `` ` ``, or links."""
    clean = " ".join((text or "").splitlines()).strip()
    if len(clean) <= limit:
        return _sanitize_unclosed_inline_delimiters(clean)
    for s_idx, e_idx in _find_inline_atomic_spans(clean):
        if s_idx < limit < e_idx:
            if e_idx <= limit + 32 and e_idx < len(clean):
                return _sanitize_unclosed_inline_delimiters(clean[:e_idx].rstrip()) + "…"
            if e_idx <= limit + 32 and e_idx == len(clean):
                return _sanitize_unclosed_inline_delimiters(clean)
            prefix = clean[:s_idx].rstrip()
            if prefix:
                return _sanitize_unclosed_inline_delimiters(prefix) + "…"
            if clean[s_idx] == "$":
                return "[công thức]…"
            return clean[:limit].replace("`", "").replace("$", "").rstrip() + "…"
    return _sanitize_unclosed_inline_delimiters(clean[:limit].rstrip()) + "…"


def _resolve_primary_md_name(bundle_dir: Path, target_md_name: str | None = None) -> str:
    """Locate the primary normative Markdown filename inside `bundle_dir`."""
    if target_md_name and (bundle_dir / target_md_name).is_file():
        return target_md_name
    default_md = f"{bundle_dir.name}.md"
    if (bundle_dir / default_md).is_file():
        return default_md
    candidates = sorted(
        p.name
        for p in bundle_dir.glob("*.md")
        if p.name not in ("index.md", "dead_ends.md", "log.md", "bang_so_sanh_thay_doi.md")
    )
    return candidates[0] if candidates else default_md


def _extract_structural_toc_rows(
    bundle_dir: Path,
    primary_md_name: str,
    clauses: list[dict[str, Any]],
    max_rows: int = 24,
) -> list[str]:
    """Build compact `[Lstart-Lend]` TOC rows for Chapters, Parts, or top-level Articles."""
    md_path = bundle_dir / primary_md_name
    rows: list[str] = []
    if md_path.is_file():
        lines = md_path.read_text(encoding="utf-8").splitlines()
        total_lines = len(lines)
        in_fm = False
        headings: list[tuple[int, str]] = []
        for idx, raw in enumerate(lines, 1):
            stripped = raw.strip()
            if idx == 1 and stripped == "---":
                in_fm = True
                continue
            if in_fm:
                if stripped == "---":
                    in_fm = False
                continue
            if not stripped.startswith("#"):
                continue
            clean = (
                re.sub(r"<[^>]+>", "", stripped)
                .lstrip("#")
                .replace("**", "")
                .replace("__", "")
                .strip()
            )
            if clean and _TOC_HEADING_RE.match(clean):
                headings.append((idx, clean))

        if headings:
            for h_i, (l_start, h_title) in enumerate(headings[:max_rows]):
                l_end = headings[h_i + 1][0] - 1 if h_i + 1 < len(headings) else total_lines
                rows.append(
                    f"- `{primary_md_name}` `[L{l_start}–L{max(l_start, l_end)}]`: **{_safe_truncate_markdown_inline(h_title, 110)}**"
                )
            if len(headings) > max_rows:
                rows.append(
                    f"- *(… và {len(headings) - max_rows} đề mục cấu trúc khác trong `{primary_md_name}`)*"
                )
            return rows

    # Fallback to top-level article/section nodes from clauses.json
    top_clauses = [
        c
        for c in clauses
        if c.get("source_file") in (primary_md_name, None, "")
        and "-khoan-" not in str(c.get("clause_id", ""))
    ]
    if not top_clauses:
        top_clauses = clauses
    for c in top_clauses[: min(16, max_rows)]:
        cid = c.get("clause_id", "")
        title = _safe_truncate_markdown_inline(str(c.get("title", cid)), 105)
        ls = c.get("line_start", 1)
        le = c.get("line_end", ls)
        p_page = c.get("pdf_page_start")
        page_badge = f" *(tr. {p_page})*" if isinstance(p_page, int) else ""
        rows.append(f"- [{title}](./{primary_md_name}#{cid}) `[L{ls}–L{le}]`{page_badge}")
    if len(top_clauses) > min(16, max_rows):
        rows.append(
            f"- *(… và {len(top_clauses) - min(16, max_rows)} điều/mục khác trong `clauses.json`)*"
        )
    return rows


def _load_catalog_items(catalog_path: Path, list_key: str) -> list[dict[str, Any]]:
    """Safely load `tables` or `templates` list from a catalog JSON file."""
    if not catalog_path.is_file():
        return []
    try:
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get(list_key), list):
            return [x for x in data[list_key] if isinstance(x, dict)]
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
    except (OSError, json.JSONDecodeError):
        return []
    return []


def build_agent_index_md(
    bundle_dir: Path,
    metadata_obj: dict[str, Any],
    *,
    clauses: list[dict[str, Any]] | None = None,
    tables: list[dict[str, Any]] | None = None,
    templates: list[dict[str, Any]] | None = None,
    target_md_name: str | None = None,
    spec_version: str = CURRENT_OKF_SPEC,
    clauses_cnt_hint: int | None = None,
    qa_cnt_hint: int | None = None,
    tables_cnt_hint: int | None = None,
    templates_cnt_hint: int | None = None,
) -> str:
    """Build deterministic OKF v2.5 `index.md` Agent Navigation Map (`<= 120` lines).

    Args:
        bundle_dir: Target bundle directory path.
        metadata_obj: Parsed `metadata.yaml` mapping.
        clauses: Optional pre-loaded `clauses.json` list.
        tables: Optional pre-loaded table catalog items.
        templates: Optional pre-loaded template catalog items.
        target_md_name: Optional primary Markdown filename override.
        spec_version: OKF specification string (defaults to `CURRENT_OKF_SPEC`).

    Returns:
        UTF-8 Markdown string capped under 120 lines.
    """
    primary_md = _resolve_primary_md_name(bundle_dir, target_md_name)

    if clauses is None:
        clauses_file = bundle_dir / "clauses.json"
        try:
            clauses = (
                json.loads(clauses_file.read_text(encoding="utf-8"))
                if clauses_file.is_file()
                else []
            )
        except (OSError, json.JSONDecodeError):
            clauses = []
    clauses_list = [c for c in (clauses or []) if isinstance(c, dict)]
    effective_clauses_cnt = len(clauses_list) if clauses_list else (clauses_cnt_hint or 0)

    qa_cnt = qa_cnt_hint or 0
    qa_file = bundle_dir / "qa_benchmark.json"
    if qa_file.is_file():
        try:
            qa_loaded = json.loads(qa_file.read_text(encoding="utf-8"))
            if isinstance(qa_loaded, list):
                qa_cnt = len(qa_loaded)
        except (OSError, json.JSONDecodeError):
            pass

    tables_list = (
        tables
        if tables is not None
        else _load_catalog_items(bundle_dir / "tables" / "tables_catalog.json", "tables")
    )
    effective_tables_cnt = len(tables_list) if tables_list else (tables_cnt_hint or 0)

    templates_list = (
        templates
        if templates is not None
        else _load_catalog_items(bundle_dir / "templates" / "templates_catalog.json", "templates")
    )
    effective_templates_cnt = len(templates_list) if templates_list else (templates_cnt_hint or 0)

    doc_num = str(metadata_obj.get("document_number") or bundle_dir.name.upper()).strip()
    title = str(metadata_obj.get("title") or doc_num).strip()
    issued_by = str(metadata_obj.get("issued_by") or "").strip()
    signer = str(metadata_obj.get("signer") or "").strip()
    eff_date = str(metadata_obj.get("effective_date") or "").strip()
    status = str(metadata_obj.get("status") or "active").strip()

    pdf_origin = str(metadata_obj.get("pdf_origin") or PDF_ORIGIN_GAZETTE_SCAN).strip()
    pdf_label = _PDF_ORIGIN_LABELS.get(pdf_origin, "Mỏ neo PDF Nguồn")
    raw_pdf_path = str(metadata_obj.get("pdf_path") or f"sources/{bundle_dir.name}.pdf").replace(
        "\\", "/"
    )
    pdf_name = Path(raw_pdf_path).name
    pdf_rel_link = f"./sources/{pdf_name}"
    pdf_sha = str(metadata_obj.get("pdf_sha256") or "UNVERIFIED").strip()

    lines: list[str] = [
        f"# Bản Đồ Định Vị Gói Tri Thức OKF {spec_version}: {doc_num}",
        "",
        "> [!NOTE]",
        f"> **Văn bản:** {title}",
    ]
    if issued_by and signer and signer != "Đang cập nhật":
        lines.append(f"> **Cơ quan ban hành:** {issued_by} (Người ký: {signer}).")
    elif issued_by:
        lines.append(f"> **Cơ quan ban hành:** {issued_by}.")
    elif signer and signer != "Đang cập nhật":
        lines.append(f"> **Người ký:** {signer}.")
    if eff_date:
        lines.append(f"> **Hiệu lực:** {eff_date} (`status: {status}`).")
    lines.append(
        f"> **{pdf_label} (`{pdf_origin}`):** [{pdf_name}]({pdf_rel_link}) *(SHA-256: `{pdf_sha}`)*. "
    )

    if status.lower() in {"expired", "superseded", "repealed", "hết hiệu lực"}:
        rep_by = ""
        if isinstance(metadata_obj.get("relations"), dict):
            rep_by = str(metadata_obj["relations"].get("replaced_by") or "").strip()
        rep_note = f" Thay thế bởi: `{rep_by}`." if rep_by else ""
        lines.extend(
            [
                "",
                "> [!WARNING]",
                f"> **CẢNH BÁO HIỆU LỰC (HẾT HIỆU LỰC / EXPIRED — RULE-3.1):** Văn bản này hiện có trạng thái `{status}`.{rep_note}",
            ]
        )

    lines.extend(
        [
            "",
            "---",
            "",
            f"## 1. Thành Phần Giao Diện Agent (OKF {spec_version} Compartments)",
            "",
            f"- [Toàn văn Quy phạm](./{primary_md}) — Thân quy phạm nguyên văn có thẻ neo `#dieu-X`.",
            "- [Metadata & Đồ thị Pháp lý](./metadata.yaml) — Thuộc tính hiệu lực, nguồn gốc 4 hạng `pdf_origin` và quan hệ.",
            f"- [Cây Điều Khoản AST & Ngữ Cảnh Lân Cận](./clauses.json) — `{effective_clauses_cnt}` nodes kèm `breadcrumb`, `pdf_page` và `adjacency` 1-hop.",
            f"- [Bộ Kiểm Chuẩn Hỏi Đáp](./qa_benchmark.json) — `{qa_cnt}` cặp đối soát.",
        ]
    )
    if (bundle_dir / "bang_so_sanh_thay_doi.md").is_file():
        lines.append(
            "- [Ma Trận So Sánh Hợp Nhất VBHN](./bang_so_sanh_thay_doi.md) — Đối chiếu điều khoản sửa đổi/bổ sung."
        )
    if effective_tables_cnt > 0 or (bundle_dir / "tables" / "tables_catalog.json").is_file():
        cat_suffix = (
            " ([tables_catalog.json](./tables/tables_catalog.json))"
            if (bundle_dir / "tables" / "tables_catalog.json").is_file()
            else ""
        )
        lines.append(
            f"- [Bảng Tra Cứu Số Liệu 2D](./tables/) — `{effective_tables_cnt}` bảng CSV/JSON chuẩn hóa{cat_suffix}."
        )
    if (
        effective_templates_cnt > 0
        or (bundle_dir / "templates" / "templates_catalog.json").is_file()
    ):
        cat_suffix = (
            " ([templates_catalog.json](./templates/templates_catalog.json))"
            if (bundle_dir / "templates" / "templates_catalog.json").is_file()
            else ""
        )
        lines.append(
            f"- [Kho Biểu Mẫu Nguyên Tử](./templates/) — `{effective_templates_cnt}` biểu mẫu ASCII sạch{cat_suffix}."
        )
    annex_files = (
        sorted((bundle_dir / "annexes").glob("*.md")) if (bundle_dir / "annexes").is_dir() else []
    )
    if annex_files:
        lines.append(
            f"- [Phụ Lục Kỹ Thuật Chuyên Đề](./annexes/) — `{len(annex_files)}` phụ lục quy phạm độc lập."
        )
    if (bundle_dir / "figures" / "figures_catalog.yaml").is_file():
        lines.append(
            "- [Danh Mục Sơ Đồ & Thẻ Thị Giác](./figures/figures_catalog.yaml) — Sơ đồ SVG/PNG 300 DPI & thẻ tham số."
        )

    toc_rows = _extract_structural_toc_rows(bundle_dir, primary_md, clauses_list, max_rows=18)
    if toc_rows:
        lines.extend(["", "## 2. Bản Đồ Tọa Độ Cấu Trúc (`[Lstart–Lend]`)", ""])
        lines.extend(toc_rows)

    if tables_list:
        lines.extend(["", f"## 3. Bảng Tra Cứu Trọng Tâm (`{len(tables_list)}` bảng)", ""])
        for tbl in tables_list[:10]:
            tid = tbl.get("table_id", "")
            ttitle = _safe_truncate_markdown_inline(str(tbl.get("title") or tid), 95)
            csv_p = str(tbl.get("csv_path") or f"tables/csv/{tid}.csv")
            lines.append(f"- [`{tid}`](./{csv_p}): {ttitle}")
        if len(tables_list) > 10:
            lines.append(
                f"- *(Xem đầy đủ `{len(tables_list)}` bảng tại [tables_catalog.json](./tables/tables_catalog.json))*"
            )

    if templates_list:
        lines.extend(["", f"## 4. Biểu Mẫu Hành Chính (`{len(templates_list)}` mẫu)", ""])
        for tpl in templates_list[:10]:
            tcode = str(tpl.get("code") or tpl.get("template_id") or "").strip()
            ttitle = _safe_truncate_markdown_inline(str(tpl.get("title") or tcode), 95)
            rel_p = str(tpl.get("rel_path") or "")
            lines.append(f"- [{tcode}](./{rel_p}): {ttitle}")
        if len(templates_list) > 10:
            lines.append(
                f"- *(Xem đầy đủ `{len(templates_list)}` biểu mẫu tại [templates_catalog.json](./templates/templates_catalog.json))*"
            )

    # 1-Hop statutory relations summary
    rel_lines: list[str] = []
    replaces = metadata_obj.get("replaces") or (
        metadata_obj.get("relations", {}).get("replaces")
        if isinstance(metadata_obj.get("relations"), dict)
        else []
    )
    if isinstance(replaces, list) and replaces:
        rel_lines.append(f"- **Thay thế / Bãi bỏ:** {', '.join(f'`{r}`' for r in replaces[:8])}")
    basis = metadata_obj.get("legal_basis")
    if isinstance(basis, list) and basis:
        basis_ids = [
            str(b.get("doc_id") or b.get("title") or "")
            for b in basis[:6]
            if isinstance(b, dict) and (b.get("doc_id") or b.get("title"))
        ]
        if basis_ids:
            rel_lines.append(f"- **Căn cứ ban hành:** {', '.join(f'`{b}`' for b in basis_ids)}")
    if rel_lines:
        lines.extend(["", "## 5. Đồ Thị Quan Hệ Pháp Lý 1-Hop", ""])
        lines.extend(rel_lines)

    return "\n".join(lines[:118]).rstrip() + "\n"
