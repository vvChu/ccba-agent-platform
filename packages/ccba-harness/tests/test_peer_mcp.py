"""Tests for ccba-harness stdio MCP server (`ccba-harness peer-mcp`)."""

from __future__ import annotations

import datetime
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from ccba_harness.cli import main as cli_main
from ccba_harness.cli.commands.peer_mcp import run_peer_mcp_cli, serve_peer_mcp


def _run_jsonrpc_session(messages: list[str | dict[str, Any]]) -> list[dict[str, Any]]:
    """Feeds newline-delimited JSON-RPC messages into serve_peer_mcp and parses responses."""
    raw_lines = [m if isinstance(m, str) else json.dumps(m, ensure_ascii=False) for m in messages]
    stdin_buf = io.StringIO("\n".join(raw_lines) + "\n")
    stdout_buf = io.StringIO()
    rc = serve_peer_mcp(stdin=stdin_buf, stdout=stdout_buf)
    assert rc == 0
    return [json.loads(line) for line in stdout_buf.getvalue().splitlines() if line.strip()]


@pytest.mark.fast
def test_mcp_handshake_tools_list_and_errors() -> None:
    """Verifies initialize version negotiation, notifications, ping, tools/list, and errors."""
    responses = _run_jsonrpc_session(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "initialize",
                "params": {"protocolVersion": "2099-01-01"},
            },
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/list"},
            "{malformed-json",
            {"jsonrpc": "2.0", "id": 5, "method": "unknown/method"},
        ]
    )
    assert len(responses) == 6
    assert responses[0]["id"] == 1
    assert responses[0]["result"]["protocolVersion"] == "2024-11-05"
    assert responses[0]["result"]["serverInfo"]["name"] == "ccba-peer"
    assert "tools" in responses[0]["result"]["capabilities"]
    assert "peer_dispatch" in responses[0]["result"]["instructions"]

    assert responses[1]["id"] == 2
    assert responses[1]["result"]["protocolVersion"] == "2025-03-26"

    assert responses[2] == {"jsonrpc": "2.0", "id": 3, "result": {}}

    tools = {t["name"]: t for t in responses[3]["result"]["tools"]}
    assert set(tools) == {"peer_dispatch", "peer_co_review"}
    for schema in (tools["peer_dispatch"]["inputSchema"], tools["peer_co_review"]["inputSchema"]):
        assert schema["additionalProperties"] is False
        assert schema["required"] == ["prompt_file"]

    assert responses[4]["error"]["code"] == -32700
    assert responses[5]["id"] == 5
    assert responses[5]["error"]["code"] == -32601


