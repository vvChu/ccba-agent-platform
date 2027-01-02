# Copyright (c) 2026 CCBA. All rights reserved.
"""Canonical OKF v2.5 Table JSON Serializer & Staged Table Normalizer (`GAP-04` / `COND-13-7-PATH`).

Unifies all four table export paths (`table_extractor.py`, `table_handler.py`,
`_vbpl_appendix_renderer.py`, and `spoke_cli.py upgrade-v25`) onto one single
`tables/json/<table_id>.json` dictionary contract:
- `schema_version: "2.5"`
- `rows`: `list[dict[str, str]]` strictly containing data rows (header row excluded)
- `rows_count == len(rows)` matching `tables_catalog.json` 1:1
- `title`, `headers`, `footnotes`, and `unit` synchronized 1:1 with `tables_catalog.json`
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from ccba_legal.constants import TABLES_CATALOG_SCHEMA_VERSION


def build_table_rows_dicts(headers: list[str], data_rows: list[list[str]]) -> list[dict[str, str]]:
    """Convert 2D `data_rows` (header excluded) into ordered row dictionaries keyed by `headers`."""
    col_keys: list[str] = []
    seen_keys: dict[str, int] = {}
    for idx, raw_h in enumerate(headers):
        base_k = str(raw_h).strip() or f"col_{idx + 1}"
        cnt = seen_keys.get(base_k, 0) + 1
        seen_keys[base_k] = cnt
        col_keys.append(base_k if cnt == 1 else f"{base_k}_{cnt}")

    if not col_keys and data_rows:
        width = max((len(r) for r in data_rows), default=0)
        col_keys = [f"col_{i + 1}" for i in range(width)]

    out: list[dict[str, str]] = []
    for row in data_rows:
        out.append(
            {
                col_keys[c_idx]: str(row[c_idx]) if c_idx < len(row) else ""
                for c_idx in range(len(col_keys))
            }
        )
    return out


def normalize_footnotes_list(raw_footnotes: Any) -> list[str]:
    """Normalize table footnotes from `list`, `dict`, or `None` into a deduplicated `list[str]`."""
    if isinstance(raw_footnotes, list):
        seq = [str(x).strip() for x in raw_footnotes if str(x).strip()]
    elif isinstance(raw_footnotes, dict):
        seq = [str(v).strip() for v in raw_footnotes.values() if str(v).strip()]
    elif isinstance(raw_footnotes, str) and raw_footnotes.strip():
        seq = [raw_footnotes.strip()]
    else:
        seq = []
    return list(dict.fromkeys(seq))


def write_table_json_v25(
    json_path: Path,
    *,
    table_id: str,
    table_number: str,
    title: str,
    headers: list[str],
    rows: list[dict[str, str]],
    footnotes: list[str] | None = None,
    title_source: str = "caption",
    archetype: str = "FLAT_MATRIX",
    part_id: str | None = None,
    unit: str | None = None,
    keep_soft_br_rows: list[int] | None = None,
) -> dict[str, Any]:
    """Write canonical OKF v2.5 `tables/json/<table_id>.json` and return its payload."""
    json_path.parent.mkdir(parents=True, exist_ok=True)
    clean_headers = [str(h) for h in headers]
    clean_fns = normalize_footnotes_list(footnotes)
    payload: dict[str, Any] = {
        "schema_version": TABLES_CATALOG_SCHEMA_VERSION,
        "table_id": table_id,
        "table_number": str(table_number),
        "part_id": part_id,
        "title": title or table_id.replace("_", " ").title(),
        "title_source": title_source or "caption",
        "archetype": archetype or "FLAT_MATRIX",
        "unit": unit,
        "rows_count": len(rows),
        "columns_count": len(clean_headers),
        "headers": clean_headers,
        "rows": rows,
        "footnotes": clean_fns,
    }
    if keep_soft_br_rows:
        payload["keep_soft_br_rows"] = list(keep_soft_br_rows)
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def normalize_staged_tables_json_v25(tables_dir: Path) -> int:
    """Normalize 100% of `tables/json/*.json` and sync 1:1 with `tables/tables_catalog.json`."""
    if not tables_dir.is_dir():
        return 0
    csv_dir = tables_dir / "csv"
    json_dir = tables_dir / "json"
    cat_path = tables_dir / "tables_catalog.json"

    cat_payload: dict[str, Any] | None = None
    cat_by_stem: dict[str, dict[str, Any]] = {}
    if cat_path.is_file():
        try:
            loaded = json.loads(cat_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("tables"), list):
                cat_payload = loaded
                for item in loaded["tables"]:
                    if isinstance(item, dict):
                        stem = str(
                            item.get("file_stem")
                            or Path(str(item.get("csv_path") or item.get("table_id") or "")).stem
                        ).strip()
                        if stem:
                            cat_by_stem[stem] = item
        except (OSError, json.JSONDecodeError):
            cat_payload = None

    csv_files = sorted(csv_dir.glob("*.csv")) if csv_dir.is_dir() else []
    json_files = sorted(json_dir.glob("*.json")) if json_dir.is_dir() else []
    all_stems = sorted(
        {p.stem for p in csv_files} | {p.stem for p in json_files} | set(cat_by_stem)
    )
    if not all_stems:
        return 0

    json_dir.mkdir(parents=True, exist_ok=True)
    updated_cnt = 0
    cat_dirty = False
    bundle_dir = (
        tables_dir.parent.parent
        if tables_dir.parent.name.startswith(".staging")
        else tables_dir.parent
    )
    doc_id = bundle_dir.name
    from ccba_legal.converters._table_grid_topology_v25 import (
        coalesce_same_leaf_header_subcolumns_v25,
        harvest_markdown_post_table_footnotes_v25,
        is_poisoned_inline_formula,
        order_and_normalize_footnotes_v25,
    )

    md_post_notes: dict[str, list[str]] = {}
    if (bundle_dir / f"{doc_id}.md").is_file() or (bundle_dir / "annexes").is_dir():
        md_post_notes = harvest_markdown_post_table_footnotes_v25(bundle_dir)

    for stem in all_stems:
        cat_entry = cat_by_stem.get(stem, {})
        jp = json_dir / f"{stem}.json"
        cp = csv_dir / f"{stem}.csv"

        existing_j: Any = None
        if jp.is_file():
            try:
                existing_j = json.loads(jp.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                existing_j = None

        j_dict = existing_j if isinstance(existing_j, dict) else {}
        csv_grid: list[list[str]] = []
        if cp.is_file():
            try:
                with open(cp, encoding="utf-8-sig", newline="") as fh:
                    csv_grid = [r for r in csv.reader(fh) if any(c.strip() for c in r)]
            except (OSError, csv.Error):
                csv_grid = []

        headers: list[str] = []
        row_dicts: list[dict[str, str]] = []
        if csv_grid:
            raw_hdrs = [str(h) for h in csv_grid[0]]
            raw_data = csv_grid[1:]
            new_hdrs, new_data = coalesce_same_leaf_header_subcolumns_v25(raw_hdrs, raw_data)
            if (new_hdrs != raw_hdrs or new_data != raw_data) and cp.is_file():
                with open(cp, "w", encoding="utf-8-sig", newline="") as fh:
                    csv.writer(fh).writerows([new_hdrs, *new_data])
            headers = new_hdrs
            row_dicts = build_table_rows_dicts(headers, new_data)
        else:
            raw_h = j_dict.get("headers") or j_dict.get("columns") or cat_entry.get("headers") or []
            headers = [str(h) for h in raw_h] if isinstance(raw_h, list) else []
            raw_rows = (
                j_dict.get("rows")
                if isinstance(j_dict.get("rows"), list)
                else (
                    j_dict.get("records")
                    if isinstance(j_dict.get("records"), list)
                    else (existing_j if isinstance(existing_j, list) else [])
                )
            )
            if raw_rows and all(isinstance(r, dict) for r in raw_rows):
                if not headers and raw_rows:
                    headers = [str(k) for k in raw_rows[0].keys()]
                row_dicts = [{str(k): str(v) for k, v in r.items()} for r in raw_rows]
            elif raw_rows and all(isinstance(r, list) for r in raw_rows):
                row_dicts = build_table_rows_dicts(headers, raw_rows)

        table_id = str(cat_entry.get("table_id") or j_dict.get("table_id") or stem)
        table_num = str(
            cat_entry.get("table_number")
            or j_dict.get("table_number")
            or stem.removeprefix("bang_")
        )
        cat_t = str(cat_entry.get("title") or "").strip()
        j_t = str(j_dict.get("title") or j_dict.get("table_title") or "").strip()
        if (
            cat_t
            and is_poisoned_inline_formula(cat_t, doc_id)
            and j_t
            and not is_poisoned_inline_formula(j_t, doc_id)
        ):
            title = j_t
        else:
            title = cat_t or j_t or f"Bảng {table_num}"
        title_source = str(cat_entry.get("title_source") or j_dict.get("title_source") or "caption")
        archetype = str(cat_entry.get("archetype") or j_dict.get("archetype") or "FLAT_MATRIX")
        part_id = (
            cat_entry.get("part_id")
            if cat_entry.get("part_id") is not None
            else j_dict.get("part_id")
        )
        unit = cat_entry.get("unit") if cat_entry.get("unit") is not None else j_dict.get("unit")
        if j_dict.get("footnotes_source") == "docx_verified" and normalize_footnotes_list(
            j_dict.get("footnotes")
        ):
            fns = order_and_normalize_footnotes_v25(
                normalize_footnotes_list(j_dict.get("footnotes"))
            )
        else:
            merged_raw_fns = [
                *normalize_footnotes_list(cat_entry.get("footnotes")),
                *normalize_footnotes_list(j_dict.get("footnotes")),
                *md_post_notes.get(stem, []),
                *md_post_notes.get(table_id, []),
            ]
            fns = order_and_normalize_footnotes_v25(merged_raw_fns)
        keep_br = cat_entry.get("keep_soft_br_rows") or j_dict.get("keep_soft_br_rows")
        keep_br_list = [int(x) for x in keep_br] if isinstance(keep_br, list) and keep_br else None

        before_bytes = jp.read_bytes() if jp.is_file() else b""
        written = write_table_json_v25(
            jp,
            table_id=table_id,
            table_number=table_num,
            title=title,
            headers=headers,
            rows=row_dicts,
            footnotes=fns,
            title_source=title_source,
            archetype=archetype,
            part_id=str(part_id) if part_id else None,
            unit=str(unit) if unit else None,
            keep_soft_br_rows=keep_br_list,
        )
        if jp.read_bytes() != before_bytes:
            updated_cnt += 1

        if cat_entry:
            desired_pairs = {
                "title": written["title"],
                "rows_count": written["rows_count"],
                "columns_count": written["columns_count"],
                "headers": written["headers"],
                "footnotes": written["footnotes"],
                "footnotes_count": len(written["footnotes"]),
                "json_path": f"tables/json/{stem}.json",
            }
            if written.get("unit"):
                desired_pairs["unit"] = written["unit"]
            if written.get("keep_soft_br_rows"):
                desired_pairs["keep_soft_br_rows"] = written["keep_soft_br_rows"]
            for dk, dv in desired_pairs.items():
                if cat_entry.get(dk) != dv:
                    cat_entry[dk] = dv
                    cat_dirty = True

    if cat_payload is not None and (
        cat_dirty or cat_payload.get("schema_version") != TABLES_CATALOG_SCHEMA_VERSION
    ):
        cat_payload["schema_version"] = TABLES_CATALOG_SCHEMA_VERSION
        cat_path.write_text(
            json.dumps(cat_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return updated_cnt
