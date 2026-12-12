"""_peer_refusal_guard.py - Consecutive MODEL_REFUSAL strike guard and shared persistence helpers."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock

DEFAULT_REFUSAL_WINDOW_SECONDS = 1800.0
DEFAULT_REFUSAL_THRESHOLD = 1
DEFAULT_REFUSAL_COOLDOWN_SECONDS = 1800.0
DEFAULT_FORK_BLOAT_WARN_TOKENS = 100_000
DEFAULT_FUTURE_TIMESTAMP_WARN_SECONDS = 60.0
_SIGNOFF_TRIAGE_TAGS: tuple[str, ...] = ("ADOPT_AS_IS", "ADOPT_ADAPTED", "REBUT_WITH_EVIDENCE")
_LINE_ANCHOR_RE = re.compile(r"[\w./-]+\.\w+:\d+|#L\d+")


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


def atomic_write_bytes(target: Path, data: bytes, max_retries: int = 3) -> None:
    """Writes binary data to target file atomically using a temporary file with retry (ADR-0065)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_file = target.with_suffix(f"{target.suffix}.tmp_{os.getpid()}_{time.time_ns()}")
    mode = None
    if target.exists():
        try:
            mode = target.stat().st_mode
        except OSError:
            pass
    try:
        temp_file.write_bytes(data)
        if mode is not None:
            try:
                os.chmod(temp_file, mode)
            except OSError:
                pass
        for attempt in range(max_retries):
            try:
                temp_file.replace(target)
                break
            except (PermissionError, OSError):
                if attempt == max_retries - 1:
                    raise
                time.sleep(0.05 * (attempt + 1))
    except Exception:
        if temp_file.exists():
            temp_file.unlink(missing_ok=True)
        raise


def atomic_write_text(target: Path, content: str, max_retries: int = 3) -> None:
    """Writes UTF-8 text content to target file atomically via atomic_write_bytes (ADR-0063)."""
    atomic_write_bytes(target, content.encode("utf-8"), max_retries=max_retries)


def safe_read_and_hash(path: Path, max_retries: int = 3) -> tuple[str | None, str | None]:
    """Safely reads file content and computes SHA-256 with retry against partial writes."""
    for attempt in range(max_retries):
        try:
            content = path.read_text(encoding="utf-8")
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            return content, digest
        except (OSError, UnicodeDecodeError):
            if attempt < max_retries - 1:
                time.sleep(0.05)
    return None, None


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


def refusal_scope_key(model: str, profile: str | None = None) -> str:
    """Build profile-scoped refusal key `<model>::<canonical_profile>` or global `<model>`."""
    m = str(model or "").strip()
    if not m:
        return ""
    raw_p = str(profile or "").strip().lower()
    if not raw_p:
        return m
    from ._peer_frontmatter import _PROFILE_ALIASES  # noqa: PLC0415

    canon_p = _PROFILE_ALIASES.get(raw_p, raw_p)
    return f"{m}::{canon_p}"