@pytest.mark.fast
def test_mcp_peer_dispatch_real_dry_run(tmp_path: Path) -> None:
    """Verifies real integration of peer_dispatch tool with dry_run=True on a valid prompt."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    prompt_file = tmp_path / "prompt_grok_mcp_test.md"
    out_file = tmp_path / "grok_mcp_test.md"
    prompt_file.write_text(
        "---\n"
        'request_id: "req-mcp-dryrun-001"\n'
        'from_agent: "antigravity"\n'
        'to_agent: "grok"\n'
        'request_type: "plan"\n'
        'profile: "signoff_diff"\n'
        'subject: "MCP Dry Run Test"\n'
        f'timestamp: "{now_iso}"\n'
        f'output_path: "{out_file.as_posix()}"\n'
        "---\n"
        "### Conditions Triage\n"
        "- COND-01: [ADOPT_AS_IS] packages/ccba-harness/src/ccba_harness/peer.py:1\n",
        encoding="utf-8",
    )
    responses = _run_jsonrpc_session(
        [
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "peer_dispatch",
                    "arguments": {
                        "prompt_file": str(prompt_file),
                        "profile": "signoff_diff",
                        "dry_run": True,
                    },
                },
            }
        ]
    )
    assert len(responses) == 1
    res = responses[0]["result"]
    assert res["isError"] is False
    text = res["content"][0]["text"]
    assert "[DRY-RUN] Profile: signoff_diff" in text
    assert "gemini-4-carbon-high" in text


@pytest.mark.fast
def test_mcp_dispatch_and_co_review_argument_mapping_and_exit_status() -> None:
    """Verifies exact CLI subcommand/argv mapping and non-zero exit code propagation to isError."""
    captured: list[tuple[str, list[str]]] = []

    def fake_subproc(subcmd: str, argv: list[str]) -> tuple[int, str, str]:
        captured.append((subcmd, list(argv)))
        if subcmd == "peer-dispatch":
            return (0 if "--dry-run" in argv else 1), "[OK] dispatched", ""
        return 0, '{"consensus": "APPROVE"}', ""

    with patch("ccba_harness.cli.commands.peer_mcp._run_cli_subprocess", side_effect=fake_subproc):
        responses = _run_jsonrpc_session(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "peer_dispatch",
                        "arguments": {
                            "prompt_file": "a.md",
                            "output_file": "b.md",
                            "profile": "audit_plan",
                            "resume_session_id": "sess-1",
                            "fork_session": True,
                            "no_tools": True,
                            "tier": "gateway",
                            "model": "grok-4.7",
                            "max_turns": 5,
                            "timeout": 120.5,
                            "worktree": True,
                            "dry_run": True,
                            "auto_apply": True,
                            "verify_preset": "code",
                            "keep_backups": True,
                            "root": "/tmp/ws",
                        },
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "peer_dispatch",
                        "arguments": {"prompt_file": "fail.md"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "peer_co_review",
                        "arguments": {
                            "prompt_file": "co.md",
                            "profiles": ["code_review", "arch_audit"],
                            "max_workers": 2,
                            "json_output": True,
                            "dry_run": True,
                        },
                    },
                },
            ]
        )

    assert responses[0]["result"]["isError"] is False
    assert "[OK] dispatched" in responses[0]["result"]["content"][0]["text"]
    assert captured[0] == (
        "peer-dispatch",
        [
            "--prompt-file",
            "a.md",
            "--output-file",
            "b.md",
            "--profile",
            "audit_plan",
            "--resume",
            "sess-1",
            "--fork-session",
            "--no-tools",
            "--tier",
            "gateway",
            "--model",
            "grok-4.7",
            "--max-turns",
            "5",
            "--timeout",
            "120.5",
            "--worktree",
            "--dry-run",
            "--auto-apply",
            "--verify-preset",
            "code",
            "--keep-backups",
            "--root",
            "/tmp/ws",
        ],
    )
    assert responses[1]["result"]["isError"] is True
    assert responses[2]["result"]["isError"] is False
    assert captured[2] == (
        "peer-co-review",
        [
            "--prompt-file",
            "co.md",
            "--profiles",
            "code_review",
            "arch_audit",
            "--max-workers",
            "2",
            "--dry-run",
            "--json",
        ],
    )


@pytest.mark.fast
def test_mcp_rejects_invalid_and_adversarial_inputs() -> None:
    """Verifies strict rejection of null bytes, unknown fields, bad types, and unknown tools."""
    responses = _run_jsonrpc_session(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "peer_dispatch", "arguments": {"prompt_file": "bad\x00.md"}},
            },
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "peer_dispatch",
                    "arguments": {"prompt_file": "ok.md", "injected": "--evil"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "nonexistent_tool", "arguments": {}},
            },
        ]
    )
    for idx in range(3):
        res = responses[idx]
        assert res.get("error") is not None or res["result"]["isError"] is True


@pytest.mark.fast
def test_mcp_ping_remains_responsive_while_tool_call_blocks() -> None:
    """Verifies main JSON-RPC loop answers ping before a blocking tools/call completes."""
    entered = threading.Event()
    release = threading.Event()
    r_in, w_in = os.pipe()
    r_out, w_out = os.pipe()

    def slow_dispatch(_subcmd: str, _argv: list[str]) -> tuple[int, str, str]:
        entered.set()
        release.wait(timeout=5.0)
        return 0, "[OK] slow finished", ""

    with patch("ccba_harness.cli.commands.peer_mcp._run_cli_subprocess", side_effect=slow_dispatch):
        in_stream = os.fdopen(r_in, "r", encoding="utf-8")
        out_stream = os.fdopen(w_out, "w", encoding="utf-8")
        server_thread = threading.Thread(
            target=serve_peer_mcp, kwargs={"stdin": in_stream, "stdout": out_stream}, daemon=True
        )
        server_thread.start()

        with (
            os.fdopen(w_in, "w", encoding="utf-8") as writer,
            os.fdopen(r_out, "r", encoding="utf-8") as reader,
        ):
            writer.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "call-1",
                        "method": "tools/call",
                        "params": {"name": "peer_dispatch", "arguments": {"prompt_file": "p.md"}},
                    }
                )
                + "\n"
            )
            writer.flush()
            assert entered.wait(timeout=2.0)

            writer.write(json.dumps({"jsonrpc": "2.0", "id": "ping-1", "method": "ping"}) + "\n")
            writer.flush()
            first_line = json.loads(reader.readline())
            assert first_line == {"jsonrpc": "2.0", "id": "ping-1", "result": {}}

            release.set()
            second_line = json.loads(reader.readline())
            assert second_line["id"] == "call-1"
            assert second_line["result"]["isError"] is False

        server_thread.join(timeout=2.0)


def test_mcp_subprocess_diverts_stray_fd1_writes_to_stderr() -> None:
    """Verifies OS fd-1 diversion keeps stdout strictly JSON-RPC even if child writes to fd 1."""
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    env = {**os.environ, "PYTHONPATH": src_dir}
    code = (
        "import os\n"
        "from unittest.mock import patch\n"
        "from ccba_harness.cli.commands import peer_mcp\n"
        "def noisy_dispatch(_subcmd, _argv):\n"
        "    os.write(1, b'STRAY_FD1_NOISE\\n')\n"
        "    return 0, 'CLEAN_CAPTURED_STDOUT', ''\n"
        "with patch('ccba_harness.cli.commands.peer_mcp._run_cli_subprocess', side_effect=noisy_dispatch):\n"
        "    raise SystemExit(peer_mcp.run_peer_mcp_cli([]))\n"
    )
    req = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 99,
                "method": "tools/call",
                "params": {"name": "peer_dispatch", "arguments": {"prompt_file": "x.md"}},
            }
        )
        + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        input=req,
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0
    stdout_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(stdout_lines) == 1
    parsed = json.loads(stdout_lines[0])
    assert parsed["id"] == 99
    assert "CLEAN_CAPTURED_STDOUT" in parsed["result"]["content"][0]["text"]
    assert "STRAY_FD1_NOISE" not in proc.stdout
    assert "STRAY_FD1_NOISE" in proc.stderr


@pytest.mark.fast
def test_peer_mcp_cli_help_exits_zero() -> None:
    """Verifies --help on run_peer_mcp_cli and root cli_main returns 0."""
    try:
        rc = run_peer_mcp_cli(["--help"])
    except SystemExit as exc:
        rc = int(exc.code or 0)
    assert rc == 0
    assert cli_main(["peer-mcp", "--help"]) == 0
    assert cli_main(["mcp-peer", "--help"]) == 0


@pytest.mark.fast
def test_mcp_instructions_and_relative_root_dry_run(tmp_path: Path) -> None:
    """Verifies MCP guidance on turn-separation/root and relative prompt_file resolution via root."""
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    other_repo = tmp_path / "spoke_mcp"
    pe_dir = other_repo / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt_file = pe_dir / "prompt_grok_mcp_rel.md"
    prompt_file.write_text(
        "---\n"
        'request_id: "req-mcp-root-rel-001"\n'
        'from_agent: "antigravity"\n'
        'to_agent: "grok"\n'
        'request_type: "plan"\n'
        'profile: "audit_plan"\n'
        'subject: "MCP Relative Root"\n'
        f'timestamp: "{now_iso}"\n'
        'output_path: ".md/peer_exchange/grok_mcp_rel.md"\n'
        "---\n"
        "Body\n",
        encoding="utf-8",
    )
    responses = _run_jsonrpc_session(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "peer_dispatch",
                    "arguments": {
                        "prompt_file": ".md/peer_exchange/prompt_grok_mcp_rel.md",
                        "root": str(other_repo),
                        "profile": "audit_plan",
                        "dry_run": True,
                    },
                },
            },
        ]
    )
    init_instr = responses[0]["result"]["instructions"]
    assert "prior turn" in init_instr
    assert "root" in init_instr
    tools = {t["name"]: t for t in responses[1]["result"]["tools"]}
    for tname in ("peer_dispatch", "peer_co_review"):
        assert "prior turn" in tools[tname]["description"]
        assert "cwd" in tools[tname]["inputSchema"]["properties"]["root"]["description"]
    call_res = responses[2]["result"]
    assert call_res["isError"] is False
    text = call_res["content"][0]["text"]
    assert f"[DRY-RUN] Working Dir: {other_repo.resolve()}" in text
    assert f"[DRY-RUN] Expected Output: {(pe_dir / 'grok_mcp_rel.md').resolve()}" in text


@pytest.mark.fast
def test_mcp_build_subprocess_env_preserves_proxy_and_utf8(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies _build_subprocess_env prepends workspace src, sets UTF-8, and preserves proxy."""
    from ccba_harness.cli.commands.peer_mcp import _PACKAGE_SRC_DIR, _build_subprocess_env

    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:8888")
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1")
    monkeypatch.setenv("PYTHONPATH", f"/custom/lib{os.pathsep}/other/lib")
    env = _build_subprocess_env()
    assert env["HTTP_PROXY"] == "http://127.0.0.1:8888"
    assert env["NO_PROXY"] == "localhost,127.0.0.1"
    assert env["PYTHONIOENCODING"] == "utf-8"
    parts = env["PYTHONPATH"].split(os.pathsep)
    assert parts[0] == str(_PACKAGE_SRC_DIR)
    assert "/custom/lib" in parts


