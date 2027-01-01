"""Headerless Table Guard, GridSpan Orphan Pruning & Footnote Deduplication (OKF v2.5).

Prevents headerless 1-row and multi-row amendment/directory tables from losing row 0
into `<thead>` (which previously caused `norm_grid[1:] == []` -> `0` body rows on 64 tables),
prunes trailing orphan `col_N` columns, and deduplicates repeated footnote lists.
"""

from __future__ import annotations

import re
from pathlib import Path

_STANDARD_HEADER_WORDS_RE = re.compile(
    r"\b(?:stt|tt|nội\s+dung|tên\s+|loại\s+|chỉ\s+tiêu|đơn\s+vị|hệ\s+số|"
    r"ghi\s+chú|ký\s+hiệu|giá\s+trị|tiết\s+diện|cấp\s+|nhóm\s+|mức\s+|"
    r"hạng\s+mục|thành\s+phần|cách\s+tính|tài\s+liệu|yêu\s+cầu|tiêu\s+chuẩn|"
    r"mô\s+tả|phạm\s+vi|thời\s+gian|chiều\s+dày|độ\s+mảnh|vùng\s+|bảng\s+)\b",
    re.IGNORECASE,
)
_ITEM_CODE_RE = re.compile(r"^(?:\d{1,4}[a-zđ]?\.?|\d+\.\d+(?:\.\d+)?\.?)$", re.IGNORECASE)
_INDEXED_CLAUSE_RE = re.compile(r"^\d{1,2}\.\s+[A-ZÀ-ỸĐ]", re.UNICODE)
_ANNEX_CODE_RE = re.compile(r"^Phụ\s+lục\s+[IVXLCDM0-9A-ZĐ]+\b", re.IGNORECASE)
_ORPHAN_COL_RE = re.compile(r"^col_\d+$", re.IGNORECASE)


