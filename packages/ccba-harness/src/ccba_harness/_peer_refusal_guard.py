"""_peer_refusal_guard.py - Consecutive MODEL_REFUSAL strike guard and shared persistence helpers."""

from __future__ import annotations

import contextlib
import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from ._mutex import FileMutexLock
from ._peer_failover_signals import DEFAULT_STDERR_SNIPPET_MAX_CHARS

DEFAULT_REFUSAL_WINDOW_SECONDS = 1800.0
DEFAULT_REFUSAL_THRESHOLD = 1
DEFAULT_REFUSAL_COOLDOWN_SECONDS = 1800.0
DEFAULT_FORK_BLOAT_WARN_TOKENS = 100_000
DEFAULT_FUTURE_TIMESTAMP_WARN_SECONDS = 60.0
DEFAULT_LOCAL_PROMPT_MAX_BYTES = 40_960
DEFAULT_LOCAL_RESUME_MAX_TOKENS = 64_000
DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES = 384_000  # 384 KB target_files budget for 128K local window
_LOCAL_MODEL_PREFIXES: tuple[str, ...] = tuple(  # ccba:allow-raw-model
    "qwen-local local- rag-core rag-light qwen-3. qwen3. tier-local".split()
)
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


def is_local_model(model: str) -> bool:
    """Return True when the model slug targets a local DGX GPU model."""
    return str(model or "").strip().lower().startswith(_LOCAL_MODEL_PREFIXES)


_EXCLUDED_ARTIFACT_EXACT_NAMES: frozenset[str] = frozenset(
    {"uv.lock", "package-lock.json", "pnpm-lock.yaml"}
)
_EXCLUDED_ARTIFACT_SUFFIXES: tuple[str, ...] = (".lock", ".min.js", ".min.css", ".map")
_EXCLUDED_TARGET_BUDGET_EXACT_PATHS: frozenset[str] = frozenset(
    {
        ".md/knowledge/log.md",
        ".md/knowledge/index.md",
        ".md/knowledge/reports/walkthrough.md",
    }
)


def _normalize_peer_rel_path(rel: str) -> str:
    norm = str(rel or "").strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/").lower()


def is_excluded_peer_artifact_path(rel: str) -> bool:
    """Return True for peer-exchange artifacts, lockfiles, docs/index.html, and minified assets."""
    norm_low = _normalize_peer_rel_path(rel)
    if (
        norm_low == ".md/peer_exchange"
        or norm_low.startswith(".md/peer_exchange/")
        or norm_low == "docs/index.html"
    ):
        return True
    name = PurePosixPath(norm_low).name
    return name in _EXCLUDED_ARTIFACT_EXACT_NAMES or name.endswith(_EXCLUDED_ARTIFACT_SUFFIXES)


def is_excluded_target_budget_path(rel: str) -> bool:
    """Return True for excluded peer artifacts plus append-only LLM-Wiki logs/catalogs."""
    norm_low = _normalize_peer_rel_path(rel)
    if is_excluded_peer_artifact_path(norm_low):
        return True
    return (
        norm_low in _EXCLUDED_TARGET_BUDGET_EXACT_PATHS
        or norm_low == ".md/knowledge/archive"
        or norm_low.startswith(".md/knowledge/archive/")
    )


def compute_target_files_bytes(
    target_files: Sequence[str] | None, workspace_root: Path | None
) -> int:
    """Sum byte sizes of existing non-excluded target_files strictly inside workspace_root."""
    if workspace_root is None or not target_files:
        return 0
    try:
        root_res = workspace_root.resolve()
    except OSError:
        return 0
    total = 0
    for rel in target_files:
        raw = str(rel or "").strip()
        if not raw:
            continue
        try:
            cand = (root_res / raw).resolve()
            rel_posix = cand.relative_to(root_res).as_posix()
            if is_excluded_target_budget_path(rel_posix):
                continue
            if cand.is_file():
                total += cand.stat().st_size
        except (ValueError, OSError):
            continue
    return total


