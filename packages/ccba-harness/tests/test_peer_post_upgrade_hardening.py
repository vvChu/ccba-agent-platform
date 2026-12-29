"""Regression & PBT tests for post-upgrade Peer Review hardening (Q1-Q3)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st


def test_round_grammar_rejects_mid_slug_v25_and_round1_veto() -> None:
    """Q1: okf-v25 mid-slug tokens and explicit Round-1 markers never match Pass 2+."""
    from ccba_harness._peer_session_discovery import (
        has_followup_round_marker,
        has_strict_pass2_round_suffix,
        is_explicit_round1_identifier,
    )

    assert is_explicit_round1_identifier("req-20261228-plan-okf-v25-visual-fidelity-001") is True
    assert has_followup_round_marker("req-20261228-plan-okf-v25-visual-fidelity-001") is False
    assert has_strict_pass2_round_suffix("req-20261228-plan-okf-v25-visual-fidelity-001") is False
    assert has_followup_round_marker("prompt_grok_okf_v25_visual_fidelity_plan.md") is False
    assert has_strict_pass2_round_suffix("prompt_grok_okf_v25_visual_fidelity_plan.md") is False
    assert has_followup_round_marker("prompt_grok_review_signoff_workflow.md") is False
    assert has_strict_pass2_round_suffix("prompt_grok_review_signoff_workflow.md") is False

    # Genuine Pass 2..9 markers still match both helpers
    for valid in (
        "req-20261229-plan-okf-v25-root-cause-fidelity-002-signoff",
        "prompt_grok_review_spoke_wave2_v2.md",
        "prompt_grok_plan_peer_cost_leak_guards_signoff_p2.md",
        "req-demo-003",
    ):
        assert has_followup_round_marker(valid) is True, valid
        assert has_strict_pass2_round_suffix(valid) is True, valid

    # Bare trailing signoff matches follow-up discovery but not strict numeric preflight
    assert has_followup_round_marker("prompt_grok_plan_foo_signoff.md") is True
    assert has_strict_pass2_round_suffix("prompt_grok_plan_foo_signoff.md") is False


@given(
    slug=st.from_regex(r"[a-z]{2,8}(?:[-_](?:v[1-9][0-9]|[a-z]{2,6})){0,3}", fullmatch=True),
    r1_marker=st.sampled_from(["001", "v1", "r1", "p1", "pass1", "round1", "turn1", "stage1"]),
    phase=st.sampled_from(["", "_plan", "_code", "_review"]),
)
@settings(max_examples=50, derandomize=True)
def test_pbt_explicit_round1_never_triggers_followup(slug: str, r1_marker: str, phase: str) -> None:
    """PBT: Any slug ending with explicit Round-1 marker is vetoed even with mid-slug v25."""
    from ccba_harness._peer_session_discovery import (
        has_followup_round_marker,
        has_strict_pass2_round_suffix,
        is_explicit_round1_identifier,
    )

    ident = f"req-20261229-{slug}-{r1_marker}{phase}"
    assert is_explicit_round1_identifier(ident) is True
    assert has_followup_round_marker(ident) is False
    assert has_strict_pass2_round_suffix(ident) is False


def test_auto_discover_blocks_code_to_plan_and_round1_okf_v25(tmp_path: Path) -> None:
    """Q1: Fresh audit_plan okf-v25 (-001 or unnumbered) never resumes prior code_review session."""
    from ccba_harness._peer_session_discovery import _auto_discover_resume_session_id
    from ccba_harness.peer import (
        PeerPromptEnvelope,
        PeerVerdictBlock,
        PeerVerdictTelemetry,
        render_prompt_header,
        render_verdict_header,
    )

    shared_files = ["AGENTS.md", "scripts/spoke_cli.py", "scripts/validate_legal_spoke.py"]
    p_code = PeerPromptEnvelope(
        request_id="req-20261228-review-okf-v25-spoke-wave2-003",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="signoff_diff",
        subject="Code wave2 v3",
        timestamp="2026-12-28T13:03:00+07:00",
        target_files=shared_files,
        output_path="grok_review_okf_v25_spoke_wave2_v3.md",
    )
    (tmp_path / "prompt_grok_review_okf_v25_spoke_wave2_v3.md").write_text(
        render_prompt_header(p_code) + "Delta", encoding="utf-8"
    )
    v_code = PeerVerdictBlock(
        request_id=p_code.request_id,
        verdict="FINAL_ACCEPT",
        risk_score=1,
        summary="Approved",
        timestamp="2026-12-28T13:05:00+07:00",
        telemetry=PeerVerdictTelemetry(
            session_id="90de776b-2ac7-42b9-86db-f22ff2350ae7",
            primary_model="copilot-gpt-4-1",
            total_tokens=100,
        ),
    )
    (tmp_path / "grok_review_okf_v25_spoke_wave2_v3.md").write_text(
        render_verdict_header(v_code) + "\nBody", encoding="utf-8"
    )

    # 1. Exact incident: fresh audit_plan with okf-v25 and -001 -> must return None
    p_plan_r1 = PeerPromptEnvelope(
        request_id="req-20261228-plan-okf-v25-visual-fidelity-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="plan",
        profile="audit_plan",
        subject="Visual fidelity plan",
        timestamp="2026-12-28T20:27:33+07:00",
        target_files=shared_files + ["scripts/lint_visual_parity.py"],
        output_path="grok_okf_v25_visual_fidelity_plan.md",
    )
    p_plan_path = tmp_path / "prompt_grok_okf_v25_visual_fidelity_plan.md"
    p_plan_path.write_text(render_prompt_header(p_plan_r1) + "Plan", encoding="utf-8")
    assert (
        _auto_discover_resume_session_id(p_plan_path, p_plan_r1, effective_profile="audit_plan")
        is None
    )

    # 2. Even without -001, Code -> Plan direction is blocked across Tier 2 Jaccard
    p_plan_no_num = p_plan_r1.model_copy(update={"request_id": "req-20261228-plan-visual-fidelity"})
    assert (
        _auto_discover_resume_session_id(p_plan_path, p_plan_no_num, effective_profile="audit_plan")
        is None
    )


def test_narrow_signoff_sticky_and_non_reasoning_ban_runtime_and_dry_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Q1+COND-SIGNOFF-STICKY-SCOPE: Ban copilot sticky; keep Claude/Gemini sticky; block grok* only while local/copilot lead."""
    from ccba_harness._peer_failover import apply_session_sticky_affinity
    from ccba_harness.cli.commands.peer import _resolve_dry_run_chain_and_lines

    sess_root = tmp_path / "sessions"
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))

    def _seed(sid: str, model_id: str) -> None:
        sdir = sess_root / "proj" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "usage.json").write_text(
            json.dumps({"session": {"primaryModelId": model_id}}), encoding="utf-8"
        )

    sid_cop = "11111111-1111-1111-1111-111111111111"
    sid_grok = "22222222-2222-2222-2222-222222222222"
    sid_claude = "33333333-3333-3333-3333-333333333333"
    _seed(sid_cop, "copilot-gpt-4-1")
    _seed(sid_grok, "grok-4.7-build")
    _seed(sid_claude, "claude-opus-5-5-high")

    plan_cands = ["grok-4.7", "claude-opus-5-5-high", "copilot-gpt-4-1"]
    assert apply_session_sticky_affinity(
        plan_cands, sid_cop, explicit_model=False, session_root=sess_root, profile="audit_plan"
    ) == (plan_cands, None)

    sd_cands = ["local-coder", "copilot-gpt-4-1", "claude-opus-5-5-high", "grok-4.7"]
    # Grok parent on signoff_diff does NOT jump ahead of local-coder / copilot-gpt-4-1
    assert apply_session_sticky_affinity(
        sd_cands, sid_grok, explicit_model=False, session_root=sess_root, profile="signoff_diff"
    ) == (sd_cands, None)
    # Same check in --dry-run helper
    eff, _ = _resolve_dry_run_chain_and_lines(
        sd_cands, "short", False, sid_grok, cwd=tmp_path, profile="signoff_diff"
    )
    assert eff[0] == "local-coder" and eff[-1] == "grok-4.7"

    # Once local/copilot are absent (high-risk / size-guard), grok-4.7 can promote
    no_cheap = ["gemini-4-carbon-high", "grok-4.7"]
    reordered, sticky = apply_session_sticky_affinity(
        no_cheap, sid_grok, explicit_model=False, session_root=sess_root, profile="signoff_diff"
    )
    assert sticky == "grok-4.7" and reordered[0] == "grok-4.7"

    # Claude parent STILL promotes on signoff_diff
    reordered_c, sticky_c = apply_session_sticky_affinity(
        sd_cands, sid_claude, explicit_model=False, session_root=sess_root, profile="signoff_diff"
    )
    assert sticky_c == "claude-opus-5-5-high" and reordered_c[0] == "claude-opus-5-5-high"


