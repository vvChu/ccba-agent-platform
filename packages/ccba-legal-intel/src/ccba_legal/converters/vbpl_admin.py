"""Complete OKF v2.5 Universal Transformation Pipeline for Decrees, Circulars and Laws (ADR 0021, ADR 0036, ADR 0046)."""

from __future__ import annotations

import copy
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, BinaryIO

import mammoth  # type: ignore[import-untyped]
import yaml

from ccba_legal.constants import (
    CURRENT_CONVERTER_VERSION,
    CURRENT_OKF_SCHEMA_URI,
    CURRENT_OKF_SPEC,
    CURRENT_OKF_VERSION,
    DIR_TEMPLATES,
    TEMPLATES_CATALOG_SCHEMA_VERSION,
)
from ccba_legal.converters.table_extractor import classify_and_extract_tables
from ccba_legal.converters.unit_normalizer import (
    normalize_clause_numbers,
    normalize_docx_markdown,
)
from ccba_legal.gold_standard import generate_bundle_ast_and_qa, inject_semantic_anchors
from ccba_legal.packager.index_builder import build_agent_index_md
from ccba_legal.packager.slug_utils import sanitize_slug
from ccba_legal.table_cleaner import clean_markdown_tables_and_notes

_BODY_START_RE = re.compile(
    r"(?:^|\n)((?:#+\s*)?(?:__|\*\*)?\s*(?:Chương\s+[IVXLCDM0-9]+|Phần\s+thứ\s+[a-z0-9]+|Điều\s+1\b))",
    flags=re.IGNORECASE,
)

_TEMPLATE_HEADER_SKIP_RE = re.compile(
    r"(?:cộng\s+hòa\s+xã\s+hội\s+chủ\s+nghĩa\s+việt\s+nam|"
    r"độc\s+lập\s*[\-–—]\s*tự\s+do\s*[\-–—]\s*hạnh\s+phúc|"
    r"^\(?ban\s+hành\s+kèm\s+theo\b|^kèm\s+theo\s+(?:nghị\s+định|thông\s+tư|quyết\s+định)\b|"
    r"^tên\s+cơ\s+quan|^cơ\s+quan\s+chủ\s+quản|^cơ\s+quan\s+ban\s+hành|^cơ\s+quan\s+cấp|"
    r"^tên\s+tổ\s+chức|^nhà\s+thầu(?:\s+thẩm\s+tra|\s+thi\s+công|\s+tư\s+vấn)?$|^chủ\s+đầu\s+tư$|"
    r"^số\s*:|ngày\s*\.{2,}|ngày\s+tháng\s+năm|^kính\s+gửi\s*:)",
    re.IGNORECASE,
)


def _dump_yaml_no_aliases(payload: dict[str, Any]) -> str:
    """Serialize mapping to UTF-8 YAML without emitting &id001/*id001 anchors."""
    dumper_cls = type(
        "_NoAliasSafeDumper", (yaml.SafeDumper,), {"ignore_aliases": lambda self, data: True}
    )
    return str(yaml.dump(payload, Dumper=dumper_cls, allow_unicode=True, sort_keys=False, indent=2))


def _infer_vbpl_doc_type(doc_num: str, bundle_name: str = "") -> str:
    """Infer canonical Vietnamese document type from document_number or bundle slug."""
    probe = f"{doc_num} {bundle_name}".upper()
    rules = (
        (r"(?:/VBHN(?:[-_]|$)|_VBHN_|VĂN\s*BẢN\s*HỢP\s*NHẤT)", "Văn bản hợp nhất"),
        (r"(?:/TT(?:LT)?(?:[-_]|$)|(?:^|_)THONG_TU_)", "Thông tư"),
        (r"(?:/N[ĐD](?:[-_]|$)|(?:^|_)NGHI_DINH_)", "Nghị định"),
        (r"(?:/QH\d+\b|(?:^|_)LUAT_)", "Luật"),
        (r"(?:/Q[ĐD](?:[-_]|$)|(?:^|_)QUYET_DINH_)", "Quyết định"),
        (r"(?:/NQ(?:[-_]|$)|(?:^|_)NGHI_QUYET_)", "Nghị quyết"),
        (r"(?:/PL(?:[-_]|$)|(?:^|_)PHAP_LENH_)", "Pháp lệnh"),
    )
    for pat, label in rules:
        if re.search(pat, probe):
            return label
    return "Văn bản quy phạm pháp luật"


