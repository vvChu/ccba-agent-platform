"""test_rule_invariants.py - Static governance enforcement for Prose-only rules (Wave 2 PR 4)."""

from __future__ import annotations

import fnmatch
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
    except ModuleNotFoundError:  # pragma: no cover - Python 3.10 CI path
        import tomli as tomllib  # type: ignore[import-not-found,no-redef]
    return tomllib.loads(pyproject_path.read_text(encoding="utf-8"))


def _discover_internal_roots() -> tuple[str, ...]:
    """Return sorted top-level Python package names under packages/*/src plus scripts."""
    roots = {"scripts"}
    for src_dir in sorted((REPO_ROOT / "packages").glob("*/src")):
        for entry in sorted(src_dir.iterdir()):
            if entry.is_dir() and not entry.name.startswith((".", "__")):
                roots.add(entry.name)
    return tuple(sorted(roots))


def _is_forbidden_ignore_pattern(pattern: str, internal_roots: tuple[str, ...]) -> bool:
    """Return True if a mypy ignore_errors pattern can silence ccba_harness or any internal pkg."""
    cleaned = pattern.strip()
    if not cleaned:
        return True
    first_segment = cleaned.split(".", 1)[0]
    if any(ch in first_segment for ch in "*?[]") or cleaned.startswith("."):
        return True
    if cleaned.startswith(INTERNAL_MODULE_PREFIXES):
        return True
    for root in internal_roots:
        if (
            root in cleaned
            or fnmatch.fnmatchcase(root, cleaned)
            or fnmatch.fnmatchcase(f"{root}._internal", cleaned)
        ):
            return True
    return False


def _find_rule_2_1_violations(
    pyproject_data: dict[str, Any], internal_roots: tuple[str, ...]
) -> list[str]:
    """Collect RULE-2.1 violations from global [tool.mypy] and [[tool.mypy.overrides]]."""
    mypy_cfg = pyproject_data.get("tool", {}).get("mypy", {})
    violations: list[str] = []
    if mypy_cfg.get("ignore_errors") is True:
        violations.append("[tool.mypy].ignore_errors = true")

    for entry in mypy_cfg.get("overrides", []):
        if entry.get("ignore_errors") is not True:
            continue
        raw_mod = entry.get("module")
        mods = [raw_mod] if isinstance(raw_mod, str) else [str(m) for m in (raw_mod or [])]
        for mod in mods:
            if mod in GRANDFATHERED_INTERNAL_IGNORE_ERRORS:
                continue
            if _is_forbidden_ignore_pattern(mod, internal_roots):
                violations.append(mod)
    return violations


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
    """RULE-2.1 (C7): Forbid global/wildcard/internal ignore_errors=true outside grandfather set."""
    pyproject_data = _load_pyproject_toml(REPO_ROOT / "pyproject.toml")
    internal_roots = _discover_internal_roots()
    violations = _find_rule_2_1_violations(pyproject_data, internal_roots)
    assert not violations, (
        "RULE-2.1 violated — forbidden mypy ignore_errors=true setting(s): "
        f"{violations} (grandfathered allowlist: {sorted(GRANDFATHERED_INTERNAL_IGNORE_ERRORS)})"
    )


def test_rule_2_1_rejects_bypass_patterns() -> None:
    """Verify RULE-2.1 helper catches global, wildcard, regex-like, and new internal bypasses."""
    roots = _discover_internal_roots()
    assert "ccba_harness" in roots

    allowed = {
        "tool": {
            "mypy": {
                "overrides": [
                    {"module": sorted(GRANDFATHERED_INTERNAL_IGNORE_ERRORS), "ignore_errors": True},
                    {"module": ["some_third_party.*"], "ignore_errors": True},
                ]
            }
        }
    }
    assert _find_rule_2_1_violations(allowed, roots) == []

    bad_global = {"tool": {"mypy": {"ignore_errors": True}}}
    assert _find_rule_2_1_violations(bad_global, roots) == ["[tool.mypy].ignore_errors = true"]

    bad_patterns = ["*", ".*ccba_harness.*", "ccba_harness._peer", "ccba_ai.*", "mdconverter.*"]
    bad_overrides = {
        "tool": {"mypy": {"overrides": [{"module": bad_patterns, "ignore_errors": True}]}}
    }
    assert _find_rule_2_1_violations(bad_overrides, roots) == bad_patterns


def test_rule_1_23_pr_template_contains_tradeoff_card_labels() -> None:
    """RULE-1.23 / RULE-5.11 (C8): PR template must advertise all 3 Tradeoff Card field labels."""
    template_path = REPO_ROOT / ".github" / "pull_request_template.md"
    assert template_path.is_file(), f"Missing PR template at {template_path}"
    template_text = template_path.read_text(encoding="utf-8")

    missing = [label for label in REQUIRED_TRADEOFF_CARD_LABELS if label not in template_text]
    assert not missing, (
        f"RULE-1.23 / RULE-5.11 violated — missing Tradeoff Card label(s) in PR template: {missing}"
    )
