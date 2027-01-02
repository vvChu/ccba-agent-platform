"""Round 5 OKF v2.5 systemic visual fidelity & verified override remediation helpers.

Provides three deterministic, idempotent, pipeline-first operations:
1. ``rehydrate_broken_grid_tables_from_docx_v25`` — repairs 2D tables whose legacy
   CSV/JSON contain empty header columns or duplicate header rows by re-extracting
   only those targeted tables from the canonical sanitized DOCX (with fail-closed
   regression guards and multi-note splitting).
2. ``apply_verified_formula_and_table_overrides_v25`` — applies SHA-256-verified
   formula image overrides from ``formulas_override.yaml`` (anchored by exact
   DOCX surrounding text context) and dual-SHA-256 PDF-vs-DOCX errata receipts
   from ``table_errata_overrides.yaml``.
3. ``normalize_markdown_inline_tables_and_headings_v25`` — removes truncated
   synthetic ``Bảng N -`` stub headings immediately following real annex table
   captions and flattens two-tier duplicate-parent GFM Markdown tables into
   canonical Em-dash headers.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import yaml

from ._table_headerless_guard_v25 import clean_table_footnotes_v25
from ._table_schema_v25 import build_table_rows_dicts
from ._visual_overrides_round5_v25 import (
    apply_figure_image_formula_overrides,
    apply_footnote_errata_item,
    apply_markdown_errata_overrides,
    repair_bar_lambda_and_footnote_glues,
    restore_docx_table_subscripts,
)
from .docx_sanitizer import DocxCanonicalSanitizer
from .table_extractor import classify_and_extract_tables

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_V_NS = "urn:schemas-microsoft-com:vml"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

_TRUNCATED_TBL_HEADING_RE = re.compile(
    r"^#{2,4}\s+(?:<a\s+[^>]+></a>)?\s*Bảng\s+\d+\s*[-–—]\s*$",
    re.IGNORECASE,
)
_FULL_TBL_CAPTION_RE = re.compile(
    r"^(?:\*\*)?(Bảng\s+([A-Z]\.\d+[a-z]?|\d+(?:\.\d+)?[a-z]?)\s*[-–—]\s+.+?)(?:\*\*)?$",
    re.IGNORECASE,
)
_GFM_SEP_RE = re.compile(r"^:?-{3,}:?$")
_NOTE_SPLIT_RE = re.compile(r"(?<=\S)\s+(?=CHÚ\s+THÍCH\s+\d+\s*:)", re.IGNORECASE)
_MANGLED_TOKEN_RE = re.compile(r"\[MTEF|OLE_ERROR", re.IGNORECASE)


def _norm_cell_text(val: str) -> str:
    """Normalize cell text for deterministic header/duplicate comparisons."""
    cleaned = str(val or "").replace("<br>", " ").replace("<br/>", " ")
    return re.sub(r"\s+", " ", cleaned).strip().lower()


def _split_concatenated_notes(footnotes: list[str]) -> list[str]:
    """Split concatenated ``CHÚ THÍCH 1: ... CHÚ THÍCH 2: ...`` strings into items."""
    out: list[str] = []
    for raw in footnotes:
        txt = " ".join(str(raw or "").split()).strip()
        if not txt:
            continue
        for part in _NOTE_SPLIT_RE.split(txt):
            piece = part.strip()
            if piece:
                out.append(piece)
    return clean_table_footnotes_v25(out)


def _is_duplicate_header_row(headers: list[str], first_row: list[str]) -> bool:
    """Return True when row 0 duplicates at least 65% of non-empty column headers."""
    if len(headers) < 2 or len(first_row) != len(headers):
        return False
    matches = sum(
        1
        for h, c in zip(headers, first_row, strict=True)
        if _norm_cell_text(h) and _norm_cell_text(h) == _norm_cell_text(c)
    )
    return (matches / len(headers)) >= 0.65


def _flatten_empty_parent_header_fallback(
    headers: list[str], data_rows: list[list[str]]
) -> tuple[list[str], list[list[str]]] | None:
    """Flatten ``[Parent, '', '']`` + subheader row 0 when DOCX match is unavailable."""
    if len(headers) < 2 or len(data_rows) < 2 or len(data_rows[0]) != len(headers):
        return None
    r0 = data_rows[0]
    filled_parents: list[str] = []
    last_p = ""
    for h in headers:
        hs = h.strip()
        if hs:
            last_p = hs
        filled_parents.append(last_p)
    if not all(filled_parents):
        return None
    new_headers: list[str] = []
    promoted = 0
    for idx, (orig_h, parent_h, sub_v) in enumerate(zip(headers, filled_parents, r0, strict=True)):
        sub_s = sub_v.strip()
        is_group = (not orig_h.strip()) or (idx + 1 < len(headers) and not headers[idx + 1].strip())
        if is_group:
            if not sub_s or len(sub_s) > 48:
                return None
            new_headers.append(f"{parent_h} — {sub_s}")
            promoted += 1
        else:
            if sub_s and _norm_cell_text(sub_s) != _norm_cell_text(orig_h):
                return None
            new_headers.append(orig_h.strip())
    if promoted < 2:
        return None
    return new_headers, data_rows[1:]


def _locate_primary_source_docx(bundle_dir: Path) -> Path | None:
    """Return the first non-temp DOCX inside ``bundle_dir/sources/`` deterministically."""
    src_dir = bundle_dir / "sources"
    if not src_dir.is_dir():
        return None
    for cand in sorted(src_dir.glob("*.docx")):
        if not cand.name.startswith("~$") and cand.is_file():
            return cand
    return None


def _locate_primary_source_pdf(bundle_dir: Path) -> Path | None:
    """Return the primary non-raw-scan PDF inside ``bundle_dir/sources/``."""
    src_dir = bundle_dir / "sources"
    if not src_dir.is_dir():
        return None
    slug_pdf = src_dir / f"{bundle_dir.name}.pdf"
    if slug_pdf.is_file():
        return slug_pdf
    for cand in sorted(src_dir.glob("*.pdf")):
        if not cand.name.endswith("_raw_scan.pdf") and cand.is_file():
            return cand
    return None


def _sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _extract_docx_tables_by_stem(docx_path: Path) -> dict[str, dict[str, Any]]:
    """Run ``DocxCanonicalSanitizer`` + ``classify_and_extract_tables`` once into temp dir."""
    san_stream = DocxCanonicalSanitizer().sanitize(docx_path)
    out: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="ccba_r5_tbl_") as tmp_s:
        tmp_dir = Path(tmp_s)
        extracted = classify_and_extract_tables(san_stream, tmp_dir) or []
        for entry in extracted:
            if not isinstance(entry, dict):
                continue
            stem = str(entry.get("file_stem") or entry.get("table_id") or "").strip()
            if not stem or stem in out:
                continue
            cp = tmp_dir / "tables" / "csv" / f"{stem}.csv"
            jp = tmp_dir / "tables" / "json" / f"{stem}.json"
            if not cp.is_file():
                continue
            with cp.open(encoding="utf-8-sig", newline="") as fh:
                rows = [r for r in csv.reader(fh) if any(c.strip() for c in r)]
            if len(rows) < 2:
                continue
            fns: list[str] = list(entry.get("footnotes") or [])
            if jp.is_file():
                try:
                    j_tmp = json.loads(jp.read_text(encoding="utf-8"))
                    if isinstance(j_tmp, dict) and isinstance(j_tmp.get("footnotes"), list):
                        fns = [str(x) for x in j_tmp["footnotes"]]
                except (OSError, json.JSONDecodeError):
                    pass
            out[stem] = {
                "headers": rows[0],
                "data_rows": rows[1:],
                "footnotes": _split_concatenated_notes(fns),
                "title": str(entry.get("title") or "").strip(),
            }
    return out


def _write_repaired_table_files(
    cp: Path,
    jp: Path,
    headers: list[str],
    data_rows: list[list[str]],
    footnotes: list[str] | None,
    *,
    docx_verified_footnotes: bool = False,
) -> tuple[str | None, list[str] | None]:
    """Persist repaired CSV & JSON table files while preserving rich title/metadata."""
    with cp.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(data_rows)
    synced_title: str | None = None
    synced_fns: list[str] | None = footnotes
    if jp.is_file():
        try:
            j_obj = json.loads(jp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            j_obj = None
        if isinstance(j_obj, dict):
            j_obj["headers"] = headers
            j_obj["rows"] = build_table_rows_dicts(headers, data_rows)
            j_obj["rows_count"] = len(j_obj["rows"])
            j_obj["columns_count"] = len(headers)
            if footnotes is not None:
                j_obj["footnotes"] = footnotes
                if docx_verified_footnotes:
                    j_obj["footnotes_source"] = "docx_verified"
            synced_title = j_obj.get("title") if isinstance(j_obj.get("title"), str) else None
            synced_fns = (
                j_obj.get("footnotes") if isinstance(j_obj.get("footnotes"), list) else None
            )
            jp.write_text(json.dumps(j_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return synced_title, synced_fns


def _sync_tables_catalog(
    cat_path: Path,
    updates: dict[str, tuple[list[str], int, list[str] | None]],
) -> None:
    """Update ``tables_catalog.json`` entries matching repaired stems deterministically."""
    if not updates or not cat_path.is_file():
        return
    try:
        cat_obj = json.loads(cat_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    entries = cat_obj.get("tables") if isinstance(cat_obj, dict) else None
    if not isinstance(entries, list):
        return
    dirty = False
    for te in entries:
        if not isinstance(te, dict):
            continue
        stem = str(te.get("file_stem") or te.get("table_id") or "")
        if stem not in updates:
            continue
        hdrs, r_cnt, fns = updates[stem]
        te["headers"] = hdrs
        te["columns_count"] = len(hdrs)
        te["rows_count"] = r_cnt
        if fns is not None:
            te["footnotes"] = fns
        dirty = True
    if dirty:
        cat_path.write_text(
            json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


def _can_use_docx_table_replacement(cur_rows: list[list[str]], ext_item: dict[str, Any]) -> bool:
    """Fail-closed guard ensuring DOCX re-extraction strictly improves table quality."""
    ext_h: list[str] = ext_item["headers"]
    ext_r: list[list[str]] = ext_item["data_rows"]
    if len(ext_h) < 2 or not all(str(h).strip() for h in ext_h):
        return False
    if not ext_r or len(ext_r) < max(1, int(len(cur_rows) * 0.6)):
        return False
    if _is_duplicate_header_row(ext_h, ext_r[0]):
        return False
    for row in ext_r:
        if any(_MANGLED_TOKEN_RE.search(str(c)) for c in row):
            return False
    return True


def _scan_broken_grid_tables(
    csv_dir: Path,
) -> list[tuple[Path, list[str], list[list[str]], bool, bool]]:
    """Collect CSV tables exhibiting empty header columns or duplicate header row 0."""
    broken: list[tuple[Path, list[str], list[list[str]], bool, bool]] = []
    for cp in sorted(csv_dir.glob("*.csv")):
        try:
            with cp.open(encoding="utf-8-sig", newline="") as fh:
                rows = [r for r in csv.reader(fh) if any(c.strip() for c in r)]
        except OSError:
            continue
        if len(rows) < 2:
            continue
        hdrs, d_rows = rows[0], rows[1:]
        has_empty_h = any(not str(h).strip() for h in hdrs)
        has_dup_r0 = _is_duplicate_header_row(hdrs, d_rows[0])
        if has_empty_h or has_dup_r0:
            broken.append((cp, hdrs, d_rows, has_empty_h, has_dup_r0))
    return broken


def _repair_one_broken_table(
    cp: Path,
    json_dir: Path,
    hdrs: list[str],
    d_rows: list[list[str]],
    has_empty_h: bool,
    has_dup_r0: bool,
    docx_tables: dict[str, dict[str, Any]],
) -> tuple[list[str], int, list[str] | None] | None:
    """Repair a single broken CSV/JSON table via DOCX match or deterministic fallback."""
    stem, jp = cp.stem, json_dir / f"{cp.stem}.json"
    ext = docx_tables.get(stem)
    if ext is not None and _can_use_docx_table_replacement(d_rows, ext):
        _, synced_fns = _write_repaired_table_files(
            cp,
            jp,
            ext["headers"],
            ext["data_rows"],
            ext["footnotes"] or None,
            docx_verified_footnotes=bool(ext["footnotes"]),
        )
        return ext["headers"], len(ext["data_rows"]), synced_fns
    if has_dup_r0 and len(d_rows) >= 2:
        _, synced_fns = _write_repaired_table_files(cp, jp, hdrs, d_rows[1:], None)
        return hdrs, len(d_rows) - 1, synced_fns
    if has_empty_h and (fb := _flatten_empty_parent_header_fallback(hdrs, d_rows)) is not None:
        fb_h, fb_r = fb
        _, synced_fns = _write_repaired_table_files(cp, jp, fb_h, fb_r, None)
        return fb_h, len(fb_r), synced_fns
    return None


def rehydrate_broken_grid_tables_from_docx_v25(bundle_dir: Path) -> int:
    """Rehydrate legacy CSV/JSON tables with empty headers or duplicate header rows from DOCX.

    Args:
        bundle_dir: Target OKF v2.5 bundle directory.

    Returns:
        Number of tables repaired.
    """
    tables_dir = Path(bundle_dir) / "tables"
    csv_dir, json_dir = tables_dir / "csv", tables_dir / "json"
    if not csv_dir.is_dir():
        return 0
    broken = _scan_broken_grid_tables(csv_dir)
    if not broken:
        return 0

    docx_path = _locate_primary_source_docx(Path(bundle_dir))
    docx_tables: dict[str, dict[str, Any]] = {}
    if docx_path is not None:
        try:
            docx_tables = _extract_docx_tables_by_stem(docx_path)
        except Exception:
            docx_tables = {}

    updates: dict[str, tuple[list[str], int, list[str] | None]] = {}
    for cp, hdrs, d_rows, has_empty_h, has_dup_r0 in broken:
        res = _repair_one_broken_table(
            cp, json_dir, hdrs, d_rows, has_empty_h, has_dup_r0, docx_tables
        )
        if res is not None:
            updates[cp.stem] = res

    _sync_tables_catalog(tables_dir / "tables_catalog.json", updates)
    return len(updates)


def _confirm_verified_rids(
    zf: zipfile.ZipFile, verified_rids: dict[str, tuple[str, str]]
) -> dict[str, str]:
    """Return ``{rid: latex}`` for image relationships whose archive bytes match SHA-256."""
    rels_xml = ET.fromstring(zf.read("word/_rels/document.xml.rels"))
    rid_to_target: dict[str, str] = {}
    for rel in rels_xml:
        rid, tgt = rel.attrib.get("Id", ""), rel.attrib.get("Target", "")
        if rid and tgt:
            rid_to_target[rid] = f"word/{tgt.lstrip('/')}" if not tgt.startswith("word/") else tgt
    names = set(zf.namelist())
    confirmed: dict[str, str] = {}
    for rid, (exp_sha, latex) in sorted(verified_rids.items()):
        zip_key = rid_to_target.get(rid)
        if zip_key and zip_key in names:
            if hashlib.sha256(zf.read(zip_key)).hexdigest().lower() == exp_sha.lower():
                confirmed[rid] = latex
    return confirmed


def _extract_rid_contexts_from_docx(
    docx_path: Path, verified_rids: dict[str, tuple[str, str]]
) -> list[tuple[str, str, str]]:
    """Extract ``(prefix, suffix, target_latex)`` anchors for SHA-256-verified image rIds."""
    anchors: list[tuple[str, str, str]] = []
    with zipfile.ZipFile(docx_path, "r") as zf:
        confirmed_rids = _confirm_verified_rids(zf, verified_rids)
        if not confirmed_rids:
            return []
        doc_xml = ET.fromstring(zf.read("word/document.xml"))
        for p_el in doc_xml.iter(f"{{{_W_NS}}}p"):
            chunks: list[tuple[str, str]] = []
            for run in p_el.findall(f"{{{_W_NS}}}r"):
                r_txt = "".join(t.text or "" for t in run.iter(f"{{{_W_NS}}}t"))
                if r_txt:
                    chunks.append(("txt", r_txt))
                for img in run.iter(f"{{{_V_NS}}}imagedata"):
                    if (irid := img.attrib.get(f"{{{_R_NS}}}id", "")) in confirmed_rids:
                        chunks.append(("rid", irid))
                for blip in run.iter(f"{{{_A_NS}}}blip"):
                    if (irid := blip.attrib.get(f"{{{_R_NS}}}embed", "")) in confirmed_rids:
                        chunks.append(("rid", irid))
            for idx, (kind, val) in enumerate(chunks):
                if kind != "rid":
                    continue
                pre = " ".join("".join(v for k, v in chunks[:idx] if k == "txt").split())
                post = " ".join("".join(v for k, v in chunks[idx + 1 :] if k == "txt").split())
                if ":" in pre:
                    after_colon = pre.rsplit(":", 1)[-1].strip()
                    if len(after_colon) >= 12:
                        pre = after_colon
                pre_anchor = " ".join(pre.split()[-6:])[-36:].strip()
                post_anchor = " ".join(post.split()[:6])[:36].strip()
                if len(pre_anchor) >= 12 and len(post_anchor) >= 12:
                    anchors.append((pre_anchor, post_anchor, confirmed_rids[val]))
    return anchors


def _sub_in_table_json_and_catalog(
    tables_dir: Path,
    sub_fn: Any,
) -> int:
    """Apply context substitution function to ``tables/json/*.json`` and ``tables_catalog.json``."""
    changes = 0
    json_dir = tables_dir / "json"
    for jp in sorted(json_dir.glob("*.json")) if json_dir.is_dir() else []:
        raw_j = json.loads(jp.read_text(encoding="utf-8"))
        if not isinstance(raw_j, dict) or not isinstance(raw_j.get("footnotes"), list):
            continue
        j_dirty = False
        new_vals: list[str] = []
        for item in raw_j["footnotes"]:
            upd, n = sub_fn(str(item))
            if n:
                j_dirty = True
                changes += n
            new_vals.append(upd)
        if j_dirty:
            raw_j["footnotes"] = new_vals
            jp.write_text(json.dumps(raw_j, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cat_p = tables_dir / "tables_catalog.json"
    if cat_p.is_file():
        cat_obj = json.loads(cat_p.read_text(encoding="utf-8"))
        entries = cat_obj.get("tables") if isinstance(cat_obj, dict) else None
        if isinstance(entries, list):
            c_dirty = False
            for te in entries:
                if isinstance(te, dict) and isinstance(te.get("footnotes"), list):
                    new_fns = []
                    for item in te["footnotes"]:
                        upd, n = sub_fn(str(item))
                        if n:
                            c_dirty = True
                            changes += n
                        new_fns.append(upd)
                    te["footnotes"] = new_fns
            if c_dirty:
                cat_p.write_text(
                    json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
    return changes


def _apply_context_formula_anchors(bundle_dir: Path, anchors: list[tuple[str, str, str]]) -> int:
    """Replace inline ``$...$`` tokens sandwiched between verified DOCX prefix/suffix anchors."""
    if not anchors:
        return 0
    compiled: list[tuple[re.Pattern[str], str]] = []
    for pre, post, latex in anchors:
        pre_rx = r"\s+".join(re.escape(w) for w in pre.split())
        post_rx = r"\s+".join(re.escape(w) for w in post.split())
        compiled.append((re.compile(rf"({pre_rx}\s*)\$[^$\n]+\$(\s*{post_rx})"), latex))

    def _sub_text(text: str) -> tuple[str, int]:
        total, cur = 0, text
        for pat, ltx in compiled:
            repl_str = f"${ltx}$"

            def _repl(m: re.Match[str], r: str = repl_str) -> str:
                return f"{m.group(1)}{r}{m.group(2)}"

            cur, n = pat.subn(_repl, cur)
            total += n
        return cur, total

    changes = 0
    for md_p in sorted(bundle_dir.rglob("*.md")):
        if "sources" in md_p.relative_to(bundle_dir).parts:
            continue
        raw = md_p.read_text(encoding="utf-8", errors="ignore")
        new_t, n = _sub_text(raw)
        if n and new_t != raw:
            md_p.write_text(new_t, encoding="utf-8")
            changes += n
    changes += _sub_in_table_json_and_catalog(bundle_dir / "tables", _sub_text)
    return changes


def _apply_single_errata_item(tables_dir: Path, item: dict[str, Any]) -> int:
    """Apply one verified cell errata override to its CSV and JSON files."""
    tid = str(item.get("table_id") or "").strip()
    row_match = str(item.get("row_match") or "").strip()
    old_sub = str(item.get("old_substring") or "")
    new_sub = str(item.get("new_substring") or "")
    col_idx = item.get("col_index")
    if not (tid and row_match and new_sub):
        return 0
    cp, jp = tables_dir / "csv" / f"{tid}.csv", tables_dir / "json" / f"{tid}.json"
    if col_idx == "footnotes":
        return (
            apply_footnote_errata_item(tables_dir, tid, row_match, old_sub, new_sub)
            if old_sub
            else 0
        )
    if not cp.is_file():
        return 0
    with cp.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    if len(rows) < 2:
        return 0
    changes = 0
    for r in rows[1:]:
        if not any(row_match in str(cell) for cell in r):
            continue
        cols = (
            [int(col_idx)]
            if isinstance(col_idx, int) and 0 <= col_idx < len(r)
            else list(range(len(r)))
        )
        for ci in cols:
            if old_sub == "":
                if not r[ci].strip():
                    r[ci] = new_sub
                    changes += 1
            elif old_sub in r[ci]:
                r[ci] = r[ci].replace(old_sub, new_sub)
                changes += 1
    if changes:
        _write_repaired_table_files(cp, jp, rows[0], rows[1:], None)
    return changes


def _apply_table_errata_overrides(bundle_dir: Path) -> int:
    """Apply dual-SHA-256 verified PDF-vs-DOCX table cell errata from ``table_errata_overrides.yaml``."""
    errata_path = bundle_dir / "table_errata_overrides.yaml"
    if not errata_path.is_file():
        return 0
    try:
        cfg = yaml.safe_load(errata_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return 0
    if not isinstance(cfg, dict):
        return 0
    exp_pdf_sha = str(cfg.get("source_pdf_sha256") or "").strip().lower()
    exp_docx_sha = str(cfg.get("source_docx_sha256") or "").strip().lower()
    overrides = cfg.get("overrides")
    if not (exp_pdf_sha and exp_docx_sha and isinstance(overrides, list)):
        return 0
    pdf_p, docx_p = _locate_primary_source_pdf(bundle_dir), _locate_primary_source_docx(bundle_dir)
    if pdf_p is None or docx_p is None:
        return 0
    if _sha256_file(pdf_p) != exp_pdf_sha or _sha256_file(docx_p) != exp_docx_sha:
        return 0
    tables_dir = bundle_dir / "tables"
    changes = sum(
        _apply_single_errata_item(tables_dir, it) for it in overrides if isinstance(it, dict)
    )
    changes += apply_markdown_errata_overrides(bundle_dir, cfg)
    return changes


def apply_verified_formula_and_table_overrides_v25(bundle_dir: Path) -> int:
    """Apply SHA-256-verified formula context overrides and PDF-vs-DOCX table errata receipts.

    Args:
        bundle_dir: Target OKF v2.5 bundle directory.

    Returns:
        Total number of verified replacements applied.
    """
    bdir = Path(bundle_dir)
    total = 0

    ov_path = bdir / "formulas_override.yaml"
    docx_path = _locate_primary_source_docx(bdir)
    if ov_path.is_file() and docx_path is not None:
        try:
            raw_ov = yaml.safe_load(ov_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            raw_ov = None
        if isinstance(raw_ov, dict):
            verified_rids: dict[str, tuple[str, str]] = {}
            sha_to_latex: dict[str, str] = {}
            for k, v in raw_ov.items():
                if not isinstance(v, dict):
                    continue
                sha = str(v.get("sha256") or "").strip().lower()
                ltx = str(v.get("latex") or "").strip()
                if len(sha) >= 12 and ltx:
                    sha_to_latex[sha] = ltx
                    if isinstance(k, str) and k.startswith("rId") and len(sha) == 64:
                        verified_rids[k] = (sha, ltx)
            if verified_rids:
                try:
                    anchors = _extract_rid_contexts_from_docx(docx_path, verified_rids)
                    total += _apply_context_formula_anchors(bdir, anchors)
                except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError):
                    pass
            if sha_to_latex:
                total += apply_figure_image_formula_overrides(bdir, sha_to_latex)

    total += repair_bar_lambda_and_footnote_glues(bdir)
    total += restore_docx_table_subscripts(bdir, docx_path)
    total += _apply_table_errata_overrides(bdir)
    return total


def _make_table_anchor_slug(table_code: str) -> str:
    """Build deterministic ASCII anchor slug from Vietnamese table code (e.g. ``E.4a`` -> ``bang-e-4a``)."""
    slug = re.sub(r"[^a-z0-9]+", "-", table_code.strip().lower()).strip("-")
    return f"bang-{slug}"


def _strip_truncated_stub_headings(lines: list[str]) -> tuple[list[str], int]:
    """Promote real caption above truncated ``### <a></a>Bảng N -`` stub and drop the stub."""
    out = list(lines)
    removed = 0
    idx = 0
    while idx < len(out):
        if _TRUNCATED_TBL_HEADING_RE.match(out[idx].strip()):
            prev_i = idx - 1
            while prev_i >= 0 and not out[prev_i].strip():
                prev_i -= 1
            if prev_i >= 0:
                m_cap = _FULL_TBL_CAPTION_RE.match(out[prev_i].strip())
                if m_cap:
                    cap_txt = m_cap.group(1).strip()
                    slug = _make_table_anchor_slug(m_cap.group(2))
                    out[prev_i] = f'### <a id="{slug}" name="{slug}"></a>{cap_txt}'
                    del out[idx]
                    while idx < len(out) and prev_i + 1 < idx and not out[idx - 1].strip():
                        del out[idx - 1]
                        idx -= 1
                    removed += 1
                    continue
        idx += 1
    return out, removed


def _flatten_two_tier_gfm_table(
    hdrs: list[str], data_rows: list[list[str]]
) -> tuple[list[str], list[list[str]]] | None:
    """Flatten a 2-tier GFM table whose row 0 holds subheaders under repeated parent headers."""
    if len(hdrs) < 3 or len(data_rows) < 2:
        return None
    r0 = data_rows[0]
    if len(r0) != len(hdrs):
        return None

    in_repeat_group = [False] * len(hdrs)
    i = 0
    while i < len(hdrs):
        j = i + 1
        while j < len(hdrs) and hdrs[j] and hdrs[j] == hdrs[i]:
            j += 1
        if j - i >= 2:
            for k in range(i, j):
                in_repeat_group[k] = True
        i = j
    if not any(in_repeat_group):
        return None

    new_hdrs: list[str] = []
    for idx, (h, sub) in enumerate(zip(hdrs, r0, strict=True)):
        if in_repeat_group[idx]:
            if not sub or len(sub) > 48 or _norm_cell_text(sub) == _norm_cell_text(h):
                return None
            new_hdrs.append(f"{h} — {sub}")
        else:
            if sub and _norm_cell_text(sub) != _norm_cell_text(h):
                return None
            new_hdrs.append(h)

    return new_hdrs, data_rows[1:]


def _flatten_markdown_two_tier_tables(lines: list[str]) -> tuple[list[str], int]:
    """Scan GFM pipe tables in ``lines`` and flatten eligible two-tier parent/child headers."""
    out: list[str] = []
    flattened = 0
    i = 0
    while i < len(lines):
        ln = lines[i]
        if (
            ln.startswith("| ")
            and ln.endswith(" |")
            and i + 1 < len(lines)
            and lines[i + 1].startswith("| ")
        ):
            seps = [c.strip() for c in lines[i + 1][2:-2].split(" | ")]
            if len(seps) >= 3 and all(_GFM_SEP_RE.match(c) for c in seps):
                hdrs = [c.strip() for c in ln[2:-2].split(" | ")]
                j = i + 2
                data_rows: list[list[str]] = []
                ok = len(hdrs) == len(seps)
                while j < len(lines) and lines[j].startswith("| ") and lines[j].endswith(" |"):
                    rc = [c.strip() for c in lines[j][2:-2].split(" | ")]
                    ok = ok and (len(rc) == len(hdrs))
                    data_rows.append(rc)
                    j += 1
                if ok and data_rows:
                    res = _flatten_two_tier_gfm_table(hdrs, data_rows)
                    if res is not None:
                        new_h, new_d = res
                        out.append("| " + " | ".join(new_h) + " |")
                        out.append("| " + " | ".join(["---"] * len(new_h)) + " |")
                        out.extend("| " + " | ".join(r) + " |" for r in new_d)
                        flattened += 1
                        i = j
                        continue
        out.append(ln)
        i += 1
    return out, flattened


def normalize_markdown_inline_tables_and_headings_v25(bundle_dir: Path) -> int:
    """Normalize truncated ``Bảng N -`` stub headings and 2-tier GFM tables across bundle Markdown.

    Args:
        bundle_dir: Target OKF v2.5 bundle directory.

    Returns:
        Total number of heading and inline-table normalizations applied.
    """
    bdir = Path(bundle_dir)
    skip_dirs = {"sources", "templates", "figures"}
    skip_names = {"index.md", "README.md", "bang_so_sanh_thay_doi.md"}
    total = 0
    for md_p in sorted(bdir.rglob("*.md")):
        rel = md_p.relative_to(bdir)
        if any(part in skip_dirs for part in rel.parts) or md_p.name in skip_names:
            continue
        raw = md_p.read_text(encoding="utf-8", errors="ignore")
        lines = raw.splitlines()
        lines, h_cnt = _strip_truncated_stub_headings(lines)
        lines, t_cnt = _flatten_markdown_two_tier_tables(lines)
        if h_cnt or t_cnt:
            new_raw = "\n".join(lines) + ("\n" if raw.endswith("\n") else "")
            if new_raw != raw:
                md_p.write_text(new_raw, encoding="utf-8")
                total += h_cnt + t_cnt
    return total
