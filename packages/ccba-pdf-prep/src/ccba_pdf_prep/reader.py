"""PyMuPDF-backed PDF reader Deep Seams for ccba-pdf-prep (ADR-0061, Issue #1096).

Provides lazy-loaded, resource-safe Public Deep Seams for text extraction,
size-gated embedded image harvesting, and cached read-only document inspection
without leaking raw `pymupdf`/`fitz` objects across monorepo package boundaries.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._pymupdf import _get_fitz

_SUPPRESS_LOCK = threading.Lock()
_SUPPRESS_REFCOUNT = 0
_SAVED_DISPLAY_ERRORS = True


@contextmanager
def _suppress_mupdf_errors(fitz_mod: Any, enabled: bool) -> Iterator[None]:
    """Refcounted, lock-scoped suppression for process-global MuPDF stderr errors."""
    global _SUPPRESS_REFCOUNT, _SAVED_DISPLAY_ERRORS
    if not enabled:
        yield
        return

    with _SUPPRESS_LOCK:
        if _SUPPRESS_REFCOUNT == 0:
            _SAVED_DISPLAY_ERRORS = bool(fitz_mod.TOOLS.mupdf_display_errors())
            fitz_mod.TOOLS.mupdf_display_errors(False)
        _SUPPRESS_REFCOUNT += 1
    try:
        yield
    finally:
        with _SUPPRESS_LOCK:
            _SUPPRESS_REFCOUNT -= 1
            if _SUPPRESS_REFCOUNT == 0:
                fitz_mod.TOOLS.mupdf_display_errors(_SAVED_DISPLAY_ERRORS)


def _require_pdf_file(pdf_path: Path | str) -> Path:
    """Resolve and validate that pdf_path points to an existing regular file."""
    path = Path(pdf_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"PDF not found: {path}")
    return path


@dataclass(frozen=True)
class PDFEmbeddedImage:
    """Metadata and optional payload for an embedded image in a PDF page."""

    page_num: int
    xref: int
    width_px: int
    height_px: int
    image_bytes: bytes | None
    extract_error: str | None = None


def extract_pdf_page_texts(
    pdf_path: Path | str,
    *,
    max_pages: int | None = None,
    suppress_errors: bool = False,
) -> list[str]:
    """Extract per-page text strings using PyMuPDF with guaranteed cleanup.

    Args:
        pdf_path: Path to the target PDF file.
        max_pages: Optional upper bound on the number of leading pages to read.
        suppress_errors: If True, suppress MuPDF stderr diagnostics during the call.

    Returns:
        List of extracted text strings, one entry per read page.

    Raises:
        FileNotFoundError: If pdf_path does not exist or is not a file.
    """
    path = _require_pdf_file(pdf_path)
    fitz = _get_fitz()
    with _suppress_mupdf_errors(fitz, suppress_errors):
        doc = fitz.open(str(path))
        try:
            limit = len(doc) if max_pages is None else min(len(doc), max(0, max_pages))
            return [str(doc[i].get_text()) for i in range(limit)]
        finally:
            doc.close()


def _extract_image_payload(doc: Any, xref: int) -> tuple[bytes | None, str | None]:
    """Safely extract raw image bytes for a single PDF xref."""
    try:
        extracted = doc.extract_image(xref)
    except Exception as exc:
        return None, str(exc)
    payload = extracted.get("image") if isinstance(extracted, dict) else None
    if not isinstance(payload, (bytes, bytearray)):
        return None, f"Missing image bytes payload for xref={xref}"
    return bytes(payload), None


def _build_embedded_image(
    doc: Any,
    pg_idx: int,
    img_meta: tuple[Any, ...],
    max_width_px: int | None,
    max_height_px: int | None,
    extract_bytes: bool,
) -> PDFEmbeddedImage:
    """Build a single PDFEmbeddedImage entry with strict-greater pixel gating."""
    xref = int(img_meta[0])
    width_px = int(img_meta[2])
    height_px = int(img_meta[3])
    oversized = (max_height_px is not None and height_px > max_height_px) or (
        max_width_px is not None and width_px > max_width_px
    )
    if not extract_bytes or oversized:
        return PDFEmbeddedImage(
            page_num=pg_idx + 1,
            xref=xref,
            width_px=width_px,
            height_px=height_px,
            image_bytes=None,
        )
    img_bytes, extract_error = _extract_image_payload(doc, xref)
    return PDFEmbeddedImage(
        page_num=pg_idx + 1,
        xref=xref,
        width_px=width_px,
        height_px=height_px,
        image_bytes=img_bytes,
        extract_error=extract_error,
    )


def iter_pdf_embedded_images(
    pdf_path: Path | str,
    *,
    max_width_px: int | None = None,
    max_height_px: int | None = None,
    extract_bytes: bool = True,
) -> Iterator[PDFEmbeddedImage]:
    """Yield embedded images from a PDF with optional pixel-dimension gating.

    Oversized images (strictly exceeding max_width_px or max_height_px) yield
    `image_bytes=None` and `extract_error=None` without decoding image payloads.

    Args:
        pdf_path: Path to the target PDF file.
        max_width_px: Optional inclusive max width in pixels for payload extraction.
        max_height_px: Optional inclusive max height in pixels for payload extraction.
        extract_bytes: Whether to decode image bytes for in-bounds images.

    Yields:
        PDFEmbeddedImage entries in document page order (1-based page_num).

    Raises:
        FileNotFoundError: If pdf_path does not exist or is not a file.
    """
    path = _require_pdf_file(pdf_path)
    fitz = _get_fitz()
    doc = fitz.open(str(path))
    try:
        for pg_idx in range(len(doc)):
            for img_meta in doc[pg_idx].get_images():
                yield _build_embedded_image(
                    doc, pg_idx, img_meta, max_width_px, max_height_px, extract_bytes
                )
    finally:
        doc.close()


class PDFPageView:
    """Read-only page facade backed by an open PDFDocumentReader."""

    def __init__(self, reader: PDFDocumentReader, page_index: int) -> None:
        self._reader = reader
        self._page_index = page_index

    def _get_page(self) -> Any:
        return self._reader._get_raw_page(self._page_index)

    def get_text(self, option: str = "text") -> str:
        """Extract text from this page using the specified PyMuPDF text mode."""
        with self._reader._error_scope():
            return str(self._get_page().get_text(option))

    @property
    def width_mm(self) -> float:
        """Return page width in millimeters rounded to 1 decimal place."""
        with self._reader._error_scope():
            rect = self._get_page().rect
            return round(float(rect.width) * 25.4 / 72.0, 1)

    @property
    def height_mm(self) -> float:
        """Return page height in millimeters rounded to 1 decimal place."""
        with self._reader._error_scope():
            rect = self._get_page().rect
            return round(float(rect.height) * 25.4 / 72.0, 1)

    def image_count(self) -> int:
        """Return the number of images referenced on this page (full=True)."""
        with self._reader._error_scope():
            return len(self._get_page().get_images(full=True))


class PDFDocumentReader:
    """Resource-managed read-only PDF session for cached multi-page queries."""

    def __init__(self, pdf_path: Path | str, *, suppress_errors: bool = False) -> None:
        self._path = _require_pdf_file(pdf_path)
        self._suppress_errors = suppress_errors
        self._fitz = _get_fitz()
        with _suppress_mupdf_errors(self._fitz, self._suppress_errors):
            self._doc: Any | None = self._fitz.open(str(self._path))

    @property
    def is_closed(self) -> bool:
        """Return True if the underlying PDF document handle has been closed."""
        return self._doc is None

    @property
    def metadata(self) -> dict[str, str]:
        """Return normalized string-valued PDF info dictionary (`creator`, `producer`, etc.)."""
        doc = self._require_open_doc()
        raw = doc.metadata or {}
        return {str(k): str(v or "") for k, v in raw.items() if isinstance(k, str)}

    def _error_scope(self) -> Any:
        return _suppress_mupdf_errors(self._fitz, self._suppress_errors)

    def _require_open_doc(self) -> Any:
        if self._doc is None:
            raise ValueError("PDFDocumentReader is closed")
        return self._doc

    def _get_raw_page(self, index: int) -> Any:
        doc = self._require_open_doc()
        return doc[index]

    def __len__(self) -> int:
        doc = self._require_open_doc()
        return len(doc)

    def __getitem__(self, index: int) -> PDFPageView:
        doc = self._require_open_doc()
        total = len(doc)
        normalized = index + total if index < 0 else index
        if normalized < 0 or normalized >= total:
            raise IndexError(f"Page index {index} out of range for PDF with {total} pages")
        return PDFPageView(self, normalized)

    def __iter__(self) -> Iterator[PDFPageView]:
        total = len(self)
        for idx in range(total):
            yield PDFPageView(self, idx)

    def close(self) -> None:
        """Close the underlying PDF document handle (idempotent)."""
        if self._doc is not None:
            doc = self._doc
            self._doc = None
            with _suppress_mupdf_errors(self._fitz, self._suppress_errors):
                doc.close()

    def __enter__(self) -> PDFDocumentReader:
        self._require_open_doc()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()
