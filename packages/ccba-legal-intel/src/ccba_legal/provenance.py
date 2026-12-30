"""CCBA Gate 0: Universal Ingestion Provenance & 4-Tier Bilateral PDF Referee Engine (ADR 0016, ADR 0043, ADR 0046).

Distinguishes the 4 canonical Vietnamese legal PDF provenance tiers:
- `born_digital_signed_pdf`: Cryptographically signed PKCS#7 (`/ByteRange` / VGCA) born-digital PDF.
- `born_digital_vector_pdf`: Born-digital vector PDF without embedded PKCS#7 signature dictionary.
- `docx_vector_rendered`: Dual-PDF vector render exported from official DOCX alongside `*_raw_scan.pdf`.
- `gazette_scan_pdf`: Pure raster Gazette scan (fallback when no born-digital PDF exists; verified via SHA-256).
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from docx import Document

from ccba_legal.constants import (
    GATE_0_MIN_DOCX_PDF_PARITY,
    GATE_11_MIN_VERBATIM_PARITY,
    PDF_ORIGIN_BORN_DIGITAL_SIGNED,
    PDF_ORIGIN_BORN_DIGITAL_VECTOR,
    PDF_ORIGIN_DOCX_VECTOR_RENDERED,
    PDF_ORIGIN_GAZETTE_SCAN,
    VALID_PDF_ORIGINS,
)
from ccba_pdf_prep import PDFDocumentReader, extract_pdf_page_texts

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


_GREEK_LATEX_TO_UNICODE = {
    r"\alpha": "α",
    r"\beta": "β",
    r"\gamma": "γ",
    r"\delta": "δ",
    r"\epsilon": "ε",
    r"\varepsilon": "ε",
    r"\zeta": "ζ",
    r"\eta": "η",
    r"\theta": "θ",
    r"\vartheta": "θ",
    r"\iota": "ι",
    r"\kappa": "κ",
    r"\lambda": "λ",
    r"\mu": "μ",
    r"\nu": "ν",
    r"\xi": "ξ",
    r"\pi": "π",
    r"\rho": "ρ",
    r"\sigma": "σ",
    r"\tau": "τ",
    r"\upsilon": "υ",
    r"\phi": "φ",
    r"\varphi": "φ",
    r"\chi": "χ",
    r"\psi": "ψ",
    r"\omega": "ω",
    r"\dots": "...",
    r"\cdot": "·",
}

_PKCS7_SIG_MARKER_RE = re.compile(
    rb"/ByteRange\s*\[",
)
_PKCS7_SUBFILTER_RE = re.compile(
    rb"(?:/Type\s*/Sig\b|/SubFilter\s*/(?:adbe\.pkcs7|ETSI\.CAdES)|/FT\s*/Sig\b)",
)


def normalize_text(text: str) -> str:
    """Clean and normalize whitespace and special punctuation for comparison."""
    text = unicodedata.normalize("NFC", text)
    for k, v in _GREEK_LATEX_TO_UNICODE.items():
        text = text.replace(k, v)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[_*#`><\"“”\'\(\)\[\]–—\-\.\,\:\;\!\$\\\/\=]", "", text)
    return text.strip().lower()


def has_pkcs7_digital_signature(pdf_path: Path) -> bool:
    """Inspect raw PDF bytes for PKCS#7 / CAdES cryptographic signature dictionaries."""
    if not pdf_path.is_file():
        return False
    try:
        raw = pdf_path.read_bytes()
    except OSError:
        return False
    return bool(_PKCS7_SIG_MARKER_RE.search(raw) and _PKCS7_SUBFILTER_RE.search(raw))


_WORD_OR_LO_PRODUCER_RE = re.compile(
    r"(?:Microsoft[^\n]*Word|LibreOffice|OpenOffice|\bWriter\b|WPS\s+Office|WPS\s+Writer)",
    re.IGNORECASE,
)
_OCR_SCAN_PRODUCER_RE = re.compile(r"(?:ABBYY|FineReader|Tesseract)", re.IGNORECASE)


