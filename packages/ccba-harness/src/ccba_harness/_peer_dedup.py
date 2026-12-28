"""_peer_dedup.py - Cross-process peer dispatch idempotency guard and git workspace fingerprinting."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock
from ._parameter_cleanliness import _run_git_ro
from ._peer_models import extract_frontmatter, parse_envelope_from_md, parse_verdict_from_md

DEFAULT_DEDUP_TTL_SECONDS = 900.0
MAX_DISPATCH_RECEIPTS = 200
_MAX_UNTRACKED_HASH_BYTES = 2 * 1024 * 1024
_MAX_UNTRACKED_FILES = 256
_MAX_UNTRACKED_TOTAL_BYTES = 16 * 1024 * 1024
_DEDUP_EXEMPT_PROFILES: frozenset[str] = frozenset({"patch_fast", "agentic_code"})
_BRACKETED_TRIAGE_TAGS: tuple[str, ...] = (
    "[ADOPT_AS_IS]",
    "[ADOPT_ADAPTED]",
    "[REBUT_WITH_EVIDENCE]",
)
_STRICT_PASS2_ROUND_RE = re.compile(
    r"(?:^|[-_])(?:v[2-9]\d*|r[2-9]\d*|round[2-9]\d*|pass[2-9]\d*|p[2-9]\d*|00[2-9])(?:[-_.]|$)",
    re.IGNORECASE,
)
_HEAVY_PASS1_PROFILES: frozenset[str] = frozenset({"code_review", "audit_plan", "arch_audit"})


def is_force_dispatch_enabled() -> bool:
    """Return True when CCBA_PEER_FORCE bypasses duplicate-dispatch receipt reuse."""
    return os.getenv("CCBA_PEER_FORCE", "").strip().lower() in ("1", "true", "yes", "on")


def resolve_dedup_ttl_seconds() -> float:
    """Return duplicate-dispatch receipt TTL in seconds from CCBA_PEER_DEDUP_TTL."""
    raw = os.getenv("CCBA_PEER_DEDUP_TTL", "").strip()
    if not raw:
        return DEFAULT_DEDUP_TTL_SECONDS
    try:
        return max(0.0, float(raw))
    except ValueError:
        return DEFAULT_DEDUP_TTL_SECONDS


def resolve_dispatch_receipts_path() -> Path | None:
    """Resolve user-level dispatch receipt store, isolated under pytest unless overridden."""
    if override := os.getenv("CCBA_PEER_RECEIPTS_FILE", "").strip():
        return Path(override)
    return (
        None
        if os.getenv("PYTEST_CURRENT_TEST")
        else (Path.home() / ".grok" / ".ccba_dispatch_receipts.json")
    )


def _has_git_ancestor(start: Path) -> bool:
    """Return True when start or any ancestor directory contains a .git entry."""
    return any((cand / ".git").exists() for cand in (start, *start.parents))


def _hash_untracked_files(repo_root: Path, raw_z_output: str) -> str | None:
    """Compute deterministic SHA-256 over untracked non-ignored files listed with -z."""
    paths = sorted(p for p in raw_z_output.split("\x00") if p)
    if len(paths) > _MAX_UNTRACKED_FILES:
        return None
    hasher = hashlib.sha256()
    total_read = 0
    for rel in paths:
        fpath = repo_root / rel
        hasher.update(rel.encode("utf-8", errors="replace"))
        hasher.update(b"\x00")
        try:
            if not fpath.is_file():
                hasher.update(b"MISSING\x00")
                continue
            hasher.update(f"{fpath.stat().st_size}\x00".encode())
            remaining = min(_MAX_UNTRACKED_HASH_BYTES, _MAX_UNTRACKED_TOTAL_BYTES - total_read)
            with fpath.open("rb") as fh:
                while remaining > 0 and (chunk := fh.read(min(65_536, remaining))):
                    hasher.update(chunk)
                    total_read += len(chunk)
                    remaining -= len(chunk)
            if total_read >= _MAX_UNTRACKED_TOTAL_BYTES:
                return None
        except OSError:
            return None
    return hasher.hexdigest()


def _resolve_workspace_state_digest(workspace_root: Path | None) -> str | None:
    """Return workspace git fingerprint, '' for non-git paths, or None on git error."""
    if workspace_root is None:
        return ""
    root = workspace_root.resolve()
    if not _has_git_ancestor(root):
        return ""
    inside = _run_git_ro(root, ("--no-optional-locks", "rev-parse", "--is-inside-work-tree"))
    if inside is None or inside.strip().lower() != "true":
        return None
    head = _run_git_ro(root, ("--no-optional-locks", "rev-parse", "HEAD"))
    if head is None:
        sym = _run_git_ro(root, ("--no-optional-locks", "symbolic-ref", "HEAD"))
        if sym is None:
            return None
        head = f"UNBORN:{sym.strip()}"
    status_out = _run_git_ro(root, ("--no-optional-locks", "status", "--porcelain"))
    diff_args = (
        ("--no-optional-locks", "diff")
        if head.startswith("UNBORN:")
        else ("--no-optional-locks", "diff", "HEAD")
    )
    diff_out = _run_git_ro(root, diff_args)
    untracked_z = _run_git_ro(
        root, ("--no-optional-locks", "ls-files", "--others", "--exclude-standard", "-z")
    )
    if status_out is None or diff_out is None or untracked_z is None:
        return None
    if (untracked_digest := _hash_untracked_files(root, untracked_z)) is None:
        return None
    from ._door_evidence import resolve_git_base_ref

    base_ref = "" if head.startswith("UNBORN:") else (resolve_git_base_ref(root) or "")
    base_sha = (
        ""
        if (not base_ref or base_ref == "HEAD")
        else (
            _run_git_ro(root, ("--no-optional-locks", "merge-base", base_ref, "HEAD")) or ""
        ).strip()
    )
    payload = "\x00".join((head.strip(), base_sha, status_out, diff_out, untracked_digest))
    return hashlib.sha256(payload.encode("utf-8", errors="replace")).hexdigest()


def build_dispatch_dedup_key(
    target_out: Path,
    request_id: str,
    prompt_sha256: str,
    profile: str | None,
    resume_session_id: str | None,
    model: str | None,
    tier: str | None,
    no_tools: bool,
    worktree: bool,
    workspace_state_digest: str = "",
    auto_context_enabled: bool | None = None,
) -> str:
    """Build deterministic SHA-256 key identifying an identical peer dispatch request."""
    from ._peer_prompt_context import is_auto_context_enabled

    eff_auto = (
        is_auto_context_enabled() if auto_context_enabled is None else bool(auto_context_enabled)
    )
    parts = [
        str(target_out.resolve()),
        request_id,
        prompt_sha256,
        profile or "",
        resume_session_id or "",
        model or "",
        tier or "",
        bool(no_tools),
        bool(worktree),
        workspace_state_digest,
        eff_auto,
    ]
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode("utf-8")).hexdigest()


def _safe_recorded_at(rec: dict[str, Any]) -> float | None:
    """Parse finite non-negative recorded_at timestamp from receipt dict, or None if corrupt."""
    raw = rec.get("recorded_at")
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    return val if val == val else None


def _load_receipts_unlocked(path: Path) -> dict[str, dict[str, Any]]:
    """Load receipt mapping from JSON disk file, returning {} if missing or corrupt."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return (
        {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)}
        if isinstance(data, dict)
        else {}
    )


