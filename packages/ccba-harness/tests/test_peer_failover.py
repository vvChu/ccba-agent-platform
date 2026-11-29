"""test_peer_failover.py - Deterministic tests for 4-tier peer failover, quota cooldown, and reasoning recovery."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest


def test_resolve_target_models_4tier_and_legacy_compat() -> None:
    """Verify _resolve_target_models reads fallback_models chain, deduplicates, and preserves legacy specs."""
    from ccba_harness.peer import PROFILE_SPECS, _resolve_target_models

    chain = _resolve_target_models(None, None, PROFILE_SPECS["audit_plan"])
    assert chain == ["grok-4.7", "claude-opus-5-5-high", "gemini-4-carbon-high", "qwen-local"]

    legacy_spec = {"model": "grok-4.7", "fallback_model": "gemini-38-flash"}
    assert _resolve_target_models(None, None, legacy_spec) == ["grok-4.7", "gemini-38-flash"]
    assert _resolve_target_models("claude-opus-4-6", None, PROFILE_SPECS["audit_plan"]) == [
        "claude-opus-4-6"
    ]


def test_filter_candidates_size_guard_and_cooldown_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify 40 KB local guard, cooldown persistence/expiry, fail-open, and override flags."""
    from ccba_harness._peer_failover import (
        filter_candidates_for_dispatch,
        load_active_cooldowns,
        record_quota_cooldown,
        resolve_cooldown_path,
    )

    # Under pytest without CCBA_PEER_COOLDOWN_FILE, cooldowns are strictly isolated
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_FILE", raising=False)
    assert resolve_cooldown_path() is None
    assert load_active_cooldowns() == {}

    # With CCBA_PEER_COOLDOWN_FILE pointing to non-existent nested dir, mkdir is automatic (COND-06)
    cd_file = tmp_path / "nested_grok" / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "1800")
    monkeypatch.setenv("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", "1024")

    now = 1_700_000_000.0
    record_quota_cooldown("grok-4.7", "subscription:free-usage-exhausted", now=now)
    assert cd_file.is_file()
    assert "grok-4.7" in load_active_cooldowns(now=now + 60.0)
    assert load_active_cooldowns(now=now + 1900.0) == {}

    cands = ["grok-4.7", "claude-opus-5-5-high", "gemini-4-carbon-high", "qwen-local"]
    # Oversized prompt (> 1024B) drops qwen-local, active cooldown skips grok-4.7
    filtered = filter_candidates_for_dispatch(
        cands, prompt_bytes=2048, explicit_model=False, now=now + 10.0
    )
    assert filtered == ["claude-opus-5-5-high", "gemini-4-carbon-high"]

    # explicit_model=True or CCBA_PEER_IGNORE_COOLDOWN=1 bypasses cooldown
    assert filter_candidates_for_dispatch(
        ["grok-4.7"], prompt_bytes=2048, explicit_model=True, now=now + 10.0
    ) == ["grok-4.7"]
    monkeypatch.setenv("CCBA_PEER_IGNORE_COOLDOWN", "1")
    assert (
        filter_candidates_for_dispatch(
            cands, prompt_bytes=512, explicit_model=False, now=now + 10.0
        )
        == cands
    )
    monkeypatch.delenv("CCBA_PEER_IGNORE_COOLDOWN")

    # Fail-open when all non-oversized candidates are in cooldown
    record_quota_cooldown("claude-opus-5-5-high", "429", now=now)
    record_quota_cooldown("gemini-4-carbon-high", "429", now=now)
    fail_open = filter_candidates_for_dispatch(
        cands, prompt_bytes=2048, explicit_model=False, now=now + 10.0
    )
    assert fail_open == ["grok-4.7", "claude-opus-5-5-high", "gemini-4-carbon-high"]


