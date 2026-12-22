"""Unit tests for ccba_pdf_prep.reader PyMuPDF-backed Deep Seams (Issue #1096)."""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

import ccba_pdf_prep
from ccba_pdf_prep import (
    PDFDocumentReader,
    PDFEmbeddedImage,
    PDFPageView,
    extract_pdf_page_texts,
    iter_pdf_embedded_images,
)
from ccba_pdf_prep import reader as reader_mod
from ccba_pdf_prep._pymupdf import _get_fitz

pytestmark = [pytest.mark.fast, pytest.mark.unit]


def _make_png_bytes(width: int, height: int) -> bytes:
    """Create a tiny in-memory RGB PNG of exact pixel dimensions."""
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(200, 210, 220)).save(buf, format="PNG")
    return buf.getvalue()


def _create_multi_page_pdf(pdf_path: Path) -> None:
    """Create a 3-page PDF with Vietnamese text and an embedded image on page 2."""
    fitz = _get_fitz()
    doc = fitz.open()
    for idx, line in enumerate(
        ("DANH MUC BAN VE - INDEX", "Dieu 1. Pham vi dieu chinh", "MAT BANG TANG 2 - KT-02")
    ):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 72), line)
        if idx == 1:
            page.insert_image(fitz.Rect(50, 120, 150, 160), stream=_make_png_bytes(100, 40))
    doc.save(str(pdf_path))
    doc.close()


def _create_embedded_images_pdf(pdf_path: Path) -> None:
    """Create a PDF with images at exact boundary (600x80) and strict-over bounds."""
    fitz = _get_fitz()
    doc = fitz.open()
    page = doc.new_page(width=800, height=600)
    page.insert_image(fitz.Rect(10, 10, 110, 50), stream=_make_png_bytes(100, 40))
    page.insert_image(fitz.Rect(10, 60, 610, 140), stream=_make_png_bytes(600, 80))
    page.insert_image(fitz.Rect(10, 150, 611, 230), stream=_make_png_bytes(601, 80))
    page.insert_image(fitz.Rect(10, 240, 110, 321), stream=_make_png_bytes(100, 81))
    doc.save(str(pdf_path))
    doc.close()


def test_public_reader_seams_exported_in_all() -> None:
    """Verify all 5 new reader symbols are declared in ccba_pdf_prep.__all__."""
    for sym in (
        "extract_pdf_page_texts",
        "iter_pdf_embedded_images",
        "PDFEmbeddedImage",
        "PDFDocumentReader",
        "PDFPageView",
    ):
        assert sym in ccba_pdf_prep.__all__
        assert getattr(ccba_pdf_prep, sym) is not None


def test_extract_pdf_page_texts_full_bounded_and_missing(tmp_path: Path) -> None:
    """Verify full text extraction, max_pages bounding, and exact FileNotFoundError."""
    with pytest.raises(FileNotFoundError, match="PDF not found"):
        extract_pdf_page_texts(tmp_path / "missing.pdf")

    pdf_path = tmp_path / "sample.pdf"
    _create_multi_page_pdf(pdf_path)

    all_pages = extract_pdf_page_texts(pdf_path)
    assert len(all_pages) == 3
    assert "INDEX" in all_pages[0]
    assert "Dieu 1" in all_pages[1]
    assert "KT-02" in all_pages[2]

    first_only = extract_pdf_page_texts(pdf_path, max_pages=1)
    assert len(first_only) == 1
    assert "INDEX" in first_only[0]

    assert extract_pdf_page_texts(pdf_path, max_pages=0) == []


def test_mupdf_display_errors_getter_and_refcounted_suppression(tmp_path: Path) -> None:
    """Verify no-arg mupdf_display_errors() contract and refcounted restoration."""
    fitz = _get_fitz()
    initial = bool(fitz.TOOLS.mupdf_display_errors())
    fitz.TOOLS.mupdf_display_errors(True)
    try:
        assert bool(fitz.TOOLS.mupdf_display_errors()) is True
        with reader_mod._suppress_mupdf_errors(fitz, True):
            assert bool(fitz.TOOLS.mupdf_display_errors()) is False
            with reader_mod._suppress_mupdf_errors(fitz, True):
                assert bool(fitz.TOOLS.mupdf_display_errors()) is False
            assert bool(fitz.TOOLS.mupdf_display_errors()) is False
        assert bool(fitz.TOOLS.mupdf_display_errors()) is True

        pdf_path = tmp_path / "quiet.pdf"
        _create_multi_page_pdf(pdf_path)
        pages = extract_pdf_page_texts(pdf_path, suppress_errors=True)
        assert len(pages) == 3
        assert bool(fitz.TOOLS.mupdf_display_errors()) is True
        assert reader_mod._SUPPRESS_REFCOUNT == 0
    finally:
        fitz.TOOLS.mupdf_display_errors(initial)


