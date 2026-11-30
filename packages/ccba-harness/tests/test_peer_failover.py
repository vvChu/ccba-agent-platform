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


def test_updates_jsonl_payload_replays_6ceda4d2_and_b7262ad9(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify real 6ceda4d2/b7262ad9 payloads extract clean reason + wasted tok/$ without code pollution."""
    from ccba_harness._peer_failover import (
        classify_dispatch_failure,
        handle_candidate_failure,
        load_active_cooldowns,
    )

    sess_root = tmp_path / "sessions"
    # 1. Session 6ceda4d2: error.data is str
    sid_6ce = "6ceda4d2-1111-2222-3333-444444444444"
    dir_6ce = sess_root / sid_6ce
    dir_6ce.mkdir(parents=True)
    (dir_6ce / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "rate_limit",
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
    reason_6ce, snippet_6ce = classify_dispatch_failure(
        "", "", 1, False, session_id=sid_6ce, session_root=sess_root
    )
    assert reason_6ce == "QUOTA_EXHAUSTED"
    assert "subscription:free-usage-exhausted" in snippet_6ce

    # 2. Session b7262ad9: > 128 KB updates.jsonl with huge tool_call_update containing 429/quota code
    sid_b72 = "b7262ad9-1111-2222-3333-444444444444"
    dir_b72 = sess_root / "%2Frepo" / sid_b72
    dir_b72.mkdir(parents=True)
    huge_py = "def check_quota():\n    # HTTP 429 rate_limit quota\n    return 'quota'\n" * 2400
    assert len(huge_py.encode("utf-8")) > 131_072
    lines_b72 = [
        json.dumps({"params": {"update": {"sessionUpdate": "user_message", "text": "Audit"}}}),
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "tool_call_update",
                        "rawOutput": huge_py,
                    }
                }
            }
        ),
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "rate_limit",
                        "error": {
                            "data": {
                                "message": "API rate limit reached for grok-4.7",
                                "promptUsage": {"inputTokens": 10, "totalTokens": 10},
                            }
                        },
                        "usage": {
                            "inputTokens": 57000,
                            "outputTokens": 1159,
                            "totalTokens": 58159,
                            "costUsdTicks": 895940000,
                        },
                    }
                }
            }
        ),
    ]
    (dir_b72 / "updates.jsonl").write_text("\n".join(lines_b72) + "\n", encoding="utf-8")

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    diag: dict[str, Any] = {
        "stderr": "",
        "stdout": "",
        "returncode": 1,
        "timed_out": False,
        "session_id": sid_b72,
        "session_root": sess_root,
    }
    handle_candidate_failure("grok-4.7", diag)
    err = capsys.readouterr().err
    assert "def check_quota" not in err
    assert "[PEER-FAILOVER] grok-4.7 failed (QUOTA_EXHAUSTED, wasted 58159 tok / $0.0896):" in err
    assert "API rate limit reached for grok-4.7" in err
    cds = load_active_cooldowns(now=time.time())
    assert cds["grok-4.7"]["reason"] == "API rate limit reached for grok-4.7"

    # 3. COND-07: local model preserves $0.0000 even when costUsdTicks is non-zero; promptUsage fallback & non-str error.data.message
    sid_loc = "loc11111-1111-2222-3333-444444444444"
    dir_loc = sess_root / sid_loc
    dir_loc.mkdir(parents=True)
    (dir_loc / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "rate_limit",
                        "error": {
                            "data": {
                                "message": 429,
                                "promptUsage": {
                                    "inputTokens": 500,
                                    "outputTokens": 100,
                                    "totalTokens": 600,
                                    "costUsdTicks": 900000000,
                                },
                            }
                        },
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    handle_candidate_failure(
        "qwen-local",
        {
            "stderr": "",
            "stdout": "",
            "returncode": 1,
            "timed_out": False,
            "session_id": sid_loc,
            "session_root": sess_root,
        },
    )
    err_loc = capsys.readouterr().err
    assert (
        "[PEER-FAILOVER] qwen-local failed (QUOTA_EXHAUSTED, wasted 600 tok / $0.0000): 429"
        in err_loc
    )


def test_adversarial_false_positive_and_json_envelope_quota(tmp_path: Path) -> None:
    """Verify COND-03 & COND-P2-01: no regex on tool_call/free stdout; structured JSON stopReason caught."""
    from ccba_harness._peer_failover import classify_dispatch_failure

    sess_root = tmp_path / "sessions"
    sid = "adv11111-1111-2222-3333-444444444444"
    sdir = sess_root / sid
    sdir.mkdir(parents=True)
    (sdir / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "tool_call_update",
                                "rawOutput": "HTTP 429 quota exceeded rate_limit",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "agent_message_chunk",
                                "text": "Checking 429 quota handling",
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
                                "error": {"data": {"message": "syntax check failed"}},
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
        "", "", 1, False, session_id=sid, session_root=sess_root
    )
    assert reason == "PROCESS_ERROR"
    assert snippet == "syntax check failed"

    # Free-form stdout containing rate_limit must NOT trigger QUOTA_EXHAUSTED (COND-03)
    assert classify_dispatch_failure("", "rate_limit", 0, False)[0] == "INVALID_VERDICT"
    assert (
        classify_dispatch_failure(
            "", json.dumps({"stopReason": "end_turn", "text": "rate_limit"}), 0, False
        )[0]
        == "INVALID_VERDICT"
    )

    # Structured JSON envelope with stopReason=rate_limit or error quota MUST trigger QUOTA_EXHAUSTED (COND-P2-01)
    assert (
        classify_dispatch_failure(
            "", json.dumps({"stopReason": "rate_limit", "text": ""}), 0, False
        )[0]
        == "QUOTA_EXHAUSTED"
    )
    r_err, s_err = classify_dispatch_failure(
        "", json.dumps({"error": {"message": "429 quota exceeded"}}), 1, False
    )
    assert r_err == "QUOTA_EXHAUSTED"
    assert "429 quota exceeded" in s_err


def test_updates_turn_scoping_and_retry_precedence(tmp_path: Path) -> None:
    """Verify COND-02 & COND-P2-03: prior-turn retry_state, retrying, and turn_completed precedence."""
    from ccba_harness._peer_failover import classify_dispatch_failure

    sess_root = tmp_path / "sessions"

    # 1. Stale retry_state(exhausted) before user_message must not override TIMEOUT
    sid1 = "turn1111-1111-2222-3333-444444444444"
    (d1 := sess_root / sid1).mkdir(parents=True)
    (d1 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "exhausted",
                                "reason": "429 rate limit",
                            }
                        }
                    }
                ),
                json.dumps({"params": {"update": {"sessionUpdate": "user_message", "text": "go"}}}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        classify_dispatch_failure("", "", None, True, session_id=sid1, session_root=sess_root)[0]
        == "TIMEOUT"
    )

    # 2. Transient retry_state(retrying) + turn_completed(end_turn) + rc=0 -> INVALID_VERDICT
    sid2 = "turn2222-1111-2222-3333-444444444444"
    (d2 := sess_root / sid2).mkdir(parents=True)
    (d2 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "retrying",
                                "reason": "429 transient",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {"sessionUpdate": "turn_completed", "stop_reason": "end_turn"}
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        classify_dispatch_failure("", "", 0, False, session_id=sid2, session_root=sess_root)[0]
        == "INVALID_VERDICT"
    )

    # 3. Exhausted retry_state followed by non-quota turn_completed -> newest turn_completed decides
    sid3 = "turn3333-1111-2222-3333-444444444444"
    (d3 := sess_root / sid3).mkdir(parents=True)
    (d3 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "exhausted",
                                "reason": "429",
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
                                "error": {"message": "context too long"},
                            }
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    r3, s3 = classify_dispatch_failure("", "", 1, False, session_id=sid3, session_root=sess_root)
    assert r3 == "PROCESS_ERROR"
    assert s3 == "context too long"

    # 4. Two turn_completed without user_* boundary: only newest turn_completed applies (COND-P2-03)
    sid4 = "turn4444-1111-2222-3333-444444444444"
    (d4 := sess_root / sid4).mkdir(parents=True)
    (d4 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "turn_completed",
                                "stop_reason": "rate_limit",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {"sessionUpdate": "turn_completed", "stop_reason": "end_turn"}
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        classify_dispatch_failure("", "", 0, False, session_id=sid4, session_root=sess_root)[0]
        == "INVALID_VERDICT"
    )


def test_oversized_single_line_updates_falls_back_to_stderr(tmp_path: Path) -> None:
    """Verify COND-06: single JSONL line > 131_072 B yields empty window and falls back to stderr."""
    from ccba_harness._peer_failover import classify_dispatch_failure

    sess_root = tmp_path / "sessions"
    sid = "over1111-1111-2222-3333-444444444444"
    sdir = sess_root / sid
    sdir.mkdir(parents=True)
    single_big_line = json.dumps(
        {
            "params": {
                "update": {
                    "sessionUpdate": "turn_completed",
                    "stop_reason": "rate_limit",
                    "blob": "x" * 140_000,
                }
            }
        }
    )
    (sdir / "updates.jsonl").write_text(single_big_line + "\n", encoding="utf-8")
    assert classify_dispatch_failure(
        "boom", "", 1, False, session_id=sid, session_root=sess_root
    ) == ("PROCESS_ERROR", "boom")
    assert (
        classify_dispatch_failure(
            "HTTP 429 quota", "", 1, False, session_id=sid, session_root=sess_root
        )[0]
        == "QUOTA_EXHAUSTED"
    )


def test_peer_cooldown_stderr_logging_and_purity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify COND-05: filter_candidates_for_dispatch is pure; prepare_invoke_context logs [PEER-COOLDOWN]."""
    from ccba_harness._peer_failover import (
        filter_candidates_for_dispatch,
        prepare_invoke_context,
        record_quota_cooldown,
    )
    from ccba_harness.peer import PeerPromptEnvelope, render_prompt_header

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.setenv("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", "50")
    record_quota_cooldown("grok-4.7", "429 limit")

    # 1. filter_candidates_for_dispatch remains pure (no stderr)
    res = filter_candidates_for_dispatch(
        ["grok-4.7", "claude-opus-5-5-high", "qwen-local"],
        prompt_bytes=200,
        explicit_model=False,
    )
    assert res == ["claude-opus-5-5-high"]
    assert capsys.readouterr().err == ""

    prompt = tmp_path / "prompt_grok_cd.md"
    env = PeerPromptEnvelope(
        request_id="req-cd-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="audit",
        profile="audit_plan",
        subject="Cooldown log test",
        timestamp="2026-11-29T12:00:00+07:00",
        output_path="grok_cd.md",
    )
    prompt.write_text(render_prompt_header(env) + ("X" * 100), encoding="utf-8")

    # 2. prepare_invoke_context logs [PEER-COOLDOWN] for grok-4.7 only (not size-dropped qwen-local)
    ctx = prepare_invoke_context(prompt, None, None, None, None, None, False, None, None, None)
    assert ctx is not None
    err = capsys.readouterr().err
    assert "[PEER-COOLDOWN] Skipping grok-4.7" in err
    assert "qwen-local" not in err

    # 3. explicit model or CCBA_PEER_IGNORE_COOLDOWN suppresses [PEER-COOLDOWN]
    prepare_invoke_context(prompt, "grok-4.7", None, None, None, None, False, None, None, None)
    assert capsys.readouterr().err == ""
    monkeypatch.setenv("CCBA_PEER_IGNORE_COOLDOWN", "1")
    prepare_invoke_context(prompt, None, None, None, None, None, False, None, None, None)
    assert capsys.readouterr().err == ""
    monkeypatch.delenv("CCBA_PEER_IGNORE_COOLDOWN")

    # 4. Fail-open logs [PEER-COOLDOWN] failing open
    record_quota_cooldown("claude-opus-5-5-high", "429")
    record_quota_cooldown("gemini-4-carbon-high", "429")
    prepare_invoke_context(prompt, None, None, None, None, None, False, None, None, None)
    err_open = capsys.readouterr().err
    assert "[PEER-COOLDOWN] All candidates in cooldown" in err_open
    assert "failing open" in err_open


def test_peer_cooldown_stderr_preserves_240_char_quota_snippet_and_single_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify _emit_cooldown_logs preserves >80-char quota snippets, normalizes newlines, and falls back."""
    import json
    import time

    from ccba_harness._peer_failover import (
        DEFAULT_STDERR_SNIPPET_MAX_CHARS,
        _emit_cooldown_logs,
        record_quota_cooldown,
    )

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))

    long_reason = (
        "API error (status 429 Too Many Requests): subscription:free-usage-exhausted:\n"
        "You've used all the included free usage for model grok-4.7 for now.   "
        "Usage resets over a rolling 24-hour window — tokens (actual/limit): 634010/600000. "
        + ("X" * 120)
    )
    record_quota_cooldown("grok-4.7", long_reason)
    _emit_cooldown_logs(["grok-4.7", "claude-opus-5-5-high"], explicit_model=False)
    err = capsys.readouterr().err.strip()
    assert err.startswith("[PEER-COOLDOWN] Skipping grok-4.7 ")
    assert "\n" not in err
    assert "tokens (actual/limit): 634010/600000." in err
    reason_part = err.split("reason: ", 1)[1].rstrip(")")
    assert len(reason_part) == DEFAULT_STDERR_SNIPPET_MAX_CHARS

    # Whitespace-only stored reason falls back cleanly to "quota"
    now_ts = time.time()
    cd_file.write_text(
        json.dumps(
            {
                "grok-4.7": {
                    "reason": "   \n\t  ",
                    "recorded_at": now_ts,
                    "expires_at": now_ts + 600.0,
                }
            }
        ),
        encoding="utf-8",
    )
    _emit_cooldown_logs(["grok-4.7", "claude-opus-5-5-high"], explicit_model=False, now=now_ts)
    err_ws = capsys.readouterr().err.strip()
    assert "reason: quota)" in err_ws


def test_malformed_jsonrpc_params_usage_ints_and_empty_turn_completed_with_exhausted_retry(
    tmp_path: Path,
) -> None:
    """Verify C-01/C-02/C-03: non-dict params, non-numeric usage, and empty-error turn_completed precedence."""
    from ccba_harness._peer_failover import (
        _extract_updates_failure_signals,
        classify_dispatch_failure,
    )

    sess_root = tmp_path / "sessions"

    # C-01 & C-02: malformed params + non-numeric usage never raise
    sid1 = "hard1111-1111-2222-3333-444444444444"
    (d1 := sess_root / sid1).mkdir(parents=True)
    (d1 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"params": ["not-a-dict"]}),
                json.dumps({"params": "str-params"}),
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "turn_completed",
                                "stop_reason": "rate_limit",
                                "usage": {"totalTokens": "n/a", "inputTokens": "bad"},
                            }
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    sig1 = _extract_updates_failure_signals(sid1, sess_root, candidate="grok-4.7")
    assert sig1.is_quota is True
    assert sig1.wasted_tokens == 0
    assert sig1.wasted_cost_usd == 0.0

    # C-03a: exhausted retry_state + non-quota turn_completed with empty error -> INVALID_VERDICT (no false cooldown)
    sid2 = "hard2222-1111-2222-3333-444444444444"
    (d2 := sess_root / sid2).mkdir(parents=True)
    (d2 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "exhausted",
                                "reason": "429 rate limit",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {"sessionUpdate": "turn_completed", "stop_reason": "end_turn"}
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        classify_dispatch_failure("", "", 0, False, session_id=sid2, session_root=sess_root)[0]
        == "INVALID_VERDICT"
    )

    # C-03b: exhausted retry_state + quota turn_completed with empty error -> uses retry_state reason
    sid3 = "hard3333-1111-2222-3333-444444444444"
    (d3 := sess_root / sid3).mkdir(parents=True)
    (d3 / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "exhausted",
                                "reason": "429 rate limit",
                            }
                        }
                    }
                ),
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "turn_completed",
                                "stop_reason": "rate_limit",
                            }
                        }
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    r3, s3 = classify_dispatch_failure("", "", 1, False, session_id=sid3, session_root=sess_root)
    assert r3 == "QUOTA_EXHAUSTED"
    assert s3 == "429 rate limit"


def test_tiered_subscription_cooldown_ttl_and_full_quota_snippet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify tiered 24h subscription cooldown TTL, env overrides, and actual/limit snippet retention."""
    from ccba_harness._peer_failover import (
        handle_candidate_failure,
        load_active_cooldowns,
        record_quota_cooldown,
    )

    cd_file = tmp_path / ".ccba_quota_cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)

    sub_msg = (
        "API error (status 429 Too Many Requests): subscription:free-usage-exhausted: "
        "You've used all the included free usage for model grok-4.7 for now. "
        "Usage resets over a rolling 24-hour window — tokens (actual/limit): 634010/600000. "
        "Upgrade to a Grok subscription for higher limits: https://grok.com/supergrok"
    )
    now = 1_700_000_000.0

    # 1. Unset env vars: burst 429 uses 1800s; 24h subscription exhaustion uses 7200s
    record_quota_cooldown("claude-opus-5-5-high", "HTTP 429 Too Many Requests", now=now)
    record_quota_cooldown("grok-4.7", sub_msg, now=now)
    assert "claude-opus-5-5-high" in load_active_cooldowns(now=now + 1700.0)
    assert "claude-opus-5-5-high" not in load_active_cooldowns(now=now + 1900.0)
    assert "grok-4.7" in load_active_cooldowns(now=now + 3600.0)
    assert "grok-4.7" not in load_active_cooldowns(now=now + 7300.0)

    # 2. Explicit CCBA_PEER_COOLDOWN_TTL alone governs both (preserves legacy override contract)
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "600")
    record_quota_cooldown("grok-4.7", sub_msg, now=now)
    assert "grok-4.7" in load_active_cooldowns(now=now + 500.0)
    assert "grok-4.7" not in load_active_cooldowns(now=now + 650.0)

    # 3. Explicit CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL overrides subscription tier independently
    monkeypatch.setenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", "3600")
    record_quota_cooldown("claude-opus-5-5-high", "HTTP 429 Too Many Requests", now=now)
    record_quota_cooldown("grok-4.7", sub_msg, now=now)
    assert "claude-opus-5-5-high" not in load_active_cooldowns(now=now + 650.0)
    assert "grok-4.7" in load_active_cooldowns(now=now + 2000.0)
    assert "grok-4.7" not in load_active_cooldowns(now=now + 3700.0)

    # 4. Master kill-switch CCBA_PEER_COOLDOWN_TTL="0" disables recording even with sub override
    cd_zero = tmp_path / ".ccba_quota_cooldown_zero.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_zero))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "0")
    record_quota_cooldown("grok-4.7", sub_msg, now=now)
    assert not cd_zero.exists()
    assert load_active_cooldowns(now=now) == {}

    # 5. Full 232-char subscription error preserves "634010/600000" in stderr and persisted reason
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    sess_root = tmp_path / "sessions"
    sid = "sub42911-1111-2222-3333-444444444444"
    (sdir := sess_root / sid).mkdir(parents=True)
    (sdir / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "rate_limit",
                        "error": {
                            "code": -32003,
                            "message": "Rate limited",
                            "data": {"message": sub_msg},
                        },
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    handle_candidate_failure(
        "grok-4.7",
        {
            "stderr": "",
            "stdout": "",
            "returncode": 1,
            "timed_out": False,
            "session_id": sid,
            "session_root": sess_root,
        },
    )
    err = capsys.readouterr().err
    assert "[PEER-FAILOVER] grok-4.7 failed (QUOTA_EXHAUSTED):" in err
    assert "634010/600000" in err
    cds = load_active_cooldowns(now=time.time())
    assert "634010/600000" in cds["grok-4.7"]["reason"]
