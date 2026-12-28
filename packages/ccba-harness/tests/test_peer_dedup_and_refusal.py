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
    """Verify MODEL_REFUSAL skips Auto-Synthesis, triggers Strike-1 cooldown, and covers C5/C6."""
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
    assert cooldown_file.exists()
    assert "claude-opus-5-5-high" in json.loads(cooldown_file.read_text(encoding="utf-8"))
    err = capsys.readouterr().err
    assert "[PEER-REFUSAL-COOLDOWN]" in err
    assert "(MODEL_REFUSAL, wasted 1010 tok" in err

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


def test_consecutive_model_refusal_strikes_and_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Default Strike 1 sets 30m global cooldown; threshold=2 exercises window pruning."""
    from ccba_harness._peer_failover import load_active_cooldowns, record_quota_cooldown
    from ccba_harness._peer_refusal_guard import record_model_refusal

    cd_file = tmp_path / "cooldown.json"
    rf_file = tmp_path / "refusals.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(rf_file))
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_REFUSAL_THRESHOLD", raising=False)
    monkeypatch.delenv("CCBA_PEER_REFUSAL_COOLDOWN", raising=False)

    t0 = 1_700_000_000.0
    assert record_model_refusal(
        "claude-opus-5-5-high", cooldown_fn=record_quota_cooldown, reason="refusal", now=t0
    ) == (1, True)
    assert "[PEER-REFUSAL-COOLDOWN]" in capsys.readouterr().err
    active = load_active_cooldowns(now=t0)
    assert active["claude-opus-5-5-high"]["expires_at"] == t0 + 1800.0
    assert "claude-opus-5-5-high" not in json.loads(rf_file.read_text(encoding="utf-8"))

    # Multi-strike threshold=2 + window expiry (1801s later) prunes earlier strike
    monkeypatch.setenv("CCBA_PEER_REFUSAL_THRESHOLD", "2")
    assert record_model_refusal("m2", cooldown_fn=record_quota_cooldown, now=t0) == (1, False)
    assert record_model_refusal("m2", cooldown_fn=record_quota_cooldown, now=t0 + 1801.0) == (
        1,
        False,
    )
    assert not load_active_cooldowns(now=t0 + 1801.0).get("m2")


def test_refusal_guard_prune_clear_success_and_disabled_knobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stale/malformed entries prune on write; failover success clears; <= 0 disables guard."""
    from ccba_harness._peer_failover import record_quota_cooldown, run_candidates_with_failover
    from ccba_harness._peer_refusal_guard import record_model_refusal

    cd_file = tmp_path / "cooldown.json"
    rf_file = tmp_path / "refusals.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(rf_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_THRESHOLD", "2")
    t0 = 1_700_000_000.0
    rf_file.write_text(
        json.dumps({"stale": [t0 - 5000.0], "bad": "oops", "bools": [True]}), encoding="utf-8"
    )

    assert record_model_refusal("m1", cooldown_fn=record_quota_cooldown, now=t0) == (1, False)
    stored = json.loads(rf_file.read_text(encoding="utf-8"))
    assert set(stored.keys()) == {"m1"}

    monkeypatch.setattr(time, "time", lambda: t0 + 10.0)
    assert run_candidates_with_failover(["m1"], "m1", False, lambda _c, _d, _fb: True) is True
    assert "m1" not in json.loads(rf_file.read_text(encoding="utf-8"))

    for knob in (
        "CCBA_PEER_REFUSAL_THRESHOLD",
        "CCBA_PEER_REFUSAL_WINDOW",
        "CCBA_PEER_REFUSAL_COOLDOWN",
    ):
        monkeypatch.setenv(knob, "0")
        assert record_model_refusal("m1", cooldown_fn=record_quota_cooldown, now=t0) == (0, False)
        monkeypatch.delenv(knob, raising=False)


