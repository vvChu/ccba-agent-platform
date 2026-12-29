"""_peer_sync.py - Peer exchange directory scanning, queue computation, and status rendering (ADR-0063)."""

from __future__ import annotations

import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock
from ._peer_models import (
    FileChange,
    _registry_timestamp,
    _sort_key_latest_exchange,
    parse_envelope_from_md,
    parse_verdict_from_md,
)
from ._peer_telemetry import (
    _VERDICT_FILE_PREFIXES,
    _aggregate_registry_telemetry,
    _build_latest_verdict,
    _format_peer_auditor_name,
    _is_stale_prompt,
)

PENDING_QUEUE_TTL_SECONDS = 86_400.0


def classify_file_role(path: Path) -> str:
    """Classifies the role of a peer exchange file based on naming conventions."""
    name = path.name
    if (
        name in ("grok_live_summary.md", "status.json", "PEER_HANDSHAKE.md", "README.md")
        or name.endswith(".lock")
        or name.endswith(".gate.md")
        or name.startswith(".")
    ):
        return "AUXILIARY"
    if name.startswith("grok_request_antigravity_"):
        return "GROK_REQUEST"
    if name.startswith("antigravity_response_"):
        return "ANTIGRAVITY_RESPONSE"
    if name.startswith("prompt_grok_") or name.startswith("prompt_") or name.endswith("_prompt.md"):
        return "PROMPT_TO_GROK"
    if name.startswith("grok_implementation_") or name.startswith("grok_implement_"):
        return "GROK_IMPLEMENTATION"
    if name.startswith(("peer_review_", "peer_consultation_")):
        return "GROK_RESPONSE"
    if name.startswith(_VERDICT_FILE_PREFIXES):
        return "GROK_RESPONSE"
    return "AUXILIARY"


def load_cache(cache_file: Path) -> dict[str, str]:
    """Loads SHA-256 hash cache from disk using FileMutexLock."""
    if not cache_file.exists():
        return {}
    lock_path = cache_file.with_name(f"{cache_file.name}.lock")
    try:
        with FileMutexLock(lock_path, timeout=5.0):
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_cache(cache_file: Path, cache: dict[str, str]) -> None:
    """Saves SHA-256 hash cache to disk atomically under FileMutexLock."""
    from . import peer as _peer_mod

    lock_path = cache_file.with_name(f"{cache_file.name}.lock")
    with FileMutexLock(lock_path, timeout=5.0):
        _peer_mod.atomic_write_text(cache_file, json.dumps(cache, indent=2))


def scan_peer_exchange(
    peer_exchange_dir: Path,
    cache: dict[str, str],
) -> tuple[list[FileChange], dict[str, str], dict[str, Any]]:
    """Scans peer_exchange directory, detects delta changes, and extracts metadata."""
    from . import peer as _peer_mod

    if not peer_exchange_dir.exists():
        return [], cache, {}

    new_cache = dict(cache)
    changes: list[FileChange] = []
    registry: dict[str, dict[str, Any]] = {}

    for entry in sorted(os.scandir(peer_exchange_dir), key=lambda e: e.name):
        if not entry.is_file() or not entry.name.endswith(".md"):
            continue
        path = Path(entry.path)
        role = classify_file_role(path)
        if role == "AUXILIARY":
            continue

        content, digest = _peer_mod.safe_read_and_hash(path)
        if not content or not digest:
            continue

        envelope = parse_envelope_from_md(content, prompt_path=path)
        verdict = (
            None if role in ("PROMPT_TO_GROK", "GROK_REQUEST") else parse_verdict_from_md(content)
        )
        registry[entry.name] = {
            "role": role,
            "path": path,
            "mtime": entry.stat().st_mtime,
            "timestamp": _registry_timestamp(envelope, verdict),
            "envelope": envelope,
            "verdict": verdict,
            "sha256": digest,
        }

        if cache.get(entry.name) != digest:
            changes.append(FileChange(path, role, digest, envelope, verdict))
            new_cache[entry.name] = digest

    return changes, new_cache, registry


