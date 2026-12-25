"""ccba_harness.door_policy - Declarative One-Way Door Manifest & Cumulative Escalation (Issue #519).

Classifies pull requests into TWO_WAY_DOOR, PAVED_ROAD, or ONE_WAY_DOOR tiers using a
7-category declarative manifest, a rolling-window cumulative streak detector, and a
deterministic 10% SHA-256 audit sampler.
"""

from __future__ import annotations

import datetime
import enum
import fnmatch
import hashlib
import subprocess
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ._door_evidence import matches_non_test_auth_security, resolve_git_base_ref
from ._parameter_cleanliness import _run_git_ro

DoorType = Literal["TWO_WAY_DOOR", "PAVED_ROAD", "ONE_WAY_DOOR"]
RepoVisibility = Literal["private", "public"]
WaveMode = Literal["standalone", "mid-wave", "pre-live"]
RecommendedReviewProfile = Literal["code_review", "peer-co-review"] | None


class OneWayDoorCategory(str, enum.Enum):
    """Seven mandatory architectural change categories requiring Taste-Holder sign-off."""

    SCHEMA_MIGRATION = "SCHEMA_MIGRATION"
    AUTHZ_SECURITY = "AUTHZ_SECURITY"
    CROSS_SPOKE_CONTRACT = "CROSS_SPOKE_CONTRACT"
    PUBLIC_API_SEAM = "PUBLIC_API_SEAM"
    PII_FINANCE_QUOTA = "PII_FINANCE_QUOTA"
    DEPENDENCY_LICENSE = "DEPENDENCY_LICENSE"
    HUB_CONSTITUTION = "HUB_CONSTITUTION"


ONE_WAY_DOOR_MANIFEST: dict[OneWayDoorCategory, tuple[str, ...]] = {
    OneWayDoorCategory.SCHEMA_MIGRATION: (
        "*schema*.json",
        "*schema*.yaml",
        "*schema*.yml",
        "*/migrations/*",
        "*milvus*",
        "*neo4j*",
    ),
    OneWayDoorCategory.AUTHZ_SECURITY: (
        "*authz*",
        "*rbac*",
        "*acl*",
        "*role_id*",
        "packages/ccba-maskara/*",
        "*secret*",
        "*credential*",
    ),
    OneWayDoorCategory.CROSS_SPOKE_CONTRACT: (
        "*seam-contracts.yaml",
        "*catalog_base.yaml",
        "scripts/sync_spoke.py",
        "scripts/adopt_spoke.py",
        "scripts/spoke/*",
        "services/*litellm_config*.yaml",
        "services/*litellm_config*.yml",
    ),
    OneWayDoorCategory.PUBLIC_API_SEAM: (
        "packages/*/src/*/__init__.py",
        "packages/*/AGENTS.md",
        "packages/*/src/*/cli/*",
    ),
    OneWayDoorCategory.PII_FINANCE_QUOTA: (
        "*pricing*",
        "*spend*",
        "*quota*",
        "*billing*",
        "*pcell*",
        "*pgv*",
    ),
    OneWayDoorCategory.DEPENDENCY_LICENSE: (
        "pyproject.toml",
        "packages/*/pyproject.toml",
        "uv.lock",
        "*requirements*.txt",
    ),
    OneWayDoorCategory.HUB_CONSTITUTION: (
        "*AGENTS.md",
        "docs/adr/*",
        "docs/rules/*",
        "docs/governance/*",
        ".github/workflows/*",
    ),
}

_DEPLOYER_POSTURE_AUTHZ_PATTERNS: tuple[str, ...] = (
    "tools/deployment/*deployer*.py",
    "tools/deployment/*posture*.py",
    "scripts/*deployer*.py",
    "scripts/*deployer*.sh",
    "scripts/*posture*.py",
)
_POST_IMPL_PASS_VERDICTS: frozenset[str] = frozenset(
    {"APPROVE", "APPROVE_WITH_CONDITIONS", "FINAL_ACCEPT"}
)
_POST_IMPL_ANCESTOR_VERDICTS: frozenset[str] = frozenset(
    {"APPROVE", "APPROVE_WITH_CONDITIONS", "APPROVE_WITH_RESERVATIONS", "FINAL_ACCEPT", "REJECT"}
)
_POST_IMPL_PROFILES: frozenset[str] = frozenset({"code_review", "arch_audit"})
_POST_IMPL_FORK_PROFILES: frozenset[str] = frozenset({"signoff_diff", "code_review", "arch_audit"})
_MAX_LINEAGE_DEPTH = 5
_VERDICT_SCAN_PREFIXES: tuple[str, ...] = (
    "grok_",
    "verdict_",
    "peer_review_",
    "response_",
)

