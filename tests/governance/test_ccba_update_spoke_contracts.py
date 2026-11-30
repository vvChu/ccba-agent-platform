"""Deterministic Zero-LLM contract tests protecting /ccba-update-spoke & fail-closed boundaries."""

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
SKILL_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-update-spoke"
SKILL_MD = SKILL_DIR / "SKILL.md"
TEST_CASES_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-eval-gate" / "test_cases"


def test_ccba_update_spoke_safe_by_default_and_token_ceiling() -> None:
    """Verify ccba-update-spoke locks Safe-by-Default modes, rollback, CCBA_HUB_PATH, and budget."""
    content = SKILL_MD.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 4412, f"ccba-update-spoke/SKILL.md exceeded 4412 token cap: {tokens}"

    for marker in (
        "Safe-by-Default",
        "GitWorkingTreeGuard",
        "--dry-run",
        "--apply",
        "--sync-item",
        "--rollback",
        "--verify",
        "CCBA_HUB_PATH",
        "Non-Destructive Merge",
        "/ccba-sync-upstream",
        "--allow-stale-catalog",
    ):
        assert marker in content, (
            f"Missing required invariant '{marker}' in ccba-update-spoke/SKILL.md"
        )


def test_ccba_update_spoke_dataset_and_fail_closed_unconfigured_guard() -> None:
    """Verify ccba-update-spoke Tier-1 N=12 dataset and keep 3 low-usage skills UNCONFIGURED."""
    issues = SkillValidator(HUB_ROOT).audit_skill_directory(SKILL_DIR)
    assert not issues, f"SkillValidator reported issues in ccba-update-spoke: {issues}"

    contract = resolve_domain_dataset_contract("ccba-update-spoke", test_cases_dir=TEST_CASES_DIR)
    assert contract.status == "CONFIGURED"
    assert contract.tier == "tier1_skill"
    assert contract.dataset_file == "eval_update_spoke.json"
    assert contract.dataset_path is not None

    tier1_items = load_eval_dataset(dataset_path=contract.dataset_path, project_root=HUB_ROOT)
    assert len(tier1_items) == 12
    sliced = AdaptiveDataSlicer().slice(tier1_items)
    assert sliced.tier == SlicingTier.TIER_B
    assert sliced.tuning_size == 8
    assert sliced.holdout_size == 4

    merged_items = load_eval_dataset(skill_name="ccba-update-spoke", project_root=HUB_ROOT)
    assert len(merged_items) >= 12

    for unconfigured_skill in (
        "ccba-book-compiler",
        "ccba-create-verification-skill",
        "ccba-vllm-manager",
    ):
        res = resolve_domain_dataset_contract(unconfigured_skill, test_cases_dir=TEST_CASES_DIR)
        assert res.status == "UNCONFIGURED", (
            f"Expected {unconfigured_skill} to remain fail-closed UNCONFIGURED, got {res}"
        )
