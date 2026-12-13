"""Regression tests for Peer Review Hardening (F1-F6)."""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path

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
