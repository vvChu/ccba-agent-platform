"""test_rule_invariants.py - Static governance enforcement for Prose-only rules (Wave 2 PR 4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.fast

REPO_ROOT = Path(__file__).resolve().parents[2]
MAX_RULE_FILE_BYTES = 24_576
GRANDFATHERED_INTERNAL_IGNORE_ERRORS: frozenset[str] = frozenset(
    {
        "ccba_ooxml.validation.*",
        "ccba_ooxml.pptx.*",
    }
)
INTERNAL_MODULE_PREFIXES: tuple[str, ...] = ("ccba_", "mdconverter", "scripts")
REQUIRED_TRADEOFF_CARD_LABELS: tuple[str, ...] = (
    "Core Invariant",
    "Invalidation Condition",
    "Git Hunk Reference",
)


def _load_pyproject_toml(pyproject_path: Path) -> dict[str, Any]:
    """Load pyproject.toml across Python 3.10 (tomli) and 3.11+ (tomllib)."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib  # type: ignore[import-not-found,no-redef]
    return tomllib.loads(pyproject_path.read_text(encoding="utf-8"))


def _extract_ignored_modules(pyproject_data: dict[str, Any]) -> list[str]:
    """Return all mypy override module patterns configured with ignore_errors = true."""
    overrides = pyproject_data.get("tool", {}).get("mypy", {}).get("overrides", [])
    ignored: list[str] = []
    for entry in overrides:
        if entry.get("ignore_errors") is not True:
            continue
        raw_mod = entry.get("module")
        if isinstance(raw_mod, str):
            ignored.append(raw_mod)
        elif isinstance(raw_mod, list):
            ignored.extend(str(item) for item in raw_mod)
    return ignored


def test_rule_1_25_docs_rules_max_size_cap() -> None:
    """RULE-1.25: Every Layer 2 rule document in docs/rules/*.md must stay <= 24,576 bytes."""
    rules_dir = REPO_ROOT / "docs" / "rules"
    rule_files = sorted(rules_dir.glob("*.md"))
    assert rule_files, f"Expected at least one rule markdown file in {rules_dir}"

    oversized = [
        f"{path.name} ({path.stat().st_size} B > {MAX_RULE_FILE_BYTES} B)"
        for path in rule_files
        if path.stat().st_size > MAX_RULE_FILE_BYTES
    ]
    assert not oversized, f"RULE-1.25 violated — oversized docs/rules/*.md: {', '.join(oversized)}"


def test_rule_2_1_mypy_ignore_errors_locked() -> None:
    """RULE-2.1 (C7): Forbid ignore_errors=true on ccba_harness._* and any new internal module."""
    pyproject_data = _load_pyproject_toml(REPO_ROOT / "pyproject.toml")
    ignored_modules = _extract_ignored_modules(pyproject_data)

    harness_ignored = [
        mod
        for mod in ignored_modules
        if mod == "ccba_harness"
        or mod.startswith("ccba_harness.")
        or mod.startswith("ccba_harness._")
    ]
    assert not harness_ignored, (
        f"RULE-2.1 violated — ignore_errors=true forbidden on ccba_harness: {harness_ignored}"
    )

    internal_ignored = {mod for mod in ignored_modules if mod.startswith(INTERNAL_MODULE_PREFIXES)}
    unexpected = sorted(internal_ignored - GRANDFATHERED_INTERNAL_IGNORE_ERRORS)
    assert not unexpected, (
        "RULE-2.1 violated — new internal mypy ignore_errors=true override(s) detected: "
        f"{unexpected} (grandfathered allowlist: {sorted(GRANDFATHERED_INTERNAL_IGNORE_ERRORS)})"
    )


def test_rule_1_23_pr_template_contains_tradeoff_card_labels() -> None:
    """RULE-1.23 / RULE-5.11 (C8): PR template must advertise all 3 Tradeoff Card field labels."""
    template_path = REPO_ROOT / ".github" / "pull_request_template.md"
    assert template_path.is_file(), f"Missing PR template at {template_path}"
    template_text = template_path.read_text(encoding="utf-8")

    missing = [label for label in REQUIRED_TRADEOFF_CARD_LABELS if label not in template_text]
    assert not missing, (
        f"RULE-1.23 / RULE-5.11 violated — missing Tradeoff Card label(s) in PR template: {missing}"
    )
