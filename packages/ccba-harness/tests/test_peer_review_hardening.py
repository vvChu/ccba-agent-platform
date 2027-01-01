"""Regression tests for Peer Review Hardening (F1-F6)."""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest


def test_f1_no_import_cycle_between_refusal_guard_and_failover() -> None:
    """F1: Importing _peer_refusal_guard and _peer_failover in either order must not cycle."""
    for first, second in (
        ("ccba_harness._peer_refusal_guard", "ccba_harness._peer_failover"),
        ("ccba_harness._peer_failover", "ccba_harness._peer_refusal_guard"),
    ):
        proc = subprocess.run(
            [sys.executable, "-c", f"import {first}; import {second}"],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Import cycle for ({first}, {second}): {proc.stderr}"

    from ccba_harness._peer_failover import DEFAULT_STDERR_SNIPPET_MAX_CHARS

    assert DEFAULT_STDERR_SNIPPET_MAX_CHARS == 240


def _write_verdict_md(
    path: Path,
    *,
    request_id: str,
    session_id: str | None = "sess-parent-1",
    model: str = "grok-4.7",
) -> None:
    telem = (
        f"telemetry:\n  session_id: {session_id}\n  primary_model: {model}\n"
        if session_id is not None
        else ""
    )
    path.write_text(
        f"---\nrequest_id: {request_id}\nverdict: REJECT\nrisk_score: 3\nconditions: []\n"
        f"summary: prior verdict\n{telem}---\n\nBody\n",
        encoding="utf-8",
    )


def _write_prompt_md(
    path: Path,
    *,
    request_id: str,
    output_path: str,
    to_agent: str = "grok",
    resume_session_id: str | None = None,
    profile: str = "code_review",
    target_files: list[str] | None = None,
) -> None:
    res_line = f'resume_session_id: "{resume_session_id}"\n' if resume_session_id else ""
    tf_block = ""
    if target_files:
        tf_block = "target_files:\n" + "".join(f'  - "{f}"\n' for f in target_files)
    path.write_text(
        f'---\nrequest_id: "{request_id}"\nfrom_agent: "antigravity"\nto_agent: "{to_agent}"\n'
        f'request_type: "review"\nprofile: "{profile}"\nsubject: "Test"\n'
        f'{res_line}output_path: "{output_path}"\n{tf_block}---\n\nPrompt body\n',
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    (
        "file_exists",
        "parseable",
        "existing_req",
        "existing_sid",
        "new_req",
        "new_resume",
        "expected",
    ),
    [
        (False, False, "", "", "r1", "sess-1", True),
        (True, False, "", "", "r1", "sess-1", True),
        (True, True, "r1", "", "r1", "", True),
        (True, True, "r1", "sess-1", "r1", "new", True),
        (True, True, "r1", "sess-1", "r1", "sess-1", False),
        (True, True, "r1", "", "r2", "", True),
        (True, True, "r1", "none", "r2", "new", True),
        (True, True, "r1", "sess-1", "r2", "", False),
        (True, True, "r1", "sess-1", "r2", "new", False),
        (True, True, "r1", "sess-1", "r2", "sess-1", False),
    ],
)
def test_f2_check_parent_verdict_overwrite_boolean_complement(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    file_exists: bool,
    parseable: bool,
    existing_req: str,
    existing_sid: str,
    new_req: str,
    new_resume: str,
    expected: bool,
) -> None:
    """F2: Allow and block predicates must be exact boolean complements."""
    from ccba_harness._peer_refusal_guard import check_parent_verdict_overwrite

    out = tmp_path / "verdict.md"
    if file_exists:
        if parseable:
            _write_verdict_md(out, request_id=existing_req, session_id=existing_sid)
        else:
            out.write_text("plain text without verdict yaml\n", encoding="utf-8")

    ok = check_parent_verdict_overwrite(out, request_id=new_req, resume_session_id=new_resume)
    assert ok is expected
    err = capsys.readouterr().err
    if not expected:
        assert "[PREFLIGHT-OVERWRITE-PARENT]" in err


def test_f2_prepare_invoke_context_and_co_review_block_parent_overwrite(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """F2: Both prepare_invoke_context and orchestrate_peer_co_review block overwriting parent."""
    from ccba_harness._peer_co_review import _finalize_co_review_report, orchestrate_peer_co_review
    from ccba_harness._peer_failover import prepare_invoke_context
    from ccba_harness._peer_models import PeerConsensusReport

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    parent_out = pe_dir / "verdict_parent.md"
    _write_verdict_md(parent_out, request_id="req-parent", session_id="sid-parent-1")

    prompt = pe_dir / "prompt_signoff.md"
    _write_prompt_md(
        prompt,
        request_id="req-signoff",
        output_path=".md/peer_exchange/verdict_parent.md",
        resume_session_id="sid-parent-1",
        profile="signoff_diff",
    )
    assert (
        prepare_invoke_context(
            prompt, None, None, None, None, None, False, None, None, None, tmp_path
        )
        is None
    )
    assert "[PREFLIGHT-OVERWRITE-PARENT]" in capsys.readouterr().err

    # Co-review pre-worker guard & finalize guard
    assert (
        orchestrate_peer_co_review(prompt, output_file=parent_out, workspace_root=tmp_path) is None
    )
    assert "[PREFLIGHT-OVERWRITE-PARENT]" in capsys.readouterr().err

    report = PeerConsensusReport(
        request_id="req-signoff",
        verdict="APPROVE",
        risk_score=1,
        summary="ok",
        expected_profiles=["code_review"],
        completed_profiles=["code_review"],
    )
    _finalize_co_review_report(
        prompt,
        parent_out,
        tmp_path,
        report,
        request_id="req-signoff",
        resume_session_id="sid-parent-1",
    )
    assert "req-parent" in parent_out.read_text(encoding="utf-8")


def test_f3_cross_provider_fork_filter_before_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F3: Drop claude-* before cooldown on non-Claude parent; fail-open never restores claude-*."""
    from ccba_harness._peer_failover import _select_dispatch_candidates, record_quota_cooldown

    sess_root = tmp_path / "sessions"
    sess_dir = sess_root / "proj" / "sid-grok-1"
    sess_dir.mkdir(parents=True)
    (sess_dir / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "grok-4.7"}}), encoding="utf-8"
    )
    claude_dir = sess_root / "proj" / "sid-claude-1"
    claude_dir.mkdir(parents=True)
    (claude_dir / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "claude-opus-5-5-high"}}), encoding="utf-8"
    )
    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))

    # Cool down all non-Claude candidates, leave claude-opus-5-5-high uncooled
    record_quota_cooldown("grok-4.7", "429")
    record_quota_cooldown("gemini-4-carbon-high", "429")
    raw = ["grok-4.7", "claude-opus-5-5-high", "gemini-4-carbon-high"]

    selected = _select_dispatch_candidates(
        raw, prompt_bytes=500, explicit_model=False, eff_resume="sid-grok-1", cwd=tmp_path
    )
    assert "claude-opus-5-5-high" not in selected
    assert selected == ["grok-4.7", "gemini-4-carbon-high"]
    assert "[PEER-CROSS-PROVIDER-FORK]" in capsys.readouterr().err

    # Unresolved parent_model, explicit_model=True, resume="new", or Claude parent keeps claude-*
    assert "claude-opus-5-5-high" in _select_dispatch_candidates(
        raw, prompt_bytes=500, explicit_model=False, eff_resume="sid-missing", cwd=tmp_path
    )
    assert "claude-opus-5-5-high" in _select_dispatch_candidates(
        raw, prompt_bytes=500, explicit_model=False, eff_resume="sid-claude-1", cwd=tmp_path
    )
    assert "claude-opus-5-5-high" in _select_dispatch_candidates(
        raw, prompt_bytes=500, explicit_model=False, eff_resume="new", cwd=tmp_path
    )


def test_f4_agent_alias_normalization_and_validation_error_detail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """F4: Normalize grok-4.7/AGY aliases and surface normalized ValidationError on invalid fields."""
    from ccba_harness._peer_failover import _load_validated_envelope
    from ccba_harness._peer_frontmatter import explain_envelope_error, parse_envelope_from_md

    p_ok = tmp_path / "prompt_ok.md"
    _write_prompt_md(p_ok, request_id="r-ok", output_path="out.md", to_agent="grok-4.7")
    env = parse_envelope_from_md(p_ok.read_text(encoding="utf-8"), prompt_path=p_ok)
    assert env is not None
    assert env.to_agent == "grok"
    assert explain_envelope_error(p_ok.read_text(encoding="utf-8"), prompt_path=p_ok) is None

    p_bad = tmp_path / "prompt_bad.md"
    _write_prompt_md(p_bad, request_id="r-bad", output_path="out.md", to_agent="unknown-bot")
    assert parse_envelope_from_md(p_bad.read_text(encoding="utf-8"), prompt_path=p_bad) is None
    assert _load_validated_envelope(p_bad, None, tmp_path) is None
    err = capsys.readouterr().err
    assert "[PREFLIGHT-ENVELOPE-ERROR]" in err
    assert "to_agent" in err


def test_f5_local_target_files_guard_and_purity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F5: Separate target_files byte guard blocks traversal, respects None root, and keeps filter pure."""
    from ccba_harness._peer_failover import filter_candidates_for_dispatch, prepare_invoke_context
    from ccba_harness._peer_refusal_guard import compute_target_files_bytes

    ws = tmp_path / "ws"
    ws.mkdir()
    big = ws / "big.py"
    big.write_bytes(b"x" * 200)
    outside = tmp_path / "secret.py"
    outside.write_bytes(b"y" * 5000)

    assert compute_target_files_bytes(["big.py", "../secret.py"], ws) == 200
    assert compute_target_files_bytes(["big.py"], None) == 0

    monkeypatch.setenv("CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES", "100")
    cands = ["gemini-4-carbon-high", "local-coder"]
    res = filter_candidates_for_dispatch(
        cands, prompt_bytes=100, explicit_model=False, cwd=ws, target_files=["big.py"]
    )
    assert res == ["gemini-4-carbon-high"]
    assert capsys.readouterr().err == ""

    # Disabling target_files guard leaves 40960 prompt guard intact
    monkeypatch.setenv("CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES", "0")
    assert (
        filter_candidates_for_dispatch(
            cands, prompt_bytes=100, explicit_model=False, cwd=ws, target_files=["big.py"]
        )
        == cands
    )
    assert filter_candidates_for_dispatch(
        cands, prompt_bytes=50_000, explicit_model=False, cwd=ws, target_files=["big.py"]
    ) == ["gemini-4-carbon-high"]

    # prepare_invoke_context logs [PEER-LOCAL-GUARD] when dropped by target_files
    monkeypatch.setenv("CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES", "100")
    prompt = ws / "prompt_local.md"
    _write_prompt_md(prompt, request_id="r-loc", output_path="out.md", target_files=["big.py"])
    ctx = prepare_invoke_context(
        prompt, None, "code_review", None, None, None, False, None, None, None, ws
    )
    assert ctx is not None
    assert "local-coder" not in ctx[2]
    assert "[PEER-LOCAL-GUARD]" in capsys.readouterr().err


def test_f6_peer_cooldown_cli_and_door_triage_same_family(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """F6: peer-cooldown CLI clears both stores via env paths; door_policy exposes same_family."""
    from ccba_harness._peer_failover import record_quota_cooldown
    from ccba_harness.cli.core import main
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    st_file = tmp_path / ".ccba_refusal_strikes.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(st_file))

    record_quota_cooldown("grok-4.7", "429")
    record_quota_cooldown("claude-opus-5-5-high", "refusal")
    st_file.write_text(
        json.dumps({"grok-4.7": [1.0], "grok-4.7::arch_audit": [2.0]}), encoding="utf-8"
    )

    assert main(["peer-cooldown", "--json"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert {item["model"] for item in listed["active_cooldowns"]} == {
        "grok-4.7",
        "claude-opus-5-5-high",
    }

    assert main(["peer-cooldown", "--clear", "grok-4.7", "--json"]) == 0
    cleared = json.loads(capsys.readouterr().out)
    assert "grok-4.7" in cleared["cleared_cooldowns"]
    assert set(cleared["cleared_strikes"]) == {"grok-4.7", "grok-4.7::arch_audit"}
    assert "claude-opus-5-5-high" in json.loads(cd_file.read_text(encoding="utf-8"))

    assert main(["peer-cooldown", "--clear-all"]) == 0
    capsys.readouterr()
    assert json.loads(cd_file.read_text(encoding="utf-8")) == {}

    # door_policy advisory fields
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    _write_prompt_md(
        pe_dir / "prompt_review.md",
        request_id="req-rev-1",
        output_path=".md/peer_exchange/grok_review.md",
        resume_session_id="new",
    )
    (pe_dir / "grok_review.md").write_text(
        "---\nrequest_id: req-rev-1\nverdict: APPROVE\nrisk_score: 2\n"
        "conditions:\n  - id: COND-SAME-FAMILY-REVIEW\n    description: fallback\n    blocking: false\n"
        f"summary: ok\ntimestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
        "telemetry:\n  session_id: sid-gem-1\n  primary_model: gemini-4-carbon-high\n---\n\nOK\n",
        encoding="utf-8",
    )
    ev = verify_post_impl_review_evidence(pe_dir)
    assert ev["valid"] is True
    assert ev["primary_model"] == "gemini-4-carbon-high"
    assert ev["same_family"] is True

    # Cross-family verdict reports same_family=False
    (pe_dir / "grok_review.md").write_text(
        "---\nrequest_id: req-rev-1\nverdict: APPROVE\nrisk_score: 1\n"
        "conditions: []\n"
        f"summary: ok\ntimestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
        "telemetry:\n  session_id: sid-grok-2\n  primary_model: grok-4.7-build\n---\n\nOK\n",
        encoding="utf-8",
    )
    ev2 = verify_post_impl_review_evidence(pe_dir)
    assert ev2["valid"] is True
    assert ev2["primary_model"] == "grok-4.7-build"
    assert ev2["same_family"] is False


def test_a1a_door_triage_implicit_visibility_fail_closed_and_skip_reasons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A1a: --require-post-impl-review escalates implicit visibility on ONE_WAY_DOOR & pre-live PAVED_ROAD."""
    from unittest.mock import patch

    from ccba_harness.cli.core import main
    from ccba_harness.door_policy import DoorClassificationResult, OneWayDoorCategory

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    one_way = DoorClassificationResult(
        door_type="ONE_WAY_DOOR",
        matched_categories=[OneWayDoorCategory.AUTHZ_SECURITY],
        sampled_for_audit=False,
    )
    paved = DoorClassificationResult(
        door_type="PAVED_ROAD", matched_categories=[], sampled_for_audit=False
    )
    two_way = DoorClassificationResult(
        door_type="TWO_WAY_DOOR", matched_categories=[], sampled_for_audit=False
    )

    with (
        patch("ccba_harness.door_policy.load_recent_merges_from_git", return_value=[]),
        patch(
            "ccba_harness._door_evidence.resolve_changed_files_freshness",
            return_value=(None, {}, {}, {}, None),
        ),
    ):
        # 1. Implicit visibility on standalone ONE_WAY_DOOR -> escalates & fails without evidence
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way):
            rc1 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out1 = json.loads(capsys.readouterr().out)
        assert rc1 == 1 and out1["error"]["code"] == "POST_IMPL_REVIEW_MISSING"
        assert out1["post_impl_review_required"] is True

        # 2. Implicit visibility on standalone ONE_WAY_DOOR passes when valid evidence exists
        now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
        _write_prompt_md(
            pe_dir / "prompt_review.md",
            request_id="req-a1a-1",
            output_path=".md/peer_exchange/grok_review.md",
            resume_session_id="new",
        )
        (pe_dir / "grok_review.md").write_text(
            "---\nrequest_id: req-a1a-1\nverdict: APPROVE\nrisk_score: 1\n"
            f"conditions: []\nsummary: ok\ntimestamp: '{now_iso}'\nreviewed_files_sha256: {{}}\n"
            "telemetry:\n  session_id: sid-a1a-1\n  primary_model: grok-4.7\n---\n\nOK\n",
            encoding="utf-8",
        )
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way):
            rc2 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out2 = json.loads(capsys.readouterr().out)
        assert rc2 == 0 and out2["error"]["code"] == "HUMAN_APPROVAL_REQUIRED"
        assert out2["post_impl_review_evidence"]["valid"] is True

        # 3. Implicit visibility on pre-live PAVED_ROAD -> escalates & checks evidence
        empty_pe = tmp_path / "empty_pe"
        empty_pe.mkdir()
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=paved):
            rc3 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--wave-mode",
                    "pre-live",
                    "--peer-exchange-dir",
                    str(empty_pe),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out3 = json.loads(capsys.readouterr().out)
        assert rc3 == 1 and out3["error"]["code"] == "POST_IMPL_REVIEW_MISSING"

        # 4. Explicit public (via flag or workspace_context.yaml) -> skip reason, exit 0/4
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way):
            rc4 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--repo-visibility",
                    "public",
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out4 = json.loads(capsys.readouterr().out)
        assert rc4 == 0 and out4["error"]["code"] == "HUMAN_APPROVAL_REQUIRED"
        assert out4["post_impl_gate_skipped_reason"] == "Explicit repo_visibility=public"

        (tmp_path / ".md" / "workspace_context.yaml").write_text(
            "repo_visibility: public\n", encoding="utf-8"
        )
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=one_way):
            rc5 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out5 = json.loads(capsys.readouterr().out)
        assert (
            rc5 == 0 and out5["post_impl_gate_skipped_reason"] == "Explicit repo_visibility=public"
        )

        # 5. Explicit-public standalone PAVED_ROAD reports Exempt standalone PAVED_ROAD
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=paved):
            rc_paved_st = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out_paved_st = json.loads(capsys.readouterr().out)
        assert rc_paved_st == 0
        assert out_paved_st["post_impl_gate_skipped_reason"] == "Exempt standalone PAVED_ROAD"

        # 6. TWO_WAY_DOOR stays exempt with skip reason
        with patch("ccba_harness.door_policy.classify_pr_door", return_value=two_way):
            rc6 = main(
                [
                    "door-triage",
                    "a.py",
                    "--root",
                    str(tmp_path),
                    "--require-post-impl-review",
                    "--json",
                ]
            )
            out6 = json.loads(capsys.readouterr().out)
        assert rc6 == 0 and out6["post_impl_gate_skipped_reason"] == "Exempt door_type=TWO_WAY_DOOR"


def test_a1b_non_canonical_exchange_path_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A1b: warn only inside git repos when prompt/output bypasses .md/peer_exchange conventions."""
    from ccba_harness._peer_refusal_guard import warn_non_canonical_exchange_path

    no_git = tmp_path / "no_git"
    no_git.mkdir()
    assert warn_non_canonical_exchange_path(no_git / "x.md", no_git / "y.md", no_git) is False

    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    pe = repo / ".md" / "peer_exchange"
    pe.mkdir(parents=True)
    for out_name in ("grok_x.md", "verdict_x.md", "peer_review_x.md", "response_x.md"):
        assert warn_non_canonical_exchange_path(pe / "prompt_x.md", pe / out_name, repo) is False
    assert warn_non_canonical_exchange_path(pe / "x_prompt.md", pe / "grok_x.md", repo) is False
    assert capsys.readouterr().err == ""

    assert warn_non_canonical_exchange_path(pe / "peer_x.md", pe / "grok_x.md", repo) is True
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err
    assert (
        warn_non_canonical_exchange_path(pe / "prompt_x.md", pe / "peer_consultation_x.md", repo)
        is True
    )
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err
    assert (
        warn_non_canonical_exchange_path(tmp_path / "prompt_x.md", pe / "grok_x.md", repo) is True
    )
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err
    assert warn_non_canonical_exchange_path(pe / "prompt_x.txt", pe / "grok_x.md", repo) is True
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err
    assert warn_non_canonical_exchange_path(pe / "prompt_x.md", pe / "grok_x.txt", repo) is True
    assert "[WARN-NON-CANONICAL-EXCHANGE-PATH]" in capsys.readouterr().err


def test_a2_single_writer_and_pr1080_progress_sanitization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A2: MCP parent suppresses child default log writes and sanitizes 4 new PR #1080 prefixes."""
    from ccba_harness._peer_progress import (
        append_live_progress_line,
        build_stderr_progress_handler,
        is_progress_line,
        sanitize_progress_log_line,
    )

    for tag in (
        "[PEER-LOCAL-GUARD] Skipping local models: target_files 400000 B > 384000 B.",
        "[PEER-CROSS-PROVIDER-FORK] Skipping claude-* for non-Claude resumed session abc (parent=grok-4.7).",
        "[PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict 'v.md' (existing request_id='req-1', session_id='sid-1')",
        "[PREFLIGHT-ENVELOPE-ERROR] Prompt 'p.md': field to_agent invalid pydantic detail",
    ):
        assert is_progress_line(tag) is True

    env_san = sanitize_progress_log_line(
        "[PREFLIGHT-ENVELOPE-ERROR] Prompt 'p.md': raw pydantic validation detail leaked"
    )
    assert env_san == "[PREFLIGHT-ENVELOPE-ERROR] Prompt 'p.md'"
    ovr_san = sanitize_progress_log_line(
        "[PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict 'v.md' (existing request_id='r1', session_id='s1')"
    )
    assert ovr_san == "[PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict 'v.md'"

    log_path = tmp_path / "live_progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))
    monkeypatch.setenv("CCBA_PEER_MCP_MANAGED", "1")
    # Child default write is suppressed under MCP
    append_live_progress_line("[PEER-PROGRESS] model=grok-4.7 sid=11111111 elapsed=1s")
    assert not log_path.exists()
    # MCP stderr handler writes once and redacts across log, stderr echo, and notification
    notifs: list[dict[str, Any]] = []
    handler = build_stderr_progress_handler("peer_dispatch", "tok-1", notifs.append, lambda: False)
    handler(
        "[PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict 'v.md' (existing request_id='r1')\n"
    )
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert (
        "[mcp:peer_dispatch] [PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict 'v.md'"
        in lines[0]
    )
    err_echo = capsys.readouterr().err
    assert len(notifs) == 1
    notif_msg = notifs[0]["params"]["message"]
    assert "req-1" not in lines[0] and "r1" not in lines[0]
    assert "r1" not in err_echo and "request_id" not in err_echo
    assert "r1" not in notif_msg and "request_id" not in notif_msg
    # Explicit log_path still writes from child
    explicit_log = tmp_path / "explicit.log"
    append_live_progress_line("[PEER-PROGRESS] direct=1", log_path=explicit_log)
    assert explicit_log.is_file()


def test_a3_mirror_lock_timeout_fails_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A3: TimeoutError from .mirror.lock is caught inside try/except OSError and fails open."""
    from ccba_harness._peer_sync import mirror_worktree_peer_artifacts

    main_repo = tmp_path / "main"
    wt_repo = tmp_path / "wt"
    (main_repo / ".git" / "worktrees" / "wt1").mkdir(parents=True)
    (main_repo / ".git" / "worktrees" / "wt1" / "commondir").write_text("../..\n", encoding="utf-8")
    wt_pe = wt_repo / ".md" / "peer_exchange"
    wt_pe.mkdir(parents=True)
    (wt_repo / ".git").write_text(
        f"gitdir: {(main_repo / '.git' / 'worktrees' / 'wt1').resolve()}\n", encoding="utf-8"
    )
    prompt_p = wt_pe / "prompt_a.md"
    out_p = wt_pe / "grok_a.md"
    prompt_p.write_text("x\n", encoding="utf-8")

    class _TimeoutLock:
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            pass

        def __enter__(self) -> None:
            raise TimeoutError("lock busy")

        def __exit__(self, *_a: Any) -> None:
            return None

    monkeypatch.setattr("ccba_harness._peer_sync.FileMutexLock", _TimeoutLock)
    assert mirror_worktree_peer_artifacts(wt_repo, prompt_p, out_p) is None
    assert "Failed to mirror worktree peer artifacts" in capsys.readouterr().err


def test_auto_synthesis_progress_marker_single_writer_and_dispatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify [PEER-AUTO-SYNTHESIS] passes MCP handler, avoids duplicate log writes, and fires on Turn 2."""
    import json

    from ccba_harness._peer_failover_signals import is_progress_line, sanitize_progress_log_line
    from ccba_harness._peer_progress import append_live_progress_line, build_stderr_progress_handler
    from ccba_harness.peer import _dispatch_grok_candidate

    sample = "[PEER-AUTO-SYNTHESIS] model=grok-4.7 sid=18505ee6 reason=max_turns_reached -> turn2_synthesis"
    assert is_progress_line(sample) is True
    assert sanitize_progress_log_line(sample) == sample

    log_path = tmp_path / "live_progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))
    monkeypatch.setenv("CCBA_PEER_MCP_MANAGED", "1")
    append_live_progress_line(sample)
    assert not log_path.exists()

    notifs: list[dict[str, Any]] = []
    handler = build_stderr_progress_handler(
        "peer_dispatch", "tok-auto", notifs.append, lambda: False
    )
    handler(f"{sample}\n")
    assert len(notifs) == 1
    assert sample in notifs[0]["params"]["message"]
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 1
    assert sample in capsys.readouterr().err

    sess_root = tmp_path / "sessions"
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    prompt_p = tmp_path / "prompt_auto.md"
    out_p = tmp_path / "grok_auto.md"
    prompt_p.write_text("---\nrequest_id: r1\n---\nBody\n", encoding="utf-8")

    for expected_reason, event_payload in (
        (
            "max_turns_reached",
            {
                "ts": "2026-12-14T01:39:12Z",
                "type": "turn_ended",
                "outcome": "cancelled",
                "cancellation_context": {"reason": "max_turns_reached", "limit": 8},
            },
        ),
        (
            "preamble_only_stop",
            {"ts": "2026-12-14T01:39:12Z", "type": "turn_ended", "outcome": "completed"},
        ),
    ):
        call_n = 0

        def _fake_once(
            _pp: Path,
            _of: Path,
            _cand: str,
            _opts: dict[str, Any],
            _wt: bool,
            eff_sid: str,
            *,
            payload: dict[str, Any] = event_payload,
            **_kw: Any,
        ) -> bool:
            nonlocal call_n
            call_n += 1
            if call_n == 1:
                ev_dir = sess_root / eff_sid
                ev_dir.mkdir(parents=True, exist_ok=True)
                (ev_dir / "events.jsonl").write_text(json.dumps(payload) + "\n", encoding="utf-8")
                return False
            return True

        monkeypatch.setattr("ccba_harness.peer._execute_candidate_once", _fake_once)
        monkeypatch.setattr("ccba_harness.peer.is_max_turns_exhausted", lambda _sid: True)
        monkeypatch.setattr("ccba_harness.peer.is_peer_shutdown_requested", lambda: False)
        ok = _dispatch_grok_candidate(
            prompt_p,
            out_p,
            "grok-4.7",
            {"resume_session_id": "", "fork_session": False},
            False,
        )
        assert ok is True
        err_text = capsys.readouterr().err
        assert "[PEER-AUTO-SYNTHESIS]" in err_text
        assert f"reason={expected_reason} -> turn2_synthesis" in err_text


def _write_updates_jsonl(sess_root: Path, sid: str, updates: list[dict[str, Any]]) -> None:
    """Write synthetic updates.jsonl entries for failover signal unit tests."""
    sdir = sess_root / sid
    sdir.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"params": {"update": u}}) for u in updates]
    (sdir / "updates.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_p1_failfast_and_cooldown_503_and_429_all_deployments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify P1 fail-fast, classification, and TTLs for 503 no-accounts and 429 cooldowns."""
    from ccba_harness._peer_failover import _resolve_cooldown_ttl
    from ccba_harness._peer_failover_signals import (
        classify_dispatch_failure,
        has_terminal_quota_retry,
    )

    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", raising=False)

    msg_503 = (
        "API error (status 503 Service Unavailable): api_error: Model claude-opus-5-5-high "
        "requires PLUS, PRO, ULTRA, ENTERPRISE or PAYGO subscription, "
        "but no eligible accounts are available"
    )
    msg_429_180 = (
        "API error (status 429 Too Many Requests): all_deployments_in_cooldown: "
        "No deployments available for selected model, Try again in 180 seconds."
    )
    msg_429_sec = "API error (status 429): Try again in 60 sec"
    msg_429_s = "API error (status 429): Try again in 90s"
    msg_429_short = "API error (status 429): Try again in 30 seconds"
    msg_sub = "API error (status 429): subscription:free-usage-exhausted"

    _write_updates_jsonl(
        tmp_path,
        "sid-503",
        [{"sessionUpdate": "retry_state", "type": "retrying", "reason": msg_503}],
    )
    _write_updates_jsonl(
        tmp_path,
        "sid-429-180",
        [{"sessionUpdate": "retry_state", "type": "retrying", "reason": msg_429_180}],
    )
    _write_updates_jsonl(
        tmp_path,
        "sid-429-bare",
        [
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "reason": "API error (status 429): all_deployments_in_cooldown",
            }
        ],
    )
    _write_updates_jsonl(
        tmp_path,
        "sid-429-short",
        [{"sessionUpdate": "retry_state", "type": "retrying", "reason": msg_429_short}],
    )

    assert has_terminal_quota_retry("sid-503", session_root=tmp_path) is True
    assert has_terminal_quota_retry("sid-429-180", session_root=tmp_path) is True
    assert has_terminal_quota_retry("sid-429-bare", session_root=tmp_path) is True
    assert has_terminal_quota_retry("sid-429-short", session_root=tmp_path) is False

    reason_503, snip_503 = classify_dispatch_failure(
        "",
        "",
        1,
        False,
        session_id="sid-503",
        session_root=tmp_path,
        candidate="claude-opus-5-5-high",
    )
    assert reason_503 == "QUOTA_EXHAUSTED"
    assert _resolve_cooldown_ttl(snip_503) == 1800.0
    assert _resolve_cooldown_ttl(msg_429_180) == 180.0
    assert _resolve_cooldown_ttl(msg_429_sec) == 60.0
    assert _resolve_cooldown_ttl(msg_429_s) == 90.0
    assert _resolve_cooldown_ttl(msg_sub) == 14400.0


def test_p1_signals_from_turn_completed_interleaved_and_anti_fp(tmp_path: Path) -> None:
    """Verify COND-1 interleaved exhausted/tool_call_update lookup and recovery anti-FP."""
    from ccba_harness._peer_failover_signals import _extract_updates_failure_signals

    msg_503 = "API error (status 503): no eligible accounts are available"
    _write_updates_jsonl(
        tmp_path,
        "sid-exhausted",
        [
            {"sessionUpdate": "retry_state", "type": "retrying", "reason": msg_503},
            {
                "sessionUpdate": "retry_state",
                "type": "exhausted",
                "reason": "The model did not answer within 300s",
            },
            {"sessionUpdate": "turn_completed", "stop_reason": "error", "agent_result": ""},
        ],
    )
    sig_ex = _extract_updates_failure_signals("sid-exhausted", session_root=tmp_path)
    assert sig_ex.is_quota is True
    assert "no eligible accounts" in sig_ex.message

    _write_updates_jsonl(
        tmp_path,
        "sid-interleaved",
        [
            {"sessionUpdate": "retry_state", "type": "retrying", "reason": msg_503},
            {"sessionUpdate": "retry_state", "type": "exhausted", "reason": "deadline 300s"},
            {"sessionUpdate": "tool_call_update", "toolCallId": "t1", "status": "completed"},
            {"sessionUpdate": "turn_completed", "stop_reason": "error", "agent_result": ""},
        ],
    )
    sig_il = _extract_updates_failure_signals("sid-interleaved", session_root=tmp_path)
    assert sig_il.is_quota is True

    _write_updates_jsonl(
        tmp_path,
        "sid-recovered-then-400",
        [
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "reason": "API error (status 429)",
            },
            {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "ok"}},
            {
                "sessionUpdate": "turn_completed",
                "stop_reason": "error",
                "error": {"message": "400 Bad Request: context limit exceeded"},
            },
        ],
    )
    sig_fp = _extract_updates_failure_signals("sid-recovered-then-400", session_root=tmp_path)
    assert sig_fp.is_quota is False

    for retry_end_type in ("recovered", "cleared"):
        sid = f"sid-retry-{retry_end_type}-then-socket-err"
        _write_updates_jsonl(
            tmp_path,
            sid,
            [
                {
                    "sessionUpdate": "retry_state",
                    "type": "retrying",
                    "reason": "API error (status 429)",
                },
                {"sessionUpdate": "retry_state", "type": retry_end_type},
                {
                    "sessionUpdate": "turn_completed",
                    "stop_reason": "error",
                    "error": {"message": "socket closed"},
                },
            ],
        )
        sig_end = _extract_updates_failure_signals(sid, session_root=tmp_path)
        assert sig_end.is_quota is False


