"""_peer_prompt_context.py - Deterministic bounded diff and anchor-excerpt context injection."""

from __future__ import annotations

import ast
import os
import re
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from ._door_evidence import (
    _is_git_work_tree,
    _is_non_production_review_path,
    _normalize_safe_rel_path,
    _strip_frontmatter_body,
    resolve_git_base_ref,
)
from ._parameter_cleanliness import _run_git_ro
from ._peer_profiles import inject_turn_budget_guidance
from ._peer_refusal_guard import DEFAULT_LOCAL_PROMPT_MAX_BYTES, is_excluded_peer_artifact_path

DEFAULT_DIFF_BUDGET_BYTES = 24_576
DEFAULT_SUMMARY_HEADER_MAX_BYTES = 2_048
DEFAULT_ANCHOR_BUDGET_BYTES = 12_288
DEFAULT_ANCHOR_MAX_WINDOW_LINES = 40
DEFAULT_ANCHOR_RADIUS_LINES = 10
DEFAULT_PLAN_EXISTING_CODE_LIMIT_BYTES = 2_048
DEFAULT_MAX_UNTRACKED_FILES = 32
DEFAULT_MAX_UNTRACKED_FILE_BYTES = 1_048_576
_LOCAL_PROMPT_MARGIN_BYTES = 1_024
_ANCHOR_RE = re.compile(
    r"([\w./-]+\.(?:py|md|yml|yaml|toml|json|sh|ts|tsx|js))(?:#L|:L?)(\d+)(?:-L?(\d+))?"
)
_FENCED_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
_DIFF_EXCLUDED_PATHSPECS: tuple[str, ...] = (
    ":(exclude).md/peer_exchange",
    ":(exclude)docs/index.html",
    ":(exclude)uv.lock",
    ":(exclude)*.lock",
    ":(exclude)*package-lock.json",
    ":(exclude)*pnpm-lock.yaml",
    ":(exclude)*.min.js",
    ":(exclude)*.min.css",
    ":(exclude)*.map",
)
_SECRET_EXACT_NAMES: frozenset[str] = frozenset(
    {".env", "id_rsa", "id_ed25519", "credentials.json", ".netrc", ".npmrc", ".pypirc"}
)
_SECRET_SUFFIXES: tuple[str, ...] = (".env", ".pem", ".key", ".pfx", ".p12")


def is_auto_context_enabled() -> bool:
    """Return False when CCBA_PEER_AUTO_CONTEXT disables automatic context injection."""
    return os.getenv("CCBA_PEER_AUTO_CONTEXT", "").strip().lower() not in {
        "0",
        "false",
        "no",
        "off",
    }


def _load_maskara_redactor() -> Any | None:
    """Import ccba_maskara.redact_secrets_and_pii, returning None if unavailable (fail-closed)."""
    try:
        from ccba_maskara import redact_secrets_and_pii
    except Exception:
        return None
    return redact_secrets_and_pii


def _redact_fail_closed(redactor: Any, text: str) -> str | None:
    """Redact secrets and PII via Maskara, returning None on any redaction error."""
    try:
        return str(redactor(text, dialect="bracket_suffix"))
    except Exception:
        return None


def _is_secret_denied_path(rel: str) -> bool:
    """Return True for case-folded secret/credential filenames never to inline or nudge."""
    norm = str(rel or "").strip().replace("\\", "/")
    name = PurePosixPath(norm).name.lower()
    if name in _SECRET_EXACT_NAMES:
        return True
    if name.startswith((".env.", "id_rsa.", "id_ed25519.")):
        return True
    return name.endswith(_SECRET_SUFFIXES)


def _is_excluded_diff_path(rel: str) -> bool:
    """Return True for peer-exchange artifacts, lockfiles, docs/index.html, and minified assets."""
    return is_excluded_peer_artifact_path(rel)