def compute_pending_queues(
    registry: dict[str, dict[str, Any]],
    *,
    now_ts: float | None = None,
    max_age_seconds: float = PENDING_QUEUE_TTL_SECONDS,
    stale_dropped_out: list[str] | None = None,
) -> tuple[list[str], list[str]]:
    """Matches request_ids or fresher output_path verdicts to identify unanswered prompts."""
    answered_ids: set[str] = set()
    grok_verdict_mtimes: dict[str, float] = {}
    for name, item in registry.items():
        if item["role"] in ("GROK_RESPONSE", "GROK_IMPLEMENTATION") and item["verdict"]:
            answered_ids.add(item["verdict"].request_id)
            grok_verdict_mtimes[name] = float(item.get("mtime", 0.0))
        elif item["role"] == "ANTIGRAVITY_RESPONSE" and item["verdict"]:
            answered_ids.add(item["verdict"].request_id)

    ref_ts = (
        now_ts
        if now_ts is not None
        else max((float(i.get("mtime", 0.0)) for i in registry.values()), default=0.0)
    )
    from ._peer_session_discovery import collect_superseded_prompt_names  # noqa: PLC0415

    superseded = collect_superseded_prompt_names(registry)
    pending_grok: list[str] = []
    pending_anti: list[str] = []
    for name, item in registry.items():
        env = item.get("envelope")
        if item["role"] == "PROMPT_TO_GROK" and env:
            out_name = Path(env.output_path).name if env.output_path else ""
            stem = name.removeprefix("prompt_grok_").removeprefix("prompt_").removesuffix(".md")
            cand_outs = {out_name, *(f"{pfx}{stem}.md" for pfx in _VERDICT_FILE_PREFIXES)} - {""}
            is_fresher_out = any(
                c in grok_verdict_mtimes and grok_verdict_mtimes[c] >= float(item.get("mtime", 0.0))
                for c in cand_outs
            )
            if env.request_id not in answered_ids and not is_fresher_out:
                if name in superseded or _is_stale_prompt(item, env, ref_ts, max_age_seconds):
                    if stale_dropped_out is not None:
                        stale_dropped_out.append(name)
                else:
                    pending_grok.append(name)
        elif item["role"] == "GROK_REQUEST" and env and env.request_id not in answered_ids:
            if _is_stale_prompt(item, env, ref_ts, max_age_seconds):
                if stale_dropped_out is not None:
                    stale_dropped_out.append(name)
            else:
                pending_anti.append(name)
    return pending_anti, pending_grok


def update_status_json(
    status_file: Path,
    registry: dict[str, dict[str, Any]],
    pending_anti: list[str],
    pending_grok: list[str],
    stale_dropped: int = 0,
    *,
    active_model: str | None = None,
) -> None:
    """Updates status.json with latest state and verdicts protected by FileMutexLock."""
    from . import peer as _peer_mod

    tz = datetime.timezone(datetime.timedelta(hours=7))
    now_iso = datetime.datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")
    total_tokens, total_cost_usd, by_model = _aggregate_registry_telemetry(registry)
    latest_verdict = _build_latest_verdict(registry)
    resp_roles = ("GROK_RESPONSE", "GROK_IMPLEMENTATION")
    status_data = {
        "timestamp": now_iso,
        "peers": {
            "antigravity": {
                "name": "Antigravity (Pair Architect & Builder)",
                "status": "waiting_for_grok" if pending_grok else "idle",
                "pending_requests": len(pending_anti),
                "latest_request": pending_grok[-1] if pending_grok else None,
            },
            "grok": {
                "name": _format_peer_auditor_name(
                    latest_verdict, active_model=active_model if pending_grok else None
                ),
                "status": "in_progress" if pending_grok else "idle",
                "pending_requests": len(pending_grok),
                "latest_verdict": latest_verdict,
            },
        },
        "exchange_stats": {
            "total_prompts": sum(1 for i in registry.values() if i["role"] == "PROMPT_TO_GROK"),
            "total_responses": sum(1 for i in registry.values() if i["role"] in resp_roles),
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost_usd, 4),
            "by_model": by_model,
            "pending_antigravity": pending_anti,
            "pending_grok": pending_grok,
            "stale_prompts_dropped": stale_dropped,
        },
    }
    lock_path = status_file.with_name(f"{status_file.name}.lock")
    payload = json.dumps(status_data, indent=2, ensure_ascii=False)
    with FileMutexLock(lock_path, timeout=5.0):
        _peer_mod.atomic_write_text(status_file, payload)