def test_local_failover_turn_cap_and_execute_candidate_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify apply_local_failover_turn_cap clamps failover local turns without mutating opts."""
    from ccba_harness._peer_refusal_guard import apply_local_failover_turn_cap
    from ccba_harness.peer import _execute_candidate_once

    log_path = tmp_path / "live_progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))
    monkeypatch.delenv("CCBA_PEER_MCP_MANAGED", raising=False)
    monkeypatch.delenv("CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS", raising=False)

    base_opts: dict[str, Any] = {
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "system_prompt": "sys",
        "timeout": 600.0,
        "reasoning_effort": "high",
        "resume_session_id": "",
        "fork_session": False,
    }
    clamped = apply_local_failover_turn_cap(base_opts, "qwen-local", is_fallback=True)
    assert clamped["max_turns"] == 4
    assert base_opts["max_turns"] == 8
    err = capsys.readouterr().err
    assert "[PEER-LOCAL-GUARD] Clamping max_turns 8->4 for local failover model=qwen-local" in err
    assert "[PEER-LOCAL-GUARD]" in log_path.read_text(encoding="utf-8")

    # Non-fallback (explicit --model), synthesis turn, no tools, <=4, or env=0 stay untouched.
    assert apply_local_failover_turn_cap(base_opts, "qwen-local", is_fallback=False) is base_opts
    assert apply_local_failover_turn_cap(base_opts, "grok-4.7", is_fallback=True) is base_opts
    synth_opts = {**base_opts, "is_synthesis_turn": True}
    assert apply_local_failover_turn_cap(synth_opts, "qwen-local", is_fallback=True) is synth_opts
    no_tool_opts = {**base_opts, "tools": None}
    assert (
        apply_local_failover_turn_cap(no_tool_opts, "qwen-local", is_fallback=True) is no_tool_opts
    )
    small_opts = {**base_opts, "max_turns": 4}
    assert apply_local_failover_turn_cap(small_opts, "qwen-local", is_fallback=True) is small_opts
    monkeypatch.setenv("CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS", "0")
    assert apply_local_failover_turn_cap(base_opts, "qwen-local", is_fallback=True) is base_opts
    monkeypatch.delenv("CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS", raising=False)

    # End-to-end check inside _execute_candidate_once: clamped max_turns feeds [TURN BUDGET] & CLI.
    prompt_p = tmp_path / "prompt_local.md"
    out_p = tmp_path / "grok_local.md"
    prompt_p.write_text("---\nrequest_id: r-local\n---\nBody\n", encoding="utf-8")
    seen_cmd: list[str] = []
    seen_prompt: list[str] = []

    def _fake_run(cmd: list[str], *_args: Any, **_kw: Any) -> bool:
        seen_cmd.extend(cmd)
        pf_idx = cmd.index("--prompt-file") + 1
        seen_prompt.append(Path(cmd[pf_idx]).read_text(encoding="utf-8"))
        return True

    monkeypatch.setattr("ccba_harness.peer._run_single_grok_attempt", _fake_run)
    ok = _execute_candidate_once(
        prompt_p, out_p, "local-coder", base_opts, False, "sid-loc", diag_out={}, is_fallback=True
    )
    assert ok is True
    assert base_opts["max_turns"] == 8
    assert seen_cmd[seen_cmd.index("--max-turns") + 1] == "4"
    assert "<= 2 tool-using turns and <= 8 total tool calls" in seen_prompt[0]


def test_unclosed_yaml_verdict_recovery_and_rejections() -> None:
    """Recover unclosed EOF (3cd09ea3) and heading-delimited (3965922c) verdicts while rejecting junk."""
    from ccba_harness._peer_frontmatter import extract_frontmatter, parse_verdict_from_md

    eof_md = (
        '\n\n---\nrequest_id: "req-eof-1"\nverdict: APPROVE_WITH_CONDITIONS\n'
        "risk_score: 2\nconditions:\n  - id: COND-001\n    description: fix\n    blocking: false\n"
        "summary: Ship-ready.\n"
    )
    v_eof = parse_verdict_from_md(eof_md)
    assert v_eof is not None and v_eof.verdict == "APPROVE_WITH_CONDITIONS"
    assert len(v_eof.conditions) == 1
    assert extract_frontmatter(eof_md)[1] == ""

    heading_md = (
        "---\nrequest_id: req-hd-1\nverdict: APPROVE_PLAN\nrisk_score: 2\nconditions: []\n"
        "summary: |\n  Handles missing closing `---` cleanly.\n\n## Findings\nAll good.\n"
    )
    v_hd = parse_verdict_from_md(heading_md)
    assert v_hd is not None and v_hd.verdict == "APPROVE_PLAN"
    assert "## Findings" in extract_frontmatter(heading_md)[1]

    # Prompt envelope (missing verdict), invalid truncated YAML, and >64 KiB unclosed payload stay rejected
    prompt_env = "---\nrequest_id: req-p\nfrom_agent: antigravity\nto_agent: grok\n"
    assert parse_verdict_from_md(prompt_env) is None
    assert parse_verdict_from_md("---\nrequest_id: [broken\nverdict: APPROVE\n") is None
    oversized = "---\nrequest_id: req-big\nverdict: APPROVE\nsummary: " + ("x" * 70_000)
    assert parse_verdict_from_md(oversized) is None


def test_real_model_wasted_cost_and_missing_turn_completed_retry_gap() -> None:
    """Bill wasted usage to actual modelUsage key ($0.00 local-coder) and catch retrying+tool_call_update."""
    from ccba_harness._peer_failover_signals import (
        _extract_wasted_usage,
        _signals_from_turn_events,
    )

    tc = {
        "error": {
            "data": {
                "promptUsage": {
                    "inputTokens": 11962,
                    "outputTokens": 269,
                    "totalTokens": 12231,
                    "modelUsage": {"local-coder": {"totalTokens": 12231}},
                }
            }
        }
    }
    toks, cost = _extract_wasted_usage(tc, "gemini-4-carbon-high")
    assert toks == 12231 and cost == 0.0

    # 95693f49 shape: watchdog killed after retry_state(429) followed by tool_call_update (no turn_completed)
    evts = [
        {
            "sessionUpdate": "retry_state",
            "type": "retrying",
            "reason": "API error (status 429 Too Many Requests): all_deployments_in_cooldown, Try again in 180 seconds.",
        },
        {"sessionUpdate": "tool_call_update", "status": "completed"},
    ]
    sig = _signals_from_turn_events(evts, candidate="gemini-4-carbon-high")
    assert sig.is_quota is True

    # Real recovery (agent_message_chunk after retrying) must NOT trigger quota failure
    evts_rec = [*evts, {"sessionUpdate": "agent_message_chunk", "content": {"text": "ok"}}]
    assert _signals_from_turn_events(evts_rec, candidate="gemini-4-carbon-high").is_quota is False


def test_pa1_quota_fork_and_copilot_turn_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify INSUFFICIENT_BALANCE quota, apikeyfun fork filtering, and Copilot turn-cap guard."""
    import json

    from ccba_harness._peer_failover_signals import _is_quota_update, is_progress_line
    from ccba_harness._peer_refusal_guard import (
        apply_local_failover_turn_cap,
        filter_cross_provider_claude_fork,
    )

    assert _is_quota_update({}, "INSUFFICIENT_BALANCE") is True
    assert _is_quota_update({}, "error_type: insufficient_balance") is True

    sess_root = tmp_path / "sessions"
    non_claude_sid = "11111111-aaaa-bbbb-cccc-000000000001"
    (d1 := sess_root / "proj" / non_claude_sid).mkdir(parents=True)
    (d1 / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "grok-4.7"}}), encoding="utf-8"
    )
    cands = [
        "grok-4.7",
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "copilot-gpt-4-1",
    ]
    assert filter_cross_provider_claude_fork(
        cands, non_claude_sid, explicit_model=None, session_root=sess_root
    ) == ["grok-4.7", "copilot-gpt-4-1"]

    claude_sid = "22222222-aaaa-bbbb-cccc-000000000002"
    (d2 := sess_root / "proj" / claude_sid).mkdir(parents=True)
    (d2 / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "apikeyfun-claude-opus-5-5"}}), encoding="utf-8"
    )
    assert (
        filter_cross_provider_claude_fork(
            cands, claude_sid, explicit_model=None, session_root=sess_root
        )
        == cands
    )

    base_opts = {"max_turns": 8, "tools": ["read_file", "grep", "list_dir"]}
    clamped = apply_local_failover_turn_cap(base_opts, "copilot-gpt-4-1", is_fallback=True)
    assert clamped["max_turns"] == 4
    assert "[PEER-COPILOT-GUARD]" in capsys.readouterr().err
    assert is_progress_line("[PEER-COPILOT-GUARD] Clamping max_turns 8->4") is True

    monkeypatch.setenv("CCBA_PEER_COPILOT_FAILOVER_MAX_TURNS", "3")
    assert (
        apply_local_failover_turn_cap(
            base_opts, "copilot-gpt-4-1", is_fallback=True, emit_log=False
        )["max_turns"]
        == 3
    )
    assert (
        apply_local_failover_turn_cap(
            base_opts, "copilot-gpt-4-1", is_fallback=False, emit_log=False
        )["max_turns"]
        == 8
    )
    assert (
        apply_local_failover_turn_cap(
            {"max_turns": 8, "tools": None}, "copilot-gpt-4-1", is_fallback=True, emit_log=False
        )["max_turns"]
        == 8
    )


