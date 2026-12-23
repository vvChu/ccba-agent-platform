#!/usr/bin/env python3
"""CCBA Platform Unified CLI Launcher (Thin Compatibility Facade).

Delegates implementation to `scripts.platform_cli` while preserving module-level
re-exports and mock patch targets (`subprocess`, `execute_ingest_legal`) for
existing callers and test suites.
"""

from __future__ import annotations

import argparse
import io
import subprocess  # noqa: F401  # kept for patch("scripts.ccba_platform_cli.subprocess.run")
import sys
from collections.abc import Callable
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parents[1]
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

for _pkg_name in ("ccba-legal-intel", "ccba-ooxml"):
    _pkg_src = _ROOT_DIR / "packages" / _pkg_name / "src"
    if _pkg_src.exists() and str(_pkg_src) not in sys.path:
        sys.path.insert(0, str(_pkg_src))

from scripts.platform_cli import (  # noqa: E402
    build_parser,
    handle_adopt_spoke,
    handle_compile_catalog,
    handle_protect_repo,
    handle_sync_spoke,
    sanitize_doc_slug,
)
from scripts.platform_cli import (  # noqa: E402
    display_spoke_health_dashboard as _display_spoke_health_dashboard,
)
from scripts.platform_cli import (  # noqa: E402
    execute_ingest_legal as _execute_ingest_legal,
)
from scripts.platform_cli import (  # noqa: E402
    handle_bootstrap_spoke as _handle_bootstrap_spoke,
)
from scripts.platform_cli import (  # noqa: E402
    handle_find_seam as _handle_find_seam,
)
from scripts.platform_cli import (  # noqa: E402
    handle_init_spoke as _handle_init_spoke,
)
from scripts.platform_cli import (  # noqa: E402
    handle_validate_cross_ref as _handle_validate_cross_ref,
)
from scripts.platform_cli import (  # noqa: E402
    handle_validate_docs as _handle_validate_docs,
)
from scripts.platform_cli import (  # noqa: E402
    handle_validate_skills as _handle_validate_skills,
)
from scripts.platform_cli import (  # noqa: E402
    resolve_default_legal_spoke as _resolve_default_legal_spoke,
)


def configure_utf8_output() -> None:
    """Ensure UTF-8 encoding on standard output for Windows console."""
    if sys.platform == "win32":
        try:
            if isinstance(sys.stdout, io.TextIOWrapper):
                sys.stdout.reconfigure(encoding="utf-8")
            if isinstance(sys.stderr, io.TextIOWrapper):
                sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass


def resolve_default_legal_spoke(spoke_name_or_path: str | None = None) -> Path:
    """Resolve the legal spoke path anchored to this Hub root."""
    return _resolve_default_legal_spoke(spoke_name_or_path, hub_root=_ROOT_DIR)


def display_spoke_health_dashboard(hub_root: Path | None = None) -> int:
    """Display health and sync status of all registered CCBA Spokes."""
    return _display_spoke_health_dashboard(hub_root=hub_root or _ROOT_DIR)


def execute_ingest_legal(
    url: str,
    spoke_path: str | Path | None = None,
    category: str = "01_vbpl",
    doc_type: str = "vbpl",
    sync_cloud: bool = False,
    mock: bool = False,
    docx: str | Path | None = None,
    pdf: str | Path | None = None,
    slug: str | None = None,
    cdp_port: int | None = None,
) -> bool:
    """Execute 4-Step Legal Ingestion forwarding `subprocess.run` for mock compatibility."""
    return _execute_ingest_legal(
        url=url,
        spoke_path=spoke_path,
        category=category,
        doc_type=doc_type,
        sync_cloud=sync_cloud,
        mock=mock,
        docx=docx,
        pdf=pdf,
        slug=slug,
        cdp_port=cdp_port,
        hub_root=_ROOT_DIR,
        run_fn=subprocess.run,
    )


def _handle_ingest_legal(args: argparse.Namespace) -> int:
    """Dispatch `ingest-legal` through module-level `execute_ingest_legal`."""
    ok = execute_ingest_legal(
        args.url,
        args.spoke,
        args.category,
        args.doc_type,
        args.sync_cloud,
        args.mock,
        args.docx,
        args.pdf,
        args.slug,
        args.cdp_port,
    )
    return 0 if ok else 1


_COMMAND_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "init-spoke": lambda args: _handle_init_spoke(args, hub_root=_ROOT_DIR),
    "adopt-spoke": handle_adopt_spoke,
    "sync-spoke": handle_sync_spoke,
    "bootstrap-spoke": lambda args: _handle_bootstrap_spoke(args, hub_root=_ROOT_DIR),
    "spoke-status": lambda _args: display_spoke_health_dashboard(hub_root=_ROOT_DIR),
    "ingest-legal": _handle_ingest_legal,
    "validate-docs": lambda args: _handle_validate_docs(args, hub_root=_ROOT_DIR),
    "doc-audit": lambda args: _handle_validate_docs(args, hub_root=_ROOT_DIR),
    "validate-skills": lambda args: _handle_validate_skills(args, hub_root=_ROOT_DIR),
    "compile-catalog": handle_compile_catalog,
    "validate-cross-ref": lambda args: _handle_validate_cross_ref(args, hub_root=_ROOT_DIR),
    "protect-repo": handle_protect_repo,
    "find-seam": lambda args: _handle_find_seam(args, hub_root=_ROOT_DIR),
}


def main(argv: list[str] | None = None) -> int:
    """Main CLI entrypoint."""
    configure_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = _COMMAND_HANDLERS.get(args.command)
    if handler is not None:
        return handler(args)
    parser.print_help()
    return 0


__all__ = [
    "build_parser",
    "configure_utf8_output",
    "display_spoke_health_dashboard",
    "execute_ingest_legal",
    "main",
    "resolve_default_legal_spoke",
    "sanitize_doc_slug",
]


if __name__ == "__main__":
    sys.exit(main())
