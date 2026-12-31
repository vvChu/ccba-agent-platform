# Copyright (c) 2026 CCBA. All rights reserved.
"""Deterministic Visual Fidelity Re-Hydrator for Technical Standards (02_qcvn / 03_tcvn)."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from docx import Document

from ccba_legal.converters._standard_dom_rehydrator import (
    apply_figure_hard_fence_on_markdown,
    enrich_figures_catalog_and_get_rids,
    prune_synthetic_figure_tables,
    reocr_suspect_micro_formulas,
    restore_units_and_expand_stacked_tables,
)
from ccba_legal.converters._standard_figure_fence import (
    _clean_ghost_figure_tables_and_restore_eq_tags,
)
from ccba_legal.converters._table_cell_media_router import (
    rehydrate_table_cell_media_and_grids,
)
from ccba_legal.converters._table_grid_topology_v25 import (
    coalesce_markdown_duplicate_header_tables_v25,
    heal_poisoned_inline_symbols_from_docx,
)
from ccba_legal.converters._vbpl_openxml_helpers import (
    collect_stitched_figure_subcaps,
    extract_docx_equation_tags,
)
from ccba_legal.converters._vbpl_primary_body_rehydrator import (
    ensure_minimal_figures_catalog,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    can_safely_expand_stacked_table,
)
from ccba_legal.converters.technical_formulas import (
    GREEK_MAP,
    load_bundle_formula_overrides,
)
from ccba_legal.figure_extractor import (
    assert_safe_bundle_target,
    scan_and_prune_orphan_figures,
)

_INLINE_REFUSAL_RE = re.compile(
    r"\$(?:[^$\n]*(?:không\s+chứa\s+công\s+thức|hình\s+ảnh\s+bạn\s+cung\s+cấp|"
    r"không\s+có\s+công\s+thức\s+toán\s+học|xin\s+lỗi,\s+hình\s+ảnh|"
    r"no\s+equation\s+number\s+is\s+visible|final\s+construction|final\s+polish|"
    r"let's\s+look\s+at\s+the|need\s+to\s+decide\s+how\s+to\s+format|"
    r"chỉ\s+trả\s+về\s+duy\s+nhất)[^$\n]*)\$",
    re.IGNORECASE,
)
_DISPLAY_REFUSAL_BLOCK_RE = re.compile(
    r"^\$\$((?:(?!\$\$|\n[ \t]*\n|\n(?:#{1,6}\s|<a\s|<!--|\||>\s|"
    r"(?:Điều|ĐIỀU|Bảng|BẢNG|Hình|HÌNH|PHỤ\s+LỤC|CHƯƠNG)\s+[0-9A-Za-zĐđ]|"
    r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+|\([0-9]+\)\s+[A-ZÀ-ỸĐ]))[\s\S]){1,2400}?)\$\$\s*\n"
    r"(<!--\s*formula_id:\s*\"([^\"]+)\"\s*-->)?",
    re.MULTILINE,
)
_ORPHAN_DOTS_AFTER_DISPLAY_RE = re.compile(
    r"(\$\$([^\n$]+?)\$\$\s*\n(?:<!--\s*formula_id:\s*\"[^\"]+\"\s*-->\s*\n)?)\s*"
    r"(<a\s+id=\"([^\"]+)\"\s*>\s*</a>\s*\n)\$\$\\dots\s+\\qquad\s*\(([^)]+)\)\$\$\s*\n"
    r"(?:<!--\s*formula_id:\s*\"[^\"]+\"\s*-->\s*\n?)?",
)
_ORPHAN_DOTS_AFTER_INLINE_RE = re.compile(
    r"(^(?:##\s+|(?:&nbsp;|\s)*\\-\s+)?[^\n#|>*-][^\n]{1,180}(?:=|≤|≥|\\le|\\ge)[^\n]{0,120})\n{1,4}"
    r"(<a\s+id=\"([^\"]+)\"\s*>\s*</a>\s*\n)\$\$\\dots\s+\\qquad\s*\(([^)]+)\)\$\$\s*\n"
    r"(?:<!--\s*formula_id:\s*\"([^\"]+)\"\s*-->\s*\n?)?",
    re.MULTILINE,
)
_PLACEHOLDER_FORMULA_RE = re.compile(
    r"<!--\s*FORMULA_IMAGE_PLACEHOLDER:\s*([0-9a-fA-F]{6,64})\s*-->"
    r"(?:\s*(<a\s+id=\"([^\"]+)\"\s*>\s*</a>\s*\n)\$\$\\dots\s+\\qquad\s*\(([^)]+)\)\$\$\s*\n"
    r"(?:(<!--\s*formula_id:\s*\"[^\"]+\"\s*-->)\s*\n?)?)?",
)


def _extract_media_to_figures(
    docx_zf: zipfile.ZipFile | None,
    media_ref: str,
    images_dir: Path,
    rel_prefix: str,
    allowed_root: Path | None = None,
) -> str | None:
    """Extract `word/media/...` image into `figures/images/` (converting WMF/EMF to PNG)."""
    if docx_zf is None or not media_ref:
        return None
    clean_ref = media_ref.strip().lstrip("/")
    zip_key = clean_ref if clean_ref.startswith("word/") else f"word/{clean_ref}"
    if zip_key not in docx_zf.namelist():
        return None

    root_guard = allowed_root if allowed_root is not None else images_dir.parent.parent
    stem = Path(zip_key).stem
    ext = Path(zip_key).suffix.lower()
    allowed = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
    out_ext = ext if ext in allowed else ".png"
    out_name = f"diagram_{stem}{out_ext}"
    out_path = images_dir / out_name
    assert_safe_bundle_target(out_path, root_guard)
    images_dir.mkdir(parents=True, exist_ok=True)
    assert_safe_bundle_target(out_path, root_guard)
    if not out_path.exists():
        raw = docx_zf.read(zip_key)
        if ext in allowed:
            out_path.write_bytes(raw)
        else:
            try:
                from PIL import Image

                with Image.open(io.BytesIO(raw)) as im:
                    im.save(out_path, format="PNG")
            except Exception:
                return None
    return f"{rel_prefix}figures/images/{out_name}"


def _clean_inline_refusals(text: str) -> tuple[str, int]:
    """Strip residual Vision-LLM diagram refusal spam inside `$...$` spans cleanly."""
    count = 0

    def _rep(_m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return "—"

    return _INLINE_REFUSAL_RE.sub(_rep, text), count


def _expand_stacked_symbol_tables(text: str) -> str:
    """Expand 2-column stacked `<br>` symbol glossary rows satisfying 4-Key + non-callout guards."""
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("| ") and ln.endswith(" |") and "<br>" in ln and ln.count(" | ") == 1:
            inner = ln[2:-2]
            c0, c1 = inner.split(" | ", 1)
            p0 = [x.strip() for x in re.split(r"<br\s*/?>", c0) if x.strip()]
            p1 = [x.strip() for x in re.split(r"<br\s*/?>", c1) if x.strip()]
            next_is_sep = i + 1 < len(lines) and bool(
                re.match(r"^\|(?:\s*:?-{3,}:?\s*\|){2}\s*$", lines[i + 1].strip())
            )
            has_digit_dash_callout = any(re.match(r"^\d+\s*[-–—]", seg) for seg in (p0 + p1))
            c0_norm = re.sub(r"\$_\{([A-Za-z0-9,]+)\}\$", r"$\1$", c0)
            ok_4k, _exp, _keep = can_safely_expand_stacked_table(
                [[c0_norm, c1]], is_uncaptioned_glossary=True, dom_tr_checks=None
            )
            if len(p0) >= 3 and len(p0) == len(p1) and not has_digit_dash_callout and ok_4k:
                if next_is_sep:
                    out.append("| Ký hiệu | Ý nghĩa |")
                    out.append(lines[i + 1])
                    for k_s, v_s in zip(p0, p1, strict=True):
                        k_s = re.sub(r"\$_\{([A-Za-z0-9,]+)\}\$", r"$\1$", k_s)
                        out.append(f"| {k_s} | {v_s} |")
                    i += 2
                    continue
                for k_s, v_s in zip(p0, p1, strict=True):
                    k_s = re.sub(r"\$_\{([A-Za-z0-9,]+)\}\$", r"$\1$", k_s)
                    out.append(f"| {k_s} | {v_s} |")
                i += 1
                continue
        out.append(ln)
        i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _dedupe_consecutive_note_blockquotes(text: str) -> str:
    """Remove duplicated `> CHÚ THÍCH N:` blocks and dangling `**` on note headers."""
    text = re.sub(r"(\*\*CHÚ\s+THÍCH\s+\d+:\*\*)\s+\*\*\s+", r"\1 ", text)
    lines = text.splitlines()
    out: list[str] = []
    seen_in_block: set[str] = set()
    in_bq = False
    for ln in lines:
        s = ln.strip()
        if s.startswith(">"):
            in_bq = True
            norm = " ".join(s.split())
            if norm == "> _CHÚ THÍCH:_":
                continue
            if re.match(r"^>\s*(?:\*\*)?CHÚ\s+THÍCH\s+\d+:", norm, re.I):
                if norm in seen_in_block:
                    continue
                seen_in_block.add(norm)
            out.append(ln)
        else:
            if in_bq and s != "":
                in_bq = False
                seen_in_block.clear()
            out.append(ln)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _normalize_inline_math_candidate(raw_expr: str) -> str:
    """Convert mixed inline-Markdown equation line into clean KaTeX display math."""
    expr = re.sub(r"^(?:##\s+|(?:&nbsp;|\s)*\\-\s+)", "", raw_expr.strip())
    tail_note = ""
    m_tail = re.search(r"\s+(tại\s+áp\s+suất\s+.+)$", expr, flags=re.IGNORECASE)
    if m_tail:
        tail_note = rf" \quad \text{{{m_tail.group(1).strip()}}}"
        expr = expr[: m_tail.start()].strip()
    expr = expr.replace("$", "").replace("≤", r" \le ").replace("≥", r" \ge ")
    expr = expr.replace("·", r" \cdot ").replace("*", r" \cdot ")
    expr = re.sub(r"(?<=[A-Za-z0-9\}\)])\s+x\s+(?=[A-Za-z0-9\\\(])", r" \\times ", expr)
    expr = re.sub(r"(\d),(\d+)\s*x\s*([A-Za-z])", r"\1,\2 \\times \3", expr)
    for gk, gv in GREEK_MAP.items():
        if gk in expr:
            expr = expr.replace(gk, f"{gv} ")
    expr = re.sub(
        r"_\{([^}]*[^\x00-\x7F][^}]*)\}",
        lambda m: rf"_{{\text{{{m.group(1)}}}}}",
        expr,
    )
    expr = re.sub(r"\s+(kA|MPa|Pa|m)\s*$", r" \\text{ \1}", expr)
    return " ".join(expr.split()) + tail_note


def _merge_orphan_dots_equations(text: str) -> tuple[str, int]:
    """Merge orphan `$$\\dots \\qquad (X)$$` blocks onto their immediately preceding equation."""
    merged = 0

    def _rep_display(m: re.Match[str]) -> str:
        nonlocal merged
        expr = re.sub(r"[\ue000-\uf8ff]+", "", m.group(2)).strip()
        anchor_line = m.group(3)
        tag = m.group(5).strip()
        if f"({tag})" in expr:
            merged += 1
            return f"{anchor_line}$${expr}$$\n"
        expr_clean = re.sub(r"\\tag\{[^}]+\}", "", expr).strip()
        merged += 1
        fid_m = re.search(r"(<!--\s*formula_id:\s*\"[^\"]+\"\s*-->)", m.group(1))
        fid_line = f"{fid_m.group(1)}\n" if fid_m else ""
        return f"{anchor_line}$${expr_clean} \\qquad ({tag})$$\n{fid_line}"

    text = _ORPHAN_DOTS_AFTER_DISPLAY_RE.sub(_rep_display, text)

    def _rep_inline(m: re.Match[str]) -> str:
        nonlocal merged
        raw_line = m.group(1).strip()
        if raw_line.endswith(":"):
            return m.group(0)
        prose_probe = re.sub(
            r"\$[^$]*\$", " ", re.sub(r"\s+tại\s+áp\s+suất\s+.+$", "", raw_line, flags=re.I)
        )
        vn_words = re.findall(
            r"\b[A-Za-zÀ-ỹĐđ]*[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđĐ][A-Za-zÀ-ỹĐđ]*\b",
            prose_probe,
        )
        if len(vn_words) >= 4:
            return m.group(0)
        anchor_line = m.group(2)
        tag = m.group(4).strip()
        fid_val = (m.group(5) or "").strip()
        clean_expr = _normalize_inline_math_candidate(m.group(1))
        merged += 1
        fid_line = f'<!-- formula_id: "{fid_val}" -->\n' if fid_val else ""
        return f"{anchor_line}$${clean_expr} \\qquad ({tag})$$\n{fid_line}"

    text = _ORPHAN_DOTS_AFTER_INLINE_RE.sub(_rep_inline, text)
    return text, merged


_TRAPPED_FN_CELL_RE = re.compile(
    r"^(?:\*\*)?\s*(?:<sup\b[^>]*>\s*[1-9a-z\*†]+\)?\s*</sup>|"
    r"[1-9]\)\s+|(?:\([1-9a-z\*]+\))\s+|(?:các\s+)?ký\s+hiệu\s+trong\b)",
    re.IGNORECASE,
)


def _strip_outer_bold(s: str) -> str:
    """Remove synthetic category-banner `**...**` wrapper from a detached table footnote."""
    s = s.strip()
    if s.startswith("**") and s.endswith("**") and len(s) > 4:
        return s[2:-2].strip()
    return s


def _detach_trapped_table_footnotes_md(text: str) -> tuple[str, int]:
    """Detach trailing full-width superscript/legend footnote rows out of GFM Markdown tables."""
    lines = text.splitlines()
    out: list[str] = []
    detached_count = 0
    i = 0
    n = len(lines)
    while i < n:
        ln = lines[i]
        # Detect end of a GFM table block: current line is a pipe row and next line is NOT a pipe row
        is_pipe_row = ln.startswith("| ") and ln.endswith(" |") and ln.count("|") >= 3
        next_is_pipe = (i + 1 < n) and lines[i + 1].startswith("| ") and lines[i + 1].endswith(" |")
        if is_pipe_row and not next_is_pipe and out and out[-1].startswith("| "):
            # Walk back over any consecutive trailing footnote rows (usually 1)
            fn_rows: list[str] = []
            cur_idx = i
            while cur_idx >= 0:
                cand = lines[cur_idx] if cur_idx == i else (out[-1] if out else "")
                if not (cand.startswith("| ") and cand.endswith(" |")):
                    break
                cells = [c.strip() for c in cand[2:-2].split(" | ")]
                if len(cells) >= 2 and cells[0] and all(not c for c in cells[1:]):
                    if _TRAPPED_FN_CELL_RE.match(cells[0]):
                        fn_rows.insert(0, _strip_outer_bold(cells[0]))
                        if cur_idx != i:
                            out.pop()
                        cur_idx -= 1
                        continue
                break
            if fn_rows:
                detached_count += len(fn_rows)
                out.append("")
                for raw_fn in fn_rows:
                    parts = [p.strip() for p in re.split(r"<br\s*/?>", raw_fn) if p.strip()]
                    for p in parts:
                        out.append(p)
                        out.append("")
                if out and out[-1] == "":
                    out.pop()
                i += 1
                continue
        out.append(ln)
        i += 1
    return "\n".join(out) + ("\n" if text.endswith("\n") else ""), detached_count


def _fix_reversed_table_notes(text: str) -> str:
    """Pull displaced `CHÚ THÍCH 1` (or unnumbered Note 1) emitted after `CHÚ THÍCH 2..N` back to #1."""
    pat = re.compile(
        r"((?:^>[ \t]*(?:\*\*)?CHÚ\s+THÍCH\s+2:(?:\*\*)?[^\n]*\n)(?:^>[^\n]*\n)*)"
        r"(?:\s*\n((?:\*\*)?CHÚ\s+THÍCH(?:\s+1)?:(?:\*\*)?[^\n]*))?",
        re.IGNORECASE | re.MULTILINE,
    )

    def _swap(m: re.Match[str]) -> str:
        bq_lines = [ln.rstrip() for ln in m.group(1).splitlines()]
        trailing_n1 = (m.group(2) or "").strip()
        if not trailing_n1:
            # Check if last note inside blockquote is an unnumbered `> **CHÚ THÍCH:** ...`
            for idx in range(len(bq_lines) - 1, -1, -1):
                inner_cand = re.sub(r"^>[ \t]*", "", bq_lines[idx]).strip()
                if re.match(r"^(?:\*\*)?CHÚ\s+THÍCH:(?:\*\*)?\s+\S", inner_cand, re.IGNORECASE):
                    trailing_n1 = inner_cand
                    bq_lines = bq_lines[:idx]
                    break
        if not trailing_n1:
            return m.group(0)
        while bq_lines and bq_lines[-1].strip() == ">":
            bq_lines.pop()
        norm_bq: list[str] = []
        for ln in bq_lines:
            inner = re.sub(r"^>[ \t]*", "", ln)
            inner = re.sub(
                r"^(?:\*\*)?(CHÚ\s+THÍCH\s+\d+):(?:\*\*)?\s*",
                r"**\1:** ",
                inner,
                flags=re.IGNORECASE,
            )
            norm_bq.append(f"> {inner}" if inner else ">")
        n1 = re.sub(
            r"^(?:\*\*)?CHÚ\s+THÍCH(?:\s+1)?:(?:\*\*)?\s*",
            "**CHÚ THÍCH 1:** ",
            trailing_n1,
            flags=re.IGNORECASE,
        )
        suffix = "\n" if m.group(0).endswith("\n") and not m.group(2) else ""
        return f"> {n1}\n>\n" + "\n".join(norm_bq) + suffix

    return pat.sub(_swap, text)


