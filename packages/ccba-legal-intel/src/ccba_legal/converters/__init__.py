"""Modular converters package for CCBA Legal Intelligence Platform."""

from __future__ import annotations

from ._openxml_sym_decoder import is_signature_block_table_v25
from ._standard_visual_rehydrator import rehydrate_standard_visual_fidelity
from ._table_cell_media_router import (
    extract_docx_table_cell_diagrams,
    rehydrate_table_cell_media_and_grids,
)
from ._table_headerless_guard_v25 import (
    build_synthetic_headers_v25,
    clean_math_html_br_in_rows_v25,
    clean_table_footnotes_v25,
    dedupe_footnote_entries_v25,
    detach_trailing_footnote_rows_v25,
    distribute_vbhn_bracketed_endnotes_v25,
    fold_near_duplicate_headers_and_subheaders_v25,
    is_headerless_data_grid,
    merge_duplicate_continuation_tables_v25,
    prune_trailing_orphan_columns_v25,
    repair_span_and_group_rows_v25,
)
from ._table_schema_v25 import (
    build_table_rows_dicts,
    normalize_staged_tables_json_v25,
    write_table_json_v25,
)
from ._vbpl_appendix_renderer import extract_vbpl_appendices_from_docx
from ._vbpl_primary_body_rehydrator import rehydrate_vbpl_primary_markdown
from ._vbpl_template_helpers import write_templates_catalog_v25
from ._vision_tiny_preprocessor import (
    audit_formula_symbol_consistency,
    can_safely_expand_stacked_table,
    classify_table_cell_media,
    extract_symbol_vocabulary_from_texts,
    iter_raw_math_spans,
    normalize_latex_nfc,
    unfold_two_up_parallel_table,
)
from ._visual_fidelity_round5_v25 import (
    apply_verified_formula_and_table_overrides_v25,
    normalize_markdown_inline_tables_and_headings_v25,
    rehydrate_broken_grid_tables_from_docx_v25,
)
from .archetype_scanner import DocumentArchetype, FullDocStructuralScanner, detect_document_pipeline
from .docx_sanitizer import DocxCanonicalSanitizer
from .omml import omml_to_latex
from .table_extractor import classify_and_extract_tables, write_tables_catalog_v25
from .technical_formulas import (
    GREEK_MAP,
    INLINE_SYMBOLS_MAP,
    MATH_OPERATORS_MAP,
    load_bundle_formula_overrides,
)
from .technical_standard import process_technical_standard_strategy, slugify_vietnamese
from .unit_normalizer import (
    normalize_clause_numbers,
    normalize_docx_markdown,
    normalize_units_and_math,
)
from .vbpl_admin import (
    extract_legal_basis_graph,
    process_vbpl_bundle,
    process_vbpl_bundle_okf_v22,
    process_vbpl_bundle_okf_v24,
)

__all__ = [
    "DocumentArchetype",
    "DocxCanonicalSanitizer",
    "FullDocStructuralScanner",
    "detect_document_pipeline",
    "classify_and_extract_tables",
    "build_synthetic_headers_v25",
    "build_table_rows_dicts",
    "clean_math_html_br_in_rows_v25",
    "clean_table_footnotes_v25",
    "dedupe_footnote_entries_v25",
    "detach_trailing_footnote_rows_v25",
    "distribute_vbhn_bracketed_endnotes_v25",
    "fold_near_duplicate_headers_and_subheaders_v25",
    "is_headerless_data_grid",
    "is_signature_block_table_v25",
    "merge_duplicate_continuation_tables_v25",
    "prune_trailing_orphan_columns_v25",
    "repair_span_and_group_rows_v25",
    "rehydrate_broken_grid_tables_from_docx_v25",
    "apply_verified_formula_and_table_overrides_v25",
    "normalize_markdown_inline_tables_and_headings_v25",
    "normalize_staged_tables_json_v25",
    "write_table_json_v25",
    "write_tables_catalog_v25",
    "write_templates_catalog_v25",
    "process_technical_standard_strategy",
    "process_vbpl_bundle",
    "process_vbpl_bundle_okf_v22",
    "process_vbpl_bundle_okf_v24",
    "normalize_clause_numbers",
    "normalize_docx_markdown",
    "normalize_units_and_math",
    "extract_vbpl_appendices_from_docx",
    "rehydrate_standard_visual_fidelity",
    "rehydrate_vbpl_primary_markdown",
    "audit_formula_symbol_consistency",
    "can_safely_expand_stacked_table",
    "classify_table_cell_media",
    "extract_docx_table_cell_diagrams",
    "extract_symbol_vocabulary_from_texts",
    "iter_raw_math_spans",
    "normalize_latex_nfc",
    "rehydrate_table_cell_media_and_grids",
    "unfold_two_up_parallel_table",
    "extract_legal_basis_graph",
    "omml_to_latex",
    "GREEK_MAP",
    "INLINE_SYMBOLS_MAP",
    "MATH_OPERATORS_MAP",
    "load_bundle_formula_overrides",
    "slugify_vietnamese",
]
