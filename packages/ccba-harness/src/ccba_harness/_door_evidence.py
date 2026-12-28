"""_door_evidence.py - File-level SHA-256 snapshot and git freshness checks for Post-Impl review."""

from __future__ import annotations

import hashlib
import re
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from ._parameter_cleanliness import _run_git_ro

DELETED_FILE_SENTINEL = "__DELETED__"
MAX_REVIEWED_FILES_SNAPSHOT = 64
MAX_HASHED_FILE_BYTES = 16 * 1024 * 1024
_POST_IMPL_SNAPSHOT_PROFILES: frozenset[str] = frozenset({"code_review", "arch_audit"})


def _normalize_safe_rel_path(root_dir: Path, raw: str) -> str | None:
    """Normalize a repo-relative path to POSIX form, rejecting escapes outside root_dir."""
    cleaned = str(raw or "").strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    if not cleaned or cleaned == "." or cleaned.startswith("/"):
        return None
    if len(cleaned) >= 2 and cleaned[1] == ":" and cleaned[0].isalpha():
        return None
    posix = PurePosixPath(cleaned)
    if ".." in posix.parts:
        return None
    rel = posix.as_posix()
    try:
        root_res = root_dir.resolve()
        full = root_dir / rel
        if (full.exists() or full.is_symlink()) and not full.resolve().is_relative_to(root_res):
            return None
    except OSError:
        return None
    return rel


def _is_peer_exchange_artifact(rel: str) -> bool:
    """Return True when rel points inside .md/peer_exchange."""
    return rel == ".md/peer_exchange" or rel.startswith(".md/peer_exchange/")


def _is_git_work_tree(root_dir: Path) -> bool:
    """Return True when root_dir resides inside a git working tree."""
    out = _run_git_ro(root_dir, ("--no-optional-locks", "rev-parse", "--is-inside-work-tree"))
    return out is not None and out.strip().lower() == "true"


def _parse_porcelain_z(root_dir: Path, raw_z: str) -> tuple[set[str], set[str]]:
    """Parse `git status --porcelain -z` into (dirty_paths, dirty_deleted_paths)."""
    dirty: set[str] = set()
    deleted: set[str] = set()
    tokens = raw_z.split("\x00")
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if len(tok) < 4:
            i += 1
            continue
        xy, path_str = tok[:2], tok[3:]
        rel = _normalize_safe_rel_path(root_dir, path_str)
        if "R" in xy or "C" in xy:
            orig_raw = tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 2
            if rel:
                dirty.add(rel)
                if "D" in xy and not (root_dir / rel).is_file():
                    deleted.add(rel)
            orig_rel = _normalize_safe_rel_path(root_dir, orig_raw)
            if "R" in xy and orig_rel and not (root_dir / orig_rel).is_file():
                dirty.add(orig_rel)
                deleted.add(orig_rel)
        else:
            i += 1
            if rel:
                dirty.add(rel)
                if "D" in xy and not (root_dir / rel).is_file():
                    deleted.add(rel)
    return dirty, deleted


def _sha256_file_bounded(path: Path) -> tuple[str | None, bool]:
    """Hash a file in 64 KiB chunks; returns `(digest, exceeded_limit)`."""
    try:
        if path.stat().st_size > MAX_HASHED_FILE_BYTES:
            return None, True
        hasher = hashlib.sha256()
        with path.open("rb") as fh:
            while chunk := fh.read(65_536):
                hasher.update(chunk)
        return hasher.hexdigest(), False
    except OSError:
        return None, False


def _git_last_commit_epoch(root_dir: Path, rel_path: str) -> float | None:
    """Return the latest committer Unix epoch touching rel_path, or None if untracked/absent."""
    out = _run_git_ro(
        root_dir, ("--no-optional-locks", "log", "-1", "--format=%ct", "--", rel_path)
    )
    if out is None or not out.strip():
        return None
    try:
        return float(out.strip())
    except ValueError:
        return None


