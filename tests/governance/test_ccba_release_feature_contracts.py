"""Deterministic Zero-LLM contract tests protecting /ccba-release-feature (PR 3 / Wave 2)."""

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
SKILL_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-release-feature"
SKILL_MD = SKILL_DIR / "SKILL.md"
TEST_CASES_DIR = HUB_ROOT / ".agents" / "skills" / "ccba-eval-gate" / "test_cases"


def test_ccba_release_feature_triht_merge_and_rest_locks() -> None:
    """Verify ccba-release-feature locks TRIHT gates, RULE-2.21, ADR-0067, and REST fallback."""
    content = SKILL_MD.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 4000, f"ccba-release-feature/SKILL.md exceeded 4000 tokens: {tokens}"

    for marker in (
        'check_release_cleanliness.py" --phase pre',
        'check_release_cleanliness.py" --phase post',
        "run_isolated_tests.py --all --stress",
        "RULE-4.21",
        "RULE-2.21",
        "verify-ccba-*/SKILL.md",
        "merge-base --is-ancestor",
        "--squash --delete-branch",
        "Ngoại lệ `git worktree` cô lập (`RULE-4.21`)",
        "không kèm `--delete-branch`",
        "door-triage",
        "--enforce-tradeoff-card",
        "--require-post-impl-review",
        "Plan != Post-Impl",
        "audit_pr_comments.py",
        ".md/knowledge/reports/walkthrough.md",
        "ensure_single_instance('pytest')",
        "references/release_scripts_and_recovery.md",
    ):
        assert marker in content, (
            f"Missing required invariant '{marker}' in ccba-release-feature/SKILL.md"
        )

    ref_text = (SKILL_DIR / "references" / "release_scripts_and_recovery.md").read_text(
        encoding="utf-8"
    )
    for ref_marker in ("merge_method=squash", "REQUIRED_STATUS_CHECKS", "docs/walkthrough-pr-"):
        assert ref_marker in ref_text, f"Missing '{ref_marker}' in release_scripts_and_recovery.md"


def test_ccba_release_feature_directory_clean_and_tier_b_dataset() -> None:
    """Verify SkillValidator cleanliness and Tier-1 N=12 (8 tuning / 4 holdout) dataset slicing."""
    issues = SkillValidator(HUB_ROOT).audit_skill_directory(SKILL_DIR)
    assert not issues, f"SkillValidator reported issues in ccba-release-feature: {issues}"

    contract = resolve_domain_dataset_contract(
        "ccba-release-feature", test_cases_dir=TEST_CASES_DIR
    )
    assert contract.status == "CONFIGURED"
    assert contract.tier == "tier1_skill"
    assert contract.dataset_file == "eval_release_feature.json"
    assert contract.dataset_path is not None

    tier1_items = load_eval_dataset(dataset_path=contract.dataset_path, project_root=HUB_ROOT)
    assert len(tier1_items) == 12
    sliced = AdaptiveDataSlicer().slice(tier1_items)
    assert sliced.tier == SlicingTier.TIER_B
    assert sliced.tuning_size == 8
    assert sliced.holdout_size == 4

    merged_items = load_eval_dataset(skill_name="ccba-release-feature", project_root=HUB_ROOT)
    assert len(merged_items) >= 12
