"""_peer_refusal_guard.py - Consecutive MODEL_REFUSAL strike guard and shared persistence helpers."""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock

DEFAULT_REFUSAL_WINDOW_SECONDS = 1800.0
DEFAULT_REFUSAL_THRESHOLD = 2
DEFAULT_REFUSAL_COOLDOWN_SECONDS = 900.0


def _env_float(name: str, default: float) -> float:
    """Read a non-negative float from an environment variable with safe fallback."""
    try:
        raw = os.getenv(name, "").strip()
        return max(0.0, float(raw)) if raw else default
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    """Read an integer from an environment variable with safe fallback."""
    try:
        raw = os.getenv(name, "").strip()
        return int(raw) if raw else default
    except ValueError:
        return default


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically via temp file + replace without swallowing I/O errors."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp_{os.getpid()}_{time.time_ns()}")
    try:
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def resolve_refusal_strikes_path() -> Path | None:
    """Resolve user-level refusal strike store, isolated under pytest unless overridden."""
    if override := os.getenv("CCBA_PEER_REFUSAL_FILE", "").strip():
        return Path(override)
    if cd_override := os.getenv("CCBA_PEER_COOLDOWN_FILE", "").strip():
        return Path(cd_override).parent / ".ccba_refusal_strikes.json"
    return (
        None
        if os.getenv("PYTEST_CURRENT_TEST")
        else (Path.home() / ".grok" / ".ccba_refusal_strikes.json")
    )


def _load_pruned_strikes(path: Path, now_ts: float, window_sec: float) -> dict[str, list[float]]:
    """Load refusal strike timestamps across all models, pruning stale or malformed keys."""
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    pruned: dict[str, list[float]] = {}
    for key, val in raw.items():
        if not isinstance(key, str) or not key or not isinstance(val, list):
            continue
        valid = [
            float(ts)
            for ts in val
            if isinstance(ts, (int, float))
            and not isinstance(ts, bool)
            and 0.0 <= (now_ts - float(ts)) <= window_sec
        ]
        if valid:
            pruned[key] = valid
    return pruned


def record_model_refusal(
    model: str,
    *,
    cooldown_fn: Callable[..., bool],
    reason: str = "",
    now: float | None = None,
) -> tuple[int, bool]:
    """Record a MODEL_REFUSAL strike and trigger short cooldown after consecutive hits."""
    window_sec = _env_float("CCBA_PEER_REFUSAL_WINDOW", DEFAULT_REFUSAL_WINDOW_SECONDS)
    threshold = _env_int("CCBA_PEER_REFUSAL_THRESHOLD", DEFAULT_REFUSAL_THRESHOLD)
    cooldown_ttl = _env_float("CCBA_PEER_REFUSAL_COOLDOWN", DEFAULT_REFUSAL_COOLDOWN_SECONDS)
    path = resolve_refusal_strikes_path()
    if path is None or not model or window_sec <= 0 or threshold <= 0 or cooldown_ttl <= 0:
        return 0, False
    now_ts = time.time() if now is None else float(now)
    lock_path = path.with_name(f"{path.name}.lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileMutexLock(lock_path, timeout=5.0):
            strikes = _load_pruned_strikes(path, now_ts, window_sec)
            strikes.setdefault(model, []).append(now_ts)
            count = len(strikes[model])
            atomic_write_json(path, strikes)
        if count >= threshold and cooldown_fn(model, reason, now=now_ts, ttl_override=cooldown_ttl):
            with FileMutexLock(lock_path, timeout=5.0):
                strikes = _load_pruned_strikes(path, now_ts, window_sec)
                strikes.pop(model, None)
                atomic_write_json(path, strikes)
            sys.stderr.write(
                f"[PEER-REFUSAL-COOLDOWN] {model} hit {count} consecutive MODEL_REFUSAL(s) "
                f"within {int(window_sec)}s; cooling down for {int(cooldown_ttl)}s.\n"
            )
            sys.stderr.flush()
            return count, True
        return count, False
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"[WARN] Refusal guard failed open for {model}: {exc}\n")
        sys.stderr.flush()
        return 0, False


def clear_model_refusals(model: str) -> None:
    """Clear stored MODEL_REFUSAL strikes after a candidate succeeds."""
    path = resolve_refusal_strikes_path()
    if path is None or not model or not path.is_file():
        return
    try:
        with FileMutexLock(path.with_name(f"{path.name}.lock"), timeout=5.0):
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and model in raw:
                raw.pop(model, None)
                atomic_write_json(path, raw)
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"[WARN] Refusal guard clear failed open for {model}: {exc}\n")
        sys.stderr.flush()
