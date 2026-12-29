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


def test_verify_post_impl_accepts_forked_signoff_chain_from_code_review(tmp_path: Path) -> None:
    """Accept valid 3-pass code_review -> signoff_diff chains, verify/review aliases, and REJECT roots."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    since_epoch = 1796299200.0  # 2026-12-03T12:00:00+00:00
    pe1 = tmp_path / "chain3"
    pe1.mkdir()
    _write_pe_pair(
        pe1,
        "r1",
        "req-r1",
        profile="code_review",
        request_type="review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-1",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:05:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe1,
        "r2",
        "req-r2",
        profile="signoff_diff",
        request_type="review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-2",
        prompt_ts="2026-12-03T12:06:00+00:00",
        verdict_ts="2026-12-03T12:10:00+00:00",
        resume_session_id="sess-1",
    )
    _write_pe_pair(
        pe1,
        "r3",
        "req-r3",
        profile="signoff_diff",
        request_type="review",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-3",
        prompt_ts="2026-12-03T12:11:00+00:00",
        verdict_ts="2026-12-03T12:15:00+00:00",
        resume_session_id="sess-2",
    )
    res1 = verify_post_impl_review_evidence(pe1, since_epoch=since_epoch)
    assert res1["valid"] is True
    assert res1["session_id"] == "sess-3"
    assert res1["matched_file"] == "grok_r3.md"

    # Blank profile with request_type='verify' (from _REQUEST_TYPE_ALIASES['signoff_diff']) + REJECT root
    for idx, req_t in enumerate(("verify", "review"), start=1):
        pe2 = tmp_path / f"alias_{idx}"
        pe2.mkdir()
        _write_pe_pair(
            pe2,
            "root",
            f"req-root-{idx}",
            profile="arch_audit",
            request_type="review",
            verdict="REJECT",
            blocking=True,
            session_id=f"sess-root-{idx}",
            prompt_ts="2026-12-03T12:01:00+00:00",
            verdict_ts="2026-12-03T12:05:00+00:00",
            resume_session_id="new",
        )
        _write_pe_pair(
            pe2,
            "leaf",
            f"req-leaf-{idx}",
            profile=None,
            request_type=req_t,
            verdict="FINAL_ACCEPT",
            blocking=False,
            session_id=f"sess-leaf-{idx}",
            prompt_ts="2026-12-03T12:06:00+00:00",
            verdict_ts="2026-12-03T12:10:00+00:00",
            resume_session_id=f"sess-root-{idx}",
        )
        res2 = verify_post_impl_review_evidence(pe2, since_epoch=since_epoch)
        assert res2["valid"] is True
        assert res2["session_id"] == f"sess-leaf-{idx}"


def test_verify_post_impl_rejects_plan_anchored_signoff_chains(tmp_path: Path) -> None:
    """Reject signoff_diff chains rooted in audit_plan, legacy plan verdicts, or audit_plan hops."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    since_epoch = 1796299200.0
    # (a) audit_plan -> signoff_diff
    pe_a = tmp_path / "plan_root"
    pe_a.mkdir()
    _write_pe_pair(
        pe_a,
        "p1",
        "req-pa-1",
        profile="audit_plan",
        request_type="plan",
        verdict="REVISE_PLAN",
        blocking=True,
        session_id="sess-pa-1",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:05:00+00:00",
        resume_session_id=None,
    )
    _write_pe_pair(
        pe_a,
        "p2",
        "req-pa-2",
        profile="signoff_diff",
        request_type="review",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-pa-2",
        prompt_ts="2026-12-03T12:06:00+00:00",
        verdict_ts="2026-12-03T12:10:00+00:00",
        resume_session_id="sess-pa-1",
    )
    assert verify_post_impl_review_evidence(pe_a, since_epoch=since_epoch)["valid"] is False

    # (b) legacy blank-profile Plan (request_type='review', REVISE_PLAN / APPROVE_PLAN) -> signoff_diff
    for idx, plan_verdict in enumerate(("REVISE_PLAN", "APPROVE_PLAN"), start=1):
        pe_b = tmp_path / f"legacy_plan_{idx}"
        pe_b.mkdir()
        _write_pe_pair(
            pe_b,
            "lp1",
            f"req-lp1-{idx}",
            profile=None,
            request_type="review",
            verdict=plan_verdict,
            blocking=(plan_verdict == "REVISE_PLAN"),
            session_id=f"sess-lp1-{idx}",
            prompt_ts="2026-12-03T12:01:00+00:00",
            verdict_ts="2026-12-03T12:05:00+00:00",
            resume_session_id="new",
        )
        _write_pe_pair(
            pe_b,
            "lp2",
            f"req-lp2-{idx}",
            profile="signoff_diff",
            request_type="verify",
            verdict="APPROVE",
            blocking=False,
            session_id=f"sess-lp2-{idx}",
            prompt_ts="2026-12-03T12:06:00+00:00",
            verdict_ts="2026-12-03T12:10:00+00:00",
            resume_session_id=f"sess-lp1-{idx}",
        )
        assert verify_post_impl_review_evidence(pe_b, since_epoch=since_epoch)["valid"] is False

    # (c) code_review root -> audit_plan (with request_type='review') forked leaf
    pe_c = tmp_path / "audit_plan_leaf"
    pe_c.mkdir()
    _write_pe_pair(
        pe_c,
        "cr",
        "req-cr",
        profile="code_review",
        request_type="review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-cr-root",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:05:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_c,
        "ap",
        "req-ap",
        profile="audit_plan",
        request_type="review",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-ap-leaf",
        prompt_ts="2026-12-03T12:06:00+00:00",
        verdict_ts="2026-12-03T12:10:00+00:00",
        resume_session_id="sess-cr-root",
    )
    assert verify_post_impl_review_evidence(pe_c, since_epoch=since_epoch)["valid"] is False