def _detach_trapped_table_footnotes_csv_json(bundle_dir: Path) -> int:
    """Pop trailing single-column footnote rows out of `tables/csv/*.csv` and move to JSON `footnotes`."""
    fixed = 0
    csv_dir = bundle_dir / "tables" / "csv"
    json_dir = bundle_dir / "tables" / "json"
    if not csv_dir.is_dir():
        return 0
    for cp in sorted(csv_dir.glob("*.csv")):
        with open(cp, encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        if len(rows) < 2:
            continue
        popped: list[str] = []
        while len(rows) >= 2:
            last = rows[-1]
            if len(last) >= 2 and last[0].strip() and all(not c.strip() for c in last[1:]):
                if _TRAPPED_FN_CELL_RE.match(last[0].strip()):
                    popped.insert(0, _strip_outer_bold(last[0].strip()))
                    rows.pop()
                    continue
            break
        if not popped:
            continue
        fixed += len(popped)
        with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
            csv.writer(fh).writerows(rows)
        jp = json_dir / f"{cp.stem}.json"
        if jp.is_file():
            try:
                jdata = json.loads(jp.read_text(encoding="utf-8"))
                jrows = jdata.get("rows")
                if isinstance(jrows, list):
                    while jrows:
                        vals = [str(v).strip() for k, v in jrows[-1].items() if k != "_row_id"]
                        if (
                            len(vals) >= 2
                            and vals[0]
                            and all(not v for v in vals[1:])
                            and _TRAPPED_FN_CELL_RE.match(vals[0])
                        ):
                            jrows.pop()
                        else:
                            break
                fns = jdata.get("footnotes")
                if not isinstance(fns, list):
                    fns = []
                for p_fn in popped:
                    clean_fn = p_fn.replace("<br>", "\n")
                    if clean_fn not in fns:
                        fns.insert(0, clean_fn)
                jdata["footnotes"] = fns
                jp.write_text(
                    json.dumps(jdata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
            except (OSError, json.JSONDecodeError):
                pass
    return fixed


def rehydrate_standard_visual_fidelity(
    bundle_dir: Path,
    docx_path: Path | None = None,
) -> dict[str, int]:
    """Surgically repair visual fidelity defects in a Technical Standard OKF v2.5 bundle."""
    stats = {
        "readme_links_fixed": 0,
        "cards_fixed": 0,
        "overrides_applied": 0,
        "diagrams_extracted": 0,
        "orphan_dots_merged": 0,
        "inline_refusals_cleaned": 0,
        "footnotes_detached": 0,
        "figure_fences_fixed": 0,
        "units_restored": 0,
        "stacked_tables_expanded": 0,
        "micro_formulas_reocred": 0,
    }

    # 1. Repair tables/README.md relative links
    readme_p = bundle_dir / "tables" / "README.md"
    if readme_p.is_file():
        raw = readme_p.read_text(encoding="utf-8")
        fixed = raw.replace("](tables/csv/", "](csv/").replace("](tables/json/", "](json/")
        if fixed != raw:
            readme_p.write_text(fixed, encoding="utf-8")
            stats["readme_links_fixed"] = raw.count("](tables/")

    # 2. Repair figures/cards/*.md relative image paths
    cards_dir = bundle_dir / "figures" / "cards"
    if cards_dir.is_dir():
        for card_p in sorted(cards_dir.glob("*.md")):
            raw = card_p.read_text(encoding="utf-8")
            fixed = raw.replace("](figures/images/", "](../images/")
            if fixed != raw:
                card_p.write_text(fixed, encoding="utf-8")
                stats["cards_fixed"] += 1

    # 3. Load DOCX relationships & formula overrides
    overrides = load_bundle_formula_overrides(bundle_dir)
    overrides_by_fid: dict[str, str] = {}
    for _k, (fid, latex) in overrides.items():
        if fid and latex:
            overrides_by_fid[fid] = latex.strip().strip("$").strip()

    doc: Any | None = None
    rels: dict[str, Any] = {}
    docx_zf: zipfile.ZipFile | None = None
    if docx_path and docx_path.is_file():
        try:
            docx_zf = zipfile.ZipFile(docx_path, "r")
        except Exception:
            docx_zf = None
        try:
            doc = Document(str(docx_path))
            rels = dict(doc.part.rels)
        except Exception:
            doc = None

    per_fig_subcaps: dict[str, set[str]] = {}
    per_fig_docx_callouts: dict[str, dict[str, str]] = {}
    pruned_table_slugs: set[str] = set()
    fig_rids = enrich_figures_catalog_and_get_rids(
        bundle_dir,
        doc,
        docx_zf,
        per_fig_subcaps_out=per_fig_subcaps,
        per_fig_docx_callouts_out=per_fig_docx_callouts,
    )
    fig_media: set[str] = set()
    fig_cat_p = bundle_dir / "figures" / "figures_catalog.yaml"
    if fig_cat_p.is_file():
        import yaml as _yaml

        fc_obj = _yaml.safe_load(fig_cat_p.read_text(encoding="utf-8")) or {}
        for f_e in (fc_obj.get("figures") or []) if isinstance(fc_obj, dict) else []:
            if isinstance(f_e, dict):
                for sm in f_e.get("source_media") or []:
                    fig_media.add(str(sm).strip().lstrip("/"))
    fig_media_stems = {Path(sm).stem for sm in fig_media}
    docx_eq_tags = extract_docx_equation_tags(docx_zf)
    stitched_subcaps = collect_stitched_figure_subcaps(doc, docx_zf)

    images_dir = bundle_dir / "figures" / "images"
    md_targets = sorted(
        p
        for p in bundle_dir.rglob("*.md")
        if "sources" not in p.relative_to(bundle_dir).parts
        and "cards" not in p.relative_to(bundle_dir).parts
        and p.name not in ("index.md", "README.md")
    )

    try:
        stats["overrides_applied"] += heal_poisoned_inline_symbols_from_docx(
            bundle_dir, docx_path, md_targets
        )
        cell_stats = rehydrate_table_cell_media_and_grids(bundle_dir, doc, docx_zf, md_targets)
        stats["diagrams_extracted"] += cell_stats["cell_diagrams_injected"]
        stats["stacked_tables_expanded"] += cell_stats["tables_unfolded_2up"]
        from ccba_legal.converters._vbpl_openxml_helpers import (
            compose_multipanel_figure_from_docx_v25,
        )

        stats["diagrams_extracted"] += compose_multipanel_figure_from_docx_v25(
            bundle_dir, docx_path
        )

        for md_p in md_targets:
            rel_parts = md_p.relative_to(bundle_dir).parts
            rel_prefix = "../" * (len(rel_parts) - 1)
            text = md_p.read_text(encoding="utf-8")
            orig = text

            # 3A. Apply formulas_override.yaml, resolve FORMULA_IMAGE_PLACEHOLDER & extract diagram refusals
            def _fix_placeholder_block(m: re.Match[str], _rel_prefix: str = rel_prefix) -> str:
                sha_k = m.group(1)[:8].lower()
                anchor_line = m.group(2) or ""
                tag = (m.group(4) or "").strip()
                fid_comment = f"{m.group(5)}\n" if m.group(5) else ""
                hit = overrides.get(sha_k) or overrides.get(m.group(1).lower())
                if not hit:
                    return m.group(0)
                _fid, val = hit
                val_s = val.strip()
                if val_s.startswith("DIAGRAM:"):
                    rel_img = _extract_media_to_figures(
                        docx_zf, val_s.removeprefix("DIAGRAM:").strip(), images_dir, _rel_prefix
                    )
                    if rel_img:
                        stats["diagrams_extracted"] += 1
                        return f'<p align="center">\n\n![Sơ đồ kỹ thuật]({rel_img})\n\n</p>\n'
                    return m.group(0)
                if val_s.startswith("TEXT:"):
                    stats["overrides_applied"] += 1
                    return f"{val_s.removeprefix('TEXT:').strip()}\n"
                ltx = val_s.strip("$").strip()
                if tag and f"({tag})" not in ltx:
                    ltx = f"{ltx} \\qquad ({tag})"
                stats["overrides_applied"] += 1
                return f"{anchor_line}$${ltx}$$\n{fid_comment}"

            text = _PLACEHOLDER_FORMULA_RE.sub(_fix_placeholder_block, text)

            def _fix_display_block(m: re.Match[str], _rel_prefix: str = rel_prefix) -> str:
                inner = re.sub(r"[\ue000-\uf8ff]+", "", m.group(1)).strip()
                fid_comment = m.group(2) or ""
                fid = m.group(3) or ""
                low = inner.lower()
                is_cot_or_refusal = any(
                    kw in low
                    for kw in (
                        "không chứa công thức",
                        "hình ảnh bạn cung cấp",
                        "constructing the latex",
                        "final check",
                        "final construction",
                        "final latex",
                        "final string",
                        "write `",
                        "write the ",
                        "add the tag",
                        "add the label",
                        "end with `$$",
                    )
                )
                if re.search(r"\n[ \t]*\n", inner) and not is_cot_or_refusal:
                    return m.group(0)
                if fid and fid in overrides_by_fid:
                    ov_ltx = overrides_by_fid[fid]
                    m_old_tag = re.search(r"(?:\\tag\{([^}]+)\}|\\qquad\s*\(([^)]+)\))\s*$", inner)
                    if m_old_tag and r"\tag{" not in ov_ltx and r"\qquad" not in ov_ltx:
                        old_t = (m_old_tag.group(1) or m_old_tag.group(2) or "").strip()
                        if old_t:
                            ov_ltx = f"{ov_ltx} \\qquad ({old_t})"
                    stats["overrides_applied"] += 1
                    return f"$${ov_ltx}$$\n{fid_comment}"
                low = inner.lower()
                if "không chứa công thức" in low or "hình ảnh bạn cung cấp" in low:
                    m_rid = re.search(r"RID(\d+)$", fid)
                    if m_rid:
                        rid = f"rId{m_rid.group(1)}"
                        if rid in rels:
                            rel_img = _extract_media_to_figures(
                                docx_zf, str(rels[rid].target_ref), images_dir, _rel_prefix
                            )
                            if rel_img:
                                stats["diagrams_extracted"] += 1
                                return (
                                    f'<p align="center">\n\n![Sơ đồ kỹ thuật]({rel_img})\n\n</p>\n'
                                )
                if inner != m.group(1).strip():
                    return f"$${inner}$$\n{fid_comment}"
                return m.group(0)

            text = _DISPLAY_REFUSAL_BLOCK_RE.sub(_fix_display_block, text)

            def _fix_inline_rid_placeholder(m: re.Match[str], _rel_prefix: str = rel_prefix) -> str:
                rid = f"rId{m.group(1)}"
                if rid in rels:
                    rel_img = _extract_media_to_figures(
                        docx_zf, str(rels[rid].target_ref), images_dir, _rel_prefix
                    )
                    if rel_img:
                        stats["diagrams_extracted"] += 1
                        return f'<p align="center">\n\n![Sơ đồ kỹ thuật]({rel_img})\n\n</p>\n'
                return m.group(0)

            text = re.sub(
                r"\$\*\(Hình\s+vẽ\s+kỹ\s+thuật\s*[—–-]\s*xem\s+PDF\s+gốc\)\*\$\s*\n"
                r"<!--\s*formula_id:\s*\"[^\"]*_RID(\d+)\"\s*-->\s*\n?",
                _fix_inline_rid_placeholder,
                text,
            )

            # 3B. Extract raw <!-- DIAGRAM: word/media/... --> comments into real images
            def _fix_diagram_comment(m: re.Match[str], _rel_prefix: str = rel_prefix) -> str:
                raw_ref = m.group(1).strip().lstrip("/")
                zip_key = raw_ref if raw_ref.startswith("word/") else f"word/{raw_ref}"
                if zip_key in fig_media:
                    return ""
                rel_img = _extract_media_to_figures(docx_zf, raw_ref, images_dir, _rel_prefix)
                if rel_img:
                    stats["diagrams_extracted"] += 1
                    return f'<p align="center">\n\n![Sơ đồ kỹ thuật]({rel_img})\n\n</p>'
                return m.group(0)

            text = re.sub(r"<!--\s*DIAGRAM:\s*([^\s>]+)\s*-->", _fix_diagram_comment, text)

            # 3C. Merge orphan $$\dots \qquad (X)$$
            text, m_cnt = _merge_orphan_dots_equations(text)
            stats["orphan_dots_merged"] += m_cnt

            # 3D. Clean inline $...$ refusal spam & repair stale relative compartment links
            text, r_cnt = _clean_inline_refusals(text)
            stats["inline_refusals_cleaned"] += r_cnt
            if not (bundle_dir / "tables" / "README.md").is_file():
                text = re.sub(
                    r"^[ \t]*[-*][^\n]*\((?:\./)?tables/README\.md\)[^\n]*\n?", "", text, flags=re.M
                )
            if not (bundle_dir / "annexes" / "phu_luc_1.md").is_file():
                text = re.sub(
                    r"^[ \t]*(?:[-*][^\n]*|\|[^\n]*)\((?:\./)?annexes/phu_luc_1\.md(?:#[^)]+)?\)[^\n]*\n?",
                    "",
                    text,
                    flags=re.M,
                )
            md_parent = md_p.parent

            def _fix_rel_tbl_link(m: re.Match[str], _parent: Path = md_parent) -> str:
                return m.group(0) if (_parent / m.group(0)[2:-1]).exists() else "](../tables/)"

            text = re.sub(
                r"\]\(\.\./tables/phu_luc_[a-z0-9_]+/?\)",
                _fix_rel_tbl_link,
                text,
            )

            # 3E. Expand stacked `<br>` symbol glossary tables, coalesce dup headers, detach notes
            text = _expand_stacked_symbol_tables(text)
            text, _coal_cnt = coalesce_markdown_duplicate_header_tables_v25(text)
            text, fn_cnt = _detach_trapped_table_footnotes_md(text)
            stats["footnotes_detached"] += fn_cnt
            text = _dedupe_consecutive_note_blockquotes(text)
            text = _fix_reversed_table_notes(text)
            text, ff_cnt = apply_figure_hard_fence_on_markdown(
                text,
                fig_rids,
                fig_media_stems,
                per_fig_subcaps,
                per_fig_docx_callouts=per_fig_docx_callouts,
                pruned_table_slugs_out=pruned_table_slugs,
            )
            text, gf_cnt = _clean_ghost_figure_tables_and_restore_eq_tags(
                text, docx_eq_tags, stitched_subcaps
            )
            stats["figure_fences_fixed"] += ff_cnt + gf_cnt

            if text != orig:
                md_p.write_text(text, encoding="utf-8")

        if pruned_table_slugs:
            prune_synthetic_figure_tables(bundle_dir, pruned_table_slugs)

        # 3F. Restore swallowed "Đơn vị tính..." lines, expand 4-Key/1-to-K stacked tables & re-OCR micro-formulas
        stats["micro_formulas_reocred"] += reocr_suspect_micro_formulas(
            bundle_dir, doc, docx_zf, md_targets
        )
        dom_stats = restore_units_and_expand_stacked_tables(bundle_dir, doc, md_targets)
        stats["units_restored"] += dom_stats["units_restored"]
        stats["stacked_tables_expanded"] += dom_stats["stacked_tables_expanded"]

        # 4. Clean inline refusal spam & detach trapped footnote rows in tables/csv/*.csv and tables/json/*.json
        stats["footnotes_detached"] += _detach_trapped_table_footnotes_csv_json(bundle_dir)
        csv_dir = bundle_dir / "tables" / "csv"
        if csv_dir.is_dir():
            for cp in sorted(csv_dir.glob("*.csv")):
                raw = cp.read_text(encoding="utf-8-sig")
                cleaned, r_cnt = _clean_inline_refusals(raw)
                if r_cnt:
                    cp.write_text(cleaned, encoding="utf-8-sig")
                    stats["inline_refusals_cleaned"] += r_cnt

        json_dir = bundle_dir / "tables" / "json"
        if json_dir.is_dir():
            for jp in sorted(json_dir.glob("*.json")):
                raw = jp.read_text(encoding="utf-8")
                cleaned, r_cnt = _clean_inline_refusals(raw)
                if r_cnt:
                    jp.write_text(cleaned, encoding="utf-8")
                    stats["inline_refusals_cleaned"] += r_cnt
        scan_and_prune_orphan_figures(bundle_dir, prune=True)
    finally:
        if docx_zf is not None:
            docx_zf.close()

    ensure_minimal_figures_catalog(bundle_dir)
    if not (bundle_dir / "figures" / "figures_catalog.yaml").is_file():
        for md_p in md_targets:
            raw_t = md_p.read_text(encoding="utf-8")
            pruned = re.sub(
                r"^[ \t]*[-*][^\n]*\((?:\./)?figures/figures_catalog\.yaml\)[^\n]*\n?",
                "",
                raw_t,
                flags=re.M,
            )
            if pruned != raw_t:
                md_p.write_text(pruned, encoding="utf-8")
    return stats
