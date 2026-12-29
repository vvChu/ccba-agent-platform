"""test_peer_failover_properties.py - Deterministic Hypothesis PBT for _peer_failover and _peer_dedup."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from urllib.parse import quote as url_quote

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ccba_harness._peer_dedup import build_dispatch_dedup_key
from ccba_harness._peer_failover import (
    DEFAULT_GATEWAY_COOLDOWN_MAX_TTL_SECONDS,
    DEFAULT_MIN_DYNAMIC_COOLDOWN_TTL_SECONDS,
    _apply_local_size_guard,
    _resolve_cooldown_ttl,
    apply_session_sticky_affinity,
    filter_candidates_for_dispatch,
    is_local_model,
    is_same_family_model,
    record_quota_cooldown,
)
from ccba_harness._peer_profiles import is_non_reasoning_model

pytestmark = pytest.mark.fast

_CLOUD_MODELS: tuple[str, ...] = (  # ccba:allow-raw-model
    "grok-4.7",
    "claude-opus-5-5-high",
    "copilot-gpt-4-1",
    "gemini-4-carbon-high",
)
_LOCAL_MODELS: tuple[str, ...] = (  # ccba:allow-raw-model
    "local-coder",
    "qwen-local",
)
_ALL_MODELS: tuple[str, ...] = (*_CLOUD_MODELS, *_LOCAL_MODELS)
_FIXED_SESSION_ID = "sess-sticky-pbt-01"
_ID_TEXT_ST = st.text(
    alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters="-_."),
    min_size=1,
    max_size=24,
)


def _write_sticky_usage(session_root: Path, cwd: Path, parent_model: str) -> None:
    """Create minimal usage.json for a simulated parent session under session_root."""
    usage_dir = session_root / url_quote(str(cwd), safe="") / _FIXED_SESSION_ID
    usage_dir.mkdir(parents=True, exist_ok=True)
    payload = {"session": {"primaryModelId": parent_model}}
    (usage_dir / "usage.json").write_text(json.dumps(payload), encoding="utf-8")


@given(
    wait_s=st.floats(min_value=0.01, max_value=100_000.0, allow_nan=False, allow_infinity=False),
)
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
def test_cooldown_ttl_clamping_bounds(wait_s: float, monkeypatch: pytest.MonkeyPatch) -> None:
    """Theorem 6 (C4): Clearing all 3 cooldown env vars clamps parsed wait seconds into [60, 21600]."""
    monkeypatch.delenv("CCBA_PEER_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL", raising=False)
    monkeypatch.delenv("CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL", raising=False)

    formatted = f"{wait_s:.2f}"
    parsed = float(formatted)
    ttl = _resolve_cooldown_ttl(f"Cooldown wait {formatted}s")

    assert (
        DEFAULT_MIN_DYNAMIC_COOLDOWN_TTL_SECONDS <= ttl <= DEFAULT_GATEWAY_COOLDOWN_MAX_TTL_SECONDS
    )
    assert ttl == min(
        max(DEFAULT_MIN_DYNAMIC_COOLDOWN_TTL_SECONDS, parsed),
        DEFAULT_GATEWAY_COOLDOWN_MAX_TTL_SECONDS,
    )


@given(
    candidates=st.lists(st.sampled_from(_ALL_MODELS), min_size=1, max_size=6, unique=True),
    cooldown_mask=st.lists(st.booleans(), min_size=6, max_size=6),
    prompt_bytes=st.integers(min_value=0, max_value=100_000),
)
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
def test_filter_candidates_fail_open_and_order(
    candidates: list[str],
    cooldown_mask: list[bool],
    prompt_bytes: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Theorem 7 (N1): filter_candidates_for_dispatch never empties non-empty sized and preserves order."""
    with tempfile.TemporaryDirectory(dir=tmp_path) as case_dir:
        cd_file = Path(case_dir) / "cooldowns.json"
        monkeypatch.setenv("CCBA_PEER_COOLDOWN_FILE", str(cd_file))
        monkeypatch.setenv("CCBA_PEER_COOLDOWN_TTL", "1800")
        monkeypatch.delenv("CCBA_PEER_IGNORE_COOLDOWN", raising=False)

        base_ts = 1_700_000_000.0
        for idx, cand in enumerate(candidates):
            if cooldown_mask[idx]:
                record_quota_cooldown(cand, "429", now=base_ts)

        sized = _apply_local_size_guard(candidates, prompt_bytes=prompt_bytes, explicit_model=False)
        out = filter_candidates_for_dispatch(
            candidates,
            prompt_bytes=prompt_bytes,
            explicit_model=False,
            now=base_ts + 10.0,
        )

        assert len(sized) > 0
        assert len(out) > 0
        assert all(item in sized for item in out)
        indices = [sized.index(item) for item in out]
        assert indices == sorted(indices)