def test_verify_post_impl_rejects_lineage_stale_root_cycle_ambiguous_and_combined(
    tmp_path: Path,
) -> None:
    """Reject stale roots, non-monotonic timestamps, cycles, missing/ambiguous sids, CombinedTelemetry, and depth > 5."""
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    since_epoch = 1796299200.0  # 2026-12-03T12:00:00+00:00

    # (a) Stale root (< since_epoch) forked into fresh signoff_diff (>= since_epoch)
    pe_stale = tmp_path / "stale_root"
    pe_stale.mkdir()
    _write_pe_pair(
        pe_stale,
        "old",
        "req-old",
        profile="code_review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-old",
        prompt_ts="2026-12-03T11:00:00+00:00",
        verdict_ts="2026-12-03T11:50:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_stale,
        "new",
        "req-new",
        profile="signoff_diff",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-new",
        prompt_ts="2026-12-03T12:05:00+00:00",
        verdict_ts="2026-12-03T12:10:00+00:00",
        resume_session_id="sess-old",
    )
    assert verify_post_impl_review_evidence(pe_stale, since_epoch=since_epoch)["valid"] is False

    # (b) Non-monotonic parent_ts > child_ts + 300s
    pe_mono = tmp_path / "non_monotonic"
    pe_mono.mkdir()
    _write_pe_pair(
        pe_mono,
        "parent",
        "req-pm",
        profile="code_review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-pm",
        prompt_ts="2026-12-03T12:20:00+00:00",
        verdict_ts="2026-12-03T12:30:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_mono,
        "child",
        "req-cm",
        profile="signoff_diff",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-cm",
        prompt_ts="2026-12-03T12:05:00+00:00",
        verdict_ts="2026-12-03T12:10:00+00:00",
        resume_session_id="sess-pm",
    )
    assert verify_post_impl_review_evidence(pe_mono, since_epoch=since_epoch)["valid"] is False

    # (c) Cycle sess-a -> sess-b -> sess-a
    pe_cyc = tmp_path / "cycle"
    pe_cyc.mkdir()
    _write_pe_pair(
        pe_cyc,
        "a",
        "req-ca",
        profile="signoff_diff",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-a",
        prompt_ts="2026-12-03T12:05:00+00:00",
        verdict_ts="2026-12-03T12:06:00+00:00",
        resume_session_id="sess-b",
    )
    _write_pe_pair(
        pe_cyc,
        "b",
        "req-cb",
        profile="signoff_diff",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-b",
        prompt_ts="2026-12-03T12:07:00+00:00",
        verdict_ts="2026-12-03T12:08:00+00:00",
        resume_session_id="sess-a",
    )
    assert verify_post_impl_review_evidence(pe_cyc, since_epoch=since_epoch)["valid"] is False

    # (d) Duplicate/ambiguous session_id across 2 verdict files (fail-closed)
    pe_dup = tmp_path / "ambiguous_sid"
    pe_dup.mkdir()
    _write_pe_pair(
        pe_dup,
        "aaa_plan",
        "req-dup-plan",
        profile="audit_plan",
        request_type="plan",
        verdict="REVISE_PLAN",
        blocking=True,
        session_id="sess-dup",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:02:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_dup,
        "zzz_cr",
        "req-dup-cr",
        profile="code_review",
        request_type="review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-dup",
        prompt_ts="2026-12-03T12:03:00+00:00",
        verdict_ts="2026-12-03T12:04:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_dup,
        "leaf",
        "req-dup-leaf",
        profile="signoff_diff",
        request_type="review",
        verdict="APPROVE",
        blocking=False,
        session_id="sess-leaf",
        prompt_ts="2026-12-03T12:05:00+00:00",
        verdict_ts="2026-12-03T12:06:00+00:00",
        resume_session_id="sess-dup",
    )
    assert verify_post_impl_review_evidence(pe_dup, since_epoch=since_epoch)["valid"] is False

    # (e) CombinedTelemetry on a forked node (resume_session_id != 'new')
    pe_comb = tmp_path / "forked_combined"
    pe_comb.mkdir()
    _write_pe_pair(
        pe_comb,
        "root",
        "req-comb-root",
        profile="code_review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-comb-root",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:02:00+00:00",
        resume_session_id="new",
    )
    _write_pe_pair(
        pe_comb,
        "leaf",
        "req-comb-leaf",
        profile="signoff_diff",
        verdict="APPROVE",
        blocking=False,
        co_review=True,
        prompt_ts="2026-12-03T12:03:00+00:00",
        verdict_ts="2026-12-03T12:04:00+00:00",
        resume_session_id="sess-comb-root",
    )
    assert verify_post_impl_review_evidence(pe_comb, since_epoch=since_epoch)["valid"] is False

    # (f) Chain exceeding _MAX_LINEAGE_DEPTH = 5 (root + 6 forked hops)
    pe_deep = tmp_path / "too_deep"
    pe_deep.mkdir()
    _write_pe_pair(
        pe_deep,
        "n0",
        "req-n0",
        profile="code_review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-n0",
        prompt_ts="2026-12-03T12:01:00+00:00",
        verdict_ts="2026-12-03T12:02:00+00:00",
        resume_session_id="new",
    )
    for hop in range(1, 7):
        _write_pe_pair(
            pe_deep,
            f"n{hop}",
            f"req-n{hop}",
            profile="signoff_diff",
            verdict="APPROVE" if hop == 6 else "APPROVE_WITH_CONDITIONS",
            blocking=(hop < 6),
            session_id=f"sess-n{hop}",
            prompt_ts=f"2026-12-03T12:0{hop + 2}:00+00:00",
            verdict_ts=f"2026-12-03T12:0{hop + 2}:30+00:00",
            resume_session_id=f"sess-n{hop - 1}",
        )
    assert verify_post_impl_review_evidence(pe_deep, since_epoch=since_epoch)["valid"] is False


def _git(repo: Path, *args: str) -> str:
    """Run git command inside a test temp repo."""
    import subprocess

    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return proc.stdout.strip()


def _init_git_repo(repo: Path) -> None:
    """Initialize a minimal git repo with a clean initial commit."""
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "b.py").write_text("y = 1\n", encoding="utf-8")
    _git(repo, "add", "a.py", "b.py")
    _git(repo, "commit", "-m", "init")


def test_door_evidence_stale_dirty_and_committed_bypass_blocked(tmp_path: Path) -> None:
    """Dirty working-tree edit and post-review commit both reject stale verdicts."""
    import time

    from ccba_harness._door_evidence import resolve_changed_files_freshness
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    _init_git_repo(tmp_path)
    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    # Old legacy verdict stamped after init commit but before dirty edit
    _write_pe_pair(
        pe_dir,
        "old",
        "req-old",
        profile="code_review",
        verdict="APPROVE",
        session_id="sess-old",
        prompt_ts="2020-01-01T00:00:00+00:00",
        verdict_ts="2020-01-01T00:01:00+00:00",
        resume_session_id="new",
    )
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    time.sleep(0.02)
    since_ep, hashes, dirty_m, clean_ep, err = resolve_changed_files_freshness(
        tmp_path, ["a.py"], since_ref="HEAD"
    )
    assert err is None and "a.py" in dirty_m
    res = verify_post_impl_review_evidence(
        pe_dir,
        since_epoch=since_ep,
        target_files_sha256=hashes,
        dirty_mtimes=dirty_m,
        clean_commit_epochs=clean_ep,
    )
    assert res["valid"] is False

    # Post-review commit on b.py even when --since-ref points to older HEAD~1
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-m", "c2")
    _git(tmp_path, "commit", "--allow-empty", "-m", "c3")
    since_ep2, hashes2, dirty_m2, clean_ep2, _ = resolve_changed_files_freshness(
        tmp_path, ["a.py"], since_ref="HEAD~2"
    )
    assert "a.py" in clean_ep2
    res2 = verify_post_impl_review_evidence(
        pe_dir,
        since_epoch=since_ep2,
        target_files_sha256=hashes2,
        dirty_mtimes=dirty_m2,
        clean_commit_epochs=clean_ep2,
    )
    assert res2["valid"] is False


