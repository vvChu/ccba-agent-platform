# Copyright (c) 2026 CCBA. All rights reserved.
"""2D Header-Aware Table-Cell Media Router & Single Canonical Grid Rehydrator (OKF v2.5 Wave 2)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

from ccba_legal.converters._vision_tiny_preprocessor import (
    _DIAGRAM_HEADER_RE,
    _FOOTNOTE_ROW_PREFIX_RE,
    _FORMULA_COL_RE,
    _PLACEHOLDER_OR_COT_CELL_RE,
    can_safely_expand_stacked_table,
    classify_table_cell_media,
    format_gfm_grid_for_md,
    is_footnote_leadin_row,
    markdown_cell_to_csv_cell,
    normalize_latex_nfc,
    unfold_two_up_parallel_table,
    unique_json_headers,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    parse_caption_table_num as _parse_caption_table_num,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    table_slug_from_caption as _table_slug_from_caption,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    xml_plain_text as _xml_plain_text,
)
from ccba_legal.converters._vision_tiny_preprocessor import (
    xml_rids as _xml_rids,
)
from ccba_legal.converters.technical_formulas import load_bundle_formula_overrides
from ccba_legal.figure_extractor import scan_and_prune_orphan_figures

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _is_clean_latex_snippet(txt: str) -> bool:
    s = txt.strip()
    return bool(
        s and "`" not in s and "<!--" not in s and not _PLACEHOLDER_OR_COT_CELL_RE.search(s)
    )


def _save_media_bytes_as_png(
    raw_bytes: bytes, ext: str, dst_png: Path, allowed_root: Path | None = None
) -> bool:
    """Write raster or WMF/EMF bytes deterministically to `dst_png` with symlink containment."""
    root_guard = allowed_root if allowed_root is not None else dst_png.parent.parent
    for anc in (dst_png, dst_png.parent, dst_png.parent.parent, root_guard):
        if anc.is_symlink():
            raise ValueError(f"Refusing symlink path: {anc}")
    if not dst_png.resolve().is_relative_to(root_guard.resolve()):
        raise ValueError(f"Refusing path outside allowed root: {dst_png}")
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    if dst_png.is_symlink() or dst_png.parent.is_symlink():
        raise ValueError(f"Refusing symlink target: {dst_png}")
    if dst_png.is_file() and dst_png.stat().st_size > 0:
        return True
    low_ext = ext.lower().lstrip(".")
    if low_ext not in ("wmf", "emf"):
        try:
            with Image.open(io.BytesIO(raw_bytes)) as im:
                if im.mode in ("RGBA", "LA", "P"):
                    rgba = im.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[-1])
                    bg.save(dst_png, format="PNG", optimize=True)
                else:
                    im.convert("RGB").save(dst_png, format="PNG", optimize=True)
            return True
        except Exception:
            pass
    with tempfile.TemporaryDirectory() as tmpd:
        src_f = Path(tmpd) / f"cell.{low_ext or 'wmf'}"
        src_f.write_bytes(raw_bytes)
        u_opt = f"-env:UserInstallation={(Path(tmpd) / 'lo').resolve().as_uri()}"
        cmd = [
            "libreoffice",
            u_opt,
            "--headless",
            "--convert-to",
            "png",
            "--outdir",
            tmpd,
            str(src_f),
        ]
        proc: subprocess.Popen[bytes] | None = None
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
            )
            proc.wait(timeout=25)
            out_f = Path(tmpd) / "cell.png"
            if out_f.is_file() and out_f.stat().st_size > 0:
                dst_png.write_bytes(out_f.read_bytes())
                return True
        except subprocess.TimeoutExpired:
            if proc is not None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
                proc.wait()
            return False
        except Exception:
            return False
    return False


def _ensure_rid_diagram(
    rid: str,
    t_slug: str,
    diag_map: dict[str, str],
    rels: dict[str, str],
    zf: zipfile.ZipFile,
    images_dir: Path,
    rel_prefix: str = "figures/images/",
    allowed_root: Path | None = None,
) -> None:
    if rid in diag_map or rid not in rels:
        return
    tgt = "word/" + rels[rid].lstrip("/").removeprefix("word/")
    if tgt not in zf.namelist():
        return
    raw_b = zf.read(tgt)
    fname = f"tbl_{t_slug}_{hashlib.sha256(raw_b).hexdigest()[:10]}.png"
    if _save_media_bytes_as_png(raw_b, Path(tgt).suffix, images_dir / fname, allowed_root):
        diag_map[rid] = f"![Sơ đồ]({rel_prefix}{fname})"


def _parse_docx_table_headers_and_cells(
    tbl_el: ET.Element,
) -> tuple[int, dict[int, str], list[list[tuple[ET.Element, int, bool]]]]:
    """Build 2D virtual column headers and `(tc_el, col_idx, is_vmerge_cont)` per row."""
    trs = tbl_el.findall(f"./{{{_W_NS}}}tr")
    raw_grid: list[list[tuple[ET.Element, int, bool]]] = []
    for tr in trs:
        ci = 0
        row_items: list[tuple[ET.Element, int, bool]] = []
        for tc in tr.findall(f"./{{{_W_NS}}}tc"):
            gs = tc.find(f"./{{{_W_NS}}}tcPr/{{{_W_NS}}}gridSpan")
            span = int(gs.attrib.get(f"{{{_W_NS}}}val", "1")) if gs is not None else 1
            vm = tc.find(f"./{{{_W_NS}}}tcPr/{{{_W_NS}}}vMerge")
            is_cont = vm is not None and vm.attrib.get(f"{{{_W_NS}}}val", "continue") != "restart"
            for k in range(span):
                row_items.append((tc, ci + k, is_cont))
            ci += span
        raw_grid.append(row_items)

    hdr_rows = 1
    row0_restarts = {
        col_i
        for tc, col_i, _ in (raw_grid[0] if raw_grid else [])
        if tc.find(f"./{{{_W_NS}}}tcPr/{{{_W_NS}}}vMerge") is not None
        and tc.find(f"./{{{_W_NS}}}tcPr/{{{_W_NS}}}vMerge").attrib.get(  # type: ignore[union-attr]
            f"{{{_W_NS}}}val", "continue"
        )
        == "restart"
    }
    active_hdr_vmerge = set(row0_restarts)
    for ri in range(1, min(3, len(trs))):
        tr = trs[ri]
        has_flag = tr.find(f"./{{{_W_NS}}}trPr/{{{_W_NS}}}tblHeader") is not None
        max_p = max(
            (len(tc.findall(f"./{{{_W_NS}}}p")) for tc in tr.findall(f"./{{{_W_NS}}}tc")),
            default=1,
        )
        cont_cols = {col_i for _, col_i, is_c in raw_grid[ri] if is_c}
        continues_from_row0 = bool(active_hdr_vmerge and (cont_cols & active_hdr_vmerge))
        active_hdr_vmerge = cont_cols & active_hdr_vmerge
        if has_flag or (continues_from_row0 and max_p <= 3):
            hdr_rows = ri + 1
        elif (
            ri == 1
            and not row0_restarts
            and len(trs[0].findall(f"./{{{_W_NS}}}tc")) < len(tr.findall(f"./{{{_W_NS}}}tc"))
            and max_p == 1
            and not any(_xml_rids(tc) for tc, _, _ in raw_grid[ri])
        ):
            hdr_rows = 2
        else:
            break

    col_parts: dict[int, list[str]] = {}
    prev_tc_by_col: dict[int, ET.Element] = {}
    for ri in range(min(hdr_rows, len(raw_grid))):
        for tc, col_i, is_cont in raw_grid[ri]:
            src_tc = prev_tc_by_col.get(col_i, tc) if is_cont else tc
            prev_tc_by_col[col_i] = src_tc
            txt = _xml_plain_text(src_tc)
            if txt and txt not in col_parts.setdefault(col_i, []):
                col_parts[col_i].append(txt)

    col_headers = {c: " — ".join(parts) for c, parts in col_parts.items()}
    return hdr_rows, col_headers, raw_grid


def extract_docx_table_cell_diagrams(
    docx_path: Path,
    images_dir: Path,
    *,
    rel_prefix: str = "figures/images/",
    allowed_root: Path | None = None,
) -> dict[str, str]:
    """Extract all `CELL_DIAGRAM` assets from DOCX tables and return `{rId: markdown_img_tag}`."""
    if not docx_path.is_file():
        return {}
    bundle_cand = allowed_root if allowed_root is not None else images_dir.parent.parent
    overrides = (
        load_bundle_formula_overrides(bundle_cand)
        if (bundle_cand / "formulas_override.yaml").is_file()
        else {}
    )
    rid_to_md: dict[str, str] = {}
    with zipfile.ZipFile(docx_path, "r") as zf:
        if (
            "word/document.xml" not in zf.namelist()
            or "word/_rels/document.xml.rels" not in zf.namelist()
        ):
            return {}
        rels = {
            el.attrib.get("Id", ""): el.attrib.get("Target", "")
            for el in ET.fromstring(zf.read("word/_rels/document.xml.rels"))
        }
        body = ET.fromstring(zf.read("word/document.xml")).find(f"./{{{_W_NS}}}body")
        if body is None:
            return {}

        prev_p = ""
        tbl_idx = 0
        for ch in body:
            if ch.tag == f"{{{_W_NS}}}p":
                t = _xml_plain_text(ch)
                if t and not re.match(r"^(?:Đơn\s+vị\s+tính|ĐƠN\s+VỊ\s+TÍNH)", t, re.I):
                    prev_p = t
            elif ch.tag == f"{{{_W_NS}}}tbl":
                tbl_idx += 1
                t_slug = _table_slug_from_caption(prev_p, tbl_idx)
                hdr_rows, col_headers, raw_grid = _parse_docx_table_headers_and_cells(ch)
                has_exp_diag = any(_DIAGRAM_HEADER_RE.search(h) for h in col_headers.values())
                for ri, row_items in enumerate(raw_grid):
                    row_hdr0 = _xml_plain_text(row_items[0][0]) if row_items else ""
                    if _FOOTNOTE_ROW_PREFIX_RE.match(row_hdr0):
                        continue
                    if ri < hdr_rows and not (
                        _DIAGRAM_HEADER_RE.search(row_hdr0)
                        and any(_xml_rids(tc) for tc, _, _ in row_items[1:])
                    ):
                        continue
                    for tc, col_i, is_cont in row_items:
                        if is_cont:
                            continue
                        is_d = (
                            classify_table_cell_media(
                                col_headers.get(col_i, ""),
                                row_hdr0,
                                has_explicit_diagram_col=has_exp_diag,
                            )
                            == "CELL_DIAGRAM"
                        )
                        if not is_d and not _FORMULA_COL_RE.search(col_headers.get(col_i, "")):
                            vm = tc.find(f"./{{{_W_NS}}}tcPr/{{{_W_NS}}}vMerge")
                            is_vm_start = (
                                vm is not None
                                and vm.attrib.get(f"{{{_W_NS}}}val", "continue") == "restart"
                            )
                            is_1tok_group = (
                                col_i == 0
                                and len(tc.findall(f"./{{{_W_NS}}}p")) == 1
                                and max(
                                    (
                                        len(t_o.findall(f"./{{{_W_NS}}}p"))
                                        for t_o, _, _ in row_items[1:]
                                    ),
                                    default=1,
                                )
                                >= 4
                            )
                            if not _xml_plain_text(tc):
                                for rid_c in _xml_rids(tc):
                                    ov_hit = overrides.get(rid_c) or overrides.get(rid_c.lower())
                                    if (
                                        ov_hit
                                        and ov_hit[1]
                                        and not ov_hit[1].strip().startswith("DIAGRAM:")
                                    ):
                                        continue
                                    tgt_c = "word/" + rels.get(rid_c, "").lstrip("/").removeprefix(
                                        "word/"
                                    )
                                    if tgt_c in zf.namelist():
                                        try:
                                            with Image.open(io.BytesIO(zf.read(tgt_c))) as im_c:
                                                wc, hc = im_c.size
                                            if (
                                                (is_vm_start and wc >= 115 and hc >= 45)
                                                or (
                                                    is_1tok_group
                                                    and wc >= 115
                                                    and hc >= 50
                                                    and wc <= hc * 2.9
                                                )
                                                or (wc >= 115 and hc >= 120 and wc <= hc * 1.25)
                                            ):
                                                is_d = True
                                        except Exception:
                                            pass
                        if not is_d:
                            continue
                        for rid in _xml_rids(tc):
                            _ensure_rid_diagram(
                                rid,
                                t_slug,
                                rid_to_md,
                                rels,
                                zf,
                                images_dir,
                                rel_prefix,
                                allowed_root=bundle_cand,
                            )
                prev_p = ""
    return rid_to_md


def _resolve_existing_csv_stem(bundle_dir: Path, t_num: str, all_docx_nums: set[str]) -> str | None:
    csv_dir = bundle_dir / "tables" / "csv"
    if not csv_dir.is_dir():
        return None
    norm = t_num.strip().lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
    cands = [f"bang_{norm}"]
    if norm.isdigit():
        cands = [f"bang_{int(norm):02d}", f"bang_{int(norm)}"]
    elif "_" in norm and norm.endswith("_1"):
        base_letter = norm.removesuffix("_1")
        if base_letter.upper() not in all_docx_nums:
            cands.append(f"bang_{base_letter}")
    for cand in cands:
        if (csv_dir / f"{cand}.csv").is_file():
            return cand
    return None


def _render_xml_cell_with_overrides(
    tc: ET.Element,
    *,
    is_diagram_cell: bool,
    diag_map: dict[str, str],
    overrides: dict[str, tuple[str, str]],
    rels: dict[str, str],
    docx_zf: zipfile.ZipFile,
    cache_dir: Path | None,
    existing_clean_fallback: str = "",
) -> str:
    """Render `<w:tc>` cell using `CELL_DIAGRAM`, overrides, clean Vision cache, or existing cell."""
    paras: list[str] = []
    unresolved_formula_rid = False
    for p_el in tc.findall(f"./{{{_W_NS}}}p"):
        chunks: list[str] = []
        for child in p_el:
            ctag = child.tag.split("}")[-1]
            if ctag == "r":
                va = child.find(f"./{{{_W_NS}}}rPr/{{{_W_NS}}}vertAlign")
                va_val = va.attrib.get(f"{{{_W_NS}}}val", "") if va is not None else ""
                run_t: list[str] = []
                for node in child.iter():
                    tag = node.tag.split("}")[-1]
                    if tag == "t" and node.text:
                        run_t.append(node.text.replace("\xa0", " "))
                    elif tag in ("blip", "imagedata"):
                        if run_t:
                            rt_s = "".join(run_t)
                            chunks.append(
                                f"<sup>{rt_s.strip()}</sup>"
                                if va_val == "superscript" and rt_s.strip()
                                else rt_s
                            )
                            run_t.clear()
                        rid = node.attrib.get(f"{{{_R_NS}}}embed") or node.attrib.get(
                            f"{{{_R_NS}}}id"
                        )
                        if not rid:
                            continue
                        if is_diagram_cell and rid in diag_map:
                            chunks.append(f" {diag_map[rid]} ")
                            continue
                        hit = overrides.get(rid) or overrides.get(rid.lower())
                        sha = ""
                        if rid in rels:
                            tgt = "word/" + rels[rid].lstrip("/").removeprefix("word/")
                            if tgt in docx_zf.namelist():
                                sha = hashlib.sha256(docx_zf.read(tgt)).hexdigest().lower()
                                if not hit:
                                    hit = overrides.get(sha[:8]) or overrides.get(sha)
                        if hit and hit[1] and not hit[1].strip().startswith("DIAGRAM:"):
                            ltx = normalize_latex_nfc(hit[1])
                            chunks.append(f" ${ltx}$ ")
                            continue
                        if sha and cache_dir is not None and (cache_dir / f"{sha}.txt").is_file():
                            cached_ltx = normalize_latex_nfc(
                                (cache_dir / f"{sha}.txt").read_text(
                                    encoding="utf-8", errors="ignore"
                                )
                            )
                            if _is_clean_latex_snippet(cached_ltx):
                                chunks.append(f" ${cached_ltx}$ ")
                                continue
                        unresolved_formula_rid = True
                if run_t:
                    rt_s = "".join(run_t)
                    if va_val == "superscript" and rt_s.strip():
                        chunks.append(f"<sup>{rt_s.strip()}</sup>")
                    elif va_val == "subscript" and rt_s.strip():
                        chunks.append(f"<sub>{rt_s.strip()}</sub>")
                    else:
                        chunks.append(rt_s)
            else:
                for node in child.iter():
                    tag = node.tag.split("}")[-1]
                    if tag == "t" and node.text:
                        chunks.append(node.text.replace("\xa0", " "))
        p_txt = " ".join("".join(chunks).split()).strip().replace("|", "&#124;")
        p_txt = re.sub(r"(?<=[0-9A-Za-zÀ-ỹĐđ])\s+([1-9]\))(?=\s|$|,|;)", r"<sup>\1</sup>", p_txt)
        if p_txt:
            paras.append(p_txt)

    if (
        unresolved_formula_rid
        and not is_diagram_cell
        and _is_clean_latex_snippet(existing_clean_fallback)
    ):
        return existing_clean_fallback
    return "<br>".join(paras)


def rehydrate_table_cell_media_and_grids(
    bundle_dir: Path,
    doc: Any | None,
    docx_zf: zipfile.ZipFile | None,
    md_targets: list[Path],
) -> dict[str, int]:
    """Repair cell diagrams, corrupt CoT cells, 2-up tables, and `1-to-K` grids across all 4 layers."""
    stats = {"cell_diagrams_injected": 0, "tables_unfolded_2up": 0, "tables_resynced": 0}
    docx_p = docx_zf.filename if docx_zf is not None and docx_zf.filename else None
    if not docx_p or not Path(docx_p).is_file() or docx_zf is None:
        return stats

    cache_dir: Path | None = None
    for parent in bundle_dir.parents:
        if (parent / ".md").is_dir():
            cache_dir = parent / ".md" / "cache" / "formula_vision"
            break

    images_dir = bundle_dir / "figures" / "images"
    diag_map = extract_docx_table_cell_diagrams(Path(docx_p), images_dir, allowed_root=bundle_dir)
    overrides = load_bundle_formula_overrides(bundle_dir)
    rels = {
        el.attrib.get("Id", ""): el.attrib.get("Target", "")
        for el in ET.fromstring(docx_zf.read("word/_rels/document.xml.rels"))
    }
    body = ET.fromstring(docx_zf.read("word/document.xml")).find(f"./{{{_W_NS}}}body")
    if body is None:
        return stats

    docx_tables_by_num: dict[str, list[ET.Element]] = {}
    prev_cap_num: str | None = None
    for ch in body:
        if ch.tag == f"{{{_W_NS}}}p":
            t = _xml_plain_text(ch)
            if not t:
                continue
            parsed_num = _parse_caption_table_num(t)
            if parsed_num:
                prev_cap_num = parsed_num
            elif not re.match(r"^(?:Đơn\s+vị\s+tính|ĐƠN\s+VỊ\s+TÍNH)", t, re.I):
                prev_cap_num = None
        elif ch.tag == f"{{{_W_NS}}}tbl":
            if prev_cap_num:
                docx_tables_by_num.setdefault(prev_cap_num, []).append(ch)
            prev_cap_num = None

    cat_path = bundle_dir / "tables" / "tables_catalog.json"
    cat_obj: dict[str, Any] | None = None
    cat_by_stem: dict[str, dict[str, Any]] = {}
    if cat_path.is_file():
        try:
            loaded = json.loads(cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("tables"), list):
                cat_obj = loaded
                for te in loaded["tables"]:
                    if isinstance(te, dict):
                        st = str(te.get("file_stem") or te.get("table_id") or "")
                        if st:
                            cat_by_stem[st] = te
        except Exception:
            cat_obj = None

    canonical_md_grids_by_num: dict[str, list[list[list[str]]]] = {}
    cat_dirty = False
    all_docx_nums = {k.strip().upper() for k in docx_tables_by_num}

    for t_num, tbl_els in docx_tables_by_num.items():
        stem = _resolve_existing_csv_stem(bundle_dir, t_num, all_docx_nums)
        csv_p = bundle_dir / "tables" / "csv" / f"{stem}.csv" if stem else None
        csv_rows: list[list[str]] = []
        if csv_p and csv_p.is_file():
            with open(csv_p, encoding="utf-8-sig", newline="") as fh:
                csv_rows = [r for r in csv.reader(fh) if any(c.strip() for c in r)]

        csv_polluted = any(
            _PLACEHOLDER_OR_COT_CELL_RE.search(c) or ("$" in c and "`" in c)
            for r in csv_rows
            for c in r
        )

        for part_idx, tbl_el in enumerate(tbl_els):
            hdr_rows, _col_hdrs, raw_grid = _parse_docx_table_headers_and_cells(tbl_el)
            if not raw_grid:
                continue
            n_cols = max((len(r) for r in raw_grid), default=0)
            if n_cols < 2:
                continue

            tbl_rids = _xml_rids(tbl_el)
            has_diag_rid = any(r in diag_map for r in tbl_rids)
            if not (has_diag_rid or csv_polluted):
                continue

            # For transposed tables where row 0 is a diagram row (e.g. Bảng 31, Bảng G.6), hdr_rows=0
            row0_hdr = _xml_plain_text(raw_grid[0][0][0]) if raw_grid[0] else ""
            row0_diag = any(_xml_rids(tc) for tc, _, _ in raw_grid[0][1:]) if raw_grid else False
            eff_hdr_rows = 0 if _DIAGRAM_HEADER_RE.search(row0_hdr) and row0_diag else hdr_rows

            if eff_hdr_rows == 0:
                headers_md = (
                    csv_rows[0]
                    if csv_rows and len(csv_rows[0]) == n_cols and not csv_polluted
                    else [f"Cột {ci + 1}" for ci in range(n_cols)]
                )
            else:
                rendered_hdr_parts: dict[int, list[str]] = {}
                prev_tc_col: dict[int, ET.Element] = {}
                for ri in range(min(eff_hdr_rows, len(raw_grid))):
                    for tc, ci, is_cont in raw_grid[ri]:
                        src_tc = prev_tc_col.get(ci, tc) if is_cont else tc
                        prev_tc_col[ci] = src_tc
                        fb_hdr = (
                            csv_rows[0][ci]
                            if part_idx == 0 and csv_rows and ci < len(csv_rows[0])
                            else ""
                        )
                        cell_s = _render_xml_cell_with_overrides(
                            src_tc,
                            is_diagram_cell=False,
                            diag_map=diag_map,
                            overrides=overrides,
                            rels=rels,
                            docx_zf=docx_zf,
                            cache_dir=cache_dir,
                            existing_clean_fallback="",
                        ).replace("<br>", " ")
                        if not cell_s and _is_clean_latex_snippet(fb_hdr):
                            cell_s = fb_hdr
                        if cell_s and cell_s not in rendered_hdr_parts.setdefault(ci, []):
                            rendered_hdr_parts[ci].append(cell_s)
                headers_md = [
                    " — ".join(rendered_hdr_parts.get(ci, [])) or f"col_{ci + 1}"
                    for ci in range(n_cols)
                ]

            data_md_rows: list[list[str]] = []
            left_vmerge_flags: list[bool] = []
            right_vmerge_flags: list[bool] = []
            prev_data_cell: dict[int, str] = {}
            dom_checks: list[tuple[list[int], list[int]]] = []
            data_cursor = 1

            has_exp_diag_md = any(_DIAGRAM_HEADER_RE.search(h) for h in headers_md)
            for ri in range(eff_hdr_rows, len(raw_grid)):
                row_items = raw_grid[ri]
                if not row_items:
                    continue
                row_hdr0 = _xml_plain_text(row_items[0][0])
                if _FOOTNOTE_ROW_PREFIX_RE.match(row_hdr0):
                    continue
                row_cells: list[str] = []
                seen_tcs: list[ET.Element] = []
                for ci in range(n_cols):
                    if ci >= len(row_items):
                        row_cells.append("")
                        continue
                    tc, _, is_cont = row_items[ci]
                    if tc not in seen_tcs:
                        seen_tcs.append(tc)
                    fb_cell = (
                        csv_rows[data_cursor][ci]
                        if part_idx == 0
                        and data_cursor < len(csv_rows)
                        and ci < len(csv_rows[data_cursor])
                        else ""
                    )
                    is_diag = (
                        classify_table_cell_media(
                            headers_md[ci],
                            row_hdr0,
                            fb_cell,
                            has_explicit_diagram_col=has_exp_diag_md,
                        )
                        == "CELL_DIAGRAM"
                    ) or (
                        not _FORMULA_COL_RE.search(headers_md[ci])
                        and any(r in diag_map for r in _xml_rids(tc))
                    )
                    if is_diag:
                        t_slug = (stem or f"t_{t_num}").removeprefix("bang_")
                        for rid in _xml_rids(tc):
                            _ensure_rid_diagram(
                                rid,
                                t_slug,
                                diag_map,
                                rels,
                                docx_zf,
                                images_dir,
                                allowed_root=bundle_dir,
                            )
                    if is_cont and ci in prev_data_cell:
                        val = prev_data_cell[ci]
                    else:
                        val = _render_xml_cell_with_overrides(
                            tc,
                            is_diagram_cell=is_diag,
                            diag_map=diag_map,
                            overrides=overrides,
                            rels=rels,
                            docx_zf=docx_zf,
                            cache_dir=cache_dir,
                            existing_clean_fallback=fb_cell,
                        )
                        prev_data_cell[ci] = val
                    row_cells.append(val)

                if not any(c.strip() for c in row_cells) or is_footnote_leadin_row(row_cells):
                    continue
                data_cursor += 1
                if has_diag_rid and any("![Sơ đồ](" in c for c in row_cells):
                    stats["cell_diagrams_injected"] += 1

                m_half = n_cols // 2
                left_vmerge_flags.append(
                    n_cols % 2 == 0
                    and all(row_items[c][2] for c in range(min(m_half, len(row_items))))
                )
                right_vmerge_flags.append(
                    n_cols % 2 == 0
                    and len(row_items) >= n_cols
                    and all(row_items[c][2] for c in range(m_half, n_cols))
                )
                p_cnts = [len(tc.findall(f"./{{{_W_NS}}}p")) for tc in seen_tcs]
                br_cnts = [len(tc.findall(f".//{{{_W_NS}}}br")) for tc in seen_tcs]
                dom_checks.append((p_cnts, br_cnts))
                data_md_rows.append(row_cells)

            if not data_md_rows:
                continue

            ok_2up, unfolded_hdrs, unfolded_rows = unfold_two_up_parallel_table(
                headers_md,
                data_md_rows,
                dom_left_vmerge_cont=left_vmerge_flags,
                dom_right_vmerge_cont=right_vmerge_flags,
            )
            if ok_2up:
                headers_md = unfolded_hdrs
                data_md_rows = unfolded_rows
                stats["tables_unfolded_2up"] += 1
            else:
                exempt_set = set((cat_by_stem.get(stem or "") or {}).get("keep_soft_br_rows") or ())
                ok_exp, exp_rows, _keep = can_safely_expand_stacked_table(
                    data_md_rows,
                    is_uncaptioned_glossary=False,
                    dom_tr_checks=dom_checks if len(dom_checks) == len(data_md_rows) else None,
                    exempt_row_indices=exempt_set,
                )
                if ok_exp and len(exp_rows) > len(data_md_rows):
                    data_md_rows = exp_rows

            full_md_grid = [headers_md, *data_md_rows]
            canonical_md_grids_by_num.setdefault(t_num, []).append(full_md_grid)
            stats["tables_resynced"] += 1

        part_grids = canonical_md_grids_by_num.get(t_num) or []
        if part_grids and stem:
            merged_hdrs = part_grids[0][0]
            merged_data = [r for g in part_grids for r in g[1:] if len(r) == len(merged_hdrs)]
            csv_hdrs = [markdown_cell_to_csv_cell(h) for h in merged_hdrs]
            json_keys = unique_json_headers(csv_hdrs)
            csv_data = [[markdown_cell_to_csv_cell(c) for c in r] for r in merged_data]
            cp_target = bundle_dir / "tables" / "csv" / f"{stem}.csv"
            with open(cp_target, "w", encoding="utf-8-sig", newline="") as fh:
                csv.writer(fh).writerows([csv_hdrs, *csv_data])
            if stem in cat_by_stem:
                cat_by_stem[stem]["rows_count"] = len(csv_data)
                cat_by_stem[stem]["columns_count"] = len(csv_hdrs)
                cat_by_stem[stem]["headers"] = csv_hdrs
                cat_dirty = True
            jp = bundle_dir / "tables" / "json" / f"{stem}.json"
            if jp.is_file():
                try:
                    jdata = json.loads(jp.read_text(encoding="utf-8"))
                    jdata["headers"] = csv_hdrs
                    jdata["rows"] = [
                        {
                            "_row_id": r_i,
                            **{
                                json_keys[c_i]: re.sub(r"<[^>]+>", " ", val).strip()
                                for c_i, val in enumerate(r_vals)
                            },
                        }
                        for r_i, r_vals in enumerate(csv_data, 1)
                    ]
                    jp.write_text(
                        json.dumps(jdata, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8",
                    )
                except Exception:
                    pass

    if cat_dirty and cat_obj is not None:
        cat_path.write_text(
            json.dumps(cat_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    if not canonical_md_grids_by_num:
        scan_and_prune_orphan_figures(bundle_dir, prune=True)
        return stats

    tbl_md_pat = re.compile(
        r"(^(?:<a\s+id=\"bang-[^\"]+\">\s*</a>\s*\n+)?"
        r"(?:#{2,4}\s+|\*\*)?Bảng\s+([A-Za-zĐđ]\s*-\s*\d+|[0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*(?=[\-–—:\.\(\n])[^\n]*\n\n"
        r"(?:\*\(Đơn\s+vị\s+tính[^)]*\)\*\n\n)?)"
        r"((?:\|[^\n]+\|\n)+)",
        re.MULTILINE,
    )
    for md_p in md_targets:
        rel_parts = md_p.relative_to(bundle_dir).parts
        rel_prefix = "../" * (len(rel_parts) - 1)
        txt = md_p.read_text(encoding="utf-8")
        occurrences_by_num: dict[str, int] = {}
        for m_cnt in tbl_md_pat.finditer(txt):
            k_num = re.sub(r"\s*-\s*", ".", m_cnt.group(2))
            occurrences_by_num[k_num] = occurrences_by_num.get(k_num, 0) + 1
        part_cursors: dict[str, int] = {}

        def _replace_md_tbl(
            m: re.Match[str],
            _pref: str = rel_prefix,
            _cursors: dict[str, int] = part_cursors,
            _occ: dict[str, int] = occurrences_by_num,
        ) -> str:
            t_num = re.sub(r"\s*-\s*", ".", m.group(2))
            grids = canonical_md_grids_by_num.get(t_num)
            if not grids:
                return m.group(0)
            if _occ.get(t_num, 1) == 1 and len(grids) > 1:
                chosen = [
                    grids[0][0],
                    *(r for g in grids for r in g[1:] if len(r) == len(grids[0][0])),
                ]
            else:
                idx = _cursors.get(t_num, 0)
                _cursors[t_num] = idx + 1
                chosen = grids[idx] if idx < len(grids) else grids[-1]
            return f"{m.group(1)}{format_gfm_grid_for_md(chosen, _pref)}"

        patched = tbl_md_pat.sub(_replace_md_tbl, txt)
        if patched != txt:
            md_p.write_text(patched, encoding="utf-8")

    scan_and_prune_orphan_figures(bundle_dir, prune=True)
    return stats
