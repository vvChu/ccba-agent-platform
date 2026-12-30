"""Tests for _peer_profiles split, strict code_review prompt, and lineage routing (COND-01..09)."""

from __future__ import annotations

import datetime
import os
from pathlib import Path

import pytest


def _utc_iso(offset_hours: float = 0.0) -> str:
    dt = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=offset_hours)
    return dt.isoformat()


def _write_exchange_pair(
    pe_dir: Path,
    *,
    prompt_name: str,
    verdict_name: str,
    req_id: str,
    profile: str,
    request_type: str,
    session_id: str,
    verdict: str,
    resume_session_id: str | None = None,
    age_hours: float = 0.1,
) -> Path:
    ts = _utc_iso(-age_hours)
    resume_line = f"resume_session_id: {resume_session_id}\n" if resume_session_id else ""
    p_path = pe_dir / prompt_name
    p_path.write_text(
        f"---\nrequest_id: {req_id}\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: {request_type}\nprofile: {profile}\nsubject: test\n"
        f'timestamp: "{ts}"\noutput_path: {verdict_name}\n{resume_line}---\nbody\n',
        encoding="utf-8",
    )
    v_path = pe_dir / verdict_name
    v_path.write_text(
        f"---\nrequest_id: {req_id}\nverdict: {verdict}\nsummary: done\n"
        f"telemetry:\n  session_id: {session_id}\n---\nok\n",
        encoding="utf-8",
    )
    target_mtime = (
        datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=age_hours)
    ).timestamp()
    os.utime(p_path, (target_mtime, target_mtime))
    os.utime(v_path, (target_mtime, target_mtime))
    return p_path


def _make_signoff_prompt(
    pe_dir: Path,
    *,
    name: str = "prompt_grok_signoff.md",
    req_id: str = "req-signoff-cur",
    request_type: str = "review",
    output_path: str = "grok_signoff.md",
    resume_session_id: str | None = None,
) -> tuple[Path, object]:
    from ccba_harness._peer_frontmatter import parse_envelope_from_md

    resume_line = f"resume_session_id: {resume_session_id}\n" if resume_session_id else ""
    content = (
        f"---\nrequest_id: {req_id}\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: {request_type}\nprofile: signoff_diff\nsubject: s\n"
        f'timestamp: "{_utc_iso()}"\noutput_path: {output_path}\n{resume_line}---\nbody\n'
    )
    p = pe_dir / name
    p.write_text(content, encoding="utf-8")
    env = parse_envelope_from_md(content, prompt_path=p)
    assert env is not None
    return p, env


def test_peer_profiles_split_and_reexports() -> None:
    """Verify _peer_profiles split, backward-compat _peer_watchdog __all__, and fragment invariants."""
    from ccba_harness import _peer_profiles, _peer_watchdog

    for sym in (
        "AUDIT_BASE_SYSTEM_PROMPT",
        "CODE_REVIEW_SYSTEM_PROMPT",
        "BOUNDED_TOOL_BUDGET_PROMPT",
        "PROFILE_SPECS",
        "SYNTHESIS_FALLBACK_PROMPT",
        "_VERDICT_ALIASES",
    ):
        assert hasattr(_peer_profiles, sym)
        assert getattr(_peer_watchdog, sym) is getattr(_peer_profiles, sym)
        assert sym in _peer_watchdog.__all__