def _row_looks_like_standard_header(row: list[str]) -> bool:
    """Return True when row cells contain canonical Vietnamese table header vocabulary."""
    non_empty = [" ".join(c.split()).strip() for c in row if c and c.strip()]
    if not non_empty:
        return False
    c0 = non_empty[0]
    if _ANNEX_CODE_RE.match(c0) or _ITEM_CODE_RE.match(c0) or _INDEXED_CLAUSE_RE.match(c0):
        return False
    hits = sum(1 for c in non_empty if _STANDARD_HEADER_WORDS_RE.search(c))
    # Header rows typically have concise labels rather than long normative prose
    avg_len = sum(len(c) for c in non_empty) / len(non_empty)
    return hits >= max(1, (len(non_empty) + 1) // 2) and avg_len <= 95


def is_headerless_data_grid(padded: list[list[str]]) -> bool:
    """Detect 1-row and multi-row data tables that have no header row (`<thead>`).

    Args:
        padded: Rectangular 2D table grid (at least 1 row).

    Returns:
        True when row 0 is a data record rather than column headers.
    """
    if not padded:
        return False
    r0 = [" ".join(c.split()).strip() for c in padded[0]]
    if _row_looks_like_standard_header(r0):
        return False
    if len(padded) == 1:
        # Single-row non-header data tables preserve their sole row in `rows` (`norm_grid[1:]`)
        return any(r0)

    c0 = r0[0] if r0 else ""
    r1 = [" ".join(c.split()).strip() for c in padded[1]]
    c1_0 = r1[0] if r1 else ""
    other_r0_len = sum(len(c) for c in r0[1:])

    # Pattern 1: Numbered/coded amendment rows (`29 | ...` followed by `32 | ...`)
    if _ITEM_CODE_RE.match(c0) and _ITEM_CODE_RE.match(c1_0) and other_r0_len >= 12:
        return True

    # Pattern 2: Appendix index table (`Phụ lục I | ...` followed by `Phụ lục II | ...`)
    if _ANNEX_CODE_RE.match(c0) and _ANNEX_CODE_RE.match(c1_0):
        return True

    # Pattern 3: 2-column instruction tables (`1. Nội dung... | 1.1 ...` followed by `2. ...`)
    if (
        len(r0) == 2
        and _INDEXED_CLAUSE_RE.match(c0)
        and _INDEXED_CLAUSE_RE.match(c1_0)
        and len(r0[1]) >= 40
    ):
        return True

    return False


def build_synthetic_headers_v25(padded: list[list[str]]) -> list[str]:
    """Build deterministic semantic column headers for a headerless data table."""
    n_cols = len(padded[0]) if padded else 0
    if n_cols == 0:
        return []
    c0 = " ".join(padded[0][0].split()).strip()
    if n_cols == 2:
        if _ANNEX_CODE_RE.match(c0):
            return ["Phụ lục", "Nội dung"]
        if _ITEM_CODE_RE.match(c0):
            return ["Mã / STT", "Nội dung"]
        if _INDEXED_CLAUSE_RE.match(c0):
            return ["Mục", "Nội dung quy định"]
    if n_cols == 3 and _ITEM_CODE_RE.match(c0):
        return ["Mã / STT", "Nội dung", "Ghi chú / Tham chiếu"]
    return [f"Cột {i + 1}" for i in range(n_cols)]


def prune_trailing_orphan_columns_v25(
    headers: list[str], data_rows: list[list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Eliminate spurious trailing `col_N` orphan columns produced by over-spanned grids.

    When the rightmost column has a synthetic `col_N` header and is either empty across
    all rows or merely duplicates/receives a shifted single value while the preceding
    column repeated its left neighbor, fold the spilled value back and drop `col_N`.
    """
    if len(headers) < 3 or not data_rows:
        return headers, data_rows

    cur_h = list(headers)
    cur_rows = [list(r) for r in data_rows]

    while len(cur_h) >= 3 and _ORPHAN_COL_RE.match(cur_h[-1].strip()):
        last_vals = [r[-1].strip() if len(r) == len(cur_h) else "" for r in cur_rows]
        non_empty_idx = [i for i, v in enumerate(last_vals) if v]
        if not non_empty_idx:
            cur_h.pop()
            cur_rows = [r[:-1] for r in cur_rows]
            continue

        # Check if every non-empty orphan cell is either a duplicate of col[-2]
        # OR col[-2] duplicated col[-3] (classic right-shift overflow like `bang_f_1` `col_9`)
        can_fold = True
        for i in non_empty_idx:
            row = cur_rows[i]
            v_last = row[-1].strip()
            v_prev = row[-2].strip()
            v_prev2 = row[-3].strip()
            if v_last != v_prev and v_prev != v_prev2:
                can_fold = False
                break
        if not can_fold:
            break

        for i in non_empty_idx:
            row = cur_rows[i]
            if row[-2].strip() == row[-3].strip() and row[-1].strip() != row[-2].strip():
                row[-2] = row[-1]
        cur_h.pop()
        cur_rows = [r[:-1] for r in cur_rows]

    return cur_h, cur_rows


def dedupe_footnote_entries_v25(footnotes: list[str]) -> list[str]:
    """Deduplicate footnote entries ignoring Markdown bullets, stray `**`, and legend/summary duplicates."""
    seen_keys: set[str] = set()
    legend_idx: dict[str, int] = {}
    out: list[str] = []
    legend_head_re = re.compile(
        r"^(?:các\s+)?ký\s+hiệu\s+trong\s+bảng\s+([0-9a-zđ._\-]+)\s*:", re.IGNORECASE
    )

    def _norm_key(s: str) -> str:
        k = re.sub(r"^(?:CHÚ\s+THÍCH|GHI\s+CHÚ|CHÚ\s+DẪN)\s*:\s*", "", s, flags=re.IGNORECASE)
        k = re.sub(r"^(?:&nbsp;|\s|\\|-|\*|•)+", "", k)
        k = re.sub(r"</?sup>", "", k, flags=re.IGNORECASE)
        k = re.sub(r"\$\^\{?\(?([a-zđ0-9]+)\)?\}?\$|\^\(([a-zđ0-9]+)\)", r"(\1\2)", k, flags=re.I)
        k = k.replace("²", "2").replace("³", "3").replace("^{2}", "2").replace("^2", "2")
        k = re.sub(r"[`*_\\${}“”\"']+", "", k)
        k = re.sub(r"\s+", " ", k).strip().lower()
        return k or s.strip().lower()

    for raw in footnotes:
        txt = " ".join(str(raw or "").split()).strip()
        if not txt:
            continue
        if txt.count("**") % 2 == 1:
            txt = re.sub(r":\*\*(?=\s|$)", ":", txt)
            if txt.count("**") % 2 == 1:
                txt = txt.replace("**", "")
            txt = " ".join(txt.split()).strip()
        key = _norm_key(txt)
        if not key or key in seen_keys:
            continue
        m_leg = legend_head_re.match(txt)
        if m_leg:
            leg_k = m_leg.group(1).lower()
            if leg_k in legend_idx:
                prev_i = legend_idx[leg_k]
                # Keep the richer / cleaner legend entry (e.g., with LaTeX symbols or extra clauses)
                if len(txt) > len(out[prev_i]) or ("$" in txt and "$" not in out[prev_i]):
                    out[prev_i] = txt
                seen_keys.add(key)
                continue
            legend_idx[leg_k] = len(out)
        seen_keys.add(key)
        out.append(txt)

    # Collapse concatenated summary wrapper at ANY index (`CHÚ THÍCH: KL... TCK... TX...` followed by individual items)
    i_sum = 0
    while i_sum + 2 < len(out):
        tail = out[i_sum + 1 :]
        sum_norm = _norm_key(out[i_sum])
        matched_tail = sum(
            1 for item in tail if len(_norm_key(item)) >= 12 and _norm_key(item) in sum_norm
        )
        if matched_tail >= 2 and matched_tail >= int(len(tail) * 0.6):
            prefix_m = re.match(r"^(CHÚ\s+THÍCH|GHI\s+CHÚ|CHÚ\s+DẪN)\s*:", out[i_sum], re.I)
            out.pop(i_sum)
            if (
                prefix_m
                and i_sum < len(out)
                and not re.match(r"^(CHÚ\s+THÍCH|GHI\s+CHÚ|CHÚ\s+DẪN)\s*:", out[i_sum], re.I)
            ):
                out[i_sum] = f"{prefix_m.group(0)} {out[i_sum]}"
            continue
        i_sum += 1
    # Final dedupe pass after summary expansion
    final_out: list[str] = []
    final_seen: set[str] = set()
    for item in out:
        k = _norm_key(item)
        if k and k not in final_seen:
            final_seen.add(k)
            final_out.append(item)
    return final_out


def fold_near_duplicate_headers_and_subheaders_v25(
    headers: list[str], data_rows: list[list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Fold adjacent identical-header overflow columns (`bang_d_2`) and symbol subheaders (`bang_07`)."""
    if len(headers) < 2 or not data_rows:
        return headers, data_rows

    cur_h = list(headers)
    cur_rows = [list(r) for r in data_rows]

    # 1. Fold adjacent identical-header columns where >= 75% of rows have identical values
    #    (or one side is empty/duplicate) — eliminates phantom col #6/#7 duplication on `bang_d_2`.
    ci = 0
    while ci + 1 < len(cur_h):
        if cur_h[ci].strip() and cur_h[ci].strip() == cur_h[ci + 1].strip():
            same_or_empty = 0
            for r in cur_rows:
                v1 = r[ci].strip() if ci < len(r) else ""
                v2 = r[ci + 1].strip() if ci + 1 < len(r) else ""
                if v1 == v2 or not v1 or not v2:
                    same_or_empty += 1
            if same_or_empty >= max(1, int(len(cur_rows) * 0.75)):
                for r in cur_rows:
                    if ci + 1 < len(r):
                        if not r[ci].strip() and r[ci + 1].strip():
                            r[ci] = r[ci + 1]
                        r.pop(ci + 1)
                cur_h.pop(ci + 1)
                continue
        ci += 1

    # 2. Promote short Greek/symbol subheader pairs (`α`, `β`) inside row 0 under repeated headers
    #    (`Giá trị | Giá trị` in `bang_07`) into composite headers `Giá trị — α | Giá trị — β`.
    if len(cur_rows) >= 2 and len(cur_h) >= 4:
        r0 = cur_rows[0]
        if (
            cur_h[-2].strip()
            and cur_h[-2].strip() == cur_h[-1].strip()
            and len(r0) == len(cur_h)
            and re.fullmatch(r"[α-ωΑ-Ωa-zA-Z]{1,3}", r0[-2].strip())
            and re.fullmatch(r"[α-ωΑ-Ωa-zA-Z]{1,3}", r0[-1].strip())
            and r0[-2].strip() != r0[-1].strip()
        ):
            cur_h[-2] = f"{cur_h[-2].strip()} — {r0[-2].strip()}"
            cur_h[-1] = f"{cur_h[-1].strip()} — {r0[-1].strip()}"
            if not any(c.strip() for c in r0[:-2]):
                cur_rows = cur_rows[1:]
            else:
                # Row 0 also held first data key (`a`, sketch) without numeric values; clear symbol stubs
                cur_rows[0][-2] = ""
                cur_rows[0][-1] = ""

    return cur_h, cur_rows


def merge_duplicate_continuation_tables_v25(bundle_dir: Path) -> int:
    """Merge standalone `(tiếp theo)` duplicate tables (`bang_h` -> `bang_h_1`) and preserve footnotes."""
    import csv as _csv
    import json as _json
    from pathlib import Path as _Path

    tables_dir = _Path(bundle_dir) / "tables"
    cat_path = tables_dir / "tables_catalog.json"
    csv_dir = tables_dir / "csv"
    json_dir = tables_dir / "json"
    if not cat_path.is_file():
        return 0
    try:
        cat_obj = _json.loads(cat_path.read_text(encoding="utf-8"))
    except (OSError, _json.JSONDecodeError):
        return 0
    entries = cat_obj.get("tables")
    if not isinstance(entries, list) or len(entries) < 2:
        return 0

    def _row_sigs(stem: str) -> set[str]:
        cp = csv_dir / f"{stem}.csv"
        if not cp.is_file():
            return set()
        with open(cp, encoding="utf-8-sig", newline="") as fh:
            rows = list(_csv.reader(fh))
        return {"|".join(c.strip() for c in r) for r in rows[1:] if any(c.strip() for c in r)}

    by_stem = {
        str(te.get("file_stem") or te.get("table_id") or ""): te
        for te in entries
        if isinstance(te, dict)
    }
    removed: set[str] = set()
    merges = 0
    for te in entries:
        if not isinstance(te, dict):
            continue
        title = str(te.get("title") or "")
        if "tiếp theo" not in title.lower():
            continue
        st = str(te.get("file_stem") or te.get("table_id") or "")
        if not st or st in removed:
            continue
        sigs_dup = _row_sigs(st)
        if not sigs_dup:
            continue
        # Find parent table matching same base prefix (e.g. `bang_h` -> `bang_h_1`)
        parent_st: str | None = None
        for cand_st in sorted(by_stem):
            if cand_st == st or cand_st in removed:
                continue
            if cand_st.startswith(st + "_") or st.startswith(cand_st + "_"):
                sigs_p = _row_sigs(cand_st)
                if sigs_p and (len(sigs_dup & sigs_p) / max(1, len(sigs_dup))) >= 0.80:
                    parent_st = cand_st
                    break
        if not parent_st:
            continue
        parent_te = by_stem[parent_st]
        dup_fns = [str(f) for f in (te.get("footnotes") or []) if str(f).strip()]
        if dup_fns:
            merged_fns = dedupe_footnote_entries_v25(
                [*(parent_te.get("footnotes") or []), *dup_fns]
            )
            parent_te["footnotes"] = merged_fns
            p_jp = json_dir / f"{parent_st}.json"
            if p_jp.is_file():
                try:
                    p_jo = _json.loads(p_jp.read_text(encoding="utf-8"))
                    if isinstance(p_jo, dict):
                        p_jo["footnotes"] = merged_fns
                        p_jp.write_text(
                            _json.dumps(p_jo, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8",
                        )
                except (OSError, _json.JSONDecodeError):
                    pass
        (csv_dir / f"{st}.csv").unlink(missing_ok=True)
        (json_dir / f"{st}.json").unlink(missing_ok=True)
        removed.add(st)
        merges += 1

    if merges:
        kept = [
            te
            for te in entries
            if isinstance(te, dict)
            and str(te.get("file_stem") or te.get("table_id") or "") not in removed
        ]
        cat_obj["tables"] = kept
        cat_obj["total_tables"] = len(kept)
        cat_path.write_text(
            _json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        # Rewrite stale `tables/csv/<removed>.csv` links in bundle Markdown to parent
        for md_p in sorted(_Path(bundle_dir).rglob("*.md")):
            if "sources" in md_p.relative_to(bundle_dir).parts:
                continue
            txt = md_p.read_text(encoding="utf-8", errors="ignore")
            new_txt = txt
            for r_st in removed:
                new_txt = re.sub(rf"\b{re.escape(r_st)}\.(csv|json)\b", rf"{r_st}_1.\1", new_txt)
            if new_txt != txt:
                md_p.write_text(new_txt, encoding="utf-8")
    return merges


def detach_trailing_footnote_rows_v25(
    data_rows: list[list[str]], footnotes: list[str]
) -> tuple[list[list[str]], list[str]]:
    """Detach trailing numbered footnote rows (`1) ...` / `^(1) ...`) stuck inside a 2D table body."""
    fn_row_re = re.compile(
        r"^(?:\$\^\{?\(?\d+\)?\}?\$|<sup>\(?\d+\)?</sup>|\(?\d+\)|\*+)\s+\S",
        re.IGNORECASE,
    )
    rows = list(data_rows)
    fns = list(footnotes)
    detached: list[str] = []
    while len(rows) >= 2:
        last = rows[-1]
        c0 = (last[0] if last else "").strip()
        others_empty = all(not str(c).strip() for c in last[1:])
        if others_empty and len(c0) >= 24 and fn_row_re.match(c0):
            detached.append(c0)
            rows.pop()
        else:
            break
    if detached:
        detached.reverse()
        fns = dedupe_footnote_entries_v25(fns + detached)
    return rows, fns


def clean_math_html_br_in_rows_v25(data_rows: list[list[str]]) -> list[list[str]]:
    """Clean stray `<br>` tags trapped strictly inside balanced `$...$` KaTeX math spans."""

    def _fix_cell(val: str) -> str:
        if "<br" not in val or "$" not in val or "$$" in val or r"\$" in val:
            return val
        parts = val.split("$")
        if len(parts) < 3 or len(parts) % 2 == 0:
            return val
        changed = False
        for i in range(1, len(parts), 2):
            if "<br" in parts[i]:
                sub = [s.strip() for s in re.split(r"(?:\\\\)?<br\s*/?>", parts[i]) if s.strip()]
                if len(sub) >= 2:
                    parts[i] = "$<br>$".join(sub)
                    changed = True
                elif len(sub) == 1:
                    parts[i] = sub[0]
                    changed = True
        return "$".join(parts) if changed else val

    return [[_fix_cell(c) for c in r] for r in data_rows]


__all__ = [
    "build_synthetic_headers_v25",
    "clean_math_html_br_in_rows_v25",
    "dedupe_footnote_entries_v25",
    "detach_trailing_footnote_rows_v25",
    "fold_near_duplicate_headers_and_subheaders_v25",
    "is_headerless_data_grid",
    "merge_duplicate_continuation_tables_v25",
    "prune_trailing_orphan_columns_v25",
]