def test_refusal_guard_cooldown_ttl_zero_non_clobber_and_fail_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """CCBA_PEER_COOLDOWN_TTL=0 preserves existing cooldown file; OSError fails open with [WARN]."""
    from ccba_harness._peer_failover import record_quota_cooldown
    from ccba_harness._peer_refusal_guard import clear_model_refusals, record_model_refusal

    cd_file = tmp_path / "cooldown.json"
    rf_file = tmp_path / "refusals.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(rf_file))
    t0 = 1_700_000_000.0
    cd_file.write_text(
        json.dumps({"grok-4.7": {"expires_at": t0 + 14400.0, "reason": "429"}}), encoding="utf-8"
    )

    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "0")
    assert record_model_refusal(
        "claude-opus-5-5-high", cooldown_fn=record_quota_cooldown, now=t0
    ) == (1, False)
    assert record_model_refusal(
        "claude-opus-5-5-high", cooldown_fn=record_quota_cooldown, now=t0 + 5.0
    ) == (2, False)
    assert "grok-4.7" in json.loads(cd_file.read_text(encoding="utf-8"))
    assert len(json.loads(rf_file.read_text(encoding="utf-8"))["claude-opus-5-5-high"]) == 2
    clear_model_refusals("claude-opus-5-5-high")

    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.setattr(
        "ccba_harness._peer_refusal_guard.atomic_write_json",
        lambda *_a: (_ for _ in ()).throw(OSError("disk full")),
    )
    assert record_model_refusal("m-err", cooldown_fn=record_quota_cooldown, now=t0) == (0, False)
    assert "[WARN] Refusal guard failed open" in capsys.readouterr().err


