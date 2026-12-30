"""_peer_session_discovery.py - Acyclic session discovery, sticky/high-risk guards, and queue hygiene."""

from __future__ import annotations

import datetime
import json
import os
import re
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from ._peer_models import parse_envelope_from_md, parse_verdict_from_md
from ._peer_profiles import is_non_reasoning_model

_STAGE_PREFIX_RE = re.compile(
    r"^(?:final[-_])?(?:signoff|acceptance|review[-_]plan|review[-_]walkthrough|review|discuss|plan|arch[-_]audit|arch|audit)[-_]+",
    re.IGNORECASE,
)
_ROUND_SUFFIX_RE = re.compile(
    r"(?:[-_](?:v[1-9]|r[1-9]|p[1-9]|round[1-9]?|pass[1-9]|turn[1-9]|stage[1-9]|supplemental|followup|follow[-_]up|recheck|reverify|re[-_]verify|signoff|final[-_]?signoff|final[-_]?acceptance|retry|audit|plan|00[1-9]))+$",
    re.IGNORECASE,
)
_TRAILING_PHASE_RE = re.compile(
    r"(?:[-_](?:plan|code|review|audit|arch|impl|post[-_]impl|diff|check))+$",
    re.IGNORECASE,
)
_EXPLICIT_ROUND1_TAIL_RE = re.compile(
    r"(?:^|[-_])(?:001|v1|r1|p1|pass1|round1|turn1|stage1)$",
    re.IGNORECASE,
)
_TAIL_FOLLOWUP_RE = re.compile(
    r"(?:[-_](?:v[2-9]|r[2-9]|p[2-9]|round[2-9]|pass[2-9]|turn[2-9]|stage[2-9]|00[2-9]"
    r"|supplemental|followup|follow[-_]up|recheck|reverify|re[-_]verify"
    r"|signoff|final[-_]?signoff|final[-_]?acceptance|retry))+$",
    re.IGNORECASE,
)
_STRICT_PASS2_TAIL_RE = re.compile(
    r"(?:^|[-_])(?:v[2-9]|r[2-9]|p[2-9]|round[2-9]|pass[2-9]|turn[2-9]|stage[2-9]|00[2-9])"
    r"(?:[-_](?:signoff|final[-_]?signoff|final[-_]?acceptance|followup|follow[-_]up"
    r"|recheck|reverify|re[-_]verify|retry|supplemental))*$",
    re.IGNORECASE,
)
_PREFIX_ROLE_RE = re.compile(
    r"^(?:prompt_grok_review_|prompt_grok_|prompt_|grok_response_|grok_review_|grok_implementation_|grok_implement_|grok_|response_|verdict_|req[-_])+",
    re.IGNORECASE,
)
_OPT_OUT_RESUME_TOKENS: frozenset[str] = frozenset({"new", "none", "false", "0"})
_RESUMED_BLOAT_MAX_LINES = 400
_RESUMED_BLOAT_MAX_BYTES = 20_480
_MAX_RESUME_AGE_SECONDS = 43_200.0
_VERDICT_FILE_PREFIXES: tuple[str, ...] = ("grok_", "verdict_", "response_grok_", "response_")
_CODE_AUDIT_PROFILES: frozenset[str] = frozenset(
    {"arch_audit", "code_review", "audit_direct", "agentic_code", "patch_fast"}
)
_PLAN_AUDIT_PROFILES: frozenset[str] = frozenset({"audit_plan", "deep_spec_audit"})
_PLAN_PHASE_RE = re.compile(r"(?:^|[-_.])plan(?:[-_.]|$)", re.IGNORECASE)
_NON_PHASE_PLAN_RE = re.compile(r"(?:floor|site|master|key|roof)[-_]plan", re.IGNORECASE)
_HIGH_RISK_VERDICTS: frozenset[str] = frozenset({"REJECT", "REJECT_PLAN"})
_HIGH_RISK_SCORE_THRESHOLD = 5
_HIGH_RISK_BLOCKING_THRESHOLD = 5
_CHAT_TAIL_MAX_READ_BYTES = 2 * 1024 * 1024