def _git_path_in_history_or_index(root_dir: Path, rel_path: str) -> bool:
    """Return True if rel_path exists in the git index or commit history."""
    if _run_git_ro(
        root_dir, ("--no-optional-locks", "ls-files", "--error-unmatch", "--", rel_path)
    ):
        return True
    return _git_last_commit_epoch(root_dir, rel_path) is not None


def _parse_diff_name_status_z(root_dir: Path, raw_z: str) -> tuple[set[str], set[str]]:
    """Parse `git diff --name-status -z` output into (changed_paths, deleted_paths)."""
    changed: set[str] = set()
    deleted: set[str] = set()
    tokens = raw_z.split("\x00")
    i = 0
    while i < len(tokens):
        status = tokens[i]
        if not status:
            i += 1
            continue
        code = status[0]
        if code in ("R", "C"):
            orig_raw = tokens[i + 1] if i + 1 < len(tokens) else ""
            new_raw = tokens[i + 2] if i + 2 < len(tokens) else ""
            i += 3
            if new_rel := _normalize_safe_rel_path(root_dir, new_raw):
                changed.add(new_rel)
            orig_rel = _normalize_safe_rel_path(root_dir, orig_raw)
            if code == "R" and orig_rel and not (root_dir / orig_rel).is_file():
                changed.add(orig_rel)
                deleted.add(orig_rel)
        else:
            path_raw = tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 2
            if rel := _normalize_safe_rel_path(root_dir, path_raw):
                changed.add(rel)
                if code == "D" and not (root_dir / rel).is_file():
                    deleted.add(rel)
    return changed, deleted


def _collect_upstream_diff_paths(root_dir: Path) -> tuple[set[str], set[str]] | None:
    """Return changed and deleted paths relative to upstream, or None if git diff fails."""
    for ref in ("@{u}", "origin/HEAD"):
        if _run_git_ro(root_dir, ("--no-optional-locks", "rev-parse", "--verify", "--quiet", ref)):
            out = _run_git_ro(
                root_dir, ("--no-optional-locks", "diff", "--name-status", "-z", f"{ref}...HEAD")
            )
            if out is None:
                sys.stderr.write(
                    f"[WARN] Failed to compute upstream diff against {ref}; failing closed on SHA-256 snapshot.\n"
                )
                sys.stderr.flush()
                return None
            return _parse_diff_name_status_z(root_dir, out) if out else (set(), set())
    return set(), set()


def _load_dirty_status(root_dir: Path) -> tuple[bool, set[str], set[str]] | None:
    """Return `(in_git, dirty_paths, dirty_deleted)` or None on git status error."""
    if not _is_git_work_tree(root_dir):
        return False, set(), set()
    raw_z = _run_git_ro(
        root_dir,
        ("--no-optional-locks", "status", "--porcelain", "-z", "--untracked-files=all"),
    )
    if raw_z is None:
        return None
    dirty, deleted = _parse_porcelain_z(root_dir, raw_z)
    return True, dirty, deleted


