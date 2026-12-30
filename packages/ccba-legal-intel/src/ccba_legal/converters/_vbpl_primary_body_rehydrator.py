# Copyright (c) 2026 CCBA. All rights reserved.
"""Primary Normative Markdown Re-Hydrator for VBPL Bundles (OKF v2.5 / ADR 0046).

Repairs two Mammoth-induced defects inside primary `<slug>.md` (and compartment `.md` files)
of `01_vbpl` bundles without altering surrounding statutory clauses or `bang_so_sanh_thay_doi.md`:
1. Extracts inline `data:image/<fmt>;base64,...` strings into `figures/images/` with relative
   links and ensures a valid OKF v2.5 `figures/figures_catalog.yaml` exists whenever `figures/` exists.
2. Matches flattened `__STT__` / `__TT__` inline/attachment tables in `<slug>.md` 1:1 against
   OpenXML `<w:tbl>` elements in `sources/<slug>.docx` and replaces them in-place with 2D GFM tables.
"""

from __future__ import annotations

import base64
import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml
from docx import Document

from ccba_legal.constants import CURRENT_OKF_SPEC, FIGURES_CATALOG_SCHEMA_VERSION
from ccba_legal.converters._vbpl_appendix_renderer import _render_table_to_gfm
from ccba_legal.converters._vbpl_openxml_helpers import (
    QN_W_P,
    QN_W_TC,
    QN_W_TR,
    _detect_image_ext,
    _elem_text_lines,
)
from ccba_legal.figure_extractor import assert_safe_bundle_target

_BASE64_MD_IMG_RE = re.compile(
    r"!\[([^\]]*)\]\(\s*data:image/[a-zA-Z0-9.+-]+;base64,([A-Za-z0-9+/=\s]+)\s*\)"
)


def ensure_minimal_figures_catalog(bundle_dir: Path) -> None:
    """Create a valid minimal OKF v2.5 `figures/figures_catalog.yaml` if `figures/` lacks one."""
    figures_dir = bundle_dir / "figures"
    if not figures_dir.is_dir():
        return
    cat_path = figures_dir / "figures_catalog.yaml"
    if cat_path.is_file():
        return
    payload: dict[str, Any] = {
        "schema_version": FIGURES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "doc_id": bundle_dir.name,
        "total_figures": 0,
        "figures": [],
    }
    cat_path.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False, indent=2),
        encoding="utf-8",
    )


def _norm_table_token(text: str) -> str:
    """Normalize a line or OpenXML cell line to an alphanumeric token for 1:1 span alignment."""
    norm = unicodedata.normalize("NFC", text)
    norm = re.sub(r"<[^>]+>", " ", norm)
    norm = re.sub(r"[*_`\\]", "", norm)
    norm = re.sub(r"^[\-–•+]+\s*", "", norm.strip())
    return re.sub(r"\W+", "", norm.lower())


def _extract_inline_base64_in_md(md_path: Path, bundle_dir: Path, counter: list[int]) -> int:
    """Extract inline Base64 Markdown images from `md_path` into `figures/images/`."""
    raw = md_path.read_text(encoding="utf-8")
    if "data:image/" not in raw:
        return 0

    rel_parts = md_path.relative_to(bundle_dir).parts
    rel_prefix = "../" * (len(rel_parts) - 1)
    images_dir = bundle_dir / "figures" / "images"
    extracted = 0

    def _replace_b64(m: re.Match[str]) -> str:
        nonlocal extracted
        alt = m.group(1).strip() or f"Hình minh họa {bundle_dir.name}"
        b64_clean = re.sub(r"\s+", "", m.group(2))
        try:
            img_bytes = base64.b64decode(b64_clean, validate=False)
        except Exception:
            return m.group(0)
        ext = _detect_image_ext(img_bytes) or ".png"
        counter[0] += 1
        fname = f"{bundle_dir.name}_inline_{counter[0]:02d}{ext}"
        out_p = images_dir / fname
        try:
            assert_safe_bundle_target(out_p, bundle_dir)
            images_dir.mkdir(parents=True, exist_ok=True)
            assert_safe_bundle_target(out_p, bundle_dir)
        except ValueError:
            return m.group(0)
        out_p.write_bytes(img_bytes)
        extracted += 1
        return f"![{alt}]({rel_prefix}figures/images/{fname})"

    updated = _BASE64_MD_IMG_RE.sub(_replace_b64, raw)
    if updated != raw:
        md_path.write_text(updated, encoding="utf-8")
    return extracted