def test_local_peer_anti_duplicate_and_verbatim_guidance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify local-only anti-duplicate-read & Verbatim Evidence Lock across prompt builders."""
    from ccba_harness import peer as peer_mod
    from ccba_harness._peer_profiles import (
        SYNTHESIS_FALLBACK_PROMPT,
        inject_turn_budget_guidance,
    )
    from ccba_harness._peer_watchdog import prepare_effective_prompt_file

    base_local = inject_turn_budget_guidance(
        "Audit body", 4, tools_enabled=True, profile="audit_plan", is_local=True
    )
    assert "Anti-duplicate-read" in base_local
    assert "Verbatim Evidence Lock" in base_local

    signoff_local = inject_turn_budget_guidance(
        "Signoff body", 4, tools_enabled=True, profile="signoff_diff", is_local=True
    )
    assert "Anti-duplicate-read" in signoff_local
    assert "Verbatim Evidence Lock" in signoff_local

    cloud_txt = inject_turn_budget_guidance(
        "Audit body", 9, tools_enabled=True, profile="audit_plan"
    )
    assert "Anti-duplicate-read" in cloud_txt
    assert "Verbatim Evidence Lock" not in cloud_txt
    assert "Concise Output" not in cloud_txt

    assert "Verbatim Evidence Lock" in SYNTHESIS_FALLBACK_PROMPT
    assert "unverified" in SYNTHESIS_FALLBACK_PROMPT

    prompt_p = tmp_path / "prompt_local_guard.md"
    prompt_p.write_text("Check target file.", encoding="utf-8")
    opts = {
        "max_turns": 4,
        "tools": ["read_file", "grep", "list_dir"],
        "system_prompt": "sys",
        "effective_profile": "code_review",
        "timeout": 60.0,
        "reasoning_effort": "high",
    }
    eff_p, tmp_p = prepare_effective_prompt_file(prompt_p, opts, is_local=True)
    try:
        rendered = eff_p.read_text(encoding="utf-8")
        assert "Anti-duplicate-read" in rendered
        assert "Verbatim Evidence Lock" in rendered
    finally:
        if tmp_p is not None:
            tmp_p.unlink(missing_ok=True)

    seen_flags: list[tuple[str, bool]] = []
    orig_prep = peer_mod.prepare_effective_prompt_file

    def _spy_prep(p: Path, o: dict, *, is_local: bool = False) -> tuple[Path, Path | None]:
        seen_flags.append((p.name, is_local))
        return orig_prep(p, o, is_local=is_local)

    monkeypatch.setattr(peer_mod, "prepare_effective_prompt_file", _spy_prep)
    monkeypatch.setattr(peer_mod, "build_grok_cmd", lambda *a, **kw: ["grok"])
    monkeypatch.setattr(peer_mod, "_run_single_grok_attempt", lambda *a, **kw: True)
    out_p = tmp_path / "out.md"
    peer_mod._execute_candidate_once(
        prompt_p, out_p, "local-coder", opts, False, "sid-1", diag_out={}, is_fallback=True
    )
    peer_mod._execute_candidate_once(
        prompt_p, out_p, "grok-4.7", opts, False, "sid-2", diag_out={}, is_fallback=False
    )
    # Backward compat: explicit --model qwen-local still sets is_local=True
    peer_mod._execute_candidate_once(
        prompt_p, out_p, "qwen-local", opts, False, "sid-3", diag_out={}, is_fallback=False
    )
    assert seen_flags == [
        ("prompt_local_guard.md", True),
        ("prompt_local_guard.md", False),
        ("prompt_local_guard.md", True),
    ]


def test_no_tools_adapts_system_prompt_and_preserves_resume_kv_cache() -> None:
    """Swap BOUNDED_TOOL_BUDGET_PROMPT on fresh --no-tools runs while keeping --resume KV-cache."""
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        BOUNDED_TOOL_BUDGET_PROMPT,
        NO_TOOLS_SYSTEM_NOTICE,
        PROFILE_SPECS,
    )
    from ccba_harness._peer_watchdog import _resolve_grok_profile_options

    fresh_plan = _resolve_grok_profile_options(
        PROFILE_SPECS["audit_plan"],
        None,
        None,
        None,
        True,
        None,
        None,
        effective_profile="audit_plan",
    )
    sys_plan = str(fresh_plan["system_prompt"])
    assert BOUNDED_TOOL_BUDGET_PROMPT not in sys_plan
    assert "You have read-only tools" not in sys_plan
    assert NO_TOOLS_SYSTEM_NOTICE in sys_plan
    assert "Verbatim Evidence Lock" in sys_plan
    assert "APPROVE_PLAN" in sys_plan

    fresh_cr = _resolve_grok_profile_options(
        PROFILE_SPECS["code_review"],
        None,
        None,
        None,
        True,
        None,
        None,
        effective_profile="code_review",
    )
    sys_cr = str(fresh_cr["system_prompt"])
    assert BOUNDED_TOOL_BUDGET_PROMPT not in sys_cr
    assert NO_TOOLS_SYSTEM_NOTICE in sys_cr
    assert "ANY unfixed Class 1-3 defect" in sys_cr

    resumed_plan = _resolve_grok_profile_options(
        PROFILE_SPECS["audit_plan"],
        None,
        None,
        None,
        True,
        "sid-parent-001",
        None,
        effective_profile="audit_plan",
    )
    assert resumed_plan["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT

    ad_prompt = str(PROFILE_SPECS["audit_direct"]["system_prompt"])
    assert BOUNDED_TOOL_BUDGET_PROMPT not in ad_prompt
    assert NO_TOOLS_SYSTEM_NOTICE in ad_prompt
    assert "Verbatim Evidence Lock" in ad_prompt


def test_local_concise_output_guidance_scoped_and_preserves_no_tools_notice() -> None:
    """Apply Concise Output only to local tool trailer and synthesis prompt."""
    from ccba_harness._peer_profiles import (
        AUDIT_BASE_SYSTEM_PROMPT,
        NO_TOOLS_SYSTEM_NOTICE,
        SYNTHESIS_FALLBACK_PROMPT,
        inject_turn_budget_guidance,
    )

    local_prompt = inject_turn_budget_guidance(
        "audit body", 4, tools_enabled=True, profile="audit_plan", is_local=True
    )
    assert "Concise Output" in local_prompt
    assert "<= 40 lines" in local_prompt

    cloud_prompt = inject_turn_budget_guidance(
        "audit body", 4, tools_enabled=True, profile="audit_plan", is_local=False
    )
    assert "Concise Output" not in cloud_prompt

    assert "Concise Output" in SYNTHESIS_FALLBACK_PROMPT
    assert "<= 40 lines" in SYNTHESIS_FALLBACK_PROMPT
    assert "Concise Output" not in NO_TOOLS_SYSTEM_NOTICE
    assert "Concise Output" not in AUDIT_BASE_SYSTEM_PROMPT


def test_account_forbidden_failfast_cooldown_and_proxy_separation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Outside Check 1: replay 503/403 TOS_VIOLATION -> 15s abort, ACCOUNT_FORBIDDEN, 4h cooldown, no proxy FP."""
    from ccba_harness._peer_failover import (
        DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS,
        handle_candidate_failure,
        load_active_cooldowns,
    )
    from ccba_harness._peer_failover_signals import (
        classify_dispatch_failure,
        has_terminal_quota_retry,
        sanitize_progress_log_line,
    )

    sess_root = tmp_path / "sessions"
    sid_live = "031ea554-c224-430c-8b85-fe76f73834d3"
    (d_live := sess_root / "ws" / sid_live).mkdir(parents=True)
    forbidden_reason = (
        "API error (status 503 Service Unavailable): permission_error: "
        "[Account Forbidden / Permission Denied] [claude-opus-5-5-high] Gateway Diagnosis: "
        "Upstream returned HTTP 403 PERMISSION_DENIED. The account appears to be disabled "
        "for a Terms of Service violation (TOS_VIOLATION) and has been removed from the scheduling pool."
    )
    retrying_line = json.dumps(
        {
            "params": {
                "update": {
                    "sessionUpdate": "retry_state",
                    "type": "retrying",
                    "attempt": 1,
                    "max_retries": 15,
                    "reason": forbidden_reason,
                }
            }
        }
    )
    (d_live / "updates.jsonl").write_text(retrying_line + "\n", encoding="utf-8")
    assert has_terminal_quota_retry(sid_live, session_root=sess_root) is True
    assert (
        classify_dispatch_failure("", "", 1, False, session_id=sid_live, session_root=sess_root)[0]
        == "ACCOUNT_FORBIDDEN"
    )

    # Post-mortem replay after 300s retry_deadline still recovers retrying_idx as ACCOUNT_FORBIDDEN
    sid_dead = "be632a1e-5376-47ba-aee2-2fdf97d04390"
    (d_dead := sess_root / "ws" / sid_dead).mkdir(parents=True)
    (d_dead / "updates.jsonl").write_text(
        "\n".join(
            [
                retrying_line,
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "exhausted",
                                "attempts": 0,
                                "reason": "The model did not answer within 300s, the headless retry deadline.",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "turn_completed",
                                "stop_reason": "error",
                                "error": {
                                    "data": {
                                        "message": "The model did not answer within 300s, the headless retry deadline."
                                    }
                                },
                            }
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    reason, snippet = classify_dispatch_failure(
        "", "", 1, False, session_id=sid_dead, session_root=sess_root
    )
    assert reason == "ACCOUNT_FORBIDDEN"
    assert "TOS_VIOLATION" in snippet

    # Also classifies via stderr and JSON stdout
    assert classify_dispatch_failure(forbidden_reason, "", 1, False)[0] == "ACCOUNT_FORBIDDEN"
    json_out = json.dumps({"stopReason": "error", "error": {"message": forbidden_reason}})
    assert classify_dispatch_failure("", json_out, 1, False)[0] == "ACCOUNT_FORBIDDEN"

    # Negative check: generic HTTP 403 Forbidden with loopback proxy MUST stay SANDBOX_PROXY_BLOCKED
    proxy_env = {"HTTPS_PROXY": "http://127.0.0.1:8888", "NO_PROXY": ""}
    proxy_code, _ = classify_dispatch_failure(
        "HTTP 403 Forbidden from proxy",
        "",
        1,
        False,
        candidate="claude-opus-5-5-high",
        env=proxy_env,
    )
    assert proxy_code == "SANDBOX_PROXY_BLOCKED"

    # Cooldown persisted for 4h (14400s) under CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL
    cd_file = tmp_path / "cd.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    diag = {
        "session_id": sid_dead,
        "session_root": sess_root,
        "stderr": "",
        "stdout": "",
        "returncode": 1,
        "timed_out": False,
    }
    assert handle_candidate_failure("claude-opus-5-5-high", diag) == "ACCOUNT_FORBIDDEN"
    active = load_active_cooldowns()
    assert "claude-opus-5-5-high" in active
    ttl = (
        active["claude-opus-5-5-high"]["expires_at"] - active["claude-opus-5-5-high"]["recorded_at"]
    )
    assert ttl == pytest.approx(DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS, abs=2.0)

    # _COOLDOWN_REASON_RE strips nested parentheses in reason cleanly
    raw_cd_line = (
        "[PEER-COOLDOWN] Skipping grok-4.7 (75s remaining, reason: "
        "API error (status 402 Payment Required): Grok Build usage balance exhausted)"
    )
    assert (
        sanitize_progress_log_line(raw_cd_line)
        == "[PEER-COOLDOWN] Skipping grok-4.7 (75s remaining)"
    )


def test_peer_yaml_preserves_prose_inline_hash_and_edges() -> None:
    """Outside Check 2: preserve unquoted '#1152' in prose keys while keeping YAML comments/blocks intact."""
    from ccba_harness._peer_yaml import safe_load_frontmatter_yaml

    raw_verdict_yaml = "\n".join(
        [
            'request_id: "req-20261225-code-review-issue-1152-001"',
            "verdict: FINAL_ACCEPT",
            "risk_score: 1 # low risk comment must stay comment",
            "conditions:",
            "  - id: c1",
            "    description: Fix regex for Issue #1152 and anchor #L45 cleanly",
            "    blocking: false # advisory comment",
            "  - id: c2",
            '    description: "Already quoted #999 stays intact"',
            "  - id: c3",
            "    description: |",
            "      Block scalar #888 stays intact",
            "      second line",
            "# full-line comment: #777",
            "summary: Patch for Issue #1152 is robust, regression-tested, and safe to merge.",
            "subject: Review #1152: final pass",
        ]
    )
    parsed = safe_load_frontmatter_yaml(raw_verdict_yaml)
    assert isinstance(parsed, dict)
    assert parsed["risk_score"] == 1
    assert parsed["conditions"][0]["blocking"] is False
    assert (
        parsed["conditions"][0]["description"]
        == "Fix regex for Issue #1152 and anchor #L45 cleanly"
    )
    assert parsed["conditions"][1]["description"] == "Already quoted #999 stays intact"
    assert "Block scalar #888 stays intact" in parsed["conditions"][2]["description"]
    assert (
        parsed["summary"]
        == "Patch for Issue #1152 is robust, regression-tested, and safe to merge."
    )
    assert parsed["subject"] == "Review #1152: final pass"

    # Multiline plain scalar is skipped so line 2 continuation never triggers YAML error
    multiline_yaml = "request_id: req-ml\nsummary: First line text\n  continued on next line\n"
    parsed_ml = safe_load_frontmatter_yaml(multiline_yaml)
    assert isinstance(parsed_ml, dict)
    assert parsed_ml["summary"] == "First line text continued on next line"

    # Leading backtick / '@' YAML reserved indicators (replayed from fb8256f4) recover cleanly
    backtick_yaml = (
        'request_id: "req-bt"\n'
        "verdict: FINAL_ACCEPT\n"
        "conditions:\n"
        "  - id: c-bt\n"
        '    description: `"verify-ccba-harness/SKILL.md"` covers updated hash\n'
        "    blocking: false\n"
        "summary: @reviewer confirmed clean\n"
    )
    parsed_bt = safe_load_frontmatter_yaml(backtick_yaml)
    assert isinstance(parsed_bt, dict)
    assert (
        parsed_bt["conditions"][0]["description"]
        == '`"verify-ccba-harness/SKILL.md"` covers updated hash'
    )
    assert parsed_bt["summary"] == "@reviewer confirmed clean"


def test_compute_target_files_bytes_skips_excluded_artifacts_only(tmp_path: Path) -> None:
    """compute_target_files_bytes skips docs/index.html, lockfiles, and minified assets only."""
    from ccba_harness._peer_refusal_guard import (
        compute_target_files_bytes,
        is_excluded_peer_artifact_path,
    )

    (tmp_path / "docs").mkdir()
    (tmp_path / "dist").mkdir()
    (tmp_path / "src" / "docs").mkdir(parents=True)
    (tmp_path / ".md" / "peer_exchange").mkdir(parents=True)
    (tmp_path / "docs" / "index.html").write_bytes(b"h" * 250_000)
    (tmp_path / "dist" / "app.min.js").write_bytes(b"j" * 80_000)
    (tmp_path / "dist" / "app.min.css").write_bytes(b"c" * 20_000)
    (tmp_path / "dist" / "app.js.map").write_bytes(b"m" * 30_000)
    (tmp_path / "uv.lock").write_bytes(b"l" * 50_000)
    (tmp_path / ".md" / "peer_exchange" / "grok_x.md").write_bytes(b"p" * 10_000)
    (tmp_path / "src" / "app.py").write_bytes(b"a" * 120)
    (tmp_path / "src" / "docs" / "index.html").write_bytes(b"d" * 80)
    (tmp_path / "src" / "min.js").write_bytes(b"n" * 50)

    assert is_excluded_peer_artifact_path("./docs/index.html") is True
    assert is_excluded_peer_artifact_path("docs\\index.html") is True
    assert is_excluded_peer_artifact_path("src/docs/index.html") is False
    assert is_excluded_peer_artifact_path("src/min.js") is False

    total = compute_target_files_bytes(
        [
            "docs/index.html",
            "./docs/index.html",
            "dist/app.min.js",
            "dist/app.min.css",
            "dist/app.js.map",
            "uv.lock",
            ".md/peer_exchange/grok_x.md",
            "src/app.py",
            "src/docs/index.html",
            "src/min.js",
        ],
        tmp_path,
    )
    assert total == 250

    # Append-only LLM-Wiki logs/catalogs are skipped in target_files budget ONLY
    # while remaining visible to is_excluded_peer_artifact_path (auto-diff preserved)
    from ccba_harness._peer_refusal_guard import (
        DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES,
        _apply_local_size_guard,
        is_excluded_target_budget_path,
    )

    assert DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES == 384_000
    (tmp_path / ".md" / "knowledge" / "reports").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".md" / "knowledge" / "archive").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".md" / "knowledge" / "log.md").write_bytes(b"L" * 375_000)
    (tmp_path / ".md" / "knowledge" / "index.md").write_bytes(b"I" * 82_000)
    (tmp_path / ".md" / "knowledge" / "reports" / "walkthrough.md").write_bytes(b"W" * 90_000)
    (tmp_path / ".md" / "knowledge" / "archive" / "old.md").write_bytes(b"A" * 50_000)
    (tmp_path / ".md" / "knowledge" / "decisions").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".md" / "knowledge" / "decisions" / "d1.md").write_bytes(b"D" * 100)

    for wiki_rel in (
        ".md/knowledge/log.md",
        "./.md/knowledge/index.md",
        ".md\\knowledge\\reports\\walkthrough.md",
        ".md/knowledge/archive/old.md",
    ):
        assert is_excluded_target_budget_path(wiki_rel) is True
        assert is_excluded_peer_artifact_path(wiki_rel) is False

    assert is_excluded_target_budget_path(".md/knowledge/decisions/d1.md") is False
    assert (
        compute_target_files_bytes(
            [
                "src/app.py",
                ".md/knowledge/log.md",
                ".md/knowledge/index.md",
                ".md/knowledge/reports/walkthrough.md",
                ".md/knowledge/archive/old.md",
                ".md/knowledge/decisions/d1.md",
            ],
            tmp_path,
        )
        == 220
    )

    # Boundary 384,000 kept vs 384,001 dropped, and signoff_diff exemption
    (tmp_path / "src" / "edge.py").write_bytes(b"x" * 384_000)
    assert _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=1000,
        explicit_model=False,
        cwd=tmp_path,
        target_files=["src/edge.py"],
        profile="code_review",
    ) == ["local-coder", "copilot-gpt-4-1"]

    (tmp_path / "src" / "over.py").write_bytes(b"x" * 384_001)
    assert _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=1000,
        explicit_model=False,
        cwd=tmp_path,
        target_files=["src/over.py"],
        profile="code_review",
    ) == ["copilot-gpt-4-1"]

    # signoff_diff exempts target_files > 384 KB while still enforcing prompt_bytes cap
    assert _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=1000,
        explicit_model=False,
        cwd=tmp_path,
        target_files=["src/over.py"],
        profile="signoff_diff",
    ) == ["local-coder", "copilot-gpt-4-1"]
    assert _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=50_000,
        explicit_model=False,
        cwd=tmp_path,
        target_files=["src/over.py"],
        profile="signoff_diff",
    ) == ["copilot-gpt-4-1"]


