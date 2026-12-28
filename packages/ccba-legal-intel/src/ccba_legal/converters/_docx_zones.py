# Copyright (c) 2026 CCBA. All rights reserved.
"""Stage 0 Legacy .doc Format Gate & Stage 1B 5-Zone OpenXML DOM Partitioner (OKF v2.5 / ADR 0046).

Provides:
- Hardened Stage 0 `.doc -> .docx` normalization via `ccba_ooxml.run_soffice` with
  OLE2/HTML magic-byte allowlisting, symlink rejection, private `UserInstallation`,
  and legacy non-Unicode font guarding (`.Vn*`, `VNI-*`).
- Deterministic 5-Zone DOM Partitioner (`ADMIN_HEADER`, `NORMATIVE_BODY`,
  `ADMIN_SIGNATURE`, `TECHNICAL_ANNEX`, `FORM_TEMPLATES`) plus TVPL attachment
  banner detection and signer harvesting from mid-doc or trailing signature blocks.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from ccba_ooxml import run_soffice

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
QN_W_BODY = f"{{{W_NS}}}body"
QN_W_P = f"{{{W_NS}}}p"
QN_W_TBL = f"{{{W_NS}}}tbl"
QN_W_TR = f"{{{W_NS}}}tr"
QN_W_TC = f"{{{W_NS}}}tc"
QN_W_VAL = f"{{{W_NS}}}val"
NAMESPACES = {"w": W_NS}

# 5 Canonical Structural Zones (OKF v2.5)
ZONE_ADMIN_HEADER = "ADMIN_HEADER"
ZONE_NORMATIVE_BODY = "NORMATIVE_BODY"
ZONE_ADMIN_SIGNATURE = "ADMIN_SIGNATURE"
ZONE_TECHNICAL_ANNEX = "TECHNICAL_ANNEX"
ZONE_FORM_TEMPLATES = "FORM_TEMPLATES"
CCBA_ZONE_ATTR = "data-ccba-zone"

MAX_LEGACY_DOC_BYTES = 64 * 1024 * 1024
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"

_HTML_OR_MHTML_PREFIX_RE = re.compile(
    rb"^(?:\xef\xbb\xbf)?\s*(?:<!doctype\s+html|<html\b|mime-version:)",
    re.IGNORECASE,
)
_LEGACY_FONT_RE = re.compile(r"^(?:\.vn|vni[\-\s_])", re.IGNORECASE)
_TVPL_BANNER_MARKER = "file được đính kèm theo văn bản"

_NORMATIVE_START_RE = re.compile(
    r"^(?:PHẦN|CHƯƠNG|MỤC)\s+[IVXLCDM0-9]+\b|^Điều\s+1[\.\:\s]|^1\.\s+[A-ZÀ-Ỹ]{2,}",
    re.IGNORECASE,
)
_APPENDIX_HEADING_RE = re.compile(
    r"^(?:PHỤ\s+LỤC|DANH\s+MỤC\s+PHỤ\s+LỤC)(?:\s+[0-9IVXLCDMA-Z\.\-]+)?(?:\s|$|[\:\.])",
    re.IGNORECASE,
)
_FORM_APPENDIX_SUBTITLE_RE = re.compile(
    r"\b(?:mẫu\s+số|biểu\s+mẫu|các\s+biểu\s+mẫu|mẫu\s+văn\s+bản|mẫu\s+đơn|mẫu\s+báo\s+cáo|mẫu\s+giấy)\b",
    re.IGNORECASE,
)
_FORM_HEADING_RE = re.compile(
    r"^(?:Mẫu\s+số|MẪU\s+SỐ|Mẫu\s+[0-9A-Z]{1,5}\b|Biểu\s+số\s+[0-9A-Z]+)",
)
_SIGNER_NOISE_RE = re.compile(
    r"(?:^kt\.|^tm\.|^q\.|^tl\.|bộ\s+trưởng|thứ\s+trưởng|thủ\s+tướng|phó\s+thủ\s+tướng|"
    r"chủ\s+tịch|phó\s+chủ\s+tịch|tổng\s+giám\s+đốc|giám\s+đốc|cục\s+trưởng|vụ\s+trưởng|"
    r"ủy\s+ban|chính\s+phủ|quốc\s+hội|đã\s+ký|chữ\s+ký|ký,\s*ghi\s*rõ|ký,\s*đóng\s*dấu)",
    re.IGNORECASE,
)


@dataclass
class DocxZoneSummary:
    """Deterministic 5-Zone structural summary of an OpenXML document body."""

    element_zones: dict[int, str] = field(default_factory=dict)
    table_zones: dict[int, str] = field(default_factory=dict)
    signer: str = ""
    issued_by: str = ""
    document_number: str = ""


def is_tvpl_attachment_banner(el: etree._Element) -> bool:
    """Return True if an XML element is TVPL's injected footer attachment banner."""
    txt = " ".join("".join(el.itertext()).split()).lower()
    if _TVPL_BANNER_MARKER not in txt:
        return False
    return len(txt) < 300