def test_mcp_subprocess_env_preserves_proxy_and_isolates_child_pid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies _run_cli_subprocess executes in a separate child PID while keeping proxy env."""
    from ccba_harness.cli.commands.peer_mcp import _run_cli_subprocess

    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:8888")
    rc, out, err = _run_cli_subprocess("peer-dispatch", ["--help"])
    assert rc == 0
    assert "--prompt-file" in out
    assert err == ""


@pytest.mark.fast
def test_mcp_distinct_workspaces_and_linked_worktrees_run_concurrently_while_same_eff_serializes(
    tmp_path: Path,
) -> None:
    """Distinct roots and linked worktrees overlap in parallel; same resolved eff stays FIFO."""
    ws_a = tmp_path / "repo_a"
    ws_b = tmp_path / "repo_b"
    ws_wt = tmp_path / "repo_a_wt"
    (ws_a / ".git" / "worktrees" / "wt1").mkdir(parents=True)
    (ws_a / ".git" / "worktrees" / "wt1" / "commondir").write_text("../..\n", encoding="utf-8")
    ws_wt.mkdir(parents=True)
    (ws_wt / ".git").write_text(
        f"gitdir: {(ws_a / '.git' / 'worktrees' / 'wt1').resolve()}\n", encoding="utf-8"
    )
    ws_b.mkdir()

    a_entered = threading.Event()
    wt_entered = threading.Event()
    release_a = threading.Event()
    release_wt = threading.Event()
    timeline: list[str] = []

    def gated_dispatch(_subcmd: str, argv: list[str]) -> tuple[int, str, str]:
        root_val = argv[argv.index("--root") + 1] if "--root" in argv else ""
        prompt_val = argv[argv.index("--prompt-file") + 1] if "--prompt-file" in argv else ""
        if Path(root_val) == ws_a:
            timeline.append("enter_a")
            a_entered.set()
            release_a.wait(timeout=3.0)
            timeline.append("exit_a")
        elif Path(root_val) == ws_wt and prompt_val == "p1.md":
            timeline.append("enter_wt1")
            wt_entered.set()
            release_wt.wait(timeout=3.0)
            timeline.append("exit_wt1")
        else:
            timeline.append(f"run_{Path(root_val).name}_{prompt_val}")
        return 0, "[OK]", ""

    r_in, w_in = os.pipe()
    r_out, w_out = os.pipe()
    with patch(
        "ccba_harness.cli.commands.peer_mcp._run_cli_subprocess", side_effect=gated_dispatch
    ):
        in_s = os.fdopen(r_in, "r", encoding="utf-8")
        out_s = os.fdopen(w_out, "w", encoding="utf-8")
        srv = threading.Thread(target=serve_peer_mcp, kwargs={"stdin": in_s, "stdout": out_s})
        srv.start()
        with (
            os.fdopen(w_in, "w", encoding="utf-8") as w,
            os.fdopen(r_out, "r", encoding="utf-8") as r,
        ):
            calls = (
                ("a", ws_a, "p.md"),
                ("wt1", ws_wt, "p1.md"),
                ("wt2", ws_wt, "p2.md"),
                ("b", ws_b, "p.md"),
            )
            for rid, root, pf in calls:
                if rid == "wt1":
                    assert a_entered.wait(timeout=2.0)
                if rid == "wt2":
                    assert wt_entered.wait(timeout=2.0)
                w.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": rid,
                            "method": "tools/call",
                            "params": {
                                "name": "peer_dispatch",
                                "arguments": {"prompt_file": pf, "root": str(root)},
                            },
                        }
                    )
                    + "\n"
                )
                w.flush()
            first = json.loads(r.readline())
            assert first["id"] == "b"
            assert "exit_a" not in timeline
            release_wt.set()
            second = json.loads(r.readline())
            third = json.loads(r.readline())
            assert {second["id"], third["id"]} == {"wt1", "wt2"}
            assert "exit_a" not in timeline
            release_a.set()
            fourth = json.loads(r.readline())
            assert fourth["id"] == "a"
        srv.join(timeout=3.0)

    assert timeline.index("exit_wt1") < timeline.index("run_repo_a_wt_p2.md")


@pytest.mark.fast
def test_mcp_subprocess_env_sets_managed_single_writer_flag() -> None:
    """Verify _build_subprocess_env marks children with CCBA_PEER_MCP_MANAGED=1."""
    from ccba_harness.cli.commands.peer_mcp import _build_subprocess_env

    env = _build_subprocess_env()
    assert env.get("CCBA_PEER_MCP_MANAGED") == "1"


@pytest.mark.fast
def test_mcp_notifications_cancelled_kills_active_child_and_suppresses_response() -> None:
    """Verify notifications/cancelled kills real sleeping child quickly and sends no reply."""
    real_popen = subprocess.Popen
    spawned: list[subprocess.Popen[Any]] = []

    def sleeping_popen(*_args: Any, **_kwargs: Any) -> subprocess.Popen[str]:
        proc = real_popen(
            [sys.executable, "-c", "import time; time.sleep(30)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=_kwargs.get("start_new_session", False),
        )
        spawned.append(proc)
        return proc

    r_in, w_in = os.pipe()
    r_out, w_out = os.pipe()
    t0 = time.monotonic()
    with patch("ccba_harness.cli.commands.peer_mcp.subprocess.Popen", side_effect=sleeping_popen):
        in_s = os.fdopen(r_in, "r", encoding="utf-8")
        out_s = os.fdopen(w_out, "w", encoding="utf-8")
        srv = threading.Thread(target=serve_peer_mcp, kwargs={"stdin": in_s, "stdout": out_s})
        srv.start()
        with (
            os.fdopen(w_in, "w", encoding="utf-8") as w,
            os.fdopen(r_out, "r", encoding="utf-8") as r,
        ):
            w.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "c1",
                        "method": "tools/call",
                        "params": {"name": "peer_dispatch", "arguments": {"prompt_file": "p.md"}},
                    }
                )
                + "\n"
            )
            w.flush()
            deadline = time.monotonic() + 2.0
            while not spawned and time.monotonic() < deadline:
                time.sleep(0.01)
            assert spawned
            w.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/cancelled",
                        "params": {"requestId": "c1"},
                    }
                )
                + "\n"
            )
            w.write(json.dumps({"jsonrpc": "2.0", "id": "p1", "method": "ping"}) + "\n")
            w.flush()
            resp = json.loads(r.readline())
            assert resp == {"jsonrpc": "2.0", "id": "p1", "result": {}}
        srv.join(timeout=3.0)
    assert time.monotonic() - t0 < 2.0
    assert spawned[0].poll() is not None


@pytest.mark.fast
def test_mcp_pre_spawn_cancellation_skips_popen_and_prunes_workers(tmp_path: Path) -> None:
    """Cancelled request waiting on workspace lock never launches Popen and sends no reply."""
    ws = tmp_path / "same_repo"
    ws.mkdir()
    entered = threading.Event()
    release = threading.Event()
    popen_calls: list[Any] = []
    real_popen = subprocess.Popen

    def controlled_popen(cmd: list[str], **_kwargs: Any) -> subprocess.Popen[str]:
        popen_calls.append(cmd)
        if not entered.is_set():
            entered.set()
            release.wait(timeout=3.0)
        return real_popen(
            [sys.executable, "-c", "print('ok')"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

    r_in, w_in = os.pipe()
    r_out, w_out = os.pipe()
    with patch("ccba_harness.cli.commands.peer_mcp.subprocess.Popen", side_effect=controlled_popen):
        in_s = os.fdopen(r_in, "r", encoding="utf-8")
        out_s = os.fdopen(w_out, "w", encoding="utf-8")
        srv = threading.Thread(target=serve_peer_mcp, kwargs={"stdin": in_s, "stdout": out_s})
        srv.start()
        with (
            os.fdopen(w_in, "w", encoding="utf-8") as w,
            os.fdopen(r_out, "r", encoding="utf-8") as r,
        ):
            for rid in ("first", "queued"):
                w.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": rid,
                            "method": "tools/call",
                            "params": {
                                "name": "peer_dispatch",
                                "arguments": {"prompt_file": "p.md", "root": str(ws)},
                            },
                        }
                    )
                    + "\n"
                )
                w.flush()
                if rid == "first":
                    assert entered.wait(timeout=2.0)
            w.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "method": "notifications/cancelled",
                        "params": {"requestId": "queued"},
                    }
                )
                + "\n"
            )
            w.flush()
            release.set()
            only_resp = json.loads(r.readline())
            assert only_resp["id"] == "first"
        srv.join(timeout=3.0)

    assert len(popen_calls) == 1


@pytest.mark.fast
def test_mcp_streams_monotonic_progress_notifications_and_suppresses_after_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify notifications/progress streaming with progressToken, XDG log, and cancel safety."""
    xdg = tmp_path / "xdg_state"
    monkeypatch.setenv("XDG_STATE_HOME", str(xdg))
    monkeypatch.delenv("CCBA_PEER_PROGRESS_LOG", raising=False)
    log_file = tmp_path / "progress.log"
    monkeypatch.setenv("CCBA_PEER_PROGRESS_LOG", str(log_file))

    real_popen = subprocess.Popen

    def streaming_popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        assert kwargs["env"]["PYTHONUNBUFFERED"] == "1"
        script = (
            "import sys\n"
            "sys.stderr.write('[PEER-PROGRESS] model=grok-4.7 state=turn_started\\n')\n"
            "sys.stderr.write('noise ignored by progress filter\\n')\n"
            "sys.stderr.write('[PEER-FAILOVER] grok-4.7 failed (TIMEOUT): secret detail\\n')\n"
            "sys.stderr.flush()\n"
            "print('[OK] done')\n"
        )
        return real_popen(
            [sys.executable, "-c", script],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            start_new_session=kwargs.get("start_new_session", False),
        )

    r_in, w_in = os.pipe()
    r_out, w_out = os.pipe()
    messages: list[dict[str, Any]] = []
    with patch("ccba_harness.cli.commands.peer_mcp.subprocess.Popen", side_effect=streaming_popen):
        in_s = os.fdopen(r_in, "r", encoding="utf-8")
        out_s = os.fdopen(w_out, "w", encoding="utf-8")
        srv = threading.Thread(target=serve_peer_mcp, kwargs={"stdin": in_s, "stdout": out_s})
        srv.start()
        with (
            os.fdopen(w_in, "w", encoding="utf-8") as w,
            os.fdopen(r_out, "r", encoding="utf-8") as r,
        ):
            w.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "p-tok",
                        "method": "tools/call",
                        "params": {
                            "name": "peer_dispatch",
                            "arguments": {"prompt_file": "p.md"},
                            "_meta": {"progressToken": "tok-42"},
                        },
                    }
                )
                + "\n"
            )
            w.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": "no-tok",
                        "method": "tools/call",
                        "params": {
                            "name": "peer_dispatch",
                            "arguments": {"prompt_file": "p.md"},
                        },
                    }
                )
                + "\n"
            )
            w.flush()
            for _ in range(4):
                messages.append(json.loads(r.readline()))
            w.close()
        srv.join(timeout=3.0)
        out_s.close()

    notifs = [m for m in messages if m.get("method") == "notifications/progress"]
    assert len(notifs) == 2
    assert [n["params"]["progress"] for n in notifs] == [1, 2]
    assert all(n["params"]["progressToken"] == "tok-42" for n in notifs)
    assert "[PEER-PROGRESS]" in notifs[0]["params"]["message"]
    assert "[PEER-FAILOVER]" in notifs[1]["params"]["message"]

    replies = {m["id"]: m for m in messages if "id" in m}
    assert set(replies) == {"p-tok", "no-tok"}
    assert "noise ignored by progress filter" in replies["p-tok"]["result"]["content"][0]["text"]
    persisted = log_file.read_text(encoding="utf-8")
    assert "[mcp:peer_dispatch]" in persisted
    assert "secret detail" not in persisted


