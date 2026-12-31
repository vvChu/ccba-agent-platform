# Copyright (c) 2026 CCBA. All rights reserved.
"""DOCX-Backed Root-Cause Structural & Micro-Formula Rehydrator for Technical Standards (OKF v2.5).

Executes 4 deterministic root-cause passes from `sources/<slug>.docx`:
1. Enriches `figures_catalog.yaml` with `source_rids`/`source_media`, strips `figure_rids` formula
   collisions (e.g. `RID659`), and enforces the 5-Point Hard Fence moving figure legend tables
   below the figure image as clean bullet lists.
2. Restores swallowed `"Đơn vị tính bằng ..."` lines above tables in Markdown + JSON + catalog.
3. Expands `N`-column `<w:p>`-stacked data tables satisfying all 4 keys of §3.1 across Markdown,
   CSV, JSON, and `tables_catalog.json` (recording `keep_soft_br_rows` when soft `<w:br/>` is kept).
4. Re-OCRs suspect/micro-raster formula blocks via Context-Aware 4x Lanczos Padded Vision and
   persists verified receipts to `formulas_override.yaml` for offline CI determinism.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any

import yaml

from ccba_legal._figure_zone_helpers import assert_safe_bundle_target
from ccba_legal.converters._standard_figure_fence import (
    apply_figure_hard_fence_on_markdown,
    enrich_figures_catalog_and_get_rids,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    audit_formula_symbol_consistency,
    can_safely_expand_stacked_table,
    extract_symbol_vocabulary_from_texts,
    is_footnote_leadin_row,
    normalize_latex_nfc,
    unfold_two_up_parallel_table,
    unique_json_headers,
)
from ccba_legal.formula_harvester import extract_latex_from_image


def _el_plain_text(el: Any) -> str:
    """Extract clean single-line text from OpenXML `<w:t>` leaf nodes (avoiding CT_P 3x itertext)."""
    parts: list[str] = []
    for node in el.iter():
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag == "t" and node.text:
            parts.append(node.text.replace("\xa0", " "))
        elif tag in ("br", "tab"):
            parts.append(" ")
    return " ".join("".join(parts).split()).strip()


def _el_rids(el: Any) -> list[str]:
    """Return ordered image relationship IDs (`r:id` and `r:embed`) inside an OpenXML element."""
    xml_s = el.xml if hasattr(el, "xml") else ""
    out: list[str] = []
    for rid in re.findall(r'r:(?:id|embed)="([^"]+)"', xml_s):
        if rid not in out:
            out.append(rid)
    return out


def _build_table_slug(part_id: str | None, t_num: str) -> str:
    raw = t_num.strip().lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
    if raw.isdigit() and len(raw) == 1:
        raw_padded = f"0{raw}"
    else:
        raw_padded = raw
    if part_id:
        p_clean = part_id.strip().lower().replace(".", "_").replace("-", "_")
        return f"bang_{p_clean}_{raw_padded}"
    return f"bang_{raw}"


def _resolve_existing_table_stem(bundle_dir: Path, t_num: str) -> str | None:
    """Match a DOCX table number (`'B.13'`, `'1'`) to its existing stem in `tables/csv/`."""
    csv_dir = bundle_dir / "tables" / "csv"
    if not csv_dir.is_dir():
        return None
    norm = t_num.strip().lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
    candidates = [f"bang_{norm}"]
    if norm.isdigit():
        candidates.append(f"bang_{int(norm):02d}")
        candidates.append(f"bang_{int(norm)}")
    for cand in candidates:
        if (csv_dir / f"{cand}.csv").is_file():
            return cand
    return None


__all__ = [
    "apply_figure_hard_fence_on_markdown",
    "enrich_figures_catalog_and_get_rids",
    "reocr_suspect_micro_formulas",
    "restore_units_and_expand_stacked_tables",
]


def _scan_docx_table_units_and_dom(
    bundle_dir: Path,
    doc: Any,
) -> tuple[dict[str, str], dict[str, list[tuple[list[int], list[int]]]]]:
    """Extract per-table `unit_line` and `data_rows` `(w:p_counts, w:br_counts)` from DOCX body."""
    units_by_stem: dict[str, str] = {}
    dom_by_stem: dict[str, list[tuple[list[int], list[int]]]] = {}
    body = list(doc.element.body.iterchildren())

    def _is_empty_p(el: Any) -> bool:
        if not el.tag.endswith("p"):
            return False
        if _el_plain_text(el):
            return False
        return not any(tok in el.xml for tok in ("imagedata", "blip", "oMath", "OLEObject"))

    pending_caption_num: str | None = None
    pending_unit: str | None = None

    i = 0
    while i < len(body):
        el = body[i]
        if el.tag.endswith("p"):
            txt = _el_plain_text(el)
            if not txt:
                i += 1
                continue
            m_cap = re.match(
                r"^(?:Bảng|BẢNG)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*(?:[\-–—:\.]|$)",
                txt,
            )
            if m_cap:
                pending_caption_num = m_cap.group(1)
                i += 1
                continue
            m_unit = re.match(
                r"^(?:Đơn\s+vị\s+tính(?:\s+bằng)?|ĐƠN\s+VỊ\s+TÍNH)\s*(.+)$",
                txt,
                re.IGNORECASE,
            )
            if m_unit:
                u_tail = re.sub(r"^[:–—\-]\s*", "", m_unit.group(1).strip()).strip()
                u_line = f"Đơn vị tính bằng {u_tail}"
                # Transparent empty-<w:p> lookahead: attach ONLY if next non-empty is tbl or Bảng+tbl
                j = i + 1
                while j < len(body) and _is_empty_p(body[j]):
                    j += 1
                if j < len(body):
                    if body[j].tag.endswith("tbl"):
                        pending_unit = u_line
                    elif body[j].tag.endswith("p") and re.match(
                        r"^(?:Bảng|BẢNG)\s+[0-9A-Za-zĐđ]+", _el_plain_text(body[j])
                    ):
                        k = j + 1
                        while k < len(body) and _is_empty_p(body[k]):
                            k += 1
                        if k < len(body) and body[k].tag.endswith("tbl"):
                            pending_unit = u_line
                i += 1
                continue
            # Non-empty non-caption paragraph resets pending table state
            pending_caption_num = None
            pending_unit = None
            i += 1
            continue

        if el.tag.endswith("tbl"):
            if pending_caption_num:
                stem = _resolve_existing_table_stem(
                    bundle_dir, pending_caption_num
                ) or _build_table_slug(None, pending_caption_num)
                if pending_unit:
                    units_by_stem[stem] = pending_unit

                # Compute DOM `data_rows` excluding w:tblHeader, leading non-stacked headers, and footnote trs
                trs = el.xpath('./*[local-name()="tr"]')
                tr_records: list[tuple[bool, list[str], list[int], list[int]]] = []
                for tr in trs:
                    has_hdr_flag = bool(
                        tr.xpath('./*[local-name()="trPr"]/*[local-name()="tblHeader"]')
                    )
                    tcs = tr.xpath('./*[local-name()="tc"]')
                    cell_txts = [_el_plain_text(tc) for tc in tcs]
                    p_cnts = [len(tc.xpath('./*[local-name()="p"]')) for tc in tcs]
                    br_cnts = [len(tc.xpath('.//*[local-name()="br"]')) for tc in tcs]
                    tr_records.append((has_hdr_flag, cell_txts, p_cnts, br_cnts))

                # Drop leading header rows (at least row 0; also multi-tier header rows with p_cnt == 1)
                start_r = 1
                while start_r < len(tr_records):
                    hdr_f, c_txts, p_cnts, _ = tr_records[start_r]
                    if hdr_f:
                        start_r += 1
                        continue
                    # Multi-tier subheader row (e.g. tr[1] of Bảng B.13 where tr[0] had 2 merged tcs and tr[1] has 4 single-p subheaders)
                    if (
                        start_r == 1
                        and len(tr_records[0][1]) < len(c_txts)
                        and max(p_cnts, default=0) <= 2
                    ):
                        # Check if next row has >= 3 paragraphs or numeric data
                        if (
                            start_r + 1 < len(tr_records)
                            and max(tr_records[start_r + 1][2], default=0) >= 3
                        ):
                            start_r += 1
                            continue
                    break

                data_dom: list[tuple[list[int], list[int]]] = []
                for _hf, c_txts, p_cnts, br_cnts in tr_records[start_r:]:
                    if not any(c_txts):
                        continue
                    if len(c_txts) == 1 or is_footnote_leadin_row(c_txts):
                        continue
                    data_dom.append((p_cnts, br_cnts))
                dom_by_stem[stem] = data_dom

            pending_caption_num = None
            pending_unit = None
        i += 1

    return units_by_stem, dom_by_stem


def restore_units_and_expand_stacked_tables(
    bundle_dir: Path,
    doc: Any | None,
    md_targets: list[Path],
) -> dict[str, int]:
    """Restore missing table units and expand 4-Key N-column stacked tables across MD/CSV/JSON."""
    res = {"units_restored": 0, "stacked_tables_expanded": 0, "soft_br_recorded": 0}
    units_by_stem, dom_by_stem = (
        _scan_docx_table_units_and_dom(bundle_dir, doc) if doc is not None else ({}, {})
    )

    csv_dir = bundle_dir / "tables" / "csv"
    json_dir = bundle_dir / "tables" / "json"
    cat_path = bundle_dir / "tables" / "tables_catalog.json"
    cat_obj: dict[str, Any] | None = None
    cat_by_stem: dict[str, dict[str, Any]] = {}
    if cat_path.is_file():
        try:
            loaded = json.loads(cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("tables"), list):
                cat_obj = loaded
                for item in loaded["tables"]:
                    if isinstance(item, dict):
                        st = str(item.get("file_stem") or item.get("table_id") or "")
                        if st:
                            cat_by_stem[st] = item
        except (OSError, json.JSONDecodeError):
            cat_obj = None

    cat_dirty = False
    expanded_by_stem: dict[str, list[list[str]]] = {}

    if csv_dir.is_dir():
        for cp in sorted(csv_dir.glob("*.csv")):
            stem = cp.stem
            unit_val = units_by_stem.get(stem)
            jp = json_dir / f"{stem}.json"

            with open(cp, encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.reader(fh))
            if len(rows) >= 2:
                headers = rows[0]
                data_rows = [r for r in rows[1:] if any(c.strip() for c in r)]
                dom_checks = dom_by_stem.get(stem)
                exempt_set = set((cat_by_stem.get(stem) or {}).get("keep_soft_br_rows") or ())
                ok_2up, hdrs_2up, rows_2up = unfold_two_up_parallel_table(headers, data_rows)
                keep_soft: list[int] = []
                if ok_2up:
                    headers = hdrs_2up
                    ok_exp, exp_rows = True, rows_2up
                else:
                    ok_exp, exp_rows, keep_soft = can_safely_expand_stacked_table(
                        data_rows,
                        is_uncaptioned_glossary=False,
                        dom_tr_checks=dom_checks,
                        exempt_row_indices=exempt_set,
                    )
                if keep_soft and set(keep_soft) != exempt_set:
                    res["soft_br_recorded"] += len(keep_soft)
                    if stem in cat_by_stem:
                        cat_by_stem[stem]["keep_soft_br_rows"] = keep_soft
                        cat_dirty = True
                    if jp.is_file():
                        jdata = json.loads(jp.read_text(encoding="utf-8"))
                        jdata["keep_soft_br_rows"] = keep_soft
                        jp.write_text(
                            json.dumps(jdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                        )
                elif ok_exp and (ok_2up or len(exp_rows) > len(data_rows)):
                    res["stacked_tables_expanded"] += 1
                    new_all = [headers] + exp_rows
                    expanded_by_stem[stem] = new_all
                    with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
                        csv.writer(fh).writerows(new_all)
                    if stem in cat_by_stem:
                        cat_by_stem[stem]["rows_count"] = len(exp_rows)
                        cat_by_stem[stem]["columns_count"] = len(headers)
                        cat_by_stem[stem]["headers"] = headers
                        cat_dirty = True
                    if jp.is_file():
                        jdata = json.loads(jp.read_text(encoding="utf-8"))
                        clean_hdrs = headers if ok_2up else (jdata.get("headers") or headers)
                        json_keys = unique_json_headers(
                            [
                                clean_hdrs[i] if i < len(clean_hdrs) else ""
                                for i in range(len(headers))
                            ]
                        )
                        jdata["headers"] = clean_hdrs
                        jdata["rows"] = [
                            {
                                "_row_id": r_i,
                                **{
                                    (
                                        json_keys[c_i] if c_i < len(json_keys) else f"col_{c_i + 1}"
                                    ): re.sub(r"<[^>]+>", "", val).strip()
                                    for c_i, val in enumerate(r_vals)
                                },
                            }
                            for r_i, r_vals in enumerate(exp_rows, 1)
                        ]
                        if unit_val:
                            jdata["unit"] = unit_val
                        jp.write_text(
                            json.dumps(jdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                        )

            if unit_val:
                if stem in cat_by_stem and cat_by_stem[stem].get("unit") != unit_val:
                    cat_by_stem[stem]["unit"] = unit_val
                    cat_dirty = True
                if jp.is_file():
                    jdata = json.loads(jp.read_text(encoding="utf-8"))
                    if jdata.get("unit") != unit_val:
                        jdata["unit"] = unit_val
                        jp.write_text(
                            json.dumps(jdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                        )

    if cat_dirty and cat_obj is not None:
        cat_path.write_text(
            json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    # Apply restored unit lines and expanded GFM tables to Markdown files
    for md_p in md_targets:
        txt = md_p.read_text(encoding="utf-8")
        orig = txt

        # Match `<a id="bang-..."></a>\n### Bảng <num>...` followed by its GFM table
        tbl_sec_pat = re.compile(
            r"(<a\s+id=\"bang-([^\"]+)\">\s*</a>\s*\n###\s+Bảng\s+([0-9A-Za-zĐđ\.]+)[^\n]*\n\n)"
            r"(\*\(Đơn\s+vị\s+tính[^)]*\)\*\n\n)?"
            r"((?:\|[^\n]+\|\n)+)",
        )

        def _patch_md_table(m: re.Match[str]) -> str:
            hdr_block = m.group(1)
            t_num = m.group(3)
            existing_unit_md = m.group(4) or ""
            gfm_block = m.group(5)
            stem = _resolve_existing_table_stem(bundle_dir, t_num) or _build_table_slug(None, t_num)

            unit_md = existing_unit_md
            if not unit_md and stem in units_by_stem:
                unit_md = f"*({units_by_stem[stem]})*\n\n"
                res["units_restored"] += 1

            if stem in expanded_by_stem:
                grid = expanded_by_stem[stem]
                gfm_lns = [ln for ln in gfm_block.splitlines() if ln.strip()]
                old_sep = gfm_lns[1] if len(gfm_lns) >= 2 and "---" in gfm_lns[1] else ""
                sep_ln = (
                    old_sep
                    if old_sep and old_sep.strip("|").count("|") + 1 == len(grid[0])
                    else ("| " + " | ".join(":---" for _ in grid[0]) + " |")
                )
                new_gfm = (
                    "\n".join(
                        [
                            "| " + " | ".join(grid[0]) + " |",
                            sep_ln,
                            *("| " + " | ".join(r) + " |" for r in grid[1:]),
                        ]
                    )
                    + "\n"
                )
                gfm_block = new_gfm

            return f"{hdr_block}{unit_md}{gfm_block}"

        txt = tbl_sec_pat.sub(_patch_md_table, txt)
        if txt != orig:
            md_p.write_text(txt, encoding="utf-8")

    return res


def _extract_la_gloss_key(raw_text: str) -> str:
    """Normalize a cell/Markdown gloss to its canonical `là ...` lookup key."""
    collapsed = " ".join(raw_text.split())
    m = re.search(r"(là\s+[^\n|;]{4,80})", collapsed)
    return m.group(1).strip() if m else collapsed


def reocr_suspect_micro_formulas(
    bundle_dir: Path,
    doc: Any | None,
    docx_zf: zipfile.ZipFile | None,
    md_targets: list[Path],
) -> int:
    """Detect suspect/hallucinated formulas and repair micro-raster tables via overrides or 4x Vision."""
    if doc is None or docx_zf is None:
        return 0
    skip_vis = os.environ.get("AI_SKIP_VISION") == "1"

    md_texts = [p.read_text(encoding="utf-8") for p in md_targets]
    doc_vocab = extract_symbol_vocabulary_from_texts(md_texts)
    sorted_vocab = sorted(doc_vocab)

    # Check if any Markdown file has a suspect inline/legend formula (e.g. `Hình B.1` legend)
    suspect_glosses: set[str] = set()
    for text in md_texts:
        for m_in in re.finditer(r"\$([^$\n]+)\$\s*(là\s+[^\n|;]{4,80})", text):
            ltx, gloss = m_in.group(1), m_in.group(2).strip()
            if audit_formula_symbol_consistency(ltx, gloss, doc_vocab):
                suspect_glosses.add(" ".join(gloss.split()))

    if not suspect_glosses:
        return 0

    # Find cache dir at repo `.md/cache/formula_vision`
    cache_dir: Path | None = None
    for parent in bundle_dir.parents:
        if (parent / ".md").is_dir():
            cache_dir = parent / ".md" / "cache" / "formula_vision"
            break

    rels = doc.part.rels
    body = list(doc.element.body.iterchildren())
    override_path = bundle_dir / "formulas_override.yaml"
    ov_data: dict[str, Any] = (
        yaml.safe_load(override_path.read_text(encoding="utf-8")) or {}
        if override_path.is_file()
        else {}
    )
    repaired_gloss_to_latex: dict[str, list[tuple[str, str, str]]] = {}
    repaired_count = 0

    # Locate DOCX tables containing any suspect gloss and re-OCR ALL micro-image cells in that table!
    for idx, el in enumerate(body):
        if not el.tag.endswith("tbl"):
            continue
        tbl_plain = _el_plain_text(el)
        if not any(g in tbl_plain for g in suspect_glosses):
            continue

        # Find nearest caption (forward for Hình X.Y, backward for Bảng X.Y)
        caption_ctx = ""
        for off in (1, 2, -1, -2):
            if 0 <= idx + off < len(body) and body[idx + off].tag.endswith("p"):
                pt = _el_plain_text(body[idx + off])
                if re.match(r"^(?:Hình|Bảng)\s+[0-9A-Za-zĐđ]+", pt, re.IGNORECASE):
                    caption_ctx = pt
                    break

        for tc in el.xpath('.//*[local-name()="tc"]'):
            for p_el in tc.xpath('./*[local-name()="p"]'):
                rids = _el_rids(p_el)
                gloss_txt = _el_plain_text(p_el)
                if len(rids) != 1 or not gloss_txt:
                    continue
                rid = rids[0]
                if rid not in rels:
                    continue
                tgt = str(rels[rid].target_ref).lstrip("/")
                full_m = tgt if tgt.startswith("word/") else f"word/{tgt}"
                if full_m not in docx_zf.namelist():
                    continue
                img_bytes = docx_zf.read(full_m)
                sha_hex = hashlib.sha256(img_bytes).hexdigest()

                # Respect existing manual override in formulas_override.yaml if already present
                existing_ltx = ""
                if rid in ov_data and isinstance(ov_data[rid], dict):
                    existing_ltx = str(ov_data[rid].get("latex") or "").strip()
                if existing_ltx:
                    clean_ltx = normalize_latex_nfc(existing_ltx)
                elif skip_vis:
                    continue
                else:
                    katex_res = extract_latex_from_image(
                        img_bytes,
                        cache_dir=cache_dir,
                        skip_vision=False,
                        local_ctx=f"<FORMULA> {gloss_txt}",
                        caption_ctx=caption_ctx,
                        doc_symbols=sorted_vocab,
                    )
                    if not katex_res.startswith("$$"):
                        continue
                    clean_ltx = normalize_latex_nfc(katex_res)
                    ov_data[rid] = {
                        "formula_id": f"F_{bundle_dir.name.upper()}_{rid.upper()}",
                        "sha256": sha_hex,
                        "latex": clean_ltx,
                    }

                gloss_key = _extract_la_gloss_key(gloss_txt)
                repaired_gloss_to_latex.setdefault(gloss_key, []).append((rid, sha_hex, clean_ltx))

    if not repaired_gloss_to_latex:
        return 0

    # Apply repaired inline formulas matching exact `(order, gloss_txt)` onto Markdown files
    for md_p in md_targets:
        txt = md_p.read_text(encoding="utf-8")
        orig = txt
        gloss_cursors: dict[str, int] = {}

        def _replace_cell_math(m: re.Match[str], _cursors: dict[str, int] = gloss_cursors) -> str:
            nonlocal repaired_count
            old_ltx = m.group(1).strip()
            gloss = _extract_la_gloss_key(m.group(2))
            entries = repaired_gloss_to_latex.get(gloss)
            if not entries:
                return m.group(0)
            cur = _cursors.get(gloss, 0)
            if cur >= len(entries):
                return m.group(0)
            _cursors[gloss] = cur + 1
            _rid, _sha, new_ltx = entries[cur]
            if normalize_latex_nfc(old_ltx) != new_ltx:
                repaired_count += 1
            return f"${new_ltx}$ {m.group(2)}"

        txt = re.sub(r"\$([^$\n]+)\$\s+(là\s+[^\n|;]{4,80})", _replace_cell_math, txt)
        if txt != orig:
            md_p.write_text(txt, encoding="utf-8")

    if repaired_count > 0:
        from ccba_legal.converters.technical_formulas import _load_bundle_formula_overrides_cached

        override_path.write_text(
            yaml.dump(ov_data, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )
        _load_bundle_formula_overrides_cached.cache_clear()
    return repaired_count


def prune_synthetic_figure_tables(bundle_dir: Path, slugs: set[str]) -> int:
    """Remove unwrapped synthetic `bang_phu_luc_*` legend/subcap tables from `tables/`."""
    valid = {s for s in slugs if re.match(r"^bang_phu_luc_[a-z0-9_]+$", s)}
    tables_dir = bundle_dir / "tables"
    if not valid or not tables_dir.is_dir():
        return 0
    assert_safe_bundle_target(tables_dir, bundle_dir)
    removed = 0
    for sub, ext in (("csv", ".csv"), ("json", ".json")):
        for s in sorted(valid):
            fp = tables_dir / sub / f"{s}{ext}"
            assert_safe_bundle_target(fp, bundle_dir)
            if fp.is_file():
                fp.unlink()
                removed += 1
    cat_p = tables_dir / "tables_catalog.json"
    if cat_p.is_file():
        assert_safe_bundle_target(cat_p, bundle_dir)
        data = json.loads(cat_p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("tables"), list):
            kept = [t for t in data["tables"] if str(t.get("table_id") or "") not in valid]
            if not kept and not list((tables_dir / "csv").glob("*.csv")):
                shutil.rmtree(tables_dir)
                return removed
            if len(kept) != len(data["tables"]):
                data["tables"] = kept
                if "total_tables" in data:
                    data["total_tables"] = len(kept)
                cat_p.write_text(
                    json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
    rm_p = tables_dir / "README.md"
    if rm_p.is_file():
        assert_safe_bundle_target(rm_p, bundle_dir)
        raw_rm = rm_p.read_text(encoding="utf-8")
        kept_lns = [
            ln
            for ln in raw_rm.splitlines()
            if not any(f"/{s}.csv)" in ln or f"/{s}.json)" in ln for s in valid)
        ]
        new_rm = "\n".join(kept_lns) + ("\n" if raw_rm.endswith("\n") else "")
        if new_rm != raw_rm:
            rm_p.write_text(new_rm, encoding="utf-8")
    return removed
