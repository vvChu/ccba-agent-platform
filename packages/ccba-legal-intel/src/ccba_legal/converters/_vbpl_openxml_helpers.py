# Copyright (c) 2026 CCBA. All rights reserved.
"""Low-level OpenXML paragraph, embedded object, and administrative frame helpers for VBPL v2.5."""

from __future__ import annotations

import hashlib
import io
import os
import re
import signal
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree
from PIL import Image

from ccba_legal.converters._docx_zones import (
    is_admin_quoc_hieu_table,
    is_admin_signature_table,
)
from ccba_legal.converters.mtef_parser import decode_ole_mathtype
from ccba_legal.converters.omml import omml_to_latex
from ccba_legal.packager.slug_utils import sanitize_slug

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
V_NS = "urn:schemas-microsoft-com:vml"
O_NS = "urn:schemas-microsoft-com:office:office"
QN_W_P, QN_W_TBL, QN_W_R, QN_W_T = f"{{{W_NS}}}p", f"{{{W_NS}}}tbl", f"{{{W_NS}}}r", f"{{{W_NS}}}t"
QN_W_BR, QN_W_TAB, QN_W_RPR = f"{{{W_NS}}}br", f"{{{W_NS}}}tab", f"{{{W_NS}}}rPr"
QN_W_B, QN_W_I, QN_W_VAL = f"{{{W_NS}}}b", f"{{{W_NS}}}i", f"{{{W_NS}}}val"
QN_W_TR, QN_W_TC = f"{{{W_NS}}}tr", f"{{{W_NS}}}tc"
QN_M_OMATH, QN_M_OMATHPARA = f"{{{M_NS}}}oMath", f"{{{M_NS}}}oMathPara"

_SIG_FRAME_KEYWORDS = (
    "người làm đơn",
    "kính đơn",
    "thay mặt",
    "thừa ủy quyền",
    "đại diện nhà thầu",
    "thủ trưởng đơn vị",
    "người đứng đầu cơ quan",
    "nơi nhận:",
    "ký và ghi rõ họ",
    "ký, ghi rõ họ",
)
_IMAGE_MAGIC_EXT: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"\xff\xd8\xff", ".jpg"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
    (b"BM", ".bmp"),
)


def _is_toggle_on(rpr: etree._Element | None, qn_tag: str) -> bool:
    """Return True when an OpenXML toggle property (<w:b/> or <w:i/>) is enabled."""
    if rpr is None:
        return False
    el = rpr.find(f"./{qn_tag}")
    if el is None:
        return False
    val = (el.get(QN_W_VAL) or "1").strip().lower()
    return val not in ("0", "false", "off", "none")


def _wrap_md_emphasis(text: str, bold: bool, italic: bool) -> str:
    """Apply clean single-line Markdown emphasis without wrapping surrounding whitespace."""
    if not text or (not bold and not italic):
        return text
    lead = text[: len(text) - len(text.lstrip(" "))]
    trail = text[len(text.rstrip(" ")) :]
    core = text.strip(" ")
    if not core:
        return text
    if bold and italic:
        return f"{lead}***{core}***{trail}"
    if bold:
        return f"{lead}**{core}**{trail}"
    return f"{lead}*{core}*{trail}"


def _detect_image_ext(data: bytes) -> str | None:
    """Identify safe raster image format from file magic bytes."""
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    for magic, ext in _IMAGE_MAGIC_EXT:
        if data.startswith(magic):
            return ext
    return None


def _save_appendix_image(
    img_bytes: bytes,
    figures_images_dir: Path,
    slug_prefix: str,
    img_counter: list[int],
    rel_depth_prefix: str,
) -> str | None:
    """Persist validated image bytes into `figures/images/` and return Markdown image syntax."""
    ext = _detect_image_ext(img_bytes)
    if ext is None:
        try:
            from PIL import Image

            with Image.open(io.BytesIO(img_bytes)) as im:
                buf = io.BytesIO()
                im.save(buf, format="PNG")
                img_bytes = buf.getvalue()
                ext = ".png"
        except Exception:
            return None

    from ccba_legal._figure_zone_helpers import assert_safe_bundle_target

    bundle_root = figures_images_dir.parent.parent
    assert_safe_bundle_target(figures_images_dir / "probe.png", bundle_root)
    figures_images_dir.mkdir(parents=True, exist_ok=True)
    if figures_images_dir.is_symlink():
        raise ValueError("Symlink figures/images directory rejected")
    img_counter[0] += 1
    fname = f"{sanitize_slug(slug_prefix, max_len=40)}_img_{img_counter[0]:02d}{ext}"
    out_path = figures_images_dir / fname
    assert_safe_bundle_target(out_path, bundle_root)
    out_path.write_bytes(img_bytes)
    return f"\n\n![Hình minh họa {slug_prefix}]({rel_depth_prefix}figures/images/{fname})\n\n"