def _unquote_git_path(token: str) -> str:
    """Decode a possibly C-style double-quoted git diff path token safely."""
    tok = token.strip()
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        try:
            decoded = ast.literal_eval(tok)
            if isinstance(decoded, str):
                return decoded
        except (ValueError, SyntaxError):
            return tok[1:-1]
    return tok


def _strip_diff_prefix(path_str: str) -> str:
    """Strip leading a/ or b/ prefix added by git unified diff headers."""
    if path_str.startswith(("a/", "b/")):
        return path_str[2:]
    return path_str


def _extract_patch_path_and_flags(ws_root: Path, chunk: str) -> tuple[str | None, bool]:
    """Extract normalized repo-relative path and binary flag from a single git diff chunk."""
    is_binary = False
    rename_to: str | None = None
    plus_path: str | None = None
    minus_path: str | None = None
    header_path: str | None = None
    lines = chunk.splitlines()
    if lines and lines[0].startswith("diff --git "):
        parts = re.findall(r'"(?:\\.|[^"\\])*"|\S+', lines[0][len("diff --git ") :])
        if len(parts) >= 2:
            header_path = _strip_diff_prefix(_unquote_git_path(parts[-1]))
    for line in lines[1:]:
        if line.startswith("@@"):
            break
        if line.startswith("GIT binary patch") or (
            line.startswith("Binary files ") and line.endswith(" differ")
        ):
            is_binary = True
        elif line.startswith("rename to "):
            rename_to = _unquote_git_path(line[len("rename to ") :])
        elif line.startswith("+++ "):
            raw_p = _unquote_git_path(line[4:])
            if raw_p != "/dev/null":
                plus_path = _strip_diff_prefix(raw_p)
        elif line.startswith("--- "):
            raw_m = _unquote_git_path(line[4:])
            if raw_m != "/dev/null":
                minus_path = _strip_diff_prefix(raw_m)
    chosen = rename_to or plus_path or minus_path or header_path
    return (_normalize_safe_rel_path(ws_root, chosen) if chosen else None), is_binary


def _split_git_diff_chunks(diff_text: str) -> list[str]:
    """Split git unified diff stdout into per-file patch chunks preserving headers."""
    chunks: list[str] = []
    cur: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("diff --git ") and cur:
            chunks.append("\n".join(cur))
            cur = [line]
        elif cur or line.startswith("diff --git "):
            cur.append(line)
    if cur:
        chunks.append("\n".join(cur))
    return chunks


def _is_safe_non_secret_regular_file(ws_root: Path, rel: str) -> bool:
    """Return True iff ws_root/rel is a non-symlink regular file whose resolved path is not secret."""
    path = ws_root / rel
    try:
        if path.is_symlink() or not path.is_file():
            return False
        res_rel = path.resolve().relative_to(ws_root.resolve()).as_posix()
    except (OSError, ValueError):
        return False
    return not _is_secret_denied_path(res_rel)


def _build_untracked_patch(ws_root: Path, rel: str) -> tuple[str | None, bool]:
    """Build a synthetic unified diff patch for an untracked text file, or mark binary/oversized."""
    path = ws_root / rel
    if not _is_safe_non_secret_regular_file(ws_root, rel):
        return None, True
    try:
        if path.stat().st_size > DEFAULT_MAX_UNTRACKED_FILE_BYTES:
            return None, True
        raw_bytes = path.read_bytes()
    except OSError:
        return None, True
    if b"\x00" in raw_bytes[:8_192]:
        return None, True
    text = raw_bytes.decode("utf-8", errors="replace")
    body_lines = text.splitlines()
    hunk_lines = [f"+{ln}" for ln in body_lines]
    header = (
        f"diff --git a/{rel} b/{rel}\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        f"+++ b/{rel}\n"
        f"@@ -0,0 +1,{len(body_lines)} @@\n"
    )
    return header + "\n".join(hunk_lines), False