def _exceeds_local_safety_limits(
    *,
    prompt_bytes: int | None,
    resume_session_id: str | None,
    session_root: Path | None,
    cwd: Path | None,
    target_files: Sequence[str] | None,
    profile: str | None = None,
) -> tuple[bool, bool, int, int]:
    """Evaluate prompt, resume-context, and target_files byte predicates for local guard."""
    max_bytes = int(
        _env_float("CCBA_PEER_LOCAL_PROMPT_MAX_BYTES", float(DEFAULT_LOCAL_PROMPT_MAX_BYTES))
    )
    over_prompt = prompt_bytes is not None and prompt_bytes > max_bytes
    over_resume = False
    if not over_prompt and resume_session_id:
        max_resume_tokens = int(
            _env_float("CCBA_PEER_LOCAL_RESUME_MAX_TOKENS", float(DEFAULT_LOCAL_RESUME_MAX_TOKENS))
        )
        if max_resume_tokens > 0:
            from ._peer_failover import estimate_parent_session_context_tokens  # noqa: PLC0415

            est = estimate_parent_session_context_tokens(
                resume_session_id,
                session_root=session_root,
                cwd=cwd,
                for_local_cross_model=True,
            )
            over_resume = est is not None and est > max_resume_tokens
    max_target_bytes = int(
        _env_float(
            "CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES", float(DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES)
        )
    )
    is_signoff = str(profile or "").strip().lower() == "signoff_diff"
    target_bytes = (
        compute_target_files_bytes(target_files, cwd)
        if (not is_signoff and max_target_bytes > 0 and target_files and cwd is not None)
        else 0
    )
    over_targets = not is_signoff and max_target_bytes > 0 and target_bytes > max_target_bytes
    return (over_prompt or over_resume), over_targets, target_bytes, max_target_bytes


def _apply_local_size_guard(
    candidates: list[str],
    *,
    prompt_bytes: int | None,
    explicit_model: bool,
    resume_session_id: str | None = None,
    session_root: Path | None = None,
    cwd: Path | None = None,
    target_files: Sequence[str] | None = None,
    emit_log: bool = False,
    profile: str | None = None,
) -> list[str]:
    """Drop local models when prompt, target_files, or parent context exceed local safety limits."""
    if not candidates or explicit_model:
        return list(candidates)
    over_base, over_targets, target_bytes, max_target_bytes = _exceeds_local_safety_limits(
        prompt_bytes=prompt_bytes,
        resume_session_id=resume_session_id,
        session_root=session_root,
        cwd=cwd,
        target_files=target_files,
        profile=profile,
    )
    if over_base or over_targets:
        filtered = [c for c in candidates if not is_local_model(c)]
        if filtered:
            if emit_log and over_targets and not over_base and len(filtered) < len(candidates):
                sys.stderr.write(
                    f"[PEER-LOCAL-GUARD] Skipping local models: target_files {target_bytes} B > {max_target_bytes} B.\n"
                )
                sys.stderr.flush()
            return filtered
    return list(candidates)


def _emit_cooldown_logs(
    sized: list[str], *, explicit_model: bool, now: float | None = None, profile: str | None = None
) -> None:
    """Emit [PEER-COOLDOWN] diagnostics to stderr for active cooldown skips or fail-open."""
    from ._peer_failover import is_cooldown_ignored, load_active_cooldowns  # noqa: PLC0415

    if not sized or explicit_model or is_cooldown_ignored():
        return
    now_ts = time.time() if now is None else float(now)
    cooldowns = load_active_cooldowns(now=now_ts)
    active = [
        (c, rec)
        for c in sized
        if (rec := resolve_candidate_cooldown(cooldowns, c, profile)[0]) is not None
    ]
    if not active:
        return
    if len(active) == len(sized):
        sys.stderr.write(
            f"[PEER-COOLDOWN] All candidates in cooldown ({', '.join(sized)}); failing open.\n"
        )
        sys.stderr.flush()
        return
    for cand, rec in active:
        rem = max(0, int(float(rec.get("expires_at", 0.0) or 0.0) - now_ts))
        why = (" ".join(str(rec.get("reason") or "").split()) or "quota")[
            :DEFAULT_STDERR_SNIPPET_MAX_CHARS
        ]
        sys.stderr.write(f"[PEER-COOLDOWN] Skipping {cand} ({rem}s remaining, reason: {why})\n")
    sys.stderr.flush()


