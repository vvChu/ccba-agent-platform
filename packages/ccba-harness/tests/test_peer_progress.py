"""Tests for _peer_progress, workspace escape detection, fork bloat warning, and signoff budget."""

from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path
from textwrap import dedent

import pytest

from ccba_harness._peer_profiles import PROFILE_SPECS
from ccba_harness._peer_progress import (
    PeerProgressTracker,
    _terminate_proc_tree,
    append_live_progress_line,
    detect_workspace_escape_paths,
    extract_cmd_model,
    is_peer_shutdown_requested,
    is_progress_line,
    peer_sigterm_guard,
    resolve_live_progress_log_path,
    sanitize_progress_log_line,
    track_active_grok_proc_spawn,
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


def _assert_pid_gone(pid: int, timeout: float = 1.5) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.02)
    pytest.fail(f"Process {pid} remained alive after {timeout}s")


def _wait_ready_pids(ready_file: Path, expected_count: int, timeout: float = 5.0) -> list[int]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if ready_file.is_file():
            lines = [
                ln.strip()
                for ln in ready_file.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            ]
            if len(lines) >= expected_count:
                return [int(ln) for ln in lines[:expected_count]]
        time.sleep(0.02)
    pytest.fail(f"Timed out waiting for {expected_count} PIDs in {ready_file}")


@pytest.mark.fast
def test_peer_io_helpers_reexported_from_refusal_guard() -> None:
    """Verify D2 helper extraction preserves identical symbols on ccba_harness.peer."""
    from ccba_harness import _peer_refusal_guard as refusal
    from ccba_harness import peer

    assert peer.atomic_write_bytes is refusal.atomic_write_bytes
    assert peer.atomic_write_text is refusal.atomic_write_text
    assert peer.safe_read_and_hash is refusal.safe_read_and_hash
    for sym in ("atomic_write_bytes", "atomic_write_text", "safe_read_and_hash"):
        assert hasattr(peer, sym)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGTERM/killpg only")
