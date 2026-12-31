# Copyright (c) 2026 CCBA. All rights reserved.
"""Deterministic Symlink-Safe Bundle Asset Seams for `LegalKnowledgeEngine` (OKF v2.5 / ADR 0046).

Extracted from `engine.py` to stay under the 800-LOC Hub module ceiling while enforcing:
- `SAFE_IDENTIFIER_PATTERN` validation and `".."` / slash rejection (CWE-22 Tier 1).
- Per-segment `is_symlink()` rejection and `resolve().is_relative_to(bundle_dir.resolve())`
  containment before reading any file (CWE-22 Tier 2 / `sec-mcp-symlink-containment`).
- Zero absolute host path (`bundle_path`) leakage in returned asset payloads.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ccba_legal.packager.slug_utils import sanitize_slug

if TYPE_CHECKING:
    from ccba_legal.engine import LegalKnowledgeEngine

SAFE_ASSET_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-]+$")


def validate_safe_asset_id(raw_id: str, field_name: str) -> str:
    """Validate an identifier against `SAFE_ASSET_ID_PATTERN` and reject traversal tokens."""
    cleaned = raw_id.strip()
    if (
        not cleaned
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or not SAFE_ASSET_ID_PATTERN.match(cleaned)
    ):
        raise ValueError(f"Path traversal detected in {field_name}: '{raw_id}'")
    return cleaned


def assert_safe_contained_path(target_path: Path, bundle_dir: Path) -> Path:
    """Reject symlinks along `bundle_dir -> target_path` and verify `is_relative_to` containment."""
    if bundle_dir.is_symlink():
        raise ValueError(
            f"Path traversal / symlink rejected on bundle directory: '{bundle_dir.name}'"
        )
    bundle_resolved = bundle_dir.resolve()

    # Check every path component from bundle_dir down to target_path before resolving
    try:
        rel_parts = target_path.relative_to(bundle_dir).parts
    except ValueError as exc:
        raise ValueError(
            f"Path traversal detected: '{target_path.name}' outside bundle '{bundle_dir.name}'"
        ) from exc

    cursor = bundle_dir
    for part in rel_parts:
        if part in ("", ".", ".."):
            raise ValueError(f"Path traversal segment '{part}' rejected")
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"Symlink asset rejected inside bundle: '{part}'")

    resolved = target_path.resolve()
    if not resolved.is_relative_to(bundle_resolved):
        raise ValueError(
            f"Path traversal detected: resolved asset outside bundle '{bundle_dir.name}'"
        )
    return resolved


def enrich_clause_with_v25_context(
    engine: LegalKnowledgeEngine,
    doc_id: str,
    bundle_data: dict[str, Any],
    clause_payload: dict[str, Any],
) -> dict[str, Any]:
    """Attach OKF v2.5 `breadcrumb`, `pdf_page_start/end`, `adjacency`, and lifecycle warning."""
    canonical_id = str(clause_payload.get("clause_id") or "")
    matched_node = next(
        (
            c
            for c in bundle_data.get("clauses", [])
            if isinstance(c, dict) and canonical_id in (c.get("clause_id"), c.get("anchor"))
        ),
        None,
    )
    if matched_node is not None:
        clause_payload["breadcrumb"] = matched_node.get("breadcrumb", "")
        clause_payload["pdf_page_start"] = matched_node.get("pdf_page_start")
        clause_payload["pdf_page_end"] = matched_node.get("pdf_page_end")
        clause_payload["adjacency"] = matched_node.get(
            "adjacency",
            {
                "tables": [],
                "templates": [],
                "annexes": [],
                "formulas": [],
                "figures": [],
                "internal_refs": [],
                "external_refs": [],
            },
        )
        if isinstance(clause_payload["adjacency"], dict):
            clause_payload["adjacency"].setdefault("annexes", [])
            clause_payload["adjacency"].setdefault("formulas", [])
            clause_payload["adjacency"].setdefault("figures", [])
    else:
        clause_payload.setdefault("breadcrumb", "")
        clause_payload.setdefault("pdf_page_start", None)
        clause_payload.setdefault("pdf_page_end", None)
        clause_payload.setdefault(
            "adjacency",
            {
                "tables": [],
                "templates": [],
                "annexes": [],
                "formulas": [],
                "figures": [],
                "internal_refs": [],
                "external_refs": [],
            },
        )

    meta = bundle_data.get("metadata") or {}
    lookup_id = str(meta.get("id") or meta.get("document_number") or doc_id)
    lifecycle = engine.registry_mgr.get_lifecycle(lookup_id)
    if isinstance(lifecycle, dict):
        clause_payload["status"] = lifecycle.get("status", meta.get("status", "ACTIVE"))
        if lifecycle.get("warning"):
            clause_payload["lifecycle_warning"] = str(lifecycle["warning"])
    return clause_payload


def get_table_asset(
    engine: LegalKnowledgeEngine,
    doc_id: str,
    table_id: str,
    fmt: str = "markdown",
    *,
    csv_to_markdown_fn: Any,
) -> str | None:
    """Extract table data in `'markdown'`, `'csv'`, or `'json'` format with symlink containment."""
    validate_safe_asset_id(doc_id, "doc_id")
    lower_tid = table_id.lower()
    if lower_tid.endswith(".csv") or lower_tid.endswith(".json"):
        clean_tid = table_id.rsplit(".", 1)[0]
    else:
        clean_tid = table_id
    validate_safe_asset_id(clean_tid, "table_id")

    fmt_norm = fmt.strip().lower()
    if fmt_norm not in ("markdown", "csv", "json"):
        raise ValueError(f"Unsupported table format '{fmt}'; expected markdown, csv, or json.")

    bundle_dir = engine.find_bundle_dir(doc_id)
    if not bundle_dir:
        return None
    if bundle_dir.is_symlink():
        raise ValueError(f"Symlink bundle directory rejected: '{doc_id}'")

    ext = "json" if fmt_norm == "json" else "csv"
    sub_folder = "json" if fmt_norm == "json" else "csv"
    cand_names = [
        f"{clean_tid}.{ext}",
        f"{clean_tid.replace('-', '_')}.{ext}",
        f"{clean_tid.replace('_', '-')}.{ext}",
    ]
    candidates: list[Path] = []
    for sub_dir in (bundle_dir / "tables" / sub_folder, bundle_dir / "tables"):
        if not sub_dir.is_symlink() and sub_dir.is_dir():
            candidates.extend(sub_dir / name for name in cand_names)

    target_file: Path | None = None
    for cand in candidates:
        if cand.is_symlink():
            raise ValueError(f"Symlink table asset rejected: '{cand.name}'")
        if cand.is_file():
            target_file = assert_safe_contained_path(cand, bundle_dir)
            break

    if target_file is None:
        return None

    try:
        raw_text = target_file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raw_text = target_file.read_text(encoding="utf-8", errors="replace")

    if fmt_norm in ("csv", "json"):
        return raw_text
    return str(csv_to_markdown_fn(raw_text))


def get_template_asset(
    engine: LegalKnowledgeEngine,
    doc_id: str,
    template_id: str,
) -> dict[str, Any] | None:
    """Retrieve an atomic form template Markdown + metadata with strict symlink containment."""
    validate_safe_asset_id(doc_id, "doc_id")
    clean_tpl_id = template_id[:-3] if template_id.lower().endswith(".md") else template_id
    validate_safe_asset_id(clean_tpl_id, "template_id")

    bundle_dir = engine.find_bundle_dir(doc_id)
    if not bundle_dir:
        return None
    if bundle_dir.is_symlink():
        raise ValueError(f"Symlink bundle directory rejected: '{doc_id}'")

    templates_dir = bundle_dir / "templates"
    if templates_dir.is_symlink():
        raise ValueError("Symlink templates compartment rejected")
    if not templates_dir.is_dir():
        return None

    norm_probe = clean_tpl_id.lower().replace("-", "_")
    matched_entry: dict[str, Any] | None = None
    cat_path = templates_dir / "templates_catalog.json"
    if cat_path.is_symlink():
        raise ValueError("Symlink templates_catalog.json rejected")
    if cat_path.is_file():
        safe_cat = assert_safe_contained_path(cat_path, bundle_dir)
        try:
            loaded = json.loads(safe_cat.read_text(encoding="utf-8"))
            items = loaded.get("templates", []) if isinstance(loaded, dict) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                t_id = str(item.get("template_id") or "").lower()
                rel_stem = Path(str(item.get("rel_path") or "")).stem.lower()
                code_slug = sanitize_slug(str(item.get("code") or ""), max_len=24)
                if norm_probe in (t_id, rel_stem, code_slug) or rel_stem.startswith(
                    f"{norm_probe}_"
                ):
                    matched_entry = item
                    break
        except (OSError, json.JSONDecodeError):
            matched_entry = None

    target_md: Path | None = None
    if matched_entry and matched_entry.get("rel_path"):
        rel_str = str(matched_entry["rel_path"]).replace("\\", "/").lstrip("/")
        cand = bundle_dir / rel_str
        safe_md = assert_safe_contained_path(cand, bundle_dir)
        if safe_md.is_file():
            target_md = safe_md

    if target_md is None:
        for md_cand in sorted(templates_dir.rglob("*.md"), key=lambda p: str(p)):
            safe_md = assert_safe_contained_path(md_cand, bundle_dir)
            stem_low = safe_md.stem.lower()
            if stem_low == norm_probe or stem_low.startswith(f"{norm_probe}_"):
                target_md = safe_md
                break

    if target_md is None:
        return None

    rel_out = str(target_md.relative_to(bundle_dir.resolve())).replace("\\", "/")
    return {
        "doc_id": bundle_dir.name,
        "template_id": str((matched_entry or {}).get("template_id") or target_md.stem),
        "code": str((matched_entry or {}).get("code") or target_md.stem),
        "title": str((matched_entry or {}).get("title") or target_md.stem),
        "appendix_id": (matched_entry or {}).get("appendix_id"),
        "rel_path": rel_out,
        "pdf_page_start": (matched_entry or {}).get("pdf_page_start"),
        "pdf_page_end": (matched_entry or {}).get("pdf_page_end"),
        "referenced_by_clauses": (matched_entry or {}).get("referenced_by_clauses", []),
        "content": target_md.read_text(encoding="utf-8"),
    }


def get_annex_asset(
    engine: LegalKnowledgeEngine,
    doc_id: str,
    annex_id: str,
) -> dict[str, Any] | None:
    """Retrieve a normative/technical annex Markdown from `annexes/` with strict symlink containment."""
    validate_safe_asset_id(doc_id, "doc_id")
    clean_anx_id = annex_id[:-3] if annex_id.lower().endswith(".md") else annex_id
    validate_safe_asset_id(clean_anx_id, "annex_id")

    bundle_dir = engine.find_bundle_dir(doc_id)
    if not bundle_dir:
        return None
    if bundle_dir.is_symlink():
        raise ValueError(f"Symlink bundle directory rejected: '{doc_id}'")

    annexes_dir = bundle_dir / "annexes"
    if annexes_dir.is_symlink():
        raise ValueError("Symlink annexes compartment rejected")
    if not annexes_dir.is_dir():
        return None

    norm_probe = clean_anx_id.lower().replace("-", "_")
    matched_entry: dict[str, Any] | None = None
    cat_path = annexes_dir / "annexes_catalog.json"
    if cat_path.is_symlink():
        raise ValueError("Symlink annexes_catalog.json rejected")
    if cat_path.is_file():
        safe_cat = assert_safe_contained_path(cat_path, bundle_dir)
        try:
            loaded = json.loads(safe_cat.read_text(encoding="utf-8"))
            items = loaded.get("annexes", []) if isinstance(loaded, dict) else []
            for item in items:
                if not isinstance(item, dict):
                    continue
                a_id = str(item.get("annex_id") or "").lower()
                code_slug = sanitize_slug(str(item.get("code") or ""), max_len=24)
                if norm_probe in (a_id, code_slug) or a_id.startswith(f"{norm_probe}_"):
                    matched_entry = item
                    break
        except (OSError, json.JSONDecodeError):
            matched_entry = None

    target_md: Path | None = None
    if matched_entry and matched_entry.get("rel_path"):
        rel_str = str(matched_entry["rel_path"]).replace("\\", "/").lstrip("/")
        safe_md = assert_safe_contained_path(bundle_dir / rel_str, bundle_dir)
        if safe_md.is_file():
            target_md = safe_md

    if target_md is None:
        for md_cand in sorted(annexes_dir.glob("*.md"), key=lambda p: p.name):
            safe_md = assert_safe_contained_path(md_cand, bundle_dir)
            stem_low = safe_md.stem.lower()
            if stem_low == norm_probe or stem_low.startswith(f"{norm_probe}_"):
                target_md = safe_md
                break

    if target_md is None:
        return None

    rel_out = str(target_md.relative_to(bundle_dir.resolve())).replace("\\", "/")
    content = target_md.read_text(encoding="utf-8")
    title = str((matched_entry or {}).get("title") or target_md.stem)
    if title == target_md.stem:
        for line in content.splitlines()[:25]:
            if line.lstrip().startswith("#"):
                title = line.lstrip("# ").strip()
                break

    return {
        "doc_id": bundle_dir.name,
        "annex_id": str((matched_entry or {}).get("annex_id") or target_md.stem),
        "code": str((matched_entry or {}).get("code") or target_md.stem),
        "title": title,
        "normative_status": (matched_entry or {}).get("normative_status", "quy_dinh"),
        "rel_path": rel_out,
        "pdf_page_start": (matched_entry or {}).get("pdf_page_start"),
        "pdf_page_end": (matched_entry or {}).get("pdf_page_end"),
        "referenced_by_clauses": (matched_entry or {}).get("referenced_by_clauses", []),
        "content": content,
    }


def list_bundle_assets_summary(
    engine: LegalKnowledgeEngine,
    doc_id: str,
) -> dict[str, Any] | None:
    """List OKF v2.5 bundle navigation map (`index.md`), tables, templates, annexes, and clauses count."""
    validate_safe_asset_id(doc_id, "doc_id")
    bundle_dir = engine.find_bundle_dir(doc_id)
    if not bundle_dir:
        return None
    if bundle_dir.is_symlink():
        raise ValueError(f"Symlink bundle directory rejected: '{doc_id}'")

    norm_slug = re.sub(r"[\s\-_/.]+", "_", doc_id.lower()).strip("_")
    bundle_data = engine._load_bundle(bundle_dir, norm_slug)
    meta = bundle_data.get("metadata") or {}

    index_content = ""
    index_path = bundle_dir / "index.md"
    if index_path.exists():
        safe_idx = assert_safe_contained_path(index_path, bundle_dir)
        if safe_idx.is_file():
            index_content = safe_idx.read_text(encoding="utf-8")

    tables_summary: list[dict[str, Any]] = []
    tbl_cat = bundle_dir / "tables" / "tables_catalog.json"
    if tbl_cat.exists():
        safe_tbl = assert_safe_contained_path(tbl_cat, bundle_dir)
        try:
            tbl_data = json.loads(safe_tbl.read_text(encoding="utf-8"))
            raw_tbls = tbl_data.get("tables", []) if isinstance(tbl_data, dict) else tbl_data
            for t in raw_tbls:
                if isinstance(t, dict):
                    tables_summary.append(
                        {
                            "table_id": t.get("table_id"),
                            "title": t.get("title"),
                            "rows_count": t.get("rows_count"),
                            "columns_count": t.get("columns_count"),
                            "csv_path": t.get("csv_path"),
                            "pdf_page_start": t.get("pdf_page_start"),
                        }
                    )
        except (OSError, json.JSONDecodeError):
            pass

    templates_summary: list[dict[str, Any]] = []
    tpl_cat = bundle_dir / "templates" / "templates_catalog.json"
    if tpl_cat.exists():
        safe_tpl = assert_safe_contained_path(tpl_cat, bundle_dir)
        try:
            tpl_data = json.loads(safe_tpl.read_text(encoding="utf-8"))
            raw_tpls = tpl_data.get("templates", []) if isinstance(tpl_data, dict) else []
            for tp in raw_tpls:
                if isinstance(tp, dict):
                    templates_summary.append(
                        {
                            "template_id": tp.get("template_id"),
                            "code": tp.get("code"),
                            "title": tp.get("title"),
                            "rel_path": tp.get("rel_path"),
                            "pdf_page_start": tp.get("pdf_page_start"),
                        }
                    )
        except (OSError, json.JSONDecodeError):
            pass

    annex_files: list[Any] = []
    annexes_dir = bundle_dir / "annexes"
    if annexes_dir.exists() and not annexes_dir.is_symlink() and annexes_dir.is_dir():
        anx_cat = annexes_dir / "annexes_catalog.json"
        if anx_cat.exists() and not anx_cat.is_symlink() and anx_cat.is_file():
            safe_ac = assert_safe_contained_path(anx_cat, bundle_dir)
            try:
                ac_data = json.loads(safe_ac.read_text(encoding="utf-8"))
                for a_it in ac_data.get("annexes", []) if isinstance(ac_data, dict) else []:
                    if isinstance(a_it, dict):
                        annex_files.append(
                            {
                                "annex_id": a_it.get("annex_id"),
                                "code": a_it.get("code"),
                                "title": a_it.get("title"),
                                "normative_status": a_it.get("normative_status"),
                                "rel_path": a_it.get("rel_path"),
                                "pdf_page_start": a_it.get("pdf_page_start"),
                            }
                        )
            except (OSError, json.JSONDecodeError):
                pass
        if not annex_files:
            for af in sorted(annexes_dir.glob("*.md"), key=lambda p: p.name):
                safe_af = assert_safe_contained_path(af, bundle_dir)
                annex_files.append(f"annexes/{safe_af.name}")

    figures_summary: list[dict[str, Any]] = []
    fig_cat = bundle_dir / "figures" / "figures_catalog.yaml"
    if fig_cat.exists() and not fig_cat.is_symlink():
        safe_fc = assert_safe_contained_path(fig_cat, bundle_dir)
        try:
            fc_data = yaml.safe_load(safe_fc.read_text(encoding="utf-8"))
            for f_it in fc_data.get("figures", []) if isinstance(fc_data, dict) else []:
                if isinstance(f_it, dict):
                    figures_summary.append(
                        {
                            "figure_id": f_it.get("figure_id") or f_it.get("id"),
                            "tag": f_it.get("tag"),
                            "role": f_it.get("role", "standalone_figure"),
                            "title": f_it.get("title"),
                            "image_relpath": f_it.get("image_relpath"),
                        }
                    )
        except Exception:
            pass

    lookup_id = str(meta.get("id") or meta.get("document_number") or bundle_dir.name)
    lifecycle = engine.registry_mgr.get_lifecycle(lookup_id)

    return {
        "doc_id": str(meta.get("id") or bundle_dir.name),
        "document_number": str(meta.get("document_number") or ""),
        "title": str(meta.get("title") or ""),
        "okf_spec": str(meta.get("okf_spec") or ""),
        "pdf_origin": meta.get("pdf_origin"),
        "status": (lifecycle or {}).get("status", meta.get("status", "ACTIVE")),
        "lifecycle_warning": (lifecycle or {}).get("warning"),
        "clauses_count": len(bundle_data.get("clauses") or []),
        "tables": tables_summary,
        "templates": templates_summary,
        "annexes": annex_files,
        "figures": figures_summary,
        "index_md": index_content,
    }
