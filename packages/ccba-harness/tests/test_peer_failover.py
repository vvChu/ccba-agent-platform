"""test_peer_failover.py - Deterministic tests for 4-tier peer failover, quota cooldown, and reasoning recovery."""

from __future__ import annotations

import datetime
import json
import time
from pathlib import Path
from typing import Any

import pytest


def test_resolve_target_models_4tier_and_legacy_compat() -> None:
    """Verify _resolve_target_models reads fallback_models chain, deduplicates, and preserves legacy specs."""
    from ccba_harness.peer import PROFILE_SPECS, _resolve_target_models

    chain = _resolve_target_models(None, None, PROFILE_SPECS["audit_plan"])
    assert chain == [
        "grok-4.7",
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-carbon-high",
        "local-coder",
        "copilot-gpt-4-1",
    ]

    legacy_spec = {"model": "grok-4.7", "fallback_model": "gemini-4-neon-xhigh"}
    assert _resolve_target_models(None, None, legacy_spec) == ["grok-4.7", "gemini-4-neon-xhigh"]
    assert _resolve_target_models("claude-sonnet-5-5-high", None, PROFILE_SPECS["audit_plan"]) == [
        "claude-sonnet-5-5-high"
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
        if model in ("claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "copilot-gpt-4-1"):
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
    assert attempts == [
        "grok-4.7",
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-carbon-high",
    ]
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
    err_ignore = capsys.readouterr().err
    assert "[PEER-COOLDOWN]" not in err_ignore
    assert "[PEER-LOCAL-GUARD] Skipping local models: prompt" in err_ignore
    monkeypatch.delenv("CCBA_PEER_IGNORE_COOLDOWN")

    # 4. Fail-open logs [PEER-COOLDOWN] failing open
    record_quota_cooldown("claude-opus-5-5-high", "429")
    record_quota_cooldown("apikeyfun-claude-opus-5-5", "INSUFFICIENT_BALANCE")
    record_quota_cooldown("copilot-gpt-4-1", "429")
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

    # 1. Unset env vars: burst 429 uses 1800s; 24h subscription exhaustion uses 14400s
    record_quota_cooldown("claude-opus-5-5-high", "HTTP 429 Too Many Requests", now=now)
    record_quota_cooldown("grok-4.7", sub_msg, now=now)
    assert "claude-opus-5-5-high" in load_active_cooldowns(now=now + 1700.0)
    assert "claude-opus-5-5-high" not in load_active_cooldowns(now=now + 1900.0)
    assert "grok-4.7" in load_active_cooldowns(now=now + 7300.0)
    assert "grok-4.7" not in load_active_cooldowns(now=now + 14500.0)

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


def test_invoke_grok_cli_syncs_live_status_pre_and_finally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify IMP-1: status.json shows waiting_for_grok/in_progress mid-dispatch and syncs on failure."""
    from ccba_harness.peer import PeerPromptEnvelope, invoke_grok_cli, render_prompt_header

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = pe_dir / "prompt_grok_live_status_test.md"
    env = PeerPromptEnvelope(
        request_id="req-live-status-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="audit",
        profile="audit_plan",
        subject="Live status sync",
        timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        output_path=".md/peer_exchange/grok_live_status_test.md",
    )
    prompt.write_text(render_prompt_header(env) + "Plan body\n", encoding="utf-8")

    observed_during: list[dict[str, Any]] = []

    def _fake_dispatch(
        p_path: Path, out_file: Path, cand: str, opts: dict[str, Any], wt: bool, **kw: Any
    ) -> bool:
        observed_during.append(json.loads((pe_dir / "status.json").read_text(encoding="utf-8")))
        return False

    monkeypatch.setattr("ccba_harness.peer._dispatch_grok_candidate", _fake_dispatch)
    ok = invoke_grok_cli(prompt, model="grok-4.7")
    assert ok is False
    assert observed_during, "Dispatch callback was not invoked"
    mid = observed_during[0]
    assert mid["peers"]["antigravity"]["status"] == "waiting_for_grok"
    assert mid["peers"]["grok"]["status"] == "in_progress"
    assert mid["exchange_stats"]["pending_grok"] == ["prompt_grok_live_status_test.md"]
    # Even on failure (ok == False), finally block refreshed status.json
    after_fail = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
    assert after_fail["exchange_stats"]["pending_grok"] == ["prompt_grok_live_status_test.md"]

    # Now succeed in a clean peer_exchange dir and verify finally transitions back to idle
    pe_ok = tmp_path / "ok_case" / ".md" / "peer_exchange"
    pe_ok.mkdir(parents=True)
    prompt_ok = pe_ok / "prompt_grok_live_status_ok.md"
    env_ok = env.model_copy(
        update={
            "request_id": "req-live-status-002",
            "output_path": ".md/peer_exchange/grok_live_status_ok.md",
        }
    )
    prompt_ok.write_text(render_prompt_header(env_ok) + "Plan body\n", encoding="utf-8")

    def _fake_dispatch_ok(
        p_path: Path, out_file: Path, cand: str, opts: dict[str, Any], wt: bool, **kw: Any
    ) -> bool:
        out_file.write_text(
            "---\nrequest_id: req-live-status-002\nverdict: APPROVE_PLAN\nrisk_score: 1\n"
            "conditions: []\nsummary: ok\n---\nApproved\n",
            encoding="utf-8",
        )
        return True

    monkeypatch.setattr("ccba_harness.peer._dispatch_grok_candidate", _fake_dispatch_ok)
    assert invoke_grok_cli(prompt_ok, model="grok-4.7") is True
    after_ok = json.loads((pe_ok / "status.json").read_text(encoding="utf-8"))
    assert after_ok["peers"]["antigravity"]["status"] == "idle"
    assert after_ok["peers"]["grok"]["status"] == "idle"
    assert after_ok["exchange_stats"]["pending_grok"] == []


def test_session_sticky_affinity_tier12_recovery_prefix_and_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify IMP-2 sticky affinity, prefix boundary (N-03), missing usage.json (N-01), and Tier 3/4 recovery."""
    from urllib.parse import quote as _url_quote

    from ccba_harness._peer_failover import (
        apply_session_sticky_affinity,
        resolve_parent_session_model,
    )

    sess_root = tmp_path / "grok_sessions"
    cwd_dir = sess_root / _url_quote(str(Path.cwd()), safe="")

    def _write_usage(sid: str, model_id: str, *, use_cwd: bool = True) -> None:
        base = (cwd_dir if use_cwd else (sess_root / "other_repo")) / sid
        base.mkdir(parents=True, exist_ok=True)
        (base / "usage.json").write_text(
            json.dumps(
                {
                    "sessionId": sid,
                    "session": {"primaryModelId": model_id},
                    "turns": [{"turnNumber": 1, "primaryModelId": model_id}],
                }
            ),
            encoding="utf-8",
        )

    cands = ["grok-4.7", "claude-opus-5-5-high", "gemini-4-hydrogen-xhigh", "local-coder"]

    # 1. Parent used claude-opus-5-5-high -> sticky promotes it ahead of grok-4.7 even without cooldown (N-05)
    sid_claude = "11111111-1111-1111-1111-111111111111"
    _write_usage(sid_claude, "claude-opus-5-5-high")
    reordered, sticky = apply_session_sticky_affinity(
        cands, sid_claude, explicit_model=False, session_root=sess_root, emit_log=True
    )
    assert sticky == "claude-opus-5-5-high"
    assert reordered[0] == "claude-opus-5-5-high"
    assert reordered[1] == "grok-4.7"
    assert "[PEER-STICKY] Preferring claude-opus-5-5-high" in capsys.readouterr().err

    # 2. Longest-prefix + boundary check (N-03): grok-4.7-build matches grok-4.7, not grok-4 vs grok-40
    sid_build = "22222222-2222-2222-2222-222222222222"
    _write_usage(sid_build, "grok-4.7-build", use_cwd=False)
    reordered_b, sticky_b = apply_session_sticky_affinity(
        ["claude-opus-5-5-high", "grok-4.7"],
        sid_build,
        explicit_model=False,
        session_root=sess_root,
    )
    assert sticky_b == "grok-4.7"
    assert reordered_b == ["grok-4.7", "claude-opus-5-5-high"]
    sid_40 = "22222222-2222-2222-2222-222222222240"
    _write_usage(sid_40, "grok-40", use_cwd=False)
    reordered_no_false_prefix, sticky_none = apply_session_sticky_affinity(
        ["claude-opus-5-5-high", "grok-4"],
        sid_40,
        explicit_model=False,
        session_root=sess_root,
    )
    assert sticky_none is None
    assert reordered_no_false_prefix == ["claude-opus-5-5-high", "grok-4"]

    # 3. Same-family (gemini-*) and local (qwen-local) do NOT stick, allowing Pass 2+ recovery
    sid_gem = "33333333-3333-3333-3333-333333333333"
    _write_usage(sid_gem, "gemini-4-carbon-high")
    assert apply_session_sticky_affinity(
        cands, sid_gem, explicit_model=False, session_root=sess_root
    ) == (cands, None)
    sid_loc = "44444444-4444-4444-4444-444444444444"
    _write_usage(sid_loc, "qwen-local")
    assert apply_session_sticky_affinity(
        cands, sid_loc, explicit_model=False, session_root=sess_root
    ) == (cands, None)

    # 4. Missing usage.json (N-01), invalid glob sid (COND-03), explicit_model, and pytest isolation
    (cwd_dir / "55555555-5555-5555-5555-555555555555").mkdir(parents=True)
    assert (
        resolve_parent_session_model("55555555-5555-5555-5555-555555555555", session_root=sess_root)
        is None
    )
    assert resolve_parent_session_model("*../etc", session_root=sess_root) is None
    assert apply_session_sticky_affinity(
        cands, sid_claude, explicit_model=True, session_root=sess_root
    ) == (cands, None)
    assert resolve_parent_session_model(sid_claude, session_root=None) is None


def test_session_sticky_affinity_same_tier3_when_tier12_exhausted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Promote Tier-3 same-family parent model only when Tier 1-2 candidates are unavailable."""
    from ccba_harness._peer_failover import apply_session_sticky_affinity

    sess_root = tmp_path / "grok_sessions"

    def _write_usage(sid: str, model_id: str) -> None:
        base = sess_root / "proj" / sid
        base.mkdir(parents=True, exist_ok=True)
        (base / "usage.json").write_text(
            json.dumps(
                {
                    "sessionId": sid,
                    "session": {"primaryModelId": model_id},
                    "turns": [{"turnNumber": 1, "primaryModelId": model_id}],
                }
            ),
            encoding="utf-8",
        )

    sid_hydro = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    _write_usage(sid_hydro, "gemini-4-hydrogen-xhigh")

    # 1. Tier 1-2 exhausted (candidates[0] is gemini-*) -> stick to parent gemini-4-hydrogen-xhigh
    tier3_only = ["gemini-4-carbon-high", "gemini-4-hydrogen-xhigh"]
    reordered, sticky = apply_session_sticky_affinity(
        tier3_only, sid_hydro, explicit_model=False, session_root=sess_root, emit_log=True
    )
    assert sticky == "gemini-4-hydrogen-xhigh"
    assert reordered == ["gemini-4-hydrogen-xhigh", "gemini-4-carbon-high"]
    assert "[PEER-STICKY] Preferring gemini-4-hydrogen-xhigh" in capsys.readouterr().err

    # 2. Tier 1 available (candidates[0] is grok-4.7) -> do NOT stick, recover to Tier 1
    with_tier1 = ["grok-4.7", "gemini-4-carbon-high", "gemini-4-hydrogen-xhigh"]
    assert apply_session_sticky_affinity(
        with_tier1, sid_hydro, explicit_model=False, session_root=sess_root
    ) == (with_tier1, None)

    # 3. Parent gemini-* not in profile candidates -> do NOT stick or inject
    sid_neon = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    _write_usage(sid_neon, "gemini-4-neon-xhigh")
    assert apply_session_sticky_affinity(
        tier3_only, sid_neon, explicit_model=False, session_root=sess_root
    ) == (tier3_only, None)

    # 4. Tier 4 local parent remains strictly non-sticky even when candidates[0] is local
    sid_local = "cccccccc-cccc-cccc-cccc-cccccccccccc"
    _write_usage(sid_local, "qwen-local")
    local_cands = ["local-coder", "qwen-local"]
    assert apply_session_sticky_affinity(
        local_cands, sid_local, explicit_model=False, session_root=sess_root
    ) == (local_cands, None)


def test_prepare_invoke_context_sticky_effective_resume_and_signoff_triage_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify COND-01 (eff_resume from CLI, YAML, auto-discover, opt-out 'new') & IMP-4 triage warning."""
    from ccba_harness._peer_failover import prepare_invoke_context
    from ccba_harness.peer import PeerPromptEnvelope, render_prompt_header

    sess_root = tmp_path / "sessions"
    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(sess_root))
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))

    sid_parent = "66666666-6666-6666-6666-666666666666"
    sdir = sess_root / "proj" / sid_parent
    sdir.mkdir(parents=True)
    (sdir / "usage.json").write_text(
        json.dumps({"session": {"primaryModelId": "claude-opus-5-5-high"}}), encoding="utf-8"
    )

    pe_dir = tmp_path / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)

    # 1. YAML resume_session_id + missing triage tags on signoff_diff -> sticky + [WARN-SIGNOFF-MISSING-TRIAGE]
    p_yaml = pe_dir / "prompt_grok_demo_signoff.md"
    env_yaml = PeerPromptEnvelope(
        request_id="req-demo-signoff-002",
        from_agent="antigravity",
        to_agent="grok",
        request_type="verify",
        profile="signoff_diff",
        resume_session_id=sid_parent,
        subject="Signoff YAML",
        timestamp="2026-12-01T08:05:00+07:00",
        output_path=".md/peer_exchange/grok_demo_signoff.md",
    )
    p_yaml.write_text(render_prompt_header(env_yaml) + "Fixed without tags.\n", encoding="utf-8")
    ctx_yaml = prepare_invoke_context(p_yaml, None, None, None, None, None, False, None, None, None)
    assert ctx_yaml is not None
    assert ctx_yaml[2][0] == "claude-opus-5-5-high"
    err_yaml = capsys.readouterr().err
    assert "[PEER-STICKY] Preferring claude-opus-5-5-high" in err_yaml
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" in err_yaml

    # 2. Opt-out resume_session_id='new' does NOT trigger sticky or triage warning
    p_new = pe_dir / "prompt_grok_demo_optout.md"
    p_new.write_text(
        render_prompt_header(env_yaml.model_copy(update={"resume_session_id": "new"})) + "Body\n",
        encoding="utf-8",
    )
    ctx_new = prepare_invoke_context(p_new, None, None, None, None, None, False, None, None, None)
    assert ctx_new is not None
    assert ctx_new[2][0] == "local-coder"
    assert capsys.readouterr().err == ""

    # 3. signoff_diff in empty dir (auto-discovery yields None) -> no warning, no sticky
    empty_dir = tmp_path / "empty_pe"
    empty_dir.mkdir()
    p_empty = empty_dir / "prompt_grok_empty_signoff.md"
    p_empty.write_text(
        render_prompt_header(env_yaml.model_copy(update={"resume_session_id": None})) + "Body\n",
        encoding="utf-8",
    )
    ctx_empty = prepare_invoke_context(
        p_empty, None, None, None, None, None, False, None, None, None
    )
    assert ctx_empty is not None
    assert ctx_empty[2][0] == "local-coder"
    assert capsys.readouterr().err == ""

    # 4. Auto-discovery on signoff_diff finds parent verdict session & respects [ADOPT_AS_IS] tag
    prior_verdict = pe_dir / "grok_demo.md"
    prior_verdict.write_text(
        "---\nrequest_id: req-demo-plan-001\nverdict: REVISE_PLAN\nrisk_score: 2\n"
        f"conditions: []\nsummary: x\ntelemetry:\n  session_id: {sid_parent}\n---\nBody\n",
        encoding="utf-8",
    )
    p_auto = pe_dir / "prompt_grok_demo_v2.md"
    p_auto.write_text(
        render_prompt_header(
            env_yaml.model_copy(
                update={
                    "request_id": "req-demo-v2",
                    "resume_session_id": None,
                    "output_path": ".md/peer_exchange/grok_demo_v2.md",
                }
            )
        )
        + "| C1 | [ADOPT_AS_IS] | Verified at peer.py:776 |\n",
        encoding="utf-8",
    )
    ctx_auto = prepare_invoke_context(p_auto, None, None, None, None, None, False, None, None, None)
    assert ctx_auto is not None
    assert ctx_auto[1]["resume_session_id"] == sid_parent
    assert ctx_auto[2][0] == "claude-opus-5-5-high"
    err_auto = capsys.readouterr().err
    assert "[PEER-STICKY] Preferring claude-opus-5-5-high" in err_auto
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" not in err_auto
    assert "[WARN-SIGNOFF-MISSING-LINE-ANCHOR]" not in err_auto

    # 5. signoff_diff WITH triage tag but WITHOUT file:line anchor emits LINE-ANCHOR warning, keeps False return
    p_no_anchor = pe_dir / "prompt_grok_demo_v3.md"
    p_no_anchor.write_text(
        render_prompt_header(
            env_yaml.model_copy(
                update={
                    "request_id": "req-demo-v3",
                    "resume_session_id": sid_parent,
                    "output_path": ".md/peer_exchange/grok_demo_v3.md",
                }
            )
        )
        + "| C1 | [ADOPT_AS_IS] | Adopted from memory without line anchor |\n",
        encoding="utf-8",
    )
    ctx_no_anchor = prepare_invoke_context(
        p_no_anchor, None, None, None, None, None, False, None, None, None
    )
    assert ctx_no_anchor is not None
    err_no_anchor = capsys.readouterr().err
    assert "[WARN-SIGNOFF-MISSING-TRIAGE]" not in err_no_anchor
    assert "[WARN-SIGNOFF-MISSING-LINE-ANCHOR]" in err_no_anchor