def test_door_evidence_sha_snapshot_toctou_and_clock_shift(tmp_path: Path) -> None:
    """Matching SHA passes across commit; empty `{}` TOCTOU intersection blocks dirty edits."""
    import datetime

    from ccba_harness._door_evidence import (
        attach_post_review_sha256,
        capture_pre_review_sha256,
        resolve_changed_files_freshness,
    )
    from ccba_harness._peer_models import PeerPromptEnvelope, PeerVerdictBlock
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    _init_git_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    env = PeerPromptEnvelope(
        request_id="req-sha",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="code_review",
        subject="SHA test",
        output_path=".md/peer_exchange/grok_sha.md",
    )
    pre = capture_pre_review_sha256(tmp_path, "code_review", env)
    assert pre is not None and "a.py" in pre
    # Simulate mid-review edit -> pre != post -> intersection `{}` (NOT None!)
    (tmp_path / "a.py").write_text("x = 3\n", encoding="utf-8")
    verdict = PeerVerdictBlock(
        request_id="req-sha",
        verdict="APPROVE",
        timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )
    attach_post_review_sha256(
        verdict, tmp_path, tmp_path / "p.md", "", {"pre_reviewed_files_sha256": pre}
    )
    assert verdict.reviewed_files_sha256 == {}

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (pe_dir / "prompt_grok_sha.md").write_text(
        f"---\nrequest_id: req-sha\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nprofile: code_review\nsubject: S\ntimestamp: '{now_iso}'\n"
        f"output_path: .md/peer_exchange/grok_sha.md\n---\nS\n",
        encoding="utf-8",
    )
    (pe_dir / "grok_sha.md").write_text(
        f"---\nrequest_id: req-sha\nverdict: APPROVE\nrisk_score: 1\nconditions: []\n"
        f"timestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
        f"telemetry:\n  session_id: sess-toctou\n  primary_model: grok-4.7\n---\nOK\n",
        encoding="utf-8",
    )
    _, h, dm, ce, _ = resolve_changed_files_freshness(tmp_path, ["a.py"])
    assert (
        verify_post_impl_review_evidence(
            pe_dir, target_files_sha256=h, dirty_mtimes=dm, clean_commit_epochs=ce
        )["valid"]
        is False
    )

    # Now stamp real SHA and commit after review -> passes despite dirty_mtimes/commit clock!
    import yaml

    sha_a = h["a.py"]
    (pe_dir / "grok_sha.md").write_text(
        "---\n"
        + yaml.dump(
            {
                "request_id": "req-sha",
                "verdict": "APPROVE",
                "risk_score": 1,
                "conditions": [],
                "timestamp": "2020-01-01T00:00:00+00:00",
                "reviewed_files_sha256": {"a.py": sha_a},
                "telemetry": {"session_id": "sess-ok-sha", "primary_model": "grok-4.7"},
            },
            sort_keys=False,
        )
        + "---\nOK\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-m", "commit-after-review")
    _, h2, dm2, ce2, _ = resolve_changed_files_freshness(tmp_path, ["a.py"])
    ok = verify_post_impl_review_evidence(
        pe_dir, target_files_sha256=h2, dirty_mtimes=dm2, clean_commit_epochs=ce2
    )
    assert ok["valid"] is True and ok["session_id"] == "sess-ok-sha"


def test_door_evidence_porcelain_rename_copy_delete_and_consensus(tmp_path: Path) -> None:
    """Porcelain -z handles R/C/D tokens; deleted files stamp __DELETED__; consensus keeps `{}`."""
    import datetime

    from ccba_harness._door_evidence import (
        DELETED_FILE_SENTINEL,
        _parse_porcelain_z,
        resolve_changed_files_freshness,
        snapshot_reviewed_files_sha256,
    )
    from ccba_harness._peer_co_review import render_consensus_report_markdown, synthesize_verdicts
    from ccba_harness._peer_models import PeerVerdictBlock, parse_verdict_from_md
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    _init_git_repo(tmp_path)
    (tmp_path / "a.py").unlink()
    (tmp_path / "b.py").unlink()
    (tmp_path / "c.py").write_text("z = 1\n", encoding="utf-8")
    raw_z = "R  new_a.py\x00a.py\x00C  copy_b.py\x00c.py\x00 D b.py\x00"
    dirty, deleted = _parse_porcelain_z(tmp_path, raw_z)
    assert {"new_a.py", "a.py", "copy_b.py", "b.py"}.issubset(dirty)
    assert "a.py" in deleted and "b.py" in deleted and "c.py" not in deleted

    # Real git mv + snapshot -> __DELETED__ allows passing door-triage on old deleted path
    _git(tmp_path, "checkout", "--", "a.py", "b.py")
    (tmp_path / "c.py").unlink()
    _git(tmp_path, "mv", "a.py", "a_renamed.py")
    snap = snapshot_reviewed_files_sha256(tmp_path)
    assert snap is not None and snap.get("a.py") == DELETED_FILE_SENTINEL
    assert "a_renamed.py" in snap and snap["a_renamed.py"] != DELETED_FILE_SENTINEL

    # Consensus intersection preserves `{}` and serializes it
    v1 = PeerVerdictBlock(
        request_id="req-c", verdict="APPROVE", reviewed_files_sha256={"x.py": "1"}
    )
    v2 = PeerVerdictBlock(
        request_id="req-c", verdict="APPROVE", reviewed_files_sha256={"x.py": "2"}
    )
    rep = synthesize_verdicts(
        "req-c", {"code_review": v1, "arch_audit": v2}, ["code_review", "arch_audit"]
    )
    assert rep.reviewed_files_sha256 == {}
    md = render_consensus_report_markdown(rep)
    parsed = parse_verdict_from_md(md)
    assert parsed is not None and parsed.reviewed_files_sha256 == {}

    # None from any worker propagates to None
    v3 = PeerVerdictBlock(request_id="req-c", verdict="APPROVE", reviewed_files_sha256=None)
    rep_none = synthesize_verdicts(
        "req-c", {"code_review": v1, "arch_audit": v3}, ["code_review", "arch_audit"]
    )
    assert rep_none.reviewed_files_sha256 is None

    # Leaf-only enforcement on signoff_diff lineage (parent code_review had older ts)
    pe_lin = tmp_path / ".md" / "peer_exchange"
    pe_lin.mkdir(parents=True)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    _write_pe_pair(
        pe_lin,
        "root_cr",
        "req-l0",
        profile="code_review",
        verdict="APPROVE_WITH_CONDITIONS",
        blocking=True,
        session_id="sess-l0",
        prompt_ts="2020-01-01T00:00:00+00:00",
        verdict_ts="2020-01-01T00:01:00+00:00",
        resume_session_id="new",
    )
    import yaml

    _, h_del, dm_del, ce_del, _ = resolve_changed_files_freshness(tmp_path, ["a.py"])
    (pe_lin / "prompt_leaf.md").write_text(
        f"---\nrequest_id: req-l1\nfrom_agent: antigravity\nto_agent: grok\nrequest_type: verify\n"
        f"profile: signoff_diff\nresume_session_id: sess-l0\nsubject: L1\ntimestamp: '{now_iso}'\n"
        f"output_path: .md/peer_exchange/grok_leaf.md\n---\nL1\n",
        encoding="utf-8",
    )
    (pe_lin / "grok_leaf.md").write_text(
        "---\n"
        + yaml.dump(
            {
                "request_id": "req-l1",
                "verdict": "APPROVE",
                "risk_score": 1,
                "conditions": [],
                "timestamp": now_iso,
                "reviewed_files_sha256": {"a.py": snap["a.py"]},
                "telemetry": {"session_id": "sess-l1", "primary_model": "grok-4.7"},
            },
            sort_keys=False,
        )
        + "---\nOK\n",
        encoding="utf-8",
    )
    res_lin = verify_post_impl_review_evidence(
        pe_lin, target_files_sha256=h_del, dirty_mtimes=dm_del, clean_commit_epochs=ce_del
    )
    assert res_lin["valid"] is True and res_lin["session_id"] == "sess-l1"