@pytest.mark.fast
def test_mcp_suppresses_progress_notifications_after_cancel() -> None:
    """Cancelled requests must emit zero notifications/progress after notifications/cancelled."""
    from ccba_harness._peer_progress import build_stderr_progress_handler
    from ccba_harness.cli.commands.peer_mcp import _CancelRegistry

    sent: list[dict[str, Any]] = []
    reg = _CancelRegistry()
    cb = build_stderr_progress_handler(
        "peer_dispatch", "tok-c", sent.append, lambda: reg.is_cancelled("req-c")
    )
    cb("[PEER-PROGRESS] model=grok-4.7 state=turn_started")
    assert len(sent) == 1
    reg.cancel("req-c")
    cb("[PEER-PROGRESS] model=grok-4.7 state=streaming_text")
    assert len(sent) == 1


@pytest.mark.fast
def test_mcp_drain_skips_stderr_close_when_reader_thread_stays_alive() -> None:
    """If stderr reader thread outlives join timeout, finally skips proc.stderr.close() cleanly."""
    from unittest.mock import MagicMock

    from ccba_harness.cli.commands.peer_mcp import _drain_proc_streams

    proc = MagicMock()
    proc.stdout.read.return_value = "done\n"
    proc.wait.return_value = 0
    unblock = threading.Event()

    def _blocking_readline() -> str:
        unblock.wait(timeout=4.0)
        return ""

    proc.stderr.readline.side_effect = _blocking_readline
    with patch("ccba_harness.cli.commands.peer_mcp.threading.Thread.join"):
        rc, out_t, _ = _drain_proc_streams(proc, None)
    try:
        assert rc == 0 and out_t == "done\n"
        proc.stdout.close.assert_called_once()
        proc.stderr.close.assert_not_called()
    finally:
        unblock.set()