def resolve_changed_files_freshness(
    root_dir: Path,
    files: Sequence[str],
    *,
    since_ref: str | None = None,
) -> tuple[float | None, dict[str, str], dict[str, float], dict[str, float], str | None]:
    """Compute since_epoch, per-file SHA-256 digests, dirty mtimes, and clean commit epochs."""
    since_epoch: float | None = None
    if since_ref:
        from .door_policy import resolve_since_ref_epoch  # noqa: PLC0415

        since_epoch = resolve_since_ref_epoch(root_dir, since_ref)
        if since_epoch is None:
            return None, {}, {}, {}, f"Invalid --since-ref '{since_ref}'"

    status = _load_dirty_status(root_dir)
    if status is None:
        return since_epoch, {}, {}, {}, "git status failed; cannot verify freshness"
    in_git, dirty_paths, dirty_deleted = status
    target_hashes: dict[str, str] = {}
    dirty_mtimes: dict[str, float] = {}
    clean_epochs: dict[str, float] = {}
    now_ts = time.time()
    for raw_f in files:
        if not (rel := _normalize_safe_rel_path(root_dir, raw_f)):
            continue
        full = root_dir / rel
        if full.is_file():
            digest, _ = _sha256_file_bounded(full)
            if digest is not None:
                target_hashes[rel] = digest
            if (
                rel not in dirty_paths
                and in_git
                and (ct := _git_last_commit_epoch(root_dir, rel)) is not None
            ):
                clean_epochs[rel] = ct
            else:
                dirty_mtimes[rel] = full.stat().st_mtime
        elif rel in dirty_deleted:
            target_hashes[rel] = DELETED_FILE_SENTINEL
            dirty_mtimes[rel] = now_ts
        elif in_git and (ct := _git_last_commit_epoch(root_dir, rel)) is not None:
            target_hashes[rel] = DELETED_FILE_SENTINEL
            clean_epochs[rel] = ct
    return since_epoch, target_hashes, dirty_mtimes, clean_epochs, None


def is_post_impl_review_dispatch(
    eff_profile: str | None,
    envelope: Any,
    system_prompt: str | None = None,
) -> bool:
    """Return True only when a dispatch represents a Post-Impl code/arch review."""
    prof = str(eff_profile or "").strip().lower()
    req_type = str(getattr(envelope, "request_type", None) or "").strip().lower()
    if prof in _POST_IMPL_SNAPSHOT_PROFILES:
        return True
    if prof == "signoff_diff":
        return req_type in {"review", "verify"} or (
            system_prompt is not None and "post-implementation code review" in system_prompt
        )
    if not prof:
        return req_type in {"review", "verify"}
    return False


def snapshot_reviewed_files_sha256(
    root_dir: Path | None,
    *,
    extra_rel_paths: Sequence[str] = (),
    max_files: int = MAX_REVIEWED_FILES_SNAPSHOT,
) -> dict[str, str] | None:
    """Capture deterministic SHA-256 map of dirty, upstream-diff, and declared review paths."""
    if root_dir is None:
        return None
    status = _load_dirty_status(root_dir)
    if status is None or not status[0]:
        return None
    _, dirty, dirty_del = status
    upstream_res = _collect_upstream_diff_paths(root_dir)
    if upstream_res is None:
        return None
    diff_paths, diff_del = upstream_res
    deleted_set = dirty_del | diff_del
    candidates: set[str] = set()
    for p in dirty | diff_paths:
        if not _is_peer_exchange_artifact(p):
            candidates.add(p)
    for raw in extra_rel_paths:
        if (rel := _normalize_safe_rel_path(root_dir, raw)) and not _is_peer_exchange_artifact(rel):
            candidates.add(rel)
    if len(candidates) > max_files:
        return None
    hashes: dict[str, str] = {}
    for rel in sorted(candidates):
        full = root_dir / rel
        if full.is_file():
            digest, too_big = _sha256_file_bounded(full)
            if too_big or digest is None:
                return None
            hashes[rel] = digest
        elif rel in deleted_set or _git_path_in_history_or_index(root_dir, rel):
            hashes[rel] = DELETED_FILE_SENTINEL
    return hashes


def capture_pre_review_sha256(
    cwd: Path | None,
    eff_profile: str | None,
    envelope: Any,
    system_prompt: str | None = None,
) -> dict[str, str] | None:
    """Capture pre-dispatch SHA-256 snapshot for Post-Impl review profiles only."""
    if not is_post_impl_review_dispatch(eff_profile, envelope, system_prompt):
        return None
    extra = [
        *(getattr(envelope, "target_files", None) or ()),
        *(getattr(envelope, "source_documents", None) or ()),
    ]
    return snapshot_reviewed_files_sha256(cwd, extra_rel_paths=extra)