def test_resolve_refusal_strikes_path_contract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify exact 4-branch contract for resolve_refusal_strikes_path inside/outside pytest."""
    from ccba_harness._peer_refusal_guard import resolve_refusal_strikes_path

    custom = tmp_path / "custom_refusal.json"
    cd_file = tmp_path / "sub" / "cooldown.json"
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(custom))
    assert resolve_refusal_strikes_path() == custom

    monkeypatch.delenv("CCBA_PEER_REFUSAL_FILE", raising=False)
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    assert resolve_refusal_strikes_path() == cd_file.parent / ".ccba_refusal_strikes.json"

    monkeypatch.delenv("CCBA_PEER_COOLDOWN_FILE", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "active")
    assert resolve_refusal_strikes_path() is None

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert resolve_refusal_strikes_path() == Path.home() / ".grok" / ".ccba_refusal_strikes.json"


def test_profile_scoped_refusal_isolation_and_max_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """New refusal cooldowns apply globally across profiles while legacy ::profile keys remain readable."""
    from ccba_harness._peer_failover import (
        filter_candidates_for_dispatch,
        load_active_cooldowns,
        record_quota_cooldown,
        run_candidates_with_failover,
    )
    from ccba_harness._peer_refusal_guard import (
        clear_model_refusals,
        record_model_refusal,
        refusal_scope_key,
        resolve_candidate_cooldown,
    )

    assert (
        refusal_scope_key("claude-opus-5-5-high", "review") == "claude-opus-5-5-high::code_review"
    )
    cd_file = tmp_path / "cooldown.json"
    rf_file = tmp_path / "refusals.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_REFUSAL_FILE", str(rf_file))
    t0 = 1_700_000_000.0

    # Strike 1 on code_review triggers global cooldown blocking audit_plan & signoff_diff too
    assert record_model_refusal(
        "claude-opus-5-5-high", cooldown_fn=record_quota_cooldown, now=t0, profile="code_review"
    ) == (1, True)
    for prof, fallback in (
        ("code_review", "gemini-4-hydrogen-xhigh"),
        ("audit_plan", "gemini-4-carbon-high"),
        ("signoff_diff", "gemini-4-carbon-high"),
    ):
        filtered = filter_candidates_for_dispatch(
            ["claude-opus-5-5-high", fallback],
            prompt_bytes=100,
            explicit_model=False,
            now=t0 + 10.0,
            profile=prof,
        )
        assert filtered == [fallback]

    # Legacy ::profile strikes/cooldowns still clear on dual-key clear & pick max(expires_at)
    rf_file.write_text(json.dumps({"m-leg": [t0], "m-leg::code_review": [t0]}), encoding="utf-8")
    clear_model_refusals("m-leg", profile="code_review")
    assert json.loads(rf_file.read_text(encoding="utf-8")) == {}

    record_quota_cooldown(
        "claude-opus-5-5-high::code_review", "refusal", now=t0, ttl_override=3600.0
    )
    record_quota_cooldown("claude-opus-5-5-high", "429", now=t0 + 10.0, ttl_override=14400.0)
    cds = load_active_cooldowns(now=t0 + 20.0)
    rec, mkey = resolve_candidate_cooldown(cds, "claude-opus-5-5-high", "code_review")
    assert rec is not None and mkey == "claude-opus-5-5-high" and rec["expires_at"] == t0 + 14410.0
    assert run_candidates_with_failover(
        ["gemini-4-carbon-high"], "grok-4.7", False, lambda _c, _d, _fb: True, profile="audit_plan"
    )
    _ = capsys.readouterr()


def test_warn_future_envelope_timestamp_python310_z_and_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Future timestamp >60s emits [WARN-PROMPT-FUTURE-TIMESTAMP] with Z normalization."""
    import datetime

    from ccba_harness._peer_models import PeerPromptEnvelope
    from ccba_harness._peer_refusal_guard import warn_future_envelope_timestamp

    now_ts = 1_700_000_000.0
    future_z = datetime.datetime.fromtimestamp(now_ts + 180, tz=datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    env = PeerPromptEnvelope(
        request_id="req-ts",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="TS",
        timestamp=future_z,
        output_path=".md/peer_exchange/grok_ts.md",
    )
    assert warn_future_envelope_timestamp(tmp_path / "p.md", env, now=now_ts) is True
    assert "[WARN-PROMPT-FUTURE-TIMESTAMP]" in capsys.readouterr().err

    near_z = datetime.datetime.fromtimestamp(now_ts + 30, tz=datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    assert (
        warn_future_envelope_timestamp(
            tmp_path / "p.md", env.model_copy(update={"timestamp": near_z}), now=now_ts
        )
        is False
    )
    assert capsys.readouterr().err == ""


def test_preflight_cost_guard_blocks_pass2_heavy_profile_leak_without_false_positives(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Pass-2 §20.3 follow-up with resume='new' on heavy profile fails fast unless --force or cross-phase."""
    from ccba_harness._peer_dedup import check_pass2_heavy_profile_leak

    monkeypatch.delenv("CCBA_PEER_FORCE", raising=False)
    pe = tmp_path / ".md" / "peer_exchange"
    pe.mkdir(parents=True)

    # Prior Pass 1 Code Review verdict
    (pe / "prompt_grok_review_spoke_wave2.md").write_text(
        "---\nrequest_id: req-spoke-wave2\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: W2\ntimestamp: '2026-12-28T05:48:00Z'\n"
        "output_path: .md/peer_exchange/grok_review_spoke_wave2.md\n---\nPass 1\n",
        encoding="utf-8",
    )
    (pe / "grok_review_spoke_wave2.md").write_text(
        "---\nrequest_id: req-spoke-wave2\nverdict: APPROVE_WITH_CONDITIONS\nrisk_score: 3\n"
        "timestamp: '2026-12-28T05:53:00Z'\nconditions:\n  - {id: C1, description: bug, blocking: true}\n"
        "summary: fix\ntelemetry:\n  session_id: 27d7bec9-1111-2222-3333-444444444444\n"
        "  primary_model: grok-4.7-build\n  total_tokens: 100\n  cost_usd: 0.46\n---\nBody\n",
        encoding="utf-8",
    )

    # 1. Exact leak scenario: Pass 2 code_review + resume='new' + _v2 + [ADOPT_AS_IS] -> BLOCKED
    p_v2 = pe / "prompt_grok_review_spoke_wave2_v2.md"
    p_v2.write_text(
        "---\nrequest_id: req-spoke-wave2-002\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: W2 P2\ntimestamp: '2026-12-28T05:56:00Z'\n"
        "output_path: .md/peer_exchange/grok_review_spoke_wave2_v2.md\n---\n"
        "| C1 | [ADOPT_AS_IS] | `spoke_cli.py:12` |\n",
        encoding="utf-8",
    )
    assert check_pass2_heavy_profile_leak(p_v2, None, "code_review", force=False) is False
    err = capsys.readouterr().err
    assert "[PREFLIGHT-COST-GUARD]" in err
    assert (
        "--profile signoff_diff --resume 27d7bec9-1111-2222-3333-444444444444 --fork-session" in err
    )

    # 2. --force bypasses cleanly
    assert check_pass2_heavy_profile_leak(p_v2, None, "code_review", force=True) is True

    # 3. No false-positive on unbracketed ADOPT_AS_IS prose
    p_unbr = pe / "prompt_grok_review_spoke_wave2_v3.md"
    p_unbr.write_text(
        p_v2.read_text(encoding="utf-8").replace("[ADOPT_AS_IS]", "ADOPT_AS_IS"),
        encoding="utf-8",
    )
    assert check_pass2_heavy_profile_leak(p_unbr, None, "code_review", force=False) is True

    # 4. No false-positive on first Post-Impl code_review after a Plan audit_plan/signoff_diff
    pe2 = tmp_path / "plan_to_code"
    pe2.mkdir()
    (pe2 / "prompt_grok_feat_x_plan.md").write_text(
        "---\nrequest_id: req-feat-x-plan\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: plan\nprofile: audit_plan\nsubject: Plan\n"
        "timestamp: '2026-12-28T05:00:00Z'\noutput_path: .md/peer_exchange/grok_feat_x_plan.md\n---\nP\n",
        encoding="utf-8",
    )
    (pe2 / "grok_feat_x_plan.md").write_text(
        "---\nrequest_id: req-feat-x-plan\nverdict: APPROVE_PLAN\nrisk_score: 1\n"
        "timestamp: '2026-12-28T05:05:00Z'\nconditions: []\nsummary: ok\n"
        "telemetry:\n  session_id: sid-plan-only\n  primary_model: grok-4.7-build\n---\nB\n",
        encoding="utf-8",
    )
    p_post = pe2 / "prompt_grok_review_feat_x_v2.md"
    p_post.write_text(
        "---\nrequest_id: req-feat-x-002\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: Code\ntimestamp: '2026-12-28T05:20:00Z'\n"
        "output_path: .md/peer_exchange/grok_review_feat_x_v2.md\n---\n"
        "Implemented [ADOPT_AS_IS] from plan.\n",
        encoding="utf-8",
    )
    assert check_pass2_heavy_profile_leak(p_post, None, "code_review", force=False) is True

    # 5. No false-positive on feature slug containing 'signoff' without numeric round suffix
    p_slug = pe / "prompt_grok_review_signoff_workflow.md"
    p_slug.write_text(
        "---\nrequest_id: req-signoff-workflow\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nprofile: code_review\nresume_session_id: new\n"
        "subject: Signoff feature\ntimestamp: '2026-12-28T05:57:00Z'\n"
        "output_path: .md/peer_exchange/grok_review_signoff_workflow.md\n---\n"
        "[ADOPT_AS_IS] supported.\n",
        encoding="utf-8",
    )
    assert check_pass2_heavy_profile_leak(p_slug, None, "code_review", force=False) is True