def update_live_summary(
    summary_file: Path,
    registry: dict[str, dict[str, Any]],
    pending_anti: list[str],
    pending_grok: list[str],
) -> None:
    """Renders a concise, lightweight summary (< 5 KB) to grok_live_summary.md."""
    from . import peer as _peer_mod

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    resp_roles = ("GROK_RESPONSE", "GROK_IMPLEMENTATION")
    resps = [i for i in registry.values() if i["role"] in resp_roles and i["verdict"]]
    resps.sort(key=_sort_key_latest_exchange, reverse=True)

    lines = [
        "# ⚡ Grok & Antigravity Live Peer Summary\n",
        f"> **Thời điểm cập nhật**: `{now_iso}` | **Cơ chế**: Delta SHA-256 Bridge (ADR-0063)\n\n",
        "## 1. Trạng Thái Vận Hành\n",
        f"- **Antigravity**: `{'waiting_for_grok' if pending_grok else 'idle'}` (Đang chờ Grok: {len(pending_grok)} requests)",
        f"- **Grok**: `{'in_progress' if pending_grok else 'idle'}` (Đang chờ Antigravity: {len(pending_anti)} requests)\n\n",
        "## 2. Hàng Đợi Đang Chờ (Pending Queue)\n",
        "### ⏳ Grok cần xử lý:" if pending_grok else "### ✅ Grok: Không có yêu cầu tồn đọng.",
    ]
    lines.extend(f"- `{p}`" for p in pending_grok[:5])
    if pending_anti:
        lines.append("\n### ⏳ Antigravity cần xử lý:")
        lines.extend(f"- `{p}`" for p in pending_anti[:5])
    lines.extend(
        [
            "\n## 3. Phán Quyết Gần Nhất (Recent Verdicts)\n",
            "| Tệp Phản Hồi | Phán Quyết (Verdict) | Điều Kiện | Tóm Tắt |",
            "|---|:---:|:---:|---|",
        ]
    )
    for item in resps[:8]:
        v = item["verdict"]
        lines.append(
            f"| `{item['path'].name}` | **`{v.verdict}`** | {len(v.conditions)} | {v.summary[:50]}... |"
        )
    lock_path = summary_file.with_name(f"{summary_file.name}.lock")
    with FileMutexLock(lock_path, timeout=5.0):
        _peer_mod.atomic_write_text(summary_file, "\n".join(lines) + "\n")


def resolve_explicit_workspace_root(root_arg: str | Path | None) -> Path | None:
    """Validates and resolves an explicit --root directory argument, failing closed if invalid."""
    if root_arg is None or not str(root_arg).strip():
        return None
    root_path = Path(root_arg).expanduser().resolve()
    if not root_path.is_dir():
        raise ValueError(f"Workspace root not found or not a directory: {root_path}")
    return root_path


def resolve_path_against_root(raw_path: str | Path, root_path: Path | None) -> Path:
    """Resolves a CLI path relative to root_path when not already absolute."""
    p = Path(raw_path).expanduser()
    if p.is_absolute() or root_path is None:
        return p.resolve()
    return (root_path / p).resolve()


def infer_workspace_root_from_prompt(prompt_path: Path) -> Path | None:
    """Infers workspace root when prompt_path resides in <repo>/.md/peer_exchange/."""
    resolved = prompt_path.resolve()
    if resolved.parent.name == "peer_exchange" and resolved.parent.parent.name == ".md":
        candidate = resolved.parent.parent.parent
        return candidate if candidate.is_dir() else None
    return None


def resolve_peer_cli_paths(
    prompt_file: str,
    output_file: str | None,
    root_arg: str | None,
    patch_file: str | None = None,
) -> tuple[Path, Path | None, Path | None, Path | None]:
    """Validates --root and resolves prompt, output, patch paths and effective workspace root."""
    explicit_root = resolve_explicit_workspace_root(root_arg)
    prompt_path = resolve_path_against_root(prompt_file, explicit_root)
    output_path = resolve_path_against_root(output_file, explicit_root) if output_file else None
    patch_path = resolve_path_against_root(patch_file, explicit_root) if patch_file else None
    effective_root = explicit_root or infer_workspace_root_from_prompt(prompt_path)
    return prompt_path, output_path, patch_path, effective_root