def extract_legal_basis_graph(
    raw_text: str, registry_lookup: dict[str, str]
) -> list[dict[str, str]]:
    """Extract legal basis citations from preamble and resolve to canonical doc_ids."""
    body_match = _BODY_START_RE.search(raw_text)
    preamble = raw_text[: body_match.start()] if body_match else raw_text[:4000]
    basis_list: list[dict[str, str]] = []
    pattern = re.compile(
        r"căn\s+cứ\s+((?:[^;\n.]|\.(?=\d))+?)(?:số\s+([\d\w.\-/]+))?(?:\s+đã\s+được\s+sửa\s+đổi(?:[^;\n.]|\.(?=\d))*)?(?:[;\n]|\.(?!\d))",
        re.IGNORECASE,
    )
    for match in pattern.finditer(preamble):
        title_clean = re.sub(
            r"^căn\s+cứ\s+", "", match.group(0).strip(" ;.\r\n*"), flags=re.IGNORECASE
        ).strip()
        title_clean = (
            re.sub(r"<[^>]+>", "", title_clean)
            .replace("*", "")
            .replace("\\", "")
            .replace("_", "")
            .strip()
        )
        if not any(
            k in title_clean.lower()
            for k in ["luật", "nghị định", "pháp lệnh", "nghị quyết", "thông tư"]
        ):
            continue
        doc_num = match.group(2).rstrip(".") if match.group(2) else ""
        if not doc_num:
            m_num = re.search(r"số\s+([\d\w.\-/]+)", title_clean, re.IGNORECASE)
            if m_num:
                doc_num = m_num.group(1).rstrip(".")
        doc_id = registry_lookup.get(doc_num, sanitize_slug(title_clean, max_len=50))
        basis_list.append({"doc_id": doc_id, "title": title_clean})
    return basis_list


def _load_registry_metadata(
    registry_file: Path, bundle_name: str
) -> tuple[dict[str, str], dict[str, Any]]:
    """Load lookup map and specific metadata for target document from legal_registry.yaml."""
    reg_lookup: dict[str, str] = {}
    doc_registry_meta: dict[str, Any] = {}
    if registry_file.exists():
        with open(registry_file, encoding="utf-8") as f:
            reg_data = yaml.safe_load(f) or {}
            all_items: list[dict[str, Any]] = []
            if isinstance(reg_data, dict):
                for _k, v in reg_data.items():
                    if isinstance(v, list):
                        all_items.extend(x for x in v if isinstance(x, dict))
            for item in all_items:
                doc_num = item.get("document_number")
                item_id = item.get("id")
                if doc_num and isinstance(item_id, str):
                    reg_lookup[str(doc_num)] = item_id
                if item.get("id") == bundle_name or item.get("document_number") == bundle_name:
                    doc_registry_meta = item
    return (reg_lookup, doc_registry_meta)


def _convert_docx_to_clean_markdown(docx_input: Path | BinaryIO) -> str:
    """Convert docx to raw markdown via Mammoth and clean escaping artifacts."""
    if isinstance(docx_input, Path):
        with open(docx_input, "rb") as f:
            raw_md = str(mammoth.convert_to_markdown(f).value)
    else:
        docx_input.seek(0)
        raw_md = str(mammoth.convert_to_markdown(docx_input).value)
    return normalize_docx_markdown(raw_md)