def _extract_embedded_objects_in_run(
    run_el: etree._Element,
    rels: dict[str, Any],
    zip_media: dict[str, bytes],
    figures_images_dir: Path,
    slug_prefix: str,
    img_counter: list[int],
    rel_depth_prefix: str,
) -> list[str]:
    """Decode OLE MathType or extract embedded drawing/picture images from a `<w:r>`."""
    out: list[str] = []
    for ole in run_el.findall(f".//{{{O_NS}}}OLEObject"):
        rid = ole.get(f"{{{R_NS}}}id")
        if rid and rid in rels:
            target = str(rels[rid].target_ref).lstrip("/")
            key = target if target.startswith("word/") else f"word/{target}"
            ole_bytes = zip_media.get(key)
            if ole_bytes:
                latex = decode_ole_mathtype(ole_bytes)
                if latex:
                    out.append(f"${latex.strip()}$")
                    return out

    img_rids = [
        rid
        for blip in run_el.findall(f".//{{{A_NS}}}blip")
        if (rid := blip.get(f"{{{R_NS}}}embed"))
    ]
    img_rids.extend(
        rid
        for v_img in run_el.findall(f".//{{{V_NS}}}imagedata")
        if (rid := v_img.get(f"{{{R_NS}}}id"))
    )
    for rid in img_rids:
        if rid not in rels:
            continue
        target = str(rels[rid].target_ref).lstrip("/")
        raw = zip_media.get(target if target.startswith("word/") else f"word/{target}")
        if raw and (
            md_img := _save_appendix_image(
                raw, figures_images_dir, slug_prefix, img_counter, rel_depth_prefix
            )
        ):
            out.append(md_img)
    return out


def _render_paragraph_md(
    p_el: etree._Element,
    rels: dict[str, Any],
    zip_media: dict[str, bytes],
    figures_images_dir: Path,
    slug_prefix: str,
    img_counter: list[int],
    rel_depth_prefix: str,
) -> str:
    """Render an OpenXML `<w:p>` to clean Markdown preserving inline math, images, and emphasis."""
    lines_buf: list[list[tuple[str, bool, bool]]] = [[]]
    extra_blocks: list[str] = []
    para_has_text = bool(_elem_plain_text(p_el))

    for child in p_el:
        if child.tag in (QN_M_OMATH, QN_M_OMATHPARA):
            try:
                latex = omml_to_latex(etree.tostring(child, encoding="unicode"))
            except Exception:
                latex = ""
            if latex:
                lines_buf[-1].append((f"${latex.strip()}$", False, False))
            continue

        if child.tag != QN_W_R:
            continue

        obj_chunks = _extract_embedded_objects_in_run(
            child, rels, zip_media, figures_images_dir, slug_prefix, img_counter, rel_depth_prefix
        )
        for chunk in obj_chunks:
            if chunk.startswith("\n\n!["):
                if para_has_text:
                    # Keep inline formula/symbol images in exact document run order (TT36 Phụ lục I)
                    lines_buf[-1].append((f" {chunk.strip()} ", False, False))
                else:
                    extra_blocks.append(chunk.strip())
            else:
                lines_buf[-1].append((chunk, False, False))

        rpr = child.find(f"./{QN_W_RPR}")
        is_b = _is_toggle_on(rpr, QN_W_B)
        is_i = _is_toggle_on(rpr, QN_W_I)

        for node in child:
            if node.tag == QN_W_T and node.text:
                txt = node.text.replace("\xa0", " ")
                lines_buf[-1].append((txt, is_b, is_i))
            elif node.tag == QN_W_TAB:
                lines_buf[-1].append((" ", False, False))
            elif node.tag == QN_W_BR:
                lines_buf.append([])

    rendered_lines: list[str] = []
    for segs in lines_buf:
        merged: list[tuple[str, bool, bool]] = []
        for txt, b, it in segs:
            if merged and merged[-1][1] == b and merged[-1][2] == it:
                merged[-1] = (merged[-1][0] + txt, b, it)
            else:
                merged.append((txt, b, it))
        line_str = "".join(_wrap_md_emphasis(t, b, it) for t, b, it in merged)
        line_str = re.sub(r"[ \t]{2,}", " ", line_str).strip()
        if line_str:
            rendered_lines.append(line_str)

    parts: list[str] = []
    if rendered_lines:
        parts.append("  \n".join(rendered_lines))
    parts.extend(extra_blocks)
    return "\n\n".join(parts).strip()


