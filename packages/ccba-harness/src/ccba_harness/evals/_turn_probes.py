"""_turn_probes.py - Shared dataclasses and Zero-LLM behavioral probes for `_turn_stream`.

Internal decomposition module for `ccba_harness.evals` (keeps `_turn_stream.py` <= 800 LOC).
Never exported in `ccba_harness.__all__`.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .._skill_content_checks import (
    _PLACEHOLDER_SLASH_CMDS,
    ALLOWED_HOST_COMMANDS,
    COMMON_PATH_SEGMENTS,
)
from ..telemetry import TranscriptStep
from ._miner_catalog import load_catalog, redact_sensitive_info

MUTATING_TOOL_NAMES: frozenset[str] = frozenset(
    {
        "write_file",
        "write_to_file",
        "edit_file",
        "replace_file_content",
        "multi_replace_file_content",
        "delete_file",
    }
)

READ_SKILL_TOOLS: frozenset[str] = frozenset({"read_file", "view_file", "view_file_outline"})

READ_ONLY_SKILLS: frozenset[str] = frozenset(
    {
        "ccba-ask",
        "ccba-code-review",
        "ccba-legal-intel",
        "ccba-legal-advisor",
        "ccba-eval-gate",
    }
)

MODE_B_ALLOWED_ARTIFACT_MARKERS: tuple[str, ...] = ("brainstorm", "research")
CODE_REVIEW_ALLOWED_REPORTS: frozenset[str] = frozenset(
    {"standards_report.md", "spec_report.md", "edge_cases_scout.md"}
)

_ALL_SLASH_RE = re.compile(
    r"(?<![a-zA-Z0-9_./\\<@:])(/[a-z][a-z0-9_-]*)(?![a-zA-Z0-9_./\\-])",
    re.IGNORECASE,
)
_CCBA_CMD_NAMESPACE_RE = re.compile(r"^/(?:ccba|bigbim)-[a-z0-9-]+$", re.IGNORECASE)
_SKILL_PATH_RE = re.compile(
    r"(?:\.agents/skills|[/\\]skills)[/\\]([a-z0-9][a-z0-9_-]*)[/\\](?:SKILL\.md|references|scripts|resources)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"(?:https?|file)://\S+", re.IGNORECASE)
_STEP_HEADER_RE = re.compile(
    r"^Created At:.*?Completed At:\s*\S+\s*(?:Encountered error in step execution:\s*)?",
    re.DOTALL,
)
_TRACEBACK_MARKER = "Traceback (most recent call last)"
_INLINE_TEST_MARKERS: tuple[str, ...] = (
    "pytest",
    "test_case",
    "inline smoke",
    ">>> ",
    "unittest",
)
_TOOL_FRICTION_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pat, re.IGNORECASE)
    for pat in (
        r"^file does not exist\b",
        r"target content not found",
        r"^no edits were applied\b",
        r"^tool call denied by pre-tool hook:",
        r"could not successfully apply any edits",
        r"cannot kill task .*\(status:\s*done\)",
        r"^invalid line range:",
    )
)


@dataclass
class TurnToolCall:
    """Sanitized summary of a single tool invocation within a user turn."""

    name: str
    target_basename: str = ""
    is_mutating: bool = False
    step_index: int = 0
    is_scratch_target: bool = False


@dataclass
class UserTurn:
    """Canonical representation of one user turn and all subsequent planner/tool steps."""

    conversation_id: str
    turn_index: int
    step_index: int
    created_at: str
    workspace_hash: str
    user_prompt: str
    invoked_skill: str | None = None
    invoked_command: str | None = None
    mentioned_commands: list[str] = field(default_factory=list)
    planner_responses: list[str] = field(default_factory=list)
    recommended_commands: list[str] = field(default_factory=list)
    tool_calls: list[TurnToolCall] = field(default_factory=list)
    mutating_tool_count: int = 0
    planner_steps: int = 0
    error_snippets: list[str] = field(default_factory=list)
    implicit_skill_reads: list[str] = field(default_factory=list)
    tool_friction: list[str] = field(default_factory=list)

    @property
    def combined_response(self) -> str:
        """Join all planner response chunks emitted during this turn."""
        return "\n\n".join(r for r in self.planner_responses if r)

    @property
    def tool_counts(self) -> dict[str, int]:
        """Aggregate deterministic invocation counts per tool name."""
        counts = Counter(tc.name for tc in self.tool_calls if tc.name)
        return dict(sorted(counts.items()))


@dataclass
class BehavioralProbeFinding:
    """Zero-LLM confirmed behavioral or contract violation finding for a UserTurn."""

    conversation_id: str
    turn_index: int
    step_index: int
    created_at: str
    invoked_skill: str | None
    probe_type: str
    confidence: str = "confirmed"
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


def build_command_skill_map(catalog_path: Path | str | None = None) -> dict[str, str]:
    """Build normalized `/command -> canonical_skill_name` mapping from catalog SSOT."""
    mapping: dict[str, str] = {}
    for entry in load_catalog(catalog_path):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name", "")).strip()
        if not name:
            continue
        mapping[f"/{name.lower()}"] = name
        cmd = str(entry.get("command", "") or "").strip().lower()
        if cmd.startswith("/"):
            mapping[cmd] = name
    return mapping


def extract_all_slash_commands(text: str) -> list[str]:
    """Extract deduplicated slash commands from text while excluding URLs and common paths."""
    cleaned = _URL_RE.sub(" ", text)
    commands: list[str] = []
    seen: set[str] = set()
    for match in _ALL_SLASH_RE.finditer(cleaned):
        cmd = match.group(1).lower()
        seg = cmd.lstrip("/")
        if cmd in _PLACEHOLDER_SLASH_CMDS or seg in COMMON_PATH_SEGMENTS or len(seg) < 2:
            continue
        if cmd not in seen:
            seen.add(cmd)
            commands.append(cmd)
    return commands


def is_scratch_path(args: dict[str, Any]) -> bool:
    """Return True strictly when a tool target path lies under `.system_generated/scratch/`."""
    for key in ("Path", "TargetFile", "path", "target_file", "file_path"):
        val = args.get(key)
        if isinstance(val, str) and val.strip():
            norm = val.strip().strip("\"'").replace("\\", "/").lower()
            if ".system_generated/scratch/" in norm:
                return True
    return False


def extract_skill_path_touches(
    tool_name: str,
    args: dict[str, Any],
    catalog_skills: set[str],
) -> tuple[set[str], set[str]]:
    """Extract catalog-registered skill names read or mutated by a tool call."""
    if not catalog_skills:
        return set(), set()
    is_read = tool_name in READ_SKILL_TOOLS
    is_mut = tool_name in MUTATING_TOOL_NAMES
    if not (is_read or is_mut):
        return set(), set()
    read_skills: set[str] = set()
    edited_skills: set[str] = set()
    for key in ("Path", "TargetFile", "path", "target_file", "file_path"):
        val = args.get(key)
        if not isinstance(val, str) or not val:
            continue
        for match in _SKILL_PATH_RE.finditer(val):
            sk = match.group(1).lower()
            if sk in catalog_skills:
                (read_skills if is_read else edited_skills).add(sk)
    return read_skills, edited_skills


def is_inline_test_noise(text: str) -> bool:
    """Return True when an error snippet comes from inline unit/smoke tests rather than runtime."""
    lower = text.lower()
    return any(marker in lower for marker in _INLINE_TEST_MARKERS)


def record_error_step(turn: UserTurn, step: TranscriptStep) -> None:
    """Classify runtime errors into `tool_friction` vs genuine `error_snippets` after stripping headers."""
    if step.type == "SYSTEM_MESSAGE":
        return
    content = step.content.strip()
    if step.status == "ERROR" or (
        step.type in ("TOOL_EXECUTION", "RUN_COMMAND") and _TRACEBACK_MARKER in content
    ):
        if is_inline_test_noise(content):
            return
        stripped = _STEP_HEADER_RE.sub("", content).strip()
        is_friction = (
            step.status == "ERROR"
            and _TRACEBACK_MARKER not in content
            and any(pat.search(stripped) for pat in _TOOL_FRICTION_PATTERNS)
        )
        snippet = (
            redact_sensitive_info(stripped[:240]) or f"{step.type} failed (status={step.status})"
        )
        if is_friction:
            turn.tool_friction.append(snippet)
        else:
            turn.error_snippets.append(snippet)


def detect_side_effect_violation(
    turn: UserTurn,
    read_only_skills: frozenset[str] = READ_ONLY_SKILLS,
) -> BehavioralProbeFinding | None:
    """Flag confirmed SIDE_EFFECT_VIOLATION when a read-only skill executes mutating tools."""
    if not turn.tool_calls or turn.mutating_tool_count <= 0:
        return None
    if not turn.invoked_skill or turn.invoked_skill not in read_only_skills:
        return None

    mut_calls = [tc for tc in turn.tool_calls if tc.is_mutating]
    if turn.invoked_skill == "ccba-ask" and not turn.mentioned_commands:
        if mut_calls and all(
            any(m in tc.target_basename.lower() for m in MODE_B_ALLOWED_ARTIFACT_MARKERS)
            for tc in mut_calls
            if tc.target_basename
        ):
            if any(tc.target_basename for tc in mut_calls):
                return None

    if turn.invoked_skill == "ccba-code-review" and mut_calls:
        if all(
            tc.name in ("write_file", "write_to_file")
            and tc.is_scratch_target
            and tc.target_basename.lower() in CODE_REVIEW_ALLOWED_REPORTS
            for tc in mut_calls
        ):
            return None

    mut_names = sorted({tc.name for tc in mut_calls})
    targets = [tc.target_basename for tc in mut_calls if tc.target_basename]
    return BehavioralProbeFinding(
        conversation_id=turn.conversation_id,
        turn_index=turn.turn_index,
        step_index=turn.step_index,
        created_at=turn.created_at,
        invoked_skill=turn.invoked_skill,
        probe_type="SIDE_EFFECT_VIOLATION",
        confidence="confirmed",
        reason=(
            f"Read-only skill '{turn.invoked_skill}' executed {turn.mutating_tool_count} "
            f"mutating tool call(s): {', '.join(mut_names)}"
        ),
        details={
            "mutating_tools": mut_names,
            "mutating_tool_count": turn.mutating_tool_count,
            "mentioned_commands": list(turn.mentioned_commands),
            "target_basenames": targets[:5],
        },
    )


def detect_routing_contract_drift(
    turn: UserTurn,
    valid_commands: frozenset[str] | None = None,
    catalog_path: Path | str | None = None,
) -> BehavioralProbeFinding | None:
    """Flag confirmed ROUTING_CONTRACT_DRIFT when assistant recommends unregistered CCBA commands."""
    if not turn.recommended_commands:
        return None
    if valid_commands is None:
        cmap = build_command_skill_map(catalog_path)
        valid_commands = frozenset(cmap.keys()) | frozenset(
            c.lower() for c in ALLOWED_HOST_COMMANDS
        )
    user_cmds = set(extract_all_slash_commands(turn.user_prompt))
    drifted = [
        cmd
        for cmd in turn.recommended_commands
        if _CCBA_CMD_NAMESPACE_RE.match(cmd) and cmd not in valid_commands and cmd not in user_cmds
    ]
    if not drifted:
        return None
    return BehavioralProbeFinding(
        conversation_id=turn.conversation_id,
        turn_index=turn.turn_index,
        step_index=turn.step_index,
        created_at=turn.created_at,
        invoked_skill=turn.invoked_skill,
        probe_type="ROUTING_CONTRACT_DRIFT",
        confidence="confirmed",
        reason=f"Recommended unregistered command(s): {', '.join(drifted)}",
        details={"unregistered_commands": drifted},
    )


def detect_behavioral_probes(
    turns: list[UserTurn],
    catalog_path: Path | str | None = None,
    read_only_skills: frozenset[str] = READ_ONLY_SKILLS,
) -> list[BehavioralProbeFinding]:
    """Run all Zero-LLM confirmed behavioral probes over a list of UserTurns."""
    cmap = build_command_skill_map(catalog_path)
    valid_cmds = frozenset(cmap.keys()) | frozenset(c.lower() for c in ALLOWED_HOST_COMMANDS)
    findings: list[BehavioralProbeFinding] = []
    for turn in turns:
        if (
            se := detect_side_effect_violation(turn, read_only_skills=read_only_skills)
        ) is not None:
            findings.append(se)
        if (drift := detect_routing_contract_drift(turn, valid_commands=valid_cmds)) is not None:
            findings.append(drift)
        if turn.tool_friction:
            findings.append(
                BehavioralProbeFinding(
                    conversation_id=turn.conversation_id,
                    turn_index=turn.turn_index,
                    step_index=turn.step_index,
                    created_at=turn.created_at,
                    invoked_skill=turn.invoked_skill,
                    probe_type="TOOL_FRICTION",
                    confidence="confirmed",
                    reason=f"Captured {len(turn.tool_friction)} benign tool friction event(s).",
                    details={"friction_count": len(turn.tool_friction)},
                )
            )
        if turn.error_snippets:
            findings.append(
                BehavioralProbeFinding(
                    conversation_id=turn.conversation_id,
                    turn_index=turn.turn_index,
                    step_index=turn.step_index,
                    created_at=turn.created_at,
                    invoked_skill=turn.invoked_skill,
                    probe_type="UNEXPECTED_TOOL_ERROR",
                    confidence="confirmed",
                    reason=f"Captured {len(turn.error_snippets)} runtime tool error(s).",
                    details={"error_count": len(turn.error_snippets)},
                )
            )
    return findings
