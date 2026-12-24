"""Bombadil-style 3-layer PBT vertical slice for FileMutexLock (Ticket 2: Green verification)."""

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
_LockCls = type[FileMutexLock] | type["_BuggyStub"]


class _BuggyStub:
    """Negative control reproducing the 3 pre-fix FileMutexLock defects."""

    _state: dict[Path, int] = {}

    def __init__(self, path: Path, timeout: float = 0.05) -> None:
        """Initialize stub with FileMutexLock-compatible parameters."""
        self.lock_path, self.is_locked, self._re = Path(path), False, False

    def acquire(self) -> _BuggyStub:
        """Simulate legacy reentrancy, thread lock, and swallowed TimeoutError cause."""
        k = self.lock_path.resolve()
        if self._state.get(k, 0) > 0:
            self._state[k], self.is_locked, self._re = self._state[k] + 1, True, True
            return self
        if k in self._state:
            raise TimeoutError(f"Timeout waiting to acquire {self.lock_path}")
        if self.lock_path.exists() and (m := json.loads(self.lock_path.read_text("utf-8") or "{}")):
            if _mutex._is_process_alive(m.get("pid")) and time.time() - m["timestamp"] < 300.0:
                raise TimeoutError("Failed to acquire") from AssertionError()
        self.lock_path.write_text(json.dumps({"pid": os.getpid(), "timestamp": time.time()}))
        self._state[k], self.is_locked, self._re = 1, True, False
        return self

    def release(self) -> None:
        """Simulate legacy unguarded release and premature outer unlink."""
        k = self.lock_path.resolve()
        if self._re and self._state.get(k, 0) > 0:
            self._state[k], self.is_locked, self._re = self._state[k] - 1, False, False
        elif self.is_locked:
            self._state.pop(k, None)
            self.lock_path.unlink(missing_ok=True)
            self.is_locked = False
        elif k in self._state:
            self._state[k] = 0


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
            return "premature_reentrant_unlock" if bool(held) != lock_path.exists() else None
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
            for table in (_mutex._active_locks, _mutex._thread_locks, _BuggyStub._state):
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
        input_payload={"seed": seed, "actions": seq},
        span_tree=[{"action": "mutex_oracle", "status": "invariant_violation", "error": code}],
        failure_class="code_defect",
        maskara_verified=True,
        target_paths=["packages/ccba-harness/src/ccba_harness/_mutex.py"],
    )


def test_bombadil_pbt_green_regressions_and_multiseed_fuzz(tmp_path: Path) -> None:
    """Verify 3 locked regressions pass Green, >=50 fuzz seeds pass, and INV-1..3 direct checks."""
    run_id, found = [0], dict[str, tuple[int, _Actions]]()

    def _eval(seq: _Actions, cls: _LockCls) -> str | None:
        run_id[0] += 1
        return _run_actions(seq, tmp_path / f"r{run_id[0]}.lock", cls)

    def _run_item(item: EvalItem, cls: _LockCls) -> str:
        assert isinstance(item.input_prompt, dict)
        return _eval(item.input_prompt["actions"], cls) or "OK"

    for seed in range(1, 200):
        seq = _generate_actions(seed)
        if (code := _eval(seq, _BuggyStub)) in _TARGETS and code not in found:
            found[code] = (seed, _shrink_actions(seq, code, lambda s: _eval(s, _BuggyStub)))
            if len(found) == len(_TARGETS):
                break
    assert set(found) == set(_TARGETS)
    harness, store = TraceRegressionHarness(), tmp_path / "locked_mutex_cases.jsonl"
    checks = [DeterministicCheckSpec(kind="exact_match", name="mutex_ok", case_sensitive=True)]
    for code, (seed, minimal) in found.items():
        assert len(minimal) <= 3, f"{code} did not shrink <=3: {minimal}"
        (case, st), (dup, dup_st) = [
            harness.lock_regression_case(
                _to_failure_bundle(seed, minimal, code, tag),
                checks=checks,
                locked_by_commit="ticket-2-green",
                golden_answer="OK",
                store_path=store,
            )
            for tag in ("a", "b")
        ]
        assert st == "locked" and case is not None and dup_st == "duplicate_skipped" and dup == case
        assert not harness.replay_offline(case, lambda it: _run_item(it, _BuggyStub)).passed
        ok = harness.replay_offline(case, lambda it: _run_item(it, FileMutexLock))
        assert ok.passed and ok.composite_score == 100.0
    assert all(_eval(_generate_actions(s), FileMutexLock) is None for s in range(1, 61))
    (tmp_path / "alive.lock").write_text(json.dumps({"pid": os.getpid(), "timestamp": time.time()}))
    with pytest.raises(TimeoutError, match="Timeout waiting to acquire") as err:
        FileMutexLock(tmp_path / "alive.lock", timeout=0.01, retry_interval=0.002).acquire()
    assert err.value.__cause__ is None
    d = [{"op": "acquire" if i < 2 else "release", "slot": int(s)} for i, s in enumerate("012001")]
    assert _eval(d, FileMutexLock) is None