def test_retrying_state_denylist_and_candidate_start_live_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify C-05 (a)-(c) retrying fallback, denylist guard, and live active_model status sync."""
    from ccba_harness._peer_failover import (
        classify_dispatch_failure,
        handle_candidate_failure,
        load_active_cooldowns,
        run_candidates_with_failover,
    )
    from ccba_harness.peer import PeerPromptEnvelope, invoke_grok_cli, render_prompt_header

    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))
    sess_root = tmp_path / "sessions"

    def _write_updates(sid: str, updates: list[dict[str, Any]]) -> None:
        d = sess_root / sid
        d.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps({"params": {"update": u}}) for u in updates]
        (d / "updates.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # C-05 (a): retrying 429 is last event (including repeated retrying attempts) + timeout -> QUOTA_EXHAUSTED + cooldown
    sid_a = "aaaa1111-1111-2222-3333-444444444444"
    _write_updates(
        sid_a,
        [
            {"sessionUpdate": "user_message_chunk", "content": {"type": "text", "text": "go"}},
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "attempt": 1,
                "reason": "API error (status 429 Too Many Requests): rate limit",
            },
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "attempt": 2,
                "reason": "API error (status 429 Too Many Requests): rate limit",
            },
        ],
    )
    r_a, s_a = classify_dispatch_failure(
        "", "", None, True, session_id=sid_a, session_root=sess_root
    )
    assert r_a == "QUOTA_EXHAUSTED"
    assert "429 Too Many Requests" in s_a
    handle_candidate_failure(
        "grok-4.7",
        {
            "stderr": "",
            "stdout": "",
            "returncode": None,
            "timed_out": True,
            "session_id": sid_a,
            "session_root": sess_root,
        },
    )
    assert "grok-4.7" in load_active_cooldowns(now=time.time())

    # C-05 (b): retrying 429 followed by progress or non-retrying retry_state -> TIMEOUT, no cooldown
    sid_b = "bbbb1111-1111-2222-3333-444444444444"
    _write_updates(
        sid_b,
        [
            {"sessionUpdate": "retry_state", "type": "retrying", "reason": "429 Too Many Requests"},
            {"sessionUpdate": "agent_message_chunk", "content": {"type": "text", "text": "ok"}},
        ],
    )
    assert (
        classify_dispatch_failure("", "", None, True, session_id=sid_b, session_root=sess_root)[0]
        == "TIMEOUT"
    )
    sid_b2 = "bbbb2222-1111-2222-3333-444444444444"
    _write_updates(
        sid_b2,
        [
            {"sessionUpdate": "retry_state", "type": "retrying", "reason": "429 Too Many Requests"},
            {"sessionUpdate": "retry_state", "type": "recovered"},
        ],
    )
    assert (
        classify_dispatch_failure("", "", None, True, session_id=sid_b2, session_root=sess_root)[0]
        == "TIMEOUT"
    )

    # C-05 (c): retrying with non-quota reason -> TIMEOUT, no cooldown recorded
    sid_c = "cccc1111-1111-2222-3333-444444444444"
    _write_updates(
        sid_c,
        [
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "reason": "503 temporary backend reset",
            }
        ],
    )
    assert (
        classify_dispatch_failure("", "", None, True, session_id=sid_c, session_root=sess_root)[0]
        == "TIMEOUT"
    )
    handle_candidate_failure(
        "claude-opus-5-5-high",
        {
            "stderr": "",
            "stdout": "",
            "returncode": None,
            "timed_out": True,
            "session_id": sid_c,
            "session_root": sess_root,
        },
    )
    assert "claude-opus-5-5-high" not in load_active_cooldowns(now=time.time())

    # C-04: on_candidate_start exception must never block failover dispatch
    seen_cands: list[str] = []

    def _boom_hook(cand: str) -> None:
        seen_cands.append(cand)
        raise RuntimeError("status write failed")

    ok_hook = run_candidates_with_failover(
        ["grok-4.7", "claude-opus-5-5-high"],
        "grok-4.7",
        False,
        lambda c, d, fb: c == "claude-opus-5-5-high",
        on_candidate_start=_boom_hook,
    )
    assert ok_hook is True
    assert seen_cands == ["grok-4.7", "claude-opus-5-5-high"]

    # #2: invoke_grok_cli shows live active_model in status.json per candidate and restores latest_verdict on finally
    pe_dir = tmp_path / "live_mod" / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prior_resp = pe_dir / "grok_prev_live.md"
    prior_resp.write_text(
        "---\nrequest_id: req-prev-live\nverdict: APPROVE_PLAN\nrisk_score: 1\n"
        "conditions: []\nsummary: prev\ntelemetry:\n  session_id: prev-1\n"
        "  primary_model: claude-opus-5-5-high\n---\nPrev\n",
        encoding="utf-8",
    )
    prompt = pe_dir / "prompt_grok_live_model.md"
    env = PeerPromptEnvelope(
        request_id="req-live-model-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="plan",
        profile="audit_plan",
        subject="Live model sync",
        timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        output_path=".md/peer_exchange/grok_live_model.md",
    )
    prompt.write_text(render_prompt_header(env) + "Plan body\n", encoding="utf-8")

    mid_names: list[str] = []

    def _fake_disp(
        p_path: Path, out_file: Path, cand: str, opts: dict[str, Any], wt: bool, **kw: Any
    ) -> bool:
        st = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
        mid_names.append(st["peers"]["grok"]["name"])
        return False

    monkeypatch.setattr("ccba_harness.peer._dispatch_grok_candidate", _fake_disp)
    assert invoke_grok_cli(prompt, model="grok-4.7") is False
    assert mid_names == ["Peer Auditor & Gatekeeper (grok-4.7)"]
    after = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
    assert after["peers"]["grok"]["name"] == "Peer Auditor & Gatekeeper (claude-opus-5-5-high)"

    # C-04: 2-candidate failover without explicit model updates name candidate1 -> candidate2 -> latest_verdict
    monkeypatch.setenv("CCBA_PEER_IGNORE_COOLDOWN", "1")
    mid_fb: list[str] = []

    def _fake_fb(
        p_path: Path, out_file: Path, cand: str, opts: dict[str, Any], wt: bool, **kw: Any
    ) -> bool:
        st = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
        mid_fb.append(st["peers"]["grok"]["name"])
        return False

    monkeypatch.setattr("ccba_harness.peer._dispatch_grok_candidate", _fake_fb)
    assert invoke_grok_cli(prompt, profile="audit_plan") is False
    assert mid_fb[:2] == [
        "Peer Auditor & Gatekeeper (grok-4.7)",
        "Peer Auditor & Gatekeeper (claude-opus-5-5-high)",
    ]
    after_fb = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
    assert after_fb["peers"]["grok"]["name"] == "Peer Auditor & Gatekeeper (claude-opus-5-5-high)"


def test_sandbox_proxy_blocked_updates_extraction_and_fast_abort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify P1a: warnings-only stderr falls back to updates.jsonl and fast-aborts local candidates."""
    import ipaddress

    from ccba_harness._peer_failover import (
        classify_dispatch_failure,
        handle_candidate_failure,
        run_candidates_with_failover,
    )

    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))
    sess_root = tmp_path / "sessions"
    sid = "prx40011-1111-2222-3333-444444444444"
    (sdir := sess_root / sid).mkdir(parents=True)
    # Real 51e1b994 (62734de8) pattern: retry_state(type=failed) + turn_completed(stop_reason=error)
    (sdir / "updates.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "params": {
                            "update": {
                                "sessionUpdate": "retry_state",
                                "type": "failed",
                                "error_type": "api",
                                "message": "API error (status 400 Bad Request): Request failed (HTTP 400).",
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
                                "agent_result": "API error (status 400 Bad Request): Request failed (HTTP 400).",
                                "error": {
                                    "code": -32603,
                                    "message": "Internal error",
                                    "data": {
                                        "message": "API error (status 400 Bad Request): Request failed (HTTP 400).",
                                        "http_status": 400,
                                    },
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
    warn_stderr = (
        'warning: --disallowed-tools "write_file" names no tool, so it removes nothing\n'
        "warning: claude-opus-5-5-high has no effort levels; ignoring --effort xhigh\n"
    )
    loopback_v4_url = f"http://{ipaddress.IPv4Address(0x7F000001)}:37985"

    # 1. Loopback HTTP_PROXY without NO_PROXY + non-cloud candidate -> SANDBOX_PROXY_BLOCKED + clear error
    r1, s1 = classify_dispatch_failure(
        warn_stderr,
        "",
        1,
        False,
        session_id=sid,
        session_root=sess_root,
        candidate="claude-opus-5-5-high",
        env={"HTTP_PROXY": loopback_v4_url},
    )
    assert r1 == "SANDBOX_PROXY_BLOCKED"
    assert "400 Bad Request" in s1
    assert "--disallowed-tools" not in s1
    assert "unsandboxed ccba-harness peer-*" in s1

    # 2. Same updates.jsonl WITH NO_PROXY covering loopback -> PROCESS_ERROR (still exposes 400, drops warning)
    r2, s2 = classify_dispatch_failure(
        warn_stderr,
        "",
        1,
        False,
        session_id=sid,
        session_root=sess_root,
        candidate="claude-opus-5-5-high",
        env={
            "HTTP_PROXY": loopback_v4_url,
            "NO_PROXY": f"localhost,{ipaddress.IPv4Address(0x7F000001)}",
        },
    )
    assert r2 == "PROCESS_ERROR"
    assert "400 Bad Request" in s2
    assert "--disallowed-tools" not in s2

    # 3. Cloud grok-4.7, non-zero wasted_tokens, and explicit Direct IP proxy message checks
    r3, _ = classify_dispatch_failure(
        warn_stderr,
        "",
        1,
        False,
        session_id=sid,
        session_root=sess_root,
        candidate="grok-4.7",
        env={"HTTP_PROXY": "http://localhost:37985"},
    )
    assert r3 == "PROCESS_ERROR"

    sid_tok = "prx40022-1111-2222-3333-444444444444"
    (d_tok := sess_root / sid_tok).mkdir(parents=True)
    (d_tok / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "turn_completed",
                        "stop_reason": "error",
                        "usage": {"inputTokens": 120, "outputTokens": 0, "totalTokens": 120},
                        "error": {"message": "HTTP 400 validation failed"},
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    r4, _ = classify_dispatch_failure(
        "",
        "",
        1,
        False,
        session_id=sid_tok,
        session_root=sess_root,
        candidate="gemini-4-carbon-high",
        env={"HTTPS_PROXY": "http://[::1]:37985"},
    )
    assert r4 == "PROCESS_ERROR"

    r5, _ = classify_dispatch_failure(
        "HTTP 400: Direct IP access is not allowed",
        "",
        1,
        False,
        candidate="gemini-4-carbon-high",
        env={},
    )
    assert r5 == "SANDBOX_PROXY_BLOCKED"

    # 4. Fast-abort skips remaining local/gateway candidates while still allowing cloud grok-*
    called: list[str] = []

    def _fail_dispatch(cand: str, diag_out: dict[str, Any], _is_fb: bool) -> bool:
        called.append(cand)
        diag_out.update(
            {
                "stderr": warn_stderr,
                "stdout": "",
                "returncode": 1,
                "timed_out": False,
                "session_id": sid,
                "session_root": sess_root,
                "env": {"HTTP_PROXY": loopback_v4_url},
            }
        )
        return False

    assert (
        run_candidates_with_failover(
            ["claude-opus-5-5-high", "gemini-4-carbon-high", "qwen-local"],
            "grok-4.7",
            False,
            _fail_dispatch,
        )
        is False
    )
    assert called == ["claude-opus-5-5-high"]
    err_abort = capsys.readouterr().err
    assert "failed (SANDBOX_PROXY_BLOCKED):" in err_abort
    assert "Fast-aborting 2 remaining local/gateway candidate(s)" in err_abort

    called.clear()
    assert (
        run_candidates_with_failover(
            ["claude-opus-5-5-high", "grok-4.7", "gemini-4-carbon-high"],
            "grok-4.7",
            False,
            _fail_dispatch,
        )
        is False
    )
    assert called == ["claude-opus-5-5-high", "grok-4.7"]

    # 5. retry_state(type=failed) alone (no turn_completed) + empty stderr -> preserves failure message
    sid_f = "prx40033-1111-2222-3333-444444444444"
    (d_f := sess_root / sid_f).mkdir(parents=True)
    (d_f / "updates.jsonl").write_text(
        json.dumps(
            {
                "params": {
                    "update": {
                        "sessionUpdate": "retry_state",
                        "type": "failed",
                        "message": "upstream socket hangup",
                    }
                }
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        handle_candidate_failure(
            "qwen-local",
            {
                "stderr": "",
                "stdout": "",
                "returncode": 1,
                "timed_out": False,
                "session_id": sid_f,
                "session_root": sess_root,
            },
        )
        == "PROCESS_ERROR"
    )
    assert "upstream socket hangup" in capsys.readouterr().err


def test_peer_module_split_loc_budget_and_public_exports() -> None:
    """Verify Issue #969 split keeps target peer modules below 650 LOC and preserves peer.__all__."""
    import ccba_harness.peer as peer_mod

    src_dir = Path(peer_mod.__file__).resolve().parent
    split_modules = (
        "_peer_failover.py",
        "_peer_failover_signals.py",
        "_peer_progress.py",
        "_peer_watchdog.py",
        "peer.py",
        "_peer_sync.py",
        "_peer_models.py",
        "_peer_frontmatter.py",
    )
    for mod_name in split_modules:
        loc = len((src_dir / mod_name).read_text(encoding="utf-8").splitlines())
        assert loc < 650, f"{mod_name} expected < 650 LOC, got {loc}"

    for sym in peer_mod.__all__:
        assert hasattr(peer_mod, sym), f"Missing exported peer symbol: {sym}"


def test_resolve_cooldown_ttl_gateway_wait_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify dynamic Gateway Scheduling Limited Cooldown wait <N>s parsing and clamping."""
    from ccba_harness._peer_failover import _resolve_cooldown_ttl

    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", raising=False)

    assert (
        _resolve_cooldown_ttl("Details: All accounts rate-limited. Cooldown wait 364947s.")
        == 21600.0
    )
    assert _resolve_cooldown_ttl("Details: All accounts rate-limited. Cooldown wait 120s.") == 120.0
    assert _resolve_cooldown_ttl("Details: All accounts rate-limited. Cooldown wait 10s.") == 60.0
    assert _resolve_cooldown_ttl("Details: All accounts failed or unhealthy.") == 1800.0

    monkeypatch.setenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", "14400")
    assert _resolve_cooldown_ttl("Cooldown wait 364947s.") == 14400.0

    monkeypatch.setenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", "0")
    assert _resolve_cooldown_ttl("Cooldown wait 364947s.") == 1800.0
    monkeypatch.delenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", raising=False)

    monkeypatch.setenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", "3600")
    assert _resolve_cooldown_ttl("Cooldown wait 364947s.") == 3600.0

    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "300")
    assert _resolve_cooldown_ttl("Cooldown wait 364947s.") == 300.0


def test_local_resume_context_guard_filters_large_parent_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --resume drops local-* when parent session context exceeds 56K token limit."""
    from ccba_harness._peer_failover import (
        _apply_local_size_guard,
        estimate_parent_session_context_tokens,
        filter_candidates_for_dispatch,
    )

    sess_root = tmp_path / "sessions"
    monkeypatch.delenv("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", raising=False)
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))

    def _write_usage_payload(sid: str, payload: dict) -> None:
        sdir = sess_root / "proj" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "usage.json").write_text(json.dumps(payload), encoding="utf-8")

    sid_large = "11111111-aaaa-bbbb-cccc-000000000001"
    _write_usage_payload(
        sid_large,
        {
            "session": {"primaryModelId": "gemini-4-carbon-high"},
            "turns": [{"inputTokens": 169870, "outputTokens": 22289, "modelCalls": 1}],
        },
    )
    assert estimate_parent_session_context_tokens(sid_large, session_root=sess_root) == 192159
    cands = ["grok-4.7", "gemini-4-carbon-high", "local-coder", "qwen-local"]
    assert _apply_local_size_guard(
        cands,
        prompt_bytes=5000,
        explicit_model=False,
        resume_session_id=sid_large,
        session_root=sess_root,
    ) == ["grok-4.7", "gemini-4-carbon-high"]
    assert filter_candidates_for_dispatch(
        cands,
        prompt_bytes=5000,
        explicit_model=False,
        resume_session_id=sid_large,
        session_root=sess_root,
    ) == ["grok-4.7", "gemini-4-carbon-high"]

    # Multi-call parent turn: 914270 // 8 + 4973 = 119256 > 56000 -> drops local
    sid_multi = "11111111-aaaa-bbbb-cccc-000000000002"
    _write_usage_payload(
        sid_multi, {"turns": [{"inputTokens": 914270, "outputTokens": 4973, "modelCalls": 8}]}
    )
    assert estimate_parent_session_context_tokens(sid_multi, session_root=sess_root) == 119256
    assert _apply_local_size_guard(
        cands,
        prompt_bytes=100,
        explicit_model=False,
        resume_session_id=sid_multi,
        session_root=sess_root,
    ) == ["grok-4.7", "gemini-4-carbon-high"]

    # Boundary checks: Ca A (30875 <= 64000) and exact 64000 keep local; 64001 drops local
    for sid_b, inp_b, out_b, exp_est, exp_cands in (
        ("11111111-aaaa-bbbb-cccc-000000000010", 26211, 4664, 30875, cands),
        ("11111111-aaaa-bbbb-cccc-000000000011", 58000, 6000, 64000, cands),
        (
            "11111111-aaaa-bbbb-cccc-000000000012",
            58001,
            6000,
            64001,
            ["grok-4.7", "gemini-4-carbon-high"],
        ),
    ):
        _write_usage_payload(
            sid_b, {"turns": [{"inputTokens": inp_b, "outputTokens": out_b, "modelCalls": 1}]}
        )
        assert estimate_parent_session_context_tokens(sid_b, session_root=sess_root) == exp_est
        assert (
            _apply_local_size_guard(
                cands,
                prompt_bytes=100,
                explicit_model=False,
                resume_session_id=sid_b,
                session_root=sess_root,
            )
            == exp_cands
        )

    # Cross-model grok* parent strips session.reasoningTokens for local-coder (Q1)
    sid_grok = "11111111-aaaa-bbbb-cccc-000000000020"
    _write_usage_payload(
        sid_grok,
        {
            "session": {"primaryModelId": "grok-4.7-build", "reasoningTokens": 26986},
            "turns": [
                {
                    "inputTokens": 72191,
                    "outputTokens": 10013,
                    "reasoningTokens": 8610,
                    "modelCalls": 1,
                    "modelUsage": {"grok-4.7-build": {"inputTokens": 72191}},
                }
            ],
        },
    )
    assert estimate_parent_session_context_tokens(sid_grok, session_root=sess_root) == 82204
    assert (
        estimate_parent_session_context_tokens(
            sid_grok, session_root=sess_root, for_local_cross_model=True
        )
        == 55218
    )
    assert (
        _apply_local_size_guard(
            cands,
            prompt_bytes=100,
            explicit_model=False,
            resume_session_id=sid_grok,
            session_root=sess_root,
        )
        == cands
    )

    # Non-grok last turn (e.g. grok -> copilot -> local) MUST NOT double-subtract session.reasoningTokens
    sid_mixed = "11111111-aaaa-bbbb-cccc-000000000021"
    _write_usage_payload(
        sid_mixed,
        {
            "session": {"primaryModelId": "grok-4.7-build", "reasoningTokens": 38000},
            "turns": [
                {
                    "inputTokens": 135336,
                    "outputTokens": 918,
                    "reasoningTokens": 0,
                    "modelCalls": 2,
                    "modelUsage": {"copilot-gpt-4-1": {"inputTokens": 135336}},
                }
            ],
        },
    )
    assert (
        estimate_parent_session_context_tokens(
            sid_mixed, session_root=sess_root, for_local_cross_model=True
        )
        == 68586
    )
    assert _apply_local_size_guard(
        cands,
        prompt_bytes=100,
        explicit_model=False,
        resume_session_id=sid_mixed,
        session_root=sess_root,
    ) == ["grok-4.7", "gemini-4-carbon-high"]

    # Local-coder -> local-coder subtracts only last_turn reasoningTokens; corrupt huge sess rsn falls back safely
    sid_local_p = "11111111-aaaa-bbbb-cccc-000000000022"
    _write_usage_payload(
        sid_local_p,
        {
            "session": {"primaryModelId": "local-coder", "reasoningTokens": 18000},
            "turns": [
                {
                    "primaryModelId": "local-coder",
                    "inputTokens": 44000,
                    "outputTokens": 4800,
                    "reasoningTokens": 4300,
                    "modelCalls": 1,
                }
            ],
        },
    )
    assert (
        estimate_parent_session_context_tokens(
            sid_local_p, session_root=sess_root, for_local_cross_model=True
        )
        == 44500
    )

    sid_corrupt = "11111111-aaaa-bbbb-cccc-000000000023"
    _write_usage_payload(
        sid_corrupt,
        {
            "session": {"primaryModelId": "grok-4.7-build", "reasoningTokens": 999999},
            "turns": [
                {
                    "primaryModelId": "grok-4.7-build",
                    "inputTokens": 50000,
                    "outputTokens": 5000,
                    "reasoningTokens": 4000,
                    "modelCalls": 1,
                }
            ],
        },
    )
    assert (
        estimate_parent_session_context_tokens(
            sid_corrupt, session_root=sess_root, for_local_cross_model=True
        )
        == 51000
    )

    # Small parent session (2500 <= 56000), missing usage.json, explicit model, all-local, and disabled=0
    sid_small = "11111111-aaaa-bbbb-cccc-000000000003"
    _write_usage_payload(
        sid_small, {"turns": [{"inputTokens": 2000, "outputTokens": 500, "modelCalls": 1}]}
    )
    assert (
        _apply_local_size_guard(
            cands,
            prompt_bytes=100,
            explicit_model=False,
            resume_session_id=sid_small,
            session_root=sess_root,
        )
        == cands
    )
    assert (
        _apply_local_size_guard(
            cands,
            prompt_bytes=100,
            explicit_model=False,
            resume_session_id="99999999-aaaa-bbbb-cccc-000000000009",
            session_root=sess_root,
        )
        == cands
    )
    assert _apply_local_size_guard(
        ["local-coder"],
        prompt_bytes=100,
        explicit_model=True,
        resume_session_id=sid_large,
        session_root=sess_root,
    ) == ["local-coder"]
    assert _apply_local_size_guard(
        ["local-coder", "qwen-local"],
        prompt_bytes=100,
        explicit_model=False,
        resume_session_id=sid_large,
        session_root=sess_root,
    ) == ["local-coder", "qwen-local"]
    monkeypatch.setenv("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", "0")
    assert (
        _apply_local_size_guard(
            cands,
            prompt_bytes=100,
            explicit_model=False,
            resume_session_id=sid_large,
            session_root=sess_root,
        )
        == cands
    )


def test_has_terminal_quota_retry_and_watchdog_fast_abort(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify terminal 429 retry detection, cancelled-turn quota preservation, and watchdog abort."""
    import io
    import time
    from unittest.mock import MagicMock, patch

    from ccba_harness._peer_failover_signals import (
        _extract_updates_failure_signals,
        has_terminal_quota_retry,
    )
    from ccba_harness._peer_watchdog import (
        _poll_grok_process_with_watchdog,
        _should_abort_liveness_state,
    )

    monkeypatch.setenv("CCBA_PEER_SESSION_ROOT", str(tmp_path))

    def _write_session(sid: str, updates: list[dict], *, age_offset_s: float = 20.0) -> None:
        sdir = tmp_path / "proj" / sid
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "updates.jsonl").write_text(
            "\n".join(json.dumps({"params": {"update": u}}) for u in updates) + "\n",
            encoding="utf-8",
        )
        ts_val = time.time() - age_offset_s
        (sdir / "events.jsonl").write_text(
            json.dumps({"ts": ts_val, "type": "phase_changed", "phase": "waiting_for_model"})
            + "\n",
            encoding="utf-8",
        )

    # Case 1: Stuck retrying 429 with Gateway Cooldown wait >= 60s -> fast-abort & watchdog kills proc
    sid_gw = "90460555-e3fa-4304-9d0b-3e4bca9317d3"
    gw_retry = {
        "sessionUpdate": "retry_state",
        "type": "retrying",
        "attempt": 1,
        "reason": "API error (status 429 Too Many Requests): rate_limit_error: [Gateway Scheduling Limited] All accounts rate-limited. Cooldown wait 298359s.",
    }
    _write_session(sid_gw, [{"sessionUpdate": "user_message_chunk"}, gw_retry])
    assert has_terminal_quota_retry(sid_gw) is True
    assert _should_abort_liveness_state("phase_changed:waiting_for_model", 15.0, sid_gw) is True
    assert _should_abort_liveness_state("phase_changed:waiting_for_model", 10.0, sid_gw) is False

    fake_proc = MagicMock()
    fake_proc.poll.return_value = None
    fake_proc.pid = 999999
    with patch("ccba_harness._peer_watchdog._terminate_proc_tree") as mock_term:
        out_txt, ok = _poll_grok_process_with_watchdog(
            fake_proc,
            io.StringIO(),
            tmp_path / "nonexistent_out.md",
            time.time() - 30.0,
            60.0,
            sid_gw,
            lambda _p: None,
        )
    assert (out_txt, ok) == ("", False)
    mock_term.assert_called_once_with(fake_proc)

    # COND-01: Watchdog SIGTERM triggers turn_completed(cancelled) right after retrying -> keep quota!
    _write_session(
        sid_gw,
        [
            {"sessionUpdate": "user_message_chunk"},
            gw_retry,
            {"sessionUpdate": "turn_completed", "stop_reason": "cancelled"},
        ],
    )
    sig = _extract_updates_failure_signals(sid_gw, candidate="claude-opus-5-5-high")
    assert sig.is_quota is True
    assert "Cooldown wait 298359s" in sig.message

    # Case 2: subscription:free-usage-exhausted -> True
    sid_sub = "d0369fac-d012-4806-8f4b-885991aa6545"
    _write_session(
        sid_sub,
        [
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "reason": "API error (status 429 Too Many Requests): subscription:free-usage-exhausted",
            }
        ],
    )
    assert has_terminal_quota_retry(sid_sub) is True

    # Case 3: Short Cooldown wait 30s (< 60s) -> allow retries (False)
    sid_short = "11111111-1111-1111-1111-111111111113"
    _write_session(
        sid_short,
        [
            {
                "sessionUpdate": "retry_state",
                "type": "retrying",
                "reason": "API error (status 429): Cooldown wait 30s.",
            }
        ],
    )
    assert has_terminal_quota_retry(sid_short) is False

    # Case 4: retry_state followed by agent_thought_chunk (recovered!) -> False
    sid_rec = "11111111-1111-1111-1111-111111111114"
    _write_session(sid_rec, [gw_retry, {"sessionUpdate": "agent_thought_chunk"}])
    assert has_terminal_quota_retry(sid_rec) is False


def test_rag_core_local_detection_and_unexpected_local_fallback_guardrail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Replay session 53b38401 (rag-core) across local-allowed, deep_spec_audit, explicit override, and synthesis."""
    from ccba_harness import peer as peer_mod
    from ccba_harness._peer_failover import is_local_model
    from ccba_harness._peer_models import parse_verdict_from_md
    from ccba_harness._peer_telemetry import resolve_verdict_model_flags

    for alias in ("rag-core", "rag-light", "qwen-3.6-35b", "qwen3.5-9b", "tier-local"):
        assert is_local_model(alias) is True

    prompt_file = tmp_path / "prompt_grok_53b3.md"
    prompt_file.write_text(
        "---\n"
        "request_id: req-53b38401\n"
        "from_agent: antigravity\n"
        "to_agent: grok\n"
        "request_type: review\n"
        "subject: Replay 53b38401\n"
        "timestamp: '2026-12-03T13:41:00+07:00'\n"
        "output_path: grok_53b3.md\n"
        "---\n# Diff\n",
        encoding="utf-8",
    )
    out_file = tmp_path / "grok_53b3.md"
    usage_53b3 = {
        "session": {
            "primaryModelId": "rag-core",
            "inputTokens": 9920,
            "outputTokens": 3140,
            "reasoningTokens": 2239,
            "cachedReadTokens": 0,
            "totalTokens": 13060,
            "modelCalls": 1,
            "turnCount": 1,
        },
        "turns": [
            {
                "turnNumber": 1,
                "primaryModelId": "rag-core",
                "inputTokens": 9920,
                "outputTokens": 3140,
                "reasoningTokens": 2239,
                "totalTokens": 13060,
                "modelCalls": 1,
            }
        ],
    }
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(tmp_path / "cd.json"))
    monkeypatch.setattr(
        "ccba_harness._peer_telemetry._fetch_usage_json",
        lambda _sid, _to: usage_53b3,
    )
    monkeypatch.setattr(
        peer_mod,
        "_spawn_and_poll_grok",
        lambda *a, **kw: (
            "---\nrequest_id: req-53b38401\nverdict: APPROVE\nrisk_score: 1\nsummary: Clean\n---\n# OK\n",
            True,
        ),
    )

    # 1. audit_direct (allow_local=True) fell back to gemini-4-neon-xhigh -> Gateway routed to rag-core:
    #    cost=$0.00, NO COND-SAME-FAMILY-REVIEW, NO COND-UNEXPECTED-LOCAL-FALLBACK
    monkeypatch.setattr(
        "ccba_harness._peer_failover.load_active_cooldowns",
        lambda now=None: {
            "grok-4.7": {"expires_at": 9e9},
            "claude-opus-5-5-high": {"expires_at": 9e9},
        },
    )
    assert (
        peer_mod.invoke_grok_cli(prompt_file, profile="audit_direct", workspace_root=tmp_path)
        is True
    )
    v_direct = parse_verdict_from_md(out_file.read_text(encoding="utf-8"))
    assert v_direct is not None and v_direct.verdict == "APPROVE"
    assert v_direct.telemetry is not None and v_direct.telemetry.primary_model == "rag-core"
    assert v_direct.telemetry.cost_usd == 0.0
    assert [c.id for c in v_direct.conditions] == []

    # 2. deep_spec_audit (allow_local=False) silently routed to rag-core -> COND-UNEXPECTED-LOCAL-FALLBACK (blocking)
    out_file.unlink()
    assert (
        peer_mod.invoke_grok_cli(prompt_file, profile="deep_spec_audit", workspace_root=tmp_path)
        is True
    )
    v_deep = parse_verdict_from_md(out_file.read_text(encoding="utf-8"))
    assert v_deep is not None and v_deep.verdict == "APPROVE_WITH_CONDITIONS"
    assert any(c.id == "COND-UNEXPECTED-LOCAL-FALLBACK" and c.blocking for c in v_deep.conditions)

    # 3. Explicit non-local override (-m gemini-4-neon-xhigh) silently routed to rag-core -> blocking!
    out_file.unlink()
    assert (
        peer_mod.invoke_grok_cli(
            prompt_file,
            profile="audit_direct",
            model="gemini-4-neon-xhigh",
            workspace_root=tmp_path,
        )
        is True
    )
    v_exp = parse_verdict_from_md(out_file.read_text(encoding="utf-8"))
    assert v_exp is not None and v_exp.verdict == "APPROVE_WITH_CONDITIONS"
    assert any(c.id == "COND-UNEXPECTED-LOCAL-FALLBACK" and c.blocking for c in v_exp.conditions)

    # 4. Auto-Synthesis preserves allow_local=False via opts propagation
    assert resolve_verdict_model_flags(
        v_exp.telemetry,
        "gemini-4-neon-xhigh",
        verdict_ctx={
            "is_fallback": False,
            "explicit_model": True,
            "primary_model": "grok-4.7",
            "allow_local": False,
        },
    ) == (False, True)


def test_record_quota_cooldown_ttl_override_and_zero_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify ttl_override=900 writes 15m expiry while ttl<=0 returns False without clobber."""
    from ccba_harness._peer_failover import load_active_cooldowns, record_quota_cooldown

    cd_file = tmp_path / "cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    t0 = 1_700_000_000.0
    assert (
        record_quota_cooldown("claude-opus-5-5-high", "refusal", now=t0, ttl_override=900.0) is True
    )
    assert load_active_cooldowns(now=t0)["claude-opus-5-5-high"]["expires_at"] == t0 + 900.0
    assert record_quota_cooldown("other", "refusal", now=t0, ttl_override=0.0) is False
    assert "other" not in load_active_cooldowns(now=t0)
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "0")
    assert record_quota_cooldown("other", "429", now=t0, ttl_override=900.0) is False
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    assert "claude-opus-5-5-high" in load_active_cooldowns(now=t0)

    # Preserve longer existing 14400s cooldown when shorter ttl_override=900s arrives
    assert record_quota_cooldown("long-m", "429", now=t0, ttl_override=14400.0) is True
    assert record_quota_cooldown("long-m", "refusal", now=t0 + 10.0, ttl_override=900.0) is True
    assert load_active_cooldowns(now=t0 + 10.0)["long-m"]["expires_at"] == t0 + 14400.0


def test_dry_run_dispatch_and_co_review_profile_cooldown_and_future_ts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Dry-run handles opts['effective_profile'] without TypeError and scopes cooldowns per profile."""
    import datetime

    from ccba_harness._peer_failover import record_quota_cooldown
    from ccba_harness._peer_refusal_guard import format_dry_run_diag_lines, refusal_scope_key
    from ccba_harness.cli.commands.peer import (
        _resolve_dry_run_chain_and_lines,
        run_peer_co_review_cli,
        run_peer_dispatch_cli,
    )

    cd_file = tmp_path / "cooldown.json"
    monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
    record_quota_cooldown(
        refusal_scope_key("claude-opus-5-5-high", "code_review"),
        "refusal",
        ttl_override=900.0,
    )
    _, alias_lines = _resolve_dry_run_chain_and_lines(
        ["grok-4.7", "claude-opus-5-5-high"], None, False, None, profile="review"
    )
    assert any("claude-opus-5-5-high [code_review]" in ln for ln in alias_lines)
    assert format_dry_run_diag_lines([], [], 1, None, ["a"], None, "review") == []

    future_ts = (
        datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")
    prompt = tmp_path / "prompt_grok_review_x.md"
    prompt.write_text(
        f"---\nrequest_id: req-dry\nfrom_agent: antigravity\nto_agent: grok\nrequest_type: review\n"
        f"profile: code_review\nsubject: Dry\ntimestamp: '{future_ts}'\n"
        f"output_path: .md/peer_exchange/grok_review_x.md\n---\nBody\n",
        encoding="utf-8",
    )
    assert (
        run_peer_dispatch_cli(["--prompt-file", str(prompt), "--dry-run", "--root", str(tmp_path)])
        == 0
    )
    cap1 = capsys.readouterr()
    assert "[WARN-PROMPT-FUTURE-TIMESTAMP]" in cap1.err
    assert "claude-opus-5-5-high [code_review]" in cap1.out

    assert (
        run_peer_co_review_cli(["--prompt-file", str(prompt), "--dry-run", "--root", str(tmp_path)])
        == 0
    )
    cap2 = capsys.readouterr()
    assert "[WARN-PROMPT-FUTURE-TIMESTAMP]" in cap2.err
    assert "Active Cooldowns (code_review): claude-opus-5-5-high [code_review]" in cap2.out
    assert (
        "Effective Chain (code_review): grok-4.7 -> apikeyfun-claude-opus-5-5 "
        "-> gemini-4-hydrogen-xhigh -> local-coder -> copilot-gpt-4-1" in cap2.out
    )
    assert "Active Cooldowns (arch_audit):" not in cap2.out

    # With global grok-4.7 cooldown, arch_audit still picks claude-opus-5-5-high while code_review skips it
    record_quota_cooldown("grok-4.7", "429", ttl_override=900.0)
    assert (
        run_peer_co_review_cli(["--prompt-file", str(prompt), "--dry-run", "--root", str(tmp_path)])
        == 0
    )
    cap3 = capsys.readouterr()
    assert (
        "Effective Chain (arch_audit): claude-opus-5-5-high -> apikeyfun-claude-opus-5-5 "
        "-> gemini-4-carbon-high" in cap3.out
    )
    assert (
        "Effective Chain (code_review): apikeyfun-claude-opus-5-5 "
        "-> gemini-4-hydrogen-xhigh -> local-coder -> copilot-gpt-4-1" in cap3.out
    )


def test_format_summary_model_suffix_tags_local() -> None:
    """Append [LOCAL] suffix for local models without altering [FALLBACK]/[SAME-FAMILY] behavior."""
    from ccba_harness._peer_failover import format_summary_model_suffix

    assert (
        format_summary_model_suffix("qwen-local-primary", "grok-4.7")
        == " | Model: qwen-local-primary [FALLBACK] [LOCAL]"
    )
    assert (
        format_summary_model_suffix("qwen-local-primary", "qwen-local")
        == " | Model: qwen-local-primary [LOCAL]"
    )
    assert (
        format_summary_model_suffix("gemini-4-carbon-high", "grok-4.7")
        == " | Model: gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]"
    )