@pytest.mark.parametrize("req_type", ["review", "verify", "plan"])
def test_signoff_diff_lineage_matrix(tmp_path: Path, req_type: str) -> None:
    """Verify request_type (review/verify/plan) x {code-lineage, plan-lineage, no-resume} (COND-01)."""
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        CODE_REVIEW_SYSTEM_PROMPT,
        PROFILE_SPECS,
    )
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    # 1. Code lineage -> always CODE_REVIEW_SYSTEM_PROMPT regardless of signoff request_type
    d_code = tmp_path / f"code_{req_type}"
    d_code.mkdir()
    _write_exchange_pair(
        d_code,
        prompt_name="prompt_grok_review_x.md",
        verdict_name="grok_review_x.md",
        req_id="req-code-001",
        profile="code_review",
        request_type="review",
        session_id="11111111-1111-1111-1111-111111111111",
        verdict="APPROVE_WITH_CONDITIONS",
    )
    p1, e1 = _make_signoff_prompt(
        d_code,
        request_type=req_type,
        resume_session_id="11111111-1111-1111-1111-111111111111",
    )
    opts1 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e1,
        None,
        None,
        False,
        None,
        None,
        p1,
        effective_profile="signoff_diff",
    )
    assert opts1["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

    # 2. Plan lineage -> always AUDIT_BASE_SYSTEM_PROMPT (even if request_type is review or verify)
    d_plan = tmp_path / f"plan_{req_type}"
    d_plan.mkdir()
    _write_exchange_pair(
        d_plan,
        prompt_name="prompt_grok_x_plan.md",
        verdict_name="grok_x_plan.md",
        req_id="req-plan-001",
        profile="audit_plan",
        request_type="plan",
        session_id="22222222-2222-2222-2222-222222222222",
        verdict="REVISE_PLAN",
    )
    p2, e2 = _make_signoff_prompt(
        d_plan,
        request_type=req_type,
        resume_session_id="22222222-2222-2222-2222-222222222222",
    )
    opts2 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e2,
        None,
        None,
        False,
        None,
        None,
        p2,
        effective_profile="signoff_diff",
    )
    assert opts2["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT

    # 3. No resume -> fallback on request_type + no plan token
    d_none = tmp_path / f"none_{req_type}"
    d_none.mkdir()
    p3, e3 = _make_signoff_prompt(
        d_none,
        name="prompt_grok_thing_signoff.md",
        req_id="req-thing-signoff-001",
        request_type=req_type,
        output_path="grok_thing_signoff.md",
        resume_session_id="new",
    )
    opts3 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e3,
        None,
        None,
        False,
        None,
        None,
        p3,
        effective_profile="signoff_diff",
    )
    expected = AUDIT_BASE_SYSTEM_PROMPT if req_type == "plan" else CODE_REVIEW_SYSTEM_PROMPT
    assert opts3["system_prompt"] == expected


