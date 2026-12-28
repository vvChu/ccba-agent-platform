"""_peer_models.py - Pydantic v2 schemas and YAML frontmatter helpers for Peer Exchange (ADR-0007 / ADR-0063..0065)."""

from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path
from typing import Any, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ._peer_profiles import (
    _VERDICT_ALIASES,
    AgentIdentity,
    CostMode,
    EffortType,
    PeerExecutionProfile,
    RequestType,
    VerdictType,
)

_EFFORT_ALIASES: dict[str, str] = {
    "LOW": "S",
    "SMALL": "S",
    "MEDIUM": "M",
    "MODERATE": "M",
    "HIGH": "L",
    "LARGE": "L",
    "XHIGH": "XL",
}


class FileChange(NamedTuple):
    """Represents a detected delta file change in peer exchange directory."""

    path: Path
    role: str
    sha256: str
    envelope: PeerPromptEnvelope | None = None
    verdict: PeerVerdictBlock | None = None


class PatchReplacement(BaseModel):
    """Represents a single verbatim string replacement in a file."""

    model_config = ConfigDict(extra="forbid")

    old: str
    new: str


class FilePatch(BaseModel):
    """Represents an atomic patch target with SHA-256 pre-condition."""

    model_config = ConfigDict(extra="forbid")

    path: str
    blob_sha256: str
    replacements: list[PatchReplacement]


class AnchorPatchPayload(BaseModel):
    """Root container for Level-2 anchor-based code patches."""

    model_config = ConfigDict(extra="forbid")

    files: list[FilePatch]


def _sanitize_optional_id(v: Any) -> str | None:
    """Strips optional identifier strings and normalizes empty strings to None."""
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _sanitize_optional_timestamp(v: Any) -> str | None:
    """Normalizes datetime/date or timestamp strings to ISO-8601, or None when empty."""
    if v is None:
        return None
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    s = str(v).strip()
    return s or None


def _sanitize_spoke_slug(v: Any) -> str | None:
    """Sanitizes spoke_name into a lowercase, machine-path-free alphanumeric slug."""
    if v is None:
        return None
    raw = str(v).strip()
    if not raw:
        return None
    parts = [p for p in re.split(r"[/\\]+", raw) if p]
    spoke_base = parts[-1] if parts else raw
    if re.fullmatch(r"[A-Za-z]:", spoke_base):
        return None
    slug = re.sub(r"[^a-zA-Z0-9_\-]", "", spoke_base).strip().lower()
    return slug or None


_UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def extract_env_conversation_id() -> str | None:
    """Extracts validated UUID conversationId from ANTIGRAVITY_SOURCE_METADATA if set."""
    raw = os.environ.get("ANTIGRAVITY_SOURCE_METADATA", "").strip()
    if not raw:
        return None
    try:
        meta = json.loads(raw)
        if not isinstance(meta, dict):
            return None
        tool_meta = meta.get("tool")
        cid = (
            tool_meta.get("conversationId")
            if isinstance(tool_meta, dict)
            else meta.get("conversationId")
        )
        if isinstance(cid, str) and _UUID_PATTERN.match(cid.strip()):
            return cid.strip()
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    return None


def _parse_tag_list(v: Any) -> list[str]:
    """Normalizes list or comma-separated tags (max 8 items, <= 40 chars each)."""
    if isinstance(v, (list, tuple)):
        return [str(t).strip()[:40] for t in v if str(t).strip()][:8]
    if isinstance(v, str) and v.strip():
        return [t.strip()[:40] for t in v.split(",") if t.strip()][:8]
    return []