def test_high_risk_signoff_gate_filters_non_reasoning_and_fails_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Q2+COND-HIGHRISK-LOOKUP: High-risk parent drops copilot-* on signoff_diff; normal/missing fails open."""
    from ccba_harness._peer_session_discovery import filter_high_risk_signoff_non_reasoning
    from ccba_harness.peer import (
        PeerCondition,
        PeerVerdictBlock,
        PeerVerdictTelemetry,
        render_verdict_header,
    )

    pe = tmp_path / ".md" / "peer_exchange"
    pe.mkdir(parents=True)
    sid_hr = "d4e984cb-b5c3-4030-aa04-cebc6f48e48b"
    sid_ok = "6c3b6e5c-0000-4000-8000-000000000001"
    v_hr = PeerVerdictBlock(
        request_id="req-hr-001",
        verdict="REVISE_PLAN",
        risk_score=4,
        summary="5 blocking",
        conditions=[
            PeerCondition(id=f"C{i}", description=f"err {i}", blocking=True) for i in range(5)
        ],
        telemetry=PeerVerdictTelemetry(session_id=sid_hr, primary_model="grok-4.7-build"),
    )
    (pe / "grok_hr.md").write_text(render_verdict_header(v_hr) + "\nBody", encoding="utf-8")

    v_ok = PeerVerdictBlock(
        request_id="req-ok-001",
        verdict="REVISE_PLAN",
        risk_score=4,
        summary="3 blocking",
        conditions=[
            PeerCondition(id=f"C{i}", description=f"err {i}", blocking=True) for i in range(3)
        ],
        telemetry=PeerVerdictTelemetry(session_id=sid_ok, primary_model="grok-4.7-build"),
    )
    (pe / "grok_ok.md").write_text(render_verdict_header(v_ok) + "\nBody", encoding="utf-8")

    cands = ["local-coder", "copilot-gpt-4-1", "gemini-4-carbon-high", "grok-4.7"]
    out_hr = filter_high_risk_signoff_non_reasoning(
        cands, sid_hr, profile="signoff_diff", explicit_model=False, peer_dir=pe, emit_log=True
    )
    assert "copilot-gpt-4-1" not in out_hr and out_hr[-1] == "grok-4.7"
    assert "[PEER-HIGH-RISK-SIGNOFF]" in capsys.readouterr().err

    assert (
        filter_high_risk_signoff_non_reasoning(
            cands, sid_ok, profile="signoff_diff", explicit_model=False, peer_dir=pe
        )
        == cands
    )
    # Missing parent fails open
    assert (
        filter_high_risk_signoff_non_reasoning(
            cands,
            "99999999-0000-0000-0000-000000000000",
            profile="signoff_diff",
            explicit_model=False,
            peer_dir=pe,
        )
        == cands
    )

    # COND-HIGHRISK-FIRST-MATCH: Earlier low-risk grok_a must NOT mask later high-risk grok_z for same sid
    from ccba_harness.cli.commands.peer import _resolve_dry_run_chain_and_lines

    sid_multi = "aaaaaaaa-1111-2222-3333-444444444444"
    v_low = PeerVerdictBlock(
        request_id="req-m-1",
        verdict="APPROVE_WITH_CONDITIONS",
        risk_score=2,
        summary="low",
        conditions=[],
        telemetry=PeerVerdictTelemetry(session_id=sid_multi, primary_model="grok-4.7-build"),
    )
    v_hi = PeerVerdictBlock(
        request_id="req-m-2",
        verdict="REJECT",
        risk_score=5,
        summary="high",
        conditions=[PeerCondition(id="C1", description="fatal", blocking=True)],
        telemetry=PeerVerdictTelemetry(session_id=sid_multi, primary_model="grok-4.7-build"),
    )
    (pe / "grok_a_low.md").write_text(render_verdict_header(v_low) + "\nA", encoding="utf-8")
    (pe / "grok_z_high.md").write_text(render_verdict_header(v_hi) + "\nZ", encoding="utf-8")
    out_multi = filter_high_risk_signoff_non_reasoning(
        cands, sid_multi, profile="signoff_diff", explicit_model=False, peer_dir=pe
    )
    assert "copilot-gpt-4-1" not in out_multi

    # COND-DRYRUN-DROP-LABEL: High-risk drop reported separately from Size-Guard Dropped
    eff_dr, dr_lines = _resolve_dry_run_chain_and_lines(
        cands, "short", False, sid_multi, cwd=tmp_path, profile="signoff_diff", peer_dir=pe
    )
    assert "copilot-gpt-4-1" not in eff_dr
    assert any("High-Risk Guard Dropped: copilot-gpt-4-1" in ln for ln in dr_lines)
    assert not any("Size-Guard Dropped:" in ln and "copilot-gpt-4-1" in ln for ln in dr_lines)


def test_chat_tail_synthesis_rescues_fenced_invalid_yaml_and_tool_interleaved_turns(
    tmp_path: Path,
) -> None:
    """Q2+COND-CHAT-TAIL-SPAN: Trailing fenced verdict:SIGNOFF triggers synthesis; valid YAML does not."""
    from ccba_harness._peer_watchdog import is_max_turns_exhausted

    sroot = tmp_path / "sessions"
    sid = "54c1e7c9-d01c-4abf-bd9b-0d51fa377560"
    sdir = sroot / "proj" / sid
    sdir.mkdir(parents=True)
    (sdir / "events.jsonl").write_text(
        json.dumps({"ts": "2026-12-29T02:56:57Z", "type": "turn_ended", "outcome": "completed"})
        + "\n",
        encoding="utf-8",
    )
    # Simulate > 25 tool_result lines + malformed fenced YAML containing "verdict: SIGNOFF"
    chat_lines = [json.dumps({"type": "user", "content": "Check plan"})]
    chat_lines.append(json.dumps({"type": "assistant", "content": "Inspecting files."}))
    for idx in range(25):
        chat_lines.append(json.dumps({"type": "tool_result", "content": f"line {idx}"}))
    chat_lines.append(
        json.dumps(
            {
                "type": "assistant",
                "content": "Looks good.\n```yaml\nrequest_id: req-1\nverdict: SIGNOFF\n```\n",
            }
        )
    )
    (sdir / "chat_history.jsonl").write_text("\n".join(chat_lines) + "\n", encoding="utf-8")
    assert is_max_turns_exhausted(sid, session_root=sroot) is True

    # Valid frontmatter verdict -> must NOT trigger synthesis
    valid_lines = [
        json.dumps({"type": "user", "content": "Check plan"}),
        json.dumps(
            {
                "type": "assistant",
                "content": "---\nrequest_id: req-1\nverdict: FINAL_ACCEPT\nrisk_score: 1\n"
                "conditions: []\nsummary: ok\n---\nBody\n",
            }
        ),
    ]
    (sdir / "chat_history.jsonl").write_text("\n".join(valid_lines) + "\n", encoding="utf-8")
    assert is_max_turns_exhausted(sid, session_root=sroot) is False


def test_co_review_worker_path_warning_suppression_is_thread_local(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Q3: suppress_non_canonical_path_warnings silences temp workers and restores state on exit."""
    from ccba_harness._peer_refusal_guard import (
        suppress_non_canonical_path_warnings,
        warn_non_canonical_exchange_path,
    )

    (tmp_path / ".git").mkdir()
    tmp_p = tmp_path / "tmp_worker" / "prompt_code_review.md"
    tmp_o = tmp_path / "tmp_worker" / "grok_code_review.md"
    tmp_p.parent.mkdir()
    tmp_p.write_text("x", encoding="utf-8")

    with suppress_non_canonical_path_warnings():
        assert warn_non_canonical_exchange_path(tmp_p, tmp_o, tmp_path) is False
    assert capsys.readouterr().err == ""

    # Outside context, canonical check fires normally
    assert warn_non_canonical_exchange_path(tmp_p, tmp_o, tmp_path) is True
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err


