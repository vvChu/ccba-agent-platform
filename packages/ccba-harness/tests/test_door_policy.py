"""Unit tests for ccba_harness.door_policy (Issue #519 — Slice 1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from ccba_harness.door_policy import (
    ONE_WAY_DOOR_MANIFEST,
    OneWayDoorCategory,
    RecentMergeRecord,
    classify_pr_door,
    compute_cumulative_streak,
    extract_canonical_module,
    is_sampled_for_audit,
    load_recent_merges_from_git,
    match_one_way_categories,
)


def test_manifest_has_all_seven_categories() -> None:
    """Verifies that all 7 required One-Way Door categories are declaratively configured."""
    assert len(OneWayDoorCategory) == 7
    for cat in OneWayDoorCategory:
        assert cat in ONE_WAY_DOOR_MANIFEST
        assert len(ONE_WAY_DOOR_MANIFEST[cat]) > 0


@pytest.mark.parametrize(
    ("file_path", "expected_category"),
    [
        ("docs/schemas/okf_schema.json", OneWayDoorCategory.SCHEMA_MIGRATION),
        ("packages/ccba-maskara/src/ccba_maskara/scrubber.py", OneWayDoorCategory.AUTHZ_SECURITY),
        ("scripts/sync_spoke.py", OneWayDoorCategory.CROSS_SPOKE_CONTRACT),
        ("packages/ccba-harness/src/ccba_harness/__init__.py", OneWayDoorCategory.PUBLIC_API_SEAM),
        ("packages/ccba-ai/src/ccba_ai/pricing_table.py", OneWayDoorCategory.PII_FINANCE_QUOTA),
        ("pyproject.toml", OneWayDoorCategory.DEPENDENCY_LICENSE),
        ("AGENTS.md", OneWayDoorCategory.HUB_CONSTITUTION),
        ("docs/adr/0067-door-policy.md", OneWayDoorCategory.HUB_CONSTITUTION),
    ],
)
def test_match_each_one_way_category(file_path: str, expected_category: OneWayDoorCategory) -> None:
    """Verifies that each of the 7 One-Way Door categories matches its target file patterns."""
    matched = match_one_way_categories([file_path])
    assert expected_category in matched


def test_two_way_door_pure_documentation() -> None:
    """Verifies that pure documentation changes outside constitutional paths classify as TWO_WAY_DOOR."""
    res = classify_pr_door(["README.md", ".md/knowledge/reports/walkthrough.md"], logic_loc=0)
    assert res.door_type == "TWO_WAY_DOOR"
    assert res.matched_categories == []
    assert res.sampled_for_audit is False


def test_paved_road_isolated_code_change() -> None:
    """Verifies that isolated code changes <= 200 LOC outside the 7 categories classify as PAVED_ROAD."""
    res = classify_pr_door(
        ["packages/ccba-harness/src/ccba_harness/blast_radius.py"],
        logic_loc=85,
        pr_number=101,
    )
    assert res.door_type == "PAVED_ROAD"
    assert res.matched_categories == []
    assert res.cumulative_streak == 1
    assert res.escalated_by_streak is False
    assert res.exceeded_loc_budget is False
    assert res.touched_modules == ["packages/ccba-harness"]


def test_loc_budget_exceeded_escalates_to_one_way_door() -> None:
    """Verifies that exceeding max_paved_loc (200 LOC) escalates a Paved Road PR to ONE_WAY_DOOR."""
    res = classify_pr_door(
        ["packages/ccba-harness/src/ccba_harness/blast_radius.py"],
        logic_loc=205,
    )
    assert res.door_type == "ONE_WAY_DOOR"
    assert res.exceeded_loc_budget is True


def test_cumulative_escalation_k_ge_3_triggers_one_way_door() -> None:
    """Verifies that 2 prior unapproved Paved Road merges + current PR (K=3) escalates to ONE_WAY_DOOR."""
    history = [
        RecentMergeRecord(
            pr_number=510,
            merged_hours_ago=12.0,
            touched_modules=["packages/ccba-harness"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
        RecentMergeRecord(
            pr_number=509,
            merged_hours_ago=36.0,
            touched_modules=["packages/ccba-harness"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
    ]
    res = classify_pr_door(
        ["packages/ccba-harness/src/ccba_harness/verifier.py"],
        logic_loc=40,
        recent_merges=history,
    )
    assert res.cumulative_streak == 3
    assert res.escalated_by_streak is True
    assert res.door_type == "ONE_WAY_DOOR"


def test_cumulative_streak_resets_after_taste_holder_approval() -> None:
    """Verifies that a Taste-Holder approved merge resets the cumulative streak for that module."""
    history = [
        RecentMergeRecord(
            pr_number=511,
            merged_hours_ago=5.0,
            touched_modules=["packages/ccba-harness"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
        RecentMergeRecord(
            pr_number=510,
            merged_hours_ago=10.0,
            touched_modules=["packages/ccba-harness"],
            door_type="ONE_WAY_DOOR",
            taste_holder_approved=True,
        ),
        RecentMergeRecord(
            pr_number=509,
            merged_hours_ago=20.0,
            touched_modules=["packages/ccba-harness"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
    ]
    streak = compute_cumulative_streak(["packages/ccba-harness"], history, window_hours=72.0)
    assert streak == 2


def test_deterministic_10_percent_sample_audit_idempotency() -> None:
    """Verifies that deterministic SHA-256 sampling is idempotent and averages ~10% over 1000 PRs."""
    repo = "vvChu/ccba-agent-platform"
    first_run = [is_sampled_for_audit(repo, pr) for pr in range(1, 1001)]
    second_run = [is_sampled_for_audit(repo, pr) for pr in range(1, 1001)]
    assert first_run == second_run
    sampled_count = sum(1 for x in first_run if x)
    assert 70 <= sampled_count <= 130
    assert is_sampled_for_audit(repo, 0) is False


def test_extract_canonical_module_and_git_fallback(tmp_path: Path) -> None:
    """Verifies canonical module extraction and graceful fallback on non-git directories."""
    assert (
        extract_canonical_module("packages/ccba-harness/src/ccba_harness/peer.py")
        == "packages/ccba-harness"
    )
    assert extract_canonical_module("scripts/governance/compile_catalog.py") == "scripts/governance"
    assert (
        extract_canonical_module(".agents/skills/ccba-new-feature/SKILL.md")
        == ".agents/skills/ccba-new-feature"
    )
    assert extract_canonical_module("README.md") == "root"
    assert load_recent_merges_from_git(tmp_path) == []


def test_v27_deployer_posture_and_litellm_patterns_with_test_exclusion() -> None:
    """Verifies litellm_config and deployer/posture manifest matches while excluding test paths."""
    assert OneWayDoorCategory.CROSS_SPOKE_CONTRACT in match_one_way_categories(
        ["services/ai-gateway/litellm_config.yaml"]
    )
    assert OneWayDoorCategory.AUTHZ_SECURITY in match_one_way_categories(
        [
            "tools/deployment/sp_tenant_posture_deployer.py",
            "scripts/deploy_gateway.sh",
            "scripts/posture_audit.py",
        ]
    )
    assert (
        match_one_way_categories(
            [
                "tests/test_tenant_posture.py",
                "scripts/tests/test_deployer.py",
                "tools/deployment/tests/test_posture.py",
            ]
        )
        == []
    )


def test_resolve_repo_visibility_fail_closed(tmp_path: Path) -> None:
    """Verifies repo_visibility resolution: missing->public, private->private, bad->private+warn."""
    from ccba_harness.door_policy import resolve_repo_visibility

    assert resolve_repo_visibility(tmp_path) == ("public", None)

    md_dir = tmp_path / ".md"
    md_dir.mkdir()
    ctx = md_dir / "workspace_context.yaml"
    ctx.write_text("project:\n  name: demo\n", encoding="utf-8")
    assert resolve_repo_visibility(tmp_path) == ("public", None)

    ctx.write_text("repo_visibility: private\n", encoding="utf-8")
    assert resolve_repo_visibility(tmp_path) == ("private", None)

    ctx.write_text("repo_visibility: internal_only\n", encoding="utf-8")
    vis, warn = resolve_repo_visibility(tmp_path)
    assert vis == "private" and warn is not None and "Unknown repo_visibility" in warn

    ctx.write_text("::: [broken yaml", encoding="utf-8")
    vis_bad, warn_bad = resolve_repo_visibility(tmp_path)
    assert vis_bad == "private" and warn_bad is not None and "Invalid" in warn_bad


def test_evaluate_post_impl_review_policy_hybrid_gate() -> None:
    """Verifies Hybrid Post-Impl review triggers across door types, visibility, and wave modes."""
    from ccba_harness.door_policy import DoorClassificationResult, evaluate_post_impl_review_policy

    two_way = DoorClassificationResult(door_type="TWO_WAY_DOOR")
    paved = DoorClassificationResult(door_type="PAVED_ROAD")
    one_way_authz = DoorClassificationResult(
        door_type="ONE_WAY_DOOR",
        matched_categories=[OneWayDoorCategory.AUTHZ_SECURITY],
    )
    assert evaluate_post_impl_review_policy(
        two_way, repo_visibility="private", wave_mode="pre-live", logic_loc=500
    ) == (False, None)
    assert evaluate_post_impl_review_policy(
        one_way_authz, repo_visibility="private", wave_mode="mid-wave", logic_loc=350
    ) == (False, None)
    assert evaluate_post_impl_review_policy(
        paved, repo_visibility="private", wave_mode="standalone", logic_loc=50
    ) == (False, None)
    assert evaluate_post_impl_review_policy(
        paved, repo_visibility="private", wave_mode="pre-live", logic_loc=50
    ) == (True, "code_review")
    assert evaluate_post_impl_review_policy(
        one_way_authz, repo_visibility="private", wave_mode="standalone", logic_loc=80
    ) == (True, "code_review")
    assert evaluate_post_impl_review_policy(
        one_way_authz, repo_visibility="private", wave_mode="pre-live", logic_loc=250
    ) == (True, "peer-co-review")


def _write_pe_pair(
    pe_dir: Path,
    stem: str,
    req_id: str,
    *,
    profile: str | None = "code_review",
    request_type: str = "review",
    verdict: str = "APPROVE",
    blocking: bool = False,
    session_id: str | None = "sess-valid-1",
    prompt_ts: str = "2026-12-03T12:00:00+00:00",
    verdict_ts: str | None = "2026-12-03T12:05:00+00:00",
    co_review: bool = False,
    resume_session_id: str | None = None,
) -> None:
    """Helper writing paired prompt + verdict markdown fixtures in peer_exchange dir."""
    prof_line = f"profile: {profile}\n" if profile else ""
    resume_line = f"resume_session_id: {resume_session_id}\n" if resume_session_id else ""
    (pe_dir / f"prompt_grok_{stem}.md").write_text(
        f"---\nrequest_id: {req_id}\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: {request_type}\n{prof_line}{resume_line}subject: Test {stem}\n"
        f"timestamp: '{prompt_ts}'\noutput_path: .md/peer_exchange/grok_{stem}.md\n---\nBody\n",
        encoding="utf-8",
    )
    ts_line = f"timestamp: '{verdict_ts}'\n" if verdict_ts else ""
    cond_block = (
        "conditions:\n  - id: C1\n    description: Fix bug\n    blocking: true\n"
        if blocking
        else "conditions: []\n"
    )
    if co_review:
        tel_block = (
            "telemetry:\n  total_tokens: 100\n  profile_breakdown:\n"
            "    code_review:\n      model: grok-4.7\n      total_tokens: 50\n"
            "    arch_audit:\n      model: claude-opus-5-5-high\n      total_tokens: 50\n"
        )
    else:
        sid_val = session_id if session_id is not None else ""
        tel_block = (
            f"telemetry:\n  session_id: '{sid_val}'\n  primary_model: grok-4.7\n"
            "  input_tokens: 10\n  output_tokens: 10\n  total_tokens: 20\n"
        )
    (pe_dir / f"grok_{stem}.md").write_text(
        f"---\nrequest_id: {req_id}\nverdict: {verdict}\nrisk_score: 2\n"
        f"{cond_block}{ts_line}summary: Ok\n{tel_block}---\nReview\n",
        encoding="utf-8",
    )


def test_verify_post_impl_review_evidence_six_invariants(tmp_path: Path) -> None:
    """Verifies all 6 fail-closed invariants including audit_plan rejection and co-review acceptance."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    pe_dir = tmp_path / ".md" / "peer_exchange"
    assert verify_post_impl_review_evidence(pe_dir)["valid"] is False

    pe_dir.mkdir(parents=True)
    # 1. Rejects audit_plan, REJECT verdict, blocking condition, empty session_id, and stale timestamp
    _write_pe_pair(pe_dir, "plan", "req-plan", profile="audit_plan", request_type="plan")
    _write_pe_pair(pe_dir, "rej", "req-rej", verdict="REJECT")
    _write_pe_pair(pe_dir, "blk", "req-blk", blocking=True)
    _write_pe_pair(pe_dir, "nosid", "req-nosid", session_id="none")
    _write_pe_pair(
        pe_dir,
        "old",
        "req-old",
        prompt_ts="2026-12-03T10:00:00+00:00",
        verdict_ts=None,
    )
    import datetime

    since_epoch = datetime.datetime(2026, 12, 3, 11, 0, tzinfo=datetime.timezone.utc).timestamp()
    res_fail = verify_post_impl_review_evidence(pe_dir, since_epoch=since_epoch)
    assert res_fail["valid"] is False

    # 2. Accepts valid code_review using prompt fallback timestamp when verdict timestamp is None
    _write_pe_pair(
        pe_dir,
        "ok",
        "req-ok",
        profile="code_review",
        prompt_ts="2026-12-03T12:00:00+00:00",
        verdict_ts=None,
        session_id="sess-cr-99",
    )
    res_ok = verify_post_impl_review_evidence(pe_dir, since_epoch=since_epoch)
    assert res_ok["valid"] is True
    assert res_ok["matched_file"] == "grok_ok.md"
    assert res_ok["session_id"] == "sess-cr-99"

    # 3. Accepts valid CombinedTelemetry peer-co-review even when prompt profile is omitted
    pe_co = tmp_path / "co_pe"
    pe_co.mkdir()
    _write_pe_pair(
        pe_co,
        "corev",
        "req-corev",
        profile=None,
        request_type="review",
        prompt_ts="2026-12-03T13:00:00+00:00",
        co_review=True,
    )
    res_co = verify_post_impl_review_evidence(pe_co, since_epoch=since_epoch)
    assert res_co["valid"] is True
    assert res_co["session_id"] == "co-review:code_review+arch_audit"

    # 4. Rejects CombinedTelemetry paired with audit_plan (plan or review request_type)
    for idx, req_t in enumerate(("plan", "review"), start=1):
        pe_bad_co = tmp_path / f"bad_co_{idx}"
        pe_bad_co.mkdir()
        _write_pe_pair(
            pe_bad_co,
            f"badco{idx}",
            f"req-badco-{idx}",
            profile="audit_plan",
            request_type=req_t,
            prompt_ts="2026-12-03T13:00:00+00:00",
            co_review=True,
        )
        assert (
            verify_post_impl_review_evidence(pe_bad_co, since_epoch=since_epoch)["valid"] is False
        )

    # 5. Rejects forked non-fresh resume_session_id while accepting explicit resume_session_id='new'
    pe_res = tmp_path / "resume_pe"
    pe_res.mkdir()
    _write_pe_pair(
        pe_res,
        "forked",
        "req-forked",
        profile="code_review",
        prompt_ts="2026-12-03T13:00:00+00:00",
        session_id="sess-forked-1",
        resume_session_id="45e346b1-plan-sess",
    )
    assert verify_post_impl_review_evidence(pe_res, since_epoch=since_epoch)["valid"] is False

    _write_pe_pair(
        pe_res,
        "fresh",
        "req-fresh",
        profile="code_review",
        prompt_ts="2026-12-03T13:05:00+00:00",
        session_id="sess-fresh-1",
        resume_session_id="new",
    )
    res_fresh = verify_post_impl_review_evidence(pe_res, since_epoch=since_epoch)
    assert res_fresh["valid"] is True
    assert res_fresh["session_id"] == "sess-fresh-1"