def test_local_size_guard_emits_log_for_all_three_skip_reasons(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Emit [PEER-LOCAL-GUARD] stderr line for prompt, resumed-context, and target_files skips."""
    from ccba_harness._peer_failover_signals import _PROGRESS_TAG_RE
    from ccba_harness._peer_refusal_guard import _apply_local_size_guard

    # 1) prompt_bytes > max_bytes
    res = _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"], prompt_bytes=50_000, explicit_model=False, emit_log=True
    )
    assert res == ["copilot-gpt-4-1"]
    err1 = capsys.readouterr().err.strip()
    assert err1 == "[PEER-LOCAL-GUARD] Skipping local models: prompt 50000 B > 40960 B."
    assert _PROGRESS_TAG_RE.match(err1)

    # 2) resumed session context > 64,000 tokens (sid truncated to 8 chars)
    sid = "1a849896-2520-4920-ab15-cdf19ba924b4"
    sdir = tmp_path / "sessions" / "proj" / sid
    sdir.mkdir(parents=True)
    (sdir / "usage.json").write_text(
        json.dumps(
            {
                "session": {"primaryModelId": "local-coder", "reasoningTokens": 18062},
                "turns": [
                    {
                        "inputTokens": 262474,
                        "outputTokens": 11234,
                        "reasoningTokens": 9492,
                        "modelCalls": 4,
                        "primaryModelId": "local-coder",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    res2 = _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=2_000,
        explicit_model=False,
        resume_session_id=sid,
        session_root=tmp_path / "sessions",
        emit_log=True,
    )
    assert res2 == ["copilot-gpt-4-1"]
    err2 = capsys.readouterr().err.strip()
    assert (
        err2 == "[PEER-LOCAL-GUARD] Skipping local models: "
        "resumed session 1a849896 context ~67360 > 64000 tokens."
    )
    assert _PROGRESS_TAG_RE.match(err2)

    # 3) target_files > 384,000 B, emit_log=False silence, and fail-open silence
    (tmp_path / "big.py").write_bytes(b"x" * 384_001)
    assert _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=1_000,
        explicit_model=False,
        cwd=tmp_path,
        target_files=["big.py"],
        emit_log=True,
    ) == ["copilot-gpt-4-1"]
    err3 = capsys.readouterr().err.strip()
    assert err3 == "[PEER-LOCAL-GUARD] Skipping local models: target_files 384001 B > 384000 B."
    assert _PROGRESS_TAG_RE.match(err3)

    _apply_local_size_guard(
        ["local-coder", "copilot-gpt-4-1"],
        prompt_bytes=50_000,
        explicit_model=False,
        emit_log=False,
    )
    assert _apply_local_size_guard(
        ["local-coder"], prompt_bytes=50_000, explicit_model=False, emit_log=True
    ) == ["local-coder"]
    assert capsys.readouterr().err == ""


def test_masked_account_forbidden_under_429_cooldown_and_3s_abort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unmask 503 ACCOUNT_FORBIDDEN buried under 429 all_deployments_in_cooldown with 3s abort."""
    from ccba_harness._peer_failover import (
        DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS,
        handle_candidate_failure,
        has_account_forbidden_retry,
        load_active_cooldowns,
    )
    from ccba_harness._peer_watchdog import _should_abort_liveness_state

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)

    sess_root = tmp_path / "sessions"
    sid = "af9305d4-d289-4697-983a-e9961e56e68b"
    sdir = sess_root / "repo" / sid
    sdir.mkdir(parents=True)
    msg_503 = (
        "API error (status 503 Service Unavailable): [Account Forbidden / Permission Denied] "
        "[gemini-4-hydrogen-xhigh] Upstream returned HTTP 403 PERMISSION_DENIED (TOS_VIOLATION)."
    )
    msg_429 = (
        "API error (status 429 Too Many Requests): all_deployments_in_cooldown: "
        "No deployments available for selected model, Try again in 180 seconds."
    )
    base_events = [
        {"sessionUpdate": "user_message_chunk"},
        {"sessionUpdate": "retry_state", "type": "retrying", "attempt": 1, "message": msg_503},
        {"sessionUpdate": "retry_state", "type": "retrying", "attempt": 2, "message": msg_503},
        {"sessionUpdate": "retry_state", "type": "retrying", "attempt": 1, "message": msg_429},
    ]
    (sdir / "updates.jsonl").write_text(
        "\n".join(json.dumps({"params": {"update": u}}) for u in base_events) + "\n",
        encoding="utf-8",
    )

    assert has_account_forbidden_retry(sid, session_root=sess_root) is True
    assert (
        _should_abort_liveness_state(
            "phase_changed:waiting_for_model", 2.9, sid, session_root=sess_root
        )
        is False
    )
    assert (
        _should_abort_liveness_state(
            "phase_changed:waiting_for_model", 3.0, sid, session_root=sess_root
        )
        is True
    )

    diag = {
        "stderr": "",
        "stdout": "",
        "returncode": 1,
        "timed_out": False,
        "session_id": sid,
        "session_root": sess_root,
    }
    assert handle_candidate_failure("gemini-4-hydrogen-xhigh", diag) == "ACCOUNT_FORBIDDEN"
    rec = load_active_cooldowns()["gemini-4-hydrogen-xhigh"]
    assert (rec["expires_at"] - rec["recorded_at"]) == pytest.approx(
        DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS, abs=2.0
    )

    # After watchdog SIGTERM writes turn_completed(cancelled), ACCOUNT_FORBIDDEN stays preserved
    cancelled = [*base_events, {"sessionUpdate": "turn_completed", "stop_reason": "cancelled"}]
    (sdir / "updates.jsonl").write_text(
        "\n".join(json.dumps({"params": {"update": u}}) for u in cancelled) + "\n",
        encoding="utf-8",
    )
    assert handle_candidate_failure("gemini-4-hydrogen-xhigh", diag) == "ACCOUNT_FORBIDDEN"


