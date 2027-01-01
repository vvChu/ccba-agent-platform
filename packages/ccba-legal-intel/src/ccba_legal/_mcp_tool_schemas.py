# Copyright (c) 2026 CCBA. All rights reserved.
"""JSON-Schema Definitions for `ccba-legal-rag` Stdio MCP Tools (OKF v2.5).

Extracted from `mcp_server.py` so `mcp_server.py` stays well under the 800-LOC Hub ceiling.
"""

from __future__ import annotations

from typing import Any

MCP_TOOL_METADATA: dict[str, tuple[str, dict[str, Any]]] = {
    "search_legal_corpus": (
        "Search Vietnamese construction legal documents (Hybrid RAG :8005 with [FALLBACK_LOCAL_CORPUS]).",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Legal query or clause text."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
                "use_reranker": {"type": "boolean"},
                "scope": {
                    "type": "string",
                    "enum": ["all", "clauses", "templates", "tables"],
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    ),
    "validate_legal_citation": (
        "Validate statutory validity and replacement genealogy (RULE-3.1 / ADR-0059).",
        {
            "type": "object",
            "properties": {"so_hieu": {"type": "string", "description": "Statutory ID/number."}},
            "required": ["so_hieu"],
            "additionalProperties": False,
        },
    ),
    "inspect_vector_stats": (
        "Inspect Milvus vector chunks and Neo4j entity counts on Spark :8005.",
        {"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "inspect_document_preview": (
        "Preview rendered PNG page of an indexed legal document from Spark :8005.",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "page": {"type": "integer", "minimum": 1},
            },
            "required": ["doc_id"],
            "additionalProperties": False,
        },
    ),
    "get_legal_clause": (
        "Retrieve an exact statutory clause, hierarchical breadcrumb, PDF page span, and 1-hop adjacency.",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
                "clause_id": {
                    "type": "string",
                    "description": "Clause ID/alias (e.g. d12, d12k1, 1.1, A.1, p02-1.1).",
                },
            },
            "required": ["doc_id", "clause_id"],
            "additionalProperties": False,
        },
    ),
    "get_legal_table": (
        "Retrieve a deterministic 2D normative table in Markdown, CSV, or JSON format.",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
                "table_id": {"type": "string", "description": "Table ID (e.g. bang_01, bang_1_1)."},
                "format": {"type": "string", "enum": ["markdown", "csv", "json"]},
            },
            "required": ["doc_id", "table_id"],
            "additionalProperties": False,
        },
    ),
    "get_legal_template": (
        "Retrieve an atomic administrative form template Markdown and metadata from templates/.",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
                "template_id": {
                    "type": "string",
                    "description": "Template ID or code (e.g. mau_01).",
                },
            },
            "required": ["doc_id", "template_id"],
            "additionalProperties": False,
        },
    ),
    "get_legal_annex": (
        "Retrieve a normative/technical annex Markdown and metadata from annexes/ (OKF v2.5 5-Zone).",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
                "annex_id": {
                    "type": "string",
                    "description": "Annex ID or prefix (e.g. phu_luc_i).",
                },
            },
            "required": ["doc_id", "annex_id"],
            "additionalProperties": False,
        },
    ),
    "get_legal_figure": (
        "Retrieve visual card Markdown and catalog metadata from figures/ (OKF v2.5 ADR-0040).",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
                "figure_id": {
                    "type": "string",
                    "description": "Figure ID, tag, or slug (e.g. D.1, hinh_d_1, FIG_TCVN2737_D_1).",
                },
            },
            "required": ["doc_id", "figure_id"],
            "additionalProperties": False,
        },
    ),
    "list_bundle_assets": (
        "Inspect OKF v2.5 Agent Navigation Map (index.md), tables, templates, annexes, figures, and clauses count.",
        {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string", "description": "Bundle slug or statutory ID."},
            },
            "required": ["doc_id"],
            "additionalProperties": False,
        },
    ),
}
