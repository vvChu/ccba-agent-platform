"""Deterministic contract tests protecting /ccba-ask v1.5.0 and /ccba-knowledge-loop v1.2.0.

Locks empirically-grounded invariants introduced after the 543-transcript activation audit
and post-Wave-3 ADR-0061/0066/0067 parity upgrades:
- Read-Only Consultation (Mention != Invoke) lock in ccba-ask/SKILL.md
- Mandatory delegation_matrix.md load directive & preserved ADR-0035 / run_workflow safety locks
- Top-20 live skill map coverage, ADR-0061/0066/0067 anchors & LF token budget ceiling
- Zero Spoke-specific residue (vvc-notes / Command.md / Friday Alpha Arena)
- Cross-bundle / scope: hub relative link hygiene in ccba-ask & brainstorm_topics.yaml parity
- Host slash command allowlist (/plan, /teamwork, /swarm) & full directory audit cleanliness
- Single-session vs multi-source boundary & After-Friction Hook in ccba-knowledge-loop
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from ccba_harness._skill_content_checks import ALLOWED_HOST_COMMANDS
from ccba_harness.economy import count_skill_tokens_lf
from ccba_harness.skill_validator import SkillValidator

pytestmark = [pytest.mark.fast, pytest.mark.unit]

HUB_ROOT = Path(__file__).resolve().parent.parent.parent
ASK_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-ask"
ASK_SKILL = ASK_DIR / "SKILL.md"
KNOWLEDGE_LOOP_SKILL = HUB_ROOT / ".agents" / "skills" / "ccba-knowledge-loop" / "SKILL.md"


def test_ccba_ask_read_only_lock_and_legacy_triggers() -> None:
    """Verify ccba-ask v1.4.0 enforces Mention != Invoke and preserves coordinator alias triggers."""
    content = ASK_SKILL.read_text(encoding="utf-8")
    assert "Mention ≠ Invoke" in content
    assert "CHỈ TƯ VẤN" in content
    assert "references/delegation_matrix.md" in content
    assert (
        "repo hiện tại (Hub/nội bộ Spoke) qua [`/ccba-create-pr`](../ccba-create-pr/SKILL.md); "
        "chỉ đóng góp ngược Spoke → Hub qua [`/ccba-contribute-to-hub`](../ccba-contribute-to-hub/SKILL.md)"
    ) in content

    fm = yaml.safe_load(content.split("---", 2)[1]) or {}
    triggers = set(fm.get("triggers", []))
    for required_alias in ("ccba-wait-what", "wait-what", "ccba-brainstorm", "brainstorm"):
        assert required_alias in triggers, f"Missing coordinator alias trigger: {required_alias}"


def test_ccba_ask_top_skills_coverage_and_token_ceiling() -> None:
    """Verify ccba-ask/SKILL.md covers top-used skills while remaining below its 4013 LF token cap."""
    content = ASK_SKILL.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 4013, f"ccba-ask/SKILL.md exceeded token ceiling: {tokens} > 4013"

    required_skills = (
        "/ccba-release-feature",
        "/ccba-update-spoke",
        "/ccba-wayfinder",
        "/ccba-review-proposal",
        "/ccba-create-verification-skill",
        "/ccba-research",
        "/ccba-xia",
        "/ccba-code-review",
        "/ccba-youtube-learn",
    )
    missing = [cmd for cmd in required_skills if cmd not in content]
    assert not missing, f"ccba-ask/SKILL.md is missing top real-world skills: {missing}"


def test_ccba_ask_zero_spoke_leakage_and_delegation_locks() -> None:
    """Verify zero vvc-notes Spoke leakage and verbatim safety locks in delegation_matrix.md."""
    forbidden_tokens = ("Command.md", "Friday Alpha Arena", "Adversarial Twin Mode", "vvc-notes")
    for md_file in sorted(ASK_DIR.rglob("*.md")):
        if ".skill_versions" in md_file.parts:
            continue
        text = md_file.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in text, f"Spoke-specific token '{token}' leaked into {md_file}"

    delegation_md = (ASK_DIR / "references" / "delegation_matrix.md").read_text(encoding="utf-8")
    for lock in (
        "ADR-0035",
        "depth limit = 1",
        'type_name="research"',
        'workspace="inherit"',
        "view_file",
        "grep_search",
        "read_resource",
        "finish",
        "apply_worker_patch.py",
    ):
        assert lock in delegation_md, f"Missing delegation safety lock '{lock}'"


def test_host_commands_allowlist_and_ccba_ask_directory_audit() -> None:
    """Verify /plan, /teamwork, /swarm are allowlisted and ccba-ask passes full directory audit."""
    for host_cmd in ("/plan", "/teamwork", "/swarm"):
        assert host_cmd in ALLOWED_HOST_COMMANDS, f"Missing host command in allowlist: {host_cmd}"

    builtin_ref = (ASK_DIR / "references" / "builtin_vs_ccba.md").read_text(encoding="utf-8")
    for host_cmd in ("`/plan`", "`/teamwork`", "`/swarm`"):
        assert host_cmd in builtin_ref, (
            f"Expected canonical host command {host_cmd} in builtin_vs_ccba.md"
        )
    for specialized in (
        "`/ccba-book-compiler` `[_consulting]`",
        "`/ccba-legal-ingest` `[_consulting]`",
    ):
        assert specialized in builtin_ref, (
            f"Expected specialized Close Calls entry {specialized} in builtin_vs_ccba.md"
        )

    validator = SkillValidator(HUB_ROOT)
    issues = validator.audit_skill_directory(ASK_DIR)
    assert not issues, f"SkillValidator reported issues in ccba-ask: {issues}"


def test_ccba_ask_adr_0061_0066_0067_anchors_and_brainstorm_topics_parity() -> None:
    """Verify v1.5.0 reflects ADR-0061/0066/0067 invariants and brainstorm_topics.yaml parity."""
    skill_text = ASK_SKILL.read_text(encoding="utf-8")
    for required_anchor in (
        "ccba-platform find-seam",
        "door-triage --require-post-impl-review",
        "ccba-peer",
        "Plan != Post-Impl",
        "/ccba-knowledge-loop",
        "$CCBA_HUB_PATH",
        "/ccba-platform",
    ):
        assert required_anchor in skill_text, (
            f"Missing v1.5.0 ADR anchor '{required_anchor}' in ccba-ask/SKILL.md"
        )

    phase_md = (ASK_DIR / "references" / "phase_boundaries.md").read_text(encoding="utf-8")
    assert "delegation_matrix.md" in phase_md, (
        "phase_boundaries.md Subagent branch must reference delegation_matrix.md"
    )

    skills_root = HUB_ROOT / ".agents" / "skills"
    active_skills = {p.parent.name for p in skills_root.glob("*/SKILL.md")}
    topics_data = yaml.safe_load(
        (ASK_DIR / "resources" / "brainstorm_topics.yaml").read_text(encoding="utf-8")
    )
    missing_skills: list[str] = []
    for topic in topics_data.get("topics", []):
        for req_skill in topic.get("required_skills", []):
            if req_skill not in active_skills:
                missing_skills.append(f"{topic.get('topic_id')}:{req_skill}")
    assert not missing_skills, (
        f"brainstorm_topics.yaml references non-existent Hub skills: {missing_skills}"
    )


def test_ccba_ask_no_cross_bundle_or_hub_only_relative_links() -> None:
    """Ensure ccba-ask (_core/universal) never hard-links relative paths to hub or non-_core skills."""
    skills_root = (HUB_ROOT / ".agents" / "skills").resolve()
    skill_meta: dict[str, tuple[str, str]] = {}
    for sf in sorted(skills_root.glob("*/SKILL.md")):
        fm = yaml.safe_load(sf.read_text(encoding="utf-8").split("---", 2)[1]) or {}
        skill_meta[sf.parent.name] = (str(fm.get("bundle", "")), str(fm.get("scope", "")))

    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    violations: list[str] = []
    for md_file in sorted(ASK_DIR.rglob("*.md")):
        if ".skill_versions" in md_file.parts:
            continue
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
                if not rel.parts:
                    continue
                dst_skill = rel.parts[0]
                if dst_skill == "ccba-ask" or dst_skill not in skill_meta:
                    continue
                dst_bundle, dst_scope = skill_meta[dst_skill]
                if dst_scope == "hub" or dst_bundle != "_core":
                    violations.append(
                        f"{md_file.relative_to(ASK_DIR)}:{lineno} -> {dst_skill} "
                        f"({dst_bundle}/{dst_scope})"
                    )
    assert not violations, (
        f"ccba-ask must use inline code (not relative links) for hub/non-_core skills: {violations}"
    )


def test_ccba_knowledge_loop_boundary_and_after_friction_hook() -> None:
    """Verify ccba-knowledge-loop v1.2.0 clarifies boundary, loosens input_documents, and adds hook."""
    content = KNOWLEDGE_LOOP_SKILL.read_text(encoding="utf-8")
    assert count_skill_tokens_lf(content) <= 4000
    assert "Ranh giới với [`/ccba-ask`]" in content
    assert "không bắt buộc sao chép sang `input_documents/`" in content
    assert "After-Friction Hook" in content
    assert "Single-Writer" in content