def test_door_evidence_untracked_dir_and_model_forged_sha_stripped(tmp_path: Path) -> None:
    """New files in new untracked dirs & ignored files fail closed; model-forged SHA is stripped."""
    from ccba_harness._door_evidence import (
        attach_post_review_sha256,
        resolve_changed_files_freshness,
        snapshot_reviewed_files_sha256,
    )
    from ccba_harness._peer_models import PeerVerdictBlock
    from ccba_harness.door_policy import _parse_aware_iso_epoch, verify_post_impl_review_evidence

    _init_git_repo(tmp_path)
    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    _write_pe_pair(
        pe_dir,
        "old",
        "req-old",
        profile="code_review",
        verdict="APPROVE",
        session_id="sess-old-newdir",
        prompt_ts="2020-01-01T00:00:00+00:00",
        verdict_ts="2020-01-01T00:01:00+00:00",
        resume_session_id="new",
    )

    # Brand-new untracked directory + file
    new_dir = tmp_path / "newdir"
    new_dir.mkdir()
    (new_dir / "foo.py").write_text("print('new')\n", encoding="utf-8")
    snap = snapshot_reviewed_files_sha256(tmp_path)
    assert snap is not None and "newdir/foo.py" in snap

    since_ep, hashes, dirty_m, clean_ep, err = resolve_changed_files_freshness(
        tmp_path, ["newdir/foo.py"]
    )
    assert err is None and "newdir/foo.py" in dirty_m and "newdir/foo.py" in hashes
    assert (
        verify_post_impl_review_evidence(
            pe_dir,
            since_epoch=since_ep,
            target_files_sha256=hashes,
            dirty_mtimes=dirty_m,
            clean_commit_epochs=clean_ep,
        )["valid"]
        is False
    )

    # Gitignored existing file also falls back to dirty_mtimes (never skipped)
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("secret = 1\n", encoding="utf-8")
    _, _, ig_dirty, _, _ = resolve_changed_files_freshness(tmp_path, ["ignored.py"])
    assert "ignored.py" in ig_dirty

    # Model-emitted reviewed_files_sha256 is stripped when pre_sha is None (COND-02)
    v = PeerVerdictBlock(
        request_id="req-x",
        verdict="APPROVE",
        reviewed_files_sha256={"newdir/foo.py": hashes["newdir/foo.py"]},
    )
    attach_post_review_sha256(
        v, tmp_path, tmp_path / "p.md", "", {"pre_reviewed_files_sha256": None}
    )
    assert v.reviewed_files_sha256 is None

    # Lowercase z normalized cleanly (COND-03)
    assert _parse_aware_iso_epoch("2026-12-12T01:00:00z") is not None


def test_door_evidence_fails_closed_when_git_status_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """git status timeout/error fails closed on freshness and door-triage CLI (COND-04)."""
    import json

    from ccba_harness._door_evidence import resolve_changed_files_freshness
    from ccba_harness.cli.commands.architecture import run_door_triage_cli

    _init_git_repo(tmp_path)
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    _write_pe_pair(
        pe_dir,
        "stale",
        "req-stale",
        profile="code_review",
        verdict="APPROVE",
        session_id="sess-stale-giterr",
        prompt_ts="2020-01-01T00:00:00+00:00",
        verdict_ts="2020-01-01T00:01:00+00:00",
        resume_session_id="new",
    )

    monkeypatch.setattr(
        "ccba_harness._door_evidence._run_git_ro",
        lambda _root, args: "true\n" if "rev-parse" in args else None,
    )
    _, hashes, dirty_m, clean_ep, err = resolve_changed_files_freshness(tmp_path, ["a.py"])
    assert err == "git status failed; cannot verify freshness"
    assert hashes == {} and dirty_m == {} and clean_ep == {}

    rc = run_door_triage_cli(
        [
            "a.py",
            "--root",
            str(tmp_path),
            "--repo-visibility",
            "private",
            "--wave-mode",
            "pre-live",
            "--require-post-impl-review",
            "--json",
        ]
    )
    out = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert out["error"]["code"] == "POST_IMPL_REVIEW_MISSING"
    assert out["post_impl_review_evidence"]["valid"] is False
    assert "git status failed" in out["post_impl_review_evidence"]["reason"]


def test_auth_security_token_boundary_and_exclusions() -> None:
    """AUTHZ_SECURITY matches delimiter-bounded auth/authn/oauth/oauth2 while excluding docs/tests."""
    positives = [
        "tools/auth/graph_auth.py",
        "tools/auth/roster_policy.py",
        "scripts/legal/drive_auth_helper.py",
        "scripts/check_graph_auth.py",
        "tools/scripts/connection/check-pnp-auth-capability.ps1",
        "oauth_client.py",
        "authn/middleware.py",
        "tools/oauth2/flow.py",
        "Tools/Auth/Graph_Auth.py",
    ]
    for path in positives:
        assert OneWayDoorCategory.AUTHZ_SECURITY in match_one_way_categories([path]), path

    negatives = [
        ".agents/skills/ccba-build-skill/references/skill_authoring_guide.md",
        "tools/governance/contract_authority.py",
        "scripts/governance/check_coauthors.py",
        "tests/test_graph_auth.py",
        "Tests/Test_Graph_Auth.py",
        "DOCS/AUTH.MD",
        "tools/auth/auth_test.py",
        "frontend/auth.spec.ts",
    ]
    for path in negatives:
        assert match_one_way_categories([path]) == [], path