def extract_clean_template_title(form_text: str, default_label: str) -> str:
    """Extract clean Vietnamese administrative form title, skipping Quốc hiệu / Agency header boxes."""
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

    # 1. Check inline title right after 'Mẫu số XX: <Title>'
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

    # 2. If NĐ 30/2020 Quốc hiệu slogan ('Độc lập - Tự do - Hạnh phúc') appears in top lines,
    #    every line above it belongs to the left/right header box -> start scanning AFTER it!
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
    """Export an individual atomic form template markdown file with a pure ASCII filename."""
    f_num_clean = sanitize_slug(f_num, max_len=12)
    f_title = extract_clean_template_title(form_text, f"Biểu mẫu số {f_num}")
    slug_title = sanitize_slug(f_title, max_len=42)
    stems_tracker = used_stems if used_stems is not None else {}
    form_file = _allocate_unique_md_path(sub_dir, f"mau_{f_num_clean}_{slug_title}", stems_tracker)
    tpl_header = (
        f"# Phụ lục {roman_num} — Mẫu số {f_num}: {f_title}\n\n"
        f"> [!NOTE]\n"
        f"> **Văn bản ban hành:** {doc_num_str}\n"
        f"> **Biểu mẫu:** Mẫu số {f_num} thuộc Phụ lục {roman_num}\n\n"
        f"---\n\n"
    )
    form_file.write_text(tpl_header + form_text + "\n", encoding="utf-8")
    return form_file, f_title