def _collect_diff_entries(
    ws_root: Path,
    diff_out: str,
    untracked_z: str,
    *,
    target_set: frozenset[str] = frozenset(),
) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[str], list[str], int]:
    """Classify tracked and untracked patches into prod/non-prod lists and omitted/withheld counts."""
    prod: list[tuple[str, str]] = []
    non_prod: list[tuple[str, str]] = []
    omitted_prod: list[str] = []
    omitted_non_prod: list[str] = []
    withheld_prod = 0
    seen: set[str] = set()
    for chunk in _split_git_diff_chunks(diff_out):
        rel, is_bin = _extract_patch_path_and_flags(ws_root, chunk)
        if not rel or _is_excluded_diff_path(rel):
            continue
        seen.add(rel)
        is_non_prod = _is_non_production_review_path(rel)
        if _is_secret_denied_path(rel) or is_bin:
            if not is_non_prod:
                withheld_prod += 1
            continue
        (non_prod if is_non_prod else prod).append((rel, chunk))
    untracked_items = [tok for tok in untracked_z.split("\x00") if tok]
    valid_untracked: list[str] = []
    for raw_u in sorted(untracked_items):
        rel = _normalize_safe_rel_path(ws_root, raw_u)
        if not rel or rel in seen or _is_excluded_diff_path(rel):
            continue
        if _is_secret_denied_path(rel):
            if not _is_non_production_review_path(rel):
                withheld_prod += 1
            continue
        valid_untracked.append(rel)
    valid_untracked.sort(key=lambda r: (0 if r in target_set else 1, r))
    for rel in valid_untracked[DEFAULT_MAX_UNTRACKED_FILES:]:
        (omitted_non_prod if _is_non_production_review_path(rel) else omitted_prod).append(rel)
    for rel in valid_untracked[:DEFAULT_MAX_UNTRACKED_FILES]:
        is_non_prod = _is_non_production_review_path(rel)
        patch, is_bin = _build_untracked_patch(ws_root, rel)
        if is_bin or patch is None:
            if not is_non_prod:
                withheld_prod += 1
            continue
        (non_prod if is_non_prod else prod).append((rel, patch))
    prod.sort(key=lambda item: item[0])
    non_prod.sort(key=lambda item: item[0])
    return prod, non_prod, omitted_prod, omitted_non_prod, withheld_prod


def _render_omitted_trailer(omitted_all: list[str], remaining_bytes: int) -> str:
    """Format [OMITTED FROM INLINE DIFF] trailer truncated to fit within remaining_bytes."""
    if not omitted_all or remaining_bytes <= 0:
        return ""
    heading = "[OMITTED FROM INLINE DIFF — use read_file if needed]"
    lines: list[str] = [heading]
    used = len(heading.encode("utf-8"))
    for idx, rel in enumerate(omitted_all):
        line = f"- {rel}"
        leftover = len(omitted_all) - idx - 1
        reserve = len(f"\n... (+{leftover} more omitted)".encode()) if leftover > 0 else 0
        line_bytes = len(f"\n{line}".encode())
        if used + line_bytes + reserve <= remaining_bytes:
            lines.append(line)
            used += line_bytes
        else:
            more = f"... (+{len(omitted_all) - idx} more omitted)"
            if used + len(f"\n{more}".encode()) <= remaining_bytes:
                lines.append(more)
            break
    rendered = "\n".join(lines)
    return rendered if len(rendered.encode("utf-8")) <= remaining_bytes else ""


def _assemble_diff_block(
    header: str, included: list[str], omitted_all: list[str], budget_bytes: int
) -> str | None:
    """Assemble header + fenced diff + omitted trailer strictly within budget_bytes."""
    parts = [header]
    if included:
        parts.append("```diff\n" + "\n".join(included) + "\n```")
    base = "\n\n".join(parts)
    base_bytes = len(base.encode("utf-8"))
    if base_bytes > budget_bytes:
        return None
    if not omitted_all:
        return base
    trailer = _render_omitted_trailer(omitted_all, budget_bytes - base_bytes - 2)
    return f"{base}\n\n{trailer}" if trailer else base


