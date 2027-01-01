# Copyright (c) 2026 CCBA. All rights reserved.
"""Content-Verified 1:1 PDF Page Span Locator for OKF v2.5 Clauses & Compartments.

Uses Dual-Layer Page Indexing (Vietnamese NFC + ASCII OCR 3-grams) combined with
O(M * P) Global Monotonic Viterbi Dynamic Programming to eliminate TOC hits, form-directory
collapses, backward cursor inversions, and runaway `pdf_page_end` spans across:
- `clauses.json`
- `tables/tables_catalog.json`
- `templates/templates_catalog.json`
- `figures/figures_catalog.yaml`
- `annexes/annexes_catalog.json`
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ccba_legal.constants import PDF_ORIGIN_GAZETTE_SCAN
from ccba_pdf_prep import extract_pdf_page_texts

_KATEX_CMD_RE = re.compile(r"\\[a-zA-Z]+")
_MATH_NOISE_RE = re.compile(r"[$_{}^\\]")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_IMG_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]+\)")
_YAML_FM_RE = re.compile(r"\A---\r?\n[\s\S]*?\r?\n---\r?\n?")
_WORD_UNIT_RE = re.compile(r"[0-9a-zA-ZÀ-ỹĐđ]+")
_ASCII_UNIT_RE = re.compile(r"[0-9a-z]+")
_SYNTH_TABLE_TITLE_RE = re.compile(r"^Bảng\s+0*\d+\s*\(", re.IGNORECASE)
_FORM_LINE_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+[\.\)]\s*)?(?:mẫu\s+số|mẫu)\s+0*([0-9]+[a-zđ]?)\b",
    re.IGNORECASE,
)
_REAR_SECTION_HEAD_RE = re.compile(
    r"^\s*(?:PHỤ\s+LỤC\s+[IVXLCDM0-9A-ZĐ]+\b|MẪU\s+SỐ\s+0*\d+\b|THƯ\s+MỤC\s+TÀI\s+LIỆU\s+THAM\s+KHẢO)",
    re.IGNORECASE | re.MULTILINE,
)
_ROMAN_VALS: dict[str, int] = {
    "i": 1,
    "ii": 2,
    "iii": 3,
    "iv": 4,
    "v": 5,
    "vi": 6,
    "vii": 7,
    "viii": 8,
    "ix": 9,
    "x": 10,
    "xi": 11,
    "xii": 12,
    "xiii": 13,
    "xiv": 14,
    "xv": 15,
    "xvi": 16,
    "xvii": 17,
    "xviii": 18,
    "xix": 19,
    "xx": 20,
}


def fold_ascii_tokens(text: str) -> list[str]:
    """Fold Vietnamese text into lowercase ASCII word/number tokens (`đ/Đ -> d`)."""
    replaced = text.replace("đ", "d").replace("Đ", "d").lower()
    decomposed = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return _ASCII_UNIT_RE.findall(stripped)


def norm_vi_tokens(text: str) -> list[str]:
    """Extract NFC lowercase Vietnamese/Latin alphanumeric tokens."""
    nfc = unicodedata.normalize("NFC", text).lower()
    return _WORD_UNIT_RE.findall(nfc)


def clean_okf_snippet(raw_md: str) -> str:
    """Strip YAML frontmatter, HTML anchors, Markdown links/images, and KaTeX syntax."""
    s = _YAML_FM_RE.sub(" ", raw_md, count=1)
    s = _HTML_TAG_RE.sub(" ", s)
    s = _MD_IMG_LINK_RE.sub(r" \1 ", s)
    s = _KATEX_CMD_RE.sub(" ", s)
    s = _MATH_NOISE_RE.sub(" ", s)
    return s.replace("|", " ").replace("*", " ").replace("#", " ")


def _make_ngrams(tokens: list[str], n: int, limit: int = 80) -> list[str]:
    if len(tokens) < n:
        return []
    seen: dict[str, None] = {}
    for i in range(len(tokens) - n + 1):
        gram = " ".join(tokens[i : i + n])
        if len(gram) >= n * 2 + 1 and gram not in seen:
            seen[gram] = None
            if len(seen) >= limit:
                break
    return list(seen)


def _detect_toc_page(raw_page_text: str, page_idx: int, total_pages: int) -> bool:
    """Detect front-matter and back-of-book Table of Contents pages without false positives."""
    if total_pages <= 3:
        return False
    lines = [ln.strip() for ln in raw_page_text.splitlines() if ln.strip()]
    if not lines:
        return False
    top_joined = " ".join(lines[:6]).lower()
    has_toc_heading = "mục lục" in top_joined or "muc luc" in " ".join(
        fold_ascii_tokens(top_joined)
    )
    dot_toc = sum(1 for ln in lines if re.search(r"(?:\.{4,}|(?:\.\s){3,})\s*\d{1,3}\s*$", ln))
    anx_lines = sum(
        1 for ln in lines if re.match(r"^phụ\s+lục\s+[ivxlcdm0-9a-zđ]+\b", ln, re.IGNORECASE)
    )
    sec_lines = sum(
        1
        for ln in lines
        if re.match(r"^(?:\d+(?:\.\d+)+|\d+\s+[A-ZÀ-ỸĐ])\s+\S", ln) and len(ln) <= 115
    )
    toc_horizon = min(15, max(5, total_pages // 3 + 2))
    rear_floor = max(toc_horizon, total_pages - 4)
    is_annex_header = bool(
        re.match(r"^(?:phụ\s+lục|bảng)\s+[ivxlcdm0-9a-zđ]+\b", lines[0], re.IGNORECASE)
        or any(re.match(r"^phụ\s+lục\s+[ivxlcdm0-9a-zđ]+\b", ln, re.IGNORECASE) for ln in lines[:4])
        and "mục lục" not in top_joined
        and anx_lines < 3
    )
    if page_idx >= rear_floor:
        if is_annex_header:
            return False
        return has_toc_heading or dot_toc >= 4 or anx_lines >= 4 or sec_lines >= 6
    if page_idx >= toc_horizon:
        return False
    if has_toc_heading or dot_toc >= 4:
        return True
    if anx_lines >= 4 and page_idx >= 1:
        return True
    return sec_lines >= 6 and page_idx >= 1


def _detect_form_directory_page(raw_page_text: str) -> bool:
    """Detect mid-document form directory pages listing `Mẫu số XX` items with prose guards."""
    distinct_forms = {m.lower() for m in _FORM_LINE_RE.findall(raw_page_text)}
    if len(distinct_forms) < 2:
        return False
    if len(distinct_forms) >= 4:
        return True
    low = raw_page_text.lower()
    if "cộng hòa xã hội" in low or "kính gửi" in low:
        return False
    lines = [ln.strip() for ln in raw_page_text.splitlines() if ln.strip()]
    if any(len(ln) > 180 for ln in lines):
        return False
    non_form_chars = sum(
        len(ln)
        for ln in lines
        if not _FORM_LINE_RE.match(ln)
        and not re.match(r"^(?:phụ\s+lục|danh\s+mục|chương|mục|kèm\s+theo|\d+$)", ln, re.IGNORECASE)
    )
    return non_form_chars <= 320


class PdfPageIndex:
    """Precomputed dual-layer (Vietnamese NFC + ASCII OCR) page shingle index for a PDF."""

    def __init__(self, raw_pages: list[str]) -> None:
        self.raw_pages = raw_pages
        self.total_pages = len(raw_pages)
        self.norm_pages: list[str] = []
        self.ascii_pages: list[str] = []
        self.norm_3grams: list[frozenset[str]] = []
        self.norm_2grams: list[frozenset[str]] = []
        self.ascii_3grams: list[frozenset[str]] = []
        self.is_toc_page: list[bool] = []
        self.is_form_dir_page: list[bool] = []

        total_ascii_chars = 0
        for idx, raw in enumerate(raw_pages):
            vi_toks = norm_vi_tokens(raw)
            asc_toks = fold_ascii_tokens(raw)
            norm_str = " ".join(vi_toks)
            asc_str = " ".join(asc_toks)
            total_ascii_chars += len(asc_str)
            self.norm_pages.append(norm_str)
            self.ascii_pages.append(asc_str)
            self.norm_3grams.append(frozenset(_make_ngrams(vi_toks, 3, limit=900)))
            self.norm_2grams.append(frozenset(_make_ngrams(vi_toks, 2, limit=900)))
            self.ascii_3grams.append(frozenset(_make_ngrams(asc_toks, 3, limit=900)))
            self.is_toc_page.append(_detect_toc_page(raw, idx, self.total_pages))
            self.is_form_dir_page.append(_detect_form_directory_page(raw))

        self.has_usable_text = self.total_pages > 0 and total_ascii_chars >= max(
            180, self.total_pages * 20
        )

    @classmethod
    def from_pdf(
        cls,
        pdf_path: Path | None,
        *,
        pdf_origin: str | None = None,
        preloaded_pages: list[str] | None = None,
    ) -> PdfPageIndex | None:
        """Build `PdfPageIndex` from `preloaded_pages` or `pdf_path` (returns None on textless scan)."""
        if preloaded_pages is not None:
            idx = cls(preloaded_pages)
            return idx if idx.has_usable_text else None
        if pdf_path is None or not pdf_path.is_file() or pdf_origin == PDF_ORIGIN_GAZETTE_SCAN:
            return None
        pages = extract_pdf_page_texts(pdf_path, suppress_errors=True)
        if not pages:
            return None
        idx = cls(pages)
        return idx if idx.has_usable_text else None

    def score_page(self, p_idx: int, vi_3: list[str], asc_3: list[str], vi_2: list[str]) -> float:
        """Compute weighted dual-layer shingle overlap score on 0-indexed `p_idx`."""
        p_v3 = self.norm_3grams[p_idx]
        p_a3 = self.ascii_3grams[p_idx]
        p_v2 = self.norm_2grams[p_idx]
        v3_hits = sum(1 for g in vi_3 if g in p_v3)
        a3_hits = sum(1 for g in asc_3 if g in p_a3)
        v2_hits = sum(1 for g in vi_2 if g in p_v2)
        best_3 = max(float(v3_hits), a3_hits * 0.92)
        return best_3 * 3.0 + min(v2_hits, 6) * 0.45


def _solve_monotonic_viterbi(
    score_matrix: list[list[float]],
    expected_spans: list[int],
    *,
    floor_page_idx: int = 0,
    jump_penalty: float = 0.32,
) -> list[int]:
    """Find globally optimal non-decreasing 1-indexed page starts `p_0 <= p_1 <= ... <= p_{M-1}`.

    Runs in O(M * P) time using linear prefix tracking over excess page jumps.
    """
    m_items = len(score_matrix)
    if m_items == 0:
        return []
    n_pages = len(score_matrix[0])
    if n_pages == 0:
        return [1] * m_items

    lo = min(max(0, floor_page_idx), n_pages - 1)
    dp = [-1e9] * n_pages
    back: list[list[int]] = [[lo] * n_pages for _ in range(m_items)]
    for p in range(lo, n_pages):
        # Capped tie-breaker (max 1.2 pts) so 1,800+ page PDFs never pull rear items to page 1
        dp[p] = score_matrix[0][p] - min(1.2, 0.01 * (p - lo))

    for i in range(1, m_items):
        exp_step = min(12, max(1, expected_spans[i - 1]))
        new_dp = [-1e9] * n_pages
        row_scores = score_matrix[i]
        row_back = back[i]

        far_best_val = -1e12
        far_best_q = lo
        for p in range(lo, n_pages):
            far_q = p - exp_step - 1
            if far_q >= lo:
                if dp[far_q] > far_best_val:
                    far_best_val = dp[far_q]
                    far_best_q = far_q

            best_prev = -1e12
            best_q = p
            if far_best_val > -1e11:
                excess = max(1, p - exp_step - far_best_q)
                # Cap distant jump cost at 8.5 pts so 1,800+ page norm books jump cleanly to p.146 / p.870 / p.1666
                best_prev = far_best_val - min(8.5, jump_penalty * excess)
                best_q = far_best_q

            w_start = max(lo, p - exp_step)
            for q in range(w_start, p + 1):
                val = dp[q] - 0.01 * (p - q)
                if val >= best_prev:
                    best_prev = val
                    best_q = q

            new_dp[p] = best_prev + row_scores[p]
            row_back[p] = best_q
        dp = new_dp

    last_p = lo
    best_final = -1e12
    for p in range(lo, n_pages):
        if dp[p] > best_final:
            best_final = dp[p]
            last_p = p

    chosen_0idx = [lo] * m_items
    chosen_0idx[-1] = last_p
    for i in range(m_items - 1, 0, -1):
        chosen_0idx[i - 1] = back[i][chosen_0idx[i]]
    return [p + 1 for p in chosen_0idx]


def sort_annex_paths_v25(annex_files: list[Path]) -> list[Path]:
    """Sort `annexes/*.md` in true document order (distinguishing Roman I..X vs Latin A..M)."""
    codes: list[str] = []
    for p in annex_files:
        m = re.match(r"^phu_luc_([a-z0-9đ]+)(?:_|$)", p.stem.lower())
        if m:
            codes.append(m.group(1))
    has_multi_roman = any(c in ("ii", "iii", "iv", "vi", "vii", "viii", "ix") for c in codes)
    has_latin_ab = any(c in codes for c in ("b", "e", "f", "g"))
    use_roman = has_multi_roman and not has_latin_ab

    def _key(p: Path) -> tuple[int, int, str]:
        m = re.match(r"^phu_luc_([a-z0-9đ]+)(?:_|$)", p.stem.lower())
        tok = m.group(1) if m else p.stem.lower()
        if tok.isdigit():
            return (0, int(tok), p.name)
        if use_roman and tok in _ROMAN_VALS:
            return (0, _ROMAN_VALS[tok], p.name)
        alpha_norm = tok.replace("dd", "dz").replace("đ", "dz")
        return (1, 0, f"{alpha_norm}::{p.name}")

    return sorted(annex_files, key=_key)


def _build_pdf_probes(raw_query: str, normalize_fn: Callable[[str], str]) -> list[str]:
    """Generate ordered normalized text probes, including KaTeX-stripped prose spans."""
    cleaned = clean_okf_snippet(raw_query)
    nq = normalize_fn(raw_query)
    nq_clean = normalize_fn(cleaned)
    candidates: list[str] = []
    for base in (nq_clean, nq):
        if not base:
            continue
        for cut in (55, 34, 22):
            seg = base[:cut].strip()
            if len(seg) >= 6 and seg not in candidates:
                candidates.append(seg)
    words = [w for w in nq_clean.split() if len(w) >= 2 and w.isalpha()]
    if len(words) >= 5:
        prose_probe = " ".join(words[:7]).strip()
        if len(prose_probe) >= 12 and prose_probe not in candidates:
            candidates.append(prose_probe)
    return candidates


def _extract_heading_line_pattern(title: str) -> re.Pattern[str] | None:
    """Build line-anchored regex matching an article/section heading at start of a PDF line."""
    s = clean_okf_snippet(title).strip()
    m_art = re.match(r"^Điều\s+([0-9]+[a-zđ]?)\b", s, re.IGNORECASE)
    if m_art:
        toks = fold_ascii_tokens(m_art.group(1))
        if toks:
            return re.compile(rf"(?:^|\n)\s*điều\s+{re.escape(toks[0])}\b", re.IGNORECASE)
    m_sec = re.match(r"^([A-ZĐ]?\d+(?:\.\d+){1,4}|[A-ZĐ]\.\d+(?:\.\d+)*)\b", s)
    if m_sec:
        code = re.escape(m_sec.group(1))
        return re.compile(rf"(?:^|\n)\s*{code}\b", re.IGNORECASE)
    m_anx = re.match(r"^Phụ\s+lục\s+([IVXLCDM0-9A-ZĐ]+)\b", s, re.IGNORECASE)
    if m_anx:
        code = re.escape(m_anx.group(1))
        return re.compile(rf"(?:^|\n)\s*phụ\s+lục\s+{code}\b", re.IGNORECASE)
    m_form = re.match(r"^(?:Mẫu\s+số|Mẫu)\s+0*([0-9]+[a-zđ]?)\b", s, re.IGNORECASE)
    if m_form:
        fcode = re.escape(m_form.group(1))
        return re.compile(rf"(?:^|\n)\s*(?:mẫu\s+số|mẫu)\s+0*{fcode}\b", re.IGNORECASE)
    return None


def _extract_heading_ascii_pattern(title: str) -> re.Pattern[str] | None:
    """Build ASCII token regex for OCR/diacritic-stripped PDFs."""
    s = clean_okf_snippet(title).strip()
    m_art = re.match(r"^Điều\s+([0-9]+[a-zđ]?)\b", s, re.IGNORECASE)
    if m_art:
        toks = fold_ascii_tokens(m_art.group(1))
        if toks:
            return re.compile(rf"\bdieu\s+{re.escape(toks[0])}\b")
    m_sec = re.match(r"^([A-ZĐ]?\d+(?:\.\d+){1,4}|[A-ZĐ]\.\d+(?:\.\d+)*)\b", s)
    if m_sec:
        parts = [fold_ascii_tokens(x)[0] for x in m_sec.group(1).split(".") if fold_ascii_tokens(x)]
        if len(parts) >= 2:
            return re.compile(r"\b" + r"\s+".join(re.escape(p) for p in parts) + r"\b")
    return None


def _compute_content_verified_end_page(
    index: PdfPageIndex,
    p_start: int,
    next_start: int | None,
    clean_text: str,
    *,
    next_title: str = "",
    max_cap: int = 18,
) -> int:
    """Compute exact 1-indexed `pdf_page_end >= p_start` verified by body/tail shingles."""
    if next_start is not None and next_start <= p_start:
        return p_start
    char_len = len(clean_text.strip())
    plausible_span = max(1, char_len // 450 + 2)
    upper = min(
        index.total_pages,
        next_start if next_start is not None else (p_start + plausible_span),
        p_start + max(plausible_span, max_cap),
    )
    if upper <= p_start:
        return p_start

    vi_all = norm_vi_tokens(clean_text)
    asc_all = fold_ascii_tokens(clean_text)
    body_v3 = _make_ngrams(vi_all, 3, limit=160)
    body_a3 = _make_ngrams(asc_all, 3, limit=160)
    tail_v3 = _make_ngrams(vi_all[-90:], 3, limit=60)
    tail_a3 = _make_ngrams(asc_all[-90:], 3, limit=60)
    tail_v2 = _make_ngrams(vi_all[-50:], 2, limit=40)
    next_line_re = _extract_heading_line_pattern(next_title) if next_title else None
    has_own_rear_kw = bool(_REAR_SECTION_HEAD_RE.search(clean_text[:200]))

    best_end = p_start
    for pno in range(p_start + 1, upper + 1):
        p_idx = pno - 1
        raw_pg = index.raw_pages[p_idx]
        if next_start is not None and pno == next_start:
            m_anx_top = _REAR_SECTION_HEAD_RE.search(raw_pg)
            if m_anx_top and len(raw_pg[: m_anx_top.start()].strip()) < 90:
                break
            if next_line_re is not None:
                m_nb = next_line_re.search(raw_pg)
                # If next heading starts right at top of page (only optional running Gazette header above),
                # zero lines of the previous item spilled onto `next_start`.
                if m_nb and len(raw_pg[: m_nb.start()].strip()) < 115:
                    break
            t_hits = max(
                sum(1 for g in tail_v3 if g in index.norm_3grams[p_idx]),
                sum(1 for g in tail_a3 if g in index.ascii_3grams[p_idx]),
            )
            t2_hits = sum(1 for g in tail_v2 if g in index.norm_2grams[p_idx])
            if t_hits >= 2 or (len(tail_v3) < 3 and t2_hits >= 3):
                best_end = pno
            break

        m_anx_break = re.search(
            r"^\s*PHỤ\s+LỤC\s+[IVXLCDM0-9A-ZĐ]+\b", raw_pg, re.IGNORECASE | re.MULTILINE
        )
        if m_anx_break and len(raw_pg[: m_anx_break.start()].strip()) < 90:
            break
        if not has_own_rear_kw and next_start is None:
            m_rear = _REAR_SECTION_HEAD_RE.search(raw_pg)
            if m_rear and len(raw_pg[: m_rear.start()].strip()) < 90:
                break

        b_hits = max(
            sum(1 for g in body_v3 if g in index.norm_3grams[p_idx]),
            sum(1 for g in body_a3 if g in index.ascii_3grams[p_idx]),
        )
        t_hits = max(
            sum(1 for g in tail_v3 if g in index.norm_3grams[p_idx]),
            sum(1 for g in tail_a3 if g in index.ascii_3grams[p_idx]),
        )
        if b_hits >= 2 or t_hits >= 1:
            best_end = pno
        elif pno - best_end >= 2:
            break
    return best_end


def locate_clause_spans_v25(
    index: PdfPageIndex | None,
    clauses: list[dict[str, Any]],
    clause_slices: list[str],
) -> list[tuple[int | None, int | None]]:
    """Map `clauses` + `clause_slices` 1-to-1 via per-`source_file` Monotonic Viterbi DP."""
    if not clauses:
        return []
    if index is None or not index.has_usable_text:
        return [(None, None)] * len(clauses)

    by_file: dict[str, list[int]] = {}
    for i, cl in enumerate(clauses):
        sf = str(cl.get("source_file") or "")
        by_file.setdefault(sf, []).append(i)

    out_spans: list[tuple[int | None, int | None]] = [(None, None)] * len(clauses)
    total = index.total_pages
    annex_min_floor_idx = 0

    for sf, idxs in by_file.items():
        file_floor_idx = 0
        if sf.startswith("annexes/") and idxs:
            stem = Path(sf).stem
            m_pl = re.match(r"^phu_luc_([a-z0-9đ]+)(?:_|$)", stem.lower())
            first_clean = clean_okf_snippet(
                f"{clauses[idxs[0]].get('title', '')} {clause_slices[idxs[0]][:600]}"
            )
            fv3 = _make_ngrams(norm_vi_tokens(first_clean), 3, limit=30)
            fa3 = _make_ngrams(fold_ascii_tokens(first_clean), 3, limit=30)
            fv2 = _make_ngrams(norm_vi_tokens(first_clean), 2, limit=20)
            pl_line_re = (
                re.compile(rf"(?:^|\n)\s*phụ\s+lục\s+{re.escape(m_pl.group(1))}\b", re.IGNORECASE)
                if m_pl
                else None
            )
            search_lo = min(annex_min_floor_idx, max(0, total - 1))
            best_ap, best_as = search_lo, 0.0
            for p_i in range(search_lo, total):
                if index.is_toc_page[p_i]:
                    continue
                sc = index.score_page(p_i, fv3, fa3, fv2)
                if pl_line_re and pl_line_re.search(index.raw_pages[p_i][:450]):
                    sc += 12.0
                if sc > best_as:
                    best_as, best_ap = sc, p_i
            file_floor_idx = best_ap if best_as >= 6.0 else search_lo

        score_matrix: list[list[float]] = []
        expected_spans: list[int] = []
        cleans: list[str] = []

        for c_idx in idxs:
            title = str(clauses[c_idx].get("title") or "")
            raw_sl = clause_slices[c_idx]
            cleaned = clean_okf_snippet(f"{title}\n{raw_sl}")
            cleans.append(cleaned)
            expected_spans.append(max(1, len(cleaned) // 1100 + 1))

            head_clean = clean_okf_snippet(f"{title} {raw_sl[:450]}")
            vi_toks = norm_vi_tokens(head_clean)
            asc_toks = fold_ascii_tokens(head_clean)
            v3 = _make_ngrams(vi_toks, 3, limit=28)
            a3 = _make_ngrams(asc_toks, 3, limit=28)
            v2 = _make_ngrams(vi_toks, 2, limit=20)
            probes = _build_pdf_probes(head_clean, lambda s: " ".join(norm_vi_tokens(s)))
            line_re = _extract_heading_line_pattern(title)
            asc_re = _extract_heading_ascii_pattern(title)

            row_sc = [0.0] * total
            for p_i in range(file_floor_idx, total):
                if index.is_toc_page[p_i] and total > 3:
                    row_sc[p_i] = -6.0
                    continue
                sc = index.score_page(p_i, v3, a3, v2)
                if probes and len(probes[0]) >= 16 and probes[0] in index.norm_pages[p_i]:
                    sc += 9.0
                elif (
                    len(probes) > 1 and len(probes[1]) >= 14 and probes[1] in index.norm_pages[p_i]
                ):
                    sc += 6.0
                if line_re and line_re.search(index.raw_pages[p_i]):
                    sc += 7.5
                elif asc_re and asc_re.search(index.ascii_pages[p_i]):
                    sc += 4.5
                row_sc[p_i] = sc
            score_matrix.append(row_sc)

        starts = _solve_monotonic_viterbi(
            score_matrix, expected_spans, floor_page_idx=file_floor_idx, jump_penalty=0.42
        )

        n_f = len(idxs)
        for pos, c_idx in enumerate(idxs):
            ps = starts[pos]
            nxt_s = starts[pos + 1] if pos + 1 < n_f else None
            nxt_t = str(clauses[idxs[pos + 1]].get("title") or "") if pos + 1 < n_f else ""
            pe = _compute_content_verified_end_page(index, ps, nxt_s, cleans[pos], next_title=nxt_t)
            out_spans[c_idx] = (ps, pe)
            if isinstance(ps, int) and ps >= 1:
                annex_min_floor_idx = max(annex_min_floor_idx, ps - 1)

    # Clamp annex clause `pdf_page_end` so the last clause of an annex never bleeds into subsequent annexes
    annex_groups: list[tuple[int, str, list[int]]] = []
    for c_idx, cl in enumerate(clauses):
        s_rel = str(cl.get("source_file") or "")
        ps_val = out_spans[c_idx][0]
        if s_rel.startswith("annexes/") and isinstance(ps_val, int):
            if annex_groups and annex_groups[-1][1] == s_rel:
                annex_groups[-1][2].append(c_idx)
            else:
                existing = next((g for g in annex_groups if g[1] == s_rel), None)
                if existing is not None:
                    existing[2].append(c_idx)
                else:
                    annex_groups.append((ps_val, s_rel, [c_idx]))
    if len(annex_groups) >= 2:
        annex_groups.sort(key=lambda g: (min(out_spans[i][0] or 10**9 for i in g[2]), g[1]))
        for g_i in range(len(annex_groups) - 1):
            nxt_idxs = annex_groups[g_i + 1][2]
            nxt_starts = [p for i in nxt_idxs if isinstance((p := out_spans[i][0]), int)]
            if not nxt_starts:
                continue
            nxt_ps = min(nxt_starts)
            nxt_top = "\n".join(
                ln.strip() for ln in index.raw_pages[nxt_ps - 1].splitlines() if ln.strip()
            )[:180]
            cap_pe = (
                nxt_ps - 1
                if re.search(r"\bPHỤ\s+LỤC\s+[IVXLCDM0-9A-ZĐ]+\b", nxt_top, re.IGNORECASE)
                else nxt_ps
            )
            for c_idx in annex_groups[g_i][2]:
                cps, cpe = out_spans[c_idx]
                if isinstance(cps, int) and isinstance(cpe, int):
                    bound_pe = max(cps, cap_pe)
                    if cpe > bound_pe:
                        out_spans[c_idx] = (cps, bound_pe)

    return out_spans


from ccba_legal._pdf_compartment_locators import (
    _table_natural_sort_key as _table_natural_sort_key,
)
from ccba_legal._pdf_compartment_locators import (
    locate_figure_spans_v25 as locate_figure_spans_v25,
)
from ccba_legal._pdf_compartment_locators import (
    locate_table_spans_v25 as locate_table_spans_v25,
)
from ccba_legal._pdf_compartment_locators import (
    locate_template_spans_v25 as locate_template_spans_v25,
)


def locate_pdf_page_spans_v25(
    pdf_path: Path | None,
    queries: list[str],
    *,
    normalize_fn: Callable[[str], str],
    pdf_origin: str | None = None,
    monotonic: bool = True,
    preloaded_pages: list[str] | None = None,
) -> list[tuple[int | None, int | None]]:
    """Map ordered heading/title queries to 1-indexed `(pdf_page_start, pdf_page_end)` spans."""
    if not queries:
        return []
    index = PdfPageIndex.from_pdf(pdf_path, pdf_origin=pdf_origin, preloaded_pages=preloaded_pages)
    if index is None:
        return [(None, None)] * len(queries)

    total_pages = index.total_pages
    starts: list[int | None] = []
    cursor_idx = 0

    for q in queries:
        probes = _build_pdf_probes(q, normalize_fn)
        cleaned_q = clean_okf_snippet(q)
        v3 = _make_ngrams(norm_vi_tokens(cleaned_q), 3, limit=24)
        a3 = _make_ngrams(fold_ascii_tokens(cleaned_q), 3, limit=24)
        v2 = _make_ngrams(norm_vi_tokens(cleaned_q), 2, limit=18)
        asc_re = _extract_heading_ascii_pattern(q)

        found_page: int | None = None
        search_ranges = (range(cursor_idx, total_pages),) if monotonic else (range(0, total_pages),)
        for probe in probes:
            for r_span in search_ranges:
                for p_idx in r_span:
                    if index.is_toc_page[p_idx]:
                        continue
                    if probe in index.norm_pages[p_idx]:
                        found_page = p_idx + 1
                        if monotonic and cursor_idx <= p_idx <= cursor_idx + 35:
                            cursor_idx = p_idx
                        break
                if found_page is not None:
                    break
            if found_page is not None:
                break

        if found_page is None:
            win = range(cursor_idx, total_pages) if monotonic else range(0, total_pages)
            best_p: int | None = None
            best_sc = 0.0
            for p_idx in win:
                if index.is_toc_page[p_idx]:
                    continue
                sc = index.score_page(p_idx, v3, a3, v2)
                if asc_re and asc_re.search(index.ascii_pages[p_idx]):
                    sc += 4.5
                if sc > best_sc:
                    best_sc = sc
                    best_p = p_idx + 1
            if best_p is not None and best_sc >= 3.5:
                found_page = best_p
                if monotonic and best_p - 1 >= cursor_idx:
                    cursor_idx = best_p - 1

        starts.append(found_page)

    spans: list[tuple[int | None, int | None]] = []
    for idx, p_start in enumerate(starts):
        if p_start is None:
            spans.append((None, None))
            continue
        nxt_start: int | None = None
        if monotonic:
            for nxt in starts[idx + 1 :]:
                if nxt is not None and nxt >= p_start:
                    nxt_start = nxt
                    break
        p_end = _compute_content_verified_end_page(
            index, p_start, nxt_start, clean_okf_snippet(queries[idx])
        )
        spans.append((p_start, min(total_pages, p_end)))
    return spans
