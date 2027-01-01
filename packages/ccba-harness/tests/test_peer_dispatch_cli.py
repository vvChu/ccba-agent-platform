"""packages/ccba-harness/tests/test_peer_dispatch_cli.py - Unit tests for peer-dispatch CLI.

Validates Level-2 peer dispatch flags, dry-run output, and error handling (ADR-0063).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ccba_harness.cli import main, run_peer_dispatch_cli
from ccba_harness.peer import PeerPromptEnvelope, render_prompt_header


def test_peer_dispatch_missing_prompt_fails(capsys):
    ret = run_peer_dispatch_cli(["--prompt-file", "/non/existent/prompt.md"])
    assert ret == 1
    err = capsys.readouterr().err
    assert "[FAIL] Prompt file not found" in err


def test_peer_dispatch_dry_run_with_profile(tmp_path, capsys):
    prompt = tmp_path / "prompt_test.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Dry run test",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "agentic_code",
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Profile: agentic_code" in out
    assert "[DRY-RUN] Model: claude-sonnet-5-5-high" in out
    assert (
        "[DRY-RUN] Fallback Chain: claude-sonnet-5-5-high -> claude-opus-5-5-high -> local-coder"
        in out
    )
    assert "[DRY-RUN] Max Turns: 8" in out
    assert "--max-turns 8" in out


def test_peer_dispatch_dry_run_with_tier_local(tmp_path, capsys):
    prompt = tmp_path / "prompt_test.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-002",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Tier Local Test",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--tier",
            "local",
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Model: local-coder" in out


def test_main_fast_dispatch_peer_dispatch(tmp_path, capsys):
    prompt = tmp_path / "prompt_test.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-003",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Fast Dispatch Test",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    ret = main(["peer-dispatch", "--prompt-file", str(prompt), "--dry-run"])
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Command:" in out


def test_scripts_peer_dispatch_delegation(tmp_path, capsys):
    from scripts.peer_dispatch import main as script_main

    prompt = tmp_path / "prompt_test.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-004",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Script Delegation Test",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    ret = script_main(["--prompt-file", str(prompt), "--dry-run"])
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Command:" in out


def test_peer_dispatch_dry_run_with_audit_direct_and_no_tools(tmp_path, capsys):
    prompt = tmp_path / "prompt_direct.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-005",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Audit Direct Test",
        timestamp="2026-10-07T21:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    # 1. Profile audit_direct
    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "audit_direct",
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Profile: audit_direct" in out
    assert "[DRY-RUN] Max Turns: 3" in out
    assert "--deny *" in out

    # 2. Flag --no-tools with arch_audit (should override tools and cap max-turns to 3)
    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "arch_audit",
            "--no-tools",
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Profile: arch_audit" in out
    assert "[DRY-RUN] Max Turns: 3" in out
    assert "--deny *" in out


def test_peer_dispatch_cli_deep_spec_audit_and_signoff_diff_resume(tmp_path, capsys):
    prompt = tmp_path / "prompt_signoff.md"
    envelope = PeerPromptEnvelope(
        request_id="req-cli-005",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Signoff Diff Test",
        timestamp="2026-10-17T20:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            "01a148d0-ac92-7ef2-a970-efb8c8fe1aed",
            "--fork-session",
            "--dry-run",
        ]
    )
    assert ret == 0
    captured = capsys.readouterr()
    out = captured.out
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" in captured.err
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" not in out
    assert "[DRY-RUN] Profile: signoff_diff" in out
    assert "[DRY-RUN] Max Turns: 4" in out
    assert "--output-format json" in out
    assert "--resume 01a148d0-ac92-7ef2-a970-efb8c8fe1aed --fork-session" in out
    assert "--verbatim" in out
    assert "--disable-web-search" in out

    # Control: signoff_diff --resume --dry-run WITH triage tag emits no warning
    prompt_ok = tmp_path / "prompt_signoff_tagged.md"
    prompt_ok.write_text(
        render_prompt_header(envelope) + "| C1 | [ADOPT_AS_IS] | Verified at peer.py:1 |\n",
        encoding="utf-8",
    )
    ret_ok = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt_ok),
            "--profile",
            "signoff_diff",
            "--resume",
            "01a148d0-ac92-7ef2-a970-efb8c8fe1aed",
            "--dry-run",
        ]
    )
    assert ret_ok == 0
    captured_ok = capsys.readouterr()
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" not in captured_ok.err
    assert "[DRY-RUN] Profile: signoff_diff" in captured_ok.out


def test_peer_dispatch_default_spec_lockdown_and_summary_output(tmp_path, monkeypatch, capsys):
    prompt = tmp_path / "prompt_no_profile.md"
    envelope = PeerPromptEnvelope(
        request_id="req-cli-default-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="discuss",
        subject="Default Spec Lockdown Test",
        timestamp="2026-10-18T18:50:00+07:00",
        output_path="grok_no_profile.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    # 1. Dry-run without profile should enforce DEFAULT_GROK_SPEC read-only lockdown
    ret_dry = run_peer_dispatch_cli(["--prompt-file", str(prompt), "--dry-run"])
    assert ret_dry == 0
    out_dry = capsys.readouterr().out
    assert "--verbatim" in out_dry
    assert "--disable-web-search" in out_dry
    assert "--tools read_file,grep,list_dir" in out_dry

    # 2. Live execution prints [PEER-SUMMARY] line with Verdict, Risk, Blocking Conditions, Session ID
    out_file = tmp_path / "grok_no_profile.md"
    out_file.write_text(
        "---\nrequest_id: req-cli-default-001\nverdict: APPROVE_WITH_CONDITIONS\nrisk_score: 2\n"
        "conditions:\n  - id: COND-01\n    description: Check A\n    blocking: true\n"
        "telemetry:\n  session_id: sess-sum-123\n  primary_model: grok-4.7\n"
        "  input_tokens: 100\n  output_tokens: 50\n  total_tokens: 150\n---\n# Done\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("ccba_harness.peer.invoke_grok_cli", lambda **kw: True)
    ret_live = run_peer_dispatch_cli(["--prompt-file", str(prompt)])
    assert ret_live == 0
    out_live = capsys.readouterr().out
    assert "[OK] Peer dispatch completed successfully with valid verdict." in out_live
    assert (
        "[PEER-SUMMARY] Verdict: APPROVE_WITH_CONDITIONS | Risk: 2 | Blocking Conditions: 1 | Session ID: sess-sum-123 | Advisory Conditions: 0"
        in out_live
    )
    assert "[TRIAGE-GATE §20.3] 1 blocking + 0 advisory condition(s)" in out_live

    # 3. Clean zero-condition verdict suppresses [TRIAGE-GATE §20.3] line
    out_file.write_text(
        "---\nrequest_id: req-cli-default-001\nverdict: APPROVE\nrisk_score: 1\n"
        "conditions: []\ntelemetry:\n  session_id: sess-sum-clean\n  primary_model: grok-4.7\n"
        "  input_tokens: 100\n  output_tokens: 50\n  total_tokens: 150\n---\n# Done\n",
        encoding="utf-8",
    )
    assert run_peer_dispatch_cli(["--prompt-file", str(prompt)]) == 0
    out_clean = capsys.readouterr().out
    assert (
        "Blocking Conditions: 0 | Session ID: sess-sum-clean | Advisory Conditions: 0" in out_clean
    )
    assert "[TRIAGE-GATE §20.3]" not in out_clean


def test_parse_envelope_tolerant_normalization_and_reverify_suffix(tmp_path):
    """Validates tolerant frontmatter normalization and -reverify/-signoff suffix session discovery."""
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options
    from ccba_harness.peer import (
        PROFILE_SPECS,
        PeerVerdictBlock,
        PeerVerdictTelemetry,
        parse_envelope_from_md,
        render_verdict_header,
    )

    raw_md = (
        "---\n"
        "task_id: req-20261108-ai-eos-ch08-v2-reverify\n"
        "task_type: architectural_and_editorial_review\n"
        "question: Final re-verification for Chapter 8\n"
        "session_id: sess-stage1\n"
        "stage: 3\n"
        "schema_version: '1.0'\n"
        "issue_ref: '#108'\n"
        "---\n# Body\n"
    )
    prompt_p = tmp_path / "prompt_grok_review_chuong_8_v2_reverify.md"
    env = parse_envelope_from_md(raw_md, prompt_path=prompt_p)
    assert env is not None
    assert env.request_id == "req-20261108-ai-eos-ch08-v2-reverify"
    assert env.from_agent == "antigravity"
    assert env.to_agent == "grok"
    assert env.request_type == "review"
    assert env.subject == "Final re-verification for Chapter 8"
    assert env.resume_session_id == "sess-stage1"
    assert env.fork_session is True
    assert env.output_path == "grok_review_chuong_8_v2_reverify.md"

    # Verify -v2-reverify auto-discovers session from -v2 verdict when resume_session_id is omitted
    v2_verdict = PeerVerdictBlock(
        request_id="req-20261108-ai-eos-ch08-v2",
        verdict="APPROVE_WITH_CONDITIONS",
        summary="v2 review",
        telemetry=PeerVerdictTelemetry(
            session_id="sess-ch08-v2",
            primary_model="grok-4.7",
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
            turn_count=2,
            cost_usd=0.01,
        ),
    )
    (tmp_path / "grok_review_chuong_8_v2.md").write_text(
        render_verdict_header(v2_verdict) + "\n# V2", encoding="utf-8"
    )
    raw_reverify = (
        "---\n"
        "request_id: req-20261108-ai-eos-ch08-v2-reverify\n"
        "request_type: signoff\n"
        "chapter: Chapter 8 Reverify\n"
        "---\nShort delta\n"
    )
    prompt_p.write_text(raw_reverify, encoding="utf-8")
    env_rev = parse_envelope_from_md(raw_reverify, prompt_path=prompt_p)
    assert env_rev is not None
    assert env_rev.request_type == "review"
    opts = _resolve_grok_profile_options(
        PROFILE_SPECS["audit_direct"], env_rev, None, None, False, None, None, prompt_p
    )
    assert opts["resume_session_id"] == "sess-ch08-v2"

    # Verify historical transcript edge cases: sender/recipient/context_files, dict source_documents, profile alias
    raw_edge = (
        "---\n"
        "id: req-review-pr-576\n"
        "sender: antigravity\n"
        "recipient: grok\n"
        "type: ARCHITECTURE_REVIEW\n"
        "profile: code_audit\n"
        "source_documents:\n"
        "  - path: tools/eos/drift.py\n"
        "    role: drift validator\n"
        "---\nBody\n"
    )
    env_edge = parse_envelope_from_md(raw_edge, prompt_path=tmp_path / "prompt_grok_pr_576.md")
    assert env_edge is not None
    assert env_edge.request_id == "req-review-pr-576"
    assert env_edge.from_agent == "antigravity"
    assert env_edge.to_agent == "grok"
    assert env_edge.request_type == "review"
    assert env_edge.profile == "code_review"
    assert env_edge.source_documents == ["tools/eos/drift.py"]


def test_peer_dispatch_output_file_flag_and_preflight_envelope_error(tmp_path, capsys):
    """Validates -o/--output-file flag and [PREFLIGHT-ENVELOPE-ERROR] diagnostic on missing frontmatter."""
    from ccba_harness.peer import invoke_grok_cli

    bad_prompt = tmp_path / "prompt_no_frontmatter.md"
    bad_prompt.write_text("# Just markdown without YAML frontmatter\n", encoding="utf-8")
    assert invoke_grok_cli(bad_prompt) is False
    err = capsys.readouterr().err
    assert "[PREFLIGHT-ENVELOPE-ERROR]" in err
    assert "prompt_no_frontmatter.md" in err

    valid_prompt = tmp_path / "prompt_custom_out.md"
    valid_prompt.write_text(
        "---\nrequest_id: req-out-flag\nsubject: Custom out\n---\nBody\n",
        encoding="utf-8",
    )
    custom_out = tmp_path / "custom_verdict.md"
    ret = run_peer_dispatch_cli(
        ["--prompt-file", str(valid_prompt), "-o", str(custom_out), "--dry-run"]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert f"[DRY-RUN] Expected Output: {custom_out.resolve()}" in out


def test_peer_dispatch_cli_flag_aliases_and_minimal_frontmatter(tmp_path, capsys):
    """Validates -p/--prompt, --output/--response-file, --session-id/--session aliases and minimal frontmatter."""
    from ccba_harness.peer import parse_envelope_from_md, scan_peer_exchange

    min_prompt = tmp_path / "prompt_grok_wave3_signoff.md"
    min_prompt.write_text(
        "---\n"
        "author: antigravity\n"
        "target: grok\n"
        "request_type: signoff\n"
        "wave: Wave 3 Architecture Sign-Off\n"
        "session_id: 162a3e2c-9415-4a41-a219-f27a1d88bc2f\n"
        "target_scope:\n"
        "  - packages/ccba-harness/src/ccba_harness/peer.py\n"
        "---\nBody\n",
        encoding="utf-8",
    )
    env = parse_envelope_from_md(min_prompt.read_text(encoding="utf-8"), prompt_path=min_prompt)
    assert env is not None
    assert env.request_id == "prompt_grok_wave3_signoff"
    assert env.from_agent == "antigravity"
    assert env.to_agent == "grok"
    assert env.subject == "Wave 3 Architecture Sign-Off"
    assert env.resume_session_id == "162a3e2c-9415-4a41-a219-f27a1d88bc2f"
    assert env.target_files == ["packages/ccba-harness/src/ccba_harness/peer.py"]

    # scan_peer_exchange passes prompt_path=path so minimal frontmatter without request_id is parsed
    _, _, reg = scan_peer_exchange(tmp_path, {})
    assert reg["prompt_grok_wave3_signoff.md"]["envelope"] is not None

    out_path = tmp_path / "response_grok_wave3_signoff.md"
    ret = run_peer_dispatch_cli(
        [
            "-p",
            str(min_prompt),
            "--output",
            str(out_path),
            "--session-id",
            "162a3e2c-9415-4a41-a219-f27a1d88bc2f",
            "--profile",
            "signoff_diff",
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert f"[DRY-RUN] Expected Output: {out_path.resolve()}" in out
    assert "--resume 162a3e2c-9415-4a41-a219-f27a1d88bc2f" in out

    # Verify fenced ```yaml PeerVerdictBlock / peer_verdict unwrapping without --- delimiters
    from ccba_harness.peer import parse_verdict_from_md

    fenced_verdict = (
        "Preamble text before code fence.```yaml\n"
        "PeerVerdictBlock:\n"
        "  request_id: req-fenced-01\n"
        "  verdict: APPROVE_WITH_CONDITIONS\n"
        "  risk_score: 6\n"
        "  summary: Fenced YAML verdict\n"
        "telemetry:\n"
        "  session_id: sess-fenced-01\n"
        "  primary_model: grok-4.7\n"
        "```\n# Detailed Analysis\n"
    )
    vb = parse_verdict_from_md(fenced_verdict)
    assert vb is not None
    assert vb.request_id == "req-fenced-01"
    assert vb.verdict == "APPROVE_WITH_CONDITIONS"
    assert vb.risk_score == 3
    assert vb.telemetry is not None and vb.telemetry.session_id == "sess-fenced-01"


def test_peer_dispatch_envelope_lineage_metadata(tmp_path):
    """Validates lineage metadata fields, slug/tag sanitization, session alias preservation, and extra key rejection (COND-09)."""
    from pydantic import ValidationError

    from ccba_harness.peer import PeerPromptEnvelope, parse_envelope_from_md, render_prompt_header

    prompt_file = tmp_path / "prompt_grok_lineage_test.md"
    raw_md = (
        "---\n"
        "request_id: req-lineage-01\n"
        "conversation_id: '0cbb4d3f-ee28-4985-8f9c-8cdea58eb14c'\n"
        "task_id: 'task-721'\n"
        "spoke_name: '/home/vvc/ccba/vvc-second-brain/'\n"
        "tags:\n"
        "  - spoke-sync\n"
        "  - peer-coordination\n"
        "  - 'tag_with_length_greater_than_forty_characters_must_be_truncated_properly'\n"
        "from_agent: antigravity\n"
        "to_agent: grok\n"
        "request_type: plan\n"
        "profile: arch_audit\n"
        "subject: Lineage Metadata Verification\n"
        "session_id: '24e26e37-4064-409c-93da-09d4c76b8653'\n"
        "---\n"
        "# Body\n"
    )
    prompt_file.write_text(raw_md, encoding="utf-8")
    env = parse_envelope_from_md(raw_md, prompt_path=prompt_file)
    assert env is not None
    assert env.request_id == "req-lineage-01"
    assert env.conversation_id == "0cbb4d3f-ee28-4985-8f9c-8cdea58eb14c"
    assert env.task_id == "task-721"
    assert env.spoke_name == "vvc-second-brain"
    assert len(env.tags) == 3
    assert len(env.tags[2]) <= 40
    # session_id must alias to resume_session_id without being swallowed
    assert env.resume_session_id == "24e26e37-4064-409c-93da-09d4c76b8653"

    # Verify round-trip serialization via render_prompt_header
    rendered = render_prompt_header(env)
    assert "conversation_id: 0cbb4d3f-ee28-4985-8f9c-8cdea58eb14c" in rendered
    assert "task_id: task-721" in rendered
    assert "spoke_name: vvc-second-brain" in rendered
    assert "spoke-sync" in rendered

    # Verify direct model_validate still strictly rejects unknown keys (extra='forbid')
    with pytest.raises(ValidationError):
        PeerPromptEnvelope.model_validate(
            {
                "request_id": "r",
                "from_agent": "antigravity",
                "to_agent": "grok",
                "request_type": "plan",
                "subject": "s",
                "timestamp": "t",
                "output_path": "o",
                "arbitrary_unknown_key": "not_allowed",
            }
        )


def test_peer_dispatch_dry_run_displays_cooldown_and_size_guard(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify --dry-run displays Size-Guard Dropped, Active Cooldowns, and Effective Chain (COND-05)."""
    from ccba_harness._peer_failover import record_quota_cooldown

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", "50")
    record_quota_cooldown("grok-4.7", "429 rate limit")

    prompt = tmp_path / "prompt_dry_filters.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-filters-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="audit",
        subject="Dry run filters",
        timestamp="2026-11-29T16:00:00+07:00",
        output_path="out.md",
    )
    prompt.write_text(render_prompt_header(envelope) + ("A" * 120), encoding="utf-8")

    ret = run_peer_dispatch_cli(
        ["--prompt-file", str(prompt), "--profile", "audit_plan", "--dry-run"]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped: local-coder" in out
    assert "[DRY-RUN] Active Cooldowns: grok-4.7" in out
    assert (
        "[DRY-RUN] Effective Chain: claude-opus-5-5-high -> apikeyfun-claude-opus-5-5 "
        "-> gemini-4-carbon-high -> copilot-gpt-4-1" in out
    )

    # Explicit --model bypasses both filters and omits filter lines
    ret_exp = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "audit_plan",
            "--model",
            "grok-4.7",
            "--dry-run",
        ]
    )
    assert ret_exp == 0
    out_exp = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped:" not in out_exp
    assert "[DRY-RUN] Active Cooldowns:" not in out_exp
    assert "[DRY-RUN] Effective Chain:" not in out_exp