def _elem_plain_text(el: etree._Element) -> str:
    """Safely extract text from `<w:t>` leaf nodes with `<w:br/>` preserved as space."""
    parts: list[str] = []
    for n in el.iter():
        if n.tag == QN_W_T and n.text:
            parts.append(n.text.replace("\xa0", " "))
        elif n.tag in (QN_W_BR, QN_W_TAB):
            parts.append(" ")
    return " ".join("".join(parts).split()).strip()


def _elem_text_lines(el: etree._Element) -> list[str]:
    """Extract logical lines from `<w:p>` splitting cleanly on `<w:br/>` soft line breaks."""
    lines: list[list[str]] = [[]]
    for n in el.iter():
        if n.tag == QN_W_T and n.text:
            lines[-1].append(n.text.replace("\xa0", " "))
        elif n.tag == QN_W_TAB:
            lines[-1].append(" ")
        elif n.tag == QN_W_BR:
            lines.append([])
    return [" ".join("".join(ln).split()).strip() for ln in lines if "".join(ln).strip()]


def _is_admin_frame_in_template(tbl_el: etree._Element) -> bool:
    """Detect 1–3 column administrative header/signature frames inside form templates."""
    if is_admin_quoc_hieu_table(tbl_el):
        return True
    is_sig, _ = is_admin_signature_table(tbl_el)
    if is_sig:
        return True
    rows = tbl_el.findall(f"./{QN_W_TR}")
    if not rows or len(rows) > 4:
        return False
    max_cols = max((len(r.findall(f"./{QN_W_TC}")) for r in rows), default=0)
    if max_cols > 2:
        return False
    low_txt = _elem_plain_text(tbl_el).lower()
    if any(k in low_txt for k in _SIG_FRAME_KEYWORDS):
        return True
    if "-------" in low_txt or "------------" in low_txt or "ngày ... tháng" in low_txt:
        return True
    return False


def _render_admin_frame_md(
    tbl_el: etree._Element,
    rels: dict[str, Any],
    zip_media: dict[str, bytes],
    figures_images_dir: Path,
    slug_prefix: str,
    img_counter: list[int],
    rel_depth_prefix: str,
) -> str:
    """Render administrative 2-column Quốc hiệu or signature layout frame cleanly without broken markup."""
    blocks: list[str] = []
    for tr in tbl_el.findall(f"./{QN_W_TR}"):
        for tc in tr.findall(f"./{QN_W_TC}"):
            cell_lines = [
                rp
                for p in tc.findall(f"./{QN_W_P}")
                if (
                    rp := _render_paragraph_md(
                        p,
                        rels,
                        zip_media,
                        figures_images_dir,
                        slug_prefix,
                        img_counter,
                        rel_depth_prefix,
                    )
                )
            ]
            if cell_lines:
                blocks.append("\n".join(cell_lines))
    return "\n\n".join(blocks).strip()