def _detect_allowed_doc_kind(header_bytes: bytes) -> str:
    """Classify input file header into 'docx', 'legacy_doc', or raise ValueError."""
    if header_bytes.startswith(ZIP_MAGIC):
        return "docx"
    if header_bytes.startswith(OLE2_MAGIC):
        return "legacy_doc"
    if _HTML_OR_MHTML_PREFIX_RE.match(header_bytes):
        return "legacy_doc"
    raise ValueError(
        "Unsupported or unsafe input magic header: expected OOXML (.docx), OLE2 (.doc), or TVPL HTML-doc."
    )


def _check_legacy_non_unicode_fonts(docx_path: Path) -> None:
    """Fail-closed if converted DOCX predominantly uses legacy TCVN3 (.Vn*) or VNI-* fonts."""
    with zipfile.ZipFile(docx_path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError(f"Converted archive missing word/document.xml: {docx_path.name}")
        doc_xml = zf.read("word/document.xml")

    parser = etree.XMLParser(remove_blank_text=False, resolve_entities=False)
    root = etree.fromstring(doc_xml, parser=parser)
    rfonts = root.xpath(".//w:rFonts", namespaces=NAMESPACES)
    if not rfonts:
        return

    total_fonts = 0
    legacy_fonts = 0
    for rf in rfonts:
        font_name = (
            rf.get(f"{{{W_NS}}}ascii")
            or rf.get(f"{{{W_NS}}}hAnsi")
            or rf.get(f"{{{W_NS}}}cs")
            or ""
        ).strip()
        if not font_name:
            continue
        total_fonts += 1
        if _LEGACY_FONT_RE.match(font_name):
            legacy_fonts += 1

    if total_fonts >= 5 and (legacy_fonts / total_fonts) >= 0.40:
        raise ValueError(
            f"Legacy non-Unicode font encoding (.Vn*/VNI-*) detected in {docx_path.name} "
            f"({legacy_fonts}/{total_fonts} font runs); deterministic Unicode conversion refused."
        )


def normalize_legacy_doc_to_docx(
    src_path: Path,
    *,
    target_docx_path: Path | None = None,
    timeout: float = 60.0,
) -> Path:
    """Normalize a TVPL `.doc` (OLE2 or HTML-as-doc) into canonical `.docx` safely.

    Preserves the raw legacy file as `<stem>_raw.doc`, executes headless LibreOffice
    via `ccba_ooxml.run_soffice` with an isolated `UserInstallation` directory and
    argv-only flags (macros never enabled), and verifies Unicode font integrity.

    Args:
        src_path: Input `.doc` or `.docx` path inside `sources/`.
        target_docx_path: Optional destination `.docx` path (defaults to `<stem>.docx`).
        timeout: Subprocess timeout in seconds.

    Returns:
        Path to the verified `.docx` archive.
    """
    if src_path.is_symlink() or src_path.parent.is_symlink():
        raise ValueError(f"Symlink source path rejected for security: {src_path.name}")
    if not src_path.is_file():
        raise FileNotFoundError(f"Source document not found: {src_path.name}")
    file_size = src_path.stat().st_size
    if file_size == 0 or file_size > MAX_LEGACY_DOC_BYTES:
        raise ValueError(f"Source file size out of safe bounds (1..64MB): {file_size} bytes")

    with src_path.open("rb") as fh:
        header = fh.read(512)
    doc_kind = _detect_allowed_doc_kind(header)
    if doc_kind == "docx":
        _check_legacy_non_unicode_fonts(src_path)
        return src_path

    stem = src_path.stem
    if stem.endswith("_raw"):
        stem = stem[: -len("_raw")]
    dest_docx = target_docx_path or src_path.with_name(f"{stem}.docx")
    if dest_docx.is_symlink() or dest_docx.parent.is_symlink():
        raise ValueError(f"Symlink destination rejected: {dest_docx.name}")

    raw_doc_backup = src_path.with_name(f"{stem}_raw.doc")
    if raw_doc_backup.is_symlink():
        raise ValueError(f"Symlink raw backup rejected for security: {raw_doc_backup.name}")
    if src_path.resolve() != raw_doc_backup.resolve() and not raw_doc_backup.exists():
        shutil.copy2(src_path, raw_doc_backup, follow_symlinks=False)
    if raw_doc_backup.is_symlink():
        raise ValueError(f"Symlink raw backup rejected for security: {raw_doc_backup.name}")
    convert_input = raw_doc_backup if raw_doc_backup.is_file() else src_path
    if convert_input.is_symlink():
        raise ValueError(f"Symlink convert_input rejected: {convert_input.name}")

    with (
        tempfile.TemporaryDirectory(prefix="ccba_lo_prof_") as profile_dir,
        tempfile.TemporaryDirectory(prefix="ccba_lo_out_") as out_dir,
    ):
        # Pin LibreOffice MacroSecurityLevel=3 (Very High / macros disabled) in isolated profile
        user_cfg_dir = Path(profile_dir) / "user"
        user_cfg_dir.mkdir(parents=True, exist_ok=True)
        (user_cfg_dir / "registrymodifications.xcu").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
            'xmlns:xs="http://www.w3.org/2001/XMLSchema" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            "</item></oor:items>\n",
            encoding="utf-8",
        )
        profile_uri = Path(profile_dir).resolve().as_uri()
        proc = run_soffice(
            [
                f"-env:UserInstallation={profile_uri}",
                "--headless",
                "--norestore",
                "--nolockcheck",
                "--nodefault",
                "--nofirststartwizard",
                "--convert-to",
                "docx",
                "--outdir",
                out_dir,
                str(convert_input),
            ],
            timeout=timeout,
            capture_output=True,
            text=True,
        )
        produced = Path(out_dir) / f"{convert_input.stem}.docx"
        if proc.returncode != 0 or not produced.is_file():
            stderr_tail = (proc.stderr or "").strip()[-300:]
            raise RuntimeError(
                f"LibreOffice headless conversion failed (rc={proc.returncode}): {stderr_tail}"
            )
        with produced.open("rb") as out_fh:
            if not out_fh.read(4).startswith(ZIP_MAGIC):
                raise RuntimeError("Converted output is not a valid ZIP/OOXML archive.")
        _check_legacy_non_unicode_fonts(produced)
        shutil.move(str(produced), str(dest_docx))

    return dest_docx