def test_peer_dispatch_dry_run_aligns_model_and_command_with_session_sticky(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify COND-02: --dry-run aligns Model, Session-Sticky, Effective Chain, and Command on resume."""
    import json

    sess_root = tmp_path / "sessions"
    sid = "77777777-7777-7777-7777-777777777777"
    (sdir := sess_root / "proj" / sid).mkdir(parents=True)
    (sdir / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "claude-opus-5-5-high"}}), encoding="utf-8"
    )
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd_empty.json"))

    prompt = tmp_path / "prompt_sticky_dry.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-sticky-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="verify",
        profile="signoff_diff",
        subject="Dry run sticky",
        timestamp="2026-12-01T08:10:00+07:00",
        output_path="out_sticky.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Delta\n", encoding="utf-8")

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            sid,
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Model: claude-opus-5-5-high" in out
    assert "[DRY-RUN] Session-Sticky: claude-opus-5-5-high (resumed 77777777)" in out
    assert (
        "[DRY-RUN] Effective Chain: claude-opus-5-5-high -> local-coder "
        "-> copilot-gpt-4-1 -> apikeyfun-claude-opus-5-5" in out
    )
    assert "-m claude-opus-5-5-high" in out

    # Explicit --model still bypasses sticky and omits filter lines
    ret_exp = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            sid,
            "--model",
            "grok-4.7",
            "--dry-run",
        ]
    )
    assert ret_exp == 0
    out_exp = capsys.readouterr().out
    assert "[DRY-RUN] Model: grok-4.7" in out_exp
    assert "[DRY-RUN] Session-Sticky:" not in out_exp
    assert "[DRY-RUN] Effective Chain:" not in out_exp


def test_peer_dispatch_dry_run_same_tier3_sticky_and_tier12_recovery(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify signoff_diff sticks to Tier-3 parent on Tier 1-2 cooldown and recovers when cleared."""
    import json

    from ccba_harness._peer_failover import record_quota_cooldown

    sess_root = tmp_path / "sessions"
    sid = "99999999-9999-9999-9999-999999999999"
    (sdir := sess_root / "proj" / sid).mkdir(parents=True)
    (sdir / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "gemini-4-hydrogen-xhigh"}}), encoding="utf-8"
    )
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))

    cd_both = tmp_path / "cd_both.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_both))
    record_quota_cooldown("local-coder", "503 local_overloaded")
    record_quota_cooldown("copilot-gpt-4-1", "429 rate_limit")
    record_quota_cooldown("claude-opus-5-5-high", "stop_reason=refusal")
    record_quota_cooldown("apikeyfun-claude-opus-5-5", "INSUFFICIENT_BALANCE")

    prompt = tmp_path / "prompt_tier3_sticky.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-tier3-sticky-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="verify",
        profile="signoff_diff",
        subject="Dry run Tier-3 sticky",
        timestamp="2026-12-13T06:25:00+07:00",
        output_path="out_tier3_sticky.md",
    )
    prompt.write_text(render_prompt_header(envelope) + "Delta\n", encoding="utf-8")

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            sid,
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Model: gemini-4-hydrogen-xhigh" in out
    assert "[DRY-RUN] Session-Sticky: gemini-4-hydrogen-xhigh (resumed 99999999)" in out
    assert "[DRY-RUN] Effective Chain: gemini-4-hydrogen-xhigh -> gemini-4-carbon-high" in out

    # Clearing local-coder cooldown recovers directly to Tier 1 without sticking to gemini-*
    cd_opus_only = tmp_path / "cd_opus_only.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_opus_only))
    record_quota_cooldown("claude-opus-5-5-high", "stop_reason=refusal")

    ret_rec = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            sid,
            "--dry-run",
        ]
    )
    assert ret_rec == 0
    out_rec = capsys.readouterr().out
    assert "[DRY-RUN] Model: local-coder" in out_rec
    assert "[DRY-RUN] Session-Sticky:" not in out_rec