def test_verify_post_impl_rejects_undated_pair_fail_closed(tmp_path: Path) -> None:
    """Undated prompt + undated verdict must fail closed instead of inheriting synthetic now()."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    (pe_dir / "prompt_grok_undated.md").write_text(
        "---\nrequest_id: req-undated\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: Undated\noutput_path: .md/peer_exchange/grok_undated.md\n---\nBody\n",
        encoding="utf-8",
    )
    (pe_dir / "grok_undated.md").write_text(
        "---\nrequest_id: req-undated\nverdict: APPROVE\nrisk_score: 1\nconditions: []\n"
        "summary: Old undated\ntelemetry:\n  session_id: sess-undated\n"
        "  primary_model: grok-4.7\n  input_tokens: 10\n  output_tokens: 10\n  total_tokens: 20\n"
        "---\nReview\n",
        encoding="utf-8",
    )
    assert verify_post_impl_review_evidence(pe_dir, since_epoch=None)["valid"] is False
    assert verify_post_impl_review_evidence(pe_dir, since_epoch=1.0)["valid"] is False


def test_verify_post_impl_rejects_naive_and_future_timestamps(tmp_path: Path) -> None:
    """Reject naive ISO timestamps and future clock skew > +300s; accept valid aware offset."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    for idx, (ts, expected) in enumerate(
        (
            ("2026-12-03T12:00:00", False),
            ("2099-01-01T00:00:00+00:00", False),
            ("2026-12-03T12:00:00+00:00", True),
        )
    ):
        pe_dir = tmp_path / f"case_{idx}" / ".md" / "peer_exchange"
        pe_dir.mkdir(parents=True)
        (pe_dir / "prompt_grok_ts.md").write_text(
            "---\nrequest_id: req-ts\nfrom_agent: antigravity\nto_agent: grok\n"
            "request_type: review\nprofile: code_review\nresume_session_id: new\n"
            f"subject: TS\ntimestamp: '{ts}'\noutput_path: .md/peer_exchange/grok_ts.md\n---\nBody\n",
            encoding="utf-8",
        )
        (pe_dir / "grok_ts.md").write_text(
            "---\nrequest_id: req-ts\nverdict: APPROVE\nrisk_score: 1\nconditions: []\n"
            f"summary: ok\ntimestamp: '{ts}'\ntelemetry:\n  session_id: sess-{idx}\n"
            "  primary_model: grok-4.7\n  input_tokens: 10\n  output_tokens: 10\n  total_tokens: 20\n"
            "---\nReview\n",
            encoding="utf-8",
        )
        assert verify_post_impl_review_evidence(pe_dir, since_epoch=1.0)["valid"] is expected
