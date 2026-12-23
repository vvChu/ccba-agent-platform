"""ccba-pdf-prep — Unified PDF Preprocessor for AI Vision Pipelines.

Primary Deep Seam:
    PDFProcessingPipeline — Segment, tile, and analyze PDF drawings end-to-end.
                            Call: pipeline.process(pdf_path, output_dir)

Document Skills (standalone utilities for PDF forms):
    fill_pdf_fields  — Fill interactive PDF form fields programmatically.
    get_field_info   — Inspect PDF form field metadata.
"""

from .composite import CompositeBuilder as CompositeBuilder
from .core import (
    MAX_RENDER_PIXELS as MAX_RENDER_PIXELS,
)
from .core import (
    PageDetail as PageDetail,
)
from .core import (
    PDFAnalyzer as PDFAnalyzer,
)
from .core import (
    PDFCategory as PDFCategory,
)
from .core import (
    PDFReport as PDFReport,
)
from .core import (
    Segment as Segment,
)
from .core import (
    get_blind_chunks as get_blind_chunks,
)
from .core import (
    get_pdf_page_count as get_pdf_page_count,
)
from .core import (
    render_page_to_image as render_page_to_image,
)
from .core import (
    render_page_to_image_stream as render_page_to_image_stream,
)
from .core import (
    split_pdf as split_pdf,
)
from .detector import TitleBlockDetector as TitleBlockDetector
from .detector import TitleBlockRegion as TitleBlockRegion
from .forms import (
    fill_pdf_fields as fill_pdf_fields,
)
from .forms import (
    get_field_info as get_field_info,
)
from .manipulation import (
    extract_pdf_pages_stream as extract_pdf_pages_stream,
)
from .manipulation import (
    extract_text_from_pdf as extract_text_from_pdf,
)
from .manipulation import (
    merge_pdfs as merge_pdfs,
)
from .manipulation import (
    parse_pages as parse_pages,
)
from .manipulation import (
    split_pdf_pages as split_pdf_pages,
)
from .media import (
    compute_frame_hash as compute_frame_hash,
)
from .media import (
    dedup_frames as dedup_frames,
)
from .media import (
    download_grid_image as download_grid_image,
)
from .media import (
    extract_storyboard_frames as extract_storyboard_frames,
)
from .media import (
    extract_video_frames as extract_video_frames,
)
from .media import (
    extract_youtube_video_id as extract_youtube_video_id,
)
from .media import (
    fetch_youtube_transcript as fetch_youtube_transcript,
)
from .media import (
    find_ffmpeg_bin as find_ffmpeg_bin,
)
from .media import (
    format_lesson_notes as format_lesson_notes,
)
from .media import (
    format_whisper_transcript as format_whisper_transcript,
)
from .media import (
    get_heatmap_peaks as get_heatmap_peaks,
)
from .media import (
    get_target_timestamps as get_target_timestamps,
)
from .media import (
    group_transcript_segments as group_transcript_segments,
)
from .pipeline import (
    PDFProcessingError as PDFProcessingError,
)
from .pipeline import (
    PDFProcessingPipeline as PDFProcessingPipeline,
)
from .pipeline import (
    ProcessingResult as ProcessingResult,
)
from .reader import (
    PDFDocumentReader as PDFDocumentReader,
)
from .reader import (
    PDFEmbeddedImage as PDFEmbeddedImage,
)
from .reader import (
    PDFPageView as PDFPageView,
)
from .reader import (
    extract_pdf_page_texts as extract_pdf_page_texts,
)
from .reader import (
    iter_pdf_embedded_images as iter_pdf_embedded_images,
)
from .vision import TileResult as TileResult
from .vision import VisionOptimizer as VisionOptimizer

__all__ = [
    # === PRIMARY DEEP SEAM (recommended entry point) ===
    # Use PDFProcessingPipeline.process(pdf_path, output_dir) for all PDF prep tasks.
    # Sub-modules (PDFAnalyzer, VisionOptimizer, etc.) are internal implementation
    # details and should NOT be imported directly by callers outside this package.
    "PDFProcessingPipeline",
    "ProcessingResult",
    "PDFProcessingError",
    # === PUBLIC DTOs (returned by PDFProcessingPipeline.process()) ===
    # These are stable data types needed to read the pipeline output.
    "PDFReport",
    "PDFCategory",
    "Segment",
    "PageDetail",
    # === DOCUMENT SKILLS (standalone utilities for PDF forms) ===
    "get_field_info",
    "fill_pdf_fields",
    # === PDF MANIPULATION DEEP SEAMS (Merge, Split, Extract) ===
    "merge_pdfs",
    "split_pdf_pages",
    "extract_text_from_pdf",
    "parse_pages",
    "get_pdf_page_count",
    "MAX_RENDER_PIXELS",
    "render_page_to_image",
    "render_page_to_image_stream",
    "extract_pdf_pages_stream",
    # === PYMUPDF READER DEEP SEAMS (Issue #1096 / ADR-0061) ===
    "extract_pdf_page_texts",
    "iter_pdf_embedded_images",
    "PDFEmbeddedImage",
    "PDFDocumentReader",
    "PDFPageView",
    # === MEDIA DEEP SEAMS (YouTube & Video extraction) ===
    "extract_youtube_video_id",
    "format_whisper_transcript",
    "group_transcript_segments",
    "fetch_youtube_transcript",
    "compute_frame_hash",
    "dedup_frames",
    "find_ffmpeg_bin",
    "extract_video_frames",
    "format_lesson_notes",
    "get_heatmap_peaks",
    "get_target_timestamps",
    "download_grid_image",
    "extract_storyboard_frames",
]

# ---------------------------------------------------------------------------
# Internals still importable for backward compatibility — but not part of the
# public API. Prefer using PDFProcessingPipeline instead of reaching into:
#   PDFAnalyzer, VisionOptimizer, TitleBlockDetector, CompositeBuilder,
#   TitleBlockRegion, TileResult, split_pdf, get_blind_chunks
# ---------------------------------------------------------------------------