def test_sigterm_guard_cleanup_spawn_deferral_and_thread_safety() -> None:
    """Verify COND-01 outermost _SHUTDOWN_EVENT cleanup, COND-02 spawn deferral, and non-main no-op."""
    import ccba_harness._peer_progress as pp

    prev = signal.getsignal(signal.SIGTERM)
    with pytest.raises(SystemExit) as exc_info:
        with peer_sigterm_guard(grace_timeout=0.1):
            with peer_sigterm_guard(grace_timeout=0.1):
                os.kill(os.getpid(), signal.SIGTERM)
    assert exc_info.value.code == 143
    assert is_peer_shutdown_requested() is False
    assert signal.getsignal(signal.SIGTERM) is prev

    # Spawn-deferral holds SIGTERM across spawn_fn, terminates spawned proc, then raises 143
    spawned: list[subprocess.Popen[str]] = []

    def _defer_spawn() -> subprocess.Popen[str]:
        os.kill(os.getpid(), signal.SIGTERM)
        p = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        spawned.append(p)
        return p

    with pytest.raises(SystemExit) as exc_defer:
        with peer_sigterm_guard(grace_timeout=0.2):
            with track_active_grok_proc_spawn(_defer_spawn, grace_timeout=0.2):
                pytest.fail("track_active_grok_proc_spawn should have raised SystemExit(143)")
    assert exc_defer.value.code == 143
    assert len(spawned) == 1
    _assert_pid_gone(spawned[0].pid)
    assert is_peer_shutdown_requested() is False
    assert pp._SPAWN_DEFER_DEPTH == 0

    # OSError inside spawn_fn restores _SPAWN_DEFER_DEPTH cleanly
    def _failing_spawn() -> subprocess.Popen[str]:
        raise OSError("boom")

    with peer_sigterm_guard(grace_timeout=0.1):
        with pytest.raises(OSError, match="boom"):
            with track_active_grok_proc_spawn(_failing_spawn):
                pass
        assert pp._SPAWN_DEFER_DEPTH == 0

    # Non-main thread peer_sigterm_guard is a safe no-op
    errs: list[Exception] = []

    def _worker() -> None:
        try:
            with peer_sigterm_guard(grace_timeout=0.1):
                pass
        except Exception as exc:  # pragma: no cover
            errs.append(exc)

    t = threading.Thread(target=_worker)
    t.start()
    t.join(timeout=2.0)
    assert not errs


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGTERM/killpg only")
@pytest.mark.parametrize("ignore_sigterm", [False, True])
def test_outside_check_real_os_sigterm_kills_detached_child_before_2s(
    tmp_path: Path, ignore_sigterm: bool
) -> None:
    """Outside check: real killpg(SIGTERM) terminates start_new_session=True child < 1.8s."""
    ready = tmp_path / "ready.txt"
    child_code = (
        "import os, pathlib, signal, sys, time; "
        f"signal.signal(signal.SIGTERM, signal.SIG_IGN) if {ignore_sigterm!r} else None; "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8'); "
        "time.sleep(30)"
    )
    parent_script = dedent("""
        import subprocess, sys, time
        from ccba_harness._peer_progress import peer_sigterm_guard, track_active_grok_proc_spawn
        cmd = [sys.executable, "-c", sys.argv[1], sys.argv[2]]
        with peer_sigterm_guard(grace_timeout=0.3):
            with track_active_grok_proc_spawn(
                lambda: subprocess.Popen(
                    cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                ),
                grace_timeout=0.3,
            ) as proc:
                if proc is not None:
                    time.sleep(30)
    """)
    src_root = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": src_root}
    parent = subprocess.Popen(
        [sys.executable, "-c", parent_script, child_code, str(ready)],
        start_new_session=True,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        child_pid = _wait_ready_pids(ready, 1)[0]
        t0 = time.monotonic()
        os.killpg(os.getpgid(parent.pid), signal.SIGTERM)
        rc = parent.wait(timeout=1.8)
        elapsed = time.monotonic() - t0
        assert rc == 143
        assert elapsed < 1.8
        _assert_pid_gone(child_pid)
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=1.0)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGTERM/killpg only")
def test_outside_check_terminate_proc_tree_sweeps_grandchild_after_leader_exits(
    tmp_path: Path,
) -> None:
    """COND-02: saved pgid sweeps surviving SIG_IGN grandchild after session leader exits."""
    ready = tmp_path / "grandchild.txt"
    gc_code = (
        "import os, pathlib, signal, sys, time; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "pathlib.Path(sys.argv[1]).write_text(str(os.getpid()), encoding='utf-8'); "
        "time.sleep(30)"
    )
    leader_code = (
        "import os, subprocess, sys; "
        "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], "
        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        "os._exit(0)"
    )
    leader = subprocess.Popen(
        [sys.executable, "-c", leader_code, gc_code, str(ready)],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    gc_pid = _wait_ready_pids(ready, 1)[0]
    deadline = time.monotonic() + 2.0
    while leader.poll() is None and time.monotonic() < deadline:
        time.sleep(0.02)
    assert leader.poll() is not None
    os.kill(gc_pid, 0)  # Grandchild still alive after leader exited
    _terminate_proc_tree(leader, grace_timeout=0.15)
    _assert_pid_gone(gc_pid)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX SIGTERM/killpg only")
def test_outside_check_parallel_co_review_sigterm_kills_all_children_no_failover(
    tmp_path: Path,
) -> None:
    """Outside check: SIGTERM during parallel workers kills all children and skips fallback candidate."""
    ready = tmp_path / "pids.txt"
    fallback_marker = tmp_path / "fallback_ran.txt"
    script = dedent("""
        import pathlib, subprocess, sys, threading
        from concurrent.futures import ThreadPoolExecutor
        from ccba_harness._peer_failover import run_candidates_with_failover
        from ccba_harness._peer_progress import (
            peer_sigterm_guard, track_active_grok_proc_spawn, wait_peer_shutdown,
        )
        ready, fb_mark = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
        lock = threading.Lock()
        child_code = "import time; time.sleep(30)"

        def dispatch(cand, _diag, _fb):
            if cand != "c1":
                fb_mark.write_text(cand, encoding="utf-8")
                return False
            with track_active_grok_proc_spawn(
                lambda: subprocess.Popen(
                    [sys.executable, "-c", child_code],
                    start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            ) as p:
                if p is None:
                    return False
                with lock:
                    with ready.open("a", encoding="utf-8") as fh:
                        fh.write(f"{p.pid}\\n")
                while p.poll() is None and not wait_peer_shutdown(0.1):
                    pass
            return False

        with peer_sigterm_guard(grace_timeout=0.3):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futs = [pool.submit(run_candidates_with_failover, ["c1", "c2"], "c1", False, dispatch) for _ in range(2)]
                [f.result() for f in futs]
    """)
    src_root = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": src_root}
    parent = subprocess.Popen(
        [sys.executable, "-c", script, str(ready), str(fallback_marker)],
        start_new_session=True,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        pids = _wait_ready_pids(ready, 2)
        t0 = time.monotonic()
        os.killpg(os.getpgid(parent.pid), signal.SIGTERM)
        rc = parent.wait(timeout=1.8)
        assert rc == 143
        assert (time.monotonic() - t0) < 1.8
        for pid in pids:
            _assert_pid_gone(pid)
        assert not fallback_marker.exists()
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=1.0)


def test_detect_and_warn_session_compaction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify [WARN-SESSION-COMPACTED] fires once when chat_history contains compaction_meta."""
    from ccba_harness._peer_progress import (
        detect_session_compaction,
        is_progress_line,
        warn_if_workspace_escaped,
    )

    sess_root = tmp_path / "sessions"
    sid = "ec9be9ea-0655-4afb-8ea1-e2a3e33b3c5e"
    sdir = sess_root / "repo" / sid
    sdir.mkdir(parents=True)
    (sdir / "chat_history.jsonl").write_text(
        json.dumps({"type": "system", "content": "sys"})
        + "\n"
        + json.dumps({"type": "user", "synthetic_reason": "compaction_meta", "content": "summary"})
        + "\n",
        encoding="utf-8",
    )
    log_path = tmp_path / "live_progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_path))
    monkeypatch.delenv("CCBA_PEER_MCP_MANAGED", raising=False)

    assert detect_session_compaction(sid, session_root=sess_root) is True
    assert warn_if_workspace_escaped(sid, tmp_path, session_root=sess_root) == []
    err = capsys.readouterr().err
    assert "[WARN-SESSION-COMPACTED]" in err
    assert is_progress_line(err.strip().splitlines()[-1]) is True
    assert "[WARN-SESSION-COMPACTED]" in log_path.read_text(encoding="utf-8")

    # Clean session without compaction_meta stays silent
    sid_ok = "11111111-2222-3333-4444-555555555555"
    ok_dir = sess_root / "repo" / sid_ok
    ok_dir.mkdir(parents=True)
    (ok_dir / "chat_history.jsonl").write_text(
        json.dumps({"type": "user", "content": "hello"}) + "\n", encoding="utf-8"
    )
    assert detect_session_compaction(sid_ok, session_root=sess_root) is False
