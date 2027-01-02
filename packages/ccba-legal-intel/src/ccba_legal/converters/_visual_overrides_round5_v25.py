"""Internal Round 5.2 helpers for verified image-formula, bar-lambda, subscript, and VBHN errata."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from ._table_schema_v25 import build_table_rows_dicts

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_FIG_IMG_TOKEN_RE = re.compile(r"\[Sơ\s+đồ:\s*(figures/images/([^\]]+\.(?:png|jpg|jpeg|svg)))\]")
_BAR_LAMBDA_SUB_RE = re.compile(r"(?<!\\bar\{)\\lambda\s*(_\{(?:uw|uf,1|ufc|uf|x|y)\})")
_TAU_BF_GLUE_RE = re.compile(r"(\\tau\s*=\s*\\frac\{V\}\{2t_w\s*h_w\})\s*b_\{f\}\$")
_SUB_BASE_RE = re.compile(r"^[A-Z]$")
_SUB_PART_RE = re.compile(r"^[A-ZĐ0-9,]{1,10}$")


def _sha256_bytes(data: bytes) -> str:
    """Return lowercase hexadecimal SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest().lower()


def _sha256_file(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def _persist_csv_and_json(
    cp: Path, jp: Path, headers: list[str], data_rows: list[list[str]]
) -> None:
    """Write updated CSV and sync rows/headers into its companion JSON file."""
    with cp.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(headers)
        w.writerows(data_rows)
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
            jp.write_text(json.dumps(j_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def apply_figure_image_formula_overrides(bundle_dir: Path, sha_to_latex: dict[str, str]) -> int:
    """Replace ``[Sơ đồ: figures/images/<name>]`` tokens whose disk SHA-256 matches verified receipts."""
    if not sha_to_latex:
        return 0
    tables_dir = bundle_dir / "tables"
    csv_dir, json_dir = tables_dir / "csv", tables_dir / "json"
    if not csv_dir.is_dir():
        return 0

    img_cache: dict[str, str | None] = {}

    def _lookup_latex(rel_img: str) -> str | None:
        if rel_img in img_cache:
            return img_cache[rel_img]
        img_p = bundle_dir / rel_img
        if not img_p.is_file():
            img_cache[rel_img] = None
            return None
        actual = _sha256_bytes(img_p.read_bytes())
        found = sha_to_latex.get(actual) or next(
            (ltx for k, ltx in sha_to_latex.items() if len(k) >= 12 and actual.startswith(k)),
            None,
        )
        img_cache[rel_img] = found
        return found

    changes = 0
    for cp in sorted(csv_dir.glob("*.csv")):
        with cp.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        if len(rows) < 2:
            continue
        dirty = False
        for r in rows:
            for ci, cell in enumerate(r):
                if "[Sơ đồ:" not in cell:
                    continue

                def _repl(m: re.Match[str]) -> str:
                    ltx = _lookup_latex(m.group(1))
                    return f"${ltx}$" if ltx else m.group(0)

                upd = _FIG_IMG_TOKEN_RE.sub(_repl, cell)
                if upd != cell:
                    r[ci] = upd
                    dirty = True
                    changes += 1
        if dirty:
            _persist_csv_and_json(cp, json_dir / f"{cp.stem}.json", rows[0], rows[1:])
    return changes


def _sync_catalog_entries(
    cat_p: Path, synced: dict[str, tuple[list[str], list[str] | None]]
) -> None:
    """Sync repaired headers and footnotes into ``tables_catalog.json``."""
    if not synced or not cat_p.is_file():
        return
    cat_obj = json.loads(cat_p.read_text(encoding="utf-8"))
    for te in cat_obj.get("tables") or []:
        st = str(te.get("file_stem") or te.get("table_id") or "")
        if st in synced:
            hdrs, fns = synced[st]
            if hdrs:
                te["headers"] = hdrs
            if fns is not None:
                te["footnotes"] = fns
    cat_p.write_text(json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def repair_bar_lambda_and_footnote_glues(bundle_dir: Path) -> int:
    """Restore missing ``\\bar{\\lambda}`` in ``bang_23``/``bang_24`` cells & headers and fix glued footnotes."""
    ov_p = bundle_dir / "formulas_override.yaml"
    if not ov_p.is_file() or r"\bar{\lambda}" not in ov_p.read_text(
        encoding="utf-8", errors="ignore"
    ):
        return 0
    tables_dir = bundle_dir / "tables"
    csv_dir, json_dir = tables_dir / "csv", tables_dir / "json"
    changes = 0
    synced: dict[str, tuple[list[str], list[str] | None]] = {}

    for stem in ("bang_23", "bang_24"):
        cp, jp = csv_dir / f"{stem}.csv", json_dir / f"{stem}.json"
        if cp.is_file():
            with cp.open(encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.reader(fh))
            if len(rows) >= 2:
                dirty = False
                for r in rows:
                    for ci, cell in enumerate(r):
                        upd = _BAR_LAMBDA_SUB_RE.sub(r"\\bar{\\lambda}\1", cell)
                        if upd != cell:
                            r[ci] = upd
                            dirty = True
                            changes += 1
                if dirty:
                    _persist_csv_and_json(cp, jp, rows[0], rows[1:])
                    synced[stem] = (rows[0], None)
        if jp.is_file():
            j_obj = json.loads(jp.read_text(encoding="utf-8"))
            if isinstance(j_obj, dict) and isinstance(j_obj.get("footnotes"), list):
                new_fns = [
                    _TAU_BF_GLUE_RE.sub(r"\1$); $b_{f}$", str(fn)) for fn in j_obj["footnotes"]
                ]
                if new_fns != j_obj["footnotes"]:
                    j_obj["footnotes"] = new_fns
                    jp.write_text(
                        json.dumps(j_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                    )
                    synced[stem] = (j_obj.get("headers") or [], new_fns)
                    changes += 1

    _sync_catalog_entries(tables_dir / "tables_catalog.json", synced)
    return changes


def _extract_docx_subscript_symbol_map(docx_path: Path) -> dict[str, str]:
    """Harvest unambiguous short uppercase subscript symbol pairs ``G`` + ``<sub>XD</sub>`` from DOCX."""
    sub_tokens: set[str] = set()
    non_sub_tokens: set[str] = set()
    plain_word_re = re.compile(r"\b[A-Z][A-ZĐ0-9,]{1,10}\b")
    with zipfile.ZipFile(docx_path, "r") as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    for tc in root.iter(f"{{{_W_NS}}}tc"):
        for p in tc.findall(f"{{{_W_NS}}}p"):
            runs: list[tuple[str, str]] = []
            for r in p.findall(f"{{{_W_NS}}}r"):
                txt = "".join(t.text or "" for t in r.iter(f"{{{_W_NS}}}t"))
                if not txt:
                    continue
                rpr = r.find(f"{{{_W_NS}}}rPr")
                va = rpr.find(f"{{{_W_NS}}}vertAlign") if rpr is not None else None
                kind = va.attrib.get(f"{{{_W_NS}}}val", "") if va is not None else ""
                if kind not in ("subscript", "superscript"):
                    kind = ""
                    non_sub_tokens.update(plain_word_re.findall(txt))
                if runs and runs[-1][1] == kind:
                    runs[-1] = (runs[-1][0] + txt, kind)
                else:
                    runs.append((txt, kind))
            for i in range(len(runs) - 1):
                base_raw, b_kind = runs[i]
                part_raw, p_kind = runs[i + 1]
                if not b_kind and p_kind in ("subscript", "superscript"):
                    base, part = base_raw.strip(), part_raw.strip()
                    if base and _SUB_BASE_RE.match(base[-1]) and _SUB_PART_RE.match(part):
                        plain = f"{base[-1]}{part}"
                        if len(plain) >= 2:
                            if p_kind == "subscript":
                                sub_tokens.add(plain)
                            else:
                                non_sub_tokens.add(plain)
    return {
        plain: f"{plain[0]}<sub>{plain[1:]}</sub>" for plain in sorted(sub_tokens - non_sub_tokens)
    }


def restore_docx_table_subscripts(bundle_dir: Path, docx_path: Path | None) -> int:
    """Restore dropped HTML ``<sub>`` formatting on technical symbols in CSV/JSON tables from DOCX."""
    if docx_path is None or not docx_path.is_file():
        return 0
    try:
        sym_map = _extract_docx_subscript_symbol_map(docx_path)
    except (OSError, zipfile.BadZipFile, ET.ParseError, KeyError):
        return 0
    if not sym_map:
        return 0

    tables_dir = bundle_dir / "tables"
    csv_dir, json_dir = tables_dir / "csv", tables_dir / "json"
    if not csv_dir.is_dir():
        return 0

    ordered_keys = sorted(sym_map.keys(), key=lambda k: (-len(k), k))
    pat = re.compile(
        r"(?<![A-Za-z0-9À-ỹĐđ_<>])("
        + "|".join(re.escape(k) for k in ordered_keys)
        + r")(?![A-Za-z0-9À-ỹĐđ_<>])"
    )
    changes = 0
    for cp in sorted(csv_dir.glob("*.csv")):
        with cp.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
        if len(rows) < 2:
            continue
        dirty = False
        for r in rows[1:]:
            for ci, cell in enumerate(r):
                if "<sub>" in cell or "<sup>" in cell or len(cell) > 160:
                    continue
                if "$" in cell:
                    parts = cell.split("$")
                    if len(parts) % 2 == 1:
                        for pi in range(0, len(parts), 2):
                            parts[pi] = pat.sub(lambda m: sym_map[m.group(1)], parts[pi])
                        upd = "$".join(parts)
                    else:
                        continue
                else:
                    upd = pat.sub(lambda m: sym_map[m.group(1)], cell)
                if upd != cell:
                    r[ci] = upd
                    dirty = True
                    changes += 1
        if dirty:
            _persist_csv_and_json(cp, json_dir / f"{cp.stem}.json", rows[0], rows[1:])
    return changes


def apply_footnote_errata_item(
    tables_dir: Path, tid: str, row_match: str, old_sub: str, new_sub: str
) -> int:
    """Apply one verified footnote errata override to table JSON and catalog."""
    jp = tables_dir / "json" / f"{tid}.json"
    if not jp.is_file():
        return 0
    j_obj = json.loads(jp.read_text(encoding="utf-8"))
    if not isinstance(j_obj, dict) or not isinstance(j_obj.get("footnotes"), list):
        return 0
    fn_changes = 0
    new_fns: list[str] = []
    for fn in j_obj["footnotes"]:
        s = str(fn)
        if row_match in s and old_sub in s:
            s = s.replace(old_sub, new_sub)
            fn_changes += 1
        new_fns.append(s)
    if fn_changes:
        j_obj["footnotes"] = new_fns
        jp.write_text(json.dumps(j_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _sync_catalog_entries(
            tables_dir / "tables_catalog.json",
            {tid: (j_obj.get("headers") or [], new_fns)},
        )
    return fn_changes


def apply_markdown_errata_overrides(bundle_dir: Path, cfg: dict[str, Any]) -> int:
    """Apply dual-SHA-256 verified VBHN/Markdown errata overrides from ``table_errata_overrides.yaml``."""
    md_items = cfg.get("markdown_overrides")
    if not isinstance(md_items, list) or not md_items:
        return 0
    amend_sha = str(cfg.get("amendment_pdf_sha256") or "").strip().lower()
    amend_rel = str(cfg.get("amendment_pdf_path") or "").strip()
    if amend_sha:
        if not amend_rel:
            return 0
        amend_p = bundle_dir / amend_rel
        if not amend_p.is_file() or _sha256_file(amend_p) != amend_sha:
            return 0

    changes = 0
    for item in md_items:
        if not isinstance(item, dict):
            continue
        rel_f = str(item.get("file") or "").strip()
        old_s = str(item.get("old_substring") or "")
        new_s = str(item.get("new_substring") or "")
        if not (rel_f and old_s and new_s):
            continue
        target = (bundle_dir / rel_f).resolve()
        try:
            target.relative_to(bundle_dir.resolve())
        except ValueError:
            continue
        if not target.is_file():
            continue
        raw = target.read_text(encoding="utf-8")
        if old_s in raw:
            target.write_text(raw.replace(old_s, new_s, 1), encoding="utf-8")
            changes += 1
    return changes