_NON_PROD_BINARY_SUFFIXES: tuple[str, ...] = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".svg",
    ".ico",
    ".pdf",
    ".woff",
    ".woff2",
)
_NON_PROD_EXTRA_TEST_SUFFIXES: tuple[str, ...] = (
    ".test.mjs",
    ".test.cjs",
    ".spec.mjs",
    ".spec.cjs",
    "_test.go",
    "_test.rs",
)


def _is_non_production_review_path(rel: str) -> bool:
    """Return True for docs, tests, or binary/image assets exempt from no_tools coverage blocking."""
    norm = rel.strip().replace("\\", "/").lstrip("/").lower()
    if not norm or norm.endswith(".md") or norm.endswith(_NON_PROD_BINARY_SUFFIXES):
        return True
    if "/test/" in f"/{norm}" or "/tests/" in f"/{norm}":
        return True
    name = PurePosixPath(norm).name
    return (
        name.startswith("test_")
        or name.endswith(_AUTH_TEST_FILE_SUFFIXES)
        or name.endswith(_NON_PROD_EXTRA_TEST_SUFFIXES)
    )


def _strip_frontmatter_body(prompt_content: str) -> str:
    """Strip leading YAML frontmatter so target_files-only listings cannot bypass body checks."""
    from ._peer_frontmatter import FRONTMATTER_PATTERN  # noqa: PLC0415

    stripped = (prompt_content or "").lstrip()
    match = FRONTMATTER_PATTERN.match(stripped)
    return stripped[match.end() :] if match else (prompt_content or "")


def _apply_no_tools_coverage_guard(
    verdict: Any,
    pre_sha: dict[str, str],
    intersected: dict[str, str],
    prompt_content: str,
    eff_profile: str | None,
    env: Any,
) -> dict[str, str]:
    """Filter no_tools SHA-256 snapshot to body-present paths and block omitted production files."""
    if str(eff_profile or "").strip().lower() == "signoff_diff":
        return intersected
    if not eff_profile and env is not None:
        rsid = str(getattr(env, "resume_session_id", None) or "").strip().lower()
        if rsid and rsid not in {"new", "none", "false", "0"}:
            return intersected
    norm_body = re.sub(r"\\+", "/", _strip_frontmatter_body(prompt_content))
    covered = {k: v for k, v in intersected.items() if k in norm_body}
    omitted_prod = [
        k for k in sorted(pre_sha) if k not in covered and not _is_non_production_review_path(k)
    ]
    if omitted_prod:
        from ._peer_models import PeerCondition  # noqa: PLC0415
        from ._peer_telemetry import _PASS_VERDICTS  # noqa: PLC0415

        shown = ", ".join(omitted_prod[:10])
        if len(omitted_prod) > 10:
            shown += f" (+{len(omitted_prod) - 10} more)"
        if "COND-PARTIAL-NO-TOOLS-REVIEW" not in {c.id for c in verdict.conditions}:
            verdict.conditions.append(
                PeerCondition(
                    id="COND-PARTIAL-NO-TOOLS-REVIEW",
                    description=(
                        f"no_tools=True Post-Impl review omitted {len(omitted_prod)} changed "
                        f"production file(s) from prompt body: {shown}."
                    ),
                    blocking=True,
                    source_profile="coverage",
                    source_profiles=["coverage"],
                )
            )
        if verdict.verdict in _PASS_VERDICTS:
            verdict.verdict = "APPROVE_WITH_CONDITIONS"
    return covered


def is_local_only_review(verdict: Any) -> bool:
    """Return True when single or combined verdict telemetry executed exclusively on local models."""
    from ._peer_failover import is_local_model  # noqa: PLC0415
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry  # noqa: PLC0415

    tel = getattr(verdict, "telemetry", None)
    if isinstance(tel, PeerVerdictTelemetry):
        return bool(tel.primary_model and is_local_model(tel.primary_model))
    if isinstance(tel, CombinedTelemetry):
        bd = tel.profile_breakdown or {}
        return bool(bd) and all(
            bool(item.model and is_local_model(item.model)) for item in bd.values()
        )
    return False


