"""_peer_frontmatter.py - YAML frontmatter parsing, normalization, and rendering helpers for Peer Exchange."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from ._peer_yaml import safe_load_frontmatter_yaml

if TYPE_CHECKING:
    from ._peer_models import PeerPromptEnvelope, PeerVerdictBlock

FRONTMATTER_PATTERN = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)
INLINE_FRONTMATTER_PATTERN = re.compile(
    r"(?:^|\r?\n|(?<=[.!*`]))---\s*\r?\n(.*?)(?=(\r?\n---\s*(?:\r?\n|$)))", re.DOTALL
)
FENCED_YAML_PATTERN = re.compile(r"```(?:yaml|yml)\s*\r?\n(.*?)\r?\n```", re.DOTALL | re.IGNORECASE)
_UNCLOSED_OPEN_RE = re.compile(r"^---\s*\r?\n")
_CLOSING_FENCE_LINE_RE = re.compile(r"(?:^|\r?\n)---\s*(?:\r?\n|$)")
_MD_HEADING_BOUNDARY_RE = re.compile(r"\r?\n(?=#{1,6}[ \t]+\S)")
_MAX_UNCLOSED_YAML_BYTES = 65_536
_NESTED_VERDICT_KEYS: tuple[str, ...] = ("PeerVerdictBlock", "peer_verdict", "verdict_block")
_FRONTMATTER_KEYS: tuple[str, ...] = (
    "verdict",
    "from_agent",
    "author",
    "from",
    "sender",
    "request_id",
    "task_id",
    "id",
    "question",
    "profile",
    "output_path",
    "request_type",
    "task_type",
)
_ENVELOPE_MARKER_KEYS: frozenset[str] = frozenset(
    {
        "from_agent",
        "sender",
        "author",
        "from",
        "to_agent",
        "recipient",
        "target",
        "to",
        "request_id",
        "task_id",
        "id",
        "subject",
        "question",
        "chapter",
        "title",
        "wave",
        "output_path",
        "output_file",
        "profile",
        "resume_session_id",
        "session_id",
        "request_type",
        "task_type",
        "target_files",
        "target_scope",
    }
)
_ENVELOPE_ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        "request_id",
        "from_agent",
        "to_agent",
        "request_type",
        "subject",
        "timestamp",
        "source_documents",
        "output_path",
        "context",
        "profile",
        "max_turns",
        "target_files",
        "resume_session_id",
        "fork_session",
        "conversation_id",
        "task_id",
        "spoke_name",
        "tags",
    }
)
_REQUEST_TYPE_ALIASES: dict[str, str] = {
    "signoff": "review",
    "signoff_diff": "verify",
    "reverify": "verify",
    "re-verify": "verify",
    "re_verify": "verify",
    "verification": "verify",
    "code_review": "review",
    "editorial_review": "review",
    "architecture_review": "review",
    "architectural_and_editorial_review": "review",
    "arch_audit": "audit",
    "audit_plan": "audit",
    "audit_direct": "audit",
    "deep_spec_audit": "audit",
    "plan": "discuss",
    "brainstorm": "discuss",
    "discussion": "discuss",
    "consultation": "consult",
}
_PROFILE_ALIASES: dict[str, str] = {
    "discuss": "audit_plan",
    "code_audit": "code_review",
    "review": "code_review",
    "audit": "arch_audit",
    "signoff": "signoff_diff",
}


def _unwrap_nested_verdict_dict(data: Any) -> dict[str, Any] | None:
    """Unwraps nested PeerVerdictBlock/peer_verdict dict if present while preserving sibling keys."""
    if not isinstance(data, dict):
        return None
    for key in _NESTED_VERDICT_KEYS:
        inner = data.get(key)
        if isinstance(inner, dict):
            return {k: v for k, v in data.items() if k != key} | inner
    return data


def _extract_unclosed_eof_verdict_block(content: str) -> list[tuple[dict[str, Any], str]]:
    """Recover a verdict YAML block missing its closing '---' before a heading or EOF."""
    m_open = _UNCLOSED_OPEN_RE.match(content)
    if not m_open:
        return []
    rest = content[m_open.end() :]
    candidates: list[tuple[str, str]] = []
    if m_head := _MD_HEADING_BOUNDARY_RE.search(rest):
        candidates.append((rest[: m_head.start()], rest[m_head.end() :]))
    candidates.append((rest, ""))
    for yaml_part, body_part in candidates:
        if len(yaml_part.encode("utf-8")) > _MAX_UNCLOSED_YAML_BYTES:
            continue
        if _CLOSING_FENCE_LINE_RE.search(yaml_part):
            continue
        try:
            data = _unwrap_nested_verdict_dict(safe_load_frontmatter_yaml(yaml_part))
        except Exception:
            continue
        if isinstance(data, dict) and "verdict" in data and "request_id" in data:
            return [(data, body_part)]
    return []


def _extract_all_frontmatter_blocks(md_content: str) -> list[tuple[dict[str, Any], str]]:
    """Extracts all valid YAML frontmatter dicts and their trailing bodies from markdown text."""
    if not md_content:
        return []
    content = md_content.lstrip()
    if content.startswith("```"):
        content = re.sub(r"^```[a-zA-Z0-9_-]*\r?\n", "", content)
    blocks: list[tuple[dict[str, Any], str]] = []
    consumed_until = 0
    if content.startswith("---"):
        match = FRONTMATTER_PATTERN.match(content)
        if match:
            try:
                data = _unwrap_nested_verdict_dict(safe_load_frontmatter_yaml(match.group(1)))
                if data is not None:
                    blocks.append((data, content[match.end() :]))
                    consumed_until = match.end()
            except Exception:
                pass
    for match in INLINE_FRONTMATTER_PATTERN.finditer(content):
        if match.start() < consumed_until or (blocks and match.start() == 0):
            continue
        try:
            data = _unwrap_nested_verdict_dict(safe_load_frontmatter_yaml(match.group(1)))
            if data is not None and any(k in data for k in _FRONTMATTER_KEYS):
                closing_end = match.end() + len(match.group(2))
                blocks.append((data, content[closing_end:]))
                consumed_until = closing_end
        except Exception:
            continue
    if not blocks:
        for match in FENCED_YAML_PATTERN.finditer(md_content):
            try:
                data = _unwrap_nested_verdict_dict(safe_load_frontmatter_yaml(match.group(1)))
                if data is not None and any(k in data for k in _FRONTMATTER_KEYS):
                    blocks.append((data, md_content[match.end() :]))
            except Exception:
                continue
    if not blocks and content.startswith("---"):
        blocks = _extract_unclosed_eof_verdict_block(content)
    return blocks


def extract_frontmatter(md_content: str) -> tuple[dict[str, Any] | None, str]:
    """Extracts raw YAML frontmatter dictionary and remaining body from markdown content."""
    blocks = _extract_all_frontmatter_blocks(md_content)
    if not blocks:
        return None, md_content
    for data, body in blocks:
        if "verdict" in data:
            return data, body
    return blocks[0]


def _coerce_doc_list(raw: Any) -> list[str]:
    """Coerces string or dict items into a clean list of file path strings."""
    if not isinstance(raw, (list, tuple)):
        return []
    out: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            val = str(item.get("path") or item.get("file") or "").strip()
        else:
            val = str(item or "").strip()
        if val:
            out.append(val)
    return out


def _apply_envelope_doc_and_session_aliases(data: dict[str, Any], d: dict[str, Any]) -> None:
    """Applies document list coercions and session_id resume aliases onto normalized envelope dict."""
    if "source_documents" in data or "context_files" in data:
        d["source_documents"] = _coerce_doc_list(
            data.get("source_documents") or data.get("context_files")
        )
    if "target_files" in data or "target_scope" in data:
        d["target_files"] = _coerce_doc_list(data.get("target_files") or data.get("target_scope"))
    if "resume_session_id" not in d and data.get("session_id"):
        d["resume_session_id"] = str(data["session_id"]).strip()
        if data.get("stage") == 3 or d.get("profile") == "signoff_diff":
            d.setdefault("fork_session", True)


_PEER_AGENT_PREFIXES: tuple[str, ...] = (  # ccba:allow-raw-model
    "grok",
    "claude",
    "gemini",
    "qwen-local",
    "local-coder",
)
_PEER_AGENT_EXACT: frozenset[str] = frozenset({"peer", "auditor"})
_LEAD_AGENT_EXACT: frozenset[str] = frozenset({"antigravity", "agy"})


def _normalize_agent_identity(raw: str, *, default: str) -> str:
    """Normalizes common peer/lead model aliases into AgentIdentity literals."""
    s = str(raw or "").strip()
    if not s:
        return default
    low = s.lower()
    if low in _LEAD_AGENT_EXACT:
        return "antigravity"
    if low in _PEER_AGENT_EXACT or low.startswith(_PEER_AGENT_PREFIXES):
        return "grok"
    return s


def _first_str(data: dict[str, Any], keys: tuple[str, ...], default: str = "") -> str:
    """Returns stripped string for the first truthy key found in data, else default."""
    for k in keys:
        if data.get(k):
            return str(data[k]).strip()
    return default


def _normalize_envelope_frontmatter(
    data: dict[str, Any], prompt_path: Path | None = None
) -> dict[str, Any] | None:
    """Normalizes common agent frontmatter aliases and defaults into canonical PeerPromptEnvelope fields."""
    from ._peer_models import _parse_tag_list, _sanitize_optional_id, _sanitize_spoke_slug

    if "verdict" in data or not any(k in data for k in _ENVELOPE_MARKER_KEYS):
        return None
    d = {k: v for k, v in data.items() if k in _ENVELOPE_ALLOWED_KEYS}
    req_id = _first_str(
        data, ("request_id", "task_id", "id"), prompt_path.stem.strip() if prompt_path else ""
    )
    if not req_id:
        return None
    d["request_id"] = req_id
    d["from_agent"] = _normalize_agent_identity(
        _first_str(data, ("from_agent", "sender", "author", "from"), "antigravity"),
        default="antigravity",
    )
    d["to_agent"] = _normalize_agent_identity(
        _first_str(data, ("to_agent", "recipient", "target", "to"), "grok"),
        default="grok",
    )
    raw_rt = _first_str(data, ("request_type", "task_type", "type"), "review").lower()
    d["request_type"] = _REQUEST_TYPE_ALIASES.get(raw_rt, raw_rt)
    if d.get("profile") is not None:
        raw_p = str(d["profile"]).strip().lower()
        d["profile"] = _PROFILE_ALIASES.get(raw_p, raw_p)
    d["subject"] = _first_str(data, ("subject", "question", "chapter", "title", "wave"), req_id)
    stem = (
        re.sub(r"^prompt_(?:grok_)?", "", prompt_path.stem, flags=re.IGNORECASE)
        if prompt_path
        else req_id
    )
    d["output_path"] = _first_str(data, ("output_path", "output_file"), f"grok_{stem}.md")
    _apply_envelope_doc_and_session_aliases(data, d)
    d["conversation_id"] = _sanitize_optional_id(data.get("conversation_id"))
    d["task_id"] = _sanitize_optional_id(data.get("task_id"))
    d["spoke_name"] = _sanitize_spoke_slug(data.get("spoke_name") or data.get("spoke"))
    d["tags"] = _parse_tag_list(data.get("tags"))
    return d


def parse_envelope_from_md(
    md_content: str, prompt_path: Path | None = None
) -> PeerPromptEnvelope | None:
    """Parses PeerPromptEnvelope from markdown frontmatter with alias normalization."""
    from ._peer_models import PeerPromptEnvelope

    for data, _ in _extract_all_frontmatter_blocks(md_content):
        if "from_agent" in data:
            try:
                return PeerPromptEnvelope.model_validate(data)
            except Exception:
                pass
        norm = _normalize_envelope_frontmatter(data, prompt_path=prompt_path)
        if norm is not None:
            try:
                return PeerPromptEnvelope.model_validate(norm)
            except Exception:
                continue
    return None


def explain_envelope_error(md_content: str, prompt_path: Path | None = None) -> str | None:
    """Returns specific normalized PeerPromptEnvelope ValidationError details, or None."""
    from pydantic import ValidationError  # noqa: PLC0415

    from ._peer_models import PeerPromptEnvelope

    for data, _ in _extract_all_frontmatter_blocks(md_content):
        norm = _normalize_envelope_frontmatter(data, prompt_path=prompt_path)
        candidate = norm if norm is not None else data
        try:
            PeerPromptEnvelope.model_validate(candidate)
        except ValidationError as exc:
            details = "; ".join(
                f"{'.'.join(str(p) for p in err.get('loc') or ()) or 'envelope'}: {err.get('msg', 'invalid')}"
                for err in exc.errors()[:3]
            )
            return details or str(exc)
    return None


def _coerce_frontmatter_risk_score(raw: Any) -> Any:
    """Coerces out-of-range or string/fraction LLM frontmatter risk_score scales into 1..5."""
    if isinstance(raw, str):
        s = raw.strip()
        frac = re.match(r"^(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)$", s)
        if frac:
            num, den = float(frac.group(1)), float(frac.group(2))
            if den <= 0:
                return 1
            scaled = (num / den * 5.0) if den > 5.0 else num
            return max(1, min(5, int(round(scaled))))
        try:
            raw = float(s)
        except ValueError:
            return raw
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return raw
    if isinstance(raw, float) and 0.0 < raw < 1.0:
        return raw
    if raw <= 0:
        return 1
    if raw <= 5:
        return int(round(raw))
    if raw <= 10:
        return max(1, min(5, int(round(raw / 2))))
    if raw <= 100:
        return max(1, min(5, int(round(raw / 20))))
    return 5


def parse_verdict_from_md(md_content: str) -> PeerVerdictBlock | None:
    """Parses PeerVerdictBlock from markdown frontmatter."""
    from ._peer_models import PeerVerdictBlock

    for data, _ in _extract_all_frontmatter_blocks(md_content):
        if "verdict" not in data:
            continue
        cand = (
            {**data, "risk_score": _coerce_frontmatter_risk_score(data["risk_score"])}
            if "risk_score" in data
            else data
        )
        try:
            return PeerVerdictBlock.model_validate(cand)
        except Exception:
            continue
    return None


def render_prompt_header(envelope: PeerPromptEnvelope) -> str:
    """Renders YAML frontmatter block for a prompt envelope."""
    payload = envelope.model_dump(exclude_none=True)
    yaml_str = yaml.dump(payload, sort_keys=False, allow_unicode=True)
    return f"---\n{yaml_str}---\n"


def render_verdict_header(verdict: PeerVerdictBlock) -> str:
    """Renders YAML frontmatter block for a verdict block."""
    payload = verdict.model_dump(exclude_none=True)
    tel = payload.get("telemetry")
    if isinstance(tel, dict) and float(tel.get("failover_overhead_seconds") or 0.0) == 0.0:
        tel.pop("failover_overhead_seconds", None)
    yaml_str = yaml.dump(payload, sort_keys=False, allow_unicode=True)
    return f"---\n{yaml_str}---\n"


def _registry_timestamp(
    envelope: PeerPromptEnvelope | None,
    verdict: PeerVerdictBlock | None,
) -> str:
    """Prefer a verdict frontmatter timestamp, then the prompt envelope timestamp."""
    if verdict is not None and verdict.timestamp:
        return str(verdict.timestamp)
    if envelope is not None and envelope.timestamp:
        return str(envelope.timestamp)
    return ""


def _sort_key_latest_exchange(item: dict[str, Any]) -> tuple[float, str, str]:
    """Newer mtime, then newer ISO timestamp, then greater filename."""
    return (
        round(float(item.get("mtime", 0.0)), 4),
        str(item.get("timestamp") or ""),
        item["path"].name,
    )
