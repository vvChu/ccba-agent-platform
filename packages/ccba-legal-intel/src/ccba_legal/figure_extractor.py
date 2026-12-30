# Copyright (c) 2026 CCBA. All rights reserved.
"""Universal Technical Figure Extractor & Spatial Knowledge Cataloger (OKF v2.2 - ADR 0030 / ADR 0031)."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any

import yaml
from docx import Document

from ccba_legal._figure_zone_helpers import (
    assert_safe_bundle_target,
    collect_contiguous_figure_zone,
    parse_table_figures,
    render_figure_zone_png,
)
from ccba_legal.constants import (
    CURRENT_OKF_SPEC,
    FIGURES_CATALOG_SCHEMA_VERSION,
)

__all__ = [
    "assert_safe_bundle_target",
    "collect_contiguous_figure_zone",
    "extract_docx_figures",
    "extract_technical_figures",
    "load_bundle_figures_overrides",
    "parse_table_figures",
    "prune_orphaned_figures",
    "render_figure_zone_png",
    "render_markdown_figure_card",
    "scan_and_prune_orphan_figures",
]


def load_bundle_figures_overrides(bundle_dir: Path) -> dict[str, dict[str, Any]]:
    """Load bundle-level figure metadata overrides from `figures_override.yaml` if present."""
    override_file = bundle_dir / "figures_override.yaml"
    if not override_file.exists():
        return {}
    try:
        data = yaml.safe_load(override_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def extract_docx_figures(
    docx_path: str | Path, output_dir: str | Path, standard_name: str | None = None
) -> dict[str, Any]:
    """Extract all technical figures from DOCX and build OKF figures catalog."""
    docx_p = Path(docx_path)
    out_p = Path(output_dir)
    figures_dir = out_p if out_p.name == "figures" else out_p / "figures"
    bundle_dir = figures_dir.parent if figures_dir.parent.exists() else figures_dir
    images_dir = figures_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    fig_overrides = load_bundle_figures_overrides(bundle_dir)
    std_name = standard_name or docx_p.stem.upper().replace("_", " ")

    doc = Document(str(docx_p))
    rels = doc.part.rels
    body_elems = doc.element.body[:]

    p_to_b: dict[int, int] = {}
    p_counter = 0
    for b_idx, el in enumerate(body_elems):
        if el.tag.endswith("p"):
            p_to_b[p_counter] = b_idx
            p_counter += 1

    # 1. Identify all Figure captions
    current_annex = "MAIN"
    fig_items: list[dict[str, Any]] = []
    for idx, p in enumerate(doc.paragraphs):
        text = p.text.strip()
        m_annex = re.search(r"PHỤ\s+LỤC\s+([A-Za-z0-9Đđ]+)", text, re.IGNORECASE)
        if m_annex:
            current_annex = m_annex.group(1).upper()
        m = re.match(
            r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\s*[\-–—:]\s*(.+)$", text
        )
        if not m:
            m = re.match(
                r"^(?:Hình|HÌNH)\s+([0-9A-Za-zĐđ]+(?:\.[0-9A-Za-zĐđ]+)*)\.\s+([A-ZÀ-Ỹ0-9].+)$", text
            )
        if m:
            fig_tag = m.group(1).strip()
            fig_title = m.group(2).strip()
            fig_items.append(
                {
                    "p_idx": idx,
                    "tag": fig_tag,
                    "title": fig_title,
                    "slug": fig_tag.lower().replace("đ", "dd").replace(".", "_").replace("-", "_"),
                    "annex": current_annex,
                }
            )

    existing_tags = {item["tag"] for item in fig_items}
    for o_tag, o_val in fig_overrides.items():
        str_tag = str(o_tag)
        if str_tag not in existing_tags and isinstance(o_val, dict) and "title" in o_val:
            f_slug = str_tag.lower().replace("đ", "dd").replace(".", "_").replace("-", "_")
            fig_items.append(
                {
                    "p_idx": o_val.get("p_idx", -1),
                    "tag": str_tag,
                    "title": o_val["title"],
                    "slug": f_slug,
                    "media": o_val.get("media"),
                    "annex": o_val.get("annex", "MAIN"),
                }
            )

    fig_items.sort(key=lambda x: (0 if x["p_idx"] >= 0 else 1, x["p_idx"], x["tag"]))

    # 2. Extract media images from docx zip
    catalog_entries: list[dict[str, Any]] = []
    cards_dir = figures_dir / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)
    images_dir = figures_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(docx_p) as z:
        media_list = sorted([f for f in z.namelist() if f.startswith("word/media/")])

        # Extract raster media files only (protecting against stray .wmf/.emf binaries)
        allowed_raster_exts = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"}
        for media_path in media_list:
            fname = Path(media_path).name
            if Path(fname).suffix.lower() in allowed_raster_exts:
                target_file = images_dir / fname
                if not target_file.exists():
                    target_file.write_bytes(z.read(media_path))

        if fig_items:
            consumed_media: set[str] = set()
            consumed_rids: set[str] = set()
            for _i, item in enumerate(fig_items):
                f_idx = item["p_idx"]
                f_tag = item["tag"]
                f_title = item["title"]
                f_slug = item["slug"]
                out_filename = f"hinh_{f_slug}.png"
                out_img_path = images_dir / out_filename
                entry_source_media: list[str] = []
                entry_source_rids: list[str] = []

                if item.get("media"):
                    media_path = item["media"]
                    if not media_path.startswith("word/"):
                        media_path = f"word/{media_path}"
                    if media_path in z.namelist():
                        data = z.read(media_path)
                        out_img_path.write_bytes(data)
                        rel_m = media_path.replace("word/", "")
                        consumed_media.add(rel_m)
                        entry_source_media.append(f"word/{rel_m}")
                        for r_k, r_obj in rels.items():
                            if str(r_obj.target_ref).lstrip("/") == rel_m:
                                consumed_rids.add(r_k)
                                entry_source_rids.append(r_k)
                elif f_idx >= 0:
                    b_f_idx = p_to_b.get(f_idx, f_idx)
                    zone_items, _lead = collect_contiguous_figure_zone(
                        body_elems, b_f_idx, rels, z, fig_tag=f_tag
                    )
                    unconsumed_zone = [
                        (rid, full_m, sub_cap)
                        for rid, full_m, sub_cap in zone_items
                        if full_m.removeprefix("word/") not in consumed_media
                    ]
                    if unconsumed_zone and render_figure_zone_png(unconsumed_zone, z, out_img_path):
                        for rid, full_m, _sub_cap in unconsumed_zone:
                            rel_m = full_m.removeprefix("word/")
                            consumed_media.add(rel_m)
                            entry_source_media.append(full_m)
                            consumed_rids.add(rid)
                            if rid not in entry_source_rids:
                                entry_source_rids.append(rid)
                            for r_k, r_obj in rels.items():
                                if str(r_obj.target_ref).lstrip("/") == rel_m:
                                    consumed_rids.add(r_k)
                                    if r_k not in entry_source_rids:
                                        entry_source_rids.append(r_k)

                # Build metadata
                annex = (
                    item.get("annex")
                    if item.get("annex") != "MAIN"
                    else (f_tag[0] if f_tag[0].isalpha() else "MAIN")
                )
                geom = fig_overrides.get(f_tag, {})
                if isinstance(geom, dict) and "geometry_rules" in geom:
                    geom = geom["geometry_rules"]

                entry: dict[str, Any] = {
                    "figure_id": f"FIG_{f_slug.upper()}",
                    "slug": f_slug,
                    "tag": f_tag,
                    "title": f_title,
                    "annex": annex,
                    "anchor": f"hinh-{f_slug}",
                    "image_relpath": f"figures/images/{out_filename}",
                    "has_image": out_img_path.exists(),
                }
                if geom:
                    entry["geometry_rules"] = geom
                if entry_source_media:
                    entry["source_media"] = sorted(set(entry_source_media))
                if entry_source_rids:
                    entry["source_rids"] = sorted(set(entry_source_rids))

                catalog_entries.append(entry)
                card_content = render_markdown_figure_card(entry, for_card_file=True)
                (cards_dir / f"hinh_{f_slug}.md").write_text(card_content, encoding="utf-8")
        else:
            # Document has no captioned figures. Do not fabricate uncaptioned media as numbered figure cards.
            pass

    # 3. Write figures_catalog.yaml
    manifest = {
        "schema_version": FIGURES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "standard": std_name,
        "total_figures": len(catalog_entries),
        "figures": catalog_entries,
    }
    catalog_path = figures_dir / "figures_catalog.yaml"
    with open(catalog_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(manifest, f, allow_unicode=True, sort_keys=False, indent=2)

    # 4. Auto-prune orphaned extraction artifacts (Zero-Orphan Policy - ADR 0036)
    scan_and_prune_orphan_figures(bundle_dir, prune=True)

    if fig_items:
        manifest["excluded_media_paths"] = sorted(f"word/{m}" for m in consumed_media)
        manifest["excluded_rids"] = sorted(consumed_rids)
    else:
        manifest["excluded_media_paths"] = []
        manifest["excluded_rids"] = []
    return manifest


def render_markdown_figure_card(
    fig_entry: dict[str, Any],
    *,
    for_card_file: bool = False,
    rel_prefix: str = "",
) -> str:
    """Render standardized Markdown Figure Card with anchor and geometric callouts."""
    tag = fig_entry["tag"]
    title = fig_entry["title"]
    anchor = fig_entry["anchor"]
    img_path = str(fig_entry["image_relpath"]).replace("\\", "/")
    if for_card_file and img_path.startswith("figures/images/"):
        img_path = "../images/" + img_path.removeprefix("figures/images/")
    elif rel_prefix and not img_path.startswith(("../", "/")):
        img_path = rel_prefix + img_path
    geom = fig_entry.get("geometry_rules", {})

    lines: list[str] = [
        f'\n<a id="{anchor}"></a>\n',
        f'<p align="center">\n\n![Hình {tag}]({img_path})\n\n</p>\n',
        f'<p align="center"><strong>Hình {tag} — {title}</strong></p>\n',
    ]

    if geom:
        callout_lines = ["> [!NOTE]", "> **Đặc tả Hình học & Tham chiếu Khí động:**"]
        if "description" in geom:
            callout_lines.append(f"> \\- **Phạm vi:** {geom['description']}")
        if "parameters" in geom:
            callout_lines.append(f"> \\- **Thông số cơ sở:** {', '.join(geom['parameters'])}")
        if "zones" in geom:
            callout_lines.append("> \\- **Phân vùng khí động:**")
            for z in geom["zones"]:
                callout_lines.append(f"> &nbsp;&nbsp;+ {z}")
        if "related_tables" in geom:
            table_links = [
                f"[{t}](#bang-bang-{t.lower().replace('.', '-')})" for t in geom["related_tables"]
            ]
            callout_lines.append(f"> \\- **Bảng tra liên kết:** {', '.join(table_links)}")

        lines.append("\n".join(callout_lines) + "\n")

    return "\n".join(lines) + "\n"


def scan_and_prune_orphan_figures(bundle_dir: Path, prune: bool = False) -> dict[str, Any]:
    """Scan figures/images in bundle and identify/prune unreferenced orphan images (ADR 0036)."""
    figures_dir = bundle_dir / "figures"
    images_dir = figures_dir / "images"
    if (
        bundle_dir.is_symlink()
        or figures_dir.is_symlink()
        or images_dir.is_symlink()
        or not images_dir.exists()
    ):
        return {
            "active": [],
            "orphaned": [],
            "pruned_count": 0,
            "pruned_bytes": 0,
            "total_files": 0,
        }

    bundle_resolved = bundle_dir.resolve()
    all_images = sorted(
        p
        for p in images_dir.glob("*.*")
        if not p.is_symlink() and p.resolve().is_relative_to(bundle_resolved)
    )
    disk_names = {img.name: img for img in all_images}

    referenced: set[str] = set()

    # 1. In Markdown files
    for md_f in list(bundle_dir.rglob("*.md")):
        if "sources" not in md_f.parts:
            try:
                txt = md_f.read_text(encoding="utf-8")
                for m in re.findall(r"!\[[^\]]*\]\([^)]*images/([^)\s]+)\)", txt):
                    referenced.add(Path(m).name)
                for m in re.findall(
                    r"<img\b[^>]*src=[\"'][^\"']*images/([^\"'\s>]+)[\"']", txt, re.IGNORECASE
                ):
                    referenced.add(Path(m).name)
            except Exception:
                pass

    # 2. In cards/*.json and cards/*.md
    cards_dir = figures_dir / "cards"
    if cards_dir.exists():
        for card_f in list(cards_dir.glob("*.json")) + list(cards_dir.glob("*.md")):
            try:
                txt = card_f.read_text(encoding="utf-8")
                for m in re.findall(r'"image":\s*"([^"]+)"', txt):
                    referenced.add(Path(m).name)
                for m in re.findall(r"!\[[^\]]*\]\([^)]*images/([^)\s]+)\)", txt):
                    referenced.add(Path(m).name)
            except Exception:
                pass

    # 3. In catalogs
    for cat_f in [bundle_dir / "figures_override.yaml", figures_dir / "figures_catalog.yaml"]:
        if cat_f.exists():
            try:
                txt = cat_f.read_text(encoding="utf-8")
                for m in re.findall(r"image_path:\s*\"?([^\s\"]+)\"?", txt):
                    referenced.add(Path(m).name)
                for m in re.findall(r"image_relpath:\s*\"?([^\s\"]+)\"?", txt):
                    referenced.add(Path(m).name)
            except Exception:
                pass

    # 4. In tables/ (CSV/JSON `[Sơ đồ: figures/images/tbl_*.png]` & tables_catalog.json)
    tables_dir = bundle_dir / "tables"
    if tables_dir.is_dir() and not tables_dir.is_symlink():
        for tbl_f in sorted(tables_dir.rglob("*")):
            if tbl_f.is_file() and not tbl_f.is_symlink() and tbl_f.suffix in (".csv", ".json"):
                try:
                    txt = tbl_f.read_text(encoding="utf-8", errors="ignore")
                    for m in re.findall(
                        r"images/([A-Za-z0-9_.\-]+\.(?:png|svg|jpg|jpeg|webp))",
                        txt,
                        re.IGNORECASE,
                    ):
                        referenced.add(Path(m).name)
                except OSError:
                    pass

    active = sorted(referenced.intersection(disk_names.keys()))
    orphaned = sorted(disk_names.keys() - referenced)
    pruned_count = 0
    pruned_bytes = 0

    if prune and orphaned:
        for name in orphaned:
            p = disk_names[name]
            if p.is_symlink() or not p.resolve().is_relative_to(bundle_resolved):
                continue
            pruned_bytes += p.stat().st_size
            try:
                p.unlink()
                pruned_count += 1
            except Exception:
                pass

    return {
        "active": active,
        "orphaned": orphaned,
        "pruned_count": pruned_count,
        "pruned_bytes": pruned_bytes,
        "total_files": len(all_images),
    }


# Public Alias
extract_technical_figures = extract_docx_figures
prune_orphaned_figures = scan_and_prune_orphan_figures
