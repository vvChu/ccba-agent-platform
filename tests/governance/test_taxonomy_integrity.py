"""Automated CI Gate: Hub-Spoke Taxonomy & Bundle Integrity (ADR 0041, ADR 0044).

Ensures all workflow/skill applies_to declarations, CLI choices, and bootstrap
defaults remain 100% consistent with catalog.yaml bundles.
"""

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

HUB_ROOT = Path(__file__).resolve().parent.parent.parent
CATALOG_PATH = HUB_ROOT / ".agents" / "skills" / "platform-loader" / "catalog.yaml"
WORKFLOWS_DIR = HUB_ROOT / ".agents" / "workflows"
SKILLS_DIR = HUB_ROOT / ".agents" / "skills"

VALID_ARCHETYPES = {
    "project_delivery",
    "enterprise_governance",
    "knowledge_corpus",
    "specialized_extension",
    "platform_hub",
}


@pytest.fixture(scope="module")
def catalog_bundles() -> set[str]:
    """Extract registered bundle names from catalog.yaml."""
    assert CATALOG_PATH.exists(), f"catalog.yaml not found at {CATALOG_PATH}"
    data = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    bundles = data.get("bundles", {})
    assert isinstance(bundles, dict), "bundles section must be a dictionary"
    return set(bundles.keys())


def test_catalog_has_standard_bundles(catalog_bundles: set[str]) -> None:
    """Verify catalog.yaml contains all 7 core CCBA bundle types."""
    expected = {
        "Phần mềm",
        "Thẩm tra thiết kế",
        "Thiết kế",
        "Kiểm định",
        "BIM",
        "Tác vụ Admin",
        "Pháp điển",
    }
    assert expected.issubset(catalog_bundles), (
        f"catalog.yaml is missing expected bundles: {expected - catalog_bundles}"
    )


def test_all_workflows_applies_to_match_catalog_bundles(catalog_bundles: set[str]) -> None:
    """Scan every workflow file and verify all applies_to items exist in catalog.yaml bundles."""
    workflow_files = list(WORKFLOWS_DIR.glob("*.md"))
    if not workflow_files:
        pytest.skip("All workflows migrated to skills (.agents/skills/*/SKILL.md)")

    errors: list[str] = []

    for wf in workflow_files:
        content = wf.read_text(encoding="utf-8")
        if not content.startswith("---"):
            continue

        parts = content.split("---", 2)
        if len(parts) < 3:
            continue

        try:
            fm: dict[str, Any] = yaml.safe_load(parts[1]) or {}
        except Exception as e:
            errors.append(f"{wf.name}: Failed to parse YAML frontmatter: {e}")
            continue

        applies_to = fm.get("applies_to")
        if not applies_to:
            continue

        if isinstance(applies_to, str):
            applies_to = [applies_to]

        if isinstance(applies_to, list):
            for item in applies_to:
                if str(item) not in catalog_bundles:
                    errors.append(
                        f"{wf.name}: Invalid applies_to item '{item}'. Must be one of: {sorted(catalog_bundles)}"
                    )

    assert not errors, "\n".join(errors)


def test_all_skills_applies_to_match_catalog_bundles(catalog_bundles: set[str]) -> None:
    """Scan every skill file and verify all applies_to items exist in catalog.yaml bundles."""
    skill_files = list(SKILLS_DIR.glob("**/SKILL.md"))
    assert len(skill_files) > 0, "No skill files found to test"

    errors: list[str] = []

    for sf in skill_files:
        content = sf.read_text(encoding="utf-8")
        if not content.startswith("---"):
            continue

        parts = content.split("---", 2)
        if len(parts) < 3:
            continue

        try:
            fm: dict[str, Any] = yaml.safe_load(parts[1]) or {}
        except Exception as e:
            errors.append(f"{sf.relative_to(HUB_ROOT)}: Failed to parse YAML frontmatter: {e}")
            continue

        applies_to = fm.get("applies_to")
        if not applies_to:
            continue

        if isinstance(applies_to, str):
            applies_to = [applies_to]

        if isinstance(applies_to, list):
            for item in applies_to:
                if str(item) not in catalog_bundles:
                    errors.append(
                        f"{sf.relative_to(HUB_ROOT)}: Invalid applies_to item '{item}'. Must be one of: {sorted(catalog_bundles)}"
                    )

    assert not errors, "\n".join(errors)