def check_parent_verdict_overwrite(
    target_out: Path,
    *,
    request_id: str,
    resume_session_id: str | None,
) -> bool:
    """Fail-fast guard preventing overwrite of an ancestor or different-request verdict file."""
    if not target_out.is_file():
        return True
    try:
        text = target_out.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    from ._peer_frontmatter import parse_verdict_from_md  # noqa: PLC0415

    verdict = parse_verdict_from_md(text)
    if verdict is None:
        return True
    existing_sid = str(getattr(verdict.telemetry, "session_id", "") or "").strip()
    eff_resume = str(resume_session_id or "").strip()
    has_real_resume = bool(eff_resume and eff_resume.lower() != "new")
    has_real_existing_sid = bool(existing_sid and existing_sid.lower() != "none")
    parent_hit = has_real_resume and existing_sid == eff_resume
    diff_real_sid = has_real_existing_sid and verdict.request_id != request_id
    if not parent_hit and not diff_real_sid:
        return True
    sys.stderr.write(
        f"[PREFLIGHT-OVERWRITE-PARENT] Refusing to overwrite existing verdict '{target_out.name}' "
        f"(existing request_id='{verdict.request_id}', session_id='{existing_sid or 'none'}'; "
        f"new request_id='{request_id}', resume_session_id='{eff_resume or 'none'}'). "
        "Choose a distinct output file such as '*_signoff.md' or '*_r2.md'.\n"
    )
    sys.stderr.flush()
    return False


def filter_cross_provider_claude_fork(
    candidates: list[str],
    resume_session_id: str | None,
    *,
    explicit_model: bool,
    session_root: Path | None = None,
    cwd: Path | None = None,
    emit_log: bool = False,
) -> list[str]:
    """Filter claude-* candidates before cooldown when resuming/forking a non-Claude session."""
    eff_resume = str(resume_session_id or "").strip()
    if explicit_model or not eff_resume or eff_resume.lower() == "new":
        return list(candidates)
    from ._peer_failover import resolve_parent_session_model  # noqa: PLC0415

    parent_model = resolve_parent_session_model(eff_resume, session_root=session_root, cwd=cwd)
    if not parent_model or "claude-" in parent_model.strip().lower():
        return list(candidates)
    non_claude = [c for c in candidates if "claude-" not in c.strip().lower()]
    if not non_claude or len(non_claude) == len(candidates):
        return list(candidates)
    if emit_log:
        sys.stderr.write(
            f"[PEER-CROSS-PROVIDER-FORK] Skipping claude-* for non-Claude resumed session "
            f"{eff_resume[:8]} (parent={parent_model}).\n"
        )
        sys.stderr.flush()
    return non_claude


def _clear_store_keys(path: Path | None, model: str | None, *, clear_all: bool) -> list[str]:
    """Atomically clear all keys or one model (and legacy <model>::* keys) from a JSON store."""
    if path is None or not path.is_file():
        return []
    target_model = str(model or "").strip()
    if not clear_all and not target_model:
        return []
    lock_path = path.with_name(f"{path.name}.lock")
    with FileMutexLock(lock_path, timeout=5.0):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return []
        if not isinstance(raw, dict):
            return []
        if clear_all:
            removed = sorted(str(k) for k in raw)
            if removed:
                atomic_write_json(path, {})
            return removed
        removed = sorted(
            k
            for k in raw
            if isinstance(k, str) and (k == target_model or k.startswith(f"{target_model}::"))
        )
        if removed:
            for k in removed:
                raw.pop(k, None)
            atomic_write_json(path, raw)
        return removed


def clear_peer_cooldowns(model: str | None = None, *, clear_all: bool = False) -> dict[str, Any]:
    """Clear quota cooldowns and refusal strikes via configured store paths under locks."""
    from ._peer_failover import resolve_cooldown_path  # noqa: PLC0415

    cd_path = resolve_cooldown_path()
    st_path = resolve_refusal_strikes_path()
    return {
        "cleared_cooldowns": _clear_store_keys(cd_path, model, clear_all=clear_all),
        "cleared_strikes": _clear_store_keys(st_path, model, clear_all=clear_all),
        "cooldown_path": str(cd_path) if cd_path is not None else None,
        "strikes_path": str(st_path) if st_path is not None else None,
    }


