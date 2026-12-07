"""Tests for cross-process peer dispatch dedup, MODEL_REFUSAL fail-fast, and plan rubric tightening."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from ccba_harness import _peer_dedup as dedup_mod
from ccba_harness import peer as peer_mod
from ccba_harness._peer_failover import handle_candidate_failure
from ccba_harness._peer_failover_signals import (
    UpdatesFailureSignals,
    classify_dispatch_failure,
    is_refusal_stop,
)
from ccba_harness._peer_profiles import AUDIT_BASE_SYSTEM_PROMPT, CODE_REVIEW_SYSTEM_PROMPT
from ccba_harness._peer_watchdog import is_max_turns_exhausted
from ccba_harness.cli.commands._peer_auto_apply import execute_peer_dispatch_cli
from ccba_harness.cli.commands.peer_mcp import _DISPATCH_SPECS, _TOOLS, _build_cli_argv


def _write_prompt(path: Path, req_id: str = "req-dedup-001", profile: str = "audit_plan") -> Path:
    path.write_text(
        "---\n"
        f'request_id: "{req_id}"\n'
        'from_agent: "antigravity"\n'
        'to_agent: "grok"\n'
        'request_type: "plan"\n'
        f'profile: "{profile}"\n'
        'subject: "Dedup test"\n'
        'timestamp: "2026-12-08T05:00:00+07:00"\n'
        'output_path: "grok_out.md"\n'
        "---\n\nBody\n",
        encoding="utf-8",
    )
    return path


def _write_verdict(
    path: Path,
    req_id: str = "req-dedup-001",
    verdict: str = "APPROVE_PLAN",
    session_id: str | None = "sess-1234",
) -> Path:
    tel = (
        "telemetry:\n"
        f"  session_id: {session_id}\n"
        "  primary_model: claude-opus-5-5-high\n"
        "  total_tokens: 10\n"
        "  duration_seconds: 1.0\n"
        if session_id
        else ""
    )
    path.write_text(
        "---\n"
        f"request_id: {req_id}\n"
        f"verdict: {verdict}\n"
        "risk_score: 2\n"
        "conditions: []\n"
        'summary: "ok"\n'
        f"{tel}"
        "---\n\nFindings\n",
        encoding="utf-8",
    )
    return path


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True)


def _init_git_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / ".gitignore").write_text(
        ".md/peer_exchange/*.md\n"
        ".md/peer_exchange/status.json\n"
        ".md/peer_exchange/.bridge_cache.json\n"
        ".md/peer_exchange/*.lock\n"
        "!.md/peer_exchange/PEER_HANDSHAKE.md\n",
        encoding="utf-8",
    )
    (repo / "src.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".gitignore", "src.py")
    _git(repo, "commit", "-m", "init")


def test_dedup_hit_miss_ttl_force_and_tamper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify dedup cache hit, prompt edit miss, output tamper miss, TTL expiry, and --force bypass."""
    receipts = tmp_path / "receipts.json"
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    monkeypatch.delenv("CCBA_PEER_FORCE", raising=False)
    monkeypatch.setenv("CCBA_PEER_DEDUP_TTL", "900")

    pe_dir = tmp_path / "ws" / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = _write_prompt(pe_dir / "prompt_grok_test.md")
    out_file = pe_dir / "grok_out.md"

    calls: list[str] = []

    def _fake_failover(*_args: object, **_kwargs: object) -> bool:
        calls.append("run")
        _write_verdict(out_file)
        return True

    monkeypatch.setattr(peer_mod, "_run_failover_with_mirror", _fake_failover)
    monkeypatch.setattr(peer_mod, "sync_peer_exchange_dirs", lambda *_a, **_kw: None)

    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 1

    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 1
    assert "[PEER-DEDUP]" in capsys.readouterr().err

    # 1-byte prompt edit invalidates dedup key
    prompt.write_text(prompt.read_text(encoding="utf-8") + " ", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 2

    # Output tamper misses cache
    out_file.write_text(out_file.read_text(encoding="utf-8") + "\n# tampered\n", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 3

    # Deleted output misses cache
    out_file.unlink()
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 4

    # force=True and CCBA_PEER_FORCE=1 bypass cache
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws", force=True) is True
    assert len(calls) == 5
    monkeypatch.setenv("CCBA_PEER_FORCE", "1")
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 6
    monkeypatch.delenv("CCBA_PEER_FORCE", raising=False)

    # TTL expiry & TTL<=0 disable
    data = json.loads(receipts.read_text(encoding="utf-8"))
    for rec in data.values():
        rec["recorded_at"] = time.time() - 1200.0
    receipts.write_text(json.dumps(data), encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 7

    monkeypatch.setenv("CCBA_PEER_DEDUP_TTL", "0")
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 8


def test_dedup_git_fingerprint_tracks_tracked_and_untracked_files_and_fails_safe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify git diff, untracked file content changes, and git failure skip dedup safely."""
    receipts = tmp_path / "receipts.json"
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)
    pe_dir = repo / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = _write_prompt(pe_dir / "prompt_grok_test.md", profile="code_review")
    out_file = pe_dir / "grok_out.md"

    calls: list[int] = []
    monkeypatch.setattr(
        peer_mod,
        "_run_failover_with_mirror",
        lambda *_a, **_kw: (_write_verdict(out_file), calls.append(1))[1] is None,
    )
    monkeypatch.setattr(peer_mod, "sync_peer_exchange_dirs", lambda *_a, **_kw: None)

    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 1

    # Clean git repo -> dedup hit
    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 1

    # Modify tracked file -> dedup miss
    (repo / "src.py").write_text("x = 2\n", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 2

    # Add untracked file and then edit its content -> both miss
    untracked = repo / "new_mod.py"
    untracked.write_text("a = 1\n", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 3

    untracked.write_text("a = 2\n", encoding="utf-8")
    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 4

    # Fail-safe on git error -> returns None and skips dedup
    monkeypatch.setattr(dedup_mod, "_run_git_ro", lambda *_a, **_kw: None)
    assert dedup_mod._resolve_workspace_state_digest(repo) is None
    assert peer_mod.invoke_grok_cli(prompt, profile="code_review", workspace_root=repo) is True
    assert len(calls) == 5


def test_dedup_exempts_auto_apply_handoff_patch_fast_and_handles_missing_telemetry_or_io_err(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify C2/C3/C4: auto-apply/HANDOFF/patch_fast bypass, missing telemetry, and I/O warning."""
    receipts = tmp_path / "receipts.json"
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    pe_dir = tmp_path / "ws" / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = _write_prompt(pe_dir / "prompt_grok_test.md")
    out_file = pe_dir / "grok_out.md"

    # C4: Verdict without telemetry still caches and prints session=none cleanly
    calls: list[int] = []
    monkeypatch.setattr(
        peer_mod,
        "_run_failover_with_mirror",
        lambda *_a, **_kw: (_write_verdict(out_file, session_id=None), calls.append(1))[1] is None,
    )
    monkeypatch.setattr(peer_mod, "sync_peer_exchange_dirs", lambda *_a, **_kw: None)
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert peer_mod.invoke_grok_cli(prompt, workspace_root=tmp_path / "ws") is True
    assert len(calls) == 1
    assert "session=none" in capsys.readouterr().err

    # C2: execute_peer_dispatch_cli with auto_apply=True forces fresh invocation
    seen_force: list[bool] = []
    monkeypatch.setattr(
        peer_mod,
        "invoke_grok_cli",
        lambda **kw: (seen_force.append(bool(kw.get("force"))), True)[1],
    )
    monkeypatch.setattr(
        "ccba_harness.cli.commands._peer_auto_apply.handle_peer_dispatch_auto_apply",
        lambda *_a, **_kw: 0,
    )
    args = SimpleNamespace(
        model=None,
        profile="patch_fast",
        tier=None,
        max_turns=None,
        timeout=None,
        worktree=False,
        no_tools=True,
        resume_session_id=None,
        fork_session=None,
        auto_apply=True,
        verify_preset="ci",
        keep_backups=False,
        root=None,
        force=False,
    )
    assert (
        execute_peer_dispatch_cli(prompt, out_file, tmp_path / "ws", args, lambda *_a, **_kw: None)
        == 0
    )
    assert seen_force == [True]

    # C2: HANDOFF verdict & patch_fast never reuse cache
    monkeypatch.undo()
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    handoff_out = pe_dir / "grok_handoff.md"
    _write_verdict(handoff_out, req_id="req-ho", verdict="HANDOFF", session_id="s1")
    ho_prompt = _write_prompt(pe_dir / "prompt_ho.md", req_id="req-ho", profile="patch_fast")
    dk = dedup_mod.build_dispatch_dedup_key(
        handoff_out, "req-ho", "abc", "patch_fast", None, None, None, False, False
    )
    dedup_mod.record_dispatch_receipt(dk, handoff_out, "req-ho", "s1")
    assert dedup_mod.find_reusable_dispatch_verdict(dk, handoff_out, "req-ho") == (False, "")

    # C3: record_dispatch_receipt OSError does not fail invoke_grok_cli
    monkeypatch.setattr(
        peer_mod,
        "_run_failover_with_mirror",
        lambda *_a, **_kw: (_write_verdict(out_file, req_id="req-io"), True)[1],
    )
    monkeypatch.setattr(peer_mod, "sync_peer_exchange_dirs", lambda *_a, **_kw: None)
    monkeypatch.setattr(
        dedup_mod,
        "record_dispatch_receipt",
        lambda *_a, **_kw: (_ for _ in ()).throw(OSError("disk full")),
    )
    io_prompt = _write_prompt(pe_dir / "prompt_io.md", req_id="req-io")
    assert peer_mod.invoke_grok_cli(io_prompt, workspace_root=tmp_path / "ws") is True
    assert "[WARN] Failed to record dispatch receipt:" in capsys.readouterr().err
    assert ho_prompt.exists()


def test_dedup_receipt_pruning_and_mcp_force_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 200-entry FIFO cap, TTL pruning, and MCP peer_dispatch force schema/argv."""
    receipts = tmp_path / "receipts.json"
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    target = _write_verdict(tmp_path / "grok_v.md")
    base_ts = 1_000_000.0
    for idx in range(205):
        dedup_mod.record_dispatch_receipt(
            f"k-{idx:03d}", target, "req-dedup-001", "s1", now=base_ts + idx
        )
    saved = json.loads(receipts.read_text(encoding="utf-8"))
    assert len(saved) == dedup_mod.MAX_DISPATCH_RECEIPTS
    assert "k-000" not in saved and "k-204" in saved

    argv = _build_cli_argv({"prompt_file": "p.md", "force": True}, _DISPATCH_SPECS)
    assert "--force" in argv
    dispatch_tool = next(t for t in _TOOLS if t["name"] == "peer_dispatch")
    assert dispatch_tool["inputSchema"]["properties"]["force"]["type"] == "boolean"


def test_model_refusal_fail_fast_classification_and_edge_cases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify MODEL_REFUSAL skips Auto-Synthesis, avoids cooldown, and covers C5/C6 edge cases."""
    sroot = tmp_path / "sessions"
    sdir = sroot / "proj" / "sid-refusal"
    sdir.mkdir(parents=True)
    (sdir / "events.jsonl").write_text(
        json.dumps({"type": "turn_started", "turn_number": 0})
        + "\n"
        + json.dumps({"type": "turn_ended", "outcome": "completed"})
        + "\n",
        encoding="utf-8",
    )
    (sdir / "chat_history.jsonl").write_text(
        json.dumps({"type": "assistant", "content": ""}) + "\n", encoding="utf-8"
    )
    (sdir / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "refusal",
                        "usage": {"inputTokens": 1000, "outputTokens": 10, "totalTokens": 1010},
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert is_refusal_stop("sid-refusal", session_root=sroot) is True
    assert is_max_turns_exhausted("sid-refusal", session_root=sroot) is False

    reason, _ = classify_dispatch_failure(
        "",
        "",
        0,
        False,
        session_id="sid-refusal",
        session_root=sroot,
        candidate="claude-opus-5-5-high",
    )
    assert reason == "MODEL_REFUSAL"

    cooldown_file = tmp_path / "cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cooldown_file))
    diag = {
        "stderr": "",
        "stdout": "",
        "returncode": 0,
        "timed_out": False,
        "session_id": "sid-refusal",
        "session_root": sroot,
    }
    assert handle_candidate_failure("claude-opus-5-5-high", diag) == "MODEL_REFUSAL"
    assert not cooldown_file.exists()
    assert "(MODEL_REFUSAL, wasted 1010 tok" in capsys.readouterr().err

    # C6(a): refusal + turn_ended(outcome="error") -> still False & MODEL_REFUSAL
    (sdir / "events.jsonl").write_text(
        json.dumps({"type": "turn_ended", "outcome": "error"}) + "\n", encoding="utf-8"
    )
    assert is_max_turns_exhausted("sid-refusal", session_root=sroot) is False

    # C6(b): empty updates.jsonl -> stop_reason="", INVALID_VERDICT
    empty_dir = sroot / "proj" / "sid-empty"
    empty_dir.mkdir(parents=True)
    (empty_dir / "updates.jsonl").write_text("", encoding="utf-8")
    assert is_refusal_stop("sid-empty", session_root=sroot) is False
    assert (
        classify_dispatch_failure("", "", 0, False, session_id="sid-empty", session_root=sroot)[0]
        == "INVALID_VERDICT"
    )

    # C6(c): retry_state fallback without turn_completed -> stop_reason stays empty
    retry_dir = sroot / "proj" / "sid-retry"
    retry_dir.mkdir(parents=True)
    (retry_dir / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "retry_state",
                        "type": "exhausted",
                        "reason": "oops",
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert is_refusal_stop("sid-retry", session_root=sroot) is False

    # C6(d): quota takes priority over refusal
    sig = UpdatesFailureSignals(is_quota=True, message="429 rate limit", stop_reason="refusal")
    assert classify_dispatch_failure("", "", 1, False, signals=sig)[0] == "QUOTA_EXHAUSTED"


def test_audit_base_system_prompt_rubric_tightening() -> None:
    """Verify Q3/C7/S6 tightened AUDIT_BASE_SYSTEM_PROMPT wording without breaking CODE_REVIEW_SYSTEM_PROMPT."""
    assert "Within those 4 classes, keep prose and YAML consistent" in AUDIT_BASE_SYSTEM_PROMPT
    assert "NEVER downgrade to blocking: false" in AUDIT_BASE_SYSTEM_PROMPT
    assert (
        "non-security, non-behavioural 1-3 line mechanical fix in any class"
        in AUDIT_BASE_SYSTEM_PROMPT
    )
    assert "no later PR code review pass" in CODE_REVIEW_SYSTEM_PROMPT


def test_dedup_exempts_agentic_code_drops_corrupt_receipt_and_caps_untracked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify A1/A2/A5: agentic_code exempt, corrupt recorded_at pruned, untracked count cap."""
    receipts = tmp_path / "receipts.json"
    monkeypatch.setenv("CCBA_PEER_RECEIPTS_FILE", str(receipts))
    pe_dir = tmp_path / "ws" / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = _write_prompt(pe_dir / "prompt_ac.md", req_id="req-ac", profile="agentic_code")
    out_file = pe_dir / "grok_out.md"

    calls: list[int] = []
    monkeypatch.setattr(
        peer_mod,
        "_run_failover_with_mirror",
        lambda *_a, **_kw: (_write_verdict(out_file, req_id="req-ac"), calls.append(1))[1] is None,
    )
    monkeypatch.setattr(peer_mod, "sync_peer_exchange_dirs", lambda *_a, **_kw: None)
    assert (
        peer_mod.invoke_grok_cli(prompt, profile="agentic_code", workspace_root=tmp_path / "ws")
        is True
    )
    assert (
        peer_mod.invoke_grok_cli(prompt, profile="agentic_code", workspace_root=tmp_path / "ws")
        is True
    )
    assert len(calls) == 2

    # A2: Corrupt entry in receipts does not break future writes
    receipts.write_text(json.dumps({"bad": {"recorded_at": "abc"}}), encoding="utf-8")
    target = _write_verdict(tmp_path / "grok_v.md")
    dedup_mod.record_dispatch_receipt("good-k", target, "req-dedup-001", "s1")
    saved = json.loads(receipts.read_text(encoding="utf-8"))
    assert "bad" not in saved and "good-k" in saved

    # A5: Exceeding _MAX_UNTRACKED_FILES returns None (fail-safe skip dedup)
    many = "\x00".join(f"f{i}.txt" for i in range(dedup_mod._MAX_UNTRACKED_FILES + 1))
    assert dedup_mod._hash_untracked_files(tmp_path, many) is None