def extract_docx_equation_tags(docx_zf: zipfile.ZipFile | None) -> set[str]:
    """Collect parenthesized equation tags strictly from formula-bearing `<w:tr>` / `<w:p>` blocks."""
    if docx_zf is None or "word/document.xml" not in docx_zf.namelist():
        return set()
    tags: set[str] = set()
    tag_re = re.compile(r"^\(\s*([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*\)$")
    tail_re = re.compile(r"\(\s*([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*\)\s*$")
    root = ET.fromstring(docx_zf.read("word/document.xml"))
    for el in root.iter():
        lt = el.tag.split("}")[-1]
        if lt not in ("tr", "p"):
            continue
        if not any(
            n.tag.split("}")[-1] in ("blip", "imagedata", "oMath", "object") for n in el.iter()
        ):
            continue
        if lt == "tr":
            for tc in el:
                if tc.tag.split("}")[-1] == "tc":
                    ct = " ".join(
                        (n.text or "") for n in tc.iter() if n.tag.split("}")[-1] == "t"
                    ).strip()
                    if m := tag_re.match(ct):
                        tags.add(m.group(1).strip())
        else:
            pt = " ".join((n.text or "") for n in el.iter() if n.tag.split("}")[-1] == "t").strip()
            if m := tail_re.search(pt):
                tags.add(m.group(1).strip())
    return tags


def collect_stitched_figure_subcaps(doc: Any | None, docx_zf: zipfile.ZipFile | None) -> set[str]:
    """Collect sub-captions painted into multi-panel vertical-stack `hinh_<slug>.png` figures."""
    if doc is None or docx_zf is None:
        return set()
    from ccba_legal._figure_zone_helpers import _body_el_text, collect_contiguous_figure_zone

    out: set[str] = set()
    b_els = list(doc.element.body.iterchildren())
    for b_i, b_el in enumerate(b_els):
        if b_el.tag.endswith("p"):
            bt = _body_el_text(b_el)
            m_h = re.match(r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ.]+)\s*[\-–—:]", bt)
            if m_h and not re.search(r"\((?:kết\s+thúc|tiếp\s+theo)\)", bt, re.I):
                z_it, _ = collect_contiguous_figure_zone(
                    b_els, b_i, doc.part.rels, docx_zf, fig_tag=m_h.group(1)
                )
                if len(z_it) >= 2:
                    out.update(sc for _, _, sc in z_it if sc)
    return out


