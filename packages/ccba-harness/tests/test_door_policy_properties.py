"""test_door_policy_properties.py - Deterministic Hypothesis PBT for door_policy and backpressure."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ccba_harness.backpressure import (
    _PLACEHOLDER_VALUES,
    PendingReviewItem,
    evaluate_backpressure_queue,
    validate_tradeoff_card,
)
from ccba_harness.door_policy import (
    RecentMergeRecord,
    classify_pr_door,
    compute_cumulative_streak,
    extract_canonical_module,
    is_sampled_for_audit,
    is_two_way_door_only,
)

pytestmark = pytest.mark.fast

_CODE_MODULE_PATHS: dict[str, str] = {
    "packages/ccba-harness": "packages/ccba-harness/src/ccba_harness/change.py",
    "scripts/governance": "scripts/governance/change.py",
    "tools/audit": "tools/audit/change.py",
    "services": "services/feature/change.py",
}
_CODE_MODULES: tuple[str, ...] = tuple(_CODE_MODULE_PATHS)
_EXCLUDED_MODULES: tuple[str, ...] = (".md", "docs", "root", "tests")
_NON_ALLOWLISTED_FILES: tuple[str, ...] = (
    "packages/ccba-harness/src/ccba_harness/cli.py",
    "packages/ccba-harness/src/ccba_harness/door_policy.py",
    "packages/ccba-harness/src/ccba_harness/backpressure.py",
    "scripts/governance/check_dependency_contracts.py",
    ".github/workflows/ci.yml",
    "pyproject.toml",
    "services/api/main.py",
)
_ONE_WAY_SEED_FILES: tuple[str, ...] = (
    ".github/workflows/ci.yml",
    "pyproject.toml",
    "packages/ccba-harness/src/ccba_harness/__init__.py",
    "docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md",
)

_NON_ALLOWLISTED_LIST_ST = st.lists(
    st.sampled_from(_NON_ALLOWLISTED_FILES), min_size=1, max_size=5, unique=True
)
_MERGE_RECORD_ST = st.builds(
    RecentMergeRecord,
    merged_hours_ago=st.floats(
        min_value=0.0, max_value=240.0, allow_nan=False, allow_infinity=False
    ),
    touched_modules=st.lists(
        st.sampled_from(_CODE_MODULES + _EXCLUDED_MODULES), min_size=1, max_size=3, unique=True
    ),
    door_type=st.sampled_from(("TWO_WAY_DOOR", "PAVED_ROAD", "ONE_WAY_DOOR")),
    taste_holder_approved=st.booleans(),
)


def _expected_prior_count(
    module: str,
    recent_merges: list[RecentMergeRecord],
    window_hours: float,
) -> int:
    """Compute reference consecutive unapproved PAVED_ROAD count for one code module."""
    prior = 0
    for rec in recent_merges:
        if rec.merged_hours_ago > window_hours or module not in rec.touched_modules:
            continue
        if rec.taste_holder_approved or rec.door_type == "ONE_WAY_DOOR":
            break
        if rec.door_type == "PAVED_ROAD":
            prior += 1
    return prior


def _make_card_body(core: str, inval: str, hunk: str) -> str:
    """Build a markdown PR body containing a Tradeoff Card with the given field values."""
    return (
        "## Tradeoff Card\n"
        f"- **Core Invariant**: {core}\n"
        f"- **Invalidation Condition**: {inval}\n"
        f"- **Git Hunk Reference**: {hunk}\n"
    )


@given(
    files=_NON_ALLOWLISTED_LIST_ST,
    loc1=st.integers(min_value=0, max_value=500),
    delta_loc=st.integers(min_value=0, max_value=500),
    extra_non_allowlisted=st.lists(
        st.sampled_from(_NON_ALLOWLISTED_FILES), min_size=1, max_size=3, unique=True
    ),
    one_way_seed=st.sampled_from(_ONE_WAY_SEED_FILES),
)
def test_door_classification_monotonicity(
    files: list[str],
    loc1: int,
    delta_loc: int,
    extra_non_allowlisted: list[str],
    one_way_seed: str,
) -> None:
    """Theorem 1 (C1): Increasing logic_loc or adding non-allowlisted files never downgrades ONE_WAY_DOOR.

    Design note: adding a TWO_WAY_DOOR allowlisted file (e.g. README.md) to [] when
    logic_loc > max_paved_loc transitions ONE_WAY_DOOR -> TWO_WAY_DOOR because
    is_two_way_door_only([]) is False while is_two_way_door_only(["README.md"]) is True
    (door_policy.py:213-214,415-416).
    """
    loc2 = loc1 + delta_loc
    r1 = classify_pr_door(files, logic_loc=loc1)
    r2 = classify_pr_door(files, logic_loc=loc2)
    if r1.door_type == "ONE_WAY_DOOR":
        assert r2.door_type == "ONE_WAY_DOOR"

    paved_sample = ["services/api/main.py"]
    assert classify_pr_door(paved_sample, logic_loc=200).door_type == "PAVED_ROAD"
    escalated_loc = classify_pr_door(paved_sample, logic_loc=201)
    assert escalated_loc.door_type == "ONE_WAY_DOOR"
    assert escalated_loc.exceeded_loc_budget is True

    assert all(not is_two_way_door_only([path]) for path in extra_non_allowlisted)
    base_one_way = [one_way_seed]
    assert classify_pr_door(base_one_way, logic_loc=loc1).door_type == "ONE_WAY_DOOR"
    expanded = list(dict.fromkeys([*base_one_way, *extra_non_allowlisted]))
    assert classify_pr_door(expanded, logic_loc=loc1).door_type == "ONE_WAY_DOOR"


@given(
    code_module=st.sampled_from(_CODE_MODULES),
    recent_merges=st.lists(_MERGE_RECORD_ST, min_size=0, max_size=12),
    window_hours=st.floats(min_value=1.0, max_value=168.0, allow_nan=False, allow_infinity=False),
    escalation_k=st.integers(min_value=1, max_value=6),
)
def test_salami_slicing_streak_escalation(
    code_module: str,
    recent_merges: list[RecentMergeRecord],
    window_hours: float,
    escalation_k: int,
) -> None:
    """Theorem 2 (C2): Streak counts unapproved PAVED_ROAD merges in window and excludes doc/test buckets."""
    prior = _expected_prior_count(code_module, recent_merges, window_hours)
    streak = compute_cumulative_streak([code_module], recent_merges, window_hours=window_hours)
    assert streak == 1 + prior
    assert compute_cumulative_streak(list(_EXCLUDED_MODULES), recent_merges, window_hours) == 0

    changed = [_CODE_MODULE_PATHS[code_module]]
    assert extract_canonical_module(changed[0]) == code_module
    assert not is_two_way_door_only(changed)
    result = classify_pr_door(
        changed,
        logic_loc=10,
        recent_merges=recent_merges,
        escalation_k=escalation_k,
        window_hours=window_hours,
    )
    if 1 + prior >= escalation_k:
        assert result.door_type == "ONE_WAY_DOOR"
        assert result.escalated_by_streak is True
    else:
        assert result.door_type == "PAVED_ROAD"
        assert result.escalated_by_streak is False


@given(
    repo=st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters="/-_"),
        min_size=1,
        max_size=40,
    ),
    pr_number=st.integers(min_value=-50, max_value=5000),
    modulo=st.integers(min_value=-2, max_value=20),
)
def test_deterministic_audit_sampler_bounds(repo: str, pr_number: int, modulo: int) -> None:
    """Theorem 3 (N2): Sampler is deterministic, False for pr_number/modulo <= 0, and False for ONE_WAY_DOOR."""
    first = is_sampled_for_audit(repo, pr_number, modulo=modulo)
    second = is_sampled_for_audit(repo, pr_number, modulo=modulo)
    assert first is second
    if pr_number <= 0 or modulo <= 0:
        assert first is False

    one_way = classify_pr_door(
        [".github/workflows/ci.yml"],
        repo=repo,
        pr_number=max(1, pr_number),
    )
    assert one_way.door_type == "ONE_WAY_DOOR"
    assert one_way.sampled_for_audit is False


@given(
    pending_items=st.lists(
        st.builds(
            PendingReviewItem,
            pr_number=st.integers(min_value=1, max_value=9999),
            age_hours=st.floats(
                min_value=0.0, max_value=200.0, allow_nan=False, allow_infinity=False
            ),
            door_type=st.sampled_from(("ONE_WAY_DOOR", "PAVED_ROAD", "TWO_WAY_DOOR")),
        ),
        min_size=0,
        max_size=15,
    ),
    max_pending=st.integers(min_value=1, max_value=8),
    max_age_hours=st.floats(min_value=1.0, max_value=48.0, allow_nan=False, allow_infinity=False),
    is_existing_pr_update=st.booleans(),
    is_hotfix=st.booleans(),
)
def test_backpressure_anti_deadlock_bypass(
    pending_items: list[PendingReviewItem],
    max_pending: int,
    max_age_hours: float,
    is_existing_pr_update: bool,
    is_hotfix: bool,
) -> None:
    """Theorem 4: Backpressure counts only ONE_WAY_DOOR items and never trips under active bypass flags."""
    one_way = [item for item in pending_items if item.door_type == "ONE_WAY_DOOR"]
    expected_count = len(one_way)
    expected_oldest = round(max((item.age_hours for item in one_way), default=0.0), 2)
    would_trip = expected_count > max_pending or expected_oldest > max_age_hours

    status = evaluate_backpressure_queue(
        pending_items,
        max_pending=max_pending,
        max_age_hours=max_age_hours,
        is_existing_pr_update=is_existing_pr_update,
        is_hotfix=is_hotfix,
    )
    assert status.pending_count == expected_count
    assert status.oldest_age_hours == expected_oldest
    if is_existing_pr_update or is_hotfix:
        assert status.is_tripped is False
        assert status.bypass_active is would_trip
    else:
        assert status.is_tripped is would_trip
        assert status.bypass_active is False


@given(
    placeholder=st.sampled_from(sorted(_PLACEHOLDER_VALUES)),
    pad_left=st.text(alphabet=" \t", max_size=3),
    pad_right=st.text(alphabet=" \t", max_size=3),
    upper=st.booleans(),
    field_idx=st.integers(min_value=0, max_value=2),
    max_lines=st.integers(min_value=5, max_value=40),
    start_line=st.integers(min_value=1, max_value=100),
    span=st.integers(min_value=1, max_value=55),
    use_fenced=st.booleans(),
)
def test_tradeoff_card_fail_closed_validation(
    placeholder: str,
    pad_left: str,
    pad_right: str,
    upper: bool,
    field_idx: int,
    max_lines: int,
    start_line: int,
    span: int,
    use_fenced: bool,
) -> None:
    """Theorem 5 (C3): Exact _PLACEHOLDER_VALUES fail closed and hunk validation matches max_lines."""
    val = f"{pad_left}{placeholder.upper() if upper else placeholder}{pad_right}"
    valid_vals = [
        "Preserves fail-closed validation",
        "Triggered when schema version bumps",
        "packages/ccba-harness/src/ccba_harness/backpressure.py#L10-L12",
    ]
    bad_vals = list(valid_vals)
    bad_vals[field_idx] = val
    assert validate_tradeoff_card(_make_card_body(*bad_vals))

    if use_fenced:
        fenced_body = "\n".join(f"+line_{i} = {i}" for i in range(span))
        hunk = f"```diff\n{fenced_body}\n```"
    else:
        end_line = start_line + span - 1
        hunk = f"packages/pkg/mod.py#L{start_line}-L{end_line}"

    errors = validate_tradeoff_card(
        _make_card_body(valid_vals[0], valid_vals[1], hunk),
        max_hunk_lines=max_lines,
    )
    if span <= max_lines:
        assert errors == []
    else:
        assert errors
