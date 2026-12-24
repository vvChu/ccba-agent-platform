"""Bombadil-style 3-layer PBT vertical slice for FileMutexLock (Ticket 1: Red proof)."""

from __future__ import annotations

import json
import os
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

from ccba_harness import FailureTraceBundle, FileMutexLock, TraceRegressionHarness, _mutex
from ccba_harness._trace_regression_models import DeterministicCheckSpec
from ccba_harness.evals.models import EvalItem

pytestmark = pytest.mark.fast
_ALIVE_PID, _DEAD_PID = 424242, 999999
_TARGETS = ("swallowed_timeout_error", "premature_reentrant_unlock", "unheld_release_clobber")
_Act = dict[str, Any]
_Actions = list[_Act]
_LockCls = type[FileMutexLock] | type["_CleanMutexStub"]


class _CleanMutexStub:
    """Reference-counted lock stub used as positive control for offline replay."""

    _counts: dict[Path, int] = {}

    def __init__(self, lock_path: Path, timeout: float = 0.05) -> None:
        """Initialize stub with FileMutexLock-compatible parameters."""
        self.lock_path, self.timeout, self.is_locked = Path(lock_path), timeout, False

    def acquire(self) -> _CleanMutexStub:
        """Acquire with ref-counted reentrancy and clean TimeoutError on alive locks."""
        key = self.lock_path.resolve()
        if key in self._counts:
            self._counts[key], self.is_locked = self._counts[key] + 1, True
            return self
        start = time.time()
        while self.lock_path.exists():
            m = json.loads(self.lock_path.read_text("utf-8") or "{}")
            if not _mutex._is_process_alive(m.get("pid")) or time.time() - m["timestamp"] >= 300.0:
                break
            if time.time() - start >= self.timeout:
                raise TimeoutError(f"Timeout waiting to acquire file lock on {self.lock_path}")
            time.sleep(0.05)
        self.lock_path.write_text(json.dumps({"pid": os.getpid(), "timestamp": time.time()}))
        self._counts[key], self.is_locked = 1, True
        return self

    def release(self) -> None:
        """Release only when held; unlink lock file only when refcount reaches zero."""
        if not self.is_locked:
            return
        key, self.is_locked = self.lock_path.resolve(), False
        self._counts[key] = rem = self._counts.get(key, 1) - 1
        if rem <= 0:
            self._counts.pop(key, None)
            self.lock_path.unlink(missing_ok=True)


def _generate_actions(seed: int, length: int = 12) -> _Actions:
    """Generate a deterministic JSON-serializable sequence of mutex lifecycle actions."""
    rng = random.Random(seed)
    ops = ("acquire", "release", "write_alive_metadata", "write_dead_metadata", "advance_clock")
    return [
        {"op": op, "slot": rng.randrange(3)}
        if (op := rng.choice(ops)) in ("acquire", "release")
        else {"op": op, "delta_seconds": rng.choice((5.0, 400.0))}
        if op == "advance_clock"
        else {"op": op}
        for _ in range(length)
    ]


def _step(a: _Act, locks: list[Any], held: set[int], clk: list[float], cls: _LockCls) -> str | None:
    """Execute one action and check INV-1..3 via observable lock behavior."""
    op, lock_path = str(a["op"]), locks[0].lock_path
    if op == "advance_clock":
        clk[0] += float(a["delta_seconds"])
    elif op in ("write_alive_metadata", "write_dead_metadata"):
        pid, dt = (_ALIVE_PID, 0.0) if op == "write_alive_metadata" else (_DEAD_PID, 10.0)
        lock_path.write_text(json.dumps({"pid": pid, "timestamp": clk[0] - dt}), "utf-8")
    elif op == "acquire" and (slot := int(a["slot"])) not in held:
        try:
            locks[slot].acquire()
            held.add(slot)
        except TimeoutError as exc:
            if exc.__cause__ is not None or "Timeout waiting to acquire" not in str(exc):
                return "swallowed_timeout_error"
    elif op == "release":
        slot, existed, was_held = int(a["slot"]), lock_path.exists(), int(a["slot"]) in held
        locks[slot].release()
        if was_held:
            held.remove(slot)
            return "premature_reentrant_unlock" if held and not lock_path.exists() else None
        if held:
            try:
                cls(lock_path, timeout=0.0).acquire().release()
            except TimeoutError:
                return "unheld_release_clobber"
        elif not existed and lock_path.exists():
            return "unheld_release_clobber"
    return None