def resolve_main_worktree_root(workspace_root: Path) -> Path | None:
    """Detects a linked git worktree via pure-stdlib .git/commondir and returns main repo root."""
    ws = workspace_root.resolve()
    dot_git = ws / ".git"
    if not dot_git.is_file():
        return None
    try:
        lines = dot_git.read_text(encoding="utf-8").splitlines()
        first = next((ln.strip() for ln in lines if ln.strip()), "")
        if not first.lower().startswith("gitdir:"):
            return None
        raw_gitdir = first.split(":", 1)[1].strip()
        gitdir = Path(raw_gitdir)
        gitdir = (ws / gitdir).resolve() if not gitdir.is_absolute() else gitdir.resolve()
        commondir_file = gitdir / "commondir"
        if not commondir_file.is_file():
            return None
        raw_common = commondir_file.read_text(encoding="utf-8").strip()
        common_path = Path(raw_common)
        main_git_dir = (
            (gitdir / common_path).resolve()
            if not common_path.is_absolute()
            else common_path.resolve()
        )
    except (OSError, UnicodeDecodeError):
        return None
    if main_git_dir.name != ".git" or not (main_git_dir / "worktrees").is_dir():
        return None
    main_root = main_git_dir.parent.resolve()
    return main_root if main_root.is_dir() and main_root != ws else None


def mirror_worktree_peer_artifacts(
    workspace_root: Path | None, prompt_path: Path, output_file: Path
) -> Path | None:
    """Best-effort atomic mirror of worktree peer artifacts to the main repo .md/peer_exchange/."""
    if workspace_root is None:
        return None
    ws = workspace_root.resolve()
    main_root = resolve_main_worktree_root(ws)
    if main_root is None:
        return None
    wt_exchange = (ws / ".md" / "peer_exchange").resolve()
    if prompt_path.resolve().parent != wt_exchange:
        return None
    main_exchange = (main_root / ".md" / "peer_exchange").resolve()
    if not main_exchange.is_relative_to(main_root):
        return None
    try:
        from . import peer as _peer_mod

        main_exchange.mkdir(parents=True, exist_ok=True)
        with FileMutexLock(main_exchange / ".mirror.lock", timeout=10.0):
            sources = [p for p in (prompt_path,) if p.is_file()]
            if output_file.is_file() and output_file.resolve().parent == wt_exchange:
                sources.append(output_file)
            for src in sources:
                dest = main_exchange / src.name
                if src.resolve() != dest.resolve():
                    _peer_mod.atomic_write_bytes(dest, src.read_bytes())
            _peer_mod._sync_if_peer_exchange_dir(main_exchange)
        return main_exchange
    except OSError as exc:
        sys.stderr.write(
            f"[WARN] Failed to mirror worktree peer artifacts to {main_exchange}: {exc}\n"
        )
        return None


def format_peer_summary_lines(
    verdict: Any,
    sess_id: str,
    actual_model: str,
    expected_primary: str,
) -> list[str]:
    """Formats [PEER-SUMMARY] and optional [TRIAGE-GATE §20.3] reminder lines."""
    from ._peer_failover import format_summary_model_suffix

    conditions = list(getattr(verdict, "conditions", None) or [])
    blocking_count = sum(1 for c in conditions if c.blocking)
    advisory_count = len(conditions) - blocking_count
    suffix = format_summary_model_suffix(actual_model, expected_primary)
    lines = [
        f"[PEER-SUMMARY] Verdict: {verdict.verdict} | Risk: {verdict.risk_score} | "
        f"Blocking Conditions: {blocking_count} | Session ID: {sess_id} | "
        f"Advisory Conditions: {advisory_count}{suffix}"
    ]
    if conditions:
        lines.append(
            f"[TRIAGE-GATE §20.3] {blocking_count} blocking + {advisory_count} advisory "
            "condition(s) — verify each condition via read_file/grep and record "
            "[ADOPT_AS_IS] / [ADOPT_ADAPTED] / [REBUT_WITH_EVIDENCE] with file:line "
            "before finalizing plan or signoff_diff."
        )
    return lines
