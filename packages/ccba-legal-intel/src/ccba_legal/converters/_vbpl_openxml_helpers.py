# Copyright (c) 2026 CCBA. All rights reserved.
"""Low-level OpenXML paragraph, embedded object, and administrative frame helpers for VBPL v2.5."""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

from lxml import etree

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