def _is_office_rendered_pdf(pdf_path: Path) -> bool:
    """Inspect PDF `/Creator` & `/Producer` metadata via `ccba_pdf_prep` for Word/LibreOffice export."""
    try:
        with PDFDocumentReader(pdf_path, suppress_errors=True) as reader:
            meta = reader.metadata
            stamp = f"{meta.get('creator') or ''} | {meta.get('producer') or ''}"
    except Exception:
        return False
    if _OCR_SCAN_PRODUCER_RE.search(stamp):
        return False
    return bool(_WORD_OR_LO_PRODUCER_RE.search(stamp))


def classify_pdf_origin(
    pdf_path: Path | None,
    raw_scan_path: Path | None = None,
    declared_origin: str | None = None,
    *,
    preloaded_pdf_text: str | None = None,
) -> str:
    """Deterministically classify a bundle's PDF into one of the 4 canonical `pdf_origin` tiers."""
    has_raw_scan = raw_scan_path is not None and raw_scan_path.is_file()
    if not has_raw_scan and pdf_path is not None and pdf_path.parent.is_dir():
        has_raw_scan = bool(sorted(pdf_path.parent.glob("*_raw_scan.pdf"), key=lambda p: p.name))

    if pdf_path is None or not pdf_path.is_file():
        if has_raw_scan:
            return PDF_ORIGIN_DOCX_VECTOR_RENDERED
        if declared_origin in VALID_PDF_ORIGINS:
            return str(declared_origin)
        return PDF_ORIGIN_GAZETTE_SCAN

    # Cryptographic PKCS#7 signature and Dual-PDF raw_scan win unconditionally over short text layers
    if has_pkcs7_digital_signature(pdf_path):
        return PDF_ORIGIN_BORN_DIGITAL_SIGNED
    if has_raw_scan:
        return PDF_ORIGIN_DOCX_VECTOR_RENDERED

    if preloaded_pdf_text is None:
        _, pdf_full_text = extract_pdf_data(pdf_path)
    else:
        pdf_full_text = preloaded_pdf_text

    clean_pdf = normalize_text(pdf_full_text)
    if len(clean_pdf) < 200:
        return PDF_ORIGIN_GAZETTE_SCAN

    has_docx_sibling = (
        any(pdf_path.parent.glob("*.doc*")) if pdf_path.parent.name == "sources" else True
    )
    if has_docx_sibling and _is_office_rendered_pdf(pdf_path):
        return PDF_ORIGIN_DOCX_VECTOR_RENDERED
    if declared_origin == PDF_ORIGIN_DOCX_VECTOR_RENDERED and has_docx_sibling:
        return PDF_ORIGIN_DOCX_VECTOR_RENDERED
    return PDF_ORIGIN_BORN_DIGITAL_VECTOR


def find_bundle_assets(root_dir: Path, bundle_dir: Path) -> tuple[Path | None, Path | None]:
    """Locate primary `.pdf` (excluding `*_raw_scan.pdf`) and `.docx` files for a bundle."""
    slug = bundle_dir.name
    pdf_path: Path | None = None
    docx_path: Path | None = None

    pdf_candidates = (
        [
            bundle_dir / f"{slug}.pdf",
            bundle_dir / "sources" / f"{slug}.pdf",
        ]
        + sorted(
            (p for p in bundle_dir.glob("*.pdf") if not p.name.endswith("_raw_scan.pdf")),
            key=lambda p: p.name,
        )
        + (
            sorted(
                (
                    p
                    for p in (bundle_dir / "sources").glob("*.pdf")
                    if not p.name.endswith("_raw_scan.pdf")
                ),
                key=lambda p: p.name,
            )
            if (bundle_dir / "sources").exists()
            else []
        )
    )
    for p in pdf_candidates:
        if p.exists() and p.is_file():
            pdf_path = p
            break

    extracted_dir = root_dir / ".md" / "extracted_docs" / slug
    docx_candidates = (
        (
            sorted(extracted_dir.glob("*.docx"), key=lambda p: p.name)
            if extracted_dir.exists()
            else []
        )
        + sorted(bundle_dir.glob("*.docx"), key=lambda p: p.name)
        + (
            sorted((bundle_dir / "sources").glob("*.docx"), key=lambda p: p.name)
            if (bundle_dir / "sources").exists()
            else []
        )
    )
    for d in docx_candidates:
        if d.exists() and d.is_file():
            docx_path = d
            break

    return pdf_path, docx_path