def _extract_and_export_templates(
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
        # Preserve every occurrence in document order so repeated or zero-padded 'Mẫu số 1' / 'Mẫu số 01' never collapse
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
            tpl_header = (
                f"# Phụ lục {roman_num}: {resolved_title}\n\n"
                f"> [!NOTE]\n"
                f"> **Văn bản ban hành:** {doc_num_str}\n"
                f"> **Phụ lục:** Phụ lục số {roman_num}\n\n"
                f"---\n\n"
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


def _build_pure_normative_body(pure_body_raw: str) -> str:
    """Strip administrative preamble headers, trailing footer signatures, and apply strict bullet escaping."""
    m = _BODY_START_RE.search(pure_body_raw)
    pure_body = pure_body_raw[m.start(1) :] if m else pure_body_raw
    sig_pattern = re.compile(
        r"(?:\n(?:[ \t\xa0]*\n)*[ \t\xa0]*(?:(?:__+|\*\*+)\*?[ \t]*\n[ \t\xa0]*)?(?:__+|\*+)?[ \t]*Nơi\s+nhận\s*:|\n\s*__KT\.\s+BỘ\s+TRƯỞNG|\n\s*KT\.\s+BỘ\s+TRƯỞNG\s*\n|\n\s*__BỘ\s+TRƯỞNG__|\n\s*__THỨ\s+TRƯỞNG__|\n\s*__CHỦ\s+TỊCH\s+QUỐC\s+HỘI|\n\s*CHỦ\s+TỊCH\s+QUỐC\s+HỘI\s*\n|\n\s*__TM\.\s+QUỐC\s+HỘI|\n\s*__TM\.\s+CHÍNH\s+PHỦ|\n\s*__THỦ\s+TƯỚNG__|\n\s*\*+Luật\s+này\s+được\s+Quốc\s+hội|\n\s*Luật\s+này\s+được\s+Quốc\s+hội)",
        re.IGNORECASE,
    )
    for sm in sig_pattern.finditer(pure_body):
        rest = pure_body[sm.end() :]
        has_more_articles = bool(
            re.search(
                r"(?:Điều\s+\d+|QUY ĐỊNH|QUY CHẾ|ĐIỀU LỆ|Chương\s+[IVXLCDM0-9]+)",
                rest,
                re.IGNORECASE,
            )
        )
        if not has_more_articles:
            pure_body = pure_body[: sm.start()].strip()
            break

    pure_body = normalize_clause_numbers(pure_body)
    pure_body = re.sub(r"(\n\s*\+\s+[^\n]+)", r"&nbsp;&nbsp;\1", pure_body)
    pure_body = re.sub(r"&nbsp;&nbsp;\n\s*\+\s+", r"\n&nbsp;&nbsp;\\+ ", pure_body)
    pure_body = re.sub(r"\n\s*-\s+", r"\n\\- ", pure_body)
    return inject_semantic_anchors(pure_body, archetype="VBPL_ADMIN")


def _build_merged_bundle_metadata(
    bundle_dir: Path,
    doc_meta: dict[str, Any],
    legal_basis: list[dict[str, str]],
    spec_version: str = CURRENT_OKF_SPEC,
) -> dict[str, Any]:
    """Merge existing metadata.yaml with new doc_meta while preserving extended fields."""
    meta_file = bundle_dir / "metadata.yaml"
    existing: dict[str, Any] = {}
    if meta_file.exists():
        try:
            loaded = yaml.safe_load(meta_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except Exception:
            existing = {}

    doc_num = (
        doc_meta.get("document_number")
        or existing.get("document_number")
        or bundle_dir.name.upper()
    )
    doc_title = (
        doc_meta.get("title") or existing.get("title") or f"Văn bản quy phạm pháp luật {doc_num}"
    )
    issued_by = str(
        doc_meta.get("issued_by")
        or doc_meta.get("issuer")
        or existing.get("issued_by")
        or existing.get("issuer")
        or ""
    ).strip()
    pdf_path = str(
        doc_meta.get("pdf_path") or existing.get("pdf_path") or f"sources/{bundle_dir.name}.pdf"
    ).replace("\\", "/")

    relations_val = doc_meta.get("relations")
    if isinstance(relations_val, dict) and "replaces" in relations_val:
        raw_replaces = relations_val.get("replaces") or []
    elif "replaces" in doc_meta:
        raw_replaces = doc_meta.get("replaces") or []
    else:
        raw_replaces = existing.get("replaces") or []
    replaces_list = list(raw_replaces) if isinstance(raw_replaces, list) else []

    merged: dict[str, Any] = dict(existing)
    merged.update(
        {
            "id": doc_meta.get("id") or existing.get("id") or bundle_dir.name,
            "document_number": doc_num,
            "type": (
                doc_meta.get("type")
                or existing.get("type")
                or _infer_vbpl_doc_type(str(doc_num), bundle_dir.name)
            ),
            "title": doc_title,
            "status": doc_meta.get("status") or existing.get("status") or "active",
            "effective_date": str(
                doc_meta.get("effective_date") or existing.get("effective_date") or ""
            ).strip(),
            "signer": str(doc_meta.get("signer") or existing.get("signer") or "").strip(),
            "pdf_path": pdf_path,
            "pdf_sha256": doc_meta.get("pdf_sha256") or existing.get("pdf_sha256") or "UNVERIFIED",
            "pdf_status": doc_meta.get("pdf_status") or existing.get("pdf_status") or "verified",
            "legal_basis": legal_basis,
            "replaces": replaces_list,
            "okf_version": CURRENT_OKF_VERSION,
            "okf_spec": spec_version,
            "converter_version": CURRENT_CONVERTER_VERSION,
            "schema_uri": CURRENT_OKF_SCHEMA_URI,
            "extracted_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    if issued_by:
        merged["issued_by"] = issued_by
    for keep_key in (
        "issued_date",
        "published_date",
        "expiration_date",
        "pdf_origin",
        "raw_scan_pdf",
        "source_assets",
        "source_url",
        "source_file",
        "relations",
        "verification_scope",
    ):
        val = doc_meta.get(keep_key) if keep_key in doc_meta else existing.get(keep_key)
        if val is not None:
            merged[keep_key] = copy.deepcopy(val) if isinstance(val, (dict, list)) else val
    return merged


def _write_bundle_metadata_and_index(
    bundle_dir: Path,
    target_md_name: str,
    doc_meta: dict[str, Any],
    legal_basis: list[dict[str, str]],
    clauses_cnt: int,
    qa_cnt: int,
    templates_cnt: int,
    tables_cnt: int,
    spec_version: str = CURRENT_OKF_SPEC,
) -> None:
    """Write metadata.yaml (zero YAML aliases) and OKF v2.5 Agent Navigation Map `index.md`."""
    metadata_obj = _build_merged_bundle_metadata(bundle_dir, doc_meta, legal_basis, spec_version)
    (bundle_dir / "metadata.yaml").write_text(_dump_yaml_no_aliases(metadata_obj), encoding="utf-8")
    index_md = build_agent_index_md(
        bundle_dir,
        metadata_obj,
        target_md_name=target_md_name,
        spec_version=spec_version,
        clauses_cnt_hint=clauses_cnt,
        qa_cnt_hint=qa_cnt,
        tables_cnt_hint=tables_cnt,
        templates_cnt_hint=templates_cnt,
    )
    (bundle_dir / "index.md").write_text(index_md, encoding="utf-8")


def _generate_vbpl_frontmatter(
    doc_meta: dict[str, Any], bundle_dir: Path, target_md_name: str
) -> str:
    """Generate canonical OKF v2.5 YAML frontmatter for VBPL normative document."""
    doc_id = doc_meta.get("id", bundle_dir.name)
    doc_num = doc_meta.get("document_number", bundle_dir.name.upper())
    title = doc_meta.get("title", f"Văn bản quy phạm pháp luật {doc_num}")
    doc_type = doc_meta.get("type") or _infer_vbpl_doc_type(str(doc_num), bundle_dir.name)
    issued_by = doc_meta.get("issued_by", "")
    signer = doc_meta.get("signer", "")
    issued_date = doc_meta.get("issued_date", "")
    effective_date = doc_meta.get("effective_date", "")
    status = doc_meta.get("status", "active")
    pdf_path = doc_meta.get("pdf_path", f"./sources/{bundle_dir.name}.pdf")
    pdf_name = Path(pdf_path).name
    pdf_sha = doc_meta.get("pdf_sha256", "UNVERIFIED")
    cong_bao = doc_meta.get("cong_bao_number", "Đang cập nhật")

    raw_pdf_anchor = doc_meta.get("pdf_anchor")
    if isinstance(raw_pdf_anchor, dict):
        if raw_pdf_anchor.get("path"):
            pdf_path = raw_pdf_anchor["path"]
            pdf_name = Path(pdf_path).name
        if raw_pdf_anchor.get("sha256"):
            pdf_sha = raw_pdf_anchor["sha256"]
        if raw_pdf_anchor.get("cong_bao_number"):
            cong_bao = raw_pdf_anchor["cong_bao_number"]

    replaces = (
        doc_meta.get("relations", {}).get("replaces", [])
        if isinstance(doc_meta.get("relations"), dict)
        else doc_meta.get("replaces", [])
    )
    category = "01_vbpl"
    for part in bundle_dir.parts:
        if part in ("01_vbpl", "02_qcvn", "03_tcvn", "04_appendices"):
            category = part
            break

    fm_dict: dict[str, Any] = {
        "okf_version": CURRENT_OKF_VERSION,
        "type": "legal_normative_body",
        "title": title,
        "description": title,
        "tags": ["vbpl", sanitize_slug(str(doc_type), max_len=32)],
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z"),
        "resource": f"legal_docs/{category}/{bundle_dir.name}/{target_md_name}",
        "id": doc_id,
        "doc_id": doc_id,
        "document_number": doc_num,
        "document_type": doc_type,
        "issued_by": issued_by,
        "signer": signer,
        "issued_date": str(issued_date),
        "effective_date": str(effective_date),
        "status": status,
        "pdf_anchor": {
            "path": f"./sources/{pdf_name}",
            "sha256": pdf_sha,
            "cong_bao_number": cong_bao,
        },
    }
    if doc_meta.get("pdf_origin"):
        fm_dict["pdf_anchor"]["pdf_origin"] = doc_meta["pdf_origin"]
    if replaces:
        fm_dict["relations"] = (
            [{"target_id": r, "relation_type": "replaces"} for r in replaces]
            if isinstance(replaces, list)
            else replaces
        )
    return "---\n" + _dump_yaml_no_aliases(fm_dict).strip() + "\n---\n\n"


def process_vbpl_bundle(
    docx_path: Path,
    bundle_dir: Path,
    registry_file: Path,
    output_filename: str | None = None,
    spec_version: str = CURRENT_OKF_SPEC,
    sanitized_stream: BinaryIO | None = None,
    doc_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Complete OKF v2.5 Transformation Pipeline for Decrees, Circulars and Laws (fresh ingest)."""
    from ccba_legal.converters.docx_sanitizer import DocxCanonicalSanitizer

    bundle_dir.mkdir(parents=True, exist_ok=True)
    templates_dir = bundle_dir / DIR_TEMPLATES
    staging_tpl_dir = bundle_dir / ".templates_staging"
    if staging_tpl_dir.exists():
        shutil.rmtree(staging_tpl_dir, ignore_errors=True)

    reg_lookup, loaded_meta = _load_registry_metadata(registry_file, bundle_dir.name)
    effective_meta = dict(loaded_meta)
    if doc_meta:
        effective_meta.update(doc_meta)
    if effective_meta.get("document_number") and effective_meta.get("id"):
        reg_lookup[effective_meta["document_number"]] = effective_meta["id"]

    if sanitized_stream is None:
        sanitizer = DocxCanonicalSanitizer()
        input_src: Path | BinaryIO = sanitizer.sanitize(docx_path)
        if sanitizer.last_zone_summary.signer and (
            not effective_meta.get("signer") or effective_meta.get("signer") == "Đang cập nhật"
        ):
            effective_meta["signer"] = sanitizer.last_zone_summary.signer
        if sanitizer.last_zone_summary.issued_by and not effective_meta.get("issued_by"):
            effective_meta["issued_by"] = sanitizer.last_zone_summary.issued_by
    else:
        input_src = sanitized_stream

    cleaned_md = _convert_docx_to_clean_markdown(input_src)
    extracted_tables = classify_and_extract_tables(input_src, bundle_dir)

    from ccba_legal.converters._vbpl_appendix_renderer import extract_vbpl_appendices_from_docx

    annexes_dir = bundle_dir / "annexes"
    staging_annex_dir = bundle_dir / ".annexes_staging"
    if staging_annex_dir.exists():
        shutil.rmtree(staging_annex_dir, ignore_errors=True)

    staging_tpl_dir.mkdir(parents=True, exist_ok=True)
    doc_num_label = str(effective_meta.get("document_number", bundle_dir.name))
    try:
        app_res = extract_vbpl_appendices_from_docx(
            input_src,
            bundle_dir,
            doc_num_label,
            templates_dir=staging_tpl_dir,
            annexes_dir=staging_annex_dir,
        )
        # Keep normative body before first PHỤ LỤC heading (zero Mammoth table bleed)
        first_app = re.search(
            r"(?:^|\n)#*\s*__?\s*PHỤ LỤC\s+[IVXLCDM0-9]+__?",
            cleaned_md,
            re.IGNORECASE,
        )
        pure_body_raw = cleaned_md[: first_app.start()].strip() if first_app else cleaned_md
        staged_templates = sorted(staging_tpl_dir.rglob("*.md"))
        rel_tpl_paths = [p.relative_to(staging_tpl_dir) for p in staged_templates]
        backup_tpl_dir = bundle_dir / ".templates_prev"
        if backup_tpl_dir.exists():
            shutil.rmtree(backup_tpl_dir, ignore_errors=True)
        if templates_dir.exists():
            templates_dir.rename(backup_tpl_dir)
        try:
            if rel_tpl_paths:
                staging_tpl_dir.rename(templates_dir)
            else:
                shutil.rmtree(staging_tpl_dir, ignore_errors=True)
        except Exception:
            if backup_tpl_dir.exists() and not templates_dir.exists():
                backup_tpl_dir.rename(templates_dir)
            raise
        else:
            if backup_tpl_dir.exists():
                shutil.rmtree(backup_tpl_dir, ignore_errors=True)
        created_templates = [templates_dir / rp for rp in rel_tpl_paths]

        # Atomic swap for annexes/ compartment when 5-Zone TECHNICAL_ANNEX files exist
        if app_res.get("annexes") and staging_annex_dir.is_dir():
            backup_annex_dir = bundle_dir / ".annexes_prev"
            if backup_annex_dir.exists():
                shutil.rmtree(backup_annex_dir, ignore_errors=True)
            if annexes_dir.exists():
                annexes_dir.rename(backup_annex_dir)
            try:
                staging_annex_dir.rename(annexes_dir)
            except Exception:
                if backup_annex_dir.exists() and not annexes_dir.exists():
                    backup_annex_dir.rename(annexes_dir)
                raise
            else:
                if backup_annex_dir.exists():
                    shutil.rmtree(backup_annex_dir, ignore_errors=True)
        elif staging_annex_dir.exists():
            shutil.rmtree(staging_annex_dir, ignore_errors=True)
    except Exception:
        if staging_tpl_dir.exists():
            shutil.rmtree(staging_tpl_dir, ignore_errors=True)
        if staging_annex_dir.exists():
            shutil.rmtree(staging_annex_dir, ignore_errors=True)
        raise

    body_anchored = _build_pure_normative_body(pure_body_raw)
    body_anchored = clean_markdown_tables_and_notes(body_anchored)
    if app_res.get("appendix_links_md"):
        body_anchored = body_anchored.rstrip() + app_res["appendix_links_md"]

    target_md_filename = output_filename or f"{bundle_dir.name}.md"
    frontmatter = _generate_vbpl_frontmatter(effective_meta, bundle_dir, target_md_filename)
    (bundle_dir / target_md_filename).write_text(frontmatter + body_anchored, encoding="utf-8")

    legal_basis_graph = extract_legal_basis_graph(cleaned_md, reg_lookup)
    # Write metadata.yaml first so generate_bundle_ast_and_qa can read pdf_origin/title
    metadata_obj = _build_merged_bundle_metadata(
        bundle_dir, effective_meta, legal_basis_graph, spec_version
    )
    (bundle_dir / "metadata.yaml").write_text(_dump_yaml_no_aliases(metadata_obj), encoding="utf-8")

    clauses, qa_benchmark = generate_bundle_ast_and_qa(
        bundle_dir,
        bundle_dir,
        registry_lookup=reg_lookup,
    )
    index_md = build_agent_index_md(
        bundle_dir,
        metadata_obj,
        clauses=clauses,
        target_md_name=target_md_filename,
        spec_version=spec_version,
    )
    (bundle_dir / "index.md").write_text(index_md, encoding="utf-8")

    return {
        "status": "success",
        "bundle": bundle_dir.name,
        "archetype": "VBPL_ADMIN",
        "spec_version": spec_version,
        "clauses_count": len(clauses),
        "templates_count": len(created_templates),
        "tables_count": len(extracted_tables),
        "qa_count": len(qa_benchmark),
    }


# Backward compatibility function aliases
process_vbpl_bundle_okf_v24 = process_vbpl_bundle
process_vbpl_bundle_okf_v22 = process_vbpl_bundle