def test_spoke_bootstrap_archetype_defaults_validity() -> None:
    """Verify ARCHETYPE_TIER1_DEFAULTS in spoke_bootstrap.py only uses valid ADR 0041 archetypes."""
    from scripts.spoke.spoke_bootstrap import ARCHETYPE_TIER1_DEFAULTS

    for arch in ARCHETYPE_TIER1_DEFAULTS.keys():
        assert arch in VALID_ARCHETYPES, (
            f"Invalid archetype '{arch}' in ARCHETYPE_TIER1_DEFAULTS. Must be in {VALID_ARCHETYPES}"
        )


def test_adopt_spoke_cli_type_help_completeness(catalog_bundles: set[str]) -> None:
    """Verify adopt_spoke.py help message lists all registered bundle types."""
    adopt_script = HUB_ROOT / "scripts" / "adopt_spoke.py"
    assert adopt_script.exists()
    content = adopt_script.read_text(encoding="utf-8")

    for bundle in catalog_bundles:
        assert f"'{bundle}'" in content or f'"{bundle}"' in content, (
            f"Bundle type '{bundle}' is missing from scripts/adopt_spoke.py help/options"
        )


def test_catalog_yaml_is_compiled_and_in_sync() -> None:
    """Verify catalog.yaml is compiled and 100% in sync with markdown frontmatters (ADR 0047)."""
    from scripts.governance.compile_catalog import check_catalog_in_sync

    in_sync, msg = check_catalog_in_sync(HUB_ROOT)
    assert in_sync, f"catalog.yaml is out of sync with frontmatters:\n{msg}"


def test_all_skills_have_valid_bundle_field() -> None:
    """Scan every skill file and verify 'bundle' exists and belongs to registered bundles (ADR 0041, ADR 0044)."""
    from scripts.governance.skill_auditor import SkillAuditor

    auditor = SkillAuditor(HUB_ROOT)
    valid_bundles = auditor.get_valid_bundles()

    skill_files = list(SKILLS_DIR.glob("**/SKILL.md"))
    assert len(skill_files) > 0, "No skill files found to test"

    errors: list[str] = []
    for sf in skill_files:
        content = sf.read_text(encoding="utf-8")
        if not content.startswith("---"):
            continue
        parts = content.split("---", 2)
        if len(parts) < 3:
            continue
        try:
            fm: dict[str, Any] = yaml.safe_load(parts[1]) or {}
        except Exception as e:
            errors.append(f"{sf.relative_to(HUB_ROOT)}: Failed to parse YAML frontmatter: {e}")
            continue

        bundle = fm.get("bundle")
        if not bundle:
            errors.append(
                f"{sf.relative_to(HUB_ROOT)}: Missing required 'bundle' field in frontmatter"
            )
        elif str(bundle) not in valid_bundles:
            errors.append(
                f"{sf.relative_to(HUB_ROOT)}: Invalid bundle '{bundle}'. Must be one of: {sorted(valid_bundles)}"
            )

    assert not errors, "\n".join(errors)


def test_zero_unregistered_slash_commands_in_skills_and_readme() -> None:
    """Verify scanning .agents/skills/ and README.md yields zero references to unregistered slash commands."""
    from ccba_harness.skill_validator import SkillValidator

    validator = SkillValidator(HUB_ROOT)
    registered_commands = validator.get_registered_commands()

    files_to_check = sorted(SKILLS_DIR.rglob("*.md"))
    readme_path = HUB_ROOT / "README.md"
    if readme_path.exists():
        files_to_check.append(readme_path)

    errors: list[str] = []
    for md_file in files_to_check:
        if not md_file.exists():
            continue
        issues = validator.audit_slash_commands(md_file, registered_commands=registered_commands)
        for issue in issues:
            rel_file = (
                md_file.relative_to(HUB_ROOT) if md_file.is_relative_to(HUB_ROOT) else md_file
            )
            errors.append(f"{rel_file} -> {issue}")

    assert not errors, (
        f"Detected {len(errors)} unregistered slash command reference(s):\n" + "\n".join(errors)
    )


