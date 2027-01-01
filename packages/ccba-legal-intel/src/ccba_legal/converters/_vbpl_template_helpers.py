# Copyright (c) 2026 CCBA. All rights reserved.
"""Atomic Form Template Extraction & Catalog Helpers for VBPL Converter (OKF v2.5 / ADR 0046).

Extracted from `vbpl_admin.py` to keep `vbpl_admin.py` safely under the 800-LOC Hub ceiling
while enforcing byte-0 YAML frontmatter on every exported form template.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ccba_legal.constants import (
    CURRENT_OKF_SPEC,
    DIR_TEMPLATES,
    TEMPLATES_CATALOG_SCHEMA_VERSION,
)
from ccba_legal.packager.slug_utils import sanitize_slug

_TEMPLATE_HEADER_SKIP_RE = re.compile(
    r"(?:cộng\s+hòa\s+xã\s+hội\s+chủ\s+nghĩa\s+việt\s+nam|"
    r"độc\s+lập\s*[\-–—]\s*tự\s+do\s*[\-–—]\s*hạnh\s+phúc|"
    r"^\(?ban\s+hành\s+kèm\s+theo\b|^kèm\s+theo\s+(?:nghị\s+định|thông\s+tư|quyết\s+định)\b|"
    r"^tên\s+cơ\s+quan|^cơ\s+quan\s+chủ\s+quản|^cơ\s+quan\s+ban\s+hành|^cơ\s+quan\s+cấp|"
    r"^tên\s+tổ\s+chức|^nhà\s+thầu(?:\s+thẩm\s+tra|\s+thi\s+công|\s+tư\s+vấn)?$|^chủ\s+đầu\s+tư$|"
    r"^số\s*:|ngày\s*\.{2,}|ngày\s+tháng\s+năm|^kính\s+gửi\s*:)",
    re.IGNORECASE,
)


def extract_clean_template_title(form_text: str, default_label: str) -> str:
    """Extract clean Vietnamese administrative form title, skipping Quốc hiệu / Agency boxes."""
    raw_lines = form_text.splitlines()[:28]
    cleaned_lines: list[str] = []
    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped or re.match(r"^\|?[\s:\-\|]+\|?$", stripped):
            continue
        if stripped.startswith("|") and stripped.endswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|") if c.strip()]
            if len(cells) >= 2:
                continue
            stripped = cells[0] if cells else ""
        line = re.sub(r"<[^>]+>", " ", stripped)
        line = re.sub(r"^#+\s*|__|\*", "", line)
        line = re.sub(r"\(\d+\)|\[\d+\]", "", line)
        line = " ".join(line.replace("\\", "").split()).strip(" _-–—:.")
        if line:
            cleaned_lines.append(line)

    if not cleaned_lines:
        return default_label

    first = cleaned_lines[0]
    m_inline = re.match(
        r"^(?:Phụ\s+lục\s+[IVXLCDM0-9]+\s*[—\-:]\s*)?Mẫu\s+số\s+[0-9A-Za-z]+[\.\:\s\-–—]+(.+)$",
        first,
        re.IGNORECASE,
    )
    if m_inline:
        inline_cand = m_inline.group(1).strip(" _-–—:.")
        if len(inline_cand) >= 6 and not _TEMPLATE_HEADER_SKIP_RE.search(inline_cand):
            return inline_cand[:160]

    start_idx = 0
    for idx, ln in enumerate(cleaned_lines[:16]):
        low = ln.lower()
        if "độc lập" in low and "hạnh phúc" in low:
            start_idx = idx + 1
            break

    for ln in cleaned_lines[start_idx:]:
        low = ln.lower()
        if low.startswith("mẫu số") or len(ln) <= 5:
            continue
        if re.fullmatch(r"[\._\-\s/0-9]+", ln):
            continue
        if _TEMPLATE_HEADER_SKIP_RE.search(ln):
            continue
        return ln[:160]

    return default_label


def write_templates_catalog_v25(
    bundle_dir: Path,
    template_entries: list[dict[str, Any]],
    *,
    doc_id: str | None = None,
    target_dir: Path | None = None,
) -> dict[str, Any]:
    """Write the single canonical OKF v2.5 `templates/templates_catalog.json` dictionary."""
    templates_dir = target_dir if target_dir is not None else (bundle_dir / DIR_TEMPLATES)
    templates_dir.mkdir(parents=True, exist_ok=True)

    seen_ids: dict[str, int] = {}
    normalized: list[dict[str, Any]] = []
    for item in template_entries:
        rel_path = str(item["rel_path"]).replace("\\", "/")
        stem = Path(rel_path).stem
        appendix_id = item.get("appendix_id")
        base_id = str(item.get("template_id") or stem).strip()
        if base_id in seen_ids and appendix_id:
            base_id = f"{appendix_id}_{stem}"
        cnt = seen_ids.get(base_id, 0) + 1
        seen_ids[base_id] = cnt
        final_id = base_id if cnt == 1 else f"{base_id}_{cnt}"

        refs_raw = item.get("referenced_by_clauses")
        refs_list = sorted({str(r) for r in refs_raw if r}) if isinstance(refs_raw, list) else []

        normalized.append(
            {
                "template_id": final_id,
                "code": str(item.get("code") or stem),
                "title": str(item.get("title") or stem),
                "appendix_id": appendix_id,
                "rel_path": rel_path,
                "sha256": str(item.get("sha256") or ""),
                "pdf_page_start": item.get("pdf_page_start"),
                "pdf_page_end": item.get("pdf_page_end"),
                "referenced_by_clauses": refs_list,
            }
        )

    payload: dict[str, Any] = {
        "schema_version": TEMPLATES_CATALOG_SCHEMA_VERSION,
        "okf_spec": CURRENT_OKF_SPEC,
        "doc_id": doc_id or bundle_dir.name,
        "total_templates": len(normalized),
        "templates": normalized,
    }
    (templates_dir / "templates_catalog.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return payload


def build_template_frontmatter_v25(
    *,
    template_id: str,
    code: str,
    title: str,
    doc_num_str: str,
    appendix_label: str,
) -> str:
    """Build byte-0 YAML frontmatter block for an OKF v2.5 atomic form template."""
    esc_title = title.replace('"', '\\"')
    esc_doc = doc_num_str.replace('"', '\\"')
    esc_code = code.replace('"', '\\"')
    esc_app = appendix_label.replace('"', '\\"')
    return (
        "---\n"
        f'template_id: "{template_id}"\n'
        f'code: "{esc_code}"\n'
        f'title: "{esc_title}"\n'
        f'document: "{esc_doc}"\n'
        f'appendix: "{esc_app}"\n'
        "type: form_template\n"
        "---\n\n"
    )


def _allocate_unique_md_path(directory: Path, base_stem: str, used_stems: dict[str, int]) -> Path:
    """Allocate a collision-free pure-ASCII `<stem>.md` inside `directory`."""
    clean_stem = re.sub(r"[^a-z0-9_]", "_", base_stem.lower()).strip("_") or "bieu_mau"
    clean_stem = re.sub(r"_+", "_", clean_stem)
    count = used_stems.get(clean_stem, 0) + 1
    used_stems[clean_stem] = count
    final_stem = clean_stem if count == 1 else f"{clean_stem}_{count}"
    return directory / f"{final_stem}.md"


def _export_single_template(
    form_text: str,
    roman_num: str,
    f_num: str,
    doc_num_str: str,
    sub_dir: Path,
    used_stems: dict[str, int] | None = None,
) -> tuple[Path, str]:
    """Export an individual atomic form template markdown file with byte-0 YAML frontmatter."""
    f_num_clean = sanitize_slug(f_num, max_len=12)
    f_title = extract_clean_template_title(form_text, f"Biểu mẫu số {f_num}")
    slug_title = sanitize_slug(f_title, max_len=42)
    stems_tracker = used_stems if used_stems is not None else {}
    form_file = _allocate_unique_md_path(sub_dir, f"mau_{f_num_clean}_{slug_title}", stems_tracker)
    fm_block = build_template_frontmatter_v25(
        template_id=form_file.stem,
        code=f"Mẫu số {f_num}",
        title=f_title,
        doc_num_str=doc_num_str,
        appendix_label=f"Phụ lục {roman_num}",
    )
    tpl_header = (
        fm_block
        + f"# Phụ lục {roman_num} — Mẫu số {f_num}: {f_title}\n\n"
        + "> [!NOTE]\n"
        + f"> **Văn bản ban hành:** {doc_num_str}\n"
        + f"> **Biểu mẫu:** Mẫu số {f_num} thuộc Phụ lục {roman_num}\n\n"
        + "---\n\n"
    )
    form_file.write_text(tpl_header + form_text + "\n", encoding="utf-8")
    return form_file, f_title


def extract_and_export_templates(
    cleaned_md: str, templates_dir: Path, doc_num_str: str
) -> tuple[str, list[Path]]:
    """Split administrative appendices into atomic ASCII-named templates + `templates_catalog.json`."""
    app_matches = list(
        re.finditer(
            r"(?:^|\n)#*\s*__?\s*PHỤ LỤC\s+([IVXLCDM0-9]+)__?\s*([^\n]*)",
            cleaned_md,
            re.IGNORECASE,
        )
    )
    created_templates: list[Path] = []
    catalog_records: list[dict[str, Any]] = []
    bundle_dir = templates_dir.parent
    root_used_stems: dict[str, int] = {}

    for idx, match in enumerate(app_matches):
        roman_num = match.group(1).upper()
        roman_slug = sanitize_slug(roman_num, max_len=16)
        app_title = re.sub(r"^__+|__+$", "", match.group(2).strip()).strip(" :-–—*")
        start_pos = match.start()
        end_pos = app_matches[idx + 1].start() if idx + 1 < len(app_matches) else len(cleaned_md)
        app_full_text = cleaned_md[start_pos:end_pos].strip()

        pattern = re.compile(r"(?:^|\n)#*\s*__?\s*Mẫu\s+số\s+(\d+[a-zA-Z]?)[.\s_]*", re.IGNORECASE)
        sorted_forms = [(m.group(1).zfill(2), m.start()) for m in pattern.finditer(app_full_text)]
        appendix_id = f"phu_luc_{roman_slug}"

        if len(sorted_forms) >= 2:
            sub_dir = templates_dir / appendix_id
            sub_dir.mkdir(parents=True, exist_ok=True)
            sub_used_stems: dict[str, int] = {}
            for f_idx, (f_num, f_start) in enumerate(sorted_forms):
                f_end = (
                    sorted_forms[f_idx + 1][1]
                    if f_idx + 1 < len(sorted_forms)
                    else len(app_full_text)
                )
                form_file, f_title = _export_single_template(
                    app_full_text[f_start:f_end].strip(),
                    roman_num,
                    f_num,
                    doc_num_str,
                    sub_dir,
                    used_stems=sub_used_stems,
                )
                created_templates.append(form_file)
                digest = hashlib.sha256(form_file.read_bytes()).hexdigest()
                rel_sub = str(form_file.relative_to(templates_dir)).replace("\\", "/")
                rel_p = f"{DIR_TEMPLATES}/{rel_sub}"
                catalog_records.append(
                    {
                        "template_id": form_file.stem,
                        "code": f"Mẫu số {f_num}",
                        "title": f_title,
                        "appendix_id": appendix_id,
                        "rel_path": rel_p,
                        "sha256": digest,
                    }
                )
        else:
            resolved_title = app_title or extract_clean_template_title(
                app_full_text, f"Phụ lục {roman_num}"
            )
            title_slug = sanitize_slug(resolved_title, max_len=38)
            base_stem = (
                f"phu_luc_{roman_slug}_{title_slug}"
                if title_slug and not title_slug.startswith("phu_luc_")
                else f"phu_luc_{roman_slug}"
            )
            app_file = _allocate_unique_md_path(templates_dir, base_stem, root_used_stems)
            fm_block = build_template_frontmatter_v25(
                template_id=app_file.stem,
                code=f"Phụ lục {roman_num}",
                title=resolved_title,
                doc_num_str=doc_num_str,
                appendix_label=f"Phụ lục {roman_num}",
            )
            tpl_header = (
                fm_block
                + f"# Phụ lục {roman_num}: {resolved_title}\n\n"
                + "> [!NOTE]\n"
                + f"> **Văn bản ban hành:** {doc_num_str}\n"
                + f"> **Phụ lục:** Phụ lục số {roman_num}\n\n"
                + "---\n\n"
            )
            app_file.write_text(tpl_header + app_full_text + "\n", encoding="utf-8")
            created_templates.append(app_file)
            digest = hashlib.sha256(app_file.read_bytes()).hexdigest()
            rel_sub = str(app_file.relative_to(templates_dir)).replace("\\", "/")
            rel_p = f"{DIR_TEMPLATES}/{rel_sub}"
            catalog_records.append(
                {
                    "template_id": app_file.stem,
                    "code": f"Phụ lục {roman_num}",
                    "title": resolved_title,
                    "appendix_id": appendix_id,
                    "rel_path": rel_p,
                    "sha256": digest,
                }
            )

    if catalog_records:
        write_templates_catalog_v25(
            bundle_dir,
            catalog_records,
            doc_id=bundle_dir.name,
            target_dir=templates_dir,
        )

    first_app_pos = app_matches[0].start() if app_matches else len(cleaned_md)
    return (cleaned_md[:first_app_pos].strip(), created_templates)