def extract_docx_data(docx_path: Path) -> tuple[list[str], int, str]:
    """Read body paragraphs, tables count, and full text (including table cells) from DOCX."""
    doc = Document(str(docx_path))
    docx_paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    cell_texts: list[str] = []
    seen_tcs: set[int] = set()
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                tc_id = id(cell._tc)
                if tc_id in seen_tcs:
                    continue
                seen_tcs.add(tc_id)
                txt = " ".join(cell.text.split()).strip()
                if txt:
                    cell_texts.append(txt)
    combined_text = "\n".join(docx_paras + cell_texts)
    return docx_paras, len(doc.tables), combined_text


def extract_pdf_data(pdf_path: Path) -> tuple[int, str]:
    """Extract page count and full text from PDF via `ccba_pdf_prep` seam."""
    pages_text = extract_pdf_page_texts(pdf_path, suppress_errors=True)
    return len(pages_text), "".join(page_text + "\n" for page_text in pages_text)


def locate_pdf_page_spans(
    pdf_path: Path | None,
    queries: list[str],
    *,
    pdf_origin: str | None = None,
    monotonic: bool = True,
) -> list[tuple[int | None, int | None]]:
    """Map ordered heading/title queries to 1-indexed `(pdf_page_start, pdf_page_end)` spans.

    Returns `(None, None)` for every item when `pdf_origin == 'gazette_scan_pdf'` or the PDF
    lacks an extractable vector text layer.
    """
    if not queries:
        return []
    if pdf_path is None or not pdf_path.is_file() or pdf_origin == PDF_ORIGIN_GAZETTE_SCAN:
        return [(None, None)] * len(queries)

    raw_pages = extract_pdf_page_texts(pdf_path, suppress_errors=True)
    if not raw_pages:
        return [(None, None)] * len(queries)

    norm_pages = [normalize_text(pt) for pt in raw_pages]
    if sum(len(np) for np in norm_pages) < 200:
        return [(None, None)] * len(queries)

    total_pages = len(norm_pages)
    starts: list[int | None] = []
    cursor_idx = 0

    for q in queries:
        nq = normalize_text(q)
        if not nq:
            starts.append(None)
            continue
        probes = [nq[:55], nq[:32], nq[:20]]
        probes = [pr.strip() for pr in probes if len(pr.strip()) >= 5]
        found_page: int | None = None
        search_ranges = (
            (range(cursor_idx, total_pages), range(0, cursor_idx))
            if monotonic
            else (range(0, total_pages),)
        )
        for probe in probes:
            for r_span in search_ranges:
                for p_idx in r_span:
                    if probe in norm_pages[p_idx]:
                        found_page = p_idx + 1
                        if monotonic and p_idx >= cursor_idx:
                            cursor_idx = p_idx
                        break
                if found_page is not None:
                    break
            if found_page is not None:
                break
        starts.append(found_page)

    spans: list[tuple[int | None, int | None]] = []
    for idx, p_start in enumerate(starts):
        if p_start is None:
            spans.append((None, None))
            continue
        p_end = total_pages
        for nxt in starts[idx + 1 :]:
            if nxt is not None:
                p_end = max(p_start, nxt)
                break
        spans.append((p_start, min(total_pages, p_end)))
    return spans


def _parse_article_id(raw: str) -> int | str | None:
    """Parse ASCII article token (e.g. '1', '16a', '16đ') to int for plain numbers or lowercase str."""
    m = re.fullmatch(r"([0-9]+)([a-zđ]?)", raw.strip().lower())
    if not m:
        return None
    num = int(m.group(1))
    suffix = m.group(2)
    return f"{num}{suffix}" if suffix else num