def is_admin_quoc_hieu_table(tbl: etree._Element) -> bool:
    """Return True if table is a 2-column Vietnamese Quốc hiệu / Agency header frame."""
    rows = tbl.findall(f"./{QN_W_TR}")
    if not rows or len(rows) > 6:
        return False
    max_cols = max((len(r.findall(f"./{QN_W_TC}")) for r in rows), default=0)
    if max_cols > 3:
        return False
    txt = " ".join("".join(tbl.itertext()).split()).lower()
    return "cộng hòa xã hội chủ nghĩa việt nam" in txt or "độc lập - tự do - hạnh phúc" in txt


def is_admin_signature_table(tbl: etree._Element) -> tuple[bool, str]:
    """Detect whether `tbl` is a `Nơi nhận: | Chữ ký` table at ANY position and extract signer."""
    rows = tbl.findall(f"./{QN_W_TR}")
    if not rows or len(rows) > 10:
        return False, ""
    max_cols = max((len(r.findall(f"./{QN_W_TC}")) for r in rows), default=0)
    if max_cols > 3:
        return False, ""

    full_txt = " ".join("".join(tbl.itertext()).split()).lower()
    has_sig_marker = (
        "nơi nhận:" in full_txt
        or "lưu: vt" in full_txt
        or ("tm. chính phủ" in full_txt and "thủ tướng" in full_txt)
        or ("kt. bộ trưởng" in full_txt and "thứ trưởng" in full_txt)
    )
    if not has_sig_marker:
        return False, ""

    # Harvest signer name from rightmost column lines
    right_lines: list[str] = []
    for row in rows:
        cells = row.findall(f"./{QN_W_TC}")
        if len(cells) >= 2:
            for p in cells[-1].findall(f"./{QN_W_P}"):
                line = " ".join("".join(p.itertext()).split()).strip()
                if line:
                    right_lines.append(line)

    signer_candidate = ""
    for line in reversed(right_lines):
        cleaned = re.sub(r"^[\(\[\-\*\s]+|[\)\]\.\,\;\s]+$", "", line).strip()
        if not cleaned or len(cleaned) < 4 or len(cleaned) > 55:
            continue
        if _SIGNER_NOISE_RE.search(cleaned) or any(ch.isdigit() for ch in cleaned):
            continue
        words = cleaned.split()
        if 2 <= len(words) <= 6 and not cleaned.isupper():
            signer_candidate = cleaned
            break

    return True, signer_candidate