def _resolve_git_repo_name(repo_root: Path) -> str | None:
    """Resolves canonical repository slug lexically, unwrapping linked .git worktree files."""
    dot_git = repo_root / ".git"
    if dot_git.is_dir():
        return _sanitize_spoke_slug(repo_root.name)
    if not dot_git.is_file():
        return None
    try:
        lines = dot_git.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or not lines[0].startswith("gitdir:"):
        return None
    raw = lines[0].partition(":")[2].strip()
    if not raw:
        return None
    gitdir = Path(os.path.normpath(os.path.join(str(repo_root), raw)))
    if gitdir.parent.name == "worktrees":
        common = gitdir.parent.parent
        owner = common.parent.name if common.name == ".git" else common.stem
        return _sanitize_spoke_slug(owner)
    if "modules" in gitdir.parts:
        return _sanitize_spoke_slug(repo_root.name)
    return None


def resolve_spoke_slug_from_path(
    target_path: Path | None, *, allow_ancestor_walk: bool = False
) -> str | None:
    """Resolves spoke_name slug from canonical <repo>/.md/peer_exchange/ layout or .git ancestor."""
    if target_path is None:
        return None
    parent = target_path.parent
    if parent.name == "peer_exchange" and parent.parent.name == ".md":
        repo_root = parent.parent.parent
        if (repo_root / ".git").exists():
            return _resolve_git_repo_name(repo_root)
    if allow_ancestor_walk:
        for candidate in (parent, *parent.parents):
            if (candidate / ".git").exists():
                return _resolve_git_repo_name(candidate)
    return None


def _normalize_condition_dict(d: dict[str, Any], index: int) -> dict[str, Any]:
    """Normalizes a single condition dict (aliases and multi-key structured items)."""
    aliases = ("text", "statement", "condition", "summary", "observation", "title")
    out = dict(d)
    if not out.get("description"):
        for alias in aliases:
            if out.get(alias):
                out["description"] = str(out[alias])
                break
    if not out.get("description"):
        reserved = {"id", "blocking", "source_profile", "source_profiles", *aliases}
        extra = [
            (str(k), str(val).strip())
            for k, val in out.items()
            if k not in reserved and val is not None and str(val).strip()
        ]
        if len(extra) == 1 and len(out) == 1:
            k, val = extra[0]
            return {"id": k, "description": val, "blocking": True}
        if extra:
            head_k, head_val = extra[0]
            tail = "; ".join(f"{k}: {val}" for k, val in extra[1:])
            out["description"] = f"{head_val} ({tail})" if tail else head_val
            if not out.get("id"):
                out["id"] = f"{head_k}-{index + 1:02d}"
    if not out.get("id"):
        out["id"] = f"COND-{index + 1:02d}"
    return out


class PeerPromptEnvelope(BaseModel):
    """Envelopes a prompt request sent from one peer agent to another."""

    model_config = ConfigDict(extra="forbid")

    request_id: str
    from_agent: AgentIdentity
    to_agent: AgentIdentity
    request_type: RequestType
    subject: str
    timestamp: str | None = None
    source_documents: list[str] = Field(default_factory=list)
    output_path: str
    context: str | None = None
    profile: PeerExecutionProfile | None = None
    max_turns: int | None = None
    target_files: list[str] = Field(default_factory=list)
    resume_session_id: str | None = None
    fork_session: bool | None = None
    conversation_id: str | None = None
    task_id: str | None = None
    spoke_name: str | None = None
    tags: list[str] = Field(default_factory=list)

    @field_validator("conversation_id", "task_id", mode="before")
    @classmethod
    def _clean_optional_id(cls, v: Any) -> str | None:
        return _sanitize_optional_id(v)

    @field_validator("spoke_name", mode="before")
    @classmethod
    def _clean_spoke_name(cls, v: Any) -> str | None:
        return _sanitize_spoke_slug(v)

    @field_validator("tags", mode="before")
    @classmethod
    def _clean_tags(cls, v: Any) -> list[str]:
        return _parse_tag_list(v)

    @field_validator("timestamp", mode="before")
    @classmethod
    def _clean_timestamp(cls, v: Any) -> str | None:
        return _sanitize_optional_timestamp(v)


class PeerCondition(BaseModel):
    """A requirement or condition attached to a verdict."""

    model_config = ConfigDict(extra="ignore")

    id: str
    description: str
    blocking: bool = True
    source_profile: str | None = None
    source_profiles: list[str] = Field(default_factory=list)