def _render_diff_summary_header(summary_paths: list[str], budget_bytes: int) -> str:
    """Render [AUTO-INJECTED DIFF SUMMARY] capped within min(budget_bytes, 2048, ...)."""
    if not summary_paths or budget_bytes <= 0:
        return ""
    cap = min(budget_bytes, DEFAULT_SUMMARY_HEADER_MAX_BYTES, max(256, budget_bytes // 6))
    heading = "[AUTO-INJECTED DIFF SUMMARY]"
    used = len(heading.encode("utf-8"))
    if used > cap:
        return ""
    lines: list[str] = [heading]
    for idx, rel in enumerate(summary_paths):
        line = f"- {rel}"
        leftover = len(summary_paths) - idx - 1
        reserve = len(f"\n... (+{leftover} more files)".encode()) if leftover > 0 else 0
        line_bytes = len(f"\n{line}".encode())
        if used + line_bytes + reserve <= cap:
            lines.append(line)
            used += line_bytes
        else:
            more = f"... (+{len(summary_paths) - idx} more files)"
            if used + len(f"\n{more}".encode()) <= cap:
                lines.append(more)
            break
    rendered = "\n".join(lines)
    return rendered if len(rendered.encode("utf-8")) <= budget_bytes else ""


def _extract_prompt_target_set(raw_prompt: str, ws_root: Path) -> frozenset[str]:
    """Extract normalized repo-relative target_files set from prompt frontmatter."""
    from ._peer_models import parse_envelope_from_md  # noqa: PLC0415

    env = parse_envelope_from_md(raw_prompt)
    if env is None or not env.target_files:
        return frozenset()
    return frozenset(
        rel for raw in env.target_files if (rel := _normalize_safe_rel_path(ws_root, str(raw)))
    )


def _pack_tiered_diff_block(
    prod: list[tuple[str, str]],
    non_prod: list[tuple[str, str]],
    omitted_prod: list[str],
    omitted_non_prod: list[str],
    budget_bytes: int,
    *,
    target_set: frozenset[str] = frozenset(),
) -> tuple[str, list[str], list[str]]:
    """Pack prod patches first, then non-prod (only if zero prod omitted), strictly <= budget_bytes."""

    def _prio_key(p: str) -> tuple[int, str]:
        return (0 if p in target_set else 1, p)

    ord_prod = sorted(prod, key=lambda it: _prio_key(it[0]))
    ord_np = sorted(non_prod, key=lambda it: _prio_key(it[0]))
    summary_paths = sorted(
        {*(r for r, _ in ord_prod), *(r for r, _ in ord_np), *omitted_prod, *omitted_non_prod},
        key=_prio_key,
    )
    if not summary_paths:
        return "", omitted_prod, omitted_non_prod
    header = _render_diff_summary_header(summary_paths, budget_bytes)
    if not header:
        return (
            "",
            sorted({*(r for r, _ in prod), *omitted_prod}),
            sorted({*(r for r, _ in non_prod), *omitted_non_prod}),
        )
    included: list[str] = []
    om_prod = list(omitted_prod)
    om_non_prod = list(omitted_non_prod)
    all_items = [(False, r, p) for r, p in ord_prod] + [(True, r, p) for r, p in ord_np]
    for idx, (is_np, rel, patch) in enumerate(all_items):
        if is_np and om_prod:
            om_non_prod.append(rel)
            continue
        rem_paths = sorted(
            {*om_prod, *om_non_prod, *(r for _, r, _ in all_items[idx + 1 :])}, key=_prio_key
        )
        if _assemble_diff_block(header, [*included, patch], rem_paths, budget_bytes) is not None:
            included.append(patch)
        else:
            (om_non_prod if is_np else om_prod).append(rel)
    omitted_all = sorted({*om_prod, *om_non_prod}, key=_prio_key)
    final_block = _assemble_diff_block(header, included, omitted_all, budget_bytes)
    if final_block is None:
        return (
            "",
            sorted({*(r for r, _ in prod), *omitted_prod}),
            sorted({*(r for r, _ in non_prod), *omitted_non_prod}),
        )
    return final_block, sorted(set(om_prod)), sorted(set(om_non_prod))


def _resolve_merge_base_diff(ws_root: Path) -> tuple[str, str] | None:
    """Return (diff_out, untracked_z) from merge-base(target_ref, HEAD), or None on failure."""
    head_ok = _run_git_ro(
        ws_root, ("--no-optional-locks", "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    )
    if not head_ok or not head_ok.strip():
        return None
    target_ref = resolve_git_base_ref(ws_root)
    if not target_ref or target_ref == "HEAD":
        return None
    mb_raw = _run_git_ro(ws_root, ("--no-optional-locks", "merge-base", target_ref, "HEAD"))
    mb = (mb_raw or "").strip()
    if mb_raw is None or not mb:
        return None
    diff_out = _run_git_ro(
        ws_root,
        (
            "--no-optional-locks",
            "diff",
            "--no-ext-diff",
            "--no-color",
            "-U3",
            mb,
            "--",
            ".",
            *_DIFF_EXCLUDED_PATHSPECS,
        ),
    )
    untracked_z = _run_git_ro(
        ws_root, ("--no-optional-locks", "ls-files", "--others", "--exclude-standard", "-z")
    )
    if diff_out is None or untracked_z is None:
        return None
    return diff_out, untracked_z


def build_code_review_diff_context(
    raw_prompt: str,
    ws_root: Path,
    redactor: Any,
    *,
    budget_bytes: int = DEFAULT_DIFF_BUDGET_BYTES,
) -> tuple[str, int | None, str | None]:
    """Inject merge-base-to-working-tree diff with tiered max_turns for code_review."""
    body = _strip_frontmatter_body(raw_prompt)
    if (
        "```diff" in body
        or "\ndiff --git " in body
        or body.startswith("diff --git ")
        or not _is_git_work_tree(ws_root)
    ):
        return raw_prompt, None, None
    git_pair = _resolve_merge_base_diff(ws_root)
    if git_pair is None:
        return raw_prompt, None, None
    target_set = _extract_prompt_target_set(raw_prompt, ws_root)
    prod, non_prod, om_prod, om_non_prod, withheld_prod = _collect_diff_entries(
        ws_root, git_pair[0], git_pair[1], target_set=target_set
    )
    if not prod and not non_prod and not om_prod and not om_non_prod and withheld_prod == 0:
        return raw_prompt, None, None
    block, om_prod, om_non_prod = _pack_tiered_diff_block(
        prod, non_prod, om_prod, om_non_prod, max(0, budget_bytes), target_set=target_set
    )
    if not block:
        return raw_prompt, None, None
    redacted = _redact_fail_closed(redactor, block)
    if redacted is None:
        return raw_prompt, None, None
    if withheld_prod == 0 and not om_prod and not om_non_prod:
        suggested, mode = 5, "diff_complete"
    elif withheld_prod == 0 and not om_prod and om_non_prod:
        suggested, mode = 6, "diff_prod_complete"
    else:
        suggested, mode = None, "diff_partial"
    return f"{raw_prompt.rstrip()}\n\n{redacted}", suggested, mode


def _collect_merged_anchor_windows(
    body: str, ws_root: Path
) -> tuple[list[tuple[str, int, int]], int]:
    """Extract valid non-secret file:line anchors and merge overlapping line windows."""
    raw_windows: dict[str, list[tuple[int, int]]] = {}
    valid_count = 0
    for match in _ANCHOR_RE.finditer(body):
        rel = _normalize_safe_rel_path(ws_root, match.group(1))
        if (
            not rel
            or _is_secret_denied_path(rel)
            or not _is_safe_non_secret_regular_file(ws_root, rel)
        ):
            continue
        start_num = int(match.group(2))
        end_num = int(match.group(3)) if match.group(3) else None
        if start_num < 1:
            continue
        valid_count += 1
        lo = (
            max(1, min(start_num, end_num))
            if end_num is not None
            else max(1, start_num - DEFAULT_ANCHOR_RADIUS_LINES)
        )
        hi = (
            max(start_num, end_num)
            if end_num is not None
            else start_num + DEFAULT_ANCHOR_RADIUS_LINES
        )
        raw_windows.setdefault(rel, []).append((lo, hi))
    merged: list[tuple[str, int, int]] = []
    for rel in sorted(raw_windows):
        cur_lo, cur_hi = sorted(raw_windows[rel])[0]
        for lo, hi in sorted(raw_windows[rel])[1:]:
            if lo <= cur_hi + 1:
                cur_hi = max(cur_hi, hi)
            else:
                merged.append((rel, cur_lo, cur_hi))
                cur_lo, cur_hi = lo, hi
        merged.append((rel, cur_lo, cur_hi))
    return merged, valid_count


def _format_anchor_excerpt(
    ws_root: Path, rel: str, lo: int, hi: int
) -> tuple[str | None, int, bool]:
    """Read and format a single bounded anchor window; returns (excerpt, end_line, was_clamped)."""
    was_clamped = False
    eff_hi = hi
    if eff_hi - lo + 1 > DEFAULT_ANCHOR_MAX_WINDOW_LINES:
        eff_hi = lo + DEFAULT_ANCHOR_MAX_WINDOW_LINES - 1
        was_clamped = True
    if not _is_safe_non_secret_regular_file(ws_root, rel):
        return None, eff_hi, True
    try:
        raw_bytes = (ws_root / rel).read_bytes()
    except OSError:
        return None, eff_hi, was_clamped
    if b"\x00" in raw_bytes[:8_192]:
        return None, eff_hi, True
    lines = raw_bytes.decode("utf-8", errors="replace").splitlines()
    if lo > len(lines):
        return None, eff_hi, was_clamped
    actual_hi = min(eff_hi, len(lines))
    numbered = "\n".join(f"{ln}: {lines[ln - 1]}" for ln in range(lo, actual_hi + 1))
    return f"### {rel}:{lo}-{actual_hi}\n```\n{numbered}\n```", actual_hi, was_clamped


def build_plan_anchor_context(
    raw_prompt: str,
    ws_root: Path,
    redactor: Any,
    *,
    effective_profile: str,
    budget_bytes: int = DEFAULT_ANCHOR_BUDGET_BYTES,
) -> tuple[str, int | None, str | None]:
    """Inject bounded file:line anchor excerpts for audit_plan/arch_audit prompts."""
    body = _strip_frontmatter_body(raw_prompt)
    fenced_bytes = sum(len(m.group(0).encode("utf-8")) for m in _FENCED_BLOCK_RE.finditer(body))
    if fenced_bytes >= DEFAULT_PLAN_EXISTING_CODE_LIMIT_BYTES:
        return raw_prompt, None, None
    windows, valid_count = _collect_merged_anchor_windows(body, ws_root)
    if not windows:
        return raw_prompt, None, None
    header = "[AUTO-INJECTED ANCHOR EXCERPTS]\n"
    used = len(header.encode("utf-8"))
    excerpts: list[str] = []
    omitted_anchors = 0
    for rel, lo, hi in windows:
        excerpt, _, clamped = _format_anchor_excerpt(ws_root, rel, lo, hi)
        if clamped:
            omitted_anchors += 1
        if excerpt is None:
            if not clamped:
                omitted_anchors += 1
            continue
        size = len((excerpt + "\n\n").encode("utf-8"))
        if used + size <= max(0, budget_bytes):
            excerpts.append(excerpt)
            used += size
        else:
            omitted_anchors += 1
    if not excerpts:
        return raw_prompt, None, None
    redacted = _redact_fail_closed(redactor, header + "\n\n".join(excerpts))
    if redacted is None:
        return raw_prompt, None, None
    if effective_profile == "audit_plan" and valid_count >= 3 and omitted_anchors == 0:
        return f"{raw_prompt.rstrip()}\n\n{redacted}", 7, "anchors_complete"
    return f"{raw_prompt.rstrip()}\n\n{redacted}", None, "anchors_partial"


def _uses_code_review_diff_context(
    eff_profile: str,
    raw_prompt: str,
    prompt_path: Path,
    opts: Mapping[str, Any],
) -> bool:
    """Return True when the dispatch should inject the 24 KB code-review git diff."""
    if eff_profile == "code_review":
        return True
    if eff_profile != "arch_audit":
        return False
    from ._peer_profiles import CODE_REVIEW_SYSTEM_PROMPT  # noqa: PLC0415

    if opts.get("system_prompt") is not None:
        return opts.get("system_prompt") == CODE_REVIEW_SYSTEM_PROMPT
    from ._peer_frontmatter import parse_envelope_from_md  # noqa: PLC0415
    from ._peer_watchdog import _fallback_phase_prompt_from_envelope  # noqa: PLC0415

    env = parse_envelope_from_md(raw_prompt, prompt_path=prompt_path)
    return _fallback_phase_prompt_from_envelope(env, prompt_path) == CODE_REVIEW_SYSTEM_PROMPT


def enrich_prompt_with_workspace_context(
    raw_prompt: str,
    prompt_path: Path,
    opts: Mapping[str, Any],
    *,
    is_local: bool = False,
    max_bytes_override: int | None = None,
) -> tuple[str, int | None, str | None]:
    """Enrich peer prompts with bounded diff or anchor excerpts; never raises."""
    try:
        if (
            not is_auto_context_enabled()
            or opts.get("is_synthesis_turn")
            or not bool(opts.get("tools"))
            or str(opts.get("resume_session_id") or "").strip().lower() not in {"", "new"}
        ):
            return raw_prompt, None, None
        eff_profile = str(opts.get("effective_profile") or "").strip()
        if eff_profile not in {"code_review", "audit_plan", "arch_audit"}:
            return raw_prompt, None, None
        raw_ws = opts.get("workspace_root")
        ws_root = raw_ws if isinstance(raw_ws, Path) else (Path(str(raw_ws)) if raw_ws else None)
        if ws_root is None or not ws_root.is_dir():
            return raw_prompt, None, None
        redactor = _load_maskara_redactor()
        if redactor is None:
            return raw_prompt, None, None
        use_diff = _uses_code_review_diff_context(eff_profile, raw_prompt, prompt_path, opts)
        base_budget = DEFAULT_DIFF_BUDGET_BYTES if use_diff else DEFAULT_ANCHOR_BUDGET_BYTES
        if is_local:
            raw_bytes = len(raw_prompt.encode("utf-8"))
            base_budget = min(
                base_budget,
                max(0, DEFAULT_LOCAL_PROMPT_MAX_BYTES - raw_bytes - _LOCAL_PROMPT_MARGIN_BYTES),
            )
        if max_bytes_override is not None:
            base_budget = min(base_budget, max(0, max_bytes_override))
        if use_diff:
            return build_code_review_diff_context(
                raw_prompt, ws_root, redactor, budget_bytes=base_budget
            )
        return build_plan_anchor_context(
            raw_prompt, ws_root, redactor, effective_profile=eff_profile, budget_bytes=base_budget
        )
    except Exception:
        return raw_prompt, None, None


def _is_code_review_system_prompt(opts: Mapping[str, Any]) -> bool:
    """Return True when resolved options carry the Post-Impl code-review rubric."""
    sys_prompt = str(opts.get("system_prompt") or "")
    return "ANY unfixed Class 1-3 defect" in sys_prompt


def _render_enriched_pass(
    raw: str,
    prompt_path: Path,
    opts: Mapping[str, Any],
    orig_turns: int,
    *,
    is_local: bool,
    max_bytes_override: int | None = None,
) -> tuple[str, int, str | None, str]:
    """Run one enrichment + budget trailer pass and return (enriched, eff_turns, mode, rendered)."""
    enriched, suggested, mode = enrich_prompt_with_workspace_context(
        raw, prompt_path, opts, is_local=is_local, max_bytes_override=max_bytes_override
    )
    explicit = bool(opts.get("explicit_max_turns"))
    eff_turns = (
        min(orig_turns, suggested) if (suggested is not None and not explicit) else orig_turns
    )
    rendered = inject_turn_budget_guidance(
        enriched,
        eff_turns,
        tools_enabled=True,
        profile=opts.get("effective_profile"),
        is_local=is_local,
        inline_context_mode=mode,
        is_code_review=_is_code_review_system_prompt(opts),
    )
    return enriched, eff_turns, mode, rendered


def render_prompt_with_context_and_budget(
    raw: str,
    prompt_path: Path,
    opts: dict[str, Any],
    *,
    is_local: bool = False,
) -> str:
    """Apply context enrichment, turn-budget trailer, and local 40,960 B hard ceiling."""
    orig_turns = opts.get("max_turns")
    if isinstance(orig_turns, bool) or not isinstance(orig_turns, int) or orig_turns < 3:
        return raw
    enriched, eff_turns, mode, rendered = _render_enriched_pass(
        raw, prompt_path, opts, orig_turns, is_local=is_local
    )
    if is_local and len(rendered.encode("utf-8")) > DEFAULT_LOCAL_PROMPT_MAX_BYTES:
        excess = len(rendered.encode("utf-8")) - DEFAULT_LOCAL_PROMPT_MAX_BYTES
        ctx_bytes = max(0, len(enriched.encode("utf-8")) - len(raw.encode("utf-8")))
        retry_budget = max(0, ctx_bytes - excess - 256)
        _, eff_turns2, mode2, rendered2 = _render_enriched_pass(
            raw, prompt_path, opts, orig_turns, is_local=is_local, max_bytes_override=retry_budget
        )
        if len(rendered2.encode("utf-8")) <= DEFAULT_LOCAL_PROMPT_MAX_BYTES:
            eff_turns, mode, rendered = eff_turns2, mode2, rendered2
        else:
            eff_turns, mode = orig_turns, None
            fallback = inject_turn_budget_guidance(
                raw,
                orig_turns,
                tools_enabled=True,
                profile=opts.get("effective_profile"),
                is_local=is_local,
                is_code_review=_is_code_review_system_prompt(opts),
            )
            rendered = (
                fallback if len(fallback.encode("utf-8")) <= DEFAULT_LOCAL_PROMPT_MAX_BYTES else raw
            )
    opts["max_turns"] = eff_turns
    opts["inline_context_mode"] = mode
    return rendered


def preview_dry_run_opts(
    opts: Mapping[str, Any],
    prompt_path: Path,
    content: str,
    model: str,
    workspace_root: Path | None,
) -> dict[str, Any]:
    """Build post-enrichment preview options for --dry-run without writing temp files."""
    from ._peer_refusal_guard import apply_local_failover_turn_cap, is_local_model
    from ._peer_sync import infer_workspace_root_from_prompt

    eff_ws = (
        workspace_root.resolve()
        if workspace_root is not None
        else infer_workspace_root_from_prompt(prompt_path)
    )
    preview = {
        **apply_local_failover_turn_cap(dict(opts), model, is_fallback=False),
        "workspace_root": eff_ws,
    }
    if bool(preview.get("tools")) and bool(preview.get("system_prompt")):
        render_prompt_with_context_and_budget(
            content, prompt_path, preview, is_local=is_local_model(model)
        )
    return preview