def test_account_forbidden_retry_gap_false_positive_guards(tmp_path: Path) -> None:
    """Recovered turns, prior-turn retries, and non-waiting phases must never trigger 3s abort."""
    from ccba_harness._peer_failover import has_account_forbidden_retry
    from ccba_harness._peer_watchdog import _should_abort_liveness_state

    sess_root = tmp_path / "sessions"
    msg_503 = "API error (status 503): [Account Forbidden / Permission Denied] TOS_VIOLATION"

    def _write(sid: str, events: list[dict[str, Any]]) -> None:
        sdir = sess_root / "repo" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "updates.jsonl").write_text(
            "\n".join(json.dumps({"params": {"update": u}}) for u in events) + "\n",
            encoding="utf-8",
        )

    # 1. Recovered mid-turn via retry_state(recovered) or assistant message chunk
    _write(
        "sid-rec-1",
        [
            {"sessionUpdate": "user_message_chunk"},
            {"sessionUpdate": "retry_state", "type": "retrying", "message": msg_503},
            {"sessionUpdate": "retry_state", "type": "recovered"},
        ],
    )
    _write(
        "sid-rec-2",
        [
            {"sessionUpdate": "user_message_chunk"},
            {"sessionUpdate": "retry_state", "type": "retrying", "message": msg_503},
            {"sessionUpdate": "agent_message_chunk", "content": {"text": "ok"}},
        ],
    )
    assert has_account_forbidden_retry("sid-rec-1", session_root=sess_root) is False
    assert has_account_forbidden_retry("sid-rec-2", session_root=sess_root) is False
    assert (
        _should_abort_liveness_state(
            "phase_changed:waiting_for_model", 3.0, "sid-rec-1", session_root=sess_root
        )
        is False
    )

    # 2. Prior-turn stale ACCOUNT_FORBIDDEN isolated by new user_message_chunk
    _write(
        "sid-stale",
        [
            {"sessionUpdate": "retry_state", "type": "retrying", "message": msg_503},
            {"sessionUpdate": "turn_completed", "stop_reason": "end_turn"},
            {"sessionUpdate": "user_message_chunk"},
        ],
    )
    assert has_account_forbidden_retry("sid-stale", session_root=sess_root) is False

    # 3. Non-waiting phase (streaming_reasoning) never aborts even with retry event; plain 429 stays 15s
    _write(
        "sid-live",
        [
            {"sessionUpdate": "user_message_chunk"},
            {"sessionUpdate": "retry_state", "type": "retrying", "message": msg_503},
        ],
    )
    assert (
        _should_abort_liveness_state(
            "phase_changed:streaming_reasoning", 5.0, "sid-live", session_root=sess_root
        )
        is False
    )
    _write(
        "sid-429-wait",
        [
            {"sessionUpdate": "user_message_chunk"},
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "message": "API error (status 429): Cooldown wait 180s.",
            },
        ],
    )
    assert (
        _should_abort_liveness_state(
            "phase_changed:waiting_for_model", 10.0, "sid-429-wait", session_root=sess_root
        )
        is False
    )
    assert (
        _should_abort_liveness_state(
            "phase_changed:waiting_for_model", 15.0, "sid-429-wait", session_root=sess_root
        )
        is True
    )