class PeerVerdictTelemetry(BaseModel):
    """Execution telemetry and token provenance for peer interactions (ADR-0064)."""

    model_config = ConfigDict(extra="forbid")

    session_id: str
    primary_model: str = "unknown"
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_read_tokens: int = 0
    total_tokens: int = 0
    model_calls: int = 1
    turn_count: int = 1
    cost_usd: float = 0.0
    cost_mode: CostMode = "estimated"
    duration_seconds: float = 0.0
    failover_overhead_seconds: float = 0.0
    degraded_reasoning: bool = False


class ProfileTelemetryItem(BaseModel):
    """Telemetry breakdown item for a single peer agent profile (ADR-0065)."""

    model_config = ConfigDict(extra="ignore")

    model: str
    session_id: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_read_tokens: int = 0
    total_tokens: int = 0
    cost_usd: float = 0.0
    duration_seconds: float = 0.0


class CombinedTelemetry(BaseModel):
    """Consolidated telemetry aggregated across multi-agent executions (ADR-0065)."""

    model_config = ConfigDict(extra="ignore")

    total_tokens: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_read_tokens: int = 0
    cost_usd: float = 0.0
    wall_seconds: float = 0.0
    sum_agent_seconds: float = 0.0
    cost_mode: CostMode = "exact"
    profile_breakdown: dict[str, ProfileTelemetryItem] = Field(default_factory=dict)


class PeerVerdictBlock(BaseModel):
    """Structured verdict issued by a peer agent in response to a prompt."""

    model_config = ConfigDict(extra="ignore")

    request_id: str
    conversation_id: str | None = None
    task_id: str | None = None
    spoke_name: str | None = None
    tags: list[str] | None = None
    verdict: VerdictType
    conditions: list[PeerCondition] = Field(default_factory=list)
    risk_score: int | None = Field(default=None, ge=1, le=5)
    effort: EffortType | None = None
    summary: str = ""
    timestamp: str | None = None
    reviewed_files_sha256: dict[str, str] | None = None
    telemetry: PeerVerdictTelemetry | CombinedTelemetry | None = None

    @field_validator("conversation_id", "task_id", mode="before")
    @classmethod
    def _clean_verdict_optional_id(cls, v: Any) -> str | None:
        return _sanitize_optional_id(v)

    @field_validator("spoke_name", mode="before")
    @classmethod
    def _clean_verdict_spoke_name(cls, v: Any) -> str | None:
        return _sanitize_spoke_slug(v)

    @field_validator("timestamp", mode="before")
    @classmethod
    def _clean_verdict_timestamp(cls, v: Any) -> str | None:
        return _sanitize_optional_timestamp(v)

    @field_validator("tags", mode="before")
    @classmethod
    def _clean_verdict_tags(cls, v: Any) -> list[str] | None:
        return _parse_tag_list(v) or None

    @field_validator("risk_score", mode="before")
    @classmethod
    def _normalize_risk_score(cls, v: Any) -> Any:
        if isinstance(v, float):
            if 0.0 <= v < 1.0:
                return max(1, min(5, int(round(v * 5)) or 1))
            if 1.0 <= v <= 5.0:
                return int(round(v))
        return v

    @field_validator("effort", mode="before")
    @classmethod
    def _normalize_effort(cls, v: Any) -> Any:
        if not isinstance(v, str) or not v.strip():
            return None
        parts = [t for t in re.split(r"[\s—–\-:/,;()]+", v.strip().upper()) if t]
        if not parts:
            return None
        head = parts[0]
        if head in ("XS", "S", "M", "L", "XL"):
            return head
        return _EFFORT_ALIASES.get(head)

    @field_validator("verdict", mode="before")
    @classmethod
    def _normalize_verdict(cls, v: Any) -> Any:
        if isinstance(v, str):
            cleaned = v.strip().upper().replace(" ", "_").replace("-", "_")
            return _VERDICT_ALIASES.get(cleaned, cleaned)
        return v

    @field_validator("conditions", mode="before")
    @classmethod
    def _normalize_conditions(cls, v: Any) -> list[Any]:
        if not isinstance(v, (list, tuple)):
            return []
        normalized: list[Any] = []
        for i, item in enumerate(v):
            if isinstance(item, str):
                normalized.append(
                    {"id": f"COND-{i + 1:02d}", "description": item, "blocking": True}
                )
            elif isinstance(item, dict):
                normalized.append(_normalize_condition_dict(item, i))
            else:
                normalized.append(item)
        return normalized