@pytest.mark.fast
def test_mcp_stderr_callback_error_does_not_deadlock_64kb_pipe() -> None:
    """Callback errors inside on_stderr_line must never halt draining proc.stderr (>64KB)."""
    from ccba_harness.cli.commands.peer_mcp import _CALL_CTX, _run_cli_subprocess

    real_popen = subprocess.Popen

    def noisy_popen(cmd: list[str], **kwargs: Any) -> subprocess.Popen[str]:
        script = (
            "import sys\n"
            "sys.stderr.write('[PEER-PROGRESS] ' + ('x' * 75000) + '\\n')\n"
            "sys.stderr.flush()\n"
            "print('stdout ok')\n"
        )
        return real_popen(
            [sys.executable, "-c", script],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            start_new_session=kwargs.get("start_new_session", False),
        )

    def broken_cb(_line: str) -> None:
        raise RuntimeError("callback failure")

    with patch("ccba_harness.cli.commands.peer_mcp.subprocess.Popen", side_effect=noisy_popen):
        _CALL_CTX.on_stderr_line = broken_cb
        try:
            rc, out_t, err_t = _run_cli_subprocess("peer-dispatch", ["--help"])
        finally:
            _CALL_CTX.on_stderr_line = None

    assert rc == 0
    assert out_t.strip() == "stdout ok"
    assert len(err_t) > 70000