_ADMIN_PREAMBLE_LINE_RE = re.compile(
    r"^(?:cộng\s+hòa\s+xã\s+hội\s+chủ\s+nghĩa\s+việt\s+nam|độc\s+lập\s*[\-–—]\s*tự\s+do|"
    r"căn\s+cứ\s+|theo\s+đề\s+nghị\s+|xét\s+đề\s+nghị\s+|số\s*:)",
    re.IGNORECASE,
)
_TABLE_CAPTION_START_RE = re.compile(r"^(?:Bảng|Biểu|Table)\s+", re.IGNORECASE)


def partition_docx_zones(root: etree._Element, *, tag_dom: bool = True) -> DocxZoneSummary:
    """Partition direct children of `<w:body>` into the 5 canonical OKF v2.5 zones.

    Args:
        root: Parsed `word/document.xml` root element.
        tag_dom: If True, stamps `data-ccba-zone="<ZONE>"` onto `<w:tbl>` and `<w:p>`
            elements for O(1) downstream inspection in `table_extractor` and `vbpl_admin`.

    Returns:
        DocxZoneSummary with element/table zone mappings and harvested metadata.
    """
    summary = DocxZoneSummary()
    body = root.find(f".//{QN_W_BODY}")
    children = list(body) if body is not None else list(root)

    current_zone = ZONE_NORMATIVE_BODY
    seen_normative = False
    tbl_seq = 0

    for idx, child in enumerate(children):
        tag = child.tag
        if tag not in (QN_W_P, QN_W_TBL):
            continue

        text = " ".join("".join(child.itertext()).split()).strip()
        elem_zone = current_zone

        if tag == QN_W_TBL:
            is_sig, signer = is_admin_signature_table(child)
            if is_sig and current_zone != ZONE_FORM_TEMPLATES:
                elem_zone = ZONE_ADMIN_SIGNATURE
                if signer and not summary.signer:
                    summary.signer = signer
            elif not seen_normative and idx <= 4 and is_admin_quoc_hieu_table(child):
                current_zone = ZONE_ADMIN_HEADER
                elem_zone = ZONE_ADMIN_HEADER
                rows = child.findall(f"./{QN_W_TR}")
                if rows:
                    first_cells = rows[0].findall(f"./{QN_W_TC}")
                    if first_cells:
                        left_lines = [
                            " ".join("".join(p.itertext()).split()).strip()
                            for p in first_cells[0].findall(f"./{QN_W_P}")
                        ]
                        left_lines = [ln for ln in left_lines if ln and "số:" not in ln.lower()]
                        if left_lines and not summary.issued_by:
                            summary.issued_by = left_lines[0].rstrip("_").strip()
            elif current_zone in (
                ZONE_TECHNICAL_ANNEX,
                ZONE_FORM_TEMPLATES,
            ) and is_admin_quoc_hieu_table(child):
                current_zone = ZONE_FORM_TEMPLATES
                elem_zone = ZONE_FORM_TEMPLATES
            elif current_zone == ZONE_ADMIN_HEADER:
                seen_normative = True
                current_zone = ZONE_NORMATIVE_BODY
                elem_zone = ZONE_NORMATIVE_BODY
        elif tag == QN_W_P and text:
            if _APPENDIX_HEADING_RE.match(text):
                seen_normative = True
                if _FORM_APPENDIX_SUBTITLE_RE.search(text):
                    current_zone = ZONE_FORM_TEMPLATES
                else:
                    current_zone = ZONE_TECHNICAL_ANNEX
                elem_zone = current_zone
            elif current_zone == ZONE_TECHNICAL_ANNEX and (
                _FORM_HEADING_RE.match(text) or _FORM_APPENDIX_SUBTITLE_RE.match(text)
            ):
                current_zone = ZONE_FORM_TEMPLATES
                elem_zone = ZONE_FORM_TEMPLATES
            elif not seen_normative and (
                _NORMATIVE_START_RE.match(text) or _TABLE_CAPTION_START_RE.match(text)
            ):
                seen_normative = True
                current_zone = ZONE_NORMATIVE_BODY
                elem_zone = ZONE_NORMATIVE_BODY
            elif not seen_normative and idx <= 25 and _ADMIN_PREAMBLE_LINE_RE.match(text):
                current_zone = ZONE_ADMIN_HEADER
                elem_zone = ZONE_ADMIN_HEADER

        summary.element_zones[idx] = elem_zone
        if tag == QN_W_TBL:
            summary.table_zones[tbl_seq] = elem_zone
            tbl_seq += 1
        if tag_dom:
            child.set(CCBA_ZONE_ATTR, elem_zone)

    return summary