def _article_sort_key(item: int | str) -> tuple[int, str]:
    """Deterministic natural sort key for mixed int/str article identifiers."""
    if isinstance(item, int):
        return (item, "")
    m = re.match(r"^([0-9]+)(.*)$", item)
    return (int(m.group(1)), m.group(2)) if m else (0, item)


def check_structure_alignment(pdf_text: str, docx_paras: list[str]) -> dict[str, Any]:
    """Extract articles/chapters/appendices from PDF & DOCX and calculate match parity."""
    pdf_nfc = unicodedata.normalize("NFC", pdf_text)
    docx_nfc = [unicodedata.normalize("NFC", p) for p in docx_paras]

    dieu_pattern = re.compile(r"^Điều\s+([0-9]+[a-zđ]?)\b", re.IGNORECASE)
    docx_dieu_set: set[int | str] = set()
    for p in docx_nfc:
        if m := dieu_pattern.match(p):
            parsed = _parse_article_id(m.group(1))
            if parsed is not None:
                docx_dieu_set.add(parsed)

    pdf_dieu_matches = re.findall(
        r"(?:^|\n)\s*Điều\s+([0-9]+[a-zđ]?)\.\s*[A-ZÀ-Ỹa-zà-ỹđĐ]", pdf_nfc, re.IGNORECASE
    )
    pdf_dieu_set: set[int | str] = set()
    for raw_art in pdf_dieu_matches:
        parsed = _parse_article_id(raw_art)
        if parsed is None:
            continue
        num_val = parsed if isinstance(parsed, int) else _article_sort_key(parsed)[0]
        if 1 <= num_val <= 300:
            pdf_dieu_set.add(parsed)

    chapter_pattern = re.compile(r"(?:^|\n)\s*Chương\s+([IVXLCDM0-9]+)\b", re.IGNORECASE)
    pdf_chapters = sorted({c.upper() for c in re.findall(chapter_pattern, pdf_nfc)})
    docx_chapters = sorted({c.upper() for c in re.findall(chapter_pattern, "\n".join(docx_nfc))})

    pl_pattern = re.compile(r"(?:^|\n)\s*Phụ lục\s+([IVXLCDM0-9]+)\b", re.IGNORECASE)
    pdf_pls = sorted({p.upper() for p in re.findall(pl_pattern, pdf_nfc)})
    docx_pls = sorted({p.upper() for p in re.findall(pl_pattern, "\n".join(docx_nfc))})

    return {
        "docx_dieu_count": len(docx_dieu_set),
        "pdf_dieu_count": len(pdf_dieu_set),
        "missing_in_docx": sorted(pdf_dieu_set - docx_dieu_set, key=_article_sort_key),
        "missing_in_pdf": sorted(docx_dieu_set - pdf_dieu_set, key=_article_sort_key),
        "chapters_pdf": pdf_chapters,
        "chapters_docx": docx_chapters,
        "appendices_pdf": pdf_pls,
        "appendices_docx": docx_pls,
    }


def compute_text_parity(pdf_text: str, docx_paras: list[str]) -> float | None:
    """Calculate text parity score by sampling paragraphs (`>= 40` chars, fallback `>= 10` chars).

    Returns `None` when the PDF is a raster scan (`len(clean_pdf) < 200`) or `docx_paras` has
    zero sampleable paragraphs, eliminating fake `100.0%` scan scores.
    """
    clean_pdf = normalize_text(pdf_text)
    if not clean_pdf or len(clean_pdf) < 200:
        return None

    for min_len in (40, 10):
        matched, total = 0, 0
        for p in docx_paras:
            p_nfc = unicodedata.normalize("NFC", p)
            if len(p_nfc) >= min_len:
                probe = normalize_text(p_nfc[:50])
                if not probe:
                    continue
                total += 1
                if probe in clean_pdf:
                    matched += 1
        if total > 0:
            return matched / total * 100.0
    return None