def _strip_trailing_phase(value: str) -> str:
    """Return stem with trailing phase labels stripped for round-marker inspection."""
    return _TRAILING_PHASE_RE.sub("", Path(value).stem.strip())


def is_explicit_round1_identifier(value: str) -> bool:
    """Return True when identifier carries an explicit Round-1 tail marker (-001/_v1/_r1/_p1)."""
    stripped = _strip_trailing_phase(value)
    return bool(stripped and _EXPLICIT_ROUND1_TAIL_RE.search(stripped))


def has_followup_round_marker(value: str) -> bool:
    """Return True when identifier ends with a Pass 2..9 or follow-up marker (vetoing Round 1)."""
    stripped = _strip_trailing_phase(value)
    if not stripped or _EXPLICIT_ROUND1_TAIL_RE.search(stripped):
        return False
    return bool(_TAIL_FOLLOWUP_RE.search(stripped))


def has_strict_pass2_round_suffix(value: str) -> bool:
    """Return True when identifier ends with a numeric Pass 2..9 round marker (not mid-slug v25)."""
    stripped = _strip_trailing_phase(value)
    if not stripped or _EXPLICIT_ROUND1_TAIL_RE.search(stripped):
        return False
    return bool(_STRICT_PASS2_TAIL_RE.search(stripped))


def _normalize_thread_stem(value: str) -> str:
    """Normalizes a request_id or filename stem by stripping prefixes, date tokens, and round suffixes."""
    cleaned = Path(value).stem.strip().lower()
    cleaned = _PREFIX_ROLE_RE.sub("", cleaned)
    cleaned = re.sub(r"^\d{8}[-_]+", "", cleaned)
    cleaned = _STAGE_PREFIX_RE.sub("", cleaned)
    cleaned = _ROUND_SUFFIX_RE.sub("", cleaned)
    return re.sub(r"[-_]+", "_", cleaned).strip("_")


def _has_round_suffix(value: str) -> bool:
    """Checks whether a request_id or filename stem carries a follow-up round/version marker."""
    return has_followup_round_marker(value)


