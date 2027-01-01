# Copyright (c) 2026 CCBA. All rights reserved.
"""Global architectural constants and specifications for CCBA Legal Intelligence Platform (ADR 0021, ADR 0034, ADR 0036, ADR 0046)."""

from __future__ import annotations

# Current canonical OKF specification version (OKF v2.5 Clean-Slate)
CURRENT_OKF_VERSION: str = "2.5"
CURRENT_OKF_SPEC: str = "v2.5 Universal"
ACCEPTED_OKF_SPECS: tuple[str, ...] = ("v2.5 Universal", "v2.4 Universal")
CURRENT_OKF_SCHEMA_URI: str = "https://schemas.ccba.vn/okf/v2.5/schema.json"
CURRENT_CONVERTER_VERSION: str = "0.5.0"

# Canonical 4-Tier PDF Provenance Taxonomy (ADR 0043, ADR 0046)
PDF_ORIGIN_BORN_DIGITAL_SIGNED: str = "born_digital_signed_pdf"
PDF_ORIGIN_BORN_DIGITAL_VECTOR: str = "born_digital_vector_pdf"
PDF_ORIGIN_DOCX_VECTOR_RENDERED: str = "docx_vector_rendered"
PDF_ORIGIN_GAZETTE_SCAN: str = "gazette_scan_pdf"
VALID_PDF_ORIGINS: tuple[str, ...] = (
    PDF_ORIGIN_BORN_DIGITAL_SIGNED,
    PDF_ORIGIN_BORN_DIGITAL_VECTOR,
    PDF_ORIGIN_DOCX_VECTOR_RENDERED,
    PDF_ORIGIN_GAZETTE_SCAN,
)

# Universal 5 Compartments Invariant (ADR 0036)
DIR_SOURCES: str = "sources"
DIR_TABLES: str = "tables"
DIR_FIGURES: str = "figures"
DIR_ANNEXES: str = "annexes"
DIR_TEMPLATES: str = "templates"
STANDARD_COMPARTMENTS: tuple[str, ...] = (
    DIR_SOURCES,
    DIR_TABLES,
    DIR_FIGURES,
    DIR_ANNEXES,
    DIR_TEMPLATES,
)

# Master CI Verbatim & Parity Thresholds (ADR 0016, ADR 0037, ADR 0046)
GATE_0_MIN_DOCX_PDF_PARITY: float = 70.0
GATE_11_MIN_VERBATIM_PARITY: float = 98.0

# VBHN Legislative Consolidation Specifications
PATCH_MANIFEST_VERSION: str = "2.0"

# Auxiliary Data Component Schema Specifications (ADR 0036, ADR 0041, ADR 0046)
TABLES_CATALOG_SCHEMA_VERSION: str = "2.5"
TEMPLATES_CATALOG_SCHEMA_VERSION: str = "2.5"
FIGURES_CATALOG_SCHEMA_VERSION: str = "2.5"
ANNEXES_CATALOG_SCHEMA_VERSION: str = "2.5"
AST_CLAUSES_SCHEMA_VERSION: str = "2.5"
QA_BENCHMARK_SCHEMA_VERSION: str = "2.5"
