"""Fast deterministic anti-drift governance gate for live human-facing documentation."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from ccba_harness.skill_validator import ALLOWED_HOST_COMMANDS, SkillValidator

pytestmark = pytest.mark.fast

HUB_ROOT = Path(__file__).resolve().parent.parent.parent
SKILLS_DIR = HUB_ROOT / ".agents" / "skills"
CATALOG_PATH = SKILLS_DIR / "platform-loader" / "catalog.yaml"
SEAM_CONTRACTS_PATH = HUB_ROOT / "seam-contracts.yaml"
PYPROJECT_PATH = HUB_ROOT / "pyproject.toml"

_MACHINE_PATH_RE = re.compile(r"D:[/\\]+GitHubProjects", re.IGNORECASE)
_MACHINE_PATH_ALLOW_TOKEN = "# ccba:allow-machine-path"
_PROHIBITION_EXEMPTIONS: dict[str, tuple[str, ...]] = {
    "docs/governance/hub_spoke_synchronization_and_multi_device_governance.md": (
        "Tuyệt đối cấm commit đường dẫn tuyệt đối",
    ),
}
_POSIX_DIR_RE = re.compile(r"(?<![A-Za-z0-9])(?:/opt|~)/[A-Za-z0-9_./-]+")
_FENCED_SLASH_CMD_RE = re.compile(
    r"(?<![A-Za-z0-9_./:-])/(ccba-[a-z0-9-]+|bigbim-[a-z0-9-]+|workflow_[a-z0-9_]+)"
)
_BACKTICK_SPAN_RE = re.compile(r"`([^`\n]+)`")
_REPO_PATH_RE = re.compile(r"^(?:packages|scripts|docs|\.agents)/[A-Za-z0-9_./-]+$")
_NON_STATIC_PATH_LITERALS: frozenset[str] = frozenset(
    {
        "docs/ten-tai-lieu",  # CONTRIBUTING.md git branch naming example
        ".agents/cache/hub-catalog/probe-state.json",  # runtime probe cache file
    }
)
_PLACEHOLDER_MARKERS = ("<", ">", "*", "{", "}", "...")
_SEAM_CARD_MARKER_RE = re.compile(
    r"<!--\s*SEAM_CARD_COUNT_START\s*-->(\d+)<!--\s*SEAM_CARD_COUNT_END\s*-->"
)
_CONSOLE_SCRIPT_ROW_RE = re.compile(
    r"^\|\s*`(ccba-[a-z0-9-]+)`\s*\|\s*`([^`]+)`\s*\|$", re.MULTILINE
)


def _iter_live_docs() -> list[Path]:
    """Return sorted list of live documentation files subject to anti-drift enforcement."""
    fixed = [
        HUB_ROOT / "README.md",
        HUB_ROOT / "PLATFORM.md",
        HUB_ROOT / "CONTRIBUTING.md",
        HUB_ROOT / "scripts" / "README.md",
        HUB_ROOT / ".md" / "peer_exchange" / "PEER_HANDSHAKE.md",
        HUB_ROOT / ".md" / "peer_exchange" / "README.md",
    ]
    globs = [
        sorted((HUB_ROOT / "packages").glob("*/README.md")),
        sorted((HUB_ROOT / "docs" / "sop").glob("*.md")),
        sorted((HUB_ROOT / "docs" / "governance").glob("*.md")),
        sorted((HUB_ROOT / "docs" / "references").glob("*.md")),
        sorted((HUB_ROOT / "docs" / "playbooks").glob("*.md")),
    ]
    docs = [p for p in fixed if p.exists()]
    for group in globs:
        docs.extend(group)
    return sorted(set(docs), key=lambda p: p.relative_to(HUB_ROOT).as_posix())


def _load_registered_commands() -> set[str]:
    """Load registered slash commands from active skills and host command allowlist."""
    commands = {c.lower() for c in ALLOWED_HOST_COMMANDS}
    for skill_md in sorted(SKILLS_DIR.glob("**/SKILL.md")):
        text = skill_md.read_text(encoding="utf-8")
        commands.add(f"/{skill_md.parent.name.lower()}")
        if text.startswith("---"):
            parts = text.split("---", 2)
            if len(parts) >= 3:
                fm = yaml.safe_load(parts[1]) or {}
                if isinstance(fm, dict) and fm.get("command"):
                    commands.add(str(fm["command"]).strip().lower())
    return commands


def _scan_machine_paths(rel_path: str, content: str) -> list[str]:
    """Find disallowed hardcoded D:\\GitHubProjects paths across all lines including fences."""
    exempt_substrings = _PROHIBITION_EXEMPTIONS.get(rel_path, ())
    violations: list[str] = []
    for idx, line in enumerate(content.splitlines(), 1):
        if not _MACHINE_PATH_RE.search(line):
            continue
        if _MACHINE_PATH_ALLOW_TOKEN in line:
            continue
        if any(s in line for s in exempt_substrings):
            continue
        violations.append(f"{rel_path}:{idx}: hardcoded hub machine path -> {line.strip()}")
    return violations


def _scan_fenced_and_inline_slash_commands(
    rel_path: str, content: str, allowed: set[str]
) -> list[str]:
    """Scan all lines (including fenced code blocks) for unregistered CCBA/BIGBIM/workflow cmds."""
    violations: list[str] = []
    for idx, line in enumerate(content.splitlines(), 1):
        for match in _FENCED_SLASH_CMD_RE.finditer(line):
            cmd = f"/{match.group(1).lower()}"
            if cmd not in allowed:
                violations.append(f"{rel_path}:{idx}: unregistered slash command '{cmd}'")
    return violations


def test_live_docs_relative_links_exist() -> None:
    """Verify every relative markdown link across live docs resolves on disk."""
    validator = SkillValidator(CATALOG_PATH)
    issues: list[str] = []
    for doc in _iter_live_docs():
        issues.extend(validator.validate_markdown_links(doc))
    assert not issues, "\n".join(str(i) for i in issues)


def test_live_docs_repo_paths_exist() -> None:
    """Verify literal backtick repo paths under packages/, scripts/, docs/, .agents/ exist."""
    missing: list[str] = []
    for doc in _iter_live_docs():
        rel = doc.relative_to(HUB_ROOT).as_posix()
        for idx, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
            for span in _BACKTICK_SPAN_RE.findall(line):
                candidate = span.strip().rstrip(".,;:")
                if not _REPO_PATH_RE.match(candidate):
                    continue
                if any(marker in candidate for marker in _PLACEHOLDER_MARKERS):
                    continue
                if candidate in _NON_STATIC_PATH_LITERALS:
                    continue
                target = HUB_ROOT / candidate.rstrip("/")
                if not target.exists():
                    missing.append(f"{rel}:{idx}: missing repo path '{candidate}'")
    assert not missing, "\n".join(missing)


def test_live_docs_slash_commands_valid() -> None:
    """Verify slash commands in prose and fenced blocks match active skills or allowlist."""
    allowed = _load_registered_commands()
    validator = SkillValidator(CATALOG_PATH)
    issues: list[str] = []
    for doc in _iter_live_docs():
        rel = doc.relative_to(HUB_ROOT).as_posix()
        content = doc.read_text(encoding="utf-8")
        sanitized_for_validator = _POSIX_DIR_RE.sub("", content)
        issues.extend(
            str(i)
            for i in validator.audit_slash_commands(
                doc, sanitized_for_validator, registered_commands=allowed
            )
        )
        issues.extend(_scan_fenced_and_inline_slash_commands(rel, content, allowed))
    assert not issues, "\n".join(sorted(set(issues)))


def test_live_docs_no_hardcoded_hub_machine_path() -> None:
    """Block D:\\GitHubProjects / D:/GitHubProjects outside explicit allow-token or prohibition prose."""
    violations: list[str] = []
    for doc in _iter_live_docs():
        rel = doc.relative_to(HUB_ROOT).as_posix()
        violations.extend(_scan_machine_paths(rel, doc.read_text(encoding="utf-8")))
    assert not violations, "\n".join(violations)


def _load_pyproject(pyproject_path: Path) -> dict[str, Any]:
    """Load pyproject.toml across Python 3.10 (tomli) and 3.11+ (tomllib)."""
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib  # type: ignore[import-not-found,no-redef]
    result: dict[str, Any] = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    return result


def test_scripts_readme_matches_pyproject_console_scripts() -> None:
    """Ensure scripts/README.md console script table matches pyproject.toml [project.scripts]."""
    pyproject = _load_pyproject(PYPROJECT_PATH)
    expected: dict[str, str] = dict(pyproject["project"]["scripts"])
    readme = (HUB_ROOT / "scripts" / "README.md").read_text(encoding="utf-8")
    actual = dict(_CONSOLE_SCRIPT_ROW_RE.findall(readme))
    assert actual == expected, f"Console scripts drift: README={actual} vs pyproject={expected}"


def test_readme_seam_card_count_marker_matches_yaml() -> None:
    """Ensure README.md SEAM_CARD_COUNT marker matches seam-contracts.yaml cards length."""
    contracts = yaml.safe_load(SEAM_CONTRACTS_PATH.read_text(encoding="utf-8"))
    expected_count = len(contracts["cards"])
    readme = (HUB_ROOT / "README.md").read_text(encoding="utf-8")
    matches = _SEAM_CARD_MARKER_RE.findall(readme)
    assert matches, "README.md is missing SEAM_CARD_COUNT marker"
    assert all(int(m) == expected_count for m in matches), (
        f"SEAM_CARD_COUNT mismatch: README={matches} vs yaml={expected_count}"
    )


def test_machine_path_guard_catches_code_fence_and_soft_comments() -> None:
    """Ensure bypass attempts via code fences, soft comments, or partial tokens fail closed."""
    sample = "\n".join(
        [
            "```bash",
            r'pip install -e "D:\GitHubProjects\ccba-agent-platform\packages\ccba-ai"',
            'pip install -e "D:/GitHubProjects/ccba-agent-platform/packages/ccba-ai"  # example',
            'DEFAULT_HUB = r"D:\\GitHubProjects\\ccba-agent-platform"  # ccba:allow',
            'VALID_EXEMPT = r"D:\\GitHubProjects\\ccba-agent-platform"  # ccba:allow-machine-path',
            "```",
        ]
    )
    hits = _scan_machine_paths("docs/sample.md", sample)
    assert len(hits) == 3, f"Expected 3 violations (got {len(hits)}): {hits}"
    assert all("VALID_EXEMPT" not in h for h in hits)


def test_slash_command_fence_scan_catches_code_fenced_dead_commands() -> None:
    """Ensure dead commands inside ```text fences cannot bypass slash command enforcement."""
    allowed = {"/ccba-ai-qc-pccc-audit"}
    sample = "\n".join(
        [
            "```text",
            "/workflow_pccc_cdt_tuthamdinh",
            "/ccba-to-questionnaire",
            "/ccba-ai-qc-pccc-audit",
            "```",
        ]
    )
    hits = _scan_fenced_and_inline_slash_commands("docs/sample.md", sample, allowed)
    assert len(hits) == 2, f"Expected 2 violations (got {len(hits)}): {hits}"
    assert any("/workflow_pccc_cdt_tuthamdinh" in h for h in hits)
    assert any("/ccba-to-questionnaire" in h for h in hits)
