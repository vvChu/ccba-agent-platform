"""Modular Packager package for CCBA Legal Intelligence Platform."""

from __future__ import annotations

from ._markdown_anchor_hygiene_v25 import normalize_bundle_markdown_anchors_v25
from .bundle_writer import (
    package_bundle,
    package_bundle_v2,
    validate_bundle_provenance,
    write_concept,
    write_logs_and_index,
    write_logs_and_index_v2,
)
from .clause_indexer import generate_clauses_json, write_qa_benchmark
from .compartment_catalogs_v25 import (
    ensure_bundle_templates_frontmatter_v25,
    sync_bundle_figures_catalog_v25,
    write_annexes_catalog_v25,
)
from .index_builder import build_agent_index_md, rewrite_modular_annex_fragments
from .link_standardizer import (
    integrate_tables,
    organize_bundle_structure,
    standardize_bundle_links,
)
from .packager_facade import OKFBundlePackager
from .slug_utils import sanitize_slug

__all__ = [
    "OKFBundlePackager",
    "build_agent_index_md",
    "normalize_bundle_markdown_anchors_v25",
    "rewrite_modular_annex_fragments",
    "sync_bundle_figures_catalog_v25",
    "ensure_bundle_templates_frontmatter_v25",
    "write_annexes_catalog_v25",
    "sanitize_slug",
    "write_concept",
    "write_logs_and_index",
    "write_logs_and_index_v2",
    "package_bundle",
    "package_bundle_v2",
    "validate_bundle_provenance",
    "standardize_bundle_links",
    "organize_bundle_structure",
    "integrate_tables",
    "generate_clauses_json",
    "write_qa_benchmark",
]