TWO_WAY_DOOR_DENYLIST: tuple[str, ...] = (
    "*AGENTS.md",
    ".agents/*",
    ".github/*",
    "docs/adr/*",
    "docs/rules/*",
    "docs/governance/*",
    "packages/*",
    "scripts/*",
    "pyproject.toml",
    "*.py",
    "*.sh",
    "*.yml",
    "*.yaml",
    "*.json",
    "*.toml",
    "*.lock",
    "Dockerfile",
    "Makefile",
)

TWO_WAY_DOOR_ALLOWLIST: tuple[str, ...] = (
    ".md/*",
    "docs/*",
    "README.md",
    "WALKTHROUGH.md",
    "walkthrough.md",
    "CONTRIBUTING.md",
    "PLATFORM.md",
    "CONTEXT.md",
)


class RecentMergeRecord(BaseModel):
    """Represents a historical merged PR or commit on the target branch."""

    model_config = ConfigDict(extra="forbid")

    pr_number: int = 0
    merged_hours_ago: float = 0.0
    touched_modules: list[str] = Field(default_factory=list)
    door_type: DoorType = "PAVED_ROAD"
    taste_holder_approved: bool = False


class DoorClassificationResult(BaseModel):
    """Result of evaluating a pull request against the 3-tier Door Policy."""

    model_config = ConfigDict(extra="forbid")

    door_type: DoorType
    matched_categories: list[OneWayDoorCategory] = Field(default_factory=list)
    cumulative_streak: int = 0
    escalated_by_streak: bool = False
    exceeded_loc_budget: bool = False
    sampled_for_audit: bool = False
    touched_modules: list[str] = Field(default_factory=list)


