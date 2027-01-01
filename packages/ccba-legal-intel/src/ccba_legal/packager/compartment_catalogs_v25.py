# Copyright (c) 2026 CCBA. All rights reserved.
"""Canonical OKF v2.5 Synchronizers for `figures/`, `templates/`, and `annexes/` Compartments.

Closes GAP-06A across all 4 specialized compartments (ADR-0036, ADR-0040, ADR-0046):
1. `sync_bundle_figures_catalog_v25`: Upgrades `figures_catalog.yaml` to v2.5, assigns
   explicit `role` (`standalone_figure` | `table_cell_sketch` | `inline_asset`), ensures
   1:1 visual cards for `standalone_figure`, and registers 100% of live images in `figures/images/`.
2. `ensure_bundle_templates_frontmatter_v25`: Prepends byte-0 YAML frontmatter on any
   `templates/**/*.md` lacking one while escaping false-positive form link tokens.
3. `write_annexes_catalog_v25`: Generates `annexes/annexes_catalog.json` v2.5 with
   `normative_status`, `sha256`, `clauses_count`, `pdf_page_start/end`, and `referenced_by_clauses`.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from ccba_legal._pdf_span_locator import (
    PdfPageIndex,
    locate_figure_spans_v25,
    locate_pdf_page_spans_v25,
    norm_vi_tokens,
    sort_annex_paths_v25,
)
from ccba_legal.constants import (
    ANNEXES_CATALOG_SCHEMA_VERSION,
    CURRENT_OKF_SPEC,
    FIGURES_CATALOG_SCHEMA_VERSION,
)

_LEADING_YAML_FM_RE = re.compile(r"\A---\r?\n[\s\S]*?\r?\n---\r?\n")
_IMG_FILENAME_REF_RE = re.compile(
    r"figures/images/([A-Za-z0-9_.\-]+\.(?:png|svg|jpg|jpeg|gif|webp|bmp))",
    re.IGNORECASE,
)
_FALSE_NUMERIC_LINK_RE = re.compile(r"(\[[^\]]+\])\(([0-9]{1,2})\)")
_FIG_NOTE_START_RE = re.compile(
    r"^(?:[\*_]*)(?:chú\s+dẫn|chú\s+thích|ghi\s+chú|trong\s+đó)\b",
    re.IGNORECASE,
)


def _harvest_figure_notes_from_md(bundle_dir: Path) -> dict[str, list[str]]:
    """Harvest adjacent `CHÚ DẪN` / `CHÚ THÍCH` / `GHI CHÚ` blocks below figure image embeds."""
    notes_by_img: dict[str, list[str]] = {}
    for md_p in sorted(bundle_dir.rglob("*.md"), key=lambda p: str(p)):
        rel_parts = md_p.relative_to(bundle_dir).parts
        if "sources" in rel_parts or "figures" in rel_parts or md_p.name in ("index.md", "log.md"):
            continue
        lines = md_p.read_text(encoding="utf-8", errors="ignore").splitlines()
        n_lines = len(lines)
        for idx, ln in enumerate(lines):
            imgs = _IMG_FILENAME_REF_RE.findall(ln)
            if not imgs:
                continue
            collected: list[str] = []
            in_note = False
            for j in range(idx + 1, min(n_lines, idx + 92)):
                cur = lines[j].strip()
                if not cur:
                    if in_note and len(collected) >= 1:
                        nxt = lines[j + 1].strip() if j + 1 < n_lines else ""
                        last_is_bare_lbl = bool(
                            _FIG_NOTE_START_RE.match(collected[-1])
                            and len(collected[-1].strip("*_ ")) <= 24
                        )
                        is_legend_item = bool(
                            nxt.endswith(":")
                            or re.match(
                                r"^(?:[-+•*]|\d+\s*[\.\):\-–]|\d+\s+[A-ZÀ-ỸĐ]|[a-z]\s*[\)\-–]|Các\s+|trong\s+đó|[A-Z][0-9a-zA-Z,\-–]{0,6}\s+)",
                                nxt,
                            )
                        )
                        if (
                            not last_is_bare_lbl
                            and not _FIG_NOTE_START_RE.match(nxt)
                            and not is_legend_item
                        ):
                            break
                    continue
                if cur.startswith(("#", "<a ", "---", "![", "|")):
                    break
                if re.match(r"^</?p\b", cur, re.IGNORECASE) and not in_note:
                    continue
                if _FIG_NOTE_START_RE.match(cur):
                    if not in_note and re.match(
                        r"^(?:\*{1,2})?chú\s+thích\s+(?:[2-9]|[1-9]\d+)\b",
                        cur,
                        re.IGNORECASE,
                    ):
                        # Clause-level continuation note (CHÚ THÍCH 2+ whose Note 1 lives above the figure)
                        break
                    in_note = True
                    collected.append(cur)
                elif in_note:
                    if re.match(r"^(?:Hình|Bảng|Điều|Phụ\s+lục)\s+[0-9A-Z]", cur):
                        break
                    collected.append(cur)
                    if len(collected) >= 34:
                        break
                elif re.match(r"^(?:\*{1,2})?Hình\s+[0-9A-Z]", cur, re.IGNORECASE):
                    continue
                else:
                    break
            if collected:
                for fname in imgs:
                    if fname not in notes_by_img or len(collected) > len(notes_by_img[fname]):
                        notes_by_img[fname] = collected
    return notes_by_img


def _dump_yaml_clean_v25(payload: dict[str, Any]) -> str:
    dumper_cls = type(
        "_NoAliasSafeDumper", (yaml.SafeDumper,), {"ignore_aliases": lambda self, data: True}
    )
    return str(yaml.dump(payload, Dumper=dumper_cls, allow_unicode=True, sort_keys=False, indent=2))


def _fig_slug_from_entry(fig: dict[str, Any]) -> str:
    tag = str(fig.get("tag") or fig.get("id") or "").removeprefix("hinh_")
    raw_slug = (
        unicodedata.normalize("NFC", str(fig.get("slug") or fig.get("id") or tag))
        .lower()
        .replace(".", "_")
        .replace("-", "_")
        .replace("đ", "dd")
    )
    return raw_slug.removeprefix("hinh_")


def _resolve_bundle_pdf_index(
    bundle_dir: Path,
    *,
    pdf_path: Path | None = None,
    pdf_origin: str | None = None,
    pdf_index: PdfPageIndex | None = None,
) -> PdfPageIndex | None:
    """Resolve `PdfPageIndex` automatically from `bundle_dir` when not pre-supplied."""
    if pdf_index is not None:
        return pdf_index
    resolved_origin = pdf_origin
    if resolved_origin is None and (bundle_dir / "metadata.yaml").is_file():
        try:
            meta = yaml.safe_load((bundle_dir / "metadata.yaml").read_text(encoding="utf-8")) or {}
            if isinstance(meta, dict):
                resolved_origin = str(meta.get("pdf_origin") or "") or None
        except (OSError, yaml.YAMLError):
            resolved_origin = None
    resolved_pdf = pdf_path
    if resolved_pdf is None:
        sdir = bundle_dir / "sources"
        cands = [
            sdir / f"{bundle_dir.name}.pdf",
            *(
                sorted(p for p in sdir.glob("*.pdf") if "_raw_scan" not in p.name)
                if sdir.is_dir()
                else []
            ),
        ]
        resolved_pdf = next((p for p in cands if p.is_file()), None)
    return PdfPageIndex.from_pdf(resolved_pdf, pdf_origin=resolved_origin)


def sync_bundle_figures_catalog_v25(
    bundle_dir: Path,
    *,
    clauses: list[dict[str, Any]] | None = None,
    tables_list: list[dict[str, Any]] | None = None,
    pdf_index: PdfPageIndex | None = None,
) -> dict[str, Any] | None:
    """Synchronize `figures/figures_catalog.yaml` to OKF v2.5 with role & 1:1 PDF page spans."""
    figures_dir = bundle_dir / "figures"
    if not figures_dir.is_dir():
        return None

    images_dir = figures_dir / "images"
    cards_dir = figures_dir / "cards"
    cat_path = figures_dir / "figures_catalog.yaml"

    existing_cat: dict[str, Any] = {}
    if cat_path.is_file():
        try:
            loaded = yaml.safe_load(cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing_cat = loaded
        except Exception:
            existing_cat = {}

    # Scan live references across Markdown and tables/
    md_refs: dict[str, list[str]] = {}
    table_refs: dict[str, list[str]] = {}
    for md_p in sorted(bundle_dir.rglob("*.md"), key=lambda p: str(p)):
        rel_parts = md_p.relative_to(bundle_dir).parts
        if "sources" in rel_parts or md_p.name in ("index.md", "log.md"):
            continue
        rel_s = str(md_p.relative_to(bundle_dir)).replace("\\", "/")
        for fname in _IMG_FILENAME_REF_RE.findall(
            md_p.read_text(encoding="utf-8", errors="ignore")
        ):
            md_refs.setdefault(fname, [])
            if rel_s not in md_refs[fname]:
                md_refs[fname].append(rel_s)

    tables_dir = bundle_dir / "tables"
    if tables_dir.is_dir():
        for tf in sorted(tables_dir.rglob("*"), key=lambda p: str(p)):
            if not tf.is_file() or tf.suffix.lower() not in (".csv", ".json", ".md"):
                continue
            txt = tf.read_text(encoding="utf-8", errors="ignore")
            for fname in _IMG_FILENAME_REF_RE.findall(txt):
                table_refs.setdefault(fname, [])
                if tf.stem not in table_refs[fname]:
                    table_refs[fname].append(tf.stem)

    raw_list = existing_cat.get("figures")
    fig_items: list[dict[str, Any]] = [
        dict(f) for f in (raw_list if isinstance(raw_list, list) else []) if isinstance(f, dict)
    ]

    resolved_idx = _resolve_bundle_pdf_index(bundle_dir, pdf_index=pdf_index)
    all_pdf_v3: set[str] | None = None
    if resolved_idx is not None and resolved_idx.has_usable_text:
        all_pdf_v3 = set().union(*resolved_idx.norm_3grams) if resolved_idx.norm_3grams else set()

    fig_notes_by_img = _harvest_figure_notes_from_md(bundle_dir)
    registered_images: set[str] = set()
    registered_slugs: set[str] = set()
    for fig in fig_items:
        role = str(fig.get("role") or "standalone_figure").strip()
        fig["role"] = role
        img_rel = str(fig.get("image_relpath") or fig.get("path") or "").replace("\\", "/")
        if img_rel:
            fig["image_relpath"] = img_rel
            registered_images.add(Path(img_rel).name)
        if role == "standalone_figure":
            slug = _fig_slug_from_entry(fig)
            registered_slugs.add(slug)
            tag = str(fig.get("tag") or fig.get("id") or slug).removeprefix("hinh_")
            title = str(fig.get("title") or f"Hình {tag}").strip()
            card_p = cards_dir / f"hinh_{slug}.md"
            json_cards = list(cards_dir.glob(f"fig_{slug}_*.json")) if cards_dir.is_dir() else []
            img_name = Path(img_rel).name if img_rel else f"hinh_{slug}.png"
            notes = fig_notes_by_img.get(img_name, [])
            if notes and slug != "d_1" and "Dạng A (Hình D.1)" in " ".join(notes):
                notes = []
            if notes and all_pdf_v3:
                n_toks = norm_vi_tokens(" ".join(notes))
                n_v3 = [" ".join(n_toks[k : k + 3]) for k in range(max(0, len(n_toks) - 2))]
                if len(n_v3) >= 6 and sum(1 for g in n_v3 if g in all_pdf_v3) == 0:
                    notes = []
            if not card_p.is_file() and not json_cards:
                cards_dir.mkdir(parents=True, exist_ok=True)
                card_md = (
                    f"# Thẻ Thị Giác: Hình {tag} — {title}\n\n"
                    f"- **Mã hình:** `Hình {tag}`\n"
                    f"- **Văn bản:** `{bundle_dir.name}`\n\n"
                    f"![Hình {tag}](../images/{img_name})\n"
                )
                if notes:
                    card_md += "\n## Chú dẫn & Chú thích\n\n" + "\n\n".join(notes) + "\n"
                card_p.write_text(card_md, encoding="utf-8")
            elif card_p.is_file():
                old_card = card_p.read_text(encoding="utf-8")
                cleaned_card = re.sub(
                    r"\n*> \[!NOTE\]\n> \*\*Đặc tả Hình học[^\n]*(?:\n>[^\n]*)*\n*",
                    "\n",
                    old_card,
                )
                cleaned_card = re.sub(
                    r"\n> \*\*CHÚ THÍCH:\*\*[^\n]*\n*",
                    "\n",
                    cleaned_card,
                )
                if not notes and (
                    "Dạng A (Hình D.1)" in cleaned_card
                    or (
                        all_pdf_v3
                        and "## Chú dẫn & Chú thích" in cleaned_card
                        and sum(
                            1
                            for g in (
                                lambda t: [
                                    " ".join(t[k : k + 3]) for k in range(max(0, len(t) - 2))
                                ]
                            )(norm_vi_tokens(cleaned_card.split("## Chú dẫn & Chú thích", 1)[1]))
                            if g in all_pdf_v3
                        )
                        == 0
                    )
                ):
                    cleaned_card = re.sub(
                        r"\n*## Chú dẫn & Chú thích\n[\s\S]*$",
                        "\n",
                        cleaned_card,
                    )
                elif "## Chú dẫn & Chú thích\n" in cleaned_card:
                    head_part, sec_part = cleaned_card.split("## Chú dẫn & Chú thích\n", 1)
                    sec_lns = [x.strip() for x in sec_part.splitlines() if x.strip()]
                    if sec_lns:
                        cleaned_card = (
                            head_part.rstrip()
                            + "\n\n## Chú dẫn & Chú thích\n\n"
                            + "\n\n".join(sec_lns)
                            + "\n"
                        )
                if cleaned_card != old_card:
                    old_card = cleaned_card.rstrip() + "\n"
                    card_p.write_text(old_card, encoding="utf-8")
                if notes:
                    notes_md = "\n\n".join(notes)
                    m_sec = re.search(r"\n## Chú dẫn & Chú thích\n[\s\S]*$", old_card)
                    if m_sec is not None:
                        old_body_lns = [
                            x.strip() for x in m_sec.group(0).splitlines()[2:] if x.strip()
                        ]
                        desired_card = (
                            old_card[: m_sec.start()].rstrip()
                            + "\n\n## Chú dẫn & Chú thích\n\n"
                            + notes_md
                            + "\n"
                        )
                        if len(notes) >= len(old_body_lns) and desired_card != old_card:
                            card_p.write_text(desired_card, encoding="utf-8")
                    elif "## Chú dẫn" not in old_card and "CHÚ DẪN" not in old_card.upper():
                        card_p.write_text(
                            old_card.rstrip() + "\n\n## Chú dẫn & Chú thích\n\n" + notes_md + "\n",
                            encoding="utf-8",
                        )

    # Register any orphaned card files into catalog
    if cards_dir.is_dir():
        for card_f in sorted(cards_dir.glob("*.md"), key=lambda p: p.name):
            c_slug = unicodedata.normalize("NFC", card_f.stem).removeprefix("hinh_")
            if c_slug in registered_slugs:
                continue
            cand_img = next(
                (
                    p
                    for ext in (".png", ".svg", ".jpg", ".jpeg")
                    if images_dir.is_dir() and (p := images_dir / f"hinh_{c_slug}{ext}").is_file()
                ),
                None,
            )
            img_rel_c = f"figures/images/{cand_img.name}" if cand_img else ""
            if cand_img:
                registered_images.add(cand_img.name)
            tag_c = c_slug.replace("_", ".")
            fig_items.append(
                {
                    "figure_id": f"FIG_{bundle_dir.name.upper()}_{c_slug.upper()}",
                    "tag": tag_c,
                    "slug": c_slug,
                    "role": "standalone_figure",
                    "title": f"Hình {tag_c}",
                    "image_relpath": img_rel_c,
                    "has_image": bool(cand_img),
                }
            )
            registered_slugs.add(c_slug)

    # Register all remaining live images in figures/images/* with accurate role
    if images_dir.is_dir():
        for img_f in sorted(images_dir.iterdir(), key=lambda p: p.name):
            if not img_f.is_file() or img_f.name.startswith("."):
                continue
            if img_f.name in registered_images:
                # Dual-format SVG counterpart of already registered PNG is covered if same stem
                continue
            same_stem_reg = any(Path(rn).stem == img_f.stem for rn in registered_images)
            if same_stem_reg and img_f.suffix.lower() == ".svg":
                continue

            fname = img_f.name
            stem_low = img_f.stem.lower()
            is_tbl_sketch = stem_low.startswith("tbl_") or fname in table_refs
            role = "table_cell_sketch" if is_tbl_sketch else "inline_asset"
            entry: dict[str, Any] = {
                "figure_id": f"MEDIA_{stem_low}",
                "tag": img_f.stem,
                "slug": stem_low,
                "role": role,
                "title": (
                    f"Hình phác họa ô bảng ({img_f.stem})"
                    if is_tbl_sketch
                    else f"Hình minh họa nội tuyến ({img_f.stem})"
                ),
                "image_relpath": f"figures/images/{fname}",
                "has_image": True,
            }
            if is_tbl_sketch:
                t_parents = table_refs.get(fname, [])
                if t_parents:
                    entry["parent_table_id"] = t_parents[0]
                else:
                    m_tb = re.match(r"^tbl_(.+)_[0-9a-f]{8,12}$", stem_low)
                    if m_tb:
                        entry["parent_table_id"] = f"bang_{m_tb.group(1)}"
            if fname in md_refs:
                entry["referenced_in"] = md_refs[fname]
            fig_items.append(entry)
            registered_images.add(fname)

    # Populate 1:1 pdf_page_start / pdf_page_end across all figures & supporting media
    resolved_clauses = clauses
    if resolved_clauses is None and (bundle_dir / "clauses.json").is_file():
        try:
            loaded_c = json.loads((bundle_dir / "clauses.json").read_text(encoding="utf-8"))
            if isinstance(loaded_c, list):
                resolved_clauses = [x for x in loaded_c if isinstance(x, dict)]
        except (OSError, json.JSONDecodeError):
            resolved_clauses = []
    resolved_tables = tables_list
    if resolved_tables is None and (bundle_dir / "tables" / "tables_catalog.json").is_file():
        try:
            loaded_t = json.loads(
                (bundle_dir / "tables" / "tables_catalog.json").read_text(encoding="utf-8")
            )
            if isinstance(loaded_t, dict):
                resolved_tables = [x for x in loaded_t.get("tables", []) if isinstance(x, dict)]
        except (OSError, json.JSONDecodeError):
            resolved_tables = []

    fig_spans = locate_figure_spans_v25(
        resolved_idx,
        bundle_dir,
        fig_items,
        resolved_clauses or [],
        resolved_tables or [],
    )
    for fig_obj, (fps, fpe) in zip(fig_items, fig_spans, strict=True):
        if fps is not None:
            fig_obj["pdf_page_start"] = fps
            fig_obj["pdf_page_end"] = fpe
        else:
            fig_obj.setdefault("pdf_page_start", None)
            fig_obj.setdefault("pdf_page_end", None)

    standalone_cnt = sum(
        1 for f in fig_items if f.get("role", "standalone_figure") == "standalone_figure"
    )
    supporting_cnt = len(fig_items) - standalone_cnt

    new_cat: dict[str, Any] = {
        "schema_version": FIGURES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "doc_id": str(existing_cat.get("doc_id") or bundle_dir.name),
    }
    if existing_cat.get("standard"):
        new_cat["standard"] = existing_cat["standard"]
    new_cat["total_figures"] = standalone_cnt
    new_cat["total_supporting_media"] = supporting_cnt
    new_cat["figures"] = fig_items

    rendered = _dump_yaml_clean_v25(new_cat)
    old_txt = cat_path.read_text(encoding="utf-8") if cat_path.is_file() else ""
    if rendered != old_txt:
        cat_path.write_text(rendered, encoding="utf-8")
    return new_cat


def ensure_bundle_templates_frontmatter_v25(bundle_dir: Path, doc_num_str: str) -> int:
    """Ensure every `templates/**/*.md` starts with a byte-0 YAML frontmatter block."""
    from ccba_legal.converters._vbpl_template_helpers import build_template_frontmatter_v25

    templates_dir = bundle_dir / "templates"
    if not templates_dir.is_dir():
        return 0

    cat_by_rel: dict[str, dict[str, Any]] = {}
    cat_p = templates_dir / "templates_catalog.json"
    if cat_p.is_file():
        try:
            loaded = json.loads(cat_p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for item in loaded.get("templates", []):
                    if isinstance(item, dict) and item.get("rel_path"):
                        cat_by_rel[str(item["rel_path"]).replace("\\", "/")] = item
        except (OSError, json.JSONDecodeError):
            pass

    fixed = 0
    for md_p in sorted(templates_dir.rglob("*.md"), key=lambda p: str(p)):
        if md_p.name.lower() == "readme.md":
            continue
        raw = md_p.read_text(encoding="utf-8")
        patched = _FALSE_NUMERIC_LINK_RE.sub(r"\1\\(\2\\)", raw)
        rel_s = str(md_p.relative_to(bundle_dir)).replace("\\", "/")
        meta = cat_by_rel.get(rel_s, {})
        if not _LEADING_YAML_FM_RE.match(patched):
            t_id = str(meta.get("template_id") or md_p.stem)
            code = str(meta.get("code") or md_p.stem)
            title = str(meta.get("title") or md_p.stem)
            app_lbl = str(meta.get("appendix_id") or "").replace("phu_luc_", "Phụ lục ").upper()
            fm = build_template_frontmatter_v25(
                template_id=t_id,
                code=code,
                title=title,
                doc_num_str=doc_num_str,
                appendix_label=app_lbl or "Phụ lục",
            )
            patched = fm + patched.lstrip("\ufeff\r\n")
        if patched != raw:
            md_p.write_text(patched, encoding="utf-8")
            fixed += 1
    return fixed


def write_annexes_catalog_v25(
    bundle_dir: Path,
    *,
    clauses: list[dict[str, Any]] | None = None,
    pdf_path: Path | None = None,
    pdf_origin: str | None = None,
    pdf_index: PdfPageIndex | None = None,
) -> dict[str, Any] | None:
    """Generate canonical OKF v2.5 `annexes/annexes_catalog.json` for `annexes/*.md`."""
    annexes_dir = bundle_dir / "annexes"
    if not annexes_dir.is_dir():
        return None
    annex_files = sort_annex_paths_v25(
        [p for p in annexes_dir.glob("*.md") if p.name.lower() != "readme.md"]
    )
    if not annex_files:
        return None

    clause_list = clauses or []
    rev_refs: dict[str, set[str]] = {}
    clauses_by_rel: dict[str, list[dict[str, Any]]] = {}
    for c in clause_list:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("clause_id") or "")
        s_file = str(c.get("source_file") or "").replace("\\", "/")
        clauses_by_rel.setdefault(s_file, []).append(c)
        adj = c.get("adjacency")
        if isinstance(adj, dict):
            for anx_id in adj.get("annexes") or []:
                if anx_id and cid:
                    rev_refs.setdefault(str(anx_id), set()).add(cid)

    records: list[dict[str, Any]] = []
    fallback_queries: list[tuple[int, str]] = []
    for idx, af in enumerate(annex_files):
        raw = af.read_text(encoding="utf-8")
        digest = hashlib.sha256(af.read_bytes()).hexdigest()
        rel_p = f"annexes/{af.name}"
        body = _LEADING_YAML_FM_RE.sub("", raw, count=1)

        heading_line = ""
        for ln in body.splitlines()[:25]:
            s_ln = ln.strip()
            if s_ln.startswith("#"):
                heading_line = re.sub(r"^#+\s*", "", s_ln).strip()
                break
        m_code = re.match(
            r"^(Phụ\s+lục\s+[IVXLCDM0-9A-ZĐ]+)\b(?:\s*\(([^)]+)\))?(?:\s*[—–\-:]\s*(.*))?$",
            heading_line,
            re.IGNORECASE,
        )
        if m_code:
            code = m_code.group(1).strip()
            status_hint = (m_code.group(2) or "").lower()
            title = (m_code.group(3) or heading_line).strip()
        else:
            m_stem = re.match(r"^phu_luc_([a-z0-9]+)(?:_|$)", af.stem, re.IGNORECASE)
            code = f"Phụ lục {m_stem.group(1).upper()}" if m_stem else af.stem
            status_hint = body[:400].lower()
            title = heading_line or code

        norm_status = "tham_khao" if "tham khảo" in status_hint else "quy_dinh"
        a_clauses = clauses_by_rel.get(rel_p, [])
        p_starts = [
            int(c["pdf_page_start"]) for c in a_clauses if isinstance(c.get("pdf_page_start"), int)
        ]
        p_ends = [
            int(c["pdf_page_end"]) for c in a_clauses if isinstance(c.get("pdf_page_end"), int)
        ]
        p_start = min(p_starts) if p_starts else None
        p_end = max(p_ends) if p_ends else None
        if p_start is None:
            fallback_queries.append((idx, f"{code} {title}\n{body[:1200]}"))

        records.append(
            {
                "annex_id": af.stem,
                "code": code,
                "title": title,
                "normative_status": norm_status,
                "rel_path": rel_p,
                "sha256": digest,
                "clauses_count": len(a_clauses),
                "pdf_page_start": p_start,
                "pdf_page_end": p_end,
                "referenced_by_clauses": sorted(rev_refs.get(af.stem, set())),
            }
        )

    resolved_idx = _resolve_bundle_pdf_index(
        bundle_dir, pdf_path=pdf_path, pdf_origin=pdf_origin, pdf_index=pdf_index
    )
    if fallback_queries and resolved_idx is not None:
        spans = locate_pdf_page_spans_v25(
            None,
            [q for _, q in fallback_queries],
            normalize_fn=lambda s: " ".join(norm_vi_tokens(s)),
            monotonic=True,
            preloaded_pages=resolved_idx.raw_pages,
        )
        for (rec_idx, _), (ps, pe) in zip(fallback_queries, spans, strict=True):
            records[rec_idx]["pdf_page_start"] = ps
            records[rec_idx]["pdf_page_end"] = pe

    # Order annexes by physical PDF page start when out-of-order (e.g. unnumbered cover annex
    # or national annex appearing after lettered ISO annexes), then clamp bleed overlaps (COND-05).
    if any(
        isinstance(records[i].get("pdf_page_start"), int)
        and isinstance(records[i + 1].get("pdf_page_start"), int)
        and int(records[i]["pdf_page_start"]) > int(records[i + 1]["pdf_page_start"])
        for i in range(len(records) - 1)
    ):
        indexed = list(enumerate(records))
        indexed.sort(
            key=lambda pair: (
                pair[1].get("pdf_page_start") is None,
                int(pair[1]["pdf_page_start"])
                if isinstance(pair[1].get("pdf_page_start"), int)
                else 0,
                pair[0],
            )
        )
        records = [rec for _, rec in indexed]

    for i in range(len(records) - 1):
        curr_s = records[i].get("pdf_page_start")
        curr_e = records[i].get("pdf_page_end")
        if not (isinstance(curr_s, int) and isinstance(curr_e, int)):
            continue
        nxt_s = next(
            (
                records[j]["pdf_page_start"]
                for j in range(i + 1, len(records))
                if isinstance(records[j].get("pdf_page_start"), int)
            ),
            None,
        )
        if nxt_s is not None and curr_e >= nxt_s:
            nxt_code = str(records[i + 1].get("code") or "")
            m_nc = re.search(r"([IVXLCDM0-9A-ZĐ]+)\s*$", nxt_code, re.IGNORECASE)
            top_brk = bool(
                resolved_idx is not None
                and nxt_s > curr_s
                and 1 <= nxt_s <= resolved_idx.total_pages
                and m_nc
                and re.search(
                    rf"\b(?:phụ\s+lục|ph[uưt][a-z]?\s+l[uư][cç])\s+{re.escape(m_nc.group(1))}\b",
                    resolved_idx.raw_pages[nxt_s - 1][:260],
                    re.IGNORECASE,
                )
            )
            records[i]["pdf_page_end"] = max(curr_s, (nxt_s - 1) if top_brk else min(curr_e, nxt_s))

    payload: dict[str, Any] = {
        "schema_version": ANNEXES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "doc_id": bundle_dir.name,
        "total_annexes": len(records),
        "annexes": records,
    }
    out_p = annexes_dir / "annexes_catalog.json"
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    old_txt = out_p.read_text(encoding="utf-8") if out_p.is_file() else ""
    if rendered != old_txt:
        out_p.write_text(rendered, encoding="utf-8")
    return payload