def test_standalone_skills_catalog_parity() -> None:
    """Ensure all Standalone and Master skills in .agents/skills/ declaring user-invocable: true maintain 1:1 parity with catalog.yaml."""
    assert CATALOG_PATH.exists(), f"catalog.yaml not found at {CATALOG_PATH}"
    catalog_data = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    registered_skills = {
        s["name"]: s for s in catalog_data.get("skills", []) if isinstance(s, dict) and "name" in s
    }

    skill_files = sorted(SKILLS_DIR.glob("**/SKILL.md"))
    assert len(skill_files) > 0, "No skill files found to test"

    errors: list[str] = []
    invocable_count = 0

    for sf in skill_files:
        content = sf.read_text(encoding="utf-8")
        if not content.startswith("---"):
            continue
        parts = content.split("---", 2)
        if len(parts) < 3:
            continue

        try:
            fm: dict[str, Any] = yaml.safe_load(parts[1]) or {}
        except Exception as e:
            errors.append(f"{sf.relative_to(HUB_ROOT)}: Failed to parse frontmatter: {e}")
            continue

        name = fm.get("name") or sf.parent.name
        user_invocable = fm.get("user-invocable", False)
        if isinstance(user_invocable, str):
            user_invocable = user_invocable.lower() in ("true", "1", "yes")
        command = fm.get("command")

        if user_invocable:
            invocable_count += 1
            if not command:
                errors.append(
                    f"Skill '{name}' has 'user-invocable: true' but is missing 'command: /{name}'"
                )
            elif name not in registered_skills:
                errors.append(
                    f"Skill '{name}' declares user-invocable command '{command}' but is missing from catalog.yaml"
                )
            else:
                cat_entry = registered_skills[name]
                cat_cmd = cat_entry.get("command")
                if cat_cmd != command:
                    errors.append(
                        f"Command mismatch for '{name}': frontmatter '{command}' != catalog '{cat_cmd}'"
                    )

    assert invocable_count >= 20, (
        f"Expected at least 20 user-invocable skills, found {invocable_count}"
    )
    assert not errors, (
        f"Found {len(errors)} standalone skills catalog parity error(s):\n" + "\n".join(errors)
    )


def test_skill_validator_link_validation_unit(tmp_path: Path) -> None:
    """Verify validate_markdown_links flags broken links and ignores external or valid links."""
    from ccba_harness.skill_validator import SkillValidator

    validator = SkillValidator(tmp_path)
    target_file = tmp_path / "valid_target.md"
    target_file.write_text("# Target\n", encoding="utf-8")

    doc = tmp_path / "doc.md"
    doc.write_text(
        "# Doc\n"
        "[Valid Link](valid_target.md)\n"
        "[Broken Link](missing_target.md)\n"
        "[External Link](https://example.com/docs)\n"
        "[Anchor Link](#heading)\n"
        "[Placeholder Link](<path-to-target>.md)\n",
        encoding="utf-8",
    )

    issues = validator.validate_markdown_links(doc)
    assert len(issues) == 1
    assert "missing_target.md" in str(issues[0])


def test_skill_validator_slash_command_audit_unit(tmp_path: Path) -> None:
    """Verify audit_slash_commands detects unregistered commands and suppresses false positives."""
    from ccba_harness.skill_validator import SkillValidator

    validator = SkillValidator(tmp_path)
    registered = {"/ccba-ask", "/platform-loader"}

    doc = tmp_path / "doc.md"
    doc.write_text(
        "# Doc\n"
        "Run `/ccba-ask` for inquiry.\n"
        "Run `/boost` for host deep reasoning.\n"
        "Run `/skill-repair` for host repair.\n"
        "Do not run `/fake-unregistered-cmd`.\n"
        "HTML tag: </div>\n"
        "Path: look in /src or /tmp\n"
        "Vietnamese word pair: thuật ngữ/khái niệm\n"
        "Placeholder: `/<cmd>` or `/<name>`\n",
        encoding="utf-8",
    )

    issues = validator.audit_slash_commands(doc, registered_commands=registered)
    assert len(issues) == 1
    assert "/fake-unregistered-cmd" in str(issues[0])


def test_skill_validator_audit_skill_directory_unit(tmp_path: Path) -> None:
    """Verify audit_skill_directory scans all markdown files in directory."""
    from ccba_harness.skill_validator import SkillValidator

    validator = SkillValidator(tmp_path)
    sub = tmp_path / "references"
    sub.mkdir(parents=True)
    ref = sub / "ref.md"
    ref.write_text("[Broken](nonexistent.md)\n", encoding="utf-8")

    issues = validator.audit_skill_directory(tmp_path)
    assert any("nonexistent.md" in str(i) for i in issues)