def extract_canonical_module(file_path: str) -> str:
    """Maps a repository-relative path to its canonical package or domain module.

    Args:
        file_path: Repository-relative file path.

    Returns:
        Canonical module identifier string (e.g. 'packages/ccba-harness').
    """
    norm = file_path.strip().replace("\\", "/").lstrip("/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return "root"
    if parts[0] == "packages" and len(parts) >= 2:
        return f"packages/{parts[1]}"
    if parts[0] in {"scripts", "tools"} and len(parts) >= 3:
        return f"{parts[0]}/{parts[1]}"
    if parts[0] == ".agents" and len(parts) >= 3 and parts[1] == "skills":
        return f".agents/skills/{parts[2]}"
    if len(parts) == 1:
        return "root"
    return parts[0]


def is_two_way_door_only(changed_files: Sequence[str]) -> bool:
    """Checks whether all modified files strictly qualify for the documentation Two-Way Door.

    Args:
        changed_files: List of modified repository-relative file paths.

    Returns:
        True if non-empty and all files match documentation allowlist without hitting denylist.
    """
    if not changed_files:
        return False
    for raw_path in changed_files:
        norm = raw_path.strip().replace("\\", "/").lstrip("/")
        if any(fnmatch.fnmatchcase(norm, pat) for pat in TWO_WAY_DOOR_DENYLIST):
            return False
        if not any(fnmatch.fnmatchcase(norm, pat) for pat in TWO_WAY_DOOR_ALLOWLIST):
            return False
    return True


def match_one_way_categories(
    changed_files: Sequence[str], diff_text: str = ""
) -> list[OneWayDoorCategory]:
    """Evaluates changed files and optional diff content against the 7-group One-Way Door Manifest.

    Args:
        changed_files: Sequence of modified file paths.
        diff_text: Optional unified diff string to inspect for public __all__ mutations.

    Returns:
        Deterministically ordered list of matched OneWayDoorCategory items.
    """
    matched: set[OneWayDoorCategory] = set()
    for raw_path in changed_files:
        norm = raw_path.strip().replace("\\", "/").lstrip("/")
        for category, patterns in ONE_WAY_DOOR_MANIFEST.items():
            if any(fnmatch.fnmatchcase(norm, pat) for pat in patterns):
                matched.add(category)
        is_test_path = "/tests/" in f"/{norm}" or Path(norm).name.startswith("test_")
        if not is_test_path and any(
            fnmatch.fnmatchcase(norm, pat) for pat in _DEPLOYER_POSTURE_AUTHZ_PATTERNS
        ):
            matched.add(OneWayDoorCategory.AUTHZ_SECURITY)
        if matches_non_test_auth_security(norm):
            matched.add(OneWayDoorCategory.AUTHZ_SECURITY)

    if diff_text and "__all__" in diff_text:
        matched.add(OneWayDoorCategory.PUBLIC_API_SEAM)

    return [cat for cat in OneWayDoorCategory if cat in matched]


def is_sampled_for_audit(repo: str, pr_number: int, modulo: int = 10) -> bool:
    """Deterministically selects 10% (1/modulo) of Paved Road PRs for post-merge sample audit.

    Args:
        repo: Full repository slug (e.g. 'vvChu/ccba-agent-platform').
        pr_number: Pull request number (> 0).
        modulo: Sampling inverse ratio (default 10 for 10%).

    Returns:
        True if the SHA-256 digest of '{repo}:{pr_number}' is divisible by modulo.
    """
    if pr_number <= 0 or modulo <= 0:
        return False
    digest = hashlib.sha256(f"{repo}:{pr_number}".encode()).hexdigest()
    return int(digest, 16) % modulo == 0


def compute_cumulative_streak(
    touched_modules: Sequence[str],
    recent_merges: Sequence[RecentMergeRecord],
    window_hours: float = 72.0,
) -> int:
    """Computes the maximum consecutive unapproved Paved Road streak across touched modules.

    Args:
        touched_modules: Canonical modules modified by the current PR.
        recent_merges: Chronological (newest-first) merge records on target branch.
        window_hours: Rolling time window in hours (default 72.0).

    Returns:
        Total streak count including the current PR (1 + matching prior consecutive merges).
    """
    code_modules = [m for m in touched_modules if m not in {".md", "docs", "root", "tests"}]
    if not code_modules:
        return 0

    max_prior = 0
    for mod in code_modules:
        prior_count = 0
        for rec in recent_merges:
            if rec.merged_hours_ago > window_hours:
                continue
            if mod not in rec.touched_modules:
                continue
            if rec.taste_holder_approved or rec.door_type == "ONE_WAY_DOOR":
                break
            if rec.door_type == "PAVED_ROAD":
                prior_count += 1
        if prior_count > max_prior:
            max_prior = prior_count

    return 1 + max_prior


def _parse_git_log_merges(raw_output: str, now_ts: float) -> list[RecentMergeRecord]:
    """Parses `git log --format=%ct|%s --name-only` output into RecentMergeRecord items."""
    records: list[RecentMergeRecord] = []
    curr_hours = 0.0
    curr_approved = False
    curr_files: list[str] = []

    def _flush() -> None:
        if not curr_files:
            return
        mods = sorted({extract_canonical_module(f) for f in curr_files})
        door: DoorType = (
            "TWO_WAY_DOOR"
            if is_two_way_door_only(curr_files)
            else ("ONE_WAY_DOOR" if match_one_way_categories(curr_files) else "PAVED_ROAD")
        )
        records.append(
            RecentMergeRecord(
                merged_hours_ago=curr_hours,
                touched_modules=mods,
                door_type=door,
                taste_holder_approved=curr_approved,
            )
        )

    for raw_line in raw_output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if "|" in line and line.split("|", 1)[0].isdigit():
            _flush()
            ts_str, subj = line.split("|", 1)
            curr_hours = max(0.0, (now_ts - float(ts_str)) / 3600.0)
            curr_approved = "[taste-holder]" in subj.lower() or "approved-by:" in subj.lower()
            curr_files = []
        else:
            curr_files.append(line)

    _flush()
    return records


def load_recent_merges_from_git(
    root_dir: Path, limit: int = 20, base_ref: str | None = None
) -> list[RecentMergeRecord]:
    """Loads recent mainline commit records from local git history as an offline-safe fallback.

    Args:
        root_dir: Repository root directory.
        limit: Maximum number of recent mainline commits to inspect.
        base_ref: Optional explicit git ref; fails closed to [] when invalid.

    Returns:
        List of RecentMergeRecord instances ordered newest-first.
    """
    target_ref = resolve_git_base_ref(root_dir, base_ref=base_ref)
    if target_ref is None:
        return []
    raw = _run_git_ro(
        root_dir,
        (
            "--no-optional-locks",
            "log",
            "--first-parent",
            "-m",
            f"-n{limit}",
            "--format=%ct|%s",
            "--name-only",
            target_ref,
            "--",
        ),
    )
    if raw is None or not raw.strip():
        return []
    return _parse_git_log_merges(raw, time.time())


def classify_pr_door(
    changed_files: Sequence[str],
    logic_loc: int = 0,
    recent_merges: Sequence[RecentMergeRecord] = (),
    repo: str = "vvChu/ccba-agent-platform",
    pr_number: int = 0,
    diff_text: str = "",
    max_paved_loc: int = 200,
    escalation_k: int = 3,
    window_hours: float = 72.0,
) -> DoorClassificationResult:
    """Classifies a PR into TWO_WAY_DOOR, PAVED_ROAD, or ONE_WAY_DOOR.

    Args:
        changed_files: Modified repository-relative file paths.
        logic_loc: Total lines of non-doc/non-fixture code diff.
        recent_merges: Recent merge records on target branch (newest-first).
        repo: Repository slug used for deterministic 10% audit sampling.
        pr_number: Pull request number.
        diff_text: Optional raw diff string to check for __all__ mutations.
        max_paved_loc: Maximum logic LOC allowed on Paved Road (default 200).
        escalation_k: Consecutive Paved Road threshold K (default 3).
        window_hours: Rolling window in hours for streak detection (default 72.0).

    Returns:
        DoorClassificationResult with classification details.
    """
    modules = sorted({extract_canonical_module(f) for f in changed_files if f.strip()})
    if is_two_way_door_only(changed_files):
        return DoorClassificationResult(door_type="TWO_WAY_DOOR", touched_modules=modules)

    matched = match_one_way_categories(changed_files, diff_text=diff_text)
    exceeded_loc = logic_loc > max_paved_loc
    streak = compute_cumulative_streak(modules, recent_merges, window_hours=window_hours)
    escalated = streak >= escalation_k
    is_one_way = bool(matched or exceeded_loc or escalated)

    return DoorClassificationResult(
        door_type="ONE_WAY_DOOR" if is_one_way else "PAVED_ROAD",
        matched_categories=matched if is_one_way else [],
        cumulative_streak=streak,
        escalated_by_streak=escalated if is_one_way else False,
        exceeded_loc_budget=exceeded_loc if is_one_way else False,
        sampled_for_audit=False if is_one_way else is_sampled_for_audit(repo, pr_number),
        touched_modules=modules,
    )


def resolve_repo_visibility(
    root_dir: Path, explicit: str | None = None
) -> tuple[RepoVisibility, str | None]:
    """Resolves repository visibility with fail-closed 'private' fallback on malformed metadata.

    Args:
        root_dir: Workspace root directory containing optional `.md/workspace_context.yaml`.
        explicit: Optional explicit CLI override (`'private'` or `'public'`).

    Returns:
        Tuple of `(visibility, warning_message)` where `warning_message` is None when valid/absent.
    """
    if explicit == "private":
        return "private", None
    if explicit == "public":
        return "public", None
    ctx_file = root_dir / ".md" / "workspace_context.yaml"
    if not ctx_file.is_file():
        return "public", None
    import yaml  # noqa: PLC0415

    try:
        data = yaml.safe_load(ctx_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return (
            "private",
            f"[WARN] Invalid .md/workspace_context.yaml ({exc}); defaulting to 'private'.",
        )
    if not isinstance(data, dict):
        return "private", "[WARN] Non-mapping .md/workspace_context.yaml; defaulting to 'private'."
    raw = data.get("repo_visibility")
    if raw is None and isinstance(data.get("project"), dict):
        raw = data["project"].get("repo_visibility")
    if raw is None:
        return "public", None
    norm = str(raw).strip().lower()
    if norm == "private":
        return "private", None
    if norm == "public":
        return "public", None
    return "private", f"[WARN] Unknown repo_visibility={raw!r}; defaulting to 'private'."


def evaluate_post_impl_review_policy(
    door_result: DoorClassificationResult,
    *,
    repo_visibility: RepoVisibility = "public",
    wave_mode: WaveMode = "standalone",
    logic_loc: int = 0,
) -> tuple[bool, RecommendedReviewProfile]:
    """Evaluates whether Post-Impl Grok peer review is required under Hybrid Gate v2.7.

    Args:
        door_result: Door classification result from `classify_pr_door`.
        repo_visibility: Repository visibility (`'private'` or `'public'`).
        wave_mode: Lifecycle stage (`'standalone'`, `'mid-wave'`, or `'pre-live'`).
        logic_loc: Total non-doc/non-fixture diff lines.

    Returns:
        Tuple `(required, recommended_profile)` where profile is `'code_review'`,
        `'peer-co-review'`, or `None` when exempted.
    """
    if door_result.door_type == "TWO_WAY_DOOR" or wave_mode == "mid-wave":
        return False, None
    required = (
        wave_mode == "pre-live"
        and (door_result.door_type == "ONE_WAY_DOOR" or repo_visibility == "private")
    ) or (
        wave_mode == "standalone"
        and repo_visibility == "private"
        and door_result.door_type == "ONE_WAY_DOOR"
    )
    if not required:
        return False, None
    co_cats = {
        OneWayDoorCategory.AUTHZ_SECURITY,
        OneWayDoorCategory.SCHEMA_MIGRATION,
        OneWayDoorCategory.CROSS_SPOKE_CONTRACT,
    }
    use_co = (logic_loc > 200 or door_result.exceeded_loc_budget) and bool(
        set(door_result.matched_categories) & co_cats
    )
    return True, ("peer-co-review" if use_co else "code_review")


def resolve_since_ref_epoch(root_dir: Path, since_ref: str) -> float | None:
    """Resolves a git commit ref into its committer Unix epoch seconds (fail-closed on error)."""
    try:
        res = subprocess.run(
            ["git", "show", "-s", "--format=%ct", since_ref],
            cwd=root_dir,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res.returncode != 0:
            return None
        return float(res.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _index_prompt_envelopes(peer_exchange_dir: Path) -> dict[str, Any]:
    """Indexes PeerPromptEnvelope objects by request_id in deterministic filename order."""
    from ._peer_models import parse_envelope_from_md  # noqa: PLC0415

    prompts: dict[str, Any] = {}
    for md_path in sorted(peer_exchange_dir.glob("*.md"), key=lambda p: (p.stem, p.name)):
        name = md_path.name
        if not (name.startswith("prompt_") or name.endswith("_prompt.md")):
            continue
        try:
            text = md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        env = parse_envelope_from_md(text, prompt_path=md_path)
        if env is not None and env.request_id:
            prompts[env.request_id] = env
    return prompts


def _is_post_impl_node_allowed(prompt_env: Any, *, is_forked: bool) -> bool:
    """Validates profile and request_type invariants for root vs forked Post-Impl nodes."""
    prof = (getattr(prompt_env, "profile", None) or "").strip()
    req_type = (getattr(prompt_env, "request_type", None) or "").strip()
    if is_forked:
        return prof in _POST_IMPL_FORK_PROFILES or (not prof and req_type in {"review", "verify"})
    return prof in _POST_IMPL_PROFILES or (not prof and req_type == "review")


def _extract_valid_telemetry_sid(
    verdict: Any, prompt_env: Any, *, is_forked: bool = False
) -> str | None:
    """Validates profile linkage and telemetry session proof for a Post-Impl verdict."""
    from ._peer_models import CombinedTelemetry, PeerVerdictTelemetry  # noqa: PLC0415

    if not _is_post_impl_node_allowed(prompt_env, is_forked=is_forked):
        return None
    tel = verdict.telemetry
    if isinstance(tel, PeerVerdictTelemetry):
        sid = (tel.session_id or "").strip()
        return sid if sid and sid.lower() != "none" else None
    if isinstance(tel, CombinedTelemetry) and not is_forked:
        bd = tel.profile_breakdown or {}
        if not _POST_IMPL_PROFILES.issubset(bd.keys()):
            return None
        if not all(bool((item.model or "").strip()) for item in bd.values()):
            return None
        return "co-review:code_review+arch_audit"
    return None


_MAX_CLOCK_SKEW_SECONDS = 300.0


def _parse_aware_iso_epoch(raw_ts: str | None) -> float | None:
    """Parse ISO-8601 timestamp requiring explicit timezone offset (rejects naive)."""
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    cleaned = raw_ts.strip()
    norm = f"{cleaned[:-1]}+00:00" if cleaned[-1:] in ("Z", "z") else cleaned
    try:
        dt = datetime.datetime.fromisoformat(norm)
    except ValueError:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return None
    return dt.timestamp()


def _parse_valid_node_epoch(
    verdict: Any, prompt_env: Any, since_epoch: float | None, now_ts: float
) -> float | None:
    """Parses and validates aware timestamp bounds against clock skew and --since-ref."""
    raw_ts = verdict.timestamp or prompt_env.timestamp
    ts_epoch = _parse_aware_iso_epoch(raw_ts)
    if (
        ts_epoch is None
        or ts_epoch > now_ts + _MAX_CLOCK_SKEW_SECONDS
        or (since_epoch is not None and ts_epoch < since_epoch)
    ):
        return None
    return ts_epoch


def _index_verdicts_by_sid(
    peer_exchange_dir: Path, prompts: dict[str, Any]
) -> tuple[list[tuple[Path, Any]], dict[str, tuple[Any, Any]], set[str]]:
    """Indexes parsed verdicts and unique PeerVerdictTelemetry session IDs (fail-closed)."""
    from ._peer_models import PeerVerdictTelemetry, parse_verdict_from_md  # noqa: PLC0415

    parsed: list[tuple[Path, Any]] = []
    by_sid: dict[str, tuple[Any, Any]] = {}
    seen_sids: set[str] = set()
    ambiguous_sids: set[str] = set()
    for md_path in sorted(peer_exchange_dir.glob("*.md"), key=lambda p: (p.stem, p.name)):
        if not md_path.name.startswith(_VERDICT_SCAN_PREFIXES):
            continue
        try:
            text = md_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        verdict = parse_verdict_from_md(text)
        if verdict is None:
            continue
        parsed.append((md_path, verdict))
        if isinstance(verdict.telemetry, PeerVerdictTelemetry):
            sid = (verdict.telemetry.session_id or "").strip()
            if sid and sid.lower() != "none":
                if sid in seen_sids:
                    ambiguous_sids.add(sid)
                    by_sid.pop(sid, None)
                else:
                    seen_sids.add(sid)
                    env = prompts.get(verdict.request_id)
                    if env is not None:
                        by_sid[sid] = (verdict, env)
    return parsed, by_sid, ambiguous_sids


def _verify_forked_lineage(
    leaf_sid: str,
    leaf_env: Any,
    leaf_ts: float,
    by_sid: dict[str, tuple[Any, Any]],
    ambiguous_sids: set[str],
    since_epoch: float | None,
    now_ts: float,
) -> bool:
    """Walks resume_session_id chain backwards to a valid fresh Post-Impl review root."""
    parent_sid = (getattr(leaf_env, "resume_session_id", None) or "").strip()
    child_ts = leaf_ts
    visited: set[str] = {leaf_sid}
    for _ in range(_MAX_LINEAGE_DEPTH):
        if not parent_sid or parent_sid in ambiguous_sids or parent_sid in visited:
            return False
        visited.add(parent_sid)
        node = by_sid.get(parent_sid)
        if node is None:
            return False
        p_verdict, p_env = node
        if p_verdict.verdict not in _POST_IMPL_ANCESTOR_VERDICTS:
            return False
        p_ts = _parse_valid_node_epoch(p_verdict, p_env, since_epoch, now_ts)
        if p_ts is None or p_ts > child_ts + _MAX_CLOCK_SKEW_SECONDS:
            return False
        next_sid = (getattr(p_env, "resume_session_id", None) or "").strip()
        is_root = not next_sid or next_sid.lower() == "new"
        if not _is_post_impl_node_allowed(p_env, is_forked=not is_root):
            return False
        if is_root:
            return True
        parent_sid = next_sid
        child_ts = p_ts
    return False


def _evaluate_verdict_candidate(
    md_path: Path,
    verdict: Any,
    prompts: dict[str, Any],
    since_epoch: float | None,
    *,
    by_sid: dict[str, tuple[Any, Any]],
    ambiguous_sids: set[str],
    now_ts: float,
    target_files_sha256: dict[str, str] | None = None,
    dirty_mtimes: dict[str, float] | None = None,
    clean_commit_epochs: dict[str, float] | None = None,
) -> tuple[float, dict[str, Any]] | None:
    """Evaluates one parsed verdict against Post-Impl fail-closed and lineage invariants."""
    from ._door_evidence import (  # noqa: PLC0415
        is_local_only_review,
        is_non_reasoning_review,
        verify_verdict_file_freshness,
    )

    if verdict.verdict not in _POST_IMPL_PASS_VERDICTS or any(
        c.blocking for c in verdict.conditions
    ):
        return None
    if (prompt_env := prompts.get(verdict.request_id)) is None:
        return None
    resume_sid = (getattr(prompt_env, "resume_session_id", None) or "").strip()
    is_forked = bool(resume_sid and resume_sid.lower() != "new")
    sid = _extract_valid_telemetry_sid(verdict, prompt_env, is_forked=is_forked)
    ts_epoch = _parse_valid_node_epoch(verdict, prompt_env, since_epoch, now_ts)
    if sid is None or sid in ambiguous_sids or ts_epoch is None:
        return None
    if not verify_verdict_file_freshness(
        verdict,
        ts_epoch,
        target_hashes=target_files_sha256,
        dirty_mtimes=dirty_mtimes,
        clean_commit_epochs=clean_commit_epochs,
    ):
        return None
    if is_forked and not _verify_forked_lineage(
        sid, prompt_env, ts_epoch, by_sid, ambiguous_sids, since_epoch, now_ts
    ):
        return None
    from ._peer_failover import is_same_family_model  # noqa: PLC0415

    raw_ts = verdict.timestamp or prompt_env.timestamp
    primary_model = str(getattr(verdict.telemetry, "primary_model", "") or "").strip() or None
    same_family = any(c.id == "COND-SAME-FAMILY-REVIEW" for c in verdict.conditions) or bool(
        primary_model and is_same_family_model(primary_model)
    )
    return ts_epoch, {
        "valid": True,
        "matched_file": md_path.name,
        "request_id": verdict.request_id,
        "verdict": verdict.verdict,
        "session_id": sid,
        "timestamp": raw_ts,
        "primary_model": primary_model,
        "same_family": same_family,
        "local_only_review": is_local_only_review(verdict),
        "non_reasoning_review": is_non_reasoning_review(verdict),
    }


def verify_post_impl_review_evidence(
    peer_exchange_dir: Path,
    *,
    since_epoch: float | None = None,
    target_files_sha256: dict[str, str] | None = None,
    dirty_mtimes: dict[str, float] | None = None,
    clean_commit_epochs: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Verifies local pre-live Post-Impl peer review evidence using fail-closed invariants."""
    if not peer_exchange_dir.is_dir():
        return {
            "valid": False,
            "reason": "peer_exchange directory missing",
            "matched_file": None,
            "session_id": None,
        }
    prompts = _index_prompt_envelopes(peer_exchange_dir)
    parsed, by_sid, ambiguous_sids = _index_verdicts_by_sid(peer_exchange_dir, prompts)
    now_ts = time.time()
    best: tuple[float, dict[str, Any]] | None = None
    for md_path, verdict in parsed:
        cand = _evaluate_verdict_candidate(
            md_path,
            verdict,
            prompts,
            since_epoch,
            by_sid=by_sid,
            ambiguous_sids=ambiguous_sids,
            now_ts=now_ts,
            target_files_sha256=target_files_sha256,
            dirty_mtimes=dirty_mtimes,
            clean_commit_epochs=clean_commit_epochs,
        )
        if cand is not None and (best is None or cand[0] > best[0]):
            best = cand
    if best is not None:
        return best[1]
    return {
        "valid": False,
        "reason": "No valid Post-Impl code_review/arch_audit verdict found",
        "matched_file": None,
        "session_id": None,
    }