def _restore_flattened_tables_in_primary_md(primary_md_path: Path, docx_path: Path) -> int:
    """Replace Mammoth-flattened `__STT__`/`__TT__` blocks in `<slug>.md` with 2D GFM tables."""
    raw = primary_md_path.read_text(encoding="utf-8")
    if not re.search(r"^\s*__(?:STT|TT|Số\s+TT)__", raw, re.M):
        return 0

    doc = Document(str(docx_path))
    replacements_made = 0

    for tbl in doc.tables:
        tbl_el = tbl._tbl
        toks: list[str] = []
        for tr in tbl_el.findall(f"./{QN_W_TR}"):
            for tc in tr.findall(f"./{QN_W_TC}"):
                for p in tc.findall(f"./{QN_W_P}"):
                    for ln in _elem_text_lines(p):
                        nt = _norm_table_token(ln)
                        if nt:
                            toks.append(nt)
        if len(toks) < 4 or toks[0] not in ("stt", "tt", "sốtt", "sott"):
            continue

        md_lines = raw.splitlines()
        md_nonempty = [
            (idx, _norm_table_token(ln), ln)
            for idx, ln in enumerate(md_lines)
            if _norm_table_token(ln)
        ]

        best_span: tuple[int, int] | None = None
        for m_i, (start_ln_idx, nt, raw_ln) in enumerate(md_nonempty):
            if "__" not in raw_ln or nt != toks[0]:
                continue
            cur_m = m_i
            matched = 0
            for tk in toks:
                acc = ""
                for look in range(cur_m, min(cur_m + 5, len(md_nonempty))):
                    cand_tok = md_nonempty[look][1]
                    if cand_tok == tk:
                        cur_m = look + 1
                        matched += 1
                        break
                    acc += cand_tok
                    if acc == tk or tk in acc:
                        cur_m = look + 1
                        matched += 1
                        break
            if matched >= max(4, int(len(toks) * 0.95)) and cur_m > m_i:
                end_ln_idx = md_nonempty[cur_m - 1][0]
                best_span = (start_ln_idx, end_ln_idx)
                break

        if best_span is not None:
            gfm = _render_table_to_gfm(tbl_el)
            if gfm:
                s_idx, e_idx = best_span
                new_lines = md_lines[:s_idx] + ["", gfm, ""] + md_lines[e_idx + 1 :]
                raw = "\n".join(new_lines) + "\n"
                replacements_made += 1

    if replacements_made > 0:
        primary_md_path.write_text(raw, encoding="utf-8")
    return replacements_made


def rehydrate_vbpl_primary_markdown(
    bundle_dir: Path,
    docx_path: Path | None = None,
) -> dict[str, int]:
    """Repair inline Base64 images and flattened tables in `01_vbpl` primary Markdown."""
    stats = {"base64_extracted": 0, "flattened_tables_restored": 0}
    counter = [0]

    for md_p in sorted(bundle_dir.rglob("*.md")):
        rel_parts = md_p.relative_to(bundle_dir).parts
        if "sources" in rel_parts or md_p.name in ("bang_so_sanh_thay_doi.md", "index.md"):
            continue
        stats["base64_extracted"] += _extract_inline_base64_in_md(md_p, bundle_dir, counter)

    primary_md = bundle_dir / f"{bundle_dir.name}.md"
    if primary_md.is_file() and docx_path and docx_path.is_file():
        stats["flattened_tables_restored"] += _restore_flattened_tables_in_primary_md(
            primary_md, docx_path
        )

    ensure_minimal_figures_catalog(bundle_dir)
    return stats