def save_table_media_bytes_as_png(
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


def ensure_rid_cell_diagram(
    rid: str,
    t_slug: str,
    diag_map: dict[str, str],
    rels: dict[str, str],
    zf: zipfile.ZipFile,
    images_dir: Path,
    rel_prefix: str = "figures/images/",
    allowed_root: Path | None = None,
) -> None:
    """Convert and register a DOCX cell diagram `rId` into `diag_map`."""
    if rid in diag_map or rid not in rels:
        return
    tgt = "word/" + rels[rid].lstrip("/").removeprefix("word/")
    if tgt not in zf.namelist():
        return
    raw_b = zf.read(tgt)
    fname = f"tbl_{t_slug}_{hashlib.sha256(raw_b).hexdigest()[:10]}.png"
    if save_table_media_bytes_as_png(raw_b, Path(tgt).suffix, images_dir / fname, allowed_root):
        diag_map[rid] = f"![Sơ đồ]({rel_prefix}{fname})"


def parse_docx_table_headers_and_cells(
    tbl_el: ET.Element,
) -> tuple[int, dict[int, str], list[list[tuple[ET.Element, int, bool]]]]:
    """Build 2D virtual column headers (1..4 tiers) and `(tc_el, col_idx, is_vmerge_cont)` per row."""
    from ccba_legal.converters._vision_tiny_preprocessor import xml_plain_text, xml_rids

    trs = tbl_el.findall(f"./{{{W_NS}}}tr")
    raw_grid: list[list[tuple[ET.Element, int, bool]]] = []
    for tr in trs:
        ci = 0
        row_items: list[tuple[ET.Element, int, bool]] = []
        for tc in tr.findall(f"./{{{W_NS}}}tc"):
            gs = tc.find(f"./{{{W_NS}}}tcPr/{{{{W_NS}}}}gridSpan".replace("{W_NS}", W_NS))
            span = int(gs.attrib.get(f"{{{W_NS}}}val", "1")) if gs is not None else 1
            vm = tc.find(f"./{{{W_NS}}}tcPr/{{{{W_NS}}}}vMerge".replace("{W_NS}", W_NS))
            is_cont = vm is not None and vm.attrib.get(f"{{{W_NS}}}val", "continue") != "restart"
            for k in range(span):
                row_items.append((tc, ci + k, is_cont))
            ci += span
        raw_grid.append(row_items)

    hdr_rows = 1
    row0_restarts = {
        col_i
        for tc, col_i, _ in (raw_grid[0] if raw_grid else [])
        if tc.find(f"./{{{W_NS}}}tcPr/{{{{W_NS}}}}vMerge".replace("{W_NS}", W_NS)) is not None
        and tc.find(f"./{{{W_NS}}}tcPr/{{{{W_NS}}}}vMerge".replace("{W_NS}", W_NS)).attrib.get(  # type: ignore[union-attr]
            f"{{{W_NS}}}val", "continue"
        )
        == "restart"
    }
    active_hdr_vmerge = set(row0_restarts)
    for ri in range(1, min(4, len(trs))):
        tr = trs[ri]
        has_flag = (
            tr.find(f"./{{{W_NS}}}trPr/{{{{W_NS}}}}tblHeader".replace("{W_NS}", W_NS)) is not None
        )
        max_p = max(
            (len(tc.findall(f"./{{{W_NS}}}p")) for tc in tr.findall(f"./{{{W_NS}}}tc")),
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
            and len(trs[0].findall(f"./{{{W_NS}}}tc")) < len(tr.findall(f"./{{{W_NS}}}tc"))
            and max_p == 1
            and not any(xml_rids(tc) for tc, _, _ in raw_grid[ri])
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
            txt = xml_plain_text(src_tc)
            if txt and txt not in col_parts.setdefault(col_i, []):
                col_parts[col_i].append(txt)

    col_headers = {c: " — ".join(parts) for c, parts in col_parts.items()}
    return hdr_rows, col_headers, raw_grid


def clamp_overspanned_table_width_v25(
    raw_grid: list[list[tuple[ET.Element, int, bool]]],
    eff_hdr_rows: int,
    footnote_prefix_re: re.Pattern[str],
) -> int:
    """Clamp phantom trailing columns caused solely by overspanned `gridSpan` on trailing rows."""
    from ccba_legal.converters._vision_tiny_preprocessor import xml_plain_text

    n_cols = max((len(r) for r in raw_grid), default=0)
    if eff_hdr_rows <= 0 or not raw_grid:
        return n_cols
    hdr_w = max(
        (len(raw_grid[r]) for r in range(min(eff_hdr_rows, len(raw_grid)))),
        default=n_cols,
    )
    if hdr_w < 2 or n_cols <= hdr_w:
        return n_cols
    for ri in range(eff_hdr_rows, len(raw_grid)):
        r_items = raw_grid[ri]
        if len(r_items) <= hdr_w or footnote_prefix_re.match(xml_plain_text(r_items[0][0])):
            continue
        base_tc = r_items[hdr_w - 1][0]
        if any(r_items[k][0] is not base_tc for k in range(hdr_w, len(r_items))):
            return n_cols
    return hdr_w


def row_has_majority_diagram_siblings(
    row_items: list[tuple[ET.Element, int, bool]],
    diag_map: dict[str, str],
) -> bool:
    """Return True when >= 50% of media-bearing cells are `CELL_DIAGRAM` or >= 3 pure-image cells share the row."""
    from ccba_legal.converters._vision_tiny_preprocessor import xml_plain_text, xml_rids

    seen: set[int] = set()
    media_cells = 0
    diag_cells = 0
    pure_img_cells = 0
    for tc, _, _ in row_items:
        if id(tc) in seen:
            continue
        seen.add(id(tc))
        rids = xml_rids(tc)
        if not rids:
            continue
        media_cells += 1
        if any(r in diag_map for r in rids):
            diag_cells += 1
        if len(xml_plain_text(tc).strip()) <= 6:
            pure_img_cells += 1
    return (media_cells >= 2 and diag_cells * 2 >= media_cells) or pure_img_cells >= 3


def compose_multipanel_figure_from_docx_v25(bundle_dir: Path, docx_path: Path | None) -> int:
    """Compose ADR-0039 Vertical Stack PNGs for multi-panel figures (`Khi ...` + image sequences)."""
    if docx_path is None or not docx_path.is_file():
        return 0
    images_dir = bundle_dir / "figures" / "images"
    if not images_dir.is_dir():
        return 0
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return 0

    composed = 0
    cap_re = re.compile(r"^Hình\s+([A-Z0-9Đ]+(?:[\._\-][A-Z0-9Đ]+)*)\s*[-–—:]", re.IGNORECASE)
    cond_re = re.compile(r"^(?:Khi\s+|Trường\s+hợp\s+|[a-f]\)\s+)", re.IGNORECASE)
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    with zipfile.ZipFile(docx_path, "r") as zf:
        if (
            "word/document.xml" not in zf.namelist()
            or "word/_rels/document.xml.rels" not in zf.namelist()
        ):
            return 0
        rels = {
            el.attrib.get("Id", ""): el.attrib.get("Target", "")
            for el in ET.fromstring(zf.read("word/_rels/document.xml.rels"))
        }
        body = ET.fromstring(zf.read("word/document.xml")).find(f"./{{{W_NS}}}body")
        if body is None:
            return 0
        blocks = list(body)
        for idx, el in enumerate(blocks):
            if el.tag != f"{{{W_NS}}}p":
                continue
            cap_txt = "".join(n.text or "" for n in el.iter(f"{{{W_NS}}}t")).strip()
            m_cap = cap_re.match(cap_txt)
            if not m_cap:
                continue
            slug = m_cap.group(1).lower().replace(".", "_").replace("-", "_").replace("đ", "dd")
            out_png = images_dir / f"hinh_{slug}.png"
            if not out_png.is_file() or out_png.is_symlink():
                continue

            # Walk backwards collecting 2..5 alternating (short condition label, single image) pairs
            panels: list[tuple[str, bytes]] = []
            k = idx - 1
            while k >= max(0, idx - 14) and len(panels) < 5:
                pel = blocks[k]
                if pel.tag != f"{{{W_NS}}}p":
                    break
                ptxt = "".join(n.text or "" for n in pel.iter(f"{{{W_NS}}}t")).strip()
                raw_rids = [
                    n.attrib.get(f"{{{r_ns}}}embed") or n.attrib.get(f"{{{r_ns}}}id")
                    for n in pel.iter()
                    if n.tag.split("}")[-1] in ("blip", "imagedata")
                ]
                rids: list[str] = [r for r in raw_rids if isinstance(r, str) and r]
                if rids and not ptxt:
                    tgt = "word/" + rels.get(rids[0], "").lstrip("/").removeprefix("word/")
                    if tgt not in zf.namelist():
                        break
                    lbl = ""
                    if k - 1 >= 0 and blocks[k - 1].tag == f"{{{W_NS}}}p":
                        prev_t = "".join(
                            n.text or "" for n in blocks[k - 1].iter(f"{{{W_NS}}}t")
                        ).strip()
                        if prev_t and len(prev_t) <= 45 and cond_re.match(prev_t):
                            lbl = prev_t
                            k -= 1
                    panels.append((lbl, zf.read(tgt)))
                    k -= 1
                elif not ptxt and not rids:
                    k -= 1
                else:
                    break

            if len(panels) < 2 or not any(lbl for lbl, _ in panels):
                continue
            panels.reverse()
            pil_imgs: list[tuple[str, Image.Image]] = []
            try:
                for lbl, raw_b in panels:
                    im = Image.open(io.BytesIO(raw_b)).convert("RGB")
                    pil_imgs.append((lbl, im))
            except Exception:
                continue

            pad = 44  # >= 40 px safe vertical margin per ADR-0039
            lbl_h = 32
            lbl_font: Any = None
            for fp_font in (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ):
                if Path(fp_font).is_file():
                    try:
                        lbl_font = ImageFont.truetype(fp_font, 18)
                        break
                    except OSError:
                        pass
            max_w = max(im.width for _, im in pil_imgs)
            total_h = pad + sum(im.height + (lbl_h if lbl else 0) + pad for lbl, im in pil_imgs)
            canvas = Image.new("RGB", (max_w + pad * 2, total_h), (255, 255, 255))
            draw = ImageDraw.Draw(canvas)
            y_cur = pad
            for lbl, im in pil_imgs:
                if lbl:
                    draw.text((pad, y_cur + 4), lbl, fill=(15, 23, 42), font=lbl_font)
                    y_cur += lbl_h
                x_off = pad + (max_w - im.width) // 2
                canvas.paste(im, (x_off, y_cur))
                y_cur += im.height + pad
            canvas.save(out_png, "PNG")
            composed += 1
    return composed