def test_iter_pdf_embedded_images_strict_bounds_and_errors(tmp_path: Path) -> None:
    """Verify strict > dimension gating (600x80 extracted; 601x80 & 100x81 skipped)."""
    with pytest.raises(FileNotFoundError, match="PDF not found"):
        list(iter_pdf_embedded_images(tmp_path / "missing.pdf"))

    pdf_path = tmp_path / "images.pdf"
    _create_embedded_images_pdf(pdf_path)

    items = list(iter_pdf_embedded_images(pdf_path, max_width_px=600, max_height_px=80))
    assert len(items) == 4
    by_dims = {(it.width_px, it.height_px): it for it in items}

    assert by_dims[(100, 40)].image_bytes is not None
    assert by_dims[(100, 40)].extract_error is None
    assert by_dims[(600, 80)].image_bytes is not None
    assert by_dims[(600, 80)].extract_error is None
    assert by_dims[(601, 80)].image_bytes is None
    assert by_dims[(601, 80)].extract_error is None
    assert by_dims[(100, 81)].image_bytes is None
    assert by_dims[(100, 81)].extract_error is None
    assert all(it.page_num == 1 for it in items)

    metadata_only = list(iter_pdf_embedded_images(pdf_path, extract_bytes=False))
    assert len(metadata_only) == 4
    assert all(it.image_bytes is None and it.extract_error is None for it in metadata_only)


def test_iter_pdf_embedded_images_extract_error_and_generator_cleanup(tmp_path: Path) -> None:
    """Verify corrupt xref populates extract_error and early break closes document."""
    pdf_path = tmp_path / "broken_xref.pdf"
    pdf_path.write_bytes(b"%PDF-1.4 dummy")

    fake_page = MagicMock()
    fake_page.get_images.return_value = [(10, 0, 50, 20), (11, 0, 40, 20)]
    fake_doc = MagicMock()
    fake_doc.__len__.return_value = 1
    fake_doc.__getitem__.return_value = fake_page
    fake_doc.extract_image.side_effect = [RuntimeError("corrupt stream"), {"image": b"PNGDATA"}]
    fake_fitz = MagicMock()
    fake_fitz.open.return_value = fake_doc

    with patch.object(reader_mod, "_get_fitz", return_value=fake_fitz):
        gen = iter_pdf_embedded_images(pdf_path, max_width_px=600, max_height_px=80)
        first = next(gen)
        assert isinstance(first, PDFEmbeddedImage)
        assert first.xref == 10
        assert first.image_bytes is None
        assert first.extract_error == "corrupt stream"
        gen.close()

    fake_doc.close.assert_called_once()


def test_pdf_document_reader_lifecycle_and_page_view(tmp_path: Path) -> None:
    """Verify PDFDocumentReader indexing, page metrics, idempotent close, and refcount."""
    with pytest.raises(FileNotFoundError, match="PDF not found"):
        PDFDocumentReader(tmp_path / "missing.pdf")

    pdf_path = tmp_path / "session.pdf"
    _create_multi_page_pdf(pdf_path)

    fitz = _get_fitz()
    initial = bool(fitz.TOOLS.mupdf_display_errors())
    fitz.TOOLS.mupdf_display_errors(True)
    try:
        reader = PDFDocumentReader(pdf_path, suppress_errors=True)
        # Suppression must not stay held across cached reader lifetime
        assert reader_mod._SUPPRESS_REFCOUNT == 0
        assert bool(fitz.TOOLS.mupdf_display_errors()) is True

        with reader as doc:
            assert len(doc) == 3
            assert isinstance(doc[0], PDFPageView)
            assert "INDEX" in doc[0].get_text("text")
            assert doc[0].width_mm == 209.9
            assert doc[0].height_mm == 297.0
            assert doc[0].image_count() == 0
            assert doc[1].image_count() == 1
            assert "KT-02" in doc[-1].get_text()
            assert [len(p.get_text().strip()) > 0 for p in doc] == [True, True, True]
            with pytest.raises(IndexError):
                _ = doc[99]
            assert reader_mod._SUPPRESS_REFCOUNT == 0

        assert reader.is_closed is True
        reader.close()  # idempotent
        with pytest.raises(ValueError, match="closed"):
            _ = len(reader)
        with pytest.raises(ValueError, match="closed"):
            _ = reader[0]
        stale_page = PDFPageView(reader, 0)
        with pytest.raises(ValueError, match="closed"):
            stale_page.get_text()
    finally:
        fitz.TOOLS.mupdf_display_errors(initial)
