"""test_rule_invariants.py - Static governance enforcement for Prose-only rules (Wave 2 PR 4)."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.fast

REPO_ROOT = Path(__file__).resolve().parents[2]
MAX_RULE_FILE_BYTES = 24_576
MAX_AGENTS_MD_CHARS = 3_000
AGENTS_CONSTITUTION_PATHS: tuple[str, ...] = ("AGENTS.md", ".agents/AGENTS.md")
AGENTS_PER_PROBE_INVARIANTS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "hub-vs-spoke",
        ("**Hub vs Spoke**", "ccba-agent-platform"),
        "docs/rules/execution_coordination_guardrails.md",
    ),
    (
        "reuse-first-adr61",
        (
            "**Reuse-First Gate & Platform-Aware KISS v2.0 (ADR-0061)**",
            "find-seam",
            "ccba:quarantine",
        ),
        "scripts/governance/check_dependency_contracts.py",
    ),
    (
        "session-learnings",
        ("**Session Learnings Bootstrap**", "session_learnings.md"),
        ".md/knowledge/session_learnings.md",
    ),
    (
        "hard-completion-adr58",
        (
            "**Automation-First Quality & Deterministic Hard Completion Lock (ADR-0058)**",
            "verify-patch",
        ),
        "packages/ccba-harness/src/ccba_harness/verifier.py",
    ),
    (
        "post-impl-gate-adr67",
        (
            "**Post-Impl & Merge Verification Gate (ADR-0058 / ADR-0067)**",
            "door-triage",
            "--require-post-impl-review",
        ),
        "packages/ccba-harness/src/ccba_harness/door_policy.py",
    ),
    (
        "virtual-hub-fallback",
        ("**Virtual Hub Fallback**", ".agents/skills/"),
        "scripts/sync_spoke.py",
    ),
    (
        "constitution-preservation",
        ("**Constitution Preservation**", "Non-Destructive Section Merge"),
        "scripts/spoke/sync/graduation.py",
    ),
    (
        "skills-governance-adr57",
        (
            "**Skills Governance & Two-Stage Decision Framework**",
            "ADR-0057",
            "GPI >= 12.0",
            "--enforce-gpi",
        ),
        "scripts/validate_skills.py",
    ),
    (
        "legal-verbatim-adr59",
        (
            "**Legal Verbatim Grounding & Mandatory Acquisition Invariant (ADR-0059)**",
            "SHA-256",
            "TVPLCrawler",
        ),
        "docs/adr/0059-legal-verbatim-grounding-and-mandatory-acquisition-invariant.md",
    ),
    (
        "peer-claim-locking",
        ("**Multi-Client Peer Claim Locking Invariant**", "in-progress", "--force-with-lease"),
        "docs/rules/execution_coordination_guardrails.md",
    ),
    (
        "multi-device-decoupling",
        ("**Single-User Multi-Device & Machine-State Decoupling**", "CCBA_HUB_PATH"),
        "scripts/spoke/check_spoke_cleanliness.py",
    ),
    (
        "remote-mutation-idempotency",
        ("**Remote Mutation Idempotency & State Inspection Gate**", "inspect remote state"),
        "docs/rules/git_conventions.md",
    ),
    (
        "parameter-externalization",
        ("**Parameter Externalization & Dynamic Scale Invariant**", "choose_model()"),
        "scripts/governance/check_hardcoded_parameters.py",
    ),
)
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


def test_agents_md_char_budget_and_headings_locked() -> None:
    """Wave 1 (#1119) / Wave 3D (#1126): Hub AGENTS.md files stay <= 3,000 chars and symmetric."""
    core_sections: dict[str, str] = {}
    for rel_path in AGENTS_CONSTITUTION_PATHS:
        fp = REPO_ROOT / rel_path
        assert fp.is_file(), f"Missing constitution file: {rel_path}"
        text = fp.read_text(encoding="utf-8")
        assert len(text) <= MAX_AGENTS_MD_CHARS, (
            f"{rel_path} exceeded Wave 1 budget ({len(text)} > {MAX_AGENTS_MD_CHARS} chars)"
        )
        assert "## Core Invariants" in text, f"{rel_path} missing '## Core Invariants' H2 anchor"
        assert "## Progressive Disclosure" in text, (
            f"{rel_path} missing '## Progressive Disclosure' H2 anchor"
        )
        core_sections[rel_path] = text.split("## Core Invariants", 1)[1].split(
            "## Progressive Disclosure", 1
        )[0]
    assert core_sections["AGENTS.md"] == core_sections[".agents/AGENTS.md"], (
        "AGENTS.md and .agents/AGENTS.md '## Core Invariants' sections have drifted"
    )


@pytest.mark.parametrize(
    ("probe_id", "anchors", "backing_asset"),
    AGENTS_PER_PROBE_INVARIANTS,
    ids=[row[0] for row in AGENTS_PER_PROBE_INVARIANTS],
)
def test_agents_md_per_probe_non_regression(
    probe_id: str,
    anchors: tuple[str, ...],
    backing_asset: str,
) -> None:
    """Wave 1 (#1119): Independent per-probe verification for each kept AGENTS.md invariant."""
    backing_path = REPO_ROOT / backing_asset
    assert backing_path.is_file(), (
        f"[{probe_id}] Missing backing rule/linter asset: {backing_asset}"
    )

    for rel_path in AGENTS_CONSTITUTION_PATHS:
        text = (REPO_ROOT / rel_path).read_text(encoding="utf-8")
        missing = [a for a in anchors if a not in text]
        assert not missing, f"[{probe_id}] {rel_path} missing invariant anchor(s): {missing}"


def test_retired_hub_invariants_pruned_during_spoke_merge() -> None:
    """COND-INVARIANT-KEYS / COND-CLI-EXPLICIT-STAT: Retired Hub keys drop with or without ADR suffix."""
    from scripts.spoke.sync.graduation import merge_core_invariants_block

    def _parse(block: str) -> tuple[str, list[tuple[str, str]]]:
        items: list[tuple[str, str]] = []
        for line in block.splitlines():
            if line.startswith("- **") and "**:" in line:
                key = line.split("**", 2)[1]
                items.append((key, line + "\n"))
        return ("", items)

    hub_block = "## Core Invariants\n\n- **Hub vs Spoke**: Hub rule.\n"
    spoke_block = (
        "## Core Invariants\n\n"
        "- **Hub vs Spoke**: Old hub rule.\n"
        "- **Machine-State Path Scanner Robustness (ADR-0061)**: Old suffixed.\n"
        "- **Machine-State Path Scanner Robustness**: Old unsuffixed.\n"
        "- **Static Seam Verification & AST Span Inspection Invariant (ADR-0061)**: Old suffixed.\n"
        "- **Static Seam Verification & AST Span Inspection Invariant**: Old unsuffixed.\n"
        "- **Spoke Custom Invariant**: Must be preserved.\n"
    )
    merged = merge_core_invariants_block(hub_block, spoke_block, _parse)
    assert "Machine-State Path Scanner Robustness" not in merged
    assert "Static Seam Verification & AST Span Inspection Invariant" not in merged
    assert "**Spoke Custom Invariant**: Must be preserved." in merged


def test_hub_agents_md_cli_budget_scoped_to_hub_only(tmp_path: Path) -> None:
    """COND-SPOKE-BUDGET / COND-CLI-EXPLICIT-STAT: CLI stats Hub AGENTS.md directly, skips Spokes."""
    from scripts.governance.cli import HUB_AGENTS_MAX_CHARS, _check_hub_agents_md_budget

    # Spoke layout (no packages/ccba-harness) -> never false-fails even if > 3000 chars
    spoke_root = tmp_path / "spoke"
    (spoke_root / ".agents").mkdir(parents=True)
    (spoke_root / "AGENTS.md").write_text("x" * (HUB_AGENTS_MAX_CHARS + 500), encoding="utf-8")
    (spoke_root / ".agents" / "AGENTS.md").write_text(
        "y" * (HUB_AGENTS_MAX_CHARS + 500), encoding="utf-8"
    )
    assert _check_hub_agents_md_budget(spoke_root) == []

    # Hub layout -> flags oversized AGENTS.md and .agents/AGENTS.md directly
    hub_root = tmp_path / "hub"
    (hub_root / "packages" / "ccba-harness").mkdir(parents=True)
    (hub_root / ".agents").mkdir(parents=True)
    (hub_root / "AGENTS.md").write_text("a" * (HUB_AGENTS_MAX_CHARS + 1), encoding="utf-8")
    (hub_root / ".agents" / "AGENTS.md").write_text("b" * 100, encoding="utf-8")
    errors = _check_hub_agents_md_budget(hub_root)
    assert len(errors) == 1
    assert "AGENTS.md" in errors[0]

    # Hub within budget -> clean
    (hub_root / "AGENTS.md").write_text("a" * HUB_AGENTS_MAX_CHARS, encoding="utf-8")
    assert _check_hub_agents_md_budget(hub_root) == []


_FENCED_CODE_BLOCK_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
_UNSAFE_GH_INLINE_BODY_RE = re.compile(
    r"\bgh\s+(?:issue|pr)\s+(?:comment|create|edit)\b[^\n]*(?:--body(?:=|\s+)|-b\s+)"
)


def _find_unsafe_gh_inline_body_blocks(roots: tuple[Path, ...]) -> list[str]:
    """Scan fenced code blocks for `gh issue|pr comment|create|edit` using inline `--body`/`-b`."""
    violations: list[str] = []
    for root in roots:
        if not root.is_dir():
            continue
        for md_path in sorted(root.rglob("*.md"), key=lambda p: p.as_posix()):
            if ".skill_versions" in md_path.parts:
                continue
            text = md_path.read_text(encoding="utf-8")
            for match in _FENCED_CODE_BLOCK_RE.finditer(text):
                start_line = text[: match.start()].count("\n") + 2
                for offset, line in enumerate(match.group(1).splitlines()):
                    stripped = line.strip()
                    if stripped.startswith("#"):
                        continue
                    if _UNSAFE_GH_INLINE_BODY_RE.search(stripped):
                        violations.append(f"{md_path.as_posix()}:{start_line + offset}: {stripped}")
    return violations


def test_safe_gh_file_based_input_invariant_in_skills_and_rules() -> None:
    """§12.1 / RULE-5.11: Forbid inline `gh issue|pr ... --body/-b` examples in skills and rules."""
    roots = (REPO_ROOT / ".agents" / "skills", REPO_ROOT / "docs" / "rules")
    violations = _find_unsafe_gh_inline_body_blocks(roots)
    assert not violations, (
        "§12.1 violated — use `-F` / `--body-file` instead of inline `--body`/`-b` in fenced blocks:\n"
        + "\n".join(violations)
    )


def test_safe_gh_file_based_input_catches_inline_body_and_allows_body_file(
    tmp_path: Path,
) -> None:
    """Outside check: catch inline `--body`/`--body=`/`-b` while allowing `-F` and `--body-file`."""
    bad = tmp_path / "bad.md"
    bad.write_text(
        "```bash\n"
        'gh issue comment 1 --body "has `backticks`"\n'
        'gh pr create --title "t" --body="inline"\n'
        'gh issue edit 2 -b "short"\n'
        "```\n",
        encoding="utf-8",
    )
    hits = _find_unsafe_gh_inline_body_blocks((tmp_path,))
    assert len(hits) == 3

    good = tmp_path / "good.md"
    good.write_text(
        "```bash\n"
        "gh issue comment 1 -F .md/scratch/comment_1.md\n"
        "gh pr create --title 't' --body-file /tmp/pr.md\n"
        "# gh issue comment 1 --body 'commented example'\n"
        "```\n",
        encoding="utf-8",
    )
    bad.unlink()
    assert _find_unsafe_gh_inline_body_blocks((tmp_path,)) == []