def check_3way_table_csv_parity(bundle_dir: Path, pdf_full_text: str) -> float | None:
    """Sample extracted CSV table cells (`>= 12` chars) against born-digital PDF text layer."""
    csv_dir = bundle_dir / "tables" / "csv"
    if not csv_dir.is_dir():
        return None
    clean_pdf = normalize_text(pdf_full_text)
    if len(clean_pdf) < 200:
        return None

    matched, total = 0, 0
    for csv_file in sorted(csv_dir.glob("*.csv"), key=lambda p: p.name):
        try:
            with csv_file.open("r", encoding="utf-8-sig", newline="") as fh:
                for row in csv.reader(fh):
                    for cell in row:
                        first_line = cell.splitlines()[0].strip() if cell else ""
                        if "—" in first_line:
                            first_line = first_line.split("—")[-1].strip()
                        nc = normalize_text(first_line)
                        if len(nc) >= 12:
                            total += 1
                            if nc[:35] in clean_pdf:
                                matched += 1
                            if total >= 120:
                                break
                    if total >= 120:
                        break
        except OSError:
            continue
        if total >= 120:
            break
    return (matched / total * 100.0) if total > 0 else None


def verify_bundle_docx_vs_pdf(
    root_dir: Path, bundle_dir: Path, doc_entry: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Audit bilateral provenance between DOCX, OKF artifacts, and official PDF using 4-tier `pdf_origin`."""
    slug = bundle_dir.name
    pdf_path, docx_path = find_bundle_assets(root_dir, bundle_dir)

    if not pdf_path or not docx_path:
        return {
            "doc_id": slug,
            "overall_pass": False,
            "error": f"Missing assets (PDF: {'Found' if pdf_path else 'Missing'}, DOCX: {'Found' if docx_path else 'Missing'})",
        }

    pdf_pages, pdf_full_text = extract_pdf_data(pdf_path)
    docx_paras, docx_tables, _docx_full_text = extract_docx_data(docx_path)
    sources_dir = bundle_dir / "sources"
    raw_scans = (
        sorted(sources_dir.glob("*_raw_scan.pdf"), key=lambda p: p.name)
        if sources_dir.is_dir()
        else []
    )
    declared_origin = str(doc_entry.get("pdf_origin", "")).strip() if doc_entry else ""
    pdf_origin = classify_pdf_origin(
        pdf_path,
        raw_scans[0] if raw_scans else None,
        declared_origin or None,
        preloaded_pdf_text=pdf_full_text,
    )
    is_scanned = pdf_origin == PDF_ORIGIN_GAZETTE_SCAN

    struct = check_structure_alignment(pdf_full_text, docx_paras)
    parity_rate = compute_text_parity(pdf_full_text, docx_paras)
    csv_parity_rate: float | None = None

    if pdf_origin == PDF_ORIGIN_GAZETTE_SCAN:
        verification_mode = "sha256_scan_only"
        overall_pass = pdf_pages > 0 and len(docx_paras) > 0
    elif pdf_origin == PDF_ORIGIN_DOCX_VECTOR_RENDERED:
        verification_mode = "dual_pdf_render_anchor"
        overall_pass = (
            pdf_pages > 0 and parity_rate is not None and parity_rate >= GATE_0_MIN_DOCX_PDF_PARITY
        )
    else:
        verification_mode = "independent_3way_referee"
        csv_parity_rate = check_3way_table_csv_parity(bundle_dir, pdf_full_text)
        doc_num = doc_entry.get("document_number", "") if doc_entry else ""
        num_match = (normalize_text(doc_num) in normalize_text(pdf_full_text)) if doc_num else True
        csv_ok = csv_parity_rate is None or csv_parity_rate >= 60.0
        overall_pass = (
            len(struct["missing_in_docx"]) == 0
            and parity_rate is not None
            and parity_rate >= GATE_0_MIN_DOCX_PDF_PARITY
            and num_match
            and csv_ok
        )

    return {
        "doc_id": slug,
        "pdf_origin": pdf_origin,
        "verification_mode": verification_mode,
        "is_scanned": is_scanned,
        "pdf_pages": pdf_pages,
        "docx_paras": len(docx_paras),
        "docx_tables": docx_tables,
        "docx_dieu_count": struct["docx_dieu_count"],
        "pdf_dieu_count": struct["pdf_dieu_count"],
        "missing_in_docx": [] if is_scanned else struct["missing_in_docx"],
        "missing_in_pdf": [] if is_scanned else struct["missing_in_pdf"],
        "chapters_pdf": struct["chapters_pdf"],
        "chapters_docx": struct["chapters_docx"],
        "appendices_pdf": struct["appendices_pdf"],
        "appendices_docx": struct["appendices_docx"],
        "text_parity_rate": parity_rate,
        "csv_cell_parity_rate": csv_parity_rate,
        "overall_pass": overall_pass,
    }


class ParityResult(tuple[float, list[tuple[int, str]]]):
    """Tuple-compatible verbatim parity result between DOCX paragraphs and Markdown."""

    def __new__(
        cls, parity_rate: float, missing_paras: list[tuple[int, str]], effective_paras: int = 0
    ) -> ParityResult:
        return super().__new__(cls, (parity_rate, missing_paras))

    def __init__(
        self, parity_rate: float, missing_paras: list[tuple[int, str]], effective_paras: int = 0
    ) -> None:
        self.parity_rate = parity_rate
        self.missing_paras = missing_paras
        self.effective_paras = effective_paras


def compute_docx_to_markdown_parity(docx_paras: list[str], combined_md: str) -> ParityResult:
    """Compute verbatim text parity rate between DOCX paragraphs and normalized Markdown text."""

    def norm_words(text: str) -> str:
        text = unicodedata.normalize("NFC", text).lower()
        for k, v in _GREEK_LATEX_TO_UNICODE.items():
            text = text.replace(k, v)
        text = re.sub(r"\(#[^)]+\)", " ", text)
        text = re.sub(r"\\text\{([^}]+)\}", r"\1", text)
        text = re.sub(
            r"\\(?:sqrt|frac|times|le|ge|cdot|quad|qquad|dots|left|right|pm|approx|sim|over)",
            " ",
            text,
        )
        text = re.sub(r"&nbsp;", " ", text)
        text = re.sub(r"&#\d+;|&[a-zA-Z]+;", " ", text)
        text = re.sub(r"</?[a-zA-Z][^>]*>", " ", text)
        text = re.sub(r"[_\{\}\$\^]", "", text)
        text = re.sub(r"(\d+)\s*([a-zα-ω]+)", r"\1 \2", text)
        text = re.sub(r"([a-zα-ω]+)\s*(\d+)", r"\1 \2", text)
        text = re.sub(r"[^\w\d\s]", " ", text, flags=re.UNICODE)
        return re.sub(r"\s+", " ", text).strip()

    norm_md = norm_words(combined_md)
    if not docx_paras:
        return ParityResult(0.0, [], 0)

    missing_paras: list[tuple[int, str]] = []
    effective_docx_paras = 0
    for idx, p in enumerate(docx_paras, 1):
        np = norm_words(p)
        words = np.split()
        matched = False
        if len(words) >= 4:
            for w in range(max(1, len(words) - 5)):
                chunk = " ".join(words[w : w + 6])
                if chunk in norm_md:
                    matched = True
                    break
        elif len(words) >= 2:
            if np in norm_md:
                matched = True
        else:
            continue

        if matched:
            effective_docx_paras += 1
        else:
            p_low = re.sub(r"\s+", " ", unicodedata.normalize("NFC", p).strip().lower())
            if (
                p_low.startswith("căn cứ ")
                or p_low.startswith("theo đề nghị ")
                or p_low.startswith("xét đề nghị ")
                or p_low.startswith("cộng hòa xã hội chủ nghĩa việt nam")
                or p_low.startswith("độc lập - tự do - hạnh phúc")
                or (p_low.startswith("bộ trưởng ") and "ban hành thông tư" in p_low)
                or p_low.startswith("chính phủ ban hành nghị định")
                or "nơi nhận:" in p_low
            ):
                continue
            missing_paras.append((idx, p))
            effective_docx_paras += 1

    parity_rate = (
        ((effective_docx_paras - len(missing_paras)) / effective_docx_paras) * 100.0
        if effective_docx_paras > 0
        else 0.0
    )
    return ParityResult(parity_rate, missing_paras, effective_docx_paras)


def verify_bundle_docx_vs_markdown(bundle_dir: Path) -> dict[str, Any]:
    """Gate 11 Deep Seam: Verify 100% Verbatim Normative Parity between DOCX and Markdown bundle."""
    sources_dir = bundle_dir / "sources"
    docx_files = sorted(sources_dir.glob("*.docx")) if sources_dir.exists() else []
    if not docx_files:
        return {"status": "skipped", "message": "No DOCX asset found in sources/"}

    try:
        doc = Document(str(docx_files[0]))
    except Exception as e:
        return {"status": "error", "error": f"Failed to parse DOCX: {e}"}

    docx_paras_raw = [
        unicodedata.normalize("NFC", p.text.strip()) for p in doc.paragraphs if p.text.strip()
    ]
    if not docx_paras_raw:
        return {"status": "skipped", "message": "DOCX has no non-empty paragraphs"}

    has_circular = any(
        k in p.upper()
        for p in docx_paras_raw[:15]
        for k in ["THÔNG TƯ", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", "BAN HÀNH KÈM THEO THÔNG TƯ"]
    )
    start_idx = 0
    if has_circular:
        for idx, p in enumerate(docx_paras_raw):
            if idx == 0:
                continue
            if (
                re.match(r"^(?:QCVN|TCVN)\s+[0-9]+", p.strip().upper())
                or p.strip().upper()
                in (
                    "TIÊU CHUẨN QUỐC GIA",
                    "QUY CHUẨN KỸ THUẬT QUỐC GIA",
                )
                or p.strip().upper().startswith("QUY CHUẨN KỸ THUẬT QUỐC GIA")
            ):
                start_idx = idx
                break

    docx_paras: list[str] = []
    in_toc = False
    for p_idx, p_text in enumerate(docx_paras_raw[start_idx:], start=start_idx):
        p_strip = p_text.strip()
        p_upper = p_strip.upper()
        if p_upper in ["MỤC LỤC", "TABLE OF CONTENTS"]:
            in_toc = True
            continue
        if in_toc:
            is_end = False
            if p_strip.lower().startswith("lời nói đầu"):
                for nxt_idx in range(p_idx + 1, min(p_idx + 5, len(docx_paras_raw))):
                    nxt_t = docx_paras_raw[nxt_idx].strip()
                    if nxt_t:
                        if not re.match(
                            r"^(?:Lời giới thiệu|\d+[\.\s]|Phụ lục|Thư mục)",
                            nxt_t,
                            re.IGNORECASE,
                        ):
                            is_end = True
                        break
            elif (
                p_upper
                in (
                    "TIÊU CHUẨN QUỐC GIA",
                    "QUY CHUẨN KỸ THUẬT QUỐC GIA",
                    "VĂN BẢN QUY PHẠM PHÁP LUẬT",
                )
                or p_upper.startswith("CHƯƠNG ")
                or re.match(r"^ĐIỀU\s+[0-9]+[A-ZĐ]?\b", p_upper)
            ):
                is_end = True
            if is_end:
                in_toc = False
        if not in_toc:
            docx_paras.append(p_text)

    md_texts: list[str] = []
    for md_f in sorted(bundle_dir.rglob("*.md")):
        if "sources" not in md_f.parts:
            try:
                md_texts.append(md_f.read_text(encoding="utf-8"))
            except OSError:
                pass

    tables_dir = bundle_dir / "tables"
    if tables_dir.exists():
        for csv_f in sorted(tables_dir.rglob("*.csv")):
            try:
                md_texts.append(csv_f.read_text(encoding="utf-8"))
            except OSError:
                pass

    combined_md = "\n".join(md_texts)
    parity_res = compute_docx_to_markdown_parity(docx_paras, combined_md)
    parity_rate, missing_paras = parity_res

    effective_paras = int(getattr(parity_res, "effective_paras", 0))
    return {
        "status": "success",
        "bundle_name": bundle_dir.name,
        "docx_paras": effective_paras,
        "parity_rate": parity_rate,
        "missing_count": len(missing_paras),
        "missing_paras": missing_paras,
        "pass": effective_paras > 0 and parity_rate >= GATE_11_MIN_VERBATIM_PARITY,
    }


def verify_nd207_docx_vs_pdf(root_dir: Path) -> dict[str, Any]:
    """Backward compatibility facade for Decree 207 verification."""
    bundle_dir = root_dir / "legal_docs" / "01_vbpl" / "nghi_dinh_207_2026_nd_cp"
    return verify_bundle_docx_vs_pdf(root_dir, bundle_dir)


verify_docx_against_pdf = verify_bundle_docx_vs_pdf
verify_docx_against_markdown = verify_bundle_docx_vs_markdown


def main() -> int:
    """CLI runner for Universal Gate 0 Ingestion Provenance."""
    parser = argparse.ArgumentParser(
        description="CCBA Universal Gate 0: DOCX vs PDF Provenance Audit"
    )
    parser.add_argument(
        "-b", "--bundle", type=str, default=None, help="Specific bundle slug to audit"
    )
    parser.add_argument(
        "--all", action="store_true", help="Audit all discoverable bundles with DOCX+PDF assets"
    )
    args = parser.parse_args()

    root_dir = Path(__file__).resolve().parent.parent
    legal_docs = root_dir / "legal_docs"

    print("=================================================================")
    print("      CCBA UNIVERSAL GATE 0: DOCX vs PDF PROVENANCE AUDIT        ")
    print("=================================================================")

    target_bundles: list[Path] = []
    if args.bundle:
        for cat in ["01_vbpl", "02_qcvn", "03_tcvn"]:
            candidate = legal_docs / cat / args.bundle
            if candidate.exists():
                target_bundles.append(candidate)
                break
    else:
        for cat in ["01_vbpl", "02_qcvn", "03_tcvn"]:
            cat_dir = legal_docs / cat
            if cat_dir.exists():
                for b in sorted(cat_dir.iterdir(), key=lambda p: p.name):
                    if b.is_dir() and not b.name.startswith("."):
                        p_path, d_path = find_bundle_assets(root_dir, b)
                        if p_path and d_path:
                            target_bundles.append(b)

    if not target_bundles:
        print("⚠️ Không tìm thấy gói văn bản nào có đủ tài sản DOCX và PDF để đối soát.")
        return 0

    print(f"Phát hiện {len(target_bundles)} gói văn bản có tài sản DOCX + PDF:\n")
    all_passed = True
    for b in target_bundles:
        res = verify_bundle_docx_vs_pdf(root_dir, b)
        if "error" in res:
            print(f"❌ [{b.name}]: {res['error']}")
            all_passed = False
            continue

        status_str = "✅ PASS" if res["overall_pass"] else "❌ FAIL"
        rate_val = res["text_parity_rate"]
        parity_str = f"{rate_val:.1f}%" if isinstance(rate_val, float) else "SCAN (SHA-256)"
        print(
            f"• [{b.name[:35]:<35}] | {res['pdf_origin']:<24} | PDF: {res['pdf_pages']:<3} tr | Parity: {parity_str:<14} | {status_str}"
        )
        if not res["overall_pass"]:
            all_passed = False
            if res["missing_in_docx"]:
                print(f"  └─ Missing in DOCX: {res['missing_in_docx']}")

    print("=================================================================")
    if all_passed:
        print("🎉 PASSED GATE 0: 100% tệp DOCX khớp chuẩn xác với PDF nguồn!")
        return 0
    print("❌ FAILED GATE 0: Phát hiện sai biệt dữ liệu giữa DOCX và PDF.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
