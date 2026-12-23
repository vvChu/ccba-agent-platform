"""Governance parity tests for the unified `ccba-platform` CLI (Wave 3C / #1125)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from scripts.ccba_platform_cli import _COMMAND_HANDLERS, build_parser, main

pytestmark = [pytest.mark.fast, pytest.mark.unit]

REPO_ROOT = Path(__file__).resolve().parents[2]
PLATFORM_CLI_DIR = REPO_ROOT / "scripts" / "platform_cli"
PLATFORM_CLI_SHIM = REPO_ROOT / "scripts" / "ccba_platform_cli.py"
README_PATH = REPO_ROOT / "README.md"


def _registered_commands() -> set[str]:
    """Return the exact set of subcommand names registered on `ccba-platform`."""
    parser = build_parser()
    actions = [a for a in parser._actions if a.dest == "command"]
    assert len(actions) == 1
    assert actions[0].choices is not None
    return set(actions[0].choices)


def test_platform_cli_readme_and_handler_parity() -> None:
    """Verify 1:1 parity among argparse subcommands, handler map, and README.md table."""
    registered = _registered_commands()
    assert set(_COMMAND_HANDLERS.keys()) == registered

    readme_text = README_PATH.read_text(encoding="utf-8")
    section_match = re.search(
        r"### 5\. CLI Điều Phối Hợp Nhất \(`ccba-platform`\)\n(.*?)(?:\n---|\n## |\Z)",
        readme_text,
        flags=re.DOTALL,
    )
    assert section_match is not None, "Missing section '### 5. CLI Điều Phối Hợp Nhất' in README.md"
    documented = set(
        re.findall(r"^\|\s*`ccba-platform\s+([a-z0-9-]+)`\s*\|", section_match.group(1), flags=re.M)
    )
    missing = registered - documented
    extra = documented - registered
    assert not missing, f"Subcommand(s) missing from README.md table: {sorted(missing)}"
    assert not extra, f"Unknown subcommand(s) documented in README.md table: {sorted(extra)}"


@pytest.mark.parametrize("subcommand", sorted(_registered_commands()))
def test_platform_cli_every_subcommand_help_exits_zero(subcommand: str) -> None:
    """Verify every registered `ccba-platform` subcommand responds 0 to `--help`."""
    with pytest.raises(SystemExit) as exc_info:
        main([subcommand, "--help"])
    assert exc_info.value.code == 0


def test_platform_cli_module_and_function_size_budgets() -> None:
    """Enforce modularization budgets: shim <= 200 LOC, modules <= 400 LOC, functions <= 50 LOC."""
    shim_lines = PLATFORM_CLI_SHIM.read_text(encoding="utf-8").splitlines()
    assert len(shim_lines) <= 200, f"Shim exceeded 200 LOC: {len(shim_lines)}"

    modules = sorted(PLATFORM_CLI_DIR.glob("*.py"))
    assert len(modules) >= 4, f"Expected modular scripts/platform_cli package, found {modules}"

    oversized_funcs: list[str] = []
    for mod in [PLATFORM_CLI_SHIM, *modules]:
        src = mod.read_text(encoding="utf-8")
        lines = src.splitlines()
        assert len(lines) <= 400, f"{mod.name} exceeded 400 LOC: {len(lines)}"
        tree = ast.parse(src, filename=str(mod))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                if span > 50:
                    oversized_funcs.append(f"{mod.name}:{node.name} ({span}L)")
                if mod == PLATFORM_CLI_SHIM and node.name == "main" and span > 40:
                    oversized_funcs.append(f"{mod.name}:main ({span}L > 40L)")

    assert not oversized_funcs, f"Functions exceeded size budget: {oversized_funcs}"