def resolve_candidate_cooldown(
    cooldowns: dict[str, dict[str, Any]],
    candidate: str,
    profile: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Return `(record, matched_key)` picking max `expires_at` across global and profile keys."""
    scope_key = refusal_scope_key(candidate, profile)
    keys = [candidate] if not scope_key or scope_key == candidate else [candidate, scope_key]
    matches = [(k, cooldowns[k]) for k in keys if k in cooldowns and isinstance(cooldowns[k], dict)]
    if not matches:
        return None, None
    best_key, best_rec = max(matches, key=lambda item: float(item[1].get("expires_at", 0.0) or 0.0))
    return best_rec, best_key


def warn_future_envelope_timestamp(
    prompt_path: Path,
    envelope: Any,
    *,
    now: float | None = None,
    threshold_seconds: float = DEFAULT_FUTURE_TIMESTAMP_WARN_SECONDS,
) -> bool:
    """Emit non-blocking stderr warning when prompt envelope timestamp exceeds system clock."""
    raw_ts = str(getattr(envelope, "timestamp", None) or "").strip()
    if not raw_ts:
        return False
    norm = f"{raw_ts[:-1]}+00:00" if raw_ts[-1:] in ("Z", "z") else raw_ts
    try:
        dt = datetime.datetime.fromisoformat(norm)
    except ValueError:
        return False
    if dt.tzinfo is None or dt.utcoffset() is None:
        return False
    now_ts = time.time() if now is None else float(now)
    ahead = dt.timestamp() - now_ts
    if ahead > threshold_seconds:
        sys.stderr.write(
            f"[WARN-PROMPT-FUTURE-TIMESTAMP] Prompt '{prompt_path.name}' timestamp "
            f"'{raw_ts}' is {int(ahead)}s ahead of system clock; use real current time.\n"
        )
        sys.stderr.flush()
        return True
    return False


def record_model_refusal(
    model: str,
    *,
    cooldown_fn: Callable[..., bool],
    reason: str = "",
    now: float | None = None,
    profile: str | None = None,
) -> tuple[int, bool]:
    """Record a MODEL_REFUSAL strike globally per model and trigger cross-profile cooldown."""
    del profile  # New refusal strikes/cooldowns are scoped globally by <model>.
    window_sec = _env_float("CCBA_PEER_REFUSAL_WINDOW", DEFAULT_REFUSAL_WINDOW_SECONDS)
    threshold = _env_int("CCBA_PEER_REFUSAL_THRESHOLD", DEFAULT_REFUSAL_THRESHOLD)
    cooldown_ttl = _env_float("CCBA_PEER_REFUSAL_COOLDOWN", DEFAULT_REFUSAL_COOLDOWN_SECONDS)
    path = resolve_refusal_strikes_path()
    scope_key = str(model or "").strip()
    if path is None or not scope_key or window_sec <= 0 or threshold <= 0 or cooldown_ttl <= 0:
        return 0, False
    now_ts = time.time() if now is None else float(now)
    lock_path = path.with_name(f"{path.name}.lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileMutexLock(lock_path, timeout=5.0):
            strikes = _load_pruned_strikes(path, now_ts, window_sec)
            strikes.setdefault(scope_key, []).append(now_ts)
            count = len(strikes[scope_key])
            atomic_write_json(path, strikes)
        if count >= threshold and cooldown_fn(
            scope_key, reason, now=now_ts, ttl_override=cooldown_ttl
        ):
            with FileMutexLock(lock_path, timeout=5.0):
                strikes = _load_pruned_strikes(path, now_ts, window_sec)
                strikes.pop(scope_key, None)
                atomic_write_json(path, strikes)
            sys.stderr.write(
                f"[PEER-REFUSAL-COOLDOWN] {scope_key} hit {count} consecutive MODEL_REFUSAL(s) "
                f"within {int(window_sec)}s; cooling down for {int(cooldown_ttl)}s.\n"
            )
            sys.stderr.flush()
            return count, True
        return count, False
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"[WARN] Refusal guard failed open for {scope_key}: {exc}\n")
        sys.stderr.flush()
        return 0, False


def clear_model_refusals(model: str, *, profile: str | None = None) -> None:
    """Clear global and legacy profile-scoped MODEL_REFUSAL strikes after success."""
    path = resolve_refusal_strikes_path()
    global_key = str(model or "").strip()
    scoped_key = refusal_scope_key(model, profile)
    keys = [k for k in dict.fromkeys((global_key, scoped_key)) if k]
    if path is None or not keys or not path.is_file():
        return
    try:
        with FileMutexLock(path.with_name(f"{path.name}.lock"), timeout=5.0):
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and any(k in raw for k in keys):
                for k in keys:
                    raw.pop(k, None)
                atomic_write_json(path, raw)
    except (OSError, ValueError, TypeError) as exc:
        sys.stderr.write(f"[WARN] Refusal guard clear failed open for {keys[0]}: {exc}\n")
        sys.stderr.flush()


def warn_fork_chain_bloat(
    prompt_path: Path,
    resume_session_id: str | None,
    estimated_tokens: int | None,
    *,
    threshold: int | None = None,
) -> bool:
    """Emit non-blocking stderr warning when a resumed parent session exceeds token threshold."""
    if not resume_session_id or estimated_tokens is None:
        return False
    eff_threshold = (
        _env_int("CCBA_PEER_FORK_BLOAT_WARN_TOKENS", DEFAULT_FORK_BLOAT_WARN_TOKENS)
        if threshold is None
        else int(threshold)
    )
    if eff_threshold <= 0 or estimated_tokens <= eff_threshold:
        return False
    sys.stderr.write(
        f"[WARN-FORK-CHAIN-BLOAT] Prompt '{prompt_path.name}' resumes session "
        f"{str(resume_session_id)[:8]} with ~{estimated_tokens} context tokens "
        f"(> {eff_threshold}); consider a fresh code_review/audit_plan session if KV-cache expired.\n"
    )
    sys.stderr.flush()
    return True


def _check_signoff_triage_tags(
    prompt_path: Path,
    content: str,
    effective_profile: str | None,
    eff_resume: str | None,
) -> bool:
    """Advisory non-blocking keyword check for 3-way triage tags on resumed signoff_diff prompts."""
    if effective_profile != "signoff_diff" or not eff_resume:
        return False
    from ._peer_models import extract_frontmatter

    _, body = extract_frontmatter(content)
    if any(tag in body for tag in _SIGNOFF_TRIAGE_TAGS):
        if not _LINE_ANCHOR_RE.search(body):
            sys.stderr.write(
                f"[WARN-SIGNOFF-MISSING-LINE-ANCHOR] Prompt '{prompt_path.name}' (signoff_diff) "
                "has triage tags without file:line anchors (e.g. module.py:42 or #L42); "
                "verify call-sites on codebase.\n"
            )
            sys.stderr.flush()
        return False
    sys.stderr.write(
        f"[WARN-SIGNOFF-MISSING-TRIAGE] Prompt '{prompt_path.name}' (signoff_diff) lacks "
        "3-way triage tags ([ADOPT_AS_IS] / [ADOPT_ADAPTED] / [REBUT_WITH_EVIDENCE]); "
        "verify call-sites on code before sending.\n"
    )
    sys.stderr.flush()
    return True


def format_dry_run_diag_lines(
    dropped: list[str],
    active_cd: list[tuple[str, dict[str, Any], str]],
    sized_count: int,
    sticky_model: str | None,
    effective: list[str],
    eff_resume: str | None,
    profile: str | None,
) -> list[str]:
    """Build formatted `[DRY-RUN]` diagnostic lines for size-guard, cooldowns, and sticky."""
    if not dropped and not active_cd and not sticky_model:
        return []
    lines: list[str] = []
    if dropped:
        lines.append(f"[DRY-RUN] Size-Guard Dropped: {', '.join(dropped)}")
    if active_cd:
        now = time.time()
        cd_parts = []
        for m, rec, mkey in active_cd:
            rem = max(0, int(float(rec.get("expires_at", 0.0)) - now))
            canon_tag = mkey.split("::", 1)[1] if "::" in mkey else (profile or "")
            tag = f" [{canon_tag}]" if (canon_tag and mkey != m) else ""
            cd_parts.append(f"{m}{tag} ({rem}s)")
        suffix = " [FAIL-OPEN]" if len(active_cd) == sized_count else ""
        lines.append(f"[DRY-RUN] Active Cooldowns: {', '.join(cd_parts)}{suffix}")
    if sticky_model:
        lines.append(f"[DRY-RUN] Session-Sticky: {sticky_model} (resumed {(eff_resume or '')[:8]})")
    lines.append(f"[DRY-RUN] Effective Chain: {' -> '.join(effective)}")
    return lines