def test_tools_subpackage_granularity_and_tests_streak_isolation() -> None:
    """tools/<subpkg> isolates domain modules and tests/ does not bleed cumulative streak."""
    assert extract_canonical_module("tools/auth/graph_auth.py") == "tools/auth"
    assert extract_canonical_module("tools/etl/pipeline.py") == "tools/etl"

    history = [
        RecentMergeRecord(
            pr_number=280,
            merged_hours_ago=2.0,
            touched_modules=["tests", "tools/etl"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
        RecentMergeRecord(
            pr_number=279,
            merged_hours_ago=4.0,
            touched_modules=["tests", "tools/etl"],
            door_type="PAVED_ROAD",
            taste_holder_approved=False,
        ),
    ]
    bridge_res = classify_pr_door(
        ["tools/bridge/worker.py", "tests/test_bridge.py"],
        logic_loc=40,
        recent_merges=history,
    )
    assert bridge_res.touched_modules == ["tests", "tools/bridge"]
    assert bridge_res.cumulative_streak == 1
    assert bridge_res.escalated_by_streak is False

    test_only = classify_pr_door(["tests/test_foo.py"], logic_loc=20, recent_merges=history)
    assert test_only.door_type == "PAVED_ROAD"
    assert test_only.cumulative_streak == 0


def test_git_base_ref_isolation_fail_closed_dangling_and_merge_commit(tmp_path: Path) -> None:
    """load_recent_merges_from_git isolates main from feature commits, fails closed, and handles --no-ff."""
    from ccba_harness._door_evidence import resolve_git_base_ref

    _init_git_repo(tmp_path)
    _git(tmp_path, "checkout", "-B", "main")
    (tmp_path / "tools" / "bridge").mkdir(parents=True)
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tools" / "bridge" / "worker.py").write_text("v = 1\n", encoding="utf-8")
    (tmp_path / "tests" / "test_worker.py").write_text("assert True\n", encoding="utf-8")
    _git(tmp_path, "add", "tools/bridge/worker.py", "tests/test_worker.py")
    _git(tmp_path, "commit", "-m", "feat(bridge): base worker")

    # --no-ff merge commit on main emits a single mainline record with merged files
    _git(tmp_path, "checkout", "-b", "feat/sub-merge")
    (tmp_path / "tools" / "bridge" / "helper.py").write_text("h = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "tools/bridge/helper.py")
    _git(tmp_path, "commit", "-m", "feat(bridge): helper")
    _git(tmp_path, "checkout", "main")
    _git(tmp_path, "merge", "--no-ff", "feat/sub-merge", "-m", "merge sub-merge")

    # Feature branch commits must NOT self-count toward main streak
    _git(tmp_path, "checkout", "-b", "feat/t01")
    for idx in range(3):
        (tmp_path / "tools" / "bridge" / "worker.py").write_text(
            f"v = {idx + 2}\n", encoding="utf-8"
        )
        _git(tmp_path, "add", "tools/bridge/worker.py")
        _git(tmp_path, "commit", "-m", f"wip: commit {idx + 1}")

    main_merges = load_recent_merges_from_git(tmp_path)
    assert len(main_merges) == 3
    assert "tools/bridge" in main_merges[0].touched_modules
    res = classify_pr_door(
        ["tools/bridge/worker.py", "tests/test_worker.py"],
        logic_loc=30,
        recent_merges=main_merges,
    )
    assert (
        res.cumulative_streak == 3
    )  # 2 mainline commits on main + current PR (feature commits ignored)

    # Explicit invalid / flag-like base_ref fails closed
    assert resolve_git_base_ref(tmp_path, base_ref="nonexistent-ref") is None
    assert resolve_git_base_ref(tmp_path, base_ref="--output=/tmp/evil") is None
    assert load_recent_merges_from_git(tmp_path, base_ref="--output=/tmp/evil") == []

    # Dangling origin/HEAD falls through to origin/main
    main_sha = _git(tmp_path, "rev-parse", "main")
    _git(tmp_path, "update-ref", "refs/remotes/origin/main", main_sha)
    _git(tmp_path, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/master")
    assert resolve_git_base_ref(tmp_path) == "origin/main"


def test_mainline_one_way_door_commit_resets_streak_without_subject_tag(tmp_path: Path) -> None:
    """A merged ONE_WAY_DOOR commit on main resets cumulative streak even without [taste-holder]."""
    _init_git_repo(tmp_path)
    _git(tmp_path, "checkout", "-B", "main")
    pkg_dir = tmp_path / "packages" / "ccba-harness" / "src" / "ccba_harness"
    pkg_dir.mkdir(parents=True)

    (pkg_dir / "verifier.py").write_text("v = 1\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: paved 1")

    (pkg_dir / "auth_guard.py").write_text("g = 1\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: add auth guard (#10)")

    (pkg_dir / "verifier.py").write_text("v = 2\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "feat: paved 2")

    merges = load_recent_merges_from_git(tmp_path)
    assert merges[0].door_type == "PAVED_ROAD"
    assert merges[1].door_type == "ONE_WAY_DOOR"
    assert merges[2].door_type == "PAVED_ROAD"

    res = classify_pr_door(
        ["packages/ccba-harness/src/ccba_harness/verifier.py"],
        logic_loc=30,
        recent_merges=merges,
    )
    assert res.cumulative_streak == 2
    assert res.escalated_by_streak is False


def test_no_tools_coverage_guard_blocks_omitted_prod_and_exempts_signoff(tmp_path: Path) -> None:
    """no_tools=True Post-Impl roots block omitted prod files, normalize backslashes, and exempt signoff_diff."""
    import datetime

    from ccba_harness._door_evidence import (
        attach_post_review_sha256,
        resolve_changed_files_freshness,
        snapshot_reviewed_files_sha256,
    )
    from ccba_harness._peer_models import PeerVerdictBlock, PeerVerdictTelemetry
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    _init_git_repo(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("a = 1\n", encoding="utf-8")
    (tmp_path / "src" / "b.py").write_text("b = 2\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("docs\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("assert True\n", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "logo.png").write_bytes(b"png")
    pre = snapshot_reviewed_files_sha256(tmp_path)
    assert pre is not None

    def _run_case(
        body: str,
        *,
        profile: str = "code_review",
        resume_sid: str = "new",
        target_files: str = "[]",
    ) -> PeerVerdictBlock:
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        pf = tmp_path / "p.md"
        content = (
            f"---\nrequest_id: req-nt\nfrom_agent: antigravity\nto_agent: grok\n"
            f"request_type: review\nprofile: {profile}\nresume_session_id: {resume_sid}\n"
            f"target_files: {target_files}\nsubject: S\ntimestamp: '{now_iso}'\n"
            f"output_path: .md/peer_exchange/grok_nt.md\n---\n{body}\n"
        )
        pf.write_text(content, encoding="utf-8")
        v = PeerVerdictBlock(
            request_id="req-nt",
            verdict="APPROVE",
            risk_score=1,
            timestamp=now_iso,
            telemetry=PeerVerdictTelemetry(session_id="sid-nt", primary_model="qwen-local-primary"),
        )
        attach_post_review_sha256(
            v,
            tmp_path,
            pf,
            content,
            {
                "pre_reviewed_files_sha256": pre,
                "no_tools": True,
                "effective_profile": profile,
            },
        )
        return v

    # 1. Omitted prod file src/b.py (even if listed ONLY in target_files frontmatter) -> BLOCK
    v_partial = _run_case("## src/a.py\n`a = 1`\n", target_files='["src/a.py", "src/b.py"]')
    assert v_partial.verdict == "APPROVE_WITH_CONDITIONS"
    assert v_partial.reviewed_files_sha256 is not None
    assert "src/a.py" in v_partial.reviewed_files_sha256
    assert "src/b.py" not in v_partial.reviewed_files_sha256
    conds = [c for c in v_partial.conditions if c.id == "COND-PARTIAL-NO-TOOLS-REVIEW"]
    assert len(conds) == 1 and conds[0].blocking is True and "src/b.py" in conds[0].description

    # Verify door-triage evidence fails closed on partial no_tools verdict
    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (pe_dir / "prompt_nt.md").write_text(
        f"---\nrequest_id: req-nt\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nprofile: code_review\nresume_session_id: new\n"
        f"subject: S\ntimestamp: '{now_iso}'\noutput_path: .md/peer_exchange/grok_nt.md\n---\n",
        encoding="utf-8",
    )
    from ccba_harness._peer_frontmatter import render_verdict_header

    (pe_dir / "grok_nt.md").write_text(
        render_verdict_header(v_partial) + "\nOK\n", encoding="utf-8"
    )
    _, h, dm, ce, _ = resolve_changed_files_freshness(tmp_path, ["src/a.py", "src/b.py"])
    assert (
        verify_post_impl_review_evidence(
            pe_dir, target_files_sha256=h, dirty_mtimes=dm, clean_commit_epochs=ce
        )["valid"]
        is False
    )

    # 2. All changed prod files present (with Windows backslash src\\b.py); docs/tests/png omitted -> PASS
    v_full = _run_case("## src/a.py\n## src\\\\b.py\n")
    assert v_full.verdict == "APPROVE"
    assert v_full.conditions == []
    assert v_full.reviewed_files_sha256 is not None
    assert {"src/a.py", "src/b.py"}.issubset(v_full.reviewed_files_sha256)

    # 3. signoff_diff is explicitly exempt even when omitting prod files
    v_signoff = _run_case("Delta only", profile="signoff_diff", resume_sid="sid-parent")
    assert v_signoff.verdict == "APPROVE"
    assert v_signoff.conditions == []


def test_local_only_review_evidence_flag_and_stderr_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """door-triage reports local_only_review for single/combined local telemetry and warns on stderr."""
    import datetime
    import json
    from unittest.mock import patch

    from ccba_harness._door_evidence import is_local_only_review
    from ccba_harness._peer_models import (
        CombinedTelemetry,
        PeerVerdictBlock,
        PeerVerdictTelemetry,
        ProfileTelemetryItem,
    )
    from ccba_harness.cli.core import main
    from ccba_harness.door_policy import DoorClassificationResult, OneWayDoorCategory

    v_local_comb = PeerVerdictBlock(
        request_id="r1",
        verdict="APPROVE",
        telemetry=CombinedTelemetry(
            profile_breakdown={
                "code_review": ProfileTelemetryItem(model="qwen-local-primary"),
                "arch_audit": ProfileTelemetryItem(model="local-coder"),
            }
        ),
    )
    v_mixed_comb = PeerVerdictBlock(
        request_id="r2",
        verdict="APPROVE",
        telemetry=CombinedTelemetry(
            profile_breakdown={
                "code_review": ProfileTelemetryItem(model="grok-4.7"),
                "arch_audit": ProfileTelemetryItem(model="local-coder"),
            }
        ),
    )
    v_cloud = PeerVerdictBlock(
        request_id="r3",
        verdict="APPROVE",
        telemetry=PeerVerdictTelemetry(session_id="s3", primary_model="grok-4.7"),
    )
    assert is_local_only_review(v_local_comb) is True
    assert is_local_only_review(v_mixed_comb) is False
    assert is_local_only_review(v_cloud) is False

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (pe_dir / "prompt_loc.md").write_text(
        f"---\nrequest_id: req-loc-1\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nprofile: code_review\nresume_session_id: new\n"
        f"subject: S\ntimestamp: '{now_iso}'\noutput_path: .md/peer_exchange/grok_loc.md\n---\n",
        encoding="utf-8",
    )
    (pe_dir / "grok_loc.md").write_text(
        f"---\nrequest_id: req-loc-1\nverdict: APPROVE\nrisk_score: 1\nconditions: []\n"
        f"summary: ok\ntimestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
        f"telemetry:\n  session_id: sid-loc-1\n  primary_model: qwen-local-primary\n---\nOK\n",
        encoding="utf-8",
    )
    one_way = DoorClassificationResult(
        door_type="ONE_WAY_DOOR", matched_categories=[OneWayDoorCategory.AUTHZ_SECURITY]
    )
    with (
        patch("ccba_harness.door_policy.load_recent_merges_from_git", return_value=[]),
        patch(
            "ccba_harness._door_evidence.resolve_changed_files_freshness",
            return_value=(None, {}, {}, {}, None),
        ),
        patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way),
    ):
        rc = main(
            [
                "door-triage",
                "a.py",
                "--root",
                str(tmp_path),
                "--require-post-impl-review",
                "--json",
            ]
        )
    cap = capsys.readouterr()
    assert rc == 0
    payload = json.loads(cap.out)
    assert payload["post_impl_review_evidence"]["valid"] is True
    assert payload["post_impl_review_evidence"]["local_only_review"] is True
    assert payload["post_impl_review_evidence"]["non_reasoning_review"] is False
    assert "[WARN-LOCAL-ONLY-REVIEW]" in cap.err
    assert "[WARN-NON-REASONING-REVIEW]" not in cap.err


def test_door_triage_flags_and_warns_non_reasoning_review(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Surface non_reasoning_review=True and [WARN-NON-REASONING-REVIEW] for copilot-gpt-4-1 evidence."""
    import datetime
    import json
    from unittest.mock import patch

    from ccba_harness._door_evidence import is_non_reasoning_review
    from ccba_harness._peer_models import PeerVerdictBlock, PeerVerdictTelemetry
    from ccba_harness.cli import main
    from ccba_harness.door_policy import DoorClassificationResult, OneWayDoorCategory

    v_nr = PeerVerdictBlock(
        request_id="r-nr",
        verdict="FINAL_ACCEPT",
        telemetry=PeerVerdictTelemetry(session_id="s-nr", primary_model="copilot-gpt-4-1"),
    )
    v_r = PeerVerdictBlock(
        request_id="r-r",
        verdict="FINAL_ACCEPT",
        telemetry=PeerVerdictTelemetry(session_id="s-r", primary_model="grok-4.7"),
    )
    assert is_non_reasoning_review(v_nr) is True
    assert is_non_reasoning_review(v_r) is False

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (pe_dir / "prompt_nr.md").write_text(
        f"---\nrequest_id: req-nr-1\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nprofile: code_review\nresume_session_id: new\n"
        f"subject: S\ntimestamp: '{now_iso}'\noutput_path: .md/peer_exchange/grok_nr.md\n---\n",
        encoding="utf-8",
    )
    (pe_dir / "grok_nr.md").write_text(
        f"---\nrequest_id: req-nr-1\nverdict: FINAL_ACCEPT\nrisk_score: 1\n"
        f"conditions:\n  - id: COND-NON-REASONING-FALLBACK\n    description: nr\n    blocking: false\n"
        f"summary: ok\ntimestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
        f"telemetry:\n  session_id: sid-nr-1\n  primary_model: copilot-gpt-4-1\n---\nOK\n",
        encoding="utf-8",
    )
    one_way = DoorClassificationResult(
        door_type="ONE_WAY_DOOR", matched_categories=[OneWayDoorCategory.AUTHZ_SECURITY]
    )
    with (
        patch("ccba_harness.door_policy.load_recent_merges_from_git", return_value=[]),
        patch(
            "ccba_harness._door_evidence.resolve_changed_files_freshness",
            return_value=(None, {}, {}, {}, None),
        ),
        patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way),
    ):
        rc = main(
            [
                "door-triage",
                "a.py",
                "--root",
                str(tmp_path),
                "--require-post-impl-review",
                "--json",
            ]
        )
    cap = capsys.readouterr()
    assert rc == 0
    payload = json.loads(cap.out)
    assert payload["post_impl_review_evidence"]["valid"] is True
    assert payload["post_impl_review_evidence"]["non_reasoning_review"] is True
    assert "[WARN-NON-REASONING-REVIEW]" in cap.err


def test_co_review_worker_sids_enable_signoff_diff_and_reject_collisions(tmp_path: Path) -> None:
    """Co-review with distinct worker sids unlocks Pass-2 signoff_diff; shared/partial sids fail closed."""
    from ccba_harness._peer_telemetry import _auto_discover_resume_session_id
    from ccba_harness.door_policy import verify_post_impl_review_evidence
    from ccba_harness.peer import parse_envelope_from_md

    def _write_co(
        pe: Path,
        slug: str,
        req_id: str,
        verdict: str,
        blocking: bool,
        cr_sid: str | None,
        aa_sid: str | None,
        ts: str,
        resume: str = "new",
        req_type: str = "review",
    ) -> None:
        (pe / f"prompt_{slug}.md").write_text(
            f"---\nrequest_id: {req_id}\nfrom_agent: antigravity\nto_agent: grok\n"
            f"request_type: {req_type}\nprofile: code_review\nresume_session_id: {resume}\n"
            f"subject: Co\ntimestamp: '{ts}'\noutput_path: .md/peer_exchange/grok_consensus_{slug}.md\n---\nB\n",
            encoding="utf-8",
        )
        cr_line = f"      session_id: {cr_sid}\n" if cr_sid else ""
        aa_line = f"      session_id: {aa_sid}\n" if aa_sid else ""
        cond = "[{id: C1, description: err, blocking: true}]" if blocking else "[]"
        (pe / f"grok_consensus_{slug}.md").write_text(
            f"---\nrequest_id: {req_id}\nverdict: {verdict}\nrisk_score: 2\ntimestamp: '{ts}'\n"
            f"conditions: {cond}\nsummary: s\ntelemetry:\n  total_tokens: 200\n  cost_usd: 0.2\n"
            f"  cost_mode: exact\n  profile_breakdown:\n    code_review:\n      model: grok-4.7-build\n"
            f"{cr_line}    arch_audit:\n      model: grok-4.7-build\n{aa_line}---\nBody\n",
            encoding="utf-8",
        )

    # 1. Clean root co-review (REJECT) -> Pass 2 signoff_diff ($0) resuming code_review sid -> VALID
    pe_ok = tmp_path / "ok"
    pe_ok.mkdir()
    _write_co(
        pe_ok,
        "w1",
        "req-w1-001",
        "REJECT",
        True,
        "sid-cr-1",
        "sid-aa-1",
        "2026-12-28T05:10:00+00:00",
    )
    p2 = pe_ok / "prompt_w1_signoff_p2.md"
    p2.write_text(
        "---\nrequest_id: req-w1-002\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: signoff_diff\nresume_session_id: sid-cr-1\n"
        "subject: S\ntimestamp: '2026-12-28T05:15:00+00:00'\n"
        "output_path: .md/peer_exchange/grok_w1_signoff_p2.md\n---\nB\n",
        encoding="utf-8",
    )
    env_p2 = parse_envelope_from_md(p2.read_text(encoding="utf-8"), prompt_path=p2)
    assert (
        _auto_discover_resume_session_id(
            p2,
            env_p2.model_copy(update={"resume_session_id": None}),
            effective_profile="signoff_diff",
        )
        == "sid-cr-1"
    )
    (pe_ok / "grok_w1_signoff_p2.md").write_text(
        "---\nrequest_id: req-w1-002\nverdict: FINAL_ACCEPT\nrisk_score: 1\n"
        "timestamp: '2026-12-28T05:16:00+00:00'\nconditions: []\nsummary: ok\n"
        "telemetry:\n  session_id: sid-signoff-2\n  primary_model: local-coder\n"
        "  total_tokens: 100\n  cost_usd: 0.0\n  cost_mode: estimated\n---\nBody\n",
        encoding="utf-8",
    )
    res_ok = verify_post_impl_review_evidence(pe_ok)
    assert res_ok["valid"] is True
    assert res_ok["matched_file"] == "grok_w1_signoff_p2.md"

    # 2. Forked co-review with 2 distinct fresh sids linked to root co-review -> VALID
    pe_fk = tmp_path / "fork_co"
    pe_fk.mkdir()
    _write_co(
        pe_fk,
        "r1",
        "req-r1-001",
        "REJECT",
        True,
        "sid-r1-cr",
        "sid-r1-aa",
        "2026-12-28T05:10:00+00:00",
    )
    _write_co(
        pe_fk,
        "r1_v2",
        "req-r1-002",
        "APPROVE",
        False,
        "sid-r2-cr",
        "sid-r2-aa",
        "2026-12-28T05:20:00+00:00",
        resume="sid-r1-cr",
    )
    assert verify_post_impl_review_evidence(pe_fk)["valid"] is True

    # 3. Corrupted shared sid (8b4c5805 collision) or partial sid -> FAIL-CLOSED
    pe_col = tmp_path / "collision"
    pe_col.mkdir()
    _write_co(
        pe_col,
        "c1",
        "req-c1",
        "APPROVE",
        False,
        "8b4c5805",
        "8b4c5805",
        "2026-12-28T05:10:00+00:00",
    )
    assert verify_post_impl_review_evidence(pe_col)["valid"] is False

    pe_part = tmp_path / "partial"
    pe_part.mkdir()
    _write_co(
        pe_part, "p1", "req-p1", "APPROVE", False, "sid-only-cr", None, "2026-12-28T05:10:00+00:00"
    )
    assert verify_post_impl_review_evidence(pe_part)["valid"] is False

    # 4. Plan-phase consensus tagged profile=code_review + request_type=plan is NOT auto-discovered
    pe_plan = tmp_path / "plan_co"
    pe_plan.mkdir()
    _write_co(
        pe_plan,
        "pl",
        "req-pl-001",
        "APPROVE_WITH_CONDITIONS",
        True,
        "sid-plan-cr",
        "sid-plan-aa",
        "2026-12-28T05:10:00+00:00",
        req_type="plan",
    )
    p_code = pe_plan / "prompt_pl_v2.md"
    p_code.write_text(
        "---\nrequest_id: req-pl-002\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: signoff_diff\nsubject: Code\n"
        "timestamp: '2026-12-28T05:15:00+00:00'\noutput_path: .md/peer_exchange/out.md\n---\nB\n",
        encoding="utf-8",
    )
    env_code = parse_envelope_from_md(p_code.read_text(encoding="utf-8"), prompt_path=p_code)
    assert (
        _auto_discover_resume_session_id(p_code, env_code, effective_profile="signoff_diff") is None
    )


def test_door_snapshot_bulk_dirty_tiering_toctou_and_yaml_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify bulk-dirty SHA tiering, fail-closed TOCTOU, null-post, co-review union, and YAML round-trip."""
    import datetime

    from ccba_harness import _door_evidence as de
    from ccba_harness._door_snapshot import (
        BULK_OVERFLOW_SENTINEL_KEY,
        TOCTOU_MODIFIED_SENTINEL,
        _is_bulk_doc_or_asset_path,
        _is_non_production_review_path,
        _is_test_review_path,
    )
    from ccba_harness._peer_co_review import render_consensus_report_markdown, synthesize_verdicts
    from ccba_harness._peer_models import (
        PeerPromptEnvelope,
        PeerVerdictBlock,
        parse_verdict_from_md,
        render_verdict_header,
    )

    # Casefold preservation for _peer_prompt_context compatibility & bulk corpus data scoping
    assert _is_bulk_doc_or_asset_path("DOCS/GUIDE.MD") is True
    assert _is_bulk_doc_or_asset_path("legal_docs/01_vbpl/doc/clauses.json") is True
    assert _is_bulk_doc_or_asset_path("legal_docs/01_vbpl/doc/tables/t1.csv") is True
    assert _is_bulk_doc_or_asset_path("legal_registry.yaml") is False
    assert _is_bulk_doc_or_asset_path("docs/schemas/okf_schema.json") is False
    assert _is_bulk_doc_or_asset_path("Tests/TEST_X.MD") is False
    assert _is_test_review_path("Tests/Test_Foo.PY") is True
    assert _is_non_production_review_path("SRC/APP.PY") is False
    assert _is_non_production_review_path("legal_docs/01_vbpl/doc/clauses.json") is False
    assert de._normalize_safe_rel_path(tmp_path, BULK_OVERFLOW_SENTINEL_KEY) is None

    _init_git_repo(tmp_path)
    (tmp_path / "src_mod.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_mod.py").write_text("def test_ok(): pass\n", encoding="utf-8")
    (tmp_path / "declared_spec.md").write_text("# Spec\n", encoding="utf-8")
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for i in range(70):
        (corpus / f"doc_{i:03d}.md").write_text(f"doc {i}\n", encoding="utf-8")
    (corpus / "a_table_001.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (corpus / "data_001.json").write_text('{"k": 1}\n', encoding="utf-8")

    # Tier-4 oversized file is skipped without failing whole snapshot
    orig_sha = de._sha256_file_bounded

    def fake_sha(p: Path) -> tuple[str | None, bool]:
        if p.name == "doc_000.md":
            return None, True
        return orig_sha(p)

    monkeypatch.setattr(de, "_sha256_file_bounded", fake_sha)
    env = PeerPromptEnvelope(
        request_id="req-bulk",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="code_review",
        subject="Bulk test",
        target_files=["src_mod.py"],
        source_documents=["declared_spec.md"],
        output_path=".md/peer_exchange/grok_bulk.md",
    )
    pre = de.capture_pre_review_sha256(tmp_path, "code_review", env)
    assert pre is not None
    assert pre[BULK_OVERFLOW_SENTINEL_KEY] == "1"
    assert {"src_mod.py", "tests/test_mod.py", "declared_spec.md"}.issubset(pre)
    assert "corpus/doc_000.md" not in pre  # oversized Tier-4 skipped
    assert "corpus/doc_069.md" not in pre  # overflow Tier-4 omitted
    assert len(pre) == 65  # 64 files + sentinel

    # Clean post-review attach passes for Tier 1-3 + overflow Tier-4 mtime floor
    now_ep = datetime.datetime.now(datetime.timezone.utc).timestamp() + 5.0
    verdict = PeerVerdictBlock(request_id="req-bulk", verdict="APPROVE")
    prompt_md = tmp_path / "p_bulk.md"
    prompt_md.write_text(
        "---\nrequest_id: req-bulk\nfrom_agent: antigravity\nto_agent: grok\nrequest_type: review\n"
        "profile: code_review\nsubject: B\nsource_documents:\n  - declared_spec.md\n"
        "output_path: .md/peer_exchange/grok_bulk.md\n---\nsrc_mod.py\n",
        encoding="utf-8",
    )
    de.attach_post_review_sha256(
        verdict, tmp_path, prompt_md, None, {"pre_reviewed_files_sha256": pre}
    )
    assert verdict.reviewed_files_sha256 is not None
    _, h, dm, ce, err = de.resolve_changed_files_freshness(
        tmp_path, ["src_mod.py", "tests/test_mod.py", "declared_spec.md", "corpus/doc_069.md"]
    )
    assert err is None
    assert (
        de.verify_verdict_file_freshness(
            verdict, now_ep, target_hashes=h, dirty_mtimes=dm, clean_commit_epochs=ce
        )
        is True
    )

    # New code file created after review -> FAIL-CLOSED even with bulk_overflow
    (tmp_path / "post_new.py").write_text("y = 2\n", encoding="utf-8")
    _, h_new, dm_new, ce_new, _ = de.resolve_changed_files_freshness(
        tmp_path, ["src_mod.py", "post_new.py"]
    )
    assert (
        de.verify_verdict_file_freshness(
            verdict,
            now_ep + 10.0,
            target_hashes=h_new,
            dirty_mtimes=dm_new,
            clean_commit_epochs=ce_new,
        )
        is False
    )
    (tmp_path / "post_new.py").unlink()

    # Mid-review TOCTOU on declared Tier-1 .md -> stamped TOCTOU_MODIFIED_SENTINEL -> FAIL-CLOSED
    (tmp_path / "declared_spec.md").write_text("# Mutated\n", encoding="utf-8")
    v_toctou = PeerVerdictBlock(request_id="req-bulk", verdict="APPROVE")
    de.attach_post_review_sha256(
        v_toctou, tmp_path, prompt_md, None, {"pre_reviewed_files_sha256": pre}
    )
    assert v_toctou.reviewed_files_sha256 is not None
    assert v_toctou.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL
    _, h_t, dm_t, ce_t, _ = de.resolve_changed_files_freshness(tmp_path, ["declared_spec.md"])
    assert (
        de.verify_verdict_file_freshness(
            v_toctou, now_ep + 10.0, target_hashes=h_t, dirty_mtimes=dm_t, clean_commit_epochs=ce_t
        )
        is False
    )

    # no_tools=True + bulk_overflow preserves sentinel & TOCTOU without false omitted_prod on sentinel
    # or Tier-4 corpus json/csv fill entries (COND-NO-TOOLS-TIER4-PROD)
    assert "corpus/data_001.json" in pre and "corpus/a_table_001.csv" in pre
    v_nt = PeerVerdictBlock(request_id="req-bulk", verdict="APPROVE")
    de.attach_post_review_sha256(
        v_nt,
        tmp_path,
        prompt_md,
        None,
        {"pre_reviewed_files_sha256": pre, "no_tools": True, "effective_profile": "code_review"},
    )
    assert v_nt.reviewed_files_sha256 is not None
    assert v_nt.reviewed_files_sha256[BULK_OVERFLOW_SENTINEL_KEY] == "1"
    assert v_nt.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL
    assert all(c.id != "COND-PARTIAL-NO-TOOLS-REVIEW" for c in v_nt.conditions)

    # pre_sha == {} stays {} (never None) and fails closed on dirty target files (COND-MIXED-EMPTY-TESTS)
    v_empty = PeerVerdictBlock(request_id="req-empty", verdict="APPROVE")
    de.attach_post_review_sha256(
        v_empty, tmp_path, prompt_md, None, {"pre_reviewed_files_sha256": {}}
    )
    assert v_empty.reviewed_files_sha256 == {}
    assert (
        de.verify_verdict_file_freshness(
            v_empty, now_ep + 10.0, target_hashes=h, dirty_mtimes=dm, clean_commit_epochs=ce
        )
        is False
    )

    # COND-Q1-NULL-POST: post_sha is None after valid pre_sha -> NEVER downgrades to None
    monkeypatch.setattr(de, "_load_dirty_status", lambda _r: None)
    v_null_post = PeerVerdictBlock(request_id="req-bulk", verdict="APPROVE")
    de.attach_post_review_sha256(
        v_null_post, tmp_path, prompt_md, None, {"pre_reviewed_files_sha256": pre}
    )
    assert v_null_post.reviewed_files_sha256 is not None
    assert BULK_OVERFLOW_SENTINEL_KEY not in v_null_post.reviewed_files_sha256
    assert v_null_post.reviewed_files_sha256["src_mod.py"] == TOCTOU_MODIFIED_SENTINEL
    monkeypatch.undo()
    _, h_np, dm_np, ce_np, _ = de.resolve_changed_files_freshness(tmp_path, ["corpus/doc_069.md"])
    assert (
        de.verify_verdict_file_freshness(
            v_null_post,
            now_ep + 10.0,
            target_hashes=h_np,
            dirty_mtimes=dm_np,
            clean_commit_epochs=ce_np,
        )
        is False
    )

    # COND-Q1-CO-REVIEW-ABSENT + COND-Q1-YAML-SENTINEL round-trip
    w1 = PeerVerdictBlock(
        request_id="req-co",
        verdict="APPROVE",
        reviewed_files_sha256={
            BULK_OVERFLOW_SENTINEL_KEY: "1",
            "src_mod.py": h["src_mod.py"],
            "declared_spec.md": "abc123",
        },
    )
    w2 = PeerVerdictBlock(
        request_id="req-co",
        verdict="APPROVE",
        reviewed_files_sha256={
            BULK_OVERFLOW_SENTINEL_KEY: "1",
            "src_mod.py": h["src_mod.py"],
        },
    )
    rep = synthesize_verdicts(
        "req-co", {"code_review": w1, "arch_audit": w2}, ["code_review", "arch_audit"]
    )
    assert rep.reviewed_files_sha256 is not None
    assert rep.reviewed_files_sha256[BULK_OVERFLOW_SENTINEL_KEY] == "1"
    assert rep.reviewed_files_sha256["src_mod.py"] == h["src_mod.py"]
    assert rep.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL

    # Mixed co-review (one map has bulk sentinel, the other does not): sentinel dropped, one-sided poisoned
    w_nobulk = PeerVerdictBlock(
        request_id="req-co-mix",
        verdict="APPROVE",
        reviewed_files_sha256={"src_mod.py": h["src_mod.py"]},
    )
    rep_mix = synthesize_verdicts(
        "req-co-mix", {"code_review": w1, "arch_audit": w_nobulk}, ["code_review", "arch_audit"]
    )
    assert rep_mix.reviewed_files_sha256 is not None
    assert BULK_OVERFLOW_SENTINEL_KEY not in rep_mix.reviewed_files_sha256
    assert rep_mix.reviewed_files_sha256["src_mod.py"] == h["src_mod.py"]
    assert rep_mix.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL

    # YAML quoted round-trip via both render_verdict_header and render_consensus_report_markdown
    single_md = render_verdict_header(v_toctou) + "\nOK\n"
    assert f"'{BULK_OVERFLOW_SENTINEL_KEY}'" in single_md
    parsed_single = parse_verdict_from_md(single_md)
    assert parsed_single is not None and parsed_single.reviewed_files_sha256 is not None
    assert parsed_single.reviewed_files_sha256[BULK_OVERFLOW_SENTINEL_KEY] == "1"
    assert parsed_single.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL

    cons_md = render_consensus_report_markdown(rep)
    assert f"'{BULK_OVERFLOW_SENTINEL_KEY}'" in cons_md
    parsed_cons = parse_verdict_from_md(cons_md)
    assert parsed_cons is not None and parsed_cons.reviewed_files_sha256 is not None
    assert parsed_cons.reviewed_files_sha256[BULK_OVERFLOW_SENTINEL_KEY] == "1"
    assert parsed_cons.reviewed_files_sha256["declared_spec.md"] == TOCTOU_MODIFIED_SENTINEL