class PeerConsensusReport(BaseModel):
    """Aggregated consensus report synthesized from multi-agent peer reviews (ADR-0065)."""

    model_config = ConfigDict(extra="ignore")

    request_id: str
    verdict: VerdictType
    risk_score: int = Field(default=1, ge=1, le=5)
    summary: str
    expected_profiles: list[str]
    completed_profiles: list[str]
    failed_profiles: list[str] = Field(default_factory=list)
    individual_verdicts: dict[str, PeerVerdictBlock] = Field(default_factory=dict)
    conditions: list[PeerCondition] = Field(default_factory=list)
    reviewed_files_sha256: dict[str, str] | None = None
    combined_telemetry: CombinedTelemetry | None = None
    created_at: str = Field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )


class AutoApplyResult(BaseModel):
    """Result of Level-3 autonomous loopback patch application and verification (ADR-0065)."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    success: bool
    gate_verdict: VerdictType
    rollback_proven: bool
    preimage_sha256: dict[str, str] = Field(default_factory=dict)
    report: Any = None
    summary: str = ""
    transaction_id: str = ""
    modified_files: list[str] = Field(default_factory=list)


from ._peer_frontmatter import (  # noqa: E402, F401
    FENCED_YAML_PATTERN as FENCED_YAML_PATTERN,
)
from ._peer_frontmatter import (
    FRONTMATTER_PATTERN as FRONTMATTER_PATTERN,
)
from ._peer_frontmatter import (
    INLINE_FRONTMATTER_PATTERN as INLINE_FRONTMATTER_PATTERN,
)
from ._peer_frontmatter import (
    _apply_envelope_doc_and_session_aliases as _apply_envelope_doc_and_session_aliases,
)
from ._peer_frontmatter import (
    _coerce_doc_list as _coerce_doc_list,
)
from ._peer_frontmatter import (
    _coerce_frontmatter_risk_score as _coerce_frontmatter_risk_score,
)
from ._peer_frontmatter import (
    _extract_all_frontmatter_blocks as _extract_all_frontmatter_blocks,
)
from ._peer_frontmatter import (
    _first_str as _first_str,
)
from ._peer_frontmatter import (
    _normalize_envelope_frontmatter as _normalize_envelope_frontmatter,
)
from ._peer_frontmatter import (
    _registry_timestamp as _registry_timestamp,
)
from ._peer_frontmatter import (
    _sort_key_latest_exchange as _sort_key_latest_exchange,
)
from ._peer_frontmatter import (
    _unwrap_nested_verdict_dict as _unwrap_nested_verdict_dict,
)
from ._peer_frontmatter import (
    extract_frontmatter as extract_frontmatter,
)
from ._peer_frontmatter import (
    parse_envelope_from_md as parse_envelope_from_md,
)
from ._peer_frontmatter import (
    parse_verdict_from_md as parse_verdict_from_md,
)
from ._peer_frontmatter import (
    render_prompt_header as render_prompt_header,
)
from ._peer_frontmatter import (
    render_verdict_header as render_verdict_header,
)


def build_anchor_handoff_verdict(prompt_content: str | None) -> PeerVerdictBlock:
    """Builds a HANDOFF verdict envelope for fast-path anchor patches."""
    envelope = parse_envelope_from_md(prompt_content or "")
    return PeerVerdictBlock(
        request_id=envelope.request_id if envelope else "req-auto",
        verdict="HANDOFF",
        summary="Fast-path anchor patch generated; pending orchestrator apply and verification.",
    )