_CANONICAL_VERDICT_PREFIXES: tuple[str, ...] = (
    "grok_",
    "verdict_",
    "peer_review_",
    "response_",
)
_NON_CANONICAL_WARN_TLS = threading.local()


@contextlib.contextmanager
def suppress_non_canonical_path_warnings() -> Iterator[None]:
    """Suppress non-canonical exchange path warnings on the current thread (for co-review workers)."""
    prev = getattr(_NON_CANONICAL_WARN_TLS, "suppress", False)
    _NON_CANONICAL_WARN_TLS.suppress = True
    try:
        yield
    finally:
        _NON_CANONICAL_WARN_TLS.suppress = prev


def warn_non_canonical_exchange_path(
    prompt_path: Path, target_out: Path, workspace_root: Path | None
) -> bool:
    """Emit a non-blocking warning when prompt/output bypasses .md/peer_exchange/ conventions."""
    if workspace_root is None or getattr(_NON_CANONICAL_WARN_TLS, "suppress", False):
        return False
    try:
        ws_res = workspace_root.resolve()
        if not (ws_res / ".git").exists():
            return False
        canon_dir = (ws_res / ".md" / "peer_exchange").resolve()
        p_res, o_res = prompt_path.resolve(), target_out.resolve()
    except OSError:
        return False
    prompt_ok = (
        p_res.parent == canon_dir
        and p_res.suffix.lower() == ".md"
        and (p_res.name.startswith("prompt_") or p_res.name.endswith("_prompt.md"))
    )
    out_ok = (
        o_res.parent == canon_dir
        and o_res.suffix.lower() == ".md"
        and o_res.name.startswith(_CANONICAL_VERDICT_PREFIXES)
    )
    if prompt_ok and out_ok:
        return False
    sys.stderr.write(
        f"[WARN-NON-CANONICAL-EXCHANGE-PATH] Prompt/output ('{p_res.name}', '{o_res.name}') "
        "outside canonical '.md/peer_exchange/prompt_*.md' & 'grok_*.md'/'verdict_*.md'; "
        "worktree mirror and door-triage --require-post-impl-review may skip it.\n"
    )
    sys.stderr.flush()
    return True


DEFAULT_LOCAL_FAILOVER_MAX_TURNS = 4
DEFAULT_COPILOT_FAILOVER_MAX_TURNS = 4


def apply_local_failover_turn_cap(
    opts: dict[str, Any],
    candidate: str,
    *,
    is_fallback: bool,
    emit_log: bool = True,
) -> dict[str, Any]:
    """Clamp max_turns on automatic failover to a local or copilot model with tools enabled."""
    from ._peer_profiles import is_copilot_model  # noqa: PLC0415

    if is_local_model(candidate):
        cap = _env_int("CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS", DEFAULT_LOCAL_FAILOVER_MAX_TURNS)
        tag, kind = "[PEER-LOCAL-GUARD]", "local"
    elif is_copilot_model(candidate):
        cap = _env_int("CCBA_PEER_COPILOT_FAILOVER_MAX_TURNS", DEFAULT_COPILOT_FAILOVER_MAX_TURNS)
        tag, kind = "[PEER-COPILOT-GUARD]", "copilot"
    else:
        return opts
    cur = opts.get("max_turns")
    if (
        cap <= 0
        or not is_fallback
        or opts.get("is_synthesis_turn")
        or not opts.get("tools")
        or isinstance(cur, bool)
        or not isinstance(cur, int)
        or cur <= cap
    ):
        return opts
    if emit_log:
        from ._peer_progress import append_live_progress_line  # noqa: PLC0415

        msg = f"{tag} Clamping max_turns {cur}->{cap} for {kind} failover model={candidate}"
        sys.stderr.write(f"{msg}\n")
        sys.stderr.flush()
        append_live_progress_line(msg)
    return {**opts, "max_turns": cap}
