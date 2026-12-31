# Copyright (c) 2026 CCBA. All rights reserved.
"""1:1 PDF Page Span Locators for OKF v2.5 Specialized Compartments (Tables, Templates, Figures).

Split from `_pdf_span_locator.py` to keep every Hub `.py` module strictly below 800 LOC.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from ccba_legal._pdf_span_locator import (
    _ROMAN_VALS,
    PdfPageIndex,
    _compute_content_verified_end_page,
    _make_ngrams,
    _solve_monotonic_viterbi,
    clean_okf_snippet,
    fold_ascii_tokens,
    norm_vi_tokens,
    sort_annex_paths_v25,
)

_SYNTH_TABLE_TITLE_RE = re.compile(r"^Bảng\s+0*\d+\s*\(", re.IGNORECASE)


def locate_table_spans_v25(
    index: PdfPageIndex | None,
    bundle_dir: Path,
    tbl_items: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
) -> list[tuple[int | None, int | None]]:
    """Map `tables_catalog.json` entries 1-to-1 using CSV cell 3-grams, footnotes & clause bounds."""
    if not tbl_items:
        return []
    if index is None or not index.has_usable_text:
        return [(None, None)] * len(tbl_items)

    clause_pages: dict[str, tuple[int, int]] = {}
    for cl in clauses:
        cid = str(cl.get("clause_id") or "")
        ps, pe = cl.get("pdf_page_start"), cl.get("pdf_page_end")
        if cid and isinstance(ps, int) and isinstance(pe, int):
            clause_pages[cid] = (ps, pe)

    total = index.total_pages
    any_tbl_head_re = re.compile(r"(?:^|\n)\s*bảng\s+(?:số\s+)?[0-9a-zđ]", re.IGNORECASE)
    out: list[tuple[int | None, int | None]] = []

    for tbl in tbl_items:
        tid = str(tbl.get("table_id") or tbl.get("file_stem") or "")
        title = str(tbl.get("title") or "")
        csv_rel = str(tbl.get("csv_path") or f"tables/csv/{tid}.csv")
        csv_p = bundle_dir / csv_rel
        rows: list[list[str]] = []
        if csv_p.is_file():
            with open(csv_p, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.reader(fh))

        head_cells = " ".join(" ".join(r) for r in rows[:8])
        all_cells = " ".join(" ".join(r) for r in rows)
        fns = " ".join(str(x) for x in (tbl.get("footnotes") or []))
        is_synth = bool(_SYNTH_TABLE_TITLE_RE.match(title))
        head_probe_txt = clean_okf_snippet(("" if is_synth else title) + "\n" + head_cells)
        full_probe_txt = clean_okf_snippet(
            ("" if is_synth else title) + "\n" + all_cells + "\n" + fns
        )

        hv3 = _make_ngrams(norm_vi_tokens(head_probe_txt), 3, limit=40)
        ha3 = _make_ngrams(fold_ascii_tokens(head_probe_txt), 3, limit=40)
        hv2 = _make_ngrams(norm_vi_tokens(head_probe_txt), 2, limit=30)

        cap_line_pat: re.Pattern[str] | None = None
        cap_asc_pat: re.Pattern[str] | None = None
        if not is_synth:
            m_cap = re.match(r"^Bảng\s+0*([A-Z0-9Đ]+(?:[\._][A-Z0-9Đ]+)*)\b", title, re.IGNORECASE)
            if m_cap:
                raw_code = re.escape(m_cap.group(1).replace("_", "."))
                cap_line_pat = re.compile(rf"(?:^|\n)\s*bảng\s+0*{raw_code}\b", re.IGNORECASE)
                cap_toks = fold_ascii_tokens(m_cap.group(1).replace("_", " ").replace(".", " "))
                if cap_toks:
                    cap_asc_pat = re.compile(
                        r"\bbang\s+0*" + r"[\.\s_-]*".join(re.escape(t) for t in cap_toks) + r"\b"
                    )

        ref_pages: list[int] = []
        for rc in tbl.get("referenced_by_clauses") or []:
            if rc in clause_pages:
                rps, rpe = clause_pages[rc]
                ref_pages.extend([rps, rpe])

        windows: list[range] = []
        if ref_pages:
            w_lo = max(0, min(ref_pages) - 2)
            w_hi = min(total, max(ref_pages) + 6)
            windows.append(range(w_lo, w_hi))
        windows.append(range(0, total))

        found_ps: int | None = None
        for w_i, win in enumerate(windows):
            best_p: int | None = None
            best_sc = 0.0
            for p_i in win:
                if index.is_toc_page[p_i]:
                    continue
                sc = index.score_page(p_i, hv3, ha3, hv2)
                if cap_line_pat and cap_line_pat.search(index.raw_pages[p_i]):
                    if sc >= 1.2 or w_i == 0 or len(windows) == 1:
                        sc += 8.5
                elif cap_asc_pat and cap_asc_pat.search(index.ascii_pages[p_i]):
                    if sc >= 1.5 or w_i == 0:
                        sc += 5.0
                if sc > best_sc:
                    best_sc = sc
                    best_p = p_i + 1
            if best_p is not None and best_sc >= (2.2 if w_i == 0 and ref_pages else 2.6):
                found_ps = best_p
                break

        if found_ps is None and ref_pages:
            found_ps = min(ref_pages)
        if found_ps is None and total > 0:
            found_ps = 1
        if found_ps is None:
            out.append((None, None))
            continue

        bv3 = _make_ngrams(norm_vi_tokens(full_probe_txt), 3, limit=240)
        ba3 = _make_ngrams(fold_ascii_tokens(full_probe_txt), 3, limit=240)
        bv2 = _make_ngrams(norm_vi_tokens(full_probe_txt), 2, limit=120)
        min_cont_hits = max(2, min(5, len(bv3) // 16))
        max_tbl_pages = max(1, len(rows) // 6 + 2)
        pe = found_ps
        for pno in range(found_ps + 1, min(total, found_ps + max_tbl_pages) + 1):
            p_i = pno - 1
            raw_pg = index.raw_pages[p_i]
            has_cont = bool(
                cap_asc_pat
                and cap_asc_pat.search(index.ascii_pages[p_i])
                and "tiep" in index.ascii_pages[p_i]
            )
            if not has_cont:
                m_other_tbl = any_tbl_head_re.search(raw_pg)
                if (
                    m_other_tbl
                    and len(raw_pg[: m_other_tbl.start()].strip()) < 115
                    and not (cap_line_pat and cap_line_pat.search(raw_pg[:200]))
                ):
                    break
            v3_h = sum(1 for g in bv3 if g in index.norm_3grams[p_i])
            a3_h = sum(1 for g in ba3 if g in index.ascii_3grams[p_i])
            v2_h = sum(1 for g in bv2 if g in index.norm_2grams[p_i])
            if max(v3_h, a3_h) >= min_cont_hits or has_cont or (len(bv3) < 6 and v2_h >= 4):
                pe = pno
            else:
                break
        out.append((found_ps, pe))
    return out


def locate_template_spans_v25(
    index: PdfPageIndex | None,
    bundle_dir: Path,
    tpl_items: list[dict[str, Any]],
) -> list[tuple[int | None, int | None]]:
    """Map `templates_catalog.json` 1-to-1 via Monotonic Viterbi DP & standalone form headers."""
    if not tpl_items:
        return []
    if index is None or not index.has_usable_text:
        return [(None, None)] * len(tpl_items)

    app_ids = [str(t.get("appendix_id") or t.get("rel_path") or "").lower() for t in tpl_items]
    has_multi_roman = any(
        any(f"phu_luc_{r}" in a for r in ("ii", "iii", "iv", "vi", "vii", "viii", "ix"))
        for a in app_ids
    )

    def _tpl_order_key(idx_and_t: tuple[int, dict[str, Any]]) -> tuple[int, int, int, str]:
        orig_i, t = idx_and_t
        rel = str(t.get("rel_path") or "").lower()
        app_rank = 0
        m_ap = re.search(r"phu_luc_([a-z0-9đ]+)", rel)
        if m_ap:
            tok = m_ap.group(1)
            if tok.isdigit():
                app_rank = int(tok)
            elif has_multi_roman and tok in _ROMAN_VALS:
                app_rank = _ROMAN_VALS[tok]
            else:
                app_rank = ord(tok[0])
        is_intro = 0 if "quy_dinh" in rel or "huong_dan" in rel else 1
        m_num = re.search(r"mau_(?:so_)?0*([0-9]+)", rel) or re.search(
            r"([0-9]+)", str(t.get("code") or "")
        )
        f_num = (int(m_num.group(1)) if m_num else (orig_i + 1)) if is_intro else 0
        return (app_rank, is_intro * 1000 + f_num, orig_i, rel)

    ordered = sorted(enumerate(tpl_items), key=_tpl_order_key)
    total = index.total_pages
    score_matrix: list[list[float]] = []
    expected_spans: list[int] = []
    ordered_cleans: list[str] = []
    ordered_codes: list[str] = []

    for _orig_i, tp in ordered:
        rel = str(tp.get("rel_path") or "")
        code = str(tp.get("code") or "")
        title = str(tp.get("title") or "")
        ordered_codes.append(code)
        tp_p = bundle_dir / rel if rel else Path("__missing__")
        raw_md = tp_p.read_text(encoding="utf-8", errors="ignore") if tp_p.is_file() else ""
        cleaned = clean_okf_snippet(f"{code} {title}\n{raw_md}")
        ordered_cleans.append(cleaned)
        expected_spans.append(max(1, len(cleaned) // 1300 + 1))

        head_clean = clean_okf_snippet(f"{title}\n{raw_md[:850]}")
        v3 = _make_ngrams(norm_vi_tokens(head_clean), 3, limit=40)
        a3 = _make_ngrams(fold_ascii_tokens(head_clean), 3, limit=40)
        v2 = _make_ngrams(norm_vi_tokens(head_clean), 2, limit=24)

        m_fnum = re.search(r"(?:mẫu\s+số|mẫu)\s+0*([0-9]+[a-zđ]?)\b", code, re.IGNORECASE)
        m_anx_code = re.match(r"^phụ\s+lục\s+([ivxlcdm0-9a-zđ]+)\b", code.strip(), re.IGNORECASE)
        if m_fnum:
            standalone_pat: re.Pattern[str] | None = re.compile(
                rf"(?:^|\n)\s*(?:mẫu\s+số|mẫu)\s+0*{re.escape(m_fnum.group(1))}\s*(?:$|\n|[-–—:])",
                re.IGNORECASE,
            )
        elif m_anx_code:
            standalone_pat = re.compile(
                rf"(?:^|\n)\s*\(?\s*phụ\s+lục\s+{re.escape(m_anx_code.group(1))}\b",
                re.IGNORECASE,
            )
        else:
            standalone_pat = None

        row_sc = [0.0] * total
        for p_i in range(total):
            if index.is_toc_page[p_i] or index.is_form_dir_page[p_i]:
                row_sc[p_i] = -12.0
                continue
            sc = index.score_page(p_i, v3, a3, v2)
            if standalone_pat and standalone_pat.search(index.raw_pages[p_i]):
                sc += 18.0
            row_sc[p_i] = sc
        score_matrix.append(row_sc)

    ordered_starts = _solve_monotonic_viterbi(
        score_matrix, expected_spans, floor_page_idx=0, jump_penalty=0.22
    )

    out: list[tuple[int | None, int | None]] = [(None, None)] * len(tpl_items)
    for pos, (orig_i, _tp) in enumerate(ordered):
        ps = ordered_starts[pos]
        nxt_s = ordered_starts[pos + 1] if pos + 1 < len(ordered) else None
        nxt_code = ordered_codes[pos + 1] if pos + 1 < len(ordered) else ""
        pe = _compute_content_verified_end_page(
            index, ps, nxt_s, ordered_cleans[pos], next_title=nxt_code, max_cap=25
        )
        out[orig_i] = (ps, pe)
    return out


def locate_figure_spans_v25(
    index: PdfPageIndex | None,
    bundle_dir: Path,
    fig_items: list[dict[str, Any]],
    clauses: list[dict[str, Any]],
    tables_list: list[dict[str, Any]],
) -> list[tuple[int | None, int | None]]:
    """Map every `figures_catalog.yaml` entry (`standalone_figure`, `table_cell_sketch`, `inline_asset`) 1-to-1."""
    if not fig_items:
        return []
    if index is None or not index.has_usable_text:
        return [(None, None)] * len(fig_items)

    tbl_by_id: dict[str, dict[str, Any]] = {
        str(t.get("table_id") or t.get("file_stem") or ""): t for t in tables_list
    }
    clauses_by_file: dict[str, list[dict[str, Any]]] = {}
    for cl in clauses:
        sf = str(cl.get("source_file") or "")
        clauses_by_file.setdefault(sf, []).append(cl)
    file_lines_cache: dict[str, list[str]] = {}

    def _get_lines(rel_f: str) -> list[str]:
        if rel_f not in file_lines_cache:
            fp = bundle_dir / rel_f
            file_lines_cache[rel_f] = (
                fp.read_text(encoding="utf-8", errors="ignore").splitlines() if fp.is_file() else []
            )
        return file_lines_cache[rel_f]

    total = index.total_pages
    out: list[tuple[int | None, int | None]] = []

    for fig in fig_items:
        role = str(fig.get("role") or "standalone_figure")
        img_rel = str(fig.get("image_relpath") or "")
        img_stem = Path(img_rel).stem if img_rel else ""
        slug = str(fig.get("slug") or "")
        anc_token = f'id="hinh-{slug.replace("_", "-")}"' if slug else ""
        parent_tid = str(fig.get("parent_table_id") or "")

        if role == "table_cell_sketch" and parent_tid in tbl_by_id:
            ptbl = tbl_by_id[parent_tid]
            tps, tpe = ptbl.get("pdf_page_start"), ptbl.get("pdf_page_end")
            if isinstance(tps, int) and isinstance(tpe, int):
                if tps == tpe:
                    out.append((tps, tpe))
                    continue
                csv_p = bundle_dir / str(ptbl.get("csv_path") or f"tables/csv/{parent_tid}.csv")
                row_ctx = ""
                if csv_p.is_file() and img_stem:
                    with open(csv_p, encoding="utf-8-sig", newline="") as fh:
                        c_rows = list(csv.reader(fh))
                    for r_i, r_vals in enumerate(c_rows):
                        if img_stem in " ".join(r_vals):
                            lo_r = max(1, r_i - 1)
                            hi_r = min(len(c_rows), r_i + 2)
                            row_ctx = " ".join(" ".join(c_rows[k]) for k in range(lo_r, hi_r))
                            break
                if row_ctx:
                    rc_clean = clean_okf_snippet(row_ctx)
                    rv3 = _make_ngrams(norm_vi_tokens(rc_clean), 3, limit=24)
                    ra3 = _make_ngrams(fold_ascii_tokens(rc_clean), 3, limit=24)
                    rv2 = _make_ngrams(norm_vi_tokens(rc_clean), 2, limit=20)
                    best_row_p = tps
                    best_row_sc = -1.0
                    for pno in range(max(1, tps), min(total, tpe) + 1):
                        sc = index.score_page(pno - 1, rv3, ra3, rv2)
                        if sc > best_row_sc:
                            best_row_sc = sc
                            best_row_p = pno
                    if best_row_sc > 0:
                        out.append((best_row_p, best_row_p))
                        continue
                out.append((tps, min(tpe, tps + 1)))
                continue

        refs = list(fig.get("referenced_in") or [])
        if not refs:
            main_md = f"{bundle_dir.name}.md"
            if (bundle_dir / main_md).is_file():
                refs = [main_md]
            if (bundle_dir / "annexes").is_dir():
                refs.extend(
                    f"annexes/{p.name}"
                    for p in sort_annex_paths_v25(list((bundle_dir / "annexes").glob("*.md")))
                )

        ctx_text = str(fig.get("title") or "")
        win_lo, win_hi = 1, total
        for rel_f in refs:
            lns = _get_lines(str(rel_f))
            hit_ln: int | None = None
            for l_i, ln in enumerate(lns, 1):
                if (img_stem and img_stem in ln) or (anc_token and anc_token in ln):
                    hit_ln = l_i
                    lo = max(0, l_i - 6)
                    hi = min(len(lns), l_i + 6)
                    ctx_text += "\n" + "\n".join(lns[lo:hi])
                    break
            if hit_ln is not None:
                for cl in clauses_by_file.get(str(rel_f), []):
                    ls = int(cl.get("line_start") or 1)
                    le = int(cl.get("line_end") or ls)
                    cps, cpe = cl.get("pdf_page_start"), cl.get("pdf_page_end")
                    if ls <= hit_ln <= le and isinstance(cps, int) and isinstance(cpe, int):
                        win_lo = max(1, cps - 1)
                        win_hi = min(total, cpe + 1)
                        break
                break

        card_p = bundle_dir / "figures" / "cards" / f"hinh_{slug}.md"
        if card_p.is_file():
            ctx_text += "\n" + card_p.read_text(encoding="utf-8", errors="ignore")[:500]

        clean_ctx = clean_okf_snippet(ctx_text)
        fv3 = _make_ngrams(norm_vi_tokens(clean_ctx), 3, limit=30)
        fa3 = _make_ngrams(fold_ascii_tokens(clean_ctx), 3, limit=30)
        fv2 = _make_ngrams(norm_vi_tokens(clean_ctx), 2, limit=24)

        tag_raw = str(fig.get("tag") or slug).removeprefix("hinh_").replace("_", ".")
        fig_line_pat = (
            re.compile(
                rf"(?:^|\n)\s*hình\s+0*{re.escape(tag_raw)}\s*(?:[-–—:]|$)",
                re.IGNORECASE,
            )
            if role == "standalone_figure" and tag_raw
            else None
        )

        found_fp: int | None = None
        for win in (range(win_lo - 1, win_hi), range(0, total)):
            cand_p: int | None = None
            cand_sc = 0.0
            for p_i in win:
                if index.is_toc_page[p_i]:
                    continue
                sc = index.score_page(p_i, fv3, fa3, fv2)
                if fig_line_pat and fig_line_pat.search(index.raw_pages[p_i]):
                    sc += 10.0
                if sc > cand_sc:
                    cand_sc = sc
                    cand_p = p_i + 1
            if cand_p is not None and cand_sc >= 1.5:
                found_fp = cand_p
                break

        if found_fp is None and win_lo <= win_hi < total:
            found_fp = win_lo
        if found_fp is None and total > 0:
            found_fp = 1
        out.append((found_fp, found_fp) if found_fp is not None else (None, None))
    return out