def find_reusable_dispatch_verdict(
    dedup_key: str,
    target_out: Path,
    expected_request_id: str,
    *,
    ttl_seconds: float | None = None,
    now: float | None = None,
) -> tuple[bool, str]:
    """Return (True, session_id) if an unexpired matching verdict exists on disk."""
    receipts_path = resolve_dispatch_receipts_path()
    eff_ttl = resolve_dedup_ttl_seconds() if ttl_seconds is None else float(ttl_seconds)
    if receipts_path is None or eff_ttl <= 0 or not receipts_path.is_file():
        return False, ""
    now_ts = time.time() if now is None else float(now)
    rec = _load_receipts_unlocked(receipts_path).get(dedup_key)
    if not rec:
        return False, ""
    rec_at = _safe_recorded_at(rec)
    if rec_at is None:
        return False, ""
    if (now_ts - rec_at) > eff_ttl or rec_at > now_ts + 60.0 or not target_out.is_file():
        return False, ""
    from . import peer as _peer_mod

    out_text, out_sha = _peer_mod.safe_read_and_hash(target_out)
    if not out_text or not out_sha or out_sha != rec.get("output_sha256"):
        return False, ""
    verdict = parse_verdict_from_md(out_text)
    if not verdict or verdict.request_id != expected_request_id or verdict.verdict == "HANDOFF":
        return False, ""
    sid = str(
        getattr(getattr(verdict, "telemetry", None), "session_id", "")
        or rec.get("session_id")
        or ""
    )
    return True, sid