def is_non_reasoning_review(verdict: Any) -> bool:
    """Return True when single or combined verdict executed on an explicit non-reasoning model."""
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry  # noqa: PLC0415
    from ._peer_profiles import is_non_reasoning_model  # noqa: PLC0415

    if any(
        getattr(c, "id", "") == "COND-NON-REASONING-FALLBACK"
        for c in (getattr(verdict, "conditions", None) or ())
    ):
        return True
    tel = getattr(verdict, "telemetry", None)
    if isinstance(tel, PeerVerdictTelemetry):
        return bool(tel.primary_model and is_non_reasoning_model(tel.primary_model))
    if isinstance(tel, CombinedTelemetry):
        bd = tel.profile_breakdown or {}
        return bool(bd) and all(
            bool(item.model and is_non_reasoning_model(item.model)) for item in bd.values()
        )
    return False


def _safe_token_total(entry: Any) -> int:
    """Extract non-boolean integer totalTokens from a modelUsage entry mapping."""
    if not isinstance(entry, Mapping):
        return 0
    val = entry.get("totalTokens")
    if isinstance(val, bool) or val is None:
        return 0
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


def resolve_wasted_usage_model(usage: Mapping[str, Any], candidate: str) -> str:
    """Resolve actual executed model for wasted-cost billing before falling back to candidate."""
    pm = str(usage.get("primaryModelId") or "").strip()
    if pm and pm.lower() != "unknown":
        return pm
    mu = usage.get("modelUsage")
    if isinstance(mu, Mapping) and mu:
        ranked = sorted(
            ((k_s, v) for k, v in mu.items() if (k_s := str(k).strip())),
            key=lambda item: (-_safe_token_total(item[1]), item[0]),
        )
        if ranked:
            return ranked[0][0]
    return candidate or "unknown"


_SUBSCRIPTION_EXHAUSTION_RE = re.compile(
    r"subscription:free-usage-exhausted|rolling\s+24-?hour\s+window", re.IGNORECASE
)
_BILLING_EXHAUSTION_RE = re.compile(
    r"\b(?:status\s+|HTTP\s+)?402\b|payment\s+required|"
    r"usage\s+balance\s+exhausted|"
    r"insufficient[_ ](?:account[_ ])?(?:balance|credit|credits)|"
    r"credit\s+balance\s+is\s+too\s+low",
    re.IGNORECASE,
)
_ACCOUNT_FORBIDDEN_RE = re.compile(
    r"account\s+forbidden|tos_violation|terms\s+of\s+service\s+violation|"
    r"account\s+appears\s+to\s+be\s+disabled|removed\s+from\s+the\s+scheduling\s+pool",
    re.IGNORECASE,
)
_NO_ELIGIBLE_ACCOUNTS_RE = re.compile(r"no\s+eligible\s+accounts\s+are\s+available", re.IGNORECASE)
_ALL_DEPLOYMENTS_COOLDOWN_RE = re.compile(r"all_deployments_in_cooldown", re.IGNORECASE)
_GATEWAY_COOLDOWN_WAIT_RE = re.compile(
    r"(?:Cooldown\s+wait|Try\s+again\s+in)\s+(\d+(?:\.\d+)?)\s*(?:s|sec(?:ond)?s?)\b",
    re.IGNORECASE,
)
_QUOTA_PATTERNS = re.compile(
    r"subscription:free-usage-exhausted|"
    r"no\s+eligible\s+accounts\s+are\s+available|all_deployments_in_cooldown|"
    r'"stop_reason"\s*:\s*"rate_limit"|"is_rate_limited"\s*:\s*true|'
    r"\b(?:status\s+)?(?:402|429)\b|rate.?limit|usage.?limit|quota|"
    r"budget\s+exceeded|insufficient.*(?:credit|quota|balance)|"
    r"credit\s+balance\s+is\s+too\s+low|billing|spending.?limit",
    re.IGNORECASE,
)


