"""_door_snapshot.py - Tiered SHA-256 snapshotting and TOCTOU-safe post-review intersection."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any

DELETED_FILE_SENTINEL = "__DELETED__"
BULK_OVERFLOW_SENTINEL_KEY = "::bulk_overflow::"
TOCTOU_MODIFIED_SENTINEL = "__TOCTOU_MODIFIED__"
MAX_REVIEWED_FILES_SNAPSHOT = 64
MAX_HASHED_FILE_BYTES = 16 * 1024 * 1024
_POST_IMPL_SNAPSHOT_PROFILES: frozenset[str] = frozenset({"code_review", "arch_audit"})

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
_BULK_DATA_TABULAR_SUFFIXES: tuple[str, ...] = (".csv", ".tsv")
_BULK_DATA_CORPUS_SUFFIXES: tuple[str, ...] = (".json", ".yaml", ".yml", ".txt", ".html")
_BULK_DATA_CORPUS_PREFIXES: tuple[str, ...] = (
    "legal_docs/",
    "corpus/",
    "datasets/",
    ".md/reports/",
)


def _normalize_review_rel_lower(rel: str) -> str:
    """Normalize a review path to lowercased POSIX form for case-insensitive tier checks."""
    return rel.strip().replace("\\", "/").lstrip("/").lower()


def _is_test_review_path(rel: str) -> bool:
    """Return True when rel identifies a unit/integration test file (case-insensitive)."""
    norm = _normalize_review_rel_lower(rel)
    if not norm:
        return False
    if "/test/" in f"/{norm}" or "/tests/" in f"/{norm}":
        return True
    name = PurePosixPath(norm).name
    return (
        name.startswith("test_")
        or name.endswith(_AUTH_TEST_FILE_SUFFIXES)
        or name.endswith(_NON_PROD_EXTRA_TEST_SUFFIXES)
    )


def _is_bulk_doc_or_asset_path(rel: str) -> bool:
    """Return True for non-test docs, binary assets, or bulk corpus data eligible for overflow."""
    norm = _normalize_review_rel_lower(rel)
    if not norm or _is_test_review_path(norm):
        return False
    if (
        norm.endswith(".md")
        or norm.endswith(_NON_PROD_BINARY_SUFFIXES)
        or norm.endswith(_BULK_DATA_TABULAR_SUFFIXES)
    ):
        return True
    return norm.startswith(_BULK_DATA_CORPUS_PREFIXES) and norm.endswith(_BULK_DATA_CORPUS_SUFFIXES)


def _is_non_production_review_path(rel: str) -> bool:
    """Return True for docs, tests, or binary/image assets exempt from no_tools coverage blocking."""
    norm = _normalize_review_rel_lower(rel)
    if not norm or norm.endswith(".md") or norm.endswith(_NON_PROD_BINARY_SUFFIXES):
        return True
    return _is_test_review_path(norm)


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


def _hash_candidate_entry(
    root_dir: Path,
    rel: str,
    deleted_set: set[str],
) -> tuple[str | None, bool]:
    """Hash a single candidate path or classify deletion; returns (value_or_none, failed)."""
    from . import _door_evidence as _de  # noqa: PLC0415

    full = root_dir / rel
    if full.is_file():
        digest, too_big = _de._sha256_file_bounded(full)
        if too_big or digest is None:
            return None, True
        return digest, False
    if rel in deleted_set or _de._git_path_in_history_or_index(root_dir, rel):
        return DELETED_FILE_SENTINEL, False
    return None, False


def _snapshot_bulk_candidates(
    root_dir: Path,
    all_candidates: set[str],
    declared: set[str],
    deleted_set: set[str],
    max_files: int,
) -> dict[str, str] | None:
    """Prioritize Tier 1-3 paths inside max_files and fill Tier 4 overflow docs/assets."""
    must_cover = {p for p in all_candidates if p in declared or not _is_bulk_doc_or_asset_path(p)}
    if len(must_cover) > max_files:
        return None
    hashes: dict[str, str] = {}
    for rel in sorted(must_cover):
        val, failed = _hash_candidate_entry(root_dir, rel, deleted_set)
        if failed:
            return None
        if val is not None:
            hashes[rel] = val
    for rel in sorted(all_candidates - must_cover):
        if len(hashes) >= max_files:
            break
        val, failed = _hash_candidate_entry(root_dir, rel, deleted_set)
        if not failed and val is not None:
            hashes[rel] = val
    hashes[BULK_OVERFLOW_SENTINEL_KEY] = "1"
    return hashes


def snapshot_reviewed_files_sha256(
    root_dir: Path | None,
    *,
    extra_rel_paths: Sequence[str] = (),
    max_files: int = MAX_REVIEWED_FILES_SNAPSHOT,
) -> dict[str, str] | None:
    """Capture deterministic SHA-256 map of dirty, upstream-diff, and declared review paths."""
    from . import _door_evidence as _de  # noqa: PLC0415

    if root_dir is None:
        return None
    status = _de._load_dirty_status(root_dir)
    if status is None or not status[0]:
        return None
    _, dirty, dirty_del = status
    upstream_res = _de._collect_upstream_diff_paths(root_dir)
    if upstream_res is None:
        return None
    diff_paths, diff_del = upstream_res
    deleted_set = dirty_del | diff_del
    dirty_or_diff = {p for p in (dirty | diff_paths) if not _de._is_peer_exchange_artifact(p)}
    declared = {
        rel
        for raw in extra_rel_paths
        if (rel := _de._normalize_safe_rel_path(root_dir, raw))
        and not _de._is_peer_exchange_artifact(rel)
    }
    all_candidates = dirty_or_diff | declared
    if len(all_candidates) > max_files:
        return _snapshot_bulk_candidates(root_dir, all_candidates, declared, deleted_set, max_files)
    hashes: dict[str, str] = {}
    for rel in sorted(all_candidates):
        val, failed = _hash_candidate_entry(root_dir, rel, deleted_set)
        if failed:
            return None
        if val is not None:
            hashes[rel] = val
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
    covered = {
        k: v
        for k, v in intersected.items()
        if k == BULK_OVERFLOW_SENTINEL_KEY or v == TOCTOU_MODIFIED_SENTINEL or k in norm_body
    }
    omitted_prod = [
        k
        for k in sorted(pre_sha)
        if k != BULK_OVERFLOW_SENTINEL_KEY
        and k not in covered
        and not _is_non_production_review_path(k)
        and not _is_bulk_doc_or_asset_path(k)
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


def _intersect_pre_and_post_sha(
    pre_sha: dict[str, str],
    post_sha: dict[str, str] | None,
) -> dict[str, str]:
    """Intersect pre/post snapshots, never downgrading a valid pre_sha back to None."""
    if post_sha is None:
        return {k: TOCTOU_MODIFIED_SENTINEL for k in pre_sha if k != BULK_OVERFLOW_SENTINEL_KEY}
    if BULK_OVERFLOW_SENTINEL_KEY in pre_sha:
        intersected: dict[str, str] = {BULK_OVERFLOW_SENTINEL_KEY: "1"}
        for k, v in pre_sha.items():
            if k == BULK_OVERFLOW_SENTINEL_KEY:
                continue
            intersected[k] = v if post_sha.get(k) == v else TOCTOU_MODIFIED_SENTINEL
        return intersected
    return {k: v for k, v in pre_sha.items() if post_sha.get(k) == v}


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
    intersected = _intersect_pre_and_post_sha(pre_sha, post_sha)
    if bool(verdict_ctx.get("no_tools", False)) and pre_sha:
        intersected = _apply_no_tools_coverage_guard(
            verdict, pre_sha, intersected, content or "", verdict_ctx.get("effective_profile"), env
        )
    verdict.reviewed_files_sha256 = intersected