@given(
    candidates=st.lists(st.sampled_from(_ALL_MODELS), min_size=2, max_size=6, unique=True),
    parent_choice=st.sampled_from((*_ALL_MODELS, "unknown-model-v1")),  # ccba:allow-raw-model
)
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
def test_session_sticky_affinity_safety(
    candidates: list[str],
    parent_choice: str,
    tmp_path: Path,
) -> None:
    """Theorem 8 (N2): Sticky affinity preserves candidate set and never promotes local models to slot 0."""
    with tempfile.TemporaryDirectory(dir=tmp_path) as case_dir:
        session_root = Path(case_dir) / "sessions"
        cwd_dir = Path(case_dir) / "workspace"
        cwd_dir.mkdir(parents=True, exist_ok=True)
        _write_sticky_usage(session_root, cwd_dir, parent_choice)

        reordered, promoted = apply_session_sticky_affinity(
            candidates,
            _FIXED_SESSION_ID,
            explicit_model=False,
            session_root=session_root,
            cwd=cwd_dir,
        )

        assert len(reordered) == len(candidates)
        assert set(reordered) == set(candidates)
        if not is_local_model(candidates[0]):
            assert not is_local_model(reordered[0])
        if not is_non_reasoning_model(candidates[0]):
            assert not is_non_reasoning_model(reordered[0])
        if is_local_model(parent_choice) or is_non_reasoning_model(parent_choice):
            assert promoted is None
            assert reordered == candidates
        elif (
            parent_choice in candidates
            and parent_choice != candidates[0]
            and (not is_same_family_model(parent_choice) or is_same_family_model(candidates[0]))
        ):
            assert reordered[0] == parent_choice
            assert promoted == parent_choice


@given(
    request_id=_ID_TEXT_ST,
    prompt_sha=_ID_TEXT_ST,
    profile=st.one_of(st.none(), _ID_TEXT_ST),
    resume_id=st.one_of(st.none(), _ID_TEXT_ST),
    model=st.one_of(st.none(), st.sampled_from(_ALL_MODELS)),
    tier=st.one_of(st.none(), st.sampled_from(("tier1", "tier2", "tier3"))),
    no_tools=st.booleans(),
    worktree=st.booleans(),
    ws_digest=_ID_TEXT_ST,
)
@settings(suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
def test_dedup_key_determinism_and_sensitivity(
    request_id: str,
    prompt_sha: str,
    profile: str | None,
    resume_id: str | None,
    model: str | None,
    tier: str | None,
    no_tools: bool,
    worktree: bool,
    ws_digest: str,
    tmp_path: Path,
) -> None:
    """Theorem 9: build_dispatch_dedup_key is deterministic SHA-256 and sensitive to key identity fields."""
    target = tmp_path / "verdict.md"
    base = build_dispatch_dedup_key(
        target,
        request_id,
        prompt_sha,
        profile,
        resume_id,
        model,
        tier,
        no_tools,
        worktree,
        ws_digest,
    )
    repeat = build_dispatch_dedup_key(
        target,
        request_id,
        prompt_sha,
        profile,
        resume_id,
        model,
        tier,
        no_tools,
        worktree,
        ws_digest,
    )
    assert base == repeat
    assert len(base) == 64

    alt_profile = "code_review" if (profile or "") != "code_review" else "arch_audit"
    alt_model = (
        "grok-4.7" if (model or "") != "grok-4.7" else "copilot-gpt-4-1"
    )  # ccba:allow-raw-model
    alt_tier = "tier1" if (tier or "") != "tier1" else "tier2"
    variants = (
        (
            f"{request_id}_x",
            prompt_sha,
            profile,
            resume_id,
            model,
            tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            f"{prompt_sha}_x",
            profile,
            resume_id,
            model,
            tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            alt_profile,
            resume_id,
            model,
            tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            f"{resume_id or ''}_x",
            model,
            tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            resume_id,
            alt_model,
            tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            resume_id,
            model,
            alt_tier,
            no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            resume_id,
            model,
            tier,
            not no_tools,
            worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            resume_id,
            model,
            tier,
            no_tools,
            not worktree,
            ws_digest,
        ),
        (
            request_id,
            prompt_sha,
            profile,
            resume_id,
            model,
            tier,
            no_tools,
            worktree,
            f"{ws_digest}_x",
        ),
    )
    for variant in variants:
        assert base != build_dispatch_dedup_key(target, *variant)
