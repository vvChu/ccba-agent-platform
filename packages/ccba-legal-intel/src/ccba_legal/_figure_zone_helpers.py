# Copyright (c) 2026 CCBA. All rights reserved.
"""Low-level OpenXML figure-zone boundary detection, table sub-caption alignment, and PNG stitching."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

_ALLOWED_RASTER_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"}
_CYR_SUBCAP_MAP = str.maketrans("авекмнорстухАВЕКМНОРСТУХ", "abekmhopctyxABEKMHOPCTYX")
_ANY_CYR_SUBCAP_RE = re.compile(
    r"(?:^|(?<=\s))(\(?)([\u0430\u0432\u0435\u043a\u043c\u043d\u043e\u0440\u0441\u0442\u0443\u0445"
    r"\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0423\u0425])(?=\s*[\)\.\-–—])"
)
_LEGEND_HDR_RE = re.compile(
    r"^(?:CHÚ\s+DẪN|CHÚ\s+THÍCH|CHỦ\s+THÍCH|GHI\s+CHÚ|Trong\s+đó\s*:|Các\s+hoạt\s+động\s*:|"
    r"Kích\s+thước\s+tính\s+bằng|Đơn\s+vị\s+tính(?:\s+bằng|:))\b",
    re.IGNORECASE,
)
_SUBCAP_OR_NOTE_RE = re.compile(
    r"^(?:\([a-zđĐ\u0430-\u044f\u0410-\u042f]\)\s*|"
    r"[a-zđĐ\u0430-\u044f\u0410-\u042f]\s*[\)\.\-–—]|"
    r"[0-9]{1,2}\s*[\)\-–—]|"
    r"CHÚ\s+THÍCH\b|CHÚ\s+DẪN\b|GHI\s+CHÚ\b|"
    r"Kích\s+thước\s+tính\s+bằng\b|Đơn\s+vị\s+tính\b)",
    re.IGNORECASE,
)
_CLAUSE_OR_CAP_STOP_RE = re.compile(
    r"^(?:(?:Hình|HÌNH|Bảng|BẢNG|PHỤ\s+LỤC|Phụ\s+lục|CHƯƠNG|Chương|ĐIỀU|Điều)\s+[0-9A-Za-zĐđ]|"
    r"[0-9A-ZĐ]+(?:\.[0-9]+)+\s+\S|\([0-9]+\)\s+[A-ZÀ-ỸĐ])",
)
_NORMATIVE_PROSE_SUBCAP_RE = re.compile(
    r"(?:theo\s+công\s+thức|theo\s+các\s+công\s+thức|xem\s+Hình|xem\s+Bảng|"
    r"phải\s+được|cần\s+được|cho\s+phép|không\s+được\s+vượt\s+quá|:\s*$)",
    re.IGNORECASE,
)


def assert_safe_bundle_target(dst: Path, allowed_root: Path) -> None:
    """Reject `..` segments, symlinks on any ancestor, or targets outside `allowed_root`."""
    if ".." in dst.parts or allowed_root.is_symlink() or dst.is_symlink():
        raise ValueError(f"Symlink rejected (unsafe symlink target): {dst}")
    root_res = allowed_root.resolve()
    cur = dst.parent
    while True:
        if cur.is_symlink():
            raise ValueError(f"Symlink rejected (unsafe symlink ancestor): {cur}")
        if cur == allowed_root or cur == cur.parent:
            break
        cur = cur.parent
    if not dst.resolve().is_relative_to(root_res):
        raise ValueError(f"Refusing path outside allowed root {allowed_root}: {dst}")


def _norm_subcap_label(txt: str) -> str:
    """Fold every visual Cyrillic homoglyph sub-caption label (`а)` -> `a)`, `с)` -> `c)`) into Latin."""
    return _ANY_CYR_SUBCAP_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2).translate(_CYR_SUBCAP_MAP)}", txt
    )


def _clean_figure_subcap(txt: str) -> str:
    """Sanitize a candidate sub-caption and reject normative list items or glued notes."""
    s = _norm_subcap_label(" ".join(txt.split()).strip())
    if not s:
        return ""
    s = re.sub(r"\s*(?:CHÚ\s+THÍCH|CHÚ\s+DẪN|GHI\s+CHÚ)\b.*$", "", s, flags=re.IGNORECASE).strip()
    s = re.sub(r"^([a-zA-ZđĐ]\))\s*\\?-\s*", r"\1 ", s)
    if not s or len(s) >= 165 or _NORMATIVE_PROSE_SUBCAP_RE.search(s):
        return ""
    return s


def _body_el_text(el: Any) -> str:
    """Extract collapsed paragraph/cell text while skipping `<mc:Fallback>` and separating `<w:p>`."""
    parts: list[str] = []

    def _walk(node: Any) -> None:
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag == "Fallback":
            return
        if tag == "t" and node.text:
            parts.append(node.text.replace("\xa0", " "))
        elif tag in ("br", "tab"):
            parts.append(" ")
        for ch in node:
            _walk(ch)
        if tag == "p":
            parts.append(" ")

    _walk(el)
    return _norm_subcap_label(" ".join("".join(parts).split()).strip())


def _body_el_rids(el: Any) -> list[str]:
    """Extract ordered image relationship IDs while skipping `<mc:Fallback>` duplicate trees."""
    out: list[str] = []

    def _walk(node: Any) -> None:
        tag = node.tag.split("}")[-1] if isinstance(node.tag, str) else ""
        if tag == "Fallback":
            return
        for k, v in getattr(node, "attrib", {}).items():
            if k.endswith(("}embed", "}id")) and v and v.startswith("rId") and v not in out:
                out.append(str(v))
        for ch in node:
            _walk(ch)

    _walk(el)
    return out


def _is_blocking_tbl(body_elems: list[Any], idx: int) -> bool:
    """Return True when `body_elems[idx]` is a data or equation `<w:tbl>` rather than a legend/figure grid."""
    el = body_elems[idx]
    txt = _body_el_text(el)
    rids = _body_el_rids(el)
    prev_p = (
        _body_el_text(body_elems[idx - 1])
        if idx > 0 and body_elems[idx - 1].tag.endswith("p")
        else ""
    )
    if (
        re.match(r"^(?:Bảng|BẢNG)\s+[0-9A-Za-zĐđ]", prev_p)
        or re.match(r"^(?:Bảng|BẢNG)\s+[0-9A-Za-zĐđ]", txt)
        or _CLAUSE_OR_CAP_STOP_RE.match(txt)
    ):
        return True
    eq_cell_re = re.compile(r"^\(\s*[0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*\s*\)$")
    rows = el.xpath("./*[local-name()='tr']")
    n_tr = len(rows)
    non_subcap_data_rows = 0
    for tr in rows:
        data_cells_in_row = 0
        for tc in tr.xpath("./*[local-name()='tc']"):
            ct = _body_el_text(tc)
            if ct and eq_cell_re.match(ct):
                return True
            if ct and not _body_el_rids(tc) and not _SUBCAP_OR_NOTE_RE.match(ct):
                data_cells_in_row += 1
        if data_cells_in_row >= 2:
            non_subcap_data_rows += 1
    if rids:
        return n_tr >= 3 and non_subcap_data_rows >= 2
    prev_has_rids = idx > 0 and bool(_body_el_rids(body_elems[idx - 1])) and not prev_p
    if _LEGEND_HDR_RE.match(prev_p):
        return False
    return not (prev_has_rids and n_tr <= 2)


FIGURE_LEGEND_SCAN_WINDOW = 32


def _find_topmost_legend_header(body_elems: list[Any], cap_b_idx: int) -> int | None:
    """Find topmost `CHÚ DẪN` / `CHÚ THÍCH` header strictly between figure image and `cap_b_idx`."""
    top_hdr: int | None = None
    lo = max(0, cap_b_idx - FIGURE_LEGEND_SCAN_WINDOW)
    for cand in range(cap_b_idx - 1, lo - 1, -1):
        el = body_elems[cand]
        if _body_el_rids(el):
            break
        txt = _body_el_text(el)
        if el.tag.endswith("tbl"):
            if _is_blocking_tbl(body_elems, cand):
                break
            continue
        if _LEGEND_HDR_RE.match(txt):
            if re.match(
                r"^CHÚ\s+THÍCH[^:]*:\s*(?:Phụ\s+lục\s+này|Tiêu\s+chuẩn\s+này)",
                txt,
                re.IGNORECASE,
            ):
                break
            has_img_above = any(
                bool(_body_el_rids(body_elems[u]))
                for u in range(max(0, cand - 6), cand)
                if not (body_elems[u].tag.endswith("tbl") and _is_blocking_tbl(body_elems, u))
            )
            if has_img_above:
                top_hdr = cand
            continue
        if (
            _CLAUSE_OR_CAP_STOP_RE.match(txt)
            or _NORMATIVE_PROSE_SUBCAP_RE.search(txt)
            or len(txt) > 260
            or re.match(
                r"^(?:\(?[a-zđ]\)|[a-zđ][\.\)])\s+(?![^\n]*;\s*[A-Za-z0-9đĐ][\.\)]).+[.;]\s*$",
                txt,
            )
        ):
            break
    return top_hdr


def collect_contiguous_figure_zone(
    body_elems: list[Any],
    cap_b_idx: int,
    rels: Any,
    docx_zf: zipfile.ZipFile,
    *,
    fig_tag: str = "",
) -> tuple[list[tuple[str, str, str]], str]:
    """Collect ordered `(rid, word_media_path, sub_cap)` strictly inside the prose-bounded figure zone."""
    n_body = len(body_elems)
    end_b = cap_b_idx
    if fig_tag:
        cont_pat = re.compile(
            rf"^(?:Hình|HÌNH)\s+{re.escape(fig_tag)}\s*(?:[\-–—:][^\n]*)?\((?:kết\s+thúc|tiếp\s+theo)\)",
            re.IGNORECASE,
        )
        for fwd in range(cap_b_idx + 1, min(n_body, cap_b_idx + 18)):
            f_el = body_elems[fwd]
            if f_el.tag.endswith("tbl"):
                if _is_blocking_tbl(body_elems, fwd):
                    break
                continue
            if not f_el.tag.endswith("p"):
                continue
            ftxt = _body_el_text(f_el)
            if not ftxt:
                continue
            if cont_pat.match(ftxt):
                end_b = fwd
                continue
            ftxt_unit = bool(
                re.match(r"^(?:Kích\s+thước\s+tính\s+bằng|Đơn\s+vị\s+tính)\b", ftxt, re.I)
            )
            if (
                _CLAUSE_OR_CAP_STOP_RE.match(ftxt)
                or _NORMATIVE_PROSE_SUBCAP_RE.search(ftxt)
                or not _SUBCAP_OR_NOTE_RE.match(ftxt)
                or (
                    not _LEGEND_HDR_RE.match(ftxt)
                    and not ftxt_unit
                    and ftxt.rstrip().endswith((";", "."))
                )
            ):
                break

    legend_hdr = _find_topmost_legend_header(body_elems, cap_b_idx)
    start_b = legend_hdr if legend_hdr is not None else cap_b_idx
    scan_from = (legend_hdr - 1) if legend_hdr is not None else (cap_b_idx - 1)
    lead_in_txt = ""
    for back in range(scan_from, max(-1, cap_b_idx - 20), -1):
        el = body_elems[back]
        txt = _body_el_text(el)
        rids = _body_el_rids(el)
        if el.tag.endswith("tbl"):
            if _is_blocking_tbl(body_elems, back):
                prev_p = (
                    _body_el_text(body_elems[back - 1])
                    if back > 0 and body_elems[back - 1].tag.endswith("p")
                    else ""
                )
                lead_in_txt = txt or prev_p
                break
            start_b = back
            continue
        if _CLAUSE_OR_CAP_STOP_RE.match(txt):
            lead_in_txt = txt
            break
        if rids and not txt:
            start_b = back
            continue
        if not txt:
            continue
        if _LEGEND_HDR_RE.match(txt):
            start_b = back
            continue
        is_unit_note = bool(
            re.match(r"^(?:Kích\s+thước\s+tính\s+bằng|Đơn\s+vị\s+tính)\b", txt, re.I)
        )
        if (
            _SUBCAP_OR_NOTE_RE.match(txt)
            and not _NORMATIVE_PROSE_SUBCAP_RE.search(txt)
            and (is_unit_note or not txt.rstrip().endswith((";", ".")))
        ):
            has_panel_img_above = False
            for u in range(back - 1, max(-1, back - 4), -1):
                u_el = body_elems[u]
                u_txt = _body_el_text(u_el)
                u_rids = _body_el_rids(u_el)
                if u_el.tag.endswith("tbl"):
                    if not _is_blocking_tbl(body_elems, u) and u_rids:
                        has_panel_img_above = True
                    break
                if u_rids and not u_txt:
                    has_panel_img_above = True
                    break
                if not u_txt or _LEGEND_HDR_RE.match(u_txt):
                    continue
                u_unit = bool(
                    re.match(r"^(?:Kích\s+thước\s+tính\s+bằng|Đơn\s+vị\s+tính)\b", u_txt, re.I)
                )
                if (
                    _SUBCAP_OR_NOTE_RE.match(u_txt)
                    and not _NORMATIVE_PROSE_SUBCAP_RE.search(u_txt)
                    and (u_unit or not u_txt.rstrip().endswith((";", ".")))
                ):
                    continue
                break
            if has_panel_img_above:
                start_b = back
                continue
        lead_in_txt = txt
        break

    def _rid_target_and_size(rid: str) -> tuple[str, tuple[int, int] | None]:
        if rid not in rels:
            return "", None
        tgt = str(rels[rid].target_ref).lstrip("/")
        full_m = tgt if tgt.startswith("word/") else f"word/{tgt}"
        if full_m not in docx_zf.namelist():
            return "", None
        try:
            with Image.open(io.BytesIO(docx_zf.read(full_m))) as im:
                return full_m, im.size
        except Exception:
            return full_m, None

    blocks: list[list[tuple[str, str, str, tuple[int, int] | None]]] = []
    for b_k in range(start_b, end_b + 1):
        if b_k == cap_b_idx:
            continue
        el = body_elems[b_k]
        if el.tag.endswith("tbl"):
            blk: list[tuple[str, str, str, tuple[int, int] | None]] = []
            for rid, sub_cap in parse_table_figures(el):
                full_m, sz = _rid_target_and_size(rid)
                if not full_m or (sz is not None and (sz[0] < 95 or sz[1] < 45)):
                    continue
                blk.append((rid, full_m, sub_cap, sz))
            if blk:
                blocks.append(blk)
        elif el.tag.endswith("p") and not _body_el_text(el):
            blk_p: list[tuple[str, str, str, tuple[int, int] | None]] = []
            for rid in _body_el_rids(el):
                full_m, sz = _rid_target_and_size(rid)
                if not full_m or (sz is not None and (sz[0] < 95 or sz[1] < 45)):
                    continue
                sub_cap = ""
                for nxt_b in range(b_k + 1, min(b_k + 3, end_b + 1)):
                    if _body_el_rids(body_elems[nxt_b]):
                        break
                    if body_elems[nxt_b].tag.endswith("p"):
                        nt = _body_el_text(body_elems[nxt_b])
                        if _LEGEND_HDR_RE.match(nt):
                            break
                        if re.match(
                            r"^(?:\([a-zđĐ0-9]{1,2}\)|[a-zđĐ]\s*[\)\.\-–—]|[0-9]+\))\s*",
                            nt,
                        ) and not re.match(r"^[0-9]+\.", nt):
                            sub_cap = _clean_figure_subcap(nt)
                            break
                blk_p.append((rid, full_m, sub_cap, sz))
            if blk_p:
                blocks.append(blk_p)

    lead_has_colon = lead_in_txt.rstrip().endswith(":") or "công thức" in lead_in_txt.lower()
    while lead_has_colon and len(blocks) >= 2 and len(blocks[0]) == 1:
        _r0, _m0, c0, sz0 = blocks[0][0]
        if sz0 is None or (c0 and blocks[-1] and blocks[-1][0][2]):
            break
        w0, h0 = sz0
        if (h0 <= 115 and w0 >= h0 * 2.8) or (h0 <= 55 and w0 >= 150):
            prev_cap = c0
            blocks.pop(0)
            for b_sub in blocks:
                if prev_cap and b_sub:
                    ri, mi, nxt_cap, szi = b_sub[0]
                    b_sub[0] = (ri, mi, prev_cap, szi)
                    prev_cap = nxt_cap
        else:
            break

    items: list[tuple[str, str, str]] = []
    seen_r: set[tuple[int, str, str]] = set()
    for b_idx, blk in enumerate(blocks):
        for rid, full_m, sub_cap, _sz in blk:
            key_r = (b_idx, rid, sub_cap)
            if key_r not in seen_r:
                seen_r.add(key_r)
                items.append((rid, full_m, sub_cap))
    if len(items) == 1 and end_b == cap_b_idx:
        items[0] = (items[0][0], items[0][1], "")
    return items, lead_in_txt


def parse_table_figures(tbl_el: Any) -> list[tuple[str, str]]:
    """Extract `(rId, sub_caption)` pairs from a table layout element with `gridSpan` alignment."""
    sub_pat = re.compile(
        r"(?:^|(?<=\s))((?:\([a-z0-9đĐ]\)|[a-z0-9đĐ]\s*[-–—\)])\s*[^;\n\r]+)",
        re.IGNORECASE,
    )
    multi_split_pat = re.compile(
        r"(?=(?:^|\s)(?:\([a-zđĐ]\)|[a-zđĐ]\s*\))\s+\S)",
        re.IGNORECASE,
    )
    rows = tbl_el.xpath("./*[local-name()='tr']")
    grid_rows: list[list[dict[str, Any]]] = []
    for r in rows:
        col_cur = 0
        row_cells: list[dict[str, Any]] = []
        for c in r.xpath("./*[local-name()='tc']"):
            gs = c.xpath(
                "./*[local-name()='tcPr']/*[local-name()='gridSpan']/@*[local-name()='val']"
            )
            span = int(gs[0]) if gs and str(gs[0]).isdigit() else 1
            row_cells.append(
                {
                    "rids": _body_el_rids(c),
                    "txt": _body_el_text(c),
                    "col_start": col_cur,
                    "col_end": col_cur + span,
                    "span": span,
                }
            )
            col_cur += span
        grid_rows.append(row_cells)

    extracted: list[tuple[str, str]] = []
    num_rows = len(grid_rows)
    for r_idx, row in enumerate(grid_rows):
        for c_i, cell in enumerate(row):
            for r_in_cell, rid in enumerate(cell["rids"]):
                cap = ""
                cell_t = cell["txt"].strip()
                if re.match(r"^(?:\([a-z0-9đĐ]\)|[a-z0-9đĐ]\s*[-–—\)])\s*\S", cell_t, re.I):
                    m_cap = sub_pat.search(cell_t)
                    if m_cap:
                        cap = m_cap.group(1).strip()
                elif r_idx + 1 < num_rows:
                    nxt_row = grid_rows[r_idx + 1]
                    matched_c = next(
                        (
                            nc
                            for nc in nxt_row
                            if nc["col_start"] <= cell["col_start"] < nc["col_end"]
                        ),
                        None,
                    )
                    if matched_c and not matched_c["rids"]:
                        next_txt = _norm_subcap_label(matched_c["txt"].strip())
                        parts = [
                            _norm_subcap_label(p.strip())
                            for p in multi_split_pat.split(next_txt)
                            if p and p.strip()
                        ]
                        if len(parts) > 1 and matched_c["span"] > cell["span"]:
                            span_ord = (
                                sum(
                                    len(pc["rids"])
                                    for pc in row[:c_i]
                                    if matched_c["col_start"]
                                    <= pc["col_start"]
                                    < matched_c["col_end"]
                                )
                                + r_in_cell
                            )
                            if span_ord < len(parts):
                                cap = parts[span_ord]
                        elif re.match(
                            r"^(?:\([a-z0-9đĐ]\)|[a-z0-9đĐ]\s*[-–—\)])\s*\S",
                            next_txt,
                            re.IGNORECASE,
                        ):
                            cap = parts[0] if parts else next_txt
                extracted.append((rid, _clean_figure_subcap(cap)))
    return extracted


def render_figure_zone_png(
    zone_items: list[tuple[str, str, str]],
    docx_zf: zipfile.ZipFile,
    out_img_path: Path,
    *,
    allowed_root: Path | None = None,
) -> bool:
    """Render one or multiple figure zone images (vertical stack with captions) to `out_img_path`."""
    root_guard = allowed_root if allowed_root is not None else out_img_path.parent.parent
    assert_safe_bundle_target(out_img_path, root_guard)
    loaded: list[tuple[Image.Image, str]] = []
    for _rid, full_m, sub_cap in zone_items:
        if full_m not in docx_zf.namelist():
            continue
        raw = docx_zf.read(full_m)
        if Path(full_m).suffix.lower() in _ALLOWED_RASTER_EXTS:
            try:
                with Image.open(io.BytesIO(raw)) as im:
                    rgba = (
                        im.convert("RGBA") if im.mode in ("P", "RGBA", "LA") else im.convert("RGB")
                    )
                    if rgba.mode == "RGBA":
                        bg = Image.new("RGB", rgba.size, (255, 255, 255))
                        bg.paste(rgba, mask=rgba.split()[-1])
                        rgb = bg
                    else:
                        rgb = rgba
                    loaded.append((rgb, _clean_figure_subcap(sub_cap)))
            except Exception:
                continue
    if not loaded:
        return False
    out_img_path.parent.mkdir(parents=True, exist_ok=True)
    assert_safe_bundle_target(out_img_path, root_guard)
    if len(loaded) == 1 and not loaded[0][1]:
        buf_single = io.BytesIO()
        loaded[0][0].save(buf_single, "PNG")
        b_single = buf_single.getvalue()
        if not out_img_path.is_file() or out_img_path.read_bytes() != b_single:
            out_img_path.write_bytes(b_single)
        return True

    font_bold: Any = None
    for fc in ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "FreeSansBold.ttf", "arialbd.ttf"):
        try:
            font_bold = ImageFont.truetype(fc, 13)
            break
        except Exception:
            continue
    if font_bold is None:
        font_bold = ImageFont.load_default()

    dummy_draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    txt_ws = [
        dummy_draw.textbbox((0, 0), c, font=font_bold)[2]
        - dummy_draw.textbbox((0, 0), c, font=font_bold)[0]
        for _, c in loaded
        if c
    ]
    max_iw = max(img_el.width for img_el, _ in loaded)
    has_caps = any(c for _, c in loaded)
    canvas_w = int(max(max_iw, max(txt_ws, default=0), 660 if has_caps else max_iw)) + (
        80 if has_caps else 32
    )
    total_h = 20 + sum(img_el.height + (40 if c else 20) for img_el, c in loaded)
    comp = Image.new("RGB", (canvas_w, total_h), color=(255, 255, 255))
    draw = ImageDraw.Draw(comp)
    curr_y = 20
    for img_el, cap in loaded:
        comp.paste(img_el, ((canvas_w - img_el.width) // 2, curr_y))
        curr_y += img_el.height + 8
        if cap:
            bbox = draw.textbbox((0, 0), cap, font=font_bold)
            tx = max(15, (canvas_w - (bbox[2] - bbox[0])) // 2)
            draw.text((tx, curr_y), cap, fill=(0, 0, 0), font=font_bold)
            curr_y += 32
        else:
            curr_y += 12
    buf_comp = io.BytesIO()
    comp.save(buf_comp, "PNG")
    b_comp = buf_comp.getvalue()
    if not out_img_path.is_file() or out_img_path.read_bytes() != b_comp:
        out_img_path.write_bytes(b_comp)
    return True