def is_unrecovered_retry_gap(events: list[dict[str, Any]], start: int, end: int) -> bool:
    """Return True when events[start:end] contain only tool updates or unrecovered retries."""
    return all(
        e.get("sessionUpdate") == "tool_call_update"
        or (
            e.get("sessionUpdate") == "retry_state"
            and str(e.get("type") or "").strip().lower() not in ("recovered", "cleared")
        )
        for e in events[start:end]
    )


def find_unrecovered_forbidden_retry(
    events: list[dict[str, Any]],
    clean_msg_fn: Any,
    end_idx: int | None = None,
) -> dict[str, Any] | None:
    """Return newest unrecovered ACCOUNT_FORBIDDEN retry_state in events[:end_idx]."""
    eff_end = len(events) if end_idx is None else max(0, min(end_idx, len(events)))
    for idx in range(eff_end - 1, -1, -1):
        evt = events[idx]
        if evt.get("sessionUpdate") != "retry_state":
            continue
        if str(evt.get("type") or "").strip().lower() not in ("retrying", "exhausted", "failed"):
            continue
        msg = clean_msg_fn(evt)
        if msg and _ACCOUNT_FORBIDDEN_RE.search(msg):
            return evt if is_unrecovered_retry_gap(events, idx + 1, eff_end) else None
    return None


def attach_post_review_sha256(
    verdict: Any,
    cwd: Path | None,
    prompt_path: Path,
    prompt_content: str | None,
    verdict_ctx: dict[str, Any] | None,
) -> None:
    """Intersect pre- and post-review SHA-256 snapshots and stamp onto verdict (preserving `{}`)."""
    verdict.reviewed_files_sha256 = None
    if verdict_ctx is None:
        return
    pre_sha = verdict_ctx.get("pre_reviewed_files_sha256")
    if pre_sha is None:
        return
    from ._peer_frontmatter import parse_envelope_from_md  # noqa: PLC0415

    content = prompt_content
    if content is None:
        try:
            content = prompt_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            content = ""
    env = parse_envelope_from_md(content or "", prompt_path=prompt_path)
    extra = [
        *(getattr(env, "target_files", None) or ()),
        *(getattr(env, "source_documents", None) or ()),
    ]
    post_sha = snapshot_reviewed_files_sha256(cwd, extra_rel_paths=extra)
    if post_sha is None:
        return
    intersected = {k: v for k, v in pre_sha.items() if post_sha.get(k) == v}
    if bool(verdict_ctx.get("no_tools", False)) and pre_sha:
        intersected = _apply_no_tools_coverage_guard(
            verdict, pre_sha, intersected, content or "", verdict_ctx.get("effective_profile"), env
        )
    verdict.reviewed_files_sha256 = intersected


def verify_verdict_file_freshness(
    verdict: Any,
    ts_epoch: float,
    *,
    target_hashes: dict[str, str] | None,
    dirty_mtimes: dict[str, float] | None,
    clean_commit_epochs: dict[str, float] | None,
) -> bool:
    """Verify leaf verdict freshness via per-file SHA-256 content match and fallback floors."""
    reviewed = getattr(verdict, "reviewed_files_sha256", None)
    t_hashes = target_hashes or {}
    d_mtimes = dirty_mtimes or {}
    c_epochs = clean_commit_epochs or {}
    all_targets = set(t_hashes) | set(d_mtimes) | set(c_epochs)
    if not all_targets:
        return True
    for rel in sorted(all_targets):
        if reviewed is not None and rel in reviewed:
            if rel not in t_hashes or reviewed[rel] != t_hashes[rel]:
                return False
            continue
        if rel in d_mtimes:
            if reviewed is not None or ts_epoch < d_mtimes[rel]:
                return False
        elif rel in c_epochs and ts_epoch < c_epochs[rel]:
            return False
    return True