def record_dispatch_receipt(
    dedup_key: str,
    target_out: Path,
    request_id: str,
    session_id: str,
    *,
    ttl_seconds: float | None = None,
    now: float | None = None,
) -> None:
    """Persist a bounded, TTL-pruned dispatch receipt atomically under FileMutexLock."""
    receipts_path = resolve_dispatch_receipts_path()
    eff_ttl = resolve_dedup_ttl_seconds() if ttl_seconds is None else float(ttl_seconds)
    if receipts_path is None or eff_ttl <= 0 or not target_out.is_file():
        return
    from . import peer as _peer_mod

    _, out_sha = _peer_mod.safe_read_and_hash(target_out)
    if not out_sha:
        return
    now_ts = time.time() if now is None else float(now)
    receipts_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = receipts_path.with_name(f"{receipts_path.name}.lock")
    with FileMutexLock(lock_path, timeout=5.0):
        data: dict[str, dict[str, Any]] = {}
        for k, v in _load_receipts_unlocked(receipts_path).items():
            rec_at = _safe_recorded_at(v)
            if rec_at is not None and (now_ts - rec_at) <= eff_ttl:
                data[k] = v
        data[dedup_key] = {
            "output_sha256": out_sha,
            "request_id": request_id,
            "session_id": session_id,
            "output_path": str(target_out.resolve()),
            "recorded_at": now_ts,
        }
        ordered = sorted(
            data.items(),
            key=lambda kv: (-float(kv[1].get("recorded_at", 0.0)), kv[0]),
        )[:MAX_DISPATCH_RECEIPTS]
        tmp = receipts_path.with_suffix(
            f"{receipts_path.suffix}.tmp_{os.getpid()}_{time.time_ns()}"
        )
        try:
            tmp.write_text(
                json.dumps(dict(ordered), indent=2, ensure_ascii=False), encoding="utf-8"
            )
            tmp.replace(receipts_path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise


def _resolve_dedup_state(
    prompt_path: Path,
    target_out: Path,
    profile: str | None,
    opts: dict[str, Any],
    model: str | None,
    tier: str | None,
    no_tools: bool,
    worktree: bool,
    eff_cwd: Path | None,
    force: bool,
) -> tuple[str | None, str]:
    """Resolve (dedup_key, request_id) before dispatch; returns (None, '') if dedup is skipped."""
    if (
        force
        or is_force_dispatch_enabled()
        or resolve_dispatch_receipts_path() is None
        or resolve_dedup_ttl_seconds() <= 0
    ):
        return None, ""
    from . import peer as _peer_mod

    prompt_content, prompt_sha256 = _peer_mod.safe_read_and_hash(prompt_path)
    envelope = parse_envelope_from_md(prompt_content or "", prompt_path=prompt_path)
    eff_prof = str(profile or (envelope.profile if envelope else "") or "").strip() or None
    if (
        eff_prof in _DEDUP_EXEMPT_PROFILES
        or not envelope
        or not envelope.request_id
        or not prompt_sha256
    ):
        return None, ""
    ws_digest = _resolve_workspace_state_digest(eff_cwd)
    if ws_digest is None:
        return None, ""
    dedup_key = build_dispatch_dedup_key(
        target_out,
        envelope.request_id,
        prompt_sha256,
        eff_prof,
        opts.get("resume_session_id"),
        model,
        str(tier) if tier else None,
        no_tools,
        worktree,
        workspace_state_digest=ws_digest,
    )
    return dedup_key, envelope.request_id


def _best_effort_record_receipt(dedup_key: str | None, target_out: Path, request_id: str) -> None:
    """Persist dispatch receipt after a successful verdict without failing on I/O errors."""
    if not dedup_key or not request_id or not target_out.is_file():
        return
    from . import peer as _peer_mod

    try:
        out_text, _ = _peer_mod.safe_read_and_hash(target_out)
        verdict = parse_verdict_from_md(out_text or "")
        if verdict is None or verdict.verdict == "HANDOFF":
            return
        sid = str(getattr(getattr(verdict, "telemetry", None), "session_id", "") or "")
        record_dispatch_receipt(dedup_key, target_out, request_id, sid)
    except Exception as exc:
        sys.stderr.write(f"[WARN] Failed to record dispatch receipt: {exc}\n")
        sys.stderr.flush()


def _try_reuse_cached_verdict(
    prompt_path: Path,
    target_out: Path,
    dedup_key: str | None,
    req_id: str,
    peer_ns: Any,
) -> bool:
    """Check receipt store and return True if an existing valid verdict can be reused."""
    if not dedup_key:
        return False
    hit, sid = find_reusable_dispatch_verdict(dedup_key, target_out, req_id)
    if not hit:
        return False
    sys.stderr.write(
        f"[PEER-DEDUP] Reusing existing valid verdict '{target_out.name}' for "
        f"request_id='{req_id}' (session={sid or 'none'}; pass --force or "
        "CCBA_PEER_FORCE=1 to re-run).\n"
    )
    sys.stderr.flush()
    peer_ns.sync_peer_exchange_dirs(prompt_path.parent, target_out.parent)
    return True


def _run_dedup_or_failover(
    prompt_path: Path,
    ctx: tuple[Path, dict[str, Any], list[str], str],
    eff_cwd: Path | None,
    profile: Any,
    model: str | None,
    tier: Any,
    no_tools: bool,
    worktree: bool,
    force: bool,
    peer_ns: Any,
) -> bool:
    """Reuse cached verdict when valid or run failover and record receipt."""
    target_out, opts, cands, primary_model = ctx
    dedup_key, req_id = _resolve_dedup_state(
        prompt_path,
        target_out,
        str(profile) if profile else None,
        opts,
        model,
        str(tier) if tier else None,
        no_tools,
        worktree,
        eff_cwd,
        force,
    )
    if _try_reuse_cached_verdict(prompt_path, target_out, dedup_key, req_id, peer_ns):
        return True
    ok = bool(
        peer_ns._run_failover_with_mirror(
            prompt_path, target_out, cands, primary_model, bool(model), opts, worktree, eff_cwd
        )
    )
    if ok:
        _best_effort_record_receipt(dedup_key, target_out, req_id)
    return ok


def execute_grok_invoke(
    prompt_path: Path,
    model: str | None,
    profile: Any,
    tier: Any,
    max_turns: int | None,
    timeout: float | None,
    worktree: bool,
    no_tools: bool,
    resume_session_id: str | None,
    fork_session: bool | None,
    output_file: str | Path | None,
    workspace_root: Path | None,
    force: bool,
) -> bool:
    """Resolve invoke context, check reusable dispatch receipt, and execute failover."""
    from . import peer as _peer_mod
    from ._peer_failover import prepare_invoke_context
    from ._peer_sync import infer_workspace_root_from_prompt

    peer_ns: Any = _peer_mod
    eff_cwd = (
        workspace_root.resolve()
        if workspace_root is not None
        else infer_workspace_root_from_prompt(prompt_path)
    )
    ctx = prepare_invoke_context(
        prompt_path,
        model,
        profile,
        tier,
        max_turns,
        timeout,
        no_tools,
        resume_session_id,
        fork_session,
        output_file,
        workspace_root=eff_cwd,
    )
    if ctx is None:
        return False
    if not check_pass2_heavy_profile_leak(
        prompt_path, resume_session_id, ctx[1].get("effective_profile"), force=force
    ):
        return False
    return _run_dedup_or_failover(
        prompt_path, ctx, eff_cwd, profile, model, tier, no_tools, worktree, force, peer_ns
    )


def _find_same_phase_prior_stem_sid(prompt_path: Path, envelope: Any, eff_prof: str) -> str | None:
    """Find a same-phase prior session matching Tier-1 thread stem, or None."""
    from ._peer_telemetry import (  # noqa: PLC0415
        _collect_prior_verdict_sessions,
        _is_prior_plan_session,
        _match_tier1_stem_session,
        _parse_iso_ts,
    )

    if not prompt_path.parent.is_dir():
        return None
    cur_req = str(getattr(envelope, "request_id", "") or "")
    cur_out = Path(str(getattr(envelope, "output_path", "") or "")).name
    p_mtime = prompt_path.stat().st_mtime if prompt_path.exists() else time.time()
    prompts_by_req, verdicts = _collect_prior_verdict_sessions(
        prompt_path.parent, cur_req, cur_out, _parse_iso_ts(envelope.timestamp), p_mtime
    )
    target_is_plan = eff_prof == "audit_plan"
    same_phase = [
        item
        for item in verdicts
        if _is_prior_plan_session(prompts_by_req.get(item[3].request_id), item[3], item[2])
        == target_is_plan
    ]
    if not same_phase:
        return None
    return _match_tier1_stem_session(
        cur_req,
        prompt_path.name,
        same_phase,
        prompts_by_req,
        block_plan_sessions=not target_is_plan,
    )


def check_pass2_heavy_profile_leak(
    prompt_path: Path,
    raw_resume: str | None,
    effective_profile: str | None,
    *,
    force: bool = False,
) -> bool:
    """Return False and emit [PREFLIGHT-COST-GUARD] when a Pass 2+ §20.3 follow-up targets a heavy profile."""
    if force or is_force_dispatch_enabled():
        return True
    eff_prof = str(effective_profile or "").strip()
    if eff_prof not in _HEAVY_PASS1_PROFILES or not prompt_path.is_file():
        return True
    from ._peer_telemetry import _OPT_OUT_RESUME_TOKENS  # noqa: PLC0415

    try:
        content = prompt_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return True
    envelope = parse_envelope_from_md(content, prompt_path=prompt_path)
    if envelope is None:
        return True
    explicit_res = str(
        raw_resume if raw_resume is not None else (envelope.resume_session_id or "")
    ).strip()
    if explicit_res and explicit_res.lower() not in _OPT_OUT_RESUME_TOKENS:
        return True
    cur_req = str(envelope.request_id or "")
    if not (
        _STRICT_PASS2_ROUND_RE.search(prompt_path.stem) or _STRICT_PASS2_ROUND_RE.search(cur_req)
    ):
        return True
    _, body = extract_frontmatter(content)
    if not any(tag in body for tag in _BRACKETED_TRIAGE_TAGS):
        return True
    prior_sid = _find_same_phase_prior_stem_sid(prompt_path, envelope, eff_prof)
    if not prior_sid:
        return True
    sys.stderr.write(
        f"[PREFLIGHT-COST-GUARD] Prompt '{prompt_path.name}' is a Pass 2+ §20.3 follow-up "
        f"for same-phase session {prior_sid} but requests heavy profile '{eff_prof}'; "
        f"rerun with --profile signoff_diff --resume {prior_sid} --fork-session ($0.00) "
        "or pass --force to override.\n"
    )
    sys.stderr.flush()
    return False