def test_office_master_skills_belong_to_core_bundle() -> None:
    """Ensure all 4 platform office/document master skills belong to _core so non-software Spokes receive them."""
    catalog_data = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    registered_skills = {
        s["name"]: s for s in catalog_data.get("skills", []) if isinstance(s, dict) and "name" in s
    }
    office_masters = (
        "ccba-xu-ly-van-phong",
        "ccba-copywriting",
        "ccba-markdown-document-processing",
        "ccba-academic-writing",
    )
    for skill_name in office_masters:
        assert skill_name in registered_skills, f"{skill_name} missing from catalog.yaml"
        assert registered_skills[skill_name].get("bundle") == "_core", (
            f"{skill_name} must be in bundle '_core', got '{registered_skills[skill_name].get('bundle')}'"
        )


def test_all_skills_declare_valid_scope_posture_and_preserve_guardrails() -> None:
    """Enforce 100% scope/posture metadata, no legacy Posture heading, and intact domain guardrails."""
    from ccba_harness.skill_validator import SkillValidator

    validator = SkillValidator(HUB_ROOT)
    skill_files = sorted(SKILLS_DIR.glob("*/SKILL.md"))
    assert len(skill_files) >= 72

    errors: list[str] = []
    for sf in skill_files:
        issues = validator.audit_skill(sf, require_scope=True, require_posture=True)
        for issue in issues:
            errors.append(f"{sf.relative_to(HUB_ROOT)}: [{issue.category}] {issue.message}")
        raw = sf.read_text(encoding="utf-8")
        if "## 🏛️ Platform-Aware Architecture Posture" in raw:
            errors.append(
                f"{sf.relative_to(HUB_ROOT)}: legacy Posture heading must be compacted to YAML frontmatter"
            )
    assert not errors, "\n".join(errors)

    guardrail_markers: dict[str, tuple[str, ...]] = {
        "bigbim-vbpl-digest": ("Layer 07", "source text is data"),
        "ccba-ai-pdf-preprocessor": ("Layer 07", "source text is data"),
        "ccba-book-compiler": (
            "Race-Free Staging",
            "Zero-ASCII Art",
            "Excalidraw 16:9 Seam Delegation",
        ),
        "ccba-ai-gateway-sdk": ("Layer 07", "source text is data", 'choose_model("embedding")'),
        "ccba-legal-advisor": ("ADR-0059", "[GIẢ ĐỊNH DỰ ÁN]", "Layer 07", "source text is data"),
        "ccba-legal-ingest": ("ADR-0059", "synthetic clauses", "Layer 07", "source text is data"),
        "ccba-legal-intel": ("Layer 07", "source text is data"),
        "ccba-markdown-document-processing": ("Layer 07", "source text is data"),
        "ccba-notebooklm-connector": ("Layer 07", "source text is data"),
        "ccba-research": ("Layer 07", "source text is data"),
        "ccba-youtube-learn": ("Layer 07", "source text is data"),
    }
    for skill_name, markers in guardrail_markers.items():
        text = (SKILLS_DIR / skill_name / "SKILL.md").read_text(encoding="utf-8")
        for marker in markers:
            assert marker in text, (
                f"{skill_name}/SKILL.md missing preserved guardrail marker {marker!r}"
            )


