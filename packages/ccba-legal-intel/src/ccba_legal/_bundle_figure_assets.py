# Copyright (c) 2026 CCBA. All rights reserved.
"""Deterministic Symlink-Safe Figure Asset Retriever for `LegalKnowledgeEngine` (OKF v2.5).

Implements `get_figure_asset` with two-tier CWE-22 symlink containment, zero absolute
host-path (`bundle_path`) leakage, and role-aware visual card loading (`standalone_figure`
vs `table_cell_sketch` / `inline_asset`).
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ccba_legal._bundle_assets import assert_safe_contained_path

if TYPE_CHECKING:
    from ccba_legal.engine import LegalKnowledgeEngine

SAFE_FIGURE_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_.\-đĐ]+$")


def validate_safe_figure_id(raw_id: str) -> str:
    """Validate `figure_id` against traversal tokens and illegal path separators."""
    cleaned = unicodedata.normalize("NFC", raw_id).strip()
    if (
        not cleaned
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or not SAFE_FIGURE_ID_PATTERN.match(cleaned)
    ):
        raise ValueError(f"Path traversal detected in figure_id: '{raw_id}'")
    return cleaned


def _norm_fig_key(raw: str) -> str:
    s = unicodedata.normalize("NFC", raw).strip().lower()
    for ext in (".md", ".json", ".png", ".svg", ".jpg", ".jpeg"):
        if s.endswith(ext):
            s = s[: -len(ext)]
    s = s.replace("đ", "dd").replace(".", "_").replace("-", "_")
    return s.removeprefix("hinh_")


def get_figure_asset(
    engine: LegalKnowledgeEngine,
    doc_id: str,
    figure_id: str,
) -> dict[str, Any] | None:
    """Retrieve figure catalog metadata and visual card Markdown/JSON from `figures/`."""
    from ccba_legal._bundle_assets import validate_safe_asset_id

    validate_safe_asset_id(doc_id, "doc_id")
    clean_fid = validate_safe_figure_id(figure_id)

    bundle_dir = engine.find_bundle_dir(doc_id)
    if not bundle_dir:
        return None
    if bundle_dir.is_symlink():
        raise ValueError(f"Symlink bundle directory rejected: '{doc_id}'")

    figures_dir = bundle_dir / "figures"
    if figures_dir.is_symlink():
        raise ValueError("Symlink figures compartment rejected")
    if not figures_dir.is_dir():
        return None

    probe_key = _norm_fig_key(clean_fid)
    probe_upper = clean_fid.upper()

    matched_entry: dict[str, Any] | None = None
    cat_path = figures_dir / "figures_catalog.yaml"
    if cat_path.is_symlink():
        raise ValueError("Symlink figures_catalog.yaml rejected")
    if cat_path.is_file():
        safe_cat = assert_safe_contained_path(cat_path, bundle_dir)
        try:
            loaded = yaml.safe_load(safe_cat.read_text(encoding="utf-8"))
            items = loaded.get("figures", []) if isinstance(loaded, dict) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                f_id = str(item.get("figure_id") or item.get("id") or "")
                tag = str(item.get("tag") or "")
                slug = str(item.get("slug") or "")
                anchor = str(item.get("anchor") or "")
                img_stem = Path(str(item.get("image_relpath") or "")).stem
                if f_id.upper() == probe_upper or probe_key in {
                    _norm_fig_key(f_id),
                    _norm_fig_key(tag),
                    _norm_fig_key(slug),
                    _norm_fig_key(anchor),
                    _norm_fig_key(img_stem),
                }:
                    matched_entry = item
                    break
        except Exception:
            matched_entry = None

    cards_dir = figures_dir / "cards"
    if cards_dir.is_symlink():
        raise ValueError("Symlink figures/cards directory rejected")

    card_content = ""
    card_rel = ""
    slug_probe = (
        _norm_fig_key(
            str((matched_entry or {}).get("slug") or (matched_entry or {}).get("tag") or clean_fid)
        )
        or probe_key
    )
    if cards_dir.is_dir():
        cand_md = cards_dir / f"hinh_{slug_probe}.md"
        if cand_md.is_symlink():
            raise ValueError(f"Symlink figure card rejected: '{cand_md.name}'")
        if cand_md.is_file():
            safe_card = assert_safe_contained_path(cand_md, bundle_dir)
            card_content = safe_card.read_text(encoding="utf-8")
            card_rel = str(safe_card.relative_to(bundle_dir.resolve())).replace("\\", "/")
        else:
            for j_cand in sorted(cards_dir.glob(f"fig_{slug_probe}_*.json"), key=lambda p: p.name):
                safe_j = assert_safe_contained_path(j_cand, bundle_dir)
                card_content = safe_j.read_text(encoding="utf-8")
                card_rel = str(safe_j.relative_to(bundle_dir.resolve())).replace("\\", "/")
                break

    if matched_entry is None and not card_content:
        return None

    img_rel = str((matched_entry or {}).get("image_relpath") or "").replace("\\", "/").lstrip("/")
    if img_rel:
        cand_img = bundle_dir / img_rel
        assert_safe_contained_path(cand_img, bundle_dir)

    role = str((matched_entry or {}).get("role") or "standalone_figure")
    return {
        "doc_id": bundle_dir.name,
        "figure_id": str((matched_entry or {}).get("figure_id") or f"hinh_{slug_probe}"),
        "tag": str((matched_entry or {}).get("tag") or slug_probe),
        "role": role,
        "title": str((matched_entry or {}).get("title") or f"Hình {slug_probe}"),
        "image_relpath": img_rel,
        "card_relpath": card_rel,
        "parent_table_id": (matched_entry or {}).get("parent_table_id"),
        "referenced_in": (matched_entry or {}).get("referenced_in", []),
        "content": card_content,
    }
