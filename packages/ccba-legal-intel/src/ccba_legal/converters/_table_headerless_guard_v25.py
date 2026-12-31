"""Headerless Table Guard, GridSpan Orphan Pruning & Footnote Deduplication (OKF v2.5).

Prevents headerless 1-row and multi-row amendment/directory tables from losing row 0
into `<thead>` (which previously caused `norm_grid[1:] == []` -> `0` body rows on 64 tables),
prunes trailing orphan `col_N` columns, and deduplicates repeated footnote lists.
"""

from __future__ import annotations

import re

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
    """Deduplicate footnote entries ignoring Markdown bullets and KaTeX `^(a)` wrappers."""
    seen_keys: set[str] = set()
    out: list[str] = []
    for raw in footnotes:
        txt = " ".join(str(raw or "").split()).strip()
        if not txt:
            continue
        # Canonicalize `- ^(a) Không cần xem xét.` == `(a) Không cần xem xét.`
        key = re.sub(r"^[-*•]\s*", "", txt)
        key = re.sub(r"\$\^\{?\(?([a-z0-9]+)\)?\}?\$|\^\(([a-z0-9]+)\)", r"(\1\2)", key)
        key = re.sub(r"[\s`*_]+", " ", key).strip().lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)
        out.append(txt)
    return out


__all__ = [
    "build_synthetic_headers_v25",
    "dedupe_footnote_entries_v25",
    "is_headerless_data_grid",
    "prune_trailing_orphan_columns_v25",
]
