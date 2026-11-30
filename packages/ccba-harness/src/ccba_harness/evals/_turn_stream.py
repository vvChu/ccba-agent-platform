"""_turn_stream.py - Canonical Turn Stream, Zero-LLM Behavioral Probes, and Invocation Ledger.

Internal decomposition module for `ccba_harness.evals` (Wave 1 Telemetry Overhaul).
Reuses `ccba_harness.telemetry.stream_transcript_steps()` and `_miner_catalog` redaction
without changing legacy `miner.py` / `_miner_catalog.py` public contracts.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

from ..telemetry import TranscriptStep, stream_transcript_steps
from ._miner_catalog import extract_clean_user_prompt, redact_sensitive_info
from ._turn_probes import (
    MODE_B_ALLOWED_ARTIFACT_MARKERS,
    MUTATING_TOOL_NAMES,
    READ_ONLY_SKILLS,
    BehavioralProbeFinding,
    TurnToolCall,
    UserTurn,
    build_command_skill_map,
    detect_behavioral_probes,
    detect_routing_contract_drift,
    detect_side_effect_violation,
    extract_all_slash_commands,
    extract_skill_path_touches,
    is_scratch_path,
    record_error_step,
)

DEFAULT_INVOCATION_LEDGER_PATH = Path(".md/telemetry/skill_invocations.jsonl")

SHORT_CONFIRMATION_TOKENS: frozenset[str] = frozenset(
    {
        "1",
        "2",
        "3",
        "ok",
        "yes",
        "y",
        "proceed",
        "approve",
        "continue",
        "go",
        "merge",
        "tiếp",
        "tiếp tục",
        "đồng ý",
        "chốt",
        "pa1",
        "pa2",
        "pa3",
    }
)

_LEADING_SLASH_RE = re.compile(r"^\s*(/[a-z][a-z0-9_-]*)(?=\s|$|[.,!?;:])", re.IGNORECASE)
_CLAUSE_SLASH_RE = re.compile(r"(?:[.,;!?]\s+)(/[a-z][a-z0-9_-]*)(?=\s|$|[.,!?;:])", re.IGNORECASE)
_META_PREFIX_RE = re.compile(
    r"(?:skill|lệnh|command|slash|gọi|dùng|chạy|về|của|cho|qua)\s*$",
    re.IGNORECASE,
)
_CCBA_CMD_NAMESPACE_RE = re.compile(r"^/(?:ccba|bigbim)-[a-z0-9-]+$", re.IGNORECASE)
_WORKSPACE_ROOT_RE = re.compile(
    r"(?:/(?:ccba|worktrees|projects|repos|works)/|[A-Za-z]:[\\/][^\\/\s\"']+[\\/])([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
_CODE_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def hash_workspace_key(raw_workspace: str) -> str:
    """Compute a one-way 16-hex SHA-256 hash for a normalized workspace identifier."""
    cleaned = raw_workspace.strip().replace("\\", "/").rstrip("/").lower()
    if not cleaned:
        return ""
    return hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:16]


def _canonicalize_command(cmd: str, command_map: dict[str, str]) -> str:
    """Resolve a slash command to its canonical skill name when registered."""
    cmd_lower = cmd.lower()
    if cmd_lower in command_map:
        return command_map[cmd_lower]
    return cmd_lower.lstrip("/")


def extract_slash_invocation(
    prompt: str,
    command_map: dict[str, str] | None = None,
) -> tuple[str | None, str | None, list[str]]:
    """Split user prompt slash commands into invoked skill (+100 leading rule) vs mentioned."""
    if not prompt or not prompt.strip():
        return None, None, []
    cmap = command_map if command_map is not None else build_command_skill_map()
    all_cmds = extract_all_slash_commands(prompt)
    if not all_cmds:
        return None, None, []

    lead = _LEADING_SLASH_RE.match(prompt)
    if lead:
        inv_cmd = lead.group(1).lower()
        mentioned = [c for c in all_cmds if c != inv_cmd]
        return _canonicalize_command(inv_cmd, cmap), inv_cmd, mentioned

    for match in _CLAUSE_SLASH_RE.finditer(prompt):
        inv_cmd = match.group(1).lower()
        prefix = prompt[: match.start()].strip()
        if _META_PREFIX_RE.search(prefix):
            continue
        if inv_cmd in cmap or _CCBA_CMD_NAMESPACE_RE.match(inv_cmd):
            mentioned = [c for c in all_cmds if c != inv_cmd]
            return _canonicalize_command(inv_cmd, cmap), inv_cmd, mentioned

    return None, None, all_cmds


def extract_recommended_commands(response_text: str) -> list[str]:
    """Extract slash commands recommended in assistant prose (ignoring fenced code blocks)."""
    if not response_text:
        return []
    prose = _CODE_FENCE_RE.sub(" ", response_text)
    return extract_all_slash_commands(prose)


def _extract_target_basename(args: dict[str, Any]) -> str:
    """Extract only the safe filename basename from tool call arguments (never raw path)."""
    for key in ("Path", "TargetFile", "path", "target_file", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            cleaned = val.strip().strip("\"'")
            return Path(cleaned.replace("\\", "/")).name
    return ""


def _extract_workspace_hint(text_or_args: Any) -> str:
    """Extract a normalized repository workspace name from path hints without persisting paths."""
    raw = str(text_or_args or "")
    match = _WORKSPACE_ROOT_RE.search(raw)
    if match:
        return match.group(1).strip().lower()
    return ""


def _record_planner_step(
    turn: UserTurn,
    step: TranscriptStep,
    catalog_skills: set[str] | None = None,
    conv_edited_skills: set[str] | None = None,
) -> str:
    """Attach a PLANNER_RESPONSE step to the active UserTurn and return workspace hint."""
    turn.planner_steps += 1
    if step.content.strip():
        turn.planner_responses.append(redact_sensitive_info(step.content.strip()))
    ws_hint = ""
    cat_set = catalog_skills or set()
    for tc in step.tool_calls:
        if not isinstance(tc, dict):
            continue
        t_name = str(tc.get("name", "") or "").strip()
        if not t_name:
            continue
        raw_args = tc.get("args")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        if not ws_hint:
            ws_hint = _extract_workspace_hint(args)
        is_mut = t_name in MUTATING_TOOL_NAMES
        turn.tool_calls.append(
            TurnToolCall(
                name=t_name,
                target_basename=_extract_target_basename(args),
                is_mutating=is_mut,
                step_index=step.step_index,
                is_scratch_target=is_scratch_path(args),
            )
        )
        if is_mut:
            turn.mutating_tool_count += 1
        r_sk, e_sk = extract_skill_path_touches(t_name, args, cat_set)
        if r_sk:
            turn.implicit_skill_reads.extend(sorted(r_sk))
        if e_sk and conv_edited_skills is not None:
            conv_edited_skills.update(e_sk)
    return ws_hint


def _finalize_turn(turn: UserTurn, conv_workspace_hash: str) -> UserTurn:
    """Populate derived fields (recommended commands and fallback workspace hash) on a UserTurn."""
    if not turn.workspace_hash and conv_workspace_hash:
        turn.workspace_hash = conv_workspace_hash
    turn.recommended_commands = extract_recommended_commands(turn.combined_response)
    return turn


def _derive_conversation_id(log_path: Path) -> str:
    """Derive a stable conversation ID from a transcript file path."""
    if log_path.parent.name == "logs" and log_path.parent.parent.name == ".system_generated":
        return log_path.parent.parent.parent.name
    if len(log_path.parents) >= 3 and log_path.name == "transcript.jsonl":
        return log_path.parents[2].name
    return log_path.stem


def _start_user_turn(
    step: TranscriptStep,
    conv_id: str,
    turn_counter: int,
    command_map: dict[str, str],
) -> UserTurn | None:
    """Create a canonical UserTurn from a USER_INPUT step, preserving short prompts."""
    clean_prompt = extract_clean_user_prompt(step.content)
    if not clean_prompt:
        return None
    inv_skill, inv_cmd, mentioned = extract_slash_invocation(clean_prompt, command_map)
    ws_hint = _extract_workspace_hint(step.content)
    ws_hash = hash_workspace_key(ws_hint) if ws_hint else ""
    created = step.created_at_raw or step.created_at.isoformat()
    return UserTurn(
        conversation_id=conv_id,
        turn_index=turn_counter,
        step_index=step.step_index,
        created_at=created,
        workspace_hash=ws_hash,
        user_prompt=clean_prompt,
        invoked_skill=inv_skill,
        invoked_command=inv_cmd,
        mentioned_commands=mentioned,
    )


def stream_user_turns(
    log_path: Path,
    catalog_path: Path | str | None = None,
) -> list[UserTurn]:
    """Stream a transcript.jsonl via telemetry.stream_transcript_steps into canonical UserTurns."""
    if not log_path.is_file():
        return []
    conv_id = _derive_conversation_id(log_path)
    command_map = build_command_skill_map(catalog_path)
    catalog_skills = set(command_map.values())
    turns: list[UserTurn] = []
    active: UserTurn | None = None
    conv_ws_hash = ""
    conv_edited_skills: set[str] = set()
    turn_counter = 0

    for step, _offset in stream_transcript_steps(log_path):
        if step.type == "USER_INPUT":
            if active is not None:
                turns.append(_finalize_turn(active, conv_ws_hash))
            candidate = _start_user_turn(step, conv_id, turn_counter + 1, command_map)
            if candidate is None:
                active = None
                continue
            turn_counter += 1
            if candidate.workspace_hash and not conv_ws_hash:
                conv_ws_hash = candidate.workspace_hash
            active = candidate
            continue
        if active is None:
            continue
        if step.type == "PLANNER_RESPONSE":
            ws_hint = _record_planner_step(active, step, catalog_skills, conv_edited_skills)
            if ws_hint:
                ws_hash = hash_workspace_key(ws_hint)
                conv_ws_hash = conv_ws_hash or ws_hash
                active.workspace_hash = active.workspace_hash or ws_hash
        elif step.type in ("GENERIC", "TOOL_EXECUTION", "RUN_COMMAND", "SYSTEM_MESSAGE"):
            record_error_step(active, step)

    if active is not None:
        turns.append(_finalize_turn(active, conv_ws_hash))
    for turn in turns:
        turn.implicit_skill_reads = sorted(set(turn.implicit_skill_reads) - conv_edited_skills)
    return turns


def collect_turns_with_stats(
    log_dir: Path,
    catalog_path: Path | str | None = None,
    *,
    min_quiet_minutes: float = 0.0,
) -> tuple[list[UserTurn], dict[str, int]]:
    """Collect canonical UserTurns deterministically while optionally skipping active mtime files."""
    from .miner import find_transcript_files

    turns: list[UserTurn] = []
    files_total = 0
    files_scanned = 0
    active_skipped = 0
    cutoff_mtime = time.time() - (min_quiet_minutes * 60.0) if min_quiet_minutes > 0 else None
    for tfile in find_transcript_files(log_dir):
        if tfile.suffix.lower() != ".jsonl":
            continue
        files_total += 1
        if cutoff_mtime is not None:
            try:
                if tfile.stat().st_mtime > cutoff_mtime:
                    active_skipped += 1
                    continue
            except OSError:
                continue
        files_scanned += 1
        turns.extend(stream_user_turns(tfile, catalog_path=catalog_path))
    stats = {
        "files_total": files_total,
        "files_scanned": files_scanned,
        "active_skipped": active_skipped,
    }
    return turns, stats


def collect_turns_from_dir(
    log_dir: Path,
    catalog_path: Path | str | None = None,
    *,
    min_quiet_minutes: float = 0.0,
) -> list[UserTurn]:
    """Collect canonical UserTurns deterministically across all JSONL transcripts in log_dir."""
    turns, _ = collect_turns_with_stats(
        log_dir, catalog_path=catalog_path, min_quiet_minutes=min_quiet_minutes
    )
    return turns


def collect_subagent_skill_reads(
    log_dir: Path,
    catalog_path: Path | str | None = None,
) -> dict[str, int]:
    """Count distinct zero-USER_INPUT subagent transcripts that read each catalog skill."""
    from .miner import find_transcript_files

    catalog_skills = set(build_command_skill_map(catalog_path).values())
    counts: dict[str, int] = {}
    for tfile in find_transcript_files(log_dir):
        if tfile.suffix.lower() != ".jsonl":
            continue
        has_user_input = False
        reads: set[str] = set()
        edits: set[str] = set()
        for step, _offset in stream_transcript_steps(tfile):
            if step.type == "USER_INPUT":
                has_user_input = True
                break
            for tc in step.tool_calls:
                if not isinstance(tc, dict):
                    continue
                t_name = str(tc.get("name", "") or "").strip()
                raw_args = tc.get("args")
                args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
                r_sk, e_sk = extract_skill_path_touches(t_name, args, catalog_skills)
                reads.update(r_sk)
                edits.update(e_sk)
        if not has_user_input:
            for sk in reads - edits:
                counts[sk] = counts.get(sk, 0) + 1
    return dict(sorted(counts.items(), key=lambda x: (-x[1], x[0])))


def is_short_confirmation_prompt(prompt: str) -> bool:
    """Return True if prompt is a concise user confirmation or option selection."""
    norm = prompt.strip().lower().rstrip(".!?")
    if not norm or len(norm) > 32:
        return False
    if norm in SHORT_CONFIRMATION_TOKENS:
        return True
    return bool(re.match(r"^(?:phương án|option|chặng|pha|bước|pa)\s*[a-z0-9]+$", norm))


def build_invocation_event(
    turn: UserTurn,
    probe_types: list[str] | None = None,
) -> dict[str, Any]:
    """Build a schema v2 zero-prompt, zero-path, Maskara-sanitized structured invocation record.

    Schema v2 notes:
    - `has_error` strictly reflects genuine runtime/traceback errors (`error_snippets`),
      while benign tool friction is separated into `tool_friction_count` and `has_tool_friction`.
    - `implicit_skill_reads` tracks catalog skills read without being edited in the conversation.
    """
    event_id = f"{turn.conversation_id}:{turn.turn_index}"
    sanitized_mentions = [redact_sensitive_info(c) for c in turn.mentioned_commands]
    sanitized_recs = [redact_sensitive_info(c) for c in turn.recommended_commands]
    sanitized_skill = redact_sensitive_info(turn.invoked_skill) if turn.invoked_skill else None
    return {
        "schema_version": 2,
        "event_id": event_id,
        "conversation_id": turn.conversation_id,
        "turn_index": turn.turn_index,
        "step_index": turn.step_index,
        "created_at": turn.created_at,
        "workspace_hash": turn.workspace_hash,
        "invoked_skill": sanitized_skill,
        "mentioned_commands": sanitized_mentions,
        "recommended_commands": sanitized_recs,
        "implicit_skill_reads": sorted(set(turn.implicit_skill_reads)),
        "prompt_char_len": len(turn.user_prompt),
        "is_short_confirmation": is_short_confirmation_prompt(turn.user_prompt),
        "tool_counts": turn.tool_counts,
        "mutating_tool_count": turn.mutating_tool_count,
        "planner_steps": turn.planner_steps,
        "probe_violations": sorted(set(probe_types or [])),
        "has_error": bool(turn.error_snippets),
        "tool_friction_count": len(turn.tool_friction),
        "has_tool_friction": bool(turn.tool_friction),
    }


def _load_existing_event_ids(ledger_path: Path) -> set[str]:
    """Read previously recorded event_id keys from an append-only JSONL ledger."""
    existing: set[str] = set()
    if not ledger_path.is_file():
        return existing
    for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
        trimmed = line.strip()
        if not trimmed:
            continue
        try:
            row = json.loads(trimmed)
        except Exception:
            continue
        if isinstance(row, dict) and isinstance(row.get("event_id"), str):
            existing.add(row["event_id"])
    return existing


def record_skill_invocations(
    turns: list[UserTurn],
    ledger_path: Path = DEFAULT_INVOCATION_LEDGER_PATH,
    catalog_path: Path | str | None = None,
) -> int:
    """Append sanitized, idempotent structured invocation events to a local JSONL ledger."""
    if not turns:
        return 0
    probes = detect_behavioral_probes(turns, catalog_path=catalog_path)
    probes_by_key: dict[str, list[str]] = {}
    for p in probes:
        key = f"{p.conversation_id}:{p.turn_index}"
        probes_by_key.setdefault(key, []).append(p.probe_type)

    existing_ids = _load_existing_event_ids(ledger_path)
    new_lines: list[str] = []
    for turn in turns:
        ev_id = f"{turn.conversation_id}:{turn.turn_index}"
        if ev_id in existing_ids:
            continue
        event = build_invocation_event(turn, probe_types=probes_by_key.get(ev_id, []))
        new_lines.append(json.dumps(event, ensure_ascii=False))
        existing_ids.add(ev_id)

    if not new_lines:
        return 0
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write("\n".join(new_lines) + "\n")
    return len(new_lines)


def load_invocation_events(
    ledger_path: Path | None = None,
    transcript_dir: Path | None = None,
    catalog_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Load sanitized invocation events (v1 or v2) from `--transcript-dir` or JSONL ledger."""
    if transcript_dir is not None:
        turns = collect_turns_from_dir(transcript_dir, catalog_path=catalog_path)
        by_key: dict[str, list[str]] = {}
        for p in detect_behavioral_probes(turns, catalog_path=catalog_path):
            by_key.setdefault(f"{p.conversation_id}:{p.turn_index}", []).append(p.probe_type)
        return [
            build_invocation_event(t, by_key.get(f"{t.conversation_id}:{t.turn_index}", []))
            for t in turns
        ]
    target = ledger_path or DEFAULT_INVOCATION_LEDGER_PATH
    if not target.is_file():
        return []
    out: list[dict[str, Any]] = []
    for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            out.append(row)
    return out


__all__ = [
    "BehavioralProbeFinding",
    "DEFAULT_INVOCATION_LEDGER_PATH",
    "MODE_B_ALLOWED_ARTIFACT_MARKERS",
    "MUTATING_TOOL_NAMES",
    "READ_ONLY_SKILLS",
    "SHORT_CONFIRMATION_TOKENS",
    "TurnToolCall",
    "UserTurn",
    "build_command_skill_map",
    "build_invocation_event",
    "collect_subagent_skill_reads",
    "collect_turns_from_dir",
    "collect_turns_with_stats",
    "detect_behavioral_probes",
    "detect_routing_contract_drift",
    "detect_side_effect_violation",
    "extract_recommended_commands",
    "extract_slash_invocation",
    "hash_workspace_key",
    "is_short_confirmation_prompt",
    "load_invocation_events",
    "record_skill_invocations",
    "stream_user_turns",
]