def test_billing_exhaustion_4h_cooldown_and_negative_controls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Billing depletion (402/INSUFFICIENT_BALANCE) gets 4h cooldown while ordinary warnings stay 30m."""
    from ccba_harness._peer_failover import _resolve_cooldown_ttl
    from ccba_harness._peer_failover_signals import (
        _BILLING_EXHAUSTION_RE,
        classify_dispatch_failure,
        has_terminal_quota_retry,
    )

    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    sess_root = tmp_path / "sessions"

    positives = [
        "API error (status 402 Payment Required): Grok Build usage balance exhausted",
        'API error (status 403 Forbidden): AnthropicException - {"code":"INSUFFICIENT_BALANCE","message":"Insufficient account balance"}',
        "Your credit balance is too low to access the Anthropic API.",
    ]
    for idx, msg in enumerate(positives):
        assert _BILLING_EXHAUSTION_RE.search(msg) is not None
        assert _resolve_cooldown_ttl(msg) == 14400.0
        assert classify_dispatch_failure(msg, "", 1, False)[0] == "QUOTA_EXHAUSTED"
        sdir = sess_root / "repo" / f"sid-bill-pos-{idx}"
        sdir.mkdir(parents=True)
        (sdir / "updates.jsonl").write_text(
            json.dumps(
                {
                    "params": {
                        "update": {
                            "sessionUpdate": "retry_state",
                            "type": "retrying",
                            "message": msg,
                        }
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        assert has_terminal_quota_retry(f"sid-bill-pos-{idx}", session_root=sess_root) is True

    monkeypatch.setenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", "7200")
    assert _resolve_cooldown_ttl(positives[0]) == 7200.0
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)

    negatives = [
        "Warning: account balance is running low (80% used)",
        "Payment method expires in 7 days",
        "HTTP 4020 transient gateway error",
        "credit limit check ok",
    ]
    for idx, msg in enumerate(negatives):
        assert _BILLING_EXHAUSTION_RE.search(msg) is None
        assert _resolve_cooldown_ttl(msg) == 1800.0
        sdir = sess_root / "repo" / f"sid-bill-neg-{idx}"
        sdir.mkdir(parents=True)
        (sdir / "updates.jsonl").write_text(
            json.dumps(
                {
                    "params": {
                        "update": {
                            "sessionUpdate": "retry_state",
                            "type": "retrying",
                            "message": msg,
                        }
                    }
                }
            )
            + "\n",
            encoding="utf-8",
        )
        assert has_terminal_quota_retry(f"sid-bill-neg-{idx}", session_root=sess_root) is False


def test_progress_tag_family_regex_and_cost_guard_sanitization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Family tag filter captures [PREFLIGHT-COST-GUARD] & new tags, excludes [PEER-SUMMARY], strips sid."""
    from ccba_harness._peer_progress import (
        build_stderr_progress_handler,
        is_progress_line,
        sanitize_progress_log_line,
    )

    for accepted in (
        "[PREFLIGHT-COST-GUARD] Prompt 'p_r2.md' is a Pass 2+ §20.3 follow-up for same-phase session abc123",
        "[PEER-FUTURE-SIGNAL-2] future diagnostic",
        "[PREFLIGHT-NEW-GATE] future preflight",
        "[WARN-CUSTOM-CHECK] future warning",
    ):
        assert is_progress_line(accepted) is True, accepted

    for rejected in (
        "[PEER-SUMMARY] Verdict: APPROVE | Risk: 1",
        "[PEER-lowercase] invalid tag",
        "[PEER-BAD SPACE] invalid tag",
        "plain stderr line",
    ):
        assert is_progress_line(rejected) is False, rejected

    raw_cg = (
        "[PREFLIGHT-COST-GUARD] Prompt 'p_r2.md' is a Pass 2+ §20.3 follow-up for "
        "same-phase session secret-sid-9999 but requests heavy profile 'code_review'"
    )
    assert sanitize_progress_log_line(raw_cg) == "[PREFLIGHT-COST-GUARD] heavy follow-up blocked"

    log_path = tmp_path / "live_progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))
    notifs: list[dict[str, Any]] = []
    handler = build_stderr_progress_handler("peer_dispatch", "tok-cg", notifs.append, lambda: False)
    handler(raw_cg + "\n")
    persisted = log_path.read_text(encoding="utf-8")
    assert "[PREFLIGHT-COST-GUARD] heavy follow-up blocked" in persisted
    assert "secret-sid-9999" not in persisted
    assert len(notifs) == 1
    assert "secret-sid-9999" not in notifs[0]["params"]["message"]
