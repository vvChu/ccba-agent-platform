"""Modular subcommand package for the unified `ccba-platform` CLI launcher."""

from __future__ import annotations

from .governance_ops import (
    handle_compile_catalog,
    handle_find_seam,
    handle_protect_repo,
    handle_validate_cross_ref,
    handle_validate_docs,
    handle_validate_skills,
)
from .ingest_legal import (
    execute_ingest_legal,
    resolve_default_legal_spoke,
    sanitize_doc_slug,
)
from .parser import build_parser
from .spoke_ops import (
    display_spoke_health_dashboard,
    handle_adopt_spoke,
    handle_bootstrap_spoke,
    handle_init_spoke,
    handle_sync_spoke,
)

__all__ = [
    "build_parser",
    "display_spoke_health_dashboard",
    "execute_ingest_legal",
    "handle_adopt_spoke",
    "handle_bootstrap_spoke",
    "handle_compile_catalog",
    "handle_find_seam",
    "handle_init_spoke",
    "handle_protect_repo",
    "handle_sync_spoke",
    "handle_validate_cross_ref",
    "handle_validate_docs",
    "handle_validate_skills",
    "resolve_default_legal_spoke",
    "sanitize_doc_slug",
]