def test_superseded_prompt_pruning_requires_key_and_phase_parity(tmp_path: Path) -> None:
    """Q3+COND-SUPERSEDE-KEY: Prunes v3 superseded by v4 consensus with shared task_id; rejects stem-only & cross-phase."""
    from ccba_harness._peer_sync import compute_pending_queues, scan_peer_exchange
    from ccba_harness.peer import PeerPromptEnvelope, render_prompt_header

    pe = tmp_path / ".md" / "peer_exchange"
    pe.mkdir(parents=True)

    # 1. Superseded v3 prompt + answered v4 consensus (verdict lacks top-level task_id; paired prompt has it)
    p3 = PeerPromptEnvelope(
        request_id="req-20261228-review-okf-v25-hub-wave1-003",
        conversation_id="conv-1",
        task_id="okf-v25-hub-wave1-post-impl",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="code_review",
        subject="Pass 3",
        timestamp="2026-12-28T05:31:00Z",
        output_path=".md/peer_exchange/grok_review_okf_v25_hub_wave1_v3.md",
    )
    p4 = p3.model_copy(
        update={
            "request_id": "req-20261228-review-okf-v25-hub-wave1-004",
            "timestamp": "2026-12-28T05:38:00Z",
            "output_path": ".md/peer_exchange/verdict_okf_v25_hub_wave1_v4.md",
        }
    )
    f_p3 = pe / "prompt_grok_review_okf_v25_hub_wave1_v3.md"
    f_p4 = pe / "prompt_grok_review_okf_v25_hub_wave1_v4.md"
    f_v4 = pe / "verdict_okf_v25_hub_wave1_v4.md"
    f_p3.write_text(render_prompt_header(p3) + "P3", encoding="utf-8")
    f_p4.write_text(render_prompt_header(p4) + "P4", encoding="utf-8")
    f_v4.write_text(
        "---\nrequest_id: req-20261228-review-okf-v25-hub-wave1-004\nverdict: APPROVE\n"
        "risk_score: 2\ntimestamp: '2026-12-28T05:39:30+00:00'\nconditions: []\nsummary: ok\n---\nBody\n",
        encoding="utf-8",
    )
    os.utime(f_p3, (1700000100, 1700000100))
    os.utime(f_p4, (1700000200, 1700000200))
    os.utime(f_v4, (1700000300, 1700000300))

    # 2. Independent prompt sharing stem only (different conv & task_id) MUST stay pending
    p_other = PeerPromptEnvelope(
        request_id="req-20261228-review-okf-v25-hub-wave1-999",
        conversation_id="conv-other",
        task_id="other-task",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="code_review",
        subject="Other",
        timestamp="2026-12-28T05:32:00Z",
        output_path=".md/peer_exchange/grok_review_other.md",
    )
    f_other = pe / "prompt_grok_review_okf_v25_hub_wave1_other.md"
    f_other.write_text(render_prompt_header(p_other) + "Other", encoding="utf-8")
    os.utime(f_other, (1700000150, 1700000150))

    # 3. Cross-phase prompt (Plan) sharing task_id with Code verdict MUST stay pending
    p_plan = p3.model_copy(
        update={
            "request_id": "req-20261228-plan-okf-v25-hub-wave1-001",
            "request_type": "plan",
            "profile": "audit_plan",
            "timestamp": "2026-12-28T05:30:00Z",
            "output_path": ".md/peer_exchange/grok_plan_other.md",
        }
    )
    f_plan = pe / "prompt_grok_plan_okf_v25_hub_wave1.md"
    f_plan.write_text(render_prompt_header(p_plan) + "Plan", encoding="utf-8")
    os.utime(f_plan, (1700000050, 1700000050))

    _, _, reg = scan_peer_exchange(pe, {})
    dropped: list[str] = []
    _, pending_grok = compute_pending_queues(reg, now_ts=1700000400, stale_dropped_out=dropped)
    assert f_p3.name in dropped
    assert f_p3.name not in pending_grok
    assert f_other.name in pending_grok
    assert f_plan.name in pending_grok