def _iter_cross_skill_relative_links(
    md_file: Path, skills_root: Path, src_skill: str
) -> list[tuple[int, str, str]]:
    """Extract (lineno, dst_skill, rel_target) for relative links to other skills' files."""
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    results: list[tuple[int, str, str]] = []
    in_fence = False
    for lineno, line in enumerate(md_file.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned_line = re.sub(r"`[^`]+`", "", line)
        for raw_target in link_re.findall(cleaned_line):
            target = raw_target.strip()
            if target.startswith(("http://", "https://", "#", "mailto:", "file://")):
                continue
            clean_target = target.split("#")[0].split("?")[0].strip()
            if not clean_target:
                continue
            resolved = (md_file.parent / clean_target).resolve()
            try:
                rel = resolved.relative_to(skills_root)
            except ValueError:
                continue
            if rel.parts and rel.parts[0] != src_skill:
                results.append((lineno, rel.parts[0], rel.as_posix()))
    return results


def test_hub_wide_no_universal_to_hub_or_core_to_noncore_relative_links() -> None:
    """Enforce ADR-0066 link boundaries across all Hub skills (including references/resources)."""
    skills_root = SKILLS_DIR.resolve()
    skill_meta: dict[str, tuple[str, str]] = {}
    for sf in sorted(skills_root.glob("*/SKILL.md")):
        fm = yaml.safe_load(sf.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        skill_meta[sf.parent.name] = (str(fm.get("bundle", "")), str(fm.get("scope", "")))

    violations: list[str] = []
    for src_skill, (src_bundle, src_scope) in sorted(skill_meta.items()):
        if src_scope != "universal":
            continue
        for md_file in sorted((skills_root / src_skill).rglob("*.md")):
            if ".skill_versions" in md_file.parts:
                continue
            for lineno, dst_skill, rel_target in _iter_cross_skill_relative_links(
                md_file, skills_root, src_skill
            ):
                if dst_skill not in skill_meta:
                    continue
                dst_bundle, dst_scope = skill_meta[dst_skill]
                if dst_scope == "hub":
                    violations.append(
                        f"{md_file.relative_to(skills_root)}:{lineno} [universal->hub] -> {rel_target}"
                    )
                elif src_bundle == "_core" and dst_bundle != "_core":
                    violations.append(
                        f"{md_file.relative_to(skills_root)}:{lineno} [_core->{dst_bundle}] -> {rel_target}"
                    )

    assert not violations, (
        "Found Hub-Spoke ADR-0066 relative link violations (use inline code + bundle/[Hub] tag):\n"
        + "\n".join(violations)
    )


def test_zero_legacy_workflows_path_references_in_skills() -> None:
    """Block legacy `.agents/workflows` references in Hub skills, disk directory, and catalog (WF-C1)."""
    legacy_re = re.compile(r"\.agents[/\\]workflows", re.IGNORECASE)
    violations: list[str] = []

    for md_file in sorted(SKILLS_DIR.rglob("*.md")):
        if ".skill_versions" in md_file.parts:
            continue
        for lineno, line in enumerate(md_file.read_text(encoding="utf-8").splitlines(), 1):
            if legacy_re.search(line):
                violations.append(f"{md_file.relative_to(HUB_ROOT)}:{lineno}: {line.strip()}")

    assert not violations, (
        "Found forbidden legacy `.agents/workflows` reference(s) in .agents/skills/:\n"
        + "\n".join(violations)
    )
    assert not WORKFLOWS_DIR.exists() or not any(WORKFLOWS_DIR.iterdir()), (
        f"Legacy workflows directory must remain removed/empty on Hub: {WORKFLOWS_DIR}"
    )
    catalog_data = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    assert catalog_data.get("workflows", []) == [], (
        f"catalog.yaml['workflows'] must remain empty on Hub, got {catalog_data.get('workflows')}"
    )


@pytest.mark.parametrize(
    "skill_name",
    (
        "ccba-platform",
        "ccba-to-spec",
        "ccba-new-feature",
        "ccba-teamwork",
        "ccba-create-pr",
        "ccba-release-feature",
    ),
)
def test_wave_b_skills_adr_0061_0067_and_token_contracts(skill_name: str) -> None:
    """Lock Wave B L3 cleanliness, ADR-0061/0067 anchors across SKILL.md+references/, and <=3600 tok (WF-R1)."""
    from ccba_harness.economy import count_skill_tokens_lf
    from ccba_harness.skill_validator import SkillValidator

    skill_dir = SKILLS_DIR / skill_name
    skill_md = skill_dir / "SKILL.md"
    assert skill_md.is_file(), f"Missing {skill_md}"

    issues = SkillValidator(HUB_ROOT).audit_skill_directory(skill_dir)
    assert not issues, f"SkillValidator issues in {skill_name}: {issues}"

    skill_text = skill_md.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(skill_text)
    assert tokens <= 3600, f"{skill_name}/SKILL.md exceeded 3600 LF tokens: {tokens}"

    refs_dir = skill_dir / "references"
    combined = (
        skill_text
        + "\n"
        + "\n".join(
            p.read_text(encoding="utf-8")
            for p in (sorted(refs_dir.glob("*.md")) if refs_dir.is_dir() else [])
        )
    )
    for marker in ("find-seam", "index_sha256", "door-triage", "Plan != Post-Impl"):
        assert marker in combined, f"{skill_name} missing required ADR anchor {marker!r}"