def test_peer_dispatch_dry_run_drops_local_coder_on_large_resume_session(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify signoff_diff --resume --dry-run drops local-coder when parent session exceeds 56K tokens."""
    import json

    sess_root = tmp_path / "sessions"
    sid = "88888888-8888-8888-8888-888888888888"
    (sdir := sess_root / "proj" / sid).mkdir(parents=True)
    (sdir / "usage.json").write_text(
        json.dumps(
            {
                "session": {"primaryModelId": "gemini-4-carbon-high"},
                "turns": [{"inputTokens": 169870, "outputTokens": 22289, "modelCalls": 1}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd_empty.json"))
    monkeypatch.delenv("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", raising=False)

    prompt = tmp_path / "prompt_large_resume.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-resume-guard-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="verify",
        profile="signoff_diff",
        subject="Dry run resume size guard",
        timestamp="2026-12-02T13:50:00+07:00",
        output_path="out_resume_guard.md",
    )
    prompt.write_text(
        render_prompt_header(envelope) + "| C1 | [ADOPT_AS_IS] | Verified |\n", encoding="utf-8"
    )

    ret = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--resume",
            sid,
            "--dry-run",
        ]
    )
    assert ret == 0
    out = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped: local-coder" in out
    assert "[DRY-RUN] Model: copilot-gpt-4-1" in out
    assert (
        "[DRY-RUN] Effective Chain: copilot-gpt-4-1 -> claude-opus-5-5-high -> "
        "apikeyfun-claude-opus-5-5 -> gemini-4-carbon-high -> gemini-4-hydrogen-xhigh" in out
    )


def test_signoff_diff_does_not_sticky_promote_grok_parent_and_allows_explicit_override(
    tmp_path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify signoff_diff stays on $0 tier when resuming a grok-4.7-build parent unless --model grok-4.7."""
    import json

    sess_root = tmp_path / "sessions"
    sid_small = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    (d_small := sess_root / "proj" / sid_small).mkdir(parents=True)
    (d_small / "usage.json").write_text(
        json.dumps(
            {
                "session": {"primaryModelId": "grok-4.7-build"},
                "turns": [{"inputTokens": 30000, "outputTokens": 2000, "modelCalls": 1}],
            }
        ),
        encoding="utf-8",
    )
    sid_large = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    (d_large := sess_root / "proj" / sid_large).mkdir(parents=True)
    (d_large / "usage.json").write_text(
        json.dumps(
            {
                "session": {"primaryModelId": "grok-4.7-build"},
                "turns": [{"inputTokens": 90000, "outputTokens": 4000, "modelCalls": 1}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd_empty.json"))
    monkeypatch.delenv("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", raising=False)

    prompt = tmp_path / "prompt_grok_parent_signoff.md"
    envelope = PeerPromptEnvelope(
        request_id="req-dry-grok-parent-signoff-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="verify",
        profile="signoff_diff",
        subject="Signoff from grok parent",
        timestamp="2026-12-27T19:15:00+07:00",
        output_path="out_grok_parent_signoff.md",
    )
    prompt.write_text(
        render_prompt_header(envelope) + "| C1 | [ADOPT_AS_IS] | Verified |\n", encoding="utf-8"
    )

    assert (
        run_peer_dispatch_cli(
            [
                "--prompt-file",
                str(prompt),
                "--profile",
                "signoff_diff",
                "--resume",
                sid_small,
                "--dry-run",
            ]
        )
        == 0
    )
    out_small = capsys.readouterr().out
    assert "[DRY-RUN] Model: local-coder" in out_small
    assert "[DRY-RUN] Session-Sticky:" not in out_small

    assert (
        run_peer_dispatch_cli(
            [
                "--prompt-file",
                str(prompt),
                "--profile",
                "signoff_diff",
                "--resume",
                sid_large,
                "--dry-run",
            ]
        )
        == 0
    )
    out_large = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped: local-coder" in out_large
    assert "[DRY-RUN] Model: copilot-gpt-4-1" in out_large
    assert "[DRY-RUN] Session-Sticky:" not in out_large

    assert (
        run_peer_dispatch_cli(
            [
                "--prompt-file",
                str(prompt),
                "--profile",
                "signoff_diff",
                "--resume",
                sid_large,
                "--model",
                "grok-4.7",
                "--dry-run",
            ]
        )
        == 0
    )
    assert "[DRY-RUN] Model: grok-4.7" in capsys.readouterr().out


def test_peer_dispatch_root_validation_and_relative_paths(tmp_path, capsys) -> None:
    """Verify --root fails closed when invalid and resolves relative prompt/output paths."""
    rc_bad = run_peer_dispatch_cli(
        ["--prompt-file", "p.md", "--root", str(tmp_path / "missing_dir")]
    )
    assert rc_bad == 1
    assert "[FAIL] Workspace root not found" in capsys.readouterr().err

    repo = tmp_path / "other_spoke"
    pe_dir = repo / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = pe_dir / "prompt_grok_rel.md"
    env = PeerPromptEnvelope(
        request_id="req-root-rel-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="plan",
        profile="audit_plan",
        subject="Relative Root Dry Run",
        timestamp="2026-12-02T21:40:00+07:00",
        output_path=".md/peer_exchange/grok_rel.md",
    )
    prompt.write_text(render_prompt_header(env) + "Plan body", encoding="utf-8")

    rc_ok = run_peer_dispatch_cli(
        [
            "--prompt-file",
            ".md/peer_exchange/prompt_grok_rel.md",
            "-o",
            ".md/peer_exchange/custom_out.md",
            "--root",
            str(repo),
            "--dry-run",
        ]
    )
    assert rc_ok == 0
    out = capsys.readouterr().out
    assert f"[DRY-RUN] Working Dir: {repo.resolve()}" in out
    assert f"[DRY-RUN] Expected Output: {(pe_dir / 'custom_out.md').resolve()}" in out

    # Infer workspace root automatically when --root is omitted and prompt is in .md/peer_exchange/
    rc_inferred = run_peer_dispatch_cli(["--prompt-file", str(prompt), "--dry-run"])
    assert rc_inferred == 0
    assert f"[DRY-RUN] Working Dir: {repo.resolve()}" in capsys.readouterr().out


def test_invoke_grok_cli_propagates_cwd_to_popen(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Popen receives cwd from explicit workspace_root or inferred repo, and omits it otherwise."""
    import subprocess
    from unittest.mock import MagicMock

    from ccba_harness import peer as peer_mod

    seen_cwds: list[str | None] = []

    def fake_popen(cmd, **kwargs):
        seen_cwds.append(kwargs.get("cwd"))
        proc = MagicMock()
        proc.poll.return_value = 0
        proc.returncode = 0
        out = kwargs["stdout"]
        out.write("---\nrequest_id: req-cwd-001\nverdict: APPROVE\nsummary: ok\n---\nOK\n")
        out.flush()
        return proc

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(peer_mod, "extract_grok_session_telemetry", lambda *a, **k: None)
    monkeypatch.setenv("CCBA_PEER_IGNORE_COOLDOWN", "1")

    repo = tmp_path / "spoke_repo"
    pe_dir = repo / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt_pe = pe_dir / "prompt_grok_cwd.md"
    env = PeerPromptEnvelope(
        request_id="req-cwd-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        profile="audit_direct",
        subject="CWD test",
        timestamp="2026-12-02T21:40:00+07:00",
        output_path=".md/peer_exchange/grok_cwd.md",
    )
    prompt_pe.write_text(render_prompt_header(env) + "Body", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt_pe, model="grok-4.7") is True
    assert seen_cwds == [str(repo.resolve())]

    # Prompt outside .md/peer_exchange/ with workspace_root=None omits cwd for backward compat
    flat_dir = tmp_path / "flat"
    flat_dir.mkdir()
    prompt_flat = flat_dir / "prompt_flat.md"
    prompt_flat.write_text(render_prompt_header(env) + "Body", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt_flat, model="grok-4.7") is True
    assert seen_cwds == [str(repo.resolve()), None]

    # Explicit workspace_root overrides flat prompt path
    explicit_dir = tmp_path / "explicit_root"
    explicit_dir.mkdir()
    assert (
        peer_mod.invoke_grok_cli(prompt_flat, model="grok-4.7", workspace_root=explicit_dir) is True
    )
    assert seen_cwds == [str(repo.resolve()), None, str(explicit_dir.resolve())]


def test_dry_run_target_files_and_signoff_parity_for_dispatch_and_co_review(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify --dry-run passes target_files & profile to size guard across dispatch & co-review."""
    from ccba_harness.cli.commands.peer import run_peer_co_review_cli

    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / ".ccba_quota_cooldown.json"))
    repo = tmp_path / "repo"
    pe = repo / ".md" / "peer_exchange"
    pe.mkdir(parents=True)
    (repo / "huge.py").write_bytes(b"x" * 385_000)

    prompt = pe / "prompt_grok_target_parity.md"
    env = PeerPromptEnvelope(
        request_id="req-target-parity-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Target parity",
        timestamp="2026-12-31T11:30:00+07:00",
        output_path=".md/peer_exchange/grok_target_parity.md",
        target_files=["huge.py"],
    )
    prompt.write_text(render_prompt_header(env) + "Review body", encoding="utf-8")

    # 1. code_review --dry-run drops local-coder when target_files > 384,000 B
    rc_cr = run_peer_dispatch_cli(
        ["--prompt-file", str(prompt), "--profile", "code_review", "--root", str(repo), "--dry-run"]
    )
    assert rc_cr == 0
    out_cr = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped: local-coder" in out_cr

    # 2. signoff_diff --dry-run exempts target_files and keeps local-coder first
    rc_sd = run_peer_dispatch_cli(
        [
            "--prompt-file",
            str(prompt),
            "--profile",
            "signoff_diff",
            "--root",
            str(repo),
            "--dry-run",
        ]
    )
    assert rc_sd == 0
    out_sd = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped:" not in out_sd
    assert "[DRY-RUN] Model: local-coder" in out_sd

    # 3. peer-co-review --dry-run also drops local-coder when target_files > 384,000 B
    rc_co = run_peer_co_review_cli(["--prompt-file", str(prompt), "--root", str(repo), "--dry-run"])
    assert rc_co == 0
    out_co = capsys.readouterr().out
    assert "[DRY-RUN] Size-Guard Dropped: local-coder" in out_co