def test_classify_dispatch_failure_sources(tmp_path: Path) -> None:
    """Verify failure classification from stderr, live updates.jsonl payload, timeout, and exit code."""
    from ccba_harness._peer_failover import classify_dispatch_failure

    sid = "ae0f09d8-39e5-4f6e-baab-47eaf0d7db60"
    sess_dir = tmp_path / "sessions" / "%2Fhome%2Fvvc" / sid
    sess_dir.mkdir(parents=True)
    (sess_dir / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "stop_reason": "rate_limit",
                        "is_rate_limited": True,
                        "error": {
                            "data": "API error (status 429 Too Many Requests): subscription:free-usage-exhausted"
                        },
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    reason, snippet = classify_dispatch_failure(
        "", "", 1, False, session_id=sid, session_root=tmp_path / "sessions"
    )
    assert reason == "QUOTA_EXHAUSTED"
    assert "429" in snippet or "rate_limit" in snippet

    assert (
        classify_dispatch_failure("HTTP 402 payment required", "", 1, False)[0] == "QUOTA_EXHAUSTED"
    )
    assert classify_dispatch_failure("", "", None, True)[0] == "TIMEOUT"
    assert classify_dispatch_failure("boom", "", 2, False)[0] == "PROCESS_ERROR"
    assert classify_dispatch_failure("", "", 0, False)[0] == "INVALID_VERDICT"


def test_recover_session_reasoning_tokens_and_telemetry_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify chat_history.jsonl reasoning recovery clears false-positive COND-DEGRADED-REASONING."""
    from ccba_harness._peer_failover import recover_session_reasoning_tokens
    from ccba_harness._peer_telemetry import extract_grok_session_telemetry

    sid = "d8f30ecf-e8a9-4615-b2fb-f72d9e85f8b6"
    sess_dir = tmp_path / ".grok" / "sessions" / "%2Frepo" / sid
    sess_dir.mkdir(parents=True)
    long_thought = (
        "Analyzing cross-file invariants and parameter externalization rules in detail. " * 6
    )
    (sess_dir / "chat_history.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"type": "user", "content": "Audit snippet"}),
                json.dumps(
                    {
                        "type": "reasoning",
                        "summary": [{"type": "summary_text", "text": long_thought}],
                        "status": "completed",
                    }
                ),
                json.dumps({"type": "assistant", "content": "---\nverdict: APPROVE\n---"}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert recover_session_reasoning_tokens(sid, session_root=tmp_path / ".grok" / "sessions") >= 50

    # Trivial short fragment (< 50 tokens) is rejected as non-reasoning
    sid_short = "11111111-2222-3333-4444-555555555555"
    short_dir = tmp_path / ".grok" / "sessions" / sid_short
    short_dir.mkdir(parents=True)
    (short_dir / "chat_history.jsonl").write_text(
        json.dumps({"type": "reasoning", "summary": [{"type": "summary_text", "text": "..."}]})
        + "\n",
        encoding="utf-8",
    )
    assert (
        recover_session_reasoning_tokens(sid_short, session_root=tmp_path / ".grok" / "sessions")
        == 0
    )

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(
        "ccba_harness._peer_telemetry._fetch_usage_json",
        lambda s, timeout=3.0: {
            "session": {
                "inputTokens": 1000,
                "outputTokens": 200,
                "reasoningTokens": 0,
                "primaryModelId": "claude-opus-5-5-high",
            },
            "turns": [
                {
                    "inputTokens": 1000,
                    "outputTokens": 200,
                    "reasoningTokens": 0,
                    "primaryModelId": "claude-opus-5-5-high",
                }
            ],
        },
    )
    tel = extract_grok_session_telemetry(
        sid, fallback_model="claude-opus-5-5-high", expected_reasoning_effort="high"
    )
    assert tel is not None
    assert tel.reasoning_tokens >= 50
    assert tel.degraded_reasoning is False

    tel_short = extract_grok_session_telemetry(
        sid_short, fallback_model="claude-opus-5-5-high", expected_reasoning_effort="high"
    )
    assert tel_short is not None
    assert tel_short.reasoning_tokens == 0
    assert tel_short.degraded_reasoning is True


def test_invoke_grok_cli_4tier_failover_and_same_family_advisory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify primary quota failure records cooldown, fails over to Tier 3 Gemini, and adds advisory condition."""
    import ccba_harness.peer as peer_mod
    from ccba_harness._peer_failover import load_active_cooldowns
    from ccba_harness.cli.commands.peer import _print_dispatch_verdict_summary
    from ccba_harness.peer import (
        PeerPromptEnvelope,
        invoke_grok_cli,
        parse_verdict_from_md,
        render_prompt_header,
    )

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    prompt = tmp_path / "prompt_grok_test.md"
    env = PeerPromptEnvelope(
        request_id="req-failover-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="audit",
        profile="audit_plan",
        subject="Failover test",
        timestamp="2026-11-29T12:00:00+07:00",
        output_path="grok_test.md",
    )
    prompt.write_text(render_prompt_header(env) + "Body", encoding="utf-8")

    attempts: list[str] = []

    def fake_spawn(
        cmd: list[str],
        out_f: Any,
        start_t: float,
        timeout: float,
        sid: str | None,
        *,
        diag_out: dict[str, Any] | None = None,
    ) -> tuple[str, bool]:
        model = cmd[cmd.index("-m") + 1]
        attempts.append(model)
        if model == "grok-4.7":
            if diag_out is not None:
                diag_out.update(
                    {
                        "stderr": "API error (status 429): subscription:free-usage-exhausted",
                        "stdout": "",
                        "returncode": 1,
                        "timed_out": False,
                        "session_id": sid,
                    }
                )
            return "", False
        if model == "claude-opus-5-5-high":
            if diag_out is not None:
                diag_out.update(
                    {
                        "stderr": "",
                        "stdout": "",
                        "returncode": None,
                        "timed_out": True,
                        "session_id": sid,
                    }
                )
            return "", False
        return (
            "---\nrequest_id: req-failover-001\nverdict: APPROVE\nrisk_score: 2\nsummary: OK\n---\n# Done\n",
            True,
        )

    monkeypatch.setattr(peer_mod, "_spawn_and_poll_grok", fake_spawn)
    monkeypatch.setattr(peer_mod, "is_max_turns_exhausted", lambda *a, **k: False)
    monkeypatch.setattr(
        peer_mod,
        "extract_grok_session_telemetry",
        lambda **kw: peer_mod.PeerVerdictTelemetry(
            session_id=kw["session_id"],
            primary_model=kw["fallback_model"],
            reasoning_tokens=120,
            degraded_reasoning=False,
        ),
    )

    assert invoke_grok_cli(prompt) is True
    assert attempts == ["grok-4.7", "claude-opus-5-5-high", "gemini-4-carbon-high"]
    cooldowns = load_active_cooldowns(now=time.time())
    assert "grok-4.7" in cooldowns
    assert "claude-opus-5-5-high" not in cooldowns  # timeout does NOT trigger cooldown

    out_text = (tmp_path / "grok_test.md").read_text(encoding="utf-8")
    verdict = parse_verdict_from_md(out_text)
    assert verdict is not None
    assert verdict.verdict == "APPROVE"  # blocking=False must not downgrade APPROVE
    same_family = [c for c in verdict.conditions if c.id == "COND-SAME-FAMILY-REVIEW"]
    assert len(same_family) == 1 and same_family[0].blocking is False

    _print_dispatch_verdict_summary(prompt, profile="audit_plan")
    out_cli = capsys.readouterr().out
    assert "Model: gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]" in out_cli


def test_co_review_workers_allow_profile_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify _run_co_review_workers omits model= override so full fallback chain runs."""
    import ccba_harness.peer as peer_mod
    from ccba_harness._peer_co_review import _run_co_review_workers
    from ccba_harness.peer import PeerVerdictBlock, render_verdict_header

    called_models: list[Any] = []

    def fake_invoke(**kwargs: Any) -> bool:
        called_models.append(kwargs.get("model"))
        out_p = kwargs["prompt_path"].parent / "grok_out.md"
        out_p.write_text(
            render_verdict_header(
                PeerVerdictBlock(request_id="r1", verdict="APPROVE", summary="ok")
            ),
            encoding="utf-8",
        )
        return True

    monkeypatch.setattr(peer_mod, "invoke_grok_cli", fake_invoke)
    p = tmp_path / "p.md"
    p.write_text("x", encoding="utf-8")
    res = _run_co_review_workers([("code_review", p, tmp_path / "grok_out.md")], 1, None, False)
    assert "code_review" in res
    assert called_models == [None]


def test_dispatch_grok_candidate_session_id_parity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify build_grok_cmd and _run_single_grok_attempt receive identical session_id."""
    import ccba_harness.peer as peer_mod

    recorded: list[tuple[str | None, str | None]] = []

    def fake_attempt(
        cmd: list[str],
        prompt_path: Path,
        output_file: Path,
        timeout: float,
        session_id: str | None = None,
        **kwargs: Any,
    ) -> bool:
        cmd_sid = cmd[cmd.index("--session-id") + 1] if "--session-id" in cmd else None
        recorded.append((cmd_sid, session_id))
        return True

    monkeypatch.setattr(peer_mod, "_run_single_grok_attempt", fake_attempt)
    p = tmp_path / "p.md"
    out = tmp_path / "out.md"
    p.write_text("hi", encoding="utf-8")

    # Case 1: Fresh session
    opts_fresh = {
        "timeout": 60.0,
        "reasoning_effort": "high",
        "resume_session_id": None,
        "fork_session": False,
    }
    assert peer_mod._dispatch_grok_candidate(p, out, "claude-opus-5-5-high", opts_fresh, False)

    # Case 2: Forked resume session
    opts_fork = {
        "timeout": 60.0,
        "reasoning_effort": "high",
        "resume_session_id": "parent-sid-123",
        "fork_session": True,
    }
    assert peer_mod._dispatch_grok_candidate(p, out, "claude-opus-5-5-high", opts_fork, False)

    assert len(recorded) == 2
    for cmd_sid, attempt_sid in recorded:
        assert cmd_sid is not None and cmd_sid == attempt_sid
    assert recorded[1][0] != "parent-sid-123"