def test_signoff_diff_no_resume_plan_token_keeps_audit_base(tmp_path: Path) -> None:
    """Plan signoff without resume using request_type='review' keeps AUDIT_BASE via plan token."""
    from ccba_harness._peer_profiles import AUDIT_BASE_SYSTEM_PROMPT, PROFILE_SPECS
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    p, env = _make_signoff_prompt(
        tmp_path,
        name="prompt_grok_sync_xia_plan_signoff.md",
        req_id="req-sync-xia-plan-002",
        request_type="review",
        output_path="grok_sync_xia_plan_signoff.md",
        resume_session_id="new",
    )
    opts = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        env,
        None,
        None,
        False,
        None,
        None,
        p,
        effective_profile="signoff_diff",
    )
    assert opts["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT


def test_signoff_diff_revise_code_and_chain_stop_cases(tmp_path: Path) -> None:
    """Verify REVISE_CODE priority (COND-07), 3-pass chain, and stopped-chain fallback (COND-08)."""
    from ccba_harness._peer_profiles import CODE_REVIEW_SYSTEM_PROMPT, PROFILE_SPECS
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    # COND-07: code_review returning REVISE_CODE (normalized -> REVISE_PLAN) still resolves to CODE_REVIEW
    d_rc = tmp_path / "revise_code"
    d_rc.mkdir()
    _write_exchange_pair(
        d_rc,
        prompt_name="prompt_grok_review_rc.md",
        verdict_name="grok_review_rc.md",
        req_id="req-rc-001",
        profile="code_review",
        request_type="review",
        session_id="33333333-3333-3333-3333-333333333333",
        verdict="REVISE_CODE",
    )
    p_rc, e_rc = _make_signoff_prompt(
        d_rc, request_type="verify", resume_session_id="33333333-3333-3333-3333-333333333333"
    )
    opts_rc = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e_rc,
        None,
        None,
        False,
        None,
        None,
        p_rc,
        effective_profile="signoff_diff",
    )
    assert opts_rc["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

    # Pass 3 walking through Pass 2 signoff_diff -> Pass 1 code_review
    _write_exchange_pair(
        d_rc,
        prompt_name="prompt_grok_review_rc_p2.md",
        verdict_name="grok_review_rc_p2.md",
        req_id="req-rc-002",
        profile="signoff_diff",
        request_type="verify",
        session_id="44444444-4444-4444-4444-444444444444",
        verdict="APPROVE_WITH_CONDITIONS",
        resume_session_id="33333333-3333-3333-3333-333333333333",
        age_hours=0.05,
    )
    p_p3, e_p3 = _make_signoff_prompt(
        d_rc,
        name="prompt_grok_review_rc_p3.md",
        req_id="req-rc-003",
        request_type="plan",  # intentionally misleading child request_type; lineage wins!
        output_path="grok_review_rc_p3.md",
        resume_session_id="44444444-4444-4444-4444-444444444444",
    )
    opts_p3 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e_p3,
        None,
        None,
        False,
        None,
        None,
        p_p3,
        effective_profile="signoff_diff",
    )
    assert opts_p3["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

    # COND-08: stopped chain (auto-resumed parent signoff_diff without resume_session_id) -> uses parent envelope
    d_stop = tmp_path / "stopped_chain"
    d_stop.mkdir()
    _write_exchange_pair(
        d_stop,
        prompt_name="prompt_grok_code_p2.md",
        verdict_name="grok_code_p2.md",
        req_id="req-stop-p2",
        profile="signoff_diff",
        request_type="verify",
        session_id="55555555-5555-5555-5555-555555555555",
        verdict="APPROVE_WITH_CONDITIONS",
        resume_session_id=None,
    )
    p_stop, e_stop = _make_signoff_prompt(
        d_stop,
        name="prompt_grok_code_p3.md",
        req_id="req-stop-p3",
        request_type="plan",  # child has misleading request_type, topmost resolved parent has verify!
        output_path="grok_code_p3.md",
        resume_session_id="55555555-5555-5555-5555-555555555555",
    )
    opts_stop = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e_stop,
        None,
        None,
        False,
        None,
        None,
        p_stop,
        effective_profile="signoff_diff",
    )
    assert opts_stop["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT


def test_resumed_audit_direct_lineage_routing(tmp_path: Path) -> None:
    """Verify resumed audit_direct uses CODE_REVIEW on code lineage and AUDIT_BASE without lineage (COND-03/09)."""
    from ccba_harness._peer_frontmatter import parse_envelope_from_md
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        CODE_REVIEW_SYSTEM_PROMPT,
        PROFILE_SPECS,
    )
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    _write_exchange_pair(
        tmp_path,
        prompt_name="prompt_grok_review_ad.md",
        verdict_name="grok_review_ad.md",
        req_id="req-ad-001",
        profile="code_review",
        request_type="review",
        session_id="66666666-6666-6666-6666-666666666666",
        verdict="APPROVE_WITH_CONDITIONS",
    )
    content = (
        "---\nrequest_id: req-ad-002\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: verify\nprofile: audit_direct\nsubject: ad\n"
        f'timestamp: "{_utc_iso()}"\noutput_path: grok_ad_002.md\n'
        "resume_session_id: 66666666-6666-6666-6666-666666666666\n---\nbody\n"
    )
    p = tmp_path / "prompt_grok_ad_002.md"
    p.write_text(content, encoding="utf-8")
    env = parse_envelope_from_md(content, prompt_path=p)
    assert env is not None

    opts_with_lineage = _resolve_grok_profile_options(
        PROFILE_SPECS["audit_direct"],
        env,
        None,
        None,
        False,
        None,
        None,
        p,
        effective_profile="audit_direct",
    )
    assert opts_with_lineage["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

    opts_no_disk = _resolve_grok_profile_options(
        PROFILE_SPECS["audit_direct"],
        env,
        None,
        None,
        False,
        None,
        None,
        None,
        effective_profile="audit_direct",
    )
    assert opts_no_disk["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT


def test_cond_r1_stopped_signoff_parent_with_revise_verdict(tmp_path: Path) -> None:
    """Verify auto-resumed signoff_diff parent returning REVISE_CODE/REVISE_PLAN routes via envelope fallback (COND-R1)."""
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        CODE_REVIEW_SYSTEM_PROMPT,
        PROFILE_SPECS,
    )
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    # Code-phase signoff_diff parent (no resume_session_id) returning REVISE_CODE -> CODE_REVIEW
    d_code = tmp_path / "r1_code"
    d_code.mkdir()
    _write_exchange_pair(
        d_code,
        prompt_name="prompt_grok_impl_p2.md",
        verdict_name="grok_impl_p2.md",
        req_id="req-r1-code-p2",
        profile="signoff_diff",
        request_type="verify",
        session_id="77777777-7777-7777-7777-777777777777",
        verdict="REVISE_CODE",
        resume_session_id=None,
    )
    p_c3, e_c3 = _make_signoff_prompt(
        d_code,
        name="prompt_grok_impl_p3.md",
        req_id="req-r1-code-p3",
        request_type="verify",
        output_path="grok_impl_p3.md",
        resume_session_id="77777777-7777-7777-7777-777777777777",
    )
    opts_c3 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e_c3,
        None,
        None,
        False,
        None,
        None,
        p_c3,
        effective_profile="signoff_diff",
    )
    assert opts_c3["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

    # Plan-phase counterpart: signoff_diff parent (request_type="plan", REVISE_PLAN) -> AUDIT_BASE
    d_plan = tmp_path / "r1_plan"
    d_plan.mkdir()
    _write_exchange_pair(
        d_plan,
        prompt_name="prompt_grok_plan_p2.md",
        verdict_name="grok_plan_p2.md",
        req_id="req-r1-plan-p2",
        profile="signoff_diff",
        request_type="plan",
        session_id="88888888-8888-8888-8888-888888888888",
        verdict="REVISE_PLAN",
        resume_session_id=None,
    )
    p_p3, e_p3 = _make_signoff_prompt(
        d_plan,
        name="prompt_grok_plan_p3.md",
        req_id="req-r1-plan-p3",
        request_type="verify",
        output_path="grok_plan_p3.md",
        resume_session_id="88888888-8888-8888-8888-888888888888",
    )
    opts_p3 = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        e_p3,
        None,
        None,
        False,
        None,
        None,
        p_p3,
        effective_profile="signoff_diff",
    )
    assert opts_p3["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT


def test_turn_budget_prompt_and_guidance_scaling() -> None:
    """Verify BOUNDED_TOOL_BUDGET_PROMPT drops Explore-Then-Synthesize promise and scales trailer."""
    from ccba_harness._peer_profiles import (
        BOUNDED_TOOL_BUDGET_PROMPT,
        inject_turn_budget_guidance,
    )

    assert "Explore-Then-Synthesize" not in BOUNDED_TOOL_BUDGET_PROMPT
    assert "Batch multiple parallel read_file/grep calls" in BOUNDED_TOOL_BUDGET_PROMPT

    small = inject_turn_budget_guidance("Body", 8, tools_enabled=True)
    assert "[TURN BUDGET]" in small
    assert "<= 6 tool-using turns and <= 15 total tool calls" in small
    assert "Workspace-only:" in small

    local_cap = inject_turn_budget_guidance("Body", 4, tools_enabled=True)
    assert "[TURN BUDGET]" in local_cap
    assert "<= 2 tool-using turns and <= 8 total tool calls" in local_cap

    signoff = inject_turn_budget_guidance("Body", 4, tools_enabled=True, profile="signoff_diff")
    assert "[SIGNOFF BUDGET]" in signoff
    assert "[SIGNOFF RUBRIC LOCK]" in signoff
    assert "Blocking Rule (Plan Audit):" in signoff
    assert "<= 2 tool-using turns, <= 6 total tool calls" in signoff

    signoff_code = inject_turn_budget_guidance(
        "Body", 4, tools_enabled=True, profile="signoff_diff", is_code_review=True
    )
    assert "[SIGNOFF RUBRIC LOCK]" in signoff_code
    assert "Blocking Rule (Code Review):" in signoff_code
    assert "ANY unfixed Class 1-3 defect" in signoff_code

    deep = inject_turn_budget_guidance("Body", 25, tools_enabled=True)
    assert "<= 23 tool-using turns and <= 92 total tool calls" in deep

    assert inject_turn_budget_guidance("Body", 2, tools_enabled=True) == "Body"
    assert inject_turn_budget_guidance("Body", 8, tools_enabled=False) == "Body"


def test_audit_direct_timeout_is_240_seconds() -> None:
    """Verify audit_direct timeout is raised to 240s while patch_fast stays at 120s."""
    from ccba_harness._peer_profiles import PROFILE_SPECS

    assert PROFILE_SPECS["audit_direct"]["timeout"] == 240.0
    assert PROFILE_SPECS["patch_fast"]["timeout"] == 120.0


def test_arch_audit_dynamic_phase_system_prompt_tools_and_no_tools(tmp_path: Path) -> None:
    """Post-Impl arch_audit gets CODE_REVIEW_SYSTEM_PROMPT while Pre-Impl stays on AUDIT_BASE."""
    from ccba_harness._peer_models import PeerPromptEnvelope
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        CODE_REVIEW_SYSTEM_PROMPT,
        NO_TOOLS_SYSTEM_NOTICE,
        PROFILE_SPECS,
    )
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    assert PROFILE_SPECS["arch_audit"]["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT

    for req_type in ("review", "verify", "audit", "implement"):
        env_post = PeerPromptEnvelope(
            request_id=f"req-arch-post-{req_type}",
            from_agent="antigravity",
            to_agent="grok",
            request_type=req_type,
            profile="arch_audit",
            subject="Post-impl arch review",
            output_path=".md/peer_exchange/grok_arch_post.md",
        )
        p_post = tmp_path / f"prompt_grok_review_{req_type}.md"
        opts_tools = _resolve_grok_profile_options(
            PROFILE_SPECS["arch_audit"],
            env_post,
            None,
            None,
            False,
            None,
            None,
            p_post,
            effective_profile="arch_audit",
        )
        assert opts_tools["effective_profile"] == "arch_audit"
        assert opts_tools["system_prompt"] == CODE_REVIEW_SYSTEM_PROMPT

        opts_no_tools = _resolve_grok_profile_options(
            PROFILE_SPECS["arch_audit"],
            env_post,
            None,
            None,
            True,
            None,
            None,
            p_post,
            effective_profile="arch_audit",
        )
        assert opts_no_tools["effective_profile"] == "arch_audit"
        assert NO_TOOLS_SYSTEM_NOTICE in str(opts_no_tools["system_prompt"])
        assert "ANY unfixed Class 1-3 defect" in str(opts_no_tools["system_prompt"])

    for req_type, fname in (
        ("plan", "prompt_grok_plan_arch.md"),
        ("discuss", "prompt_grok_discuss_arch.md"),
        ("review", "prompt_grok_plan_review_arch.md"),
    ):
        env_pre = PeerPromptEnvelope(
            request_id=f"req-arch-pre-{req_type}",
            from_agent="antigravity",
            to_agent="grok",
            request_type=req_type,
            profile="arch_audit",
            subject="Pre-impl arch audit",
            output_path=".md/peer_exchange/grok_arch_pre.md",
        )
        opts_pre = _resolve_grok_profile_options(
            PROFILE_SPECS["arch_audit"],
            env_pre,
            None,
            None,
            False,
            None,
            None,
            tmp_path / fname,
            effective_profile="arch_audit",
        )
        assert opts_pre["effective_profile"] == "arch_audit"
        assert opts_pre["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT
