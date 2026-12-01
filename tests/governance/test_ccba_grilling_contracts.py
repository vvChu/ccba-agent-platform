"""Deterministic Zero-LLM contract tests protecting /ccba-grilling (PR 3 / Wave 2)."""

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
SKILL_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-grilling"
SKILL_MD = SKILL_DIR / "SKILL.md"
TEST_CASES_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-eval-gate" / "test_cases"


def test_ccba_grilling_core_invariants_and_token_ceiling() -> None:
    """Verify ccba-grilling keeps Step 0, one-by-one Yes alignment, ADR-0067, and token ceiling."""
    content = SKILL_MD.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 4199, f"ccba-grilling/SKILL.md exceeded token ceiling: {tokens} > 4199"

    for marker in (
        "in-your-own-words",
        "sharpen",
        "outside check",
        "one-by-one",
        "Đồng ý / Yes",
        "references/to-questionnaire.md",
        "/ccba-issue-tree",
        "peer-dispatch --profile audit_plan",
        "Visual Prototype Grilling",
        "RULE-3.5",
        "RULE-2.22",
    ):
        assert marker in content, f"Missing required invariant '{marker}' in ccba-grilling/SKILL.md"


def test_ccba_grilling_directory_clean_and_tier_b_dataset() -> None:
    """Verify SkillValidator cleanliness and Tier-1 N=12 (8 tuning / 4 holdout) dataset slicing."""
    issues = SkillValidator(HUB_ROOT).audit_skill_directory(SKILL_DIR)
    assert not issues, f"SkillValidator reported issues in ccba-grilling: {issues}"

    contract = resolve_domain_dataset_contract("ccba-grilling", test_cases_dir=TEST_CASES_DIR)
    assert contract.status == "CONFIGURED"
    assert contract.tier == "tier1_skill"
    assert contract.dataset_file == "eval_grilling.json"

    items = load_eval_dataset(skill_name="ccba-grilling", project_root=HUB_ROOT)
    assert len(items) == 12, f"Expected 12 eval items for ccba-grilling, got {len(items)}"
    sliced = AdaptiveDataSlicer().slice(items)
    assert sliced.tier == SlicingTier.TIER_B
    assert sliced.tuning_size == 8
    assert sliced.holdout_size == 4