_AUTH_SECURITY_TOKENS: frozenset[str] = frozenset({"auth", "authn", "oauth", "oauth2"})
_AUTH_TEST_FILE_SUFFIXES: tuple[str, ...] = (
    "_test.py",
    ".tests.ps1",
    ".test.ts",
    ".test.tsx",
    ".test.js",
    ".spec.ts",
    ".spec.tsx",
    ".spec.js",
)


def matches_non_test_auth_security(norm: str) -> bool:
    """Return True when a non-test, non-markdown path contains a delimiter-bounded auth token."""
    norm_l = norm.strip().replace("\\", "/").lstrip("/").lower()
    if not norm_l or norm_l.endswith(".md"):
        return False
    name = PurePosixPath(norm_l).name
    if (
        "/tests/" in f"/{norm_l}"
        or name.startswith("test_")
        or name.endswith(_AUTH_TEST_FILE_SUFFIXES)
    ):
        return False
    tokens = {tok for tok in re.split(r"[^a-z0-9]+", norm_l) if tok}
    return bool(tokens & _AUTH_SECURITY_TOKENS)


def _is_valid_git_commit_ref(root_dir: Path, ref: str) -> bool:
    """Return True when ref is safe (non-flag) and resolves to a git commit object."""
    if not ref or ref.startswith("-"):
        return False
    out = _run_git_ro(
        root_dir, ("--no-optional-locks", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    )
    return bool(out and out.strip())


def resolve_git_base_ref(root_dir: Path, base_ref: str | None = None) -> str | None:
    """Resolve the target branch commit ref for mainline merge history, failing closed."""
    if base_ref is not None:
        cand = base_ref.strip()
        return cand if _is_valid_git_commit_ref(root_dir, cand) else None
    sym_raw = _run_git_ro(
        root_dir, ("--no-optional-locks", "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    )
    sym = sym_raw.strip() if sym_raw else ""
    raw_cands = [*([sym] if sym else []), "origin/main", "origin/master", "main", "master", "HEAD"]
    seen: set[str] = set()
    for cand in raw_cands:
        if cand in seen:
            continue
        seen.add(cand)
        if _is_valid_git_commit_ref(root_dir, cand):
            return cand
    return None


def _clean_telemetry_sid(raw: Any) -> str | None:
    """Normalize a telemetry session_id, rejecting empty, 'none', and 'unknown'."""
    sid = str(raw or "").strip()
    return sid if sid and sid.lower() not in {"none", "unknown"} else None


def extract_verdict_indexable_sids(
    verdict: Any, *, required_co_profiles: frozenset[str] | None = None
) -> list[str]:
    """Extract distinct valid session IDs from single or quorum-valid combined telemetry."""
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry  # noqa: PLC0415

    tel = getattr(verdict, "telemetry", None)
    if isinstance(tel, PeerVerdictTelemetry):
        sid = _clean_telemetry_sid(tel.session_id)
        return [sid] if sid else []
    if not isinstance(tel, CombinedTelemetry):
        return []
    bd = tel.profile_breakdown or {}
    if required_co_profiles is not None:
        if not required_co_profiles.issubset(bd.keys()):
            return []
        if not all(bool((bd[p].model or "").strip()) for p in bd):
            return []
        raw_present = [
            s for k in bd if (s := _clean_telemetry_sid(getattr(bd[k], "session_id", None)))
        ]
        if not raw_present:
            return []
        req_sids = [
            _clean_telemetry_sid(getattr(bd[p], "session_id", None)) for p in required_co_profiles
        ]
        if any(s is None for s in req_sids) or len(raw_present) != len(set(raw_present)):
            return []
    ordered_keys = sorted(bd.keys(), key=lambda k: (0 if k == "code_review" else 1, k))
    out: list[str] = []
    for key in ordered_keys:
        sid = _clean_telemetry_sid(getattr(bd[key], "session_id", None))
        if sid and sid not in out:
            out.append(sid)
    return out


def _collect_combined_raw_sids(
    verdict: Any, required_co_profiles: frozenset[str]
) -> tuple[bool, list[str], bool]:
    """Inspect CombinedTelemetry breakdown returning (has_quorum, raw_present_sids, all_req_distinct)."""
    bd = getattr(verdict.telemetry, "profile_breakdown", None) or {}
    has_quorum = required_co_profiles.issubset(bd.keys()) and all(
        bool((bd[p].model or "").strip()) for p in bd
    )
    ordered = sorted(bd.keys(), key=lambda k: (0 if k == "code_review" else 1, k))
    raw_present = [
        s for k in ordered if (s := _clean_telemetry_sid(getattr(bd[k], "session_id", None)))
    ]
    req_ok = (
        has_quorum
        and all(
            _clean_telemetry_sid(getattr(bd[p], "session_id", None)) for p in required_co_profiles
        )
        and len(raw_present) == len(set(raw_present))
    )
    return has_quorum, raw_present, req_ok


def index_verdicts_by_sid(
    peer_exchange_dir: Path,
    prompts: dict[str, Any],
    scan_prefixes: tuple[str, ...],
    required_co_profiles: frozenset[str],
) -> tuple[list[tuple[Path, Any]], dict[str, tuple[Any, Any]], set[str]]:
    """Index parsed verdicts and unique valid session IDs (fail-closed on collisions)."""
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry, parse_verdict_from_md

    parsed: list[tuple[Path, Any]] = []
    by_sid: dict[str, tuple[Any, Any]] = {}
    seen_sids: set[str] = set()
    ambiguous_sids: set[str] = set()
    for md_path in sorted(peer_exchange_dir.glob("*.md"), key=lambda p: (p.stem, p.name)):
        if not md_path.name.startswith(scan_prefixes):
            continue
        try:
            text = md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if (verdict := parse_verdict_from_md(text)) is None:
            continue
        parsed.append((md_path, verdict))
        env = prompts.get(verdict.request_id)
        if isinstance(verdict.telemetry, PeerVerdictTelemetry):
            sids = extract_verdict_indexable_sids(verdict)
        elif isinstance(verdict.telemetry, CombinedTelemetry):
            _, raw_present, req_ok = _collect_combined_raw_sids(verdict, required_co_profiles)
            if raw_present and not req_ok:
                for bad_sid in raw_present:
                    seen_sids.add(bad_sid)
                    ambiguous_sids.add(bad_sid)
                    by_sid.pop(bad_sid, None)
                continue
            sids = raw_present if req_ok else []
        else:
            sids = []
        for sid in sids:
            if sid in seen_sids:
                ambiguous_sids.add(sid)
                by_sid.pop(sid, None)
            else:
                seen_sids.add(sid)
                if env is not None:
                    by_sid[sid] = (verdict, env)
    return parsed, by_sid, ambiguous_sids


def extract_valid_post_impl_sid(
    verdict: Any,
    *,
    is_forked: bool,
    required_co_profiles: frozenset[str],
    ambiguous_sids: set[str] | None = None,
) -> str | None:
    """Validate telemetry session proof for a Post-Impl verdict (fail-closed on collisions)."""
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry  # noqa: PLC0415

    ambig = ambiguous_sids or set()
    tel = getattr(verdict, "telemetry", None)
    if isinstance(tel, PeerVerdictTelemetry):
        sid = _clean_telemetry_sid(tel.session_id)
        return sid if (sid and sid not in ambig) else None
    if isinstance(tel, CombinedTelemetry):
        has_quorum, raw_present, req_ok = _collect_combined_raw_sids(verdict, required_co_profiles)
        if not has_quorum:
            return None
        if not raw_present:
            return "co-review:code_review+arch_audit" if not is_forked else None
        if not req_ok or any(s in ambig for s in raw_present):
            return None
        return raw_present[0]
    return None