def _parse_iso_ts(raw_ts: str | None) -> float | None:
    """Parses ISO-8601 timestamp string into epoch seconds, or None if invalid/missing."""
    if raw_ts:
        try:
            dt = datetime.datetime.fromisoformat(str(raw_ts).strip().replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
            return dt.timestamp()
        except Exception:
            pass
    return None


def _is_stale_prompt(item: dict[str, Any], env: Any, ref_ts: float, max_age_seconds: float) -> bool:
    """Returns True if prompt age exceeds max_age_seconds using min(mtime, envelope timestamp)."""
    if max_age_seconds <= 0 or ref_ts <= 0:
        return False
    mtime = float(item.get("mtime", 0.0))
    env_ts = _parse_iso_ts(getattr(env, "timestamp", None))
    birth_ts = (
        min(mtime, env_ts)
        if (env_ts is not None and mtime > 0)
        else (env_ts if env_ts is not None else mtime)
    )
    return (ref_ts - birth_ts) > max_age_seconds


def _extract_clean_doc_set(envelope: Any) -> set[str]:
    """Returns normalized document/target path set excluding internal .md/peer_exchange paths."""
    if envelope is None:
        return set()
    raw = (getattr(envelope, "source_documents", None) or []) + (
        getattr(envelope, "target_files", None) or []
    )
    return {
        str(d).strip()
        for d in raw
        if str(d).strip() and not str(d).strip().startswith(".md/peer_exchange/")
    }


def _has_plan_phase_token(*texts: str) -> bool:
    """Returns True if any identifier contains a phase-level `plan` segment (excluding AEC nouns)."""
    for raw in texts:
        cleaned = _NON_PHASE_PLAN_RE.sub("", str(raw or ""))
        if _PLAN_PHASE_RE.search(cleaned):
            return True
    return False


def _is_prior_plan_session(prior_env: Any, verdict: Any, verdict_name: str) -> bool:
    """Returns True when a prior prompt/verdict pair belongs to the Plan Audit phase."""
    p_prof = getattr(prior_env, "profile", None) if prior_env is not None else None
    p_req = getattr(prior_env, "request_type", None) if prior_env is not None else None
    v_type = getattr(verdict, "verdict", None)
    if v_type in ("APPROVE_PLAN", "REVISE_PLAN", "REJECT_PLAN") or p_prof in _PLAN_AUDIT_PROFILES:
        return True
    if p_prof in _CODE_AUDIT_PROFILES:
        return False
    if p_req == "plan":
        return True
    has_tok = _has_plan_phase_token(verdict_name, str(getattr(verdict, "request_id", "") or ""))
    if p_req == "discuss" or v_type in ("FINAL_ACCEPT", "APPROVE_WITH_CONDITIONS", "APPROVE"):
        return has_tok
    return False


def _is_code_phase_target(envelope: Any, effective_profile: str | None = None) -> bool:
    """Returns True when the current dispatch targets post-implementation code review/audit."""
    if envelope is None and not effective_profile:
        return False
    prof = effective_profile or (
        getattr(envelope, "profile", None) if envelope is not None else None
    )
    if prof in _CODE_AUDIT_PROFILES:
        return True
    if prof in _PLAN_AUDIT_PROFILES or prof == "signoff_diff":
        return False
    req_type = getattr(envelope, "request_type", None) if envelope is not None else None
    if req_type in ("review", "audit", "implement"):
        return not _has_plan_phase_token(
            str(getattr(envelope, "request_id", "") or ""),
            str(getattr(envelope, "output_path", "") or ""),
        )
    return False


def _is_plan_phase_target(envelope: Any, effective_profile: str | None = None) -> bool:
    """Returns True when the current dispatch targets the Plan Audit phase (excluding discuss)."""
    if envelope is None and not effective_profile:
        return False
    req_type = getattr(envelope, "request_type", None) if envelope is not None else None
    if req_type == "discuss":
        return False
    prof = effective_profile or (
        getattr(envelope, "profile", None) if envelope is not None else None
    )
    if prof in _PLAN_AUDIT_PROFILES:
        return True
    if prof in _CODE_AUDIT_PROFILES:
        return False
    env_prof = getattr(envelope, "profile", None) if envelope is not None else None
    if env_prof in _PLAN_AUDIT_PROFILES:
        return True
    if env_prof in _CODE_AUDIT_PROFILES:
        return False
    if req_type == "plan":
        return True
    if req_type in ("review", "audit", "verify"):
        return _has_plan_phase_token(
            str(getattr(envelope, "request_id", "") or ""),
            str(getattr(envelope, "output_path", "") or ""),
        )
    return False


def _collect_prior_verdict_sessions(
    peer_dir: Path, cur_req_id: str, cur_out_name: str, p_iso: float | None, p_mtime: float
) -> tuple[dict[str, Any], list[tuple[float, float, str, Any, str]]]:
    """Scans peer_dir deterministically for prior prompt envelopes and verdicts with valid session_id."""
    prompts_by_req: dict[str, Any] = {}
    raw_verdicts: list[tuple[float, str, int, Any, str]] = []
    if not peer_dir.is_dir():
        return prompts_by_req, []
    for entry in sorted(os.scandir(peer_dir), key=lambda e: e.name):
        if not entry.is_file() or not entry.name.endswith(".md") or entry.name.startswith("."):
            continue
        try:
            p = Path(entry.path)
            text, mtime = p.read_text(encoding="utf-8"), entry.stat().st_mtime
        except (OSError, UnicodeDecodeError):
            continue
        if entry.name.startswith("prompt_"):
            env = parse_envelope_from_md(text, prompt_path=p)
            if env and env.request_id:
                prompts_by_req[env.request_id] = env
        elif entry.name.startswith(_VERDICT_FILE_PREFIXES) and entry.name != cur_out_name:
            from ._door_evidence import extract_verdict_indexable_sids  # noqa: PLC0415

            v = parse_verdict_from_md(text)
            sids = extract_verdict_indexable_sids(v) if v else []
            if v and v.request_id != cur_req_id and sids:
                for sid_idx, sid in enumerate(sids):
                    raw_verdicts.append((mtime, entry.name, sid_idx, v, sid))
    ranked: list[tuple[float, float, str, int, Any, str]] = []
    for mt, v_name, sid_idx, v, sid in raw_verdicts:
        p_env = prompts_by_req.get(v.request_id)
        if not hasattr(v.telemetry, "session_id") and (
            p_env is None
            or getattr(p_env, "request_type", None) == "plan"
            or _is_prior_plan_session(p_env, v, v_name)
        ):
            continue
        v_iso = _parse_iso_ts(v.timestamp or (p_env.timestamp if p_env else None))
        delta_sec = (p_iso - v_iso) if (p_iso is not None and v_iso is not None) else (p_mtime - mt)
        if -60.0 <= delta_sec <= _MAX_RESUME_AGE_SECONDS:
            ranked.append((delta_sec, mt, v_name, sid_idx, v, sid))
    ranked.sort(key=lambda item: (round(item[0], 4), -round(item[1], 4), item[2], item[3]))
    verdicts = [(d, mt, vn, v, sid) for d, mt, vn, _, v, sid in ranked]
    return prompts_by_req, verdicts


def _is_phase_mismatched(
    prior_env: Any,
    verdict: Any,
    v_name: str,
    *,
    block_plan: bool,
    block_code: bool,
) -> bool:
    """Return True when a candidate verdict violates bidirectional Plan <-> Code phase isolation."""
    prior_is_plan = _is_prior_plan_session(prior_env, verdict, v_name)
    if block_plan and prior_is_plan:
        return True
    if block_code and not prior_is_plan and getattr(prior_env, "request_type", None) != "discuss":
        return True
    return False


def _match_tier1_stem_session(
    cur_req: str,
    prompt_name: str,
    verdicts: list[tuple[float, float, str, Any, str]],
    prompts_by_req: dict[str, Any] | None = None,
    block_plan_sessions: bool = False,
    block_code_sessions: bool = False,
) -> str | None:
    """Matches follow-up prompt stem against prior verdict request_id or filename stems."""
    req_stem, file_stem = _normalize_thread_stem(cur_req), _normalize_thread_stem(prompt_name)
    for _, _, v_name, v, sid in verdicts:
        if _is_phase_mismatched(
            (prompts_by_req or {}).get(v.request_id),
            v,
            v_name,
            block_plan=block_plan_sessions,
            block_code=block_code_sessions,
        ):
            continue
        vr_stem, vf_stem = _normalize_thread_stem(v.request_id), _normalize_thread_stem(v_name)
        if (req_stem and vr_stem == req_stem) or (file_stem and vf_stem == file_stem):
            return sid
        if (
            req_stem
            and vr_stem
            and (req_stem in vr_stem or vr_stem in req_stem)
            and min(len(req_stem), len(vr_stem)) >= 8
        ):
            return sid
    return None


def _match_tier2_doc_session(
    envelope: Any,
    is_fu: bool,
    block_plan: bool,
    prompts_by_req: dict[str, Any],
    verdicts: list[tuple[float, float, str, Any, str]],
    *,
    block_code: bool = False,
) -> str | None:
    """Matches prior session via document/target_files Jaccard >= 0.5 or active discuss thread."""
    cur_docs, req_type = _extract_clean_doc_set(envelope), getattr(envelope, "request_type", None)
    if not cur_docs:
        return None
    for delta_sec, _, v_name, v, sid in verdicts:
        if _is_phase_mismatched(
            prompts_by_req.get(v.request_id),
            v,
            v_name,
            block_plan=block_plan,
            block_code=block_code,
        ):
            continue
        if (
            not is_fu
            and req_type not in ("verify", "patch", "discuss", "architecture")
            and _has_round_suffix(v_name)
        ):
            continue
        if req_type in ("discuss", "architecture") and not is_fu and delta_sec <= 7200:
            return sid
        p_docs = _extract_clean_doc_set(prompts_by_req.get(v.request_id))
        if p_docs and (
            cur_docs == p_docs or len(cur_docs & p_docs) / len(cur_docs | p_docs) >= 0.5
        ):
            return sid
    return None


def _auto_discover_resume_session_id(
    prompt_path: Path | None, envelope: Any, *, effective_profile: str | None = None
) -> str | None:
    """Discovers prior session_id across 3 tiers with bidirectional Plan <-> Code & Round-1 guards."""
    if prompt_path is None or envelope is None or not prompt_path.parent.is_dir():
        return None
    cur_req = str(getattr(envelope, "request_id", "") or "")
    eff_prof = effective_profile or getattr(envelope, "profile", None)
    is_fu = (
        _has_round_suffix(cur_req)
        or _has_round_suffix(prompt_path.name)
        or eff_prof == "signoff_diff"
    )
    if (
        not is_fu
        and eff_prof != "signoff_diff"
        and (
            is_explicit_round1_identifier(cur_req)
            or is_explicit_round1_identifier(prompt_path.stem)
        )
    ):
        return None
    cur_out = Path(str(getattr(envelope, "output_path", "") or "")).name
    p_mtime = prompt_path.stat().st_mtime if prompt_path.exists() else time.time()
    prompts_by_req, verdicts = _collect_prior_verdict_sessions(
        prompt_path.parent,
        cur_req,
        cur_out,
        _parse_iso_ts(getattr(envelope, "timestamp", None)),
        p_mtime,
    )
    if not verdicts:
        return None
    block_plan = _is_code_phase_target(envelope, eff_prof)
    block_code = _is_plan_phase_target(envelope, eff_prof)
    if is_fu:
        hit = _match_tier1_stem_session(
            cur_req, prompt_path.name, verdicts, prompts_by_req, block_plan, block_code
        )
        if hit:
            return hit
    hit_t2 = _match_tier2_doc_session(
        envelope, is_fu, block_plan, prompts_by_req, verdicts, block_code=block_code
    )
    if hit_t2:
        return hit_t2
    if getattr(envelope, "request_type", None) in ("discuss", "architecture") and not block_plan:
        for delta_sec, _, _, _, sid in verdicts:
            if delta_sec <= 14400:
                return sid
    return None


def _check_resumed_payload_bloat(prompt_path: Path | None, eff_resume: str | None) -> bool:
    """Emits stderr warning when a resumed prompt re-injects full-document payload (>400 lines or >20KB)."""
    if not eff_resume or prompt_path is None or not prompt_path.is_file():
        return False
    try:
        raw_bytes = prompt_path.read_bytes()
        line_count = len(raw_bytes.decode("utf-8", errors="replace").splitlines())
    except OSError:
        return False
    if line_count > _RESUMED_BLOAT_MAX_LINES or len(raw_bytes) > _RESUMED_BLOAT_MAX_BYTES:
        print(
            f"[WARN-RESUMED-PAYLOAD-BLOAT] Prompt '{prompt_path.name}' ({line_count} lines, "
            f"{len(raw_bytes)}B) resumes session {eff_resume} with full-text payload; "
            "prefer sending only conditions resolution + diff.",
            file=sys.stderr,
        )
        return True
    return False


def _resolve_effective_resume_session(
    resume_session_id: str | None,
    envelope: Any,
    prompt_path: Path | None = None,
    *,
    effective_profile: str | None = None,
) -> str | None:
    """Resolves explicit or auto-discovered resume_session_id and checks payload bloat."""
    raw = resume_session_id or (envelope.resume_session_id if envelope is not None else None)
    if raw is not None and str(raw).strip().lower() in _OPT_OUT_RESUME_TOKENS:
        return None
    eff_resume = (
        str(raw).strip()
        if raw
        else _auto_discover_resume_session_id(
            prompt_path, envelope, effective_profile=effective_profile
        )
    )
    _check_resumed_payload_bloat(prompt_path, eff_resume)
    return eff_resume


_PREFIX_BOUNDARY_CHARS: frozenset[str] = frozenset({"-", "_", ":", "/", "."})


def match_sticky_candidate(parent_model: str, candidates: list[str]) -> str | None:
    """Match parent model to candidate slug using longest prefix with delimiter boundary checks."""
    pm = parent_model.strip().lower()
    matches = [
        cand
        for cand in candidates
        if (cl := cand.strip().lower())
        and (
            pm == cl
            or (pm.startswith(cl) and len(pm) > len(cl) and pm[len(cl)] in _PREFIX_BOUNDARY_CHARS)
        )
    ]
    return max(matches, key=lambda c: len(c.strip())) if matches else None


def should_allow_sticky_candidate(
    parent_model: str,
    matched: str,
    candidates: list[str],
    *,
    profile: str | None,
    is_local_fn: Callable[[str], bool],
    is_same_family_fn: Callable[[str], bool],
) -> bool:
    """Return True when sticky promotion of matched is permitted under profile/tier guardrails."""
    if not parent_model or not matched or not candidates:
        return False
    if (
        is_local_fn(parent_model)
        or is_local_fn(matched)
        or is_non_reasoning_model(parent_model)
        or is_non_reasoning_model(matched)
    ):
        return False
    allow_same_family = is_same_family_fn(candidates[0])
    if (is_same_family_fn(parent_model) or is_same_family_fn(matched)) and not allow_same_family:
        return False
    if profile == "signoff_diff" and matched.strip().lower().startswith("grok"):
        try:
            idx = candidates.index(matched)
        except ValueError:
            return False
        if any(is_local_fn(c) or is_non_reasoning_model(c) for c in candidates[:idx]):
            return False
    return True


def _verdict_match_tier(verdict: Any, sid: str) -> int:
    """Return 2 for top-level telemetry.session_id hit, 1 for breakdown-only hit, else 0."""
    tel = getattr(verdict, "telemetry", None)
    if tel is None:
        return 0
    if str(getattr(tel, "session_id", "") or "").strip() == sid:
        return 2
    bd = getattr(tel, "profile_breakdown", None)
    if isinstance(bd, dict) and any(
        str(getattr(item, "session_id", "") or "").strip() == sid for item in bd.values()
    ):
        return 1
    return 0


def _high_risk_reason(verdict: Any) -> str:
    """Return non-empty high-risk reason string if verdict crosses thresholds, else ''."""
    if verdict.verdict in _HIGH_RISK_VERDICTS:
        return f"verdict={verdict.verdict}"
    if (verdict.risk_score or 0) >= _HIGH_RISK_SCORE_THRESHOLD:
        return f"risk_score={verdict.risk_score}"
    blk = sum(1 for c in (verdict.conditions or []) if getattr(c, "blocking", False))
    return f"blocking={blk}" if blk >= _HIGH_RISK_BLOCKING_THRESHOLD else ""


def is_high_risk_parent_session(
    resume_session_id: str | None,
    peer_dir: Path | None = None,
    cwd: Path | None = None,
) -> tuple[bool, str]:
    """Aggregate all matching parent verdicts (preferring top-level sid) to detect high risk."""
    sid = str(resume_session_id or "").strip()
    if not sid or sid.lower() in _OPT_OUT_RESUME_TOKENS:
        return False, ""
    search_dir = (
        peer_dir
        if (peer_dir is not None and peer_dir.is_dir())
        else ((cwd / ".md" / "peer_exchange") if cwd is not None else None)
    )
    if search_dir is None or not search_dir.is_dir():
        return False, ""
    hits: list[tuple[int, str]] = []
    for entry in sorted(os.scandir(search_dir), key=lambda e: e.name):
        if (
            not entry.is_file()
            or not entry.name.endswith(".md")
            or not entry.name.startswith(_VERDICT_FILE_PREFIXES)
        ):
            continue
        try:
            verdict = parse_verdict_from_md(Path(entry.path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        if verdict is not None and (tier := _verdict_match_tier(verdict, sid)) > 0:
            hits.append((tier, _high_risk_reason(verdict)))
    if not hits:
        return False, ""
    max_tier = max(t for t, _ in hits)
    for tier, reason in hits:
        if tier == max_tier and reason:
            return True, reason
    return False, ""


def filter_high_risk_signoff_non_reasoning(
    candidates: list[str],
    resume_session_id: str | None,
    *,
    profile: str | None,
    explicit_model: bool,
    peer_dir: Path | None = None,
    cwd: Path | None = None,
    emit_log: bool = False,
) -> list[str]:
    """Exclude non-reasoning models on signoff_diff when parent verdict is high-risk (fail-open)."""
    if explicit_model or profile != "signoff_diff" or not resume_session_id or not candidates:
        return list(candidates)
    is_hr, reason = is_high_risk_parent_session(resume_session_id, peer_dir=peer_dir, cwd=cwd)
    if not is_hr:
        return list(candidates)
    filtered = [c for c in candidates if not is_non_reasoning_model(c)]
    if filtered and len(filtered) < len(candidates):
        if emit_log:
            sys.stderr.write(
                f"[PEER-HIGH-RISK-SIGNOFF] Skipping non-reasoning models for high-risk parent "
                f"session {str(resume_session_id).strip()[:8]} ({reason}).\n"
            )
            sys.stderr.flush()
        return filtered
    return list(candidates)


def _extract_assistant_text(content: Any) -> str:
    """Extract plain text from a chat_history.jsonl assistant content string or block list."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [
            str(b.get("text") or "")
            for b in content
            if isinstance(b, dict) and b.get("type") in (None, "text", "output_text")
        ]
        return "\n".join(p for p in parts if p)
    return ""


def has_missing_verdict_chat_tail(chat_file: Path) -> bool:
    """Return True when the latest assistant turn after last user message lacks a valid verdict."""
    if not chat_file.is_file():
        return False
    try:
        with chat_file.open("r", encoding="utf-8", errors="replace") as f:
            sz = chat_file.stat().st_size
            if sz > _CHAT_TAIL_MAX_READ_BYTES:
                f.seek(sz - _CHAT_TAIL_MAX_READ_BYTES)
                f.readline()
            lines = f.readlines()
    except OSError:
        return False
    chunks: list[str] = []
    for raw in reversed(lines):
        cleaned = raw.strip(" \t\r\n\x00")
        if not cleaned:
            continue
        try:
            rec = json.loads(cleaned)
        except Exception:
            if '"user"' in cleaned:
                break
            continue
        if not isinstance(rec, dict):
            continue
        rtype = str(rec.get("type") or rec.get("role") or "").lower()
        if rtype == "user":
            break
        if rtype == "assistant":
            txt = _extract_assistant_text(rec.get("content"))
            if txt.strip():
                chunks.append(txt)
    if not chunks:
        return False
    combined = "\n".join(reversed(chunks))
    return parse_verdict_from_md(combined) is None


def _is_strictly_newer(v_ts: float | None, v_mt: float, p_ts: float | None, p_mt: float) -> bool:
    """Return True when verdict timestamp/mtime is strictly newer than prompt timestamp/mtime."""
    if v_ts is not None and p_ts is not None and v_ts != p_ts:
        return v_ts > p_ts
    return v_mt > p_mt


def collect_superseded_prompt_names(registry: dict[str, dict[str, Any]]) -> set[str]:
    """Identify unanswered PROMPT_TO_GROK entries superseded by a strictly newer same-phase verdict."""
    prompts_by_req: dict[str, Any] = {}
    for item in registry.values():
        env = item.get("envelope")
        if item.get("role") == "PROMPT_TO_GROK" and env and getattr(env, "request_id", None):
            prompts_by_req[env.request_id] = env
    answered: list[tuple[float | None, float, str, bool, str, str, str]] = []
    for name, item in registry.items():
        if item.get("role") not in ("GROK_RESPONSE", "GROK_IMPLEMENTATION") or not item.get(
            "verdict"
        ):
            continue
        v = item["verdict"]
        p_env = prompts_by_req.get(v.request_id)
        v_task = str(getattr(v, "task_id", "") or getattr(p_env, "task_id", "") or "").strip()
        v_conv = str(
            getattr(v, "conversation_id", "") or getattr(p_env, "conversation_id", "") or ""
        ).strip()
        v_stem = _normalize_thread_stem(v.request_id) or _normalize_thread_stem(name)
        v_ts = _parse_iso_ts(getattr(v, "timestamp", None) or getattr(p_env, "timestamp", None))
        answered.append(
            (
                v_ts,
                float(item.get("mtime", 0.0)),
                v.request_id,
                _is_prior_plan_session(p_env, v, name),
                v_task,
                v_conv,
                v_stem,
            )
        )
    superseded: set[str] = set()
    for name, item in registry.items():
        env = item.get("envelope")
        if item.get("role") != "PROMPT_TO_GROK" or not env:
            continue
        p_is_plan = _is_plan_phase_target(env, getattr(env, "profile", None))
        p_task = str(getattr(env, "task_id", "") or "").strip()
        p_conv = str(getattr(env, "conversation_id", "") or "").strip()
        p_stem = _normalize_thread_stem(env.request_id) or _normalize_thread_stem(name)
        p_ts, p_mt = _parse_iso_ts(getattr(env, "timestamp", None)), float(item.get("mtime", 0.0))
        for v_ts, v_mt, v_req, v_is_plan, v_task, v_conv, v_stem in answered:
            if (
                v_req == env.request_id
                or v_is_plan != p_is_plan
                or not _is_strictly_newer(v_ts, v_mt, p_ts, p_mt)
            ):
                continue
            same_task = bool(p_task) and p_task == v_task
            same_conv_stem = (
                bool(p_conv) and p_conv == v_conv and len(p_stem) >= 6 and p_stem == v_stem
            )
            if same_task or same_conv_stem:
                superseded.add(name)
                break
    return superseded


def _safe_usage_int(val: Any) -> int:
    """Coerce a non-boolean numeric usage field into a non-negative integer."""
    if isinstance(val, bool) or val is None:
        return 0
    try:
        return max(0, int(val))
    except (TypeError, ValueError):
        return 0


def _resolve_turn_model_id(
    last_turn: Mapping[str, Any] | None, sess: Mapping[str, Any] | None
) -> str:
    """Identify the dominant model ID executed on the latest turn of usage.json."""
    if isinstance(last_turn, Mapping):
        if pm := str(last_turn.get("primaryModelId") or "").strip():
            return pm
        mu = last_turn.get("modelUsage")
        if isinstance(mu, Mapping) and mu:
            ranked = sorted(
                ((str(k).strip(), v) for k, v in mu.items() if str(k).strip()),
                key=lambda item: (
                    -_safe_usage_int(
                        item[1].get("inputTokens") if isinstance(item[1], Mapping) else 0
                    ),
                    item[0],
                ),
            )
            if ranked:
                return ranked[0][0]
    if isinstance(sess, Mapping):
        return str(sess.get("primaryModelId") or "").strip()
    return ""


def compute_usage_context_tokens(
    data: Mapping[str, Any], *, for_local_cross_model: bool = False
) -> int | None:
    """Estimate latest-turn context tokens, optionally stripping cross-model reasoning tokens."""
    turns = data.get("turns")
    last_turn = (
        turns[-1] if isinstance(turns, list) and turns and isinstance(turns[-1], Mapping) else None
    )
    sess = data.get("session") if isinstance(data.get("session"), Mapping) else None
    src = last_turn if last_turn is not None else sess
    if src is None:
        return None
    inp = _safe_usage_int(src.get("inputTokens"))
    outp = _safe_usage_int(src.get("outputTokens"))
    if inp <= 0 and outp <= 0:
        return None
    calls = max(1, _safe_usage_int(src.get("modelCalls")))
    avg_inp = inp // calls
    raw_est = avg_inp + outp
    if not for_local_cross_model:
        return raw_est
    turn_rsn = min(outp, _safe_usage_int(src.get("reasoningTokens")))
    turn_plain_est = avg_inp + (outp - turn_rsn)
    turn_model = _resolve_turn_model_id(last_turn, sess).lower()
    if turn_model.startswith("grok"):
        sess_rsn = _safe_usage_int(sess.get("reasoningTokens")) if sess is not None else 0
        strip_rsn = sess_rsn if sess_rsn > 0 else turn_rsn
        adjusted = raw_est - strip_rsn
        return adjusted if adjusted > 0 else turn_plain_est
    return turn_plain_est
