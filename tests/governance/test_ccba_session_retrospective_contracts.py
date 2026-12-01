"""Deterministic Zero-LLM contract tests protecting /ccba-session-retrospective (PR 3 / Wave 2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ccba_harness.economy import count_skill_tokens_lf
from ccba_harness.evals.archetypes import resolve_domain_dataset_contract
from ccba_harness.evals.runner import load_eval_dataset
from ccba_harness.evals.slicing import AdaptiveDataSlicer, SlicingTier
from ccba_harness.skill_validator import SkillValidator

pytestmark = [pytest.mark.fast, pytest.mark.unit]

HUB_ROOT = Path(__file__).resolve().parent.parent.parent
SKILL_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-session-retrospective"
SKILL_MD = SKILL_DIR / "SKILL.md"
TEST_CASES_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-eval-gate" / "test_cases"


def test_ccba_session_retrospective_mutation_cli_and_token_ceiling() -> None:
    """Verify ccba-session-retrospective locks compact CLI mutation, L3 ref, and 6584 token cap."""
    content = SKILL_MD.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 6584, f"ccba-session-retrospective/SKILL.md exceeded 6584 token cap: {tokens}"

    for marker in (
        "10,240 bytes",
        "--upsert-rule",
        "--append-entry",
        "references/knowledge_mutation_cli.md",
        "compact_session_learnings.py",
        "validate_skills.py --enforce-gpi",
        "wiki_health_linter.py",
        "ZeroDeletionGuard",
    ):
        assert marker in content, (
            f"Missing required invariant '{marker}' in ccba-session-retrospective/SKILL.md"
        )

    l3_ref = (SKILL_DIR / "references" / "knowledge_mutation_cli.md").read_text(encoding="utf-8")
    assert "../../../../.md/knowledge/session_learnings.md" in l3_ref
    assert "--allow-deprecated-upsert" in l3_ref
    assert "--entry-target history" in l3_ref
    assert "--entry-target log" in l3_ref


def test_ccba_session_retrospective_directory_clean_and_tier_b_dataset() -> None:
    """Verify SkillValidator cleanliness and Tier-1 N=12 (8 tuning / 4 holdout) dataset slicing."""
    issues = SkillValidator(HUB_ROOT).audit_skill_directory(SKILL_DIR)
    assert not issues, f"SkillValidator reported issues in ccba-session-retrospective: {issues}"

    contract = resolve_domain_dataset_contract(
        "ccba-session-retrospective", test_cases_dir=TEST_CASES_DIR
    )
    assert contract.status == "CONFIGURED"
    assert contract.tier == "tier1_skill"
    assert contract.dataset_file == "eval_session_retrospective.json"
    assert contract.dataset_path is not None

    tier1_items = load_eval_dataset(dataset_path=contract.dataset_path, project_root=HUB_ROOT)
    assert len(tier1_items) == 12
    sliced = AdaptiveDataSlicer().slice(tier1_items)
    assert sliced.tier == SlicingTier.TIER_B
    assert sliced.tuning_size == 8
    assert sliced.holdout_size == 4

    merged_items = load_eval_dataset(skill_name="ccba-session-retrospective", project_root=HUB_ROOT)
    assert len(merged_items) >= 12