def _run_actions(actions: _Actions, lock_path: Path, cls: _LockCls = FileMutexLock) -> str | None:
    """Run an action sequence in-process with fake clock, no-op sleep, and fake PID probe."""
    resolved, clock, held = lock_path.resolve(), [1_000_000.0], set[int]()
    locks = [cls(lock_path, timeout=0.05) for _ in range(3)]
    with (
        patch.object(time, "time", lambda: clock[0]),
        patch.object(time, "sleep", lambda dt: clock.__setitem__(0, clock[0] + max(dt, 0.05))),
        patch.object(_mutex, "_is_process_alive", lambda pid: pid in (_ALIVE_PID, os.getpid())),
    ):
        try:
            return next((c for a in actions if (c := _step(a, locks, held, clock, cls))), None)
        finally:
            for slot in sorted(held):
                locks[slot].release()
            for table in (_mutex._active_locks, _mutex._thread_locks, _CleanMutexStub._counts):
                table.pop(resolved, None)
            lock_path.unlink(missing_ok=True)


def _shrink_actions(seq: _Actions, code: str, ev: Callable[[_Actions], str | None]) -> _Actions:
    """Minimize a failing action sequence via greedy delta-shrinking."""
    minimal, step = list(seq), max(1, len(seq) // 2)
    while step >= 1 and len(minimal) > 1:
        idx, reduced = 0, False
        while idx < len(minimal):
            if (cand := minimal[:idx] + minimal[idx + step :]) and ev(cand) == code:
                minimal, reduced = cand, True
            else:
                idx += step
        step = step if reduced else step // 2
    return minimal


def _to_failure_bundle(seed: int, seq: _Actions, code: str, tag: str) -> FailureTraceBundle:
    """Adapt a shrunk mutex violation into an unmodified FailureTraceBundle (< 25 LOC)."""
    return FailureTraceBundle(
        bundle_id=f"pbt-mutex-{code}-{tag}",
        trace_id=f"seed-{seed}-{code}-{tag}",
        source_repo="vvChu/ccba-agent-platform",
        config_snapshot={"seed": seed, "outcome": "invariant_violation"},
        input_payload={"seed": seed, "actions": seq},
        span_tree=[{"action": "mutex_oracle", "status": "invariant_violation", "error": code}],
        failure_class="code_defect",
        maskara_verified=True,
        target_paths=["packages/ccba-harness/src/ccba_harness/_mutex.py"],
        retrieval_hits=1,
        citation_nodes=[f"mutex:{code}"],
    )


def test_bombadil_pbt_discovers_shrinks_and_locks_red_regressions(tmp_path: Path) -> None:
    """Verify fuzz -> shrink (<=3 steps) -> lock -> Red replay & clean-stub Green control."""
    run_id, found = [0], dict[str, tuple[int, _Actions]]()

    def _eval(seq: _Actions, cls: _LockCls) -> str | None:
        run_id[0] += 1
        return _run_actions(seq, tmp_path / f"r{run_id[0]}.lock", cls)

    def _run_item(item: EvalItem, cls: _LockCls) -> str:
        assert isinstance(item.input_prompt, dict)
        return _eval(item.input_prompt["actions"], cls) or "OK"

    for seed in range(1, 200):
        seq = _generate_actions(seed)
        if (code := _eval(seq, FileMutexLock)) in _TARGETS and code not in found:
            found[code] = (seed, _shrink_actions(seq, code, lambda s: _eval(s, FileMutexLock)))
            if len(found) == len(_TARGETS):
                break
    assert set(found) == set(_TARGETS)
    harness, store = TraceRegressionHarness(), tmp_path / "locked_mutex_cases.jsonl"
    checks = [DeterministicCheckSpec(kind="exact_match", name="mutex_ok", case_sensitive=True)]
    for code in _TARGETS:
        seed, minimal = found[code]
        assert len(minimal) <= 3, f"{code} did not shrink <=3: {minimal}"
        (case, st), (dup, dup_st) = [
            harness.lock_regression_case(
                _to_failure_bundle(seed, minimal, code, tag),
                checks=checks,
                locked_by_commit="ticket-1-red",
                golden_answer="OK",
                store_path=store,
            )
            for tag in ("a", "b")
        ]
        assert st == "locked" and case is not None and dup_st == "duplicate_skipped" and dup == case
        assert not harness.replay_offline(case, lambda it: _run_item(it, FileMutexLock)).passed
        ok = harness.replay_offline(case, lambda it: _run_item(it, _CleanMutexStub))
        assert ok.passed and ok.composite_score == 100.0
    assert all(_eval(_generate_actions(s), _CleanMutexStub) is None for s in range(1, 31))
