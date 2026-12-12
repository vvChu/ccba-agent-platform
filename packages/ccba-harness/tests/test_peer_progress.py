"""Tests for _peer_progress, workspace escape detection, fork bloat warning, and signoff budget."""

from __future__ import annotations

import json
import os
import stat
import threading
from pathlib import Path

import pytest

from ccba_harness._peer_profiles import PROFILE_SPECS
from ccba_harness._peer_progress import (
    PeerProgressTracker,
    append_live_progress_line,
    detect_workspace_escape_paths,
    extract_cmd_model,
    is_progress_line,
    resolve_live_progress_log_path,
    sanitize_progress_log_line,
    warn_if_workspace_escaped,
)
from ccba_harness._peer_refusal_guard import warn_fork_chain_bloat
from ccba_harness._peer_watchdog import _resolve_grok_profile_options, prepare_effective_prompt_file


@pytest.mark.fast
def test_progress_tracker_transitions_dedup_starting_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify state transition emissions, streaming dedup, starting heartbeat, and path caching."""
    sroot = tmp_path / "sessions"
    sid = "12345678-1111-2222-3333-444444444444"
    ev_dir = sroot / "proj" / sid
    ev_dir.mkdir(parents=True)
    log_path = tmp_path / "state" / "live.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))

    tracker = PeerProgressTracker(
        sid, "claude-opus-5-5-high", start_time=100.0, session_root=sroot, interval_seconds=30.0
    )
    assert tracker.resolve_events_path() is None
    assert tracker.poll(None, None, now=110.0) is None
    starting_line = tracker.poll(None, None, now=131.0)
    assert starting_line is not None and "state=starting" in starting_line

    ev_file = ev_dir / "events.jsonl"
    ev_file.write_text('{"type": "turn_started"}\n', encoding="utf-8")
    assert tracker.resolve_events_path() == ev_file
    assert tracker.resolve_events_path() == ev_file  # Cached hit

    first_stream = tracker.poll("phase_changed:streaming_reasoning", 1.0, now=132.0)
    assert first_stream is not None and "state=phase_changed:streaming_reasoning" in first_stream
    assert tracker.poll("phase_changed:streaming_reasoning", 2.0, now=135.0) is None
    hb = tracker.poll("phase_changed:streaming_reasoning", 32.0, now=163.0)
    assert hb is not None and "elapsed=63s" in hb

    disabled = PeerProgressTracker(sid, "grok-4.7", start_time=100.0, interval_seconds=0.0)
    assert disabled.poll(None, None, now=200.0) is None
    assert "[PEER-PROGRESS]" in capsys.readouterr().err
    assert log_path.is_file()


@pytest.mark.fast
def test_live_progress_log_sanitization_xdg_symlink_perms_and_rotation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify metadata sanitization, XDG validation, symlink/chmod safety, and 200-line rotation."""
    assert is_progress_line("[PEER-PROGRESS] model=x") is True
    assert is_progress_line("random stdout text") is False

    fail_sanitized = sanitize_progress_log_line(
        "[PEER-FAILOVER] grok-4.7 failed (QUOTA_EXHAUSTED, wasted 10 tok / $0.0100): secret\nline"
    )
    assert (
        fail_sanitized
        == "[PEER-FAILOVER] grok-4.7 failed (QUOTA_EXHAUSTED, wasted 10 tok / $0.0100)"
    )
    cd_sanitized = sanitize_progress_log_line(
        "[PEER-COOLDOWN] Skipping grok-4.7 (300s remaining, reason: raw internal payload)"
    )
    assert cd_sanitized == "[PEER-COOLDOWN] Skipping grok-4.7 (300s remaining)"

    monkeypatch.delenv("CCBA_PEER_PROGRESS_LOG", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "active")
    assert resolve_live_progress_log_path() is None

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setenv("XDG_STATE_HOME", "relative/state")
    assert (
        resolve_live_progress_log_path()
        == Path.home() / ".local" / "state" / "ccba-peer" / "live_progress.log"
    )

    abs_xdg = tmp_path / "xdg_state"
    monkeypatch.setenv("XDG_STATE_HOME", str(abs_xdg))
    resolved = resolve_live_progress_log_path()
    assert resolved == abs_xdg / "ccba-peer" / "live_progress.log"

    # Symlink guard fails open without modifying target
    real_target = tmp_path / "outside.txt"
    real_target.write_text("KEEP\n", encoding="utf-8")
    sym_log = tmp_path / "sym.log"
    sym_log.symlink_to(real_target)
    append_live_progress_line("[PEER-PROGRESS] test", log_path=sym_log)
    assert real_target.read_text(encoding="utf-8") == "KEEP\n"

    # Permissions (0700 dir / 0600 file), bounded rotation, and concurrent writers
    state_log = abs_xdg / "ccba-peer" / "live_progress.log"
    for i in range(60):
        append_live_progress_line(f"[PEER-PROGRESS] seq={i}", log_path=state_log, max_lines=50)
    assert len(state_log.read_text(encoding="utf-8").splitlines()) == 50
    if os.name != "nt":
        assert stat.S_IMODE(state_log.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(state_log.stat().st_mode) == 0o600

        # Pre-existing 0o755 parent retains its permissions when CCBA_PEER_PROGRESS_LOG points there
        shared_dir = tmp_path / "shared_dir"
        shared_dir.mkdir(mode=0o755)
        os.chmod(shared_dir, 0o755)
        append_live_progress_line("[PEER-PROGRESS] keep-mode", log_path=shared_dir / "peer.log")
        assert stat.S_IMODE(shared_dir.stat().st_mode) == 0o755
        assert (shared_dir / "peer.log").is_file()

        # World-writable without sticky bit (0o777) fails open without writing
        unsafe_dir = tmp_path / "unsafe_dir"
        unsafe_dir.mkdir()
        os.chmod(unsafe_dir, 0o777)
        append_live_progress_line("[PEER-PROGRESS] skip", log_path=unsafe_dir / "peer.log")
        assert not (unsafe_dir / "peer.log").exists()

    assert extract_cmd_model(["grok", "-m", "grok-4.7"]) == "grok-4.7"
    assert extract_cmd_model(["grok", "--model", "claude-opus-5-5-high"]) == "claude-opus-5-5-high"
    assert extract_cmd_model(["grok", "--model=gemini-4-carbon-high"]) == "gemini-4-carbon-high"

    errs: list[Exception] = []

    def _writer(tid: int) -> None:
        try:
            for k in range(10):
                append_live_progress_line(
                    f"[PEER-PROGRESS] t={tid}-{k}", log_path=state_log, max_lines=50
                )
        except Exception as exc:  # pragma: no cover
            errs.append(exc)

    threads = [threading.Thread(target=_writer, args=(idx,)) for idx in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3.0)
    assert not errs
    assert len(state_log.read_text(encoding="utf-8").splitlines()) == 50


@pytest.mark.fast
def test_workspace_escape_detector_handles_valid_home_ws_and_blocks_escapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Structured tool-arg detector ignores string literals & valid ws paths; flags real escapes."""
    ws = tmp_path / "home" / "vvc" / "repo"
    (ws / "src").mkdir(parents=True)
    (ws / "src" / "app.py").write_text("x = '/home/vvc'\n", encoding="utf-8")
    outside = tmp_path / "home" / "vvc"
    sroot = tmp_path / "sessions"
    sid = "sess-escape-001"
    sdir = sroot / "proj" / sid
    sdir.mkdir(parents=True)

    records = [
        {"type": "user", "content": "Review diff. Ignore '/home/vvc/Documents/Test idea/venv/'"},
        {
            "type": "assistant",
            "tool_calls": [
                {
                    "name": "read_file",
                    "arguments": json.dumps({"target_file": str(ws / "src" / "app.py")}),
                },
                {
                    "name": "grep",
                    "arguments": json.dumps({"path": "src", "pattern": "node_modules"}),
                },
                {"name": "grep", "arguments": json.dumps({"path": str(outside)})},
                {
                    "name": "read_file",
                    "arguments": json.dumps({"target_file": str(ws / ".venv" / "lib" / "x.py")}),
                },
            ],
        },
    ]
    (sdir / "chat_history.jsonl").write_text(
        "\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8"
    )

    monkeypatch.setenv("PYTEST_CURRENT_TEST", "active")
    monkeypatch.delenv("CCBA_PEER_SESSION_ROOT", raising=False)
    assert detect_workspace_escape_paths(sid, ws) == []

    hits = warn_if_workspace_escaped(sid, ws, session_root=sroot)
    assert hits == [str(outside), str(ws / ".venv" / "lib" / "x.py")]
    assert "[WARN-WORKSPACE-ESCAPE]" in capsys.readouterr().err

    # Auto-Synthesis list-block user turn preserves detection of the preceding escape turn
    synth_records = [
        *records,
        {
            "type": "user",
            "content": [
                {
                    "type": "text",
                    "text": "You are synthesizing the final peer audit verdict from evidence.",
                }
            ],
        },
        {"type": "assistant", "content": "---\nverdict: APPROVE\n---\n"},
    ]
    (sdir / "chat_history.jsonl").write_text(
        "\n".join(json.dumps(r) for r in synth_records) + "\n", encoding="utf-8"
    )
    assert detect_workspace_escape_paths(sid, ws, session_root=sroot) == [
        str(outside),
        str(ws / ".venv" / "lib" / "x.py"),
    ]

    # No user record in bounded tail -> skips detection cleanly (no false positives)
    no_user_sid = "sess-no-user"
    no_user_dir = sroot / "proj" / no_user_sid
    no_user_dir.mkdir(parents=True)
    (no_user_dir / "chat_history.jsonl").write_text(
        json.dumps(
            {"type": "assistant", "tool_calls": [{"name": "grep", "arguments": {"path": "/tmp"}}]}
        )
        + "\n",
        encoding="utf-8",
    )
    assert detect_workspace_escape_paths(no_user_sid, ws, session_root=sroot) == []


@pytest.mark.fast
def test_fork_chain_bloat_warning_and_signoff_effective_profile_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify [WARN-FORK-CHAIN-BLOAT] thresholds and [SIGNOFF BUDGET] wiring via _resolve_grok_profile_options."""
    prompt = tmp_path / "prompt_signoff.md"
    prompt.write_text("---\nrequest_id: req-s\n---\n\nCheck COND-01.\n", encoding="utf-8")

    assert warn_fork_chain_bloat(prompt, "sess-1234", 50_000) is False
    assert warn_fork_chain_bloat(prompt, "sess-1234", 120_000) is True
    assert "[WARN-FORK-CHAIN-BLOAT]" in capsys.readouterr().err

    monkeypatch.setenv("CCBA_PEER_FORK_BLOAT_WARN_TOKENS", "0")
    assert warn_fork_chain_bloat(prompt, "sess-1234", 500_000) is False

    opts = _resolve_grok_profile_options(
        PROFILE_SPECS["signoff_diff"],
        None,
        None,
        None,
        False,
        "parent-sid-1",
        True,
        prompt,
        effective_profile="signoff_diff",
    )
    assert opts["effective_profile"] == "signoff_diff"
    assert opts["max_turns"] == 4
    assert opts["tools"] == ["read_file", "grep", "list_dir"]
    eff, tmp_p = prepare_effective_prompt_file(prompt, opts)
    try:
        rendered = eff.read_text(encoding="utf-8")
        assert "[SIGNOFF BUDGET]" in rendered
        assert "<= 2 tool-using turns, <= 6 total tool calls" in rendered
    finally:
        if tmp_p is not None:
            tmp_p.unlink(missing_ok=True)
