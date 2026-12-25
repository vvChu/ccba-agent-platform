"""_peer_failover_signals.py - Updates.jsonl failure signal extraction, proxy detection, and reasoning recovery."""

from __future__ import annotations

import ipaddress
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

from ._door_evidence import is_unrecovered_retry_gap, resolve_wasted_usage_model

DEFAULT_ERROR_SNIPPET_MAX_CHARS = 280
DEFAULT_STDERR_SNIPPET_MAX_CHARS = 240
DEFAULT_TERMINAL_COOLDOWN_ABORT_MIN_SECONDS = 60.0
_SUBSCRIPTION_EXHAUSTION_RE = re.compile(
    r"subscription:free-usage-exhausted|rolling\s+24-?hour\s+window", re.IGNORECASE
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
_CLOUD_GROK_PREFIXES: tuple[str, ...] = ("grok-",)  # ccba:allow-raw-model
_QUOTA_PATTERNS = re.compile(
    r"subscription:free-usage-exhausted|"
    r"no\s+eligible\s+accounts\s+are\s+available|all_deployments_in_cooldown|"
    r'"stop_reason"\s*:\s*"rate_limit"|"is_rate_limited"\s*:\s*true|'
    r"\b(?:status\s+)?(?:402|429)\b|rate.?limit|usage.?limit|quota|"
    r"budget\s+exceeded|insufficient.*(?:credit|quota|balance)|billing|spending.?limit",
    re.IGNORECASE,
)
_HTTP_400_403_RE = re.compile(
    r"\b(?:status\s+|HTTP\s+)?(?:400|403)\b|400\s+Bad\s+Request|403\s+Forbidden", re.IGNORECASE
)
_DIRECT_IP_PROXY_RE = re.compile(r"Direct\s+IP\s+access\s+is\s+not\s+allowed", re.IGNORECASE)
_PROXY_ENV_KEYS: tuple[str, ...] = ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy")


class UpdatesFailureSignals(NamedTuple):
    """Structured failure and wasted-usage signals extracted from updates.jsonl."""

    is_quota: bool = False
    message: str = ""
    wasted_tokens: int = 0
    wasted_cost_usd: float = 0.0
    stop_reason: str = ""


def _is_cloud_grok_model(model: str) -> bool:
    """Return True when the candidate slug targets cloud xAI Grok rather than local gateways."""
    return str(model or "").strip().lower().startswith(_CLOUD_GROK_PREFIXES)


def _is_stderr_warnings_only(stderr_text: str) -> bool:
    """Return True when stderr contains non-empty lines that are all harmless warnings."""
    non_empty = [ln.strip() for ln in stderr_text.splitlines() if ln.strip()]
    return bool(non_empty) and all(ln.lower().startswith("warning:") for ln in non_empty)


def _is_loopback_host(host: str) -> bool:
    """Return True when host resolves syntactically to localhost or a loopback IP."""
    cleaned = host.strip().lower().strip("[]")
    if cleaned == "localhost":
        return True
    try:
        return bool(cleaned) and ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


def _no_proxy_covers_loopback(raw_no_proxy: str) -> bool:
    """Return True when NO_PROXY / no_proxy exempts loopback hosts from egress proxying."""
    for raw_item in raw_no_proxy.split(","):
        item = raw_item.strip().lower()
        if not item:
            continue
        if item in ("*", "localhost"):
            return True
        host_part = item.lstrip(".")
        if host_part.startswith("[") and "]" in host_part:
            host_part = host_part[1 : host_part.index("]")]
        elif host_part.count(":") == 1 and "/" not in host_part:
            host_part = host_part.split(":", 1)[0]
        if host_part == "localhost":
            return True
        try:
            if ipaddress.ip_network(host_part, strict=False).is_loopback:
                return True
        except ValueError:
            continue
    return False


def _is_loopback_proxy_configured(env: Mapping[str, str] | None = None) -> bool:
    """Return True when a loopback HTTP(S) proxy is active without loopback NO_PROXY."""
    src = os.environ if env is None else env
    has_loopback_proxy = False
    for key in _PROXY_ENV_KEYS:
        val = str(src.get(key) or "").strip()
        if not val:
            continue
        parsed = urlsplit(val if "://" in val else f"http://{val}")
        if _is_loopback_host(parsed.hostname or ""):
            has_loopback_proxy = True
            break
    if not has_loopback_proxy:
        return False
    raw_no_proxy = ",".join(
        str(src.get(k) or "").strip() for k in ("NO_PROXY", "no_proxy") if src.get(k)
    )
    return not _no_proxy_covers_loopback(raw_no_proxy)


def _is_sandbox_proxy_blocked(
    candidate: str,
    stderr_text: str,
    stdout_text: str,
    signals: UpdatesFailureSignals,
    *,
    env: Mapping[str, str] | None = None,
) -> bool:
    """Detect when Sandbox Egress Proxy blocked a local/gateway candidate with HTTP 400/403."""
    combined = "\n".join(p for p in (signals.message, stderr_text, stdout_text) if p)
    if _DIRECT_IP_PROXY_RE.search(combined):
        return True
    if not candidate or _is_cloud_grok_model(candidate):
        return False
    if signals.wasted_tokens > 0 or not _is_loopback_proxy_configured(env):
        return False
    return bool(_HTTP_400_403_RE.search(combined))


def _clean_error_message(upd: dict[str, Any]) -> str:
    """Extract a clean single-line error message from a structured update or envelope dict."""
    err = upd.get("error")
    data = err.get("data") if isinstance(err, dict) else None
    raw_items = (
        data.get("message")
        if isinstance(data, dict)
        else (data if isinstance(data, str) else None),
        upd.get("reason"),
        err.get("message") if isinstance(err, dict) else (err if isinstance(err, str) else None),
        upd.get("message"),
        upd.get("agent_result"),
    )
    for raw in raw_items:
        if raw is not None and (cleaned := " ".join(str(raw).split())):
            return cleaned[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    return ""


def _read_jsonl_tail_events(
    session_id: str | None, session_root: Path | None = None, max_bytes: int = 131_072
) -> list[dict[str, Any]]:
    """Read bounded binary tail (128 KB) of updates.jsonl and parse structured update dicts."""
    env_root = os.getenv("CCBA_PEER_SESSION_ROOT", "").strip()
    root = session_root or (Path(env_root) if env_root else (Path.home() / ".grok" / "sessions"))
    if not session_id or not root.is_dir():
        return []
    events: list[dict[str, Any]] = []
    try:
        for p in sorted(root.rglob(f"{session_id}/updates.jsonl")):
            if not p.is_file():
                continue
            with p.open("rb") as f:
                if (sz := p.stat().st_size) > max_bytes:
                    f.seek(sz - max_bytes)
                    f.readline()
                for raw_b in f:
                    if not (line := raw_b.decode("utf-8", errors="replace").strip(" \t\r\n\x00")):
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and isinstance(params := obj.get("params"), dict):
                        upd = params.get("update")
                        if isinstance(upd, dict):
                            events.append(upd)
            break
    except OSError:
        pass
    return events


def _slice_current_turn(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Slice parsed update events to the active turn using user_* and turn_completed boundaries."""
    last_user_idx = -1
    turn_completed_indices: list[int] = []
    for idx, evt in enumerate(events):
        su = evt.get("sessionUpdate")
        if isinstance(su, str) and su.startswith("user_"):
            last_user_idx = idx
        elif su == "turn_completed":
            turn_completed_indices.append(idx)
    second_last_turn_idx = turn_completed_indices[-2] if len(turn_completed_indices) >= 2 else -1
    boundary = max(last_user_idx, second_last_turn_idx)
    return events[boundary + 1 :]


def _safe_int(value: Any) -> int:
    """Convert raw numeric usage field to int, returning 0 on bool or malformed values."""
    try:
        return 0 if (isinstance(value, bool) or value is None) else int(value)
    except (TypeError, ValueError):
        return 0


def _extract_wasted_usage(tc: dict[str, Any], candidate: str) -> tuple[int, float]:
    """Extract wasted tokens and USD cost from turn_completed.usage or error.data.promptUsage."""
    err = tc.get("error")
    err_data = err.get("data") if isinstance(err, dict) else None
    usage = tc.get("usage") if isinstance(tc.get("usage"), dict) else None
    if not usage or not _safe_int(usage.get("totalTokens")):
        pu = err_data.get("promptUsage") if isinstance(err_data, dict) else None
        if isinstance(pu, dict):
            usage = pu
    if not isinstance(usage, dict):
        return 0, 0.0
    inp = _safe_int(usage.get("inputTokens"))
    outp = _safe_int(usage.get("outputTokens"))
    cached = _safe_int(usage.get("cachedReadTokens"))
    total = _safe_int(usage.get("totalTokens")) or (inp + outp)
    if total <= 0:
        return 0, 0.0
    from ._peer_telemetry import _compute_session_cost

    eff_model = resolve_wasted_usage_model(usage, candidate)
    cost, _ = _compute_session_cost(usage, eff_model, inp, outp, cached=cached)
    return total, cost


def _is_quota_update(evt: dict[str, Any], msg: str) -> bool:
    """Return True when a structured control event indicates rate-limit or quota exhaustion."""
    return (
        evt.get("stop_reason") == "rate_limit"
        or evt.get("stopReason") == "rate_limit"
        or evt.get("is_rate_limited") is True
        or bool(msg and (_QUOTA_PATTERNS.search(msg) or _ACCOUNT_FORBIDDEN_RE.search(msg)))
    )


def _signals_from_turn_completed(
    tc: dict[str, Any],
    events: list[dict[str, Any]],
    retrying_idx: int,
    exhausted_retries: list[dict[str, Any]],
    failed_retries: list[dict[str, Any]],
    candidate: str,
    *,
    tc_idx: int | None = None,
) -> UpdatesFailureSignals:
    """Derive failure signals from a turn_completed event and adjacent retry context."""
    w_tok, w_cost = _extract_wasted_usage(tc, candidate)
    msg = _clean_error_message(tc)
    tc_quota = _is_quota_update(tc, msg)
    sr = str(tc.get("stop_reason") or tc.get("stopReason") or "").strip().lower()
    eff_tc_idx = (len(events) - 1) if tc_idx is None else tc_idx
    if (
        not tc_quota
        and sr in ("cancelled", "error")
        and 0 <= retrying_idx < eff_tc_idx
        and is_unrecovered_retry_gap(events, retrying_idx + 1, eff_tc_idx)
    ):
        retry_msg = _clean_error_message(events[retrying_idx])
        if _is_quota_update(events[retrying_idx], retry_msg):
            return UpdatesFailureSignals(True, retry_msg, w_tok, w_cost, stop_reason=sr)
    if not msg and tc_quota and exhausted_retries:
        msg = _clean_error_message(exhausted_retries[-1])
    elif not msg and failed_retries:
        msg = _clean_error_message(failed_retries[-1])
    return UpdatesFailureSignals(tc_quota, msg, w_tok, w_cost, stop_reason=sr)


def _signals_from_turn_events(
    events: list[dict[str, Any]], *, candidate: str = ""
) -> UpdatesFailureSignals:
    """Derive failure signals from current-turn control events (ignoring tool/agent payloads)."""
    turn_completed, exhausted_retries, failed_retries, legacy_evts = [], [], [], []
    retrying_idx, tc_idx = -1, -1
    for idx, evt in enumerate(events):
        su = evt.get("sessionUpdate")
        if su == "turn_completed":
            turn_completed.append(evt)
            tc_idx = idx
        elif su == "retry_state" and evt.get("type") == "exhausted":
            exhausted_retries.append(evt)
        elif su == "retry_state" and evt.get("type") == "failed":
            failed_retries.append(evt)
        elif su == "retry_state" and evt.get("type") == "retrying":
            retrying_idx = idx
        elif su is None and any(
            k in evt for k in ("stop_reason", "is_rate_limited", "error", "reason")
        ):
            legacy_evts.append(evt)
    if turn_completed:
        return _signals_from_turn_completed(
            turn_completed[-1],
            events,
            retrying_idx,
            exhausted_retries,
            failed_retries,
            candidate,
            tc_idx=tc_idx,
        )
    fallback_evts = (
        exhausted_retries
        or failed_retries
        or (
            [events[retrying_idx]]
            if retrying_idx >= 0 and is_unrecovered_retry_gap(events, retrying_idx + 1, len(events))
            else []
        )
        or legacy_evts
    )
    if fallback_evts:
        ev = fallback_evts[-1]
        msg = _clean_error_message(ev)
        return UpdatesFailureSignals(_is_quota_update(ev, msg), msg, 0, 0.0)
    return UpdatesFailureSignals()


def _extract_updates_failure_signals(
    session_id: str | None,
    session_root: Path | None = None,
    max_bytes: int = 131_072,
    *,
    candidate: str = "",
) -> UpdatesFailureSignals:
    """Extract structured current-turn failure and usage signals from updates.jsonl."""
    events = _read_jsonl_tail_events(session_id, session_root, max_bytes=max_bytes)
    return (
        _signals_from_turn_events(_slice_current_turn(events), candidate=candidate)
        if events
        else UpdatesFailureSignals()
    )


def is_refusal_stop(session_id: str, session_root: Path | None = None) -> bool:
    """Return True when the current turn in updates.jsonl ended with stop_reason='refusal'."""
    return (
        bool(session_id)
        and _extract_updates_failure_signals(session_id, session_root).stop_reason == "refusal"
    )


def has_terminal_quota_retry(
    session_id: str,
    session_root: Path | None = None,
    *,
    min_cooldown_wait_s: float = DEFAULT_TERMINAL_COOLDOWN_ABORT_MIN_SECONDS,
) -> bool:
    """Return True when current turn is stuck retrying a terminal quota/cooldown error."""
    events = _slice_current_turn(_read_jsonl_tail_events(session_id, session_root))
    if not events:
        return False
    last = events[-1]
    if last.get("sessionUpdate") != "retry_state" or last.get("type") != "retrying":
        return False
    msg = _clean_error_message(last)
    if not _is_quota_update(last, msg):
        return False
    if (
        _SUBSCRIPTION_EXHAUSTION_RE.search(msg)
        or _ACCOUNT_FORBIDDEN_RE.search(msg)
        or _NO_ELIGIBLE_ACCOUNTS_RE.search(msg)
        or _ALL_DEPLOYMENTS_COOLDOWN_RE.search(msg)
    ):
        return True
    if match := _GATEWAY_COOLDOWN_WAIT_RE.search(msg):
        return float(match.group(1)) >= min_cooldown_wait_s
    return False


def _extract_stdout_json_quota(stdout_text: str) -> str | None:
    """Check structured JSON-profile stdout fields (stopReason / error) for quota exhaustion."""
    stripped = stdout_text.strip()
    if not stripped.startswith("{"):
        return None
    try:
        payload = json.loads(stripped)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    msg = _clean_error_message(payload)
    if (
        payload.get("stopReason") == "rate_limit"
        or payload.get("stop_reason") == "rate_limit"
        or payload.get("is_rate_limited") is True
    ):
        return msg or "rate_limit"
    if msg and (_QUOTA_PATTERNS.search(msg) or _ACCOUNT_FORBIDDEN_RE.search(msg)):
        return msg
    return None


def _format_sandbox_proxy_blocked_msg(snippet: str) -> str:
    """Format concise SANDBOX_PROXY_BLOCKED diagnostic message."""
    guidance = (
        "Sandbox HTTP_PROXY blocked loopback gateway (:8045/:8090); "
        "allow unsandboxed ccba-harness peer-* in Antigravity Permissions."
    )
    return f"{snippet or 'HTTP 400/403'} — {guidance}"[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]


def _quota_code(msg: str) -> str:
    """Return ACCOUNT_FORBIDDEN when msg matches permanent account lockout, else QUOTA_EXHAUSTED."""
    return "ACCOUNT_FORBIDDEN" if _ACCOUNT_FORBIDDEN_RE.search(msg) else "QUOTA_EXHAUSTED"


def classify_dispatch_failure(
    stderr_text: str,
    stdout_text: str,
    returncode: int | None,
    timed_out: bool,
    session_id: str | None = None,
    session_root: Path | None = None,
    *,
    signals: UpdatesFailureSignals | None = None,
    candidate: str = "",
    env: Mapping[str, str] | None = None,
) -> tuple[str, str]:
    """Classify failed Grok CLI candidate dispatch into a reason code and concise snippet."""
    eff = (
        signals
        if signals is not None
        else (
            _extract_updates_failure_signals(session_id, session_root, candidate=candidate)
            if session_id
            else UpdatesFailureSignals()
        )
    )
    if eff.is_quota:
        msg = (eff.message or "rate_limit")[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
        return _quota_code(msg), msg
    if stderr_text:
        for pat, code in (
            (_ACCOUNT_FORBIDDEN_RE, "ACCOUNT_FORBIDDEN"),
            (_QUOTA_PATTERNS, "QUOTA_EXHAUSTED"),
        ):
            if m := pat.search(stderr_text):
                hit = next(
                    (ln.strip() for ln in stderr_text.splitlines() if pat.search(ln)), m.group(0)
                )
                return code, hit[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    if json_quota := _extract_stdout_json_quota(stdout_text):
        return _quota_code(json_quota), json_quota[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    primary_err = (
        eff.message
        if (eff.message and (not stderr_text.strip() or _is_stderr_warnings_only(stderr_text)))
        else (stderr_text or eff.message or stdout_text or "")
    )
    snippet = " ".join(primary_err.split())[:DEFAULT_ERROR_SNIPPET_MAX_CHARS]
    if _is_sandbox_proxy_blocked(candidate, stderr_text, stdout_text, eff, env=env):
        return "SANDBOX_PROXY_BLOCKED", _format_sandbox_proxy_blocked_msg(snippet)
    if eff.stop_reason == "refusal":
        return "MODEL_REFUSAL", (eff.message or "stop_reason=refusal")[
            :DEFAULT_ERROR_SNIPPET_MAX_CHARS
        ]
    if timed_out:
        return "TIMEOUT", snippet or "subprocess timed out"
    if returncode not in (None, 0):
        return "PROCESS_ERROR", snippet or f"exit code {returncode}"
    return "INVALID_VERDICT", snippet or "missing/invalid PeerVerdictBlock"


def _read_chat_reasoning_texts(chat_history_path: Path) -> list[str]:
    """Extract current-turn reasoning texts from chat_history.jsonl (latest turn only)."""
    texts: list[str] = []
    with chat_history_path.open("r", encoding="utf-8", errors="replace") as f:
        if (sz := chat_history_path.stat().st_size) > 2 * 1024 * 1024:
            f.seek(sz - 2 * 1024 * 1024)
            f.readline()
        lines = f.readlines()
    for raw in reversed(lines):
        if not (cleaned := raw.strip(" \t\r\n\x00")):
            continue
        try:
            d = json.loads(cleaned)
        except ValueError:
            continue
        if isinstance(d, dict) and d.get("type") == "user":
            break
        if isinstance(d, dict) and d.get("type") == "reasoning":
            sum_t = "\n".join(
                str(i["text"])
                for i in (d.get("summary") or [])
                if isinstance(i, dict) and i.get("text")
            )
            joined = "\n".join(
                s for s in (sum_t, d.get("text"), d.get("content")) if isinstance(s, str) and s
            )
            if joined:
                texts.append(joined)
    return texts


def recover_session_reasoning_tokens(
    session_id: str, session_root: Path | None = None, *, min_tokens: int = 50
) -> int:
    """Recover estimated reasoning tokens from chat_history.jsonl when usage.json reports 0."""
    root = session_root or (Path.home() / ".grok" / "sessions")
    if not session_id or not root.is_dir():
        return 0
    texts: list[str] = []
    try:
        for p in root.rglob(f"{session_id}/chat_history.jsonl"):
            if p.is_file():
                texts = _read_chat_reasoning_texts(p)
                break
    except OSError:
        return 0
    if not texts:
        return 0
    from .telemetry import TokenEstimator

    est = TokenEstimator.estimate_text("\n".join(texts))
    return est if est >= min_tokens else 0


_INTERNAL_OPT_KEYS: frozenset[str] = frozenset(
    "timeout is_synthesis_turn prior_duration allow_local primary_model "
    "explicit_model effective_profile pre_reviewed_files_sha256 "
    "explicit_max_turns workspace_root inline_context_mode".split()
)


def strip_internal_grok_opts(opts: Mapping[str, Any]) -> dict[str, Any]:
    """Strip internal orchestration keys before passing kwargs to build_grok_cmd."""
    return {k: v for k, v in opts.items() if k not in _INTERNAL_OPT_KEYS}


def build_verdict_ctx(opts: Mapping[str, Any], is_fallback: bool) -> dict[str, Any]:
    """Build verdict guardrail context dict from resolved dispatch options."""
    return {
        "is_fallback": is_fallback,
        "explicit_model": bool(opts.get("explicit_model", False)),
        "primary_model": str(opts.get("primary_model") or ""),
        "allow_local": bool(opts.get("allow_local", True)),
        "effective_profile": opts.get("effective_profile"),
        "pre_reviewed_files_sha256": opts.get("pre_reviewed_files_sha256"),
        "no_tools": not bool(opts.get("tools")),
    }


def resolve_verdict_model_flags(
    telemetry: Any,
    candidate_model: str,
    *,
    verdict_ctx: dict[str, Any] | None = None,
    same_family_fallback: bool | None = None,
) -> tuple[bool, bool]:
    """Resolve (same_family_fallback, unexpected_local_fallback) from actual executed model."""
    from ._peer_failover import is_local_model, is_same_family_model

    ctx = verdict_ctx or {}
    raw_pm = getattr(telemetry, "primary_model", "") if telemetry else ""
    actual = (
        str(raw_pm).strip()
        if (raw_pm and raw_pm != "unknown")
        else str(candidate_model or "").strip()
    )
    primary = str(ctx.get("primary_model") or "")
    eff_fb = bool(ctx.get("is_fallback", False)) or (
        (not bool(ctx.get("explicit_model", False)))
        and bool(primary)
        and not actual.lower().startswith(primary.lower())
    )
    eff_sf = (
        same_family_fallback
        if same_family_fallback is not None
        else (eff_fb and is_same_family_model(actual))
    )
    return eff_sf, (not bool(ctx.get("allow_local", True))) and is_local_model(actual)


_PROGRESS_LINE_PREFIXES: tuple[str, ...] = (
    "[PEER-PROGRESS]",
    "[PEER-AUTO-SYNTHESIS]",
    "[PEER-FAILOVER]",
    "[PEER-COOLDOWN]",
    "[PEER-REFUSAL-COOLDOWN]",
    "[PEER-STICKY]",
    "[PEER-DEDUP]",
    "[PEER-LOCAL-GUARD]",
    "[PEER-COPILOT-GUARD]",
    "[PEER-CROSS-PROVIDER-FORK]",
    "[PREFLIGHT-OVERWRITE-PARENT]",
    "[PREFLIGHT-ENVELOPE-ERROR]",
    "[WARN-",
)
_FAILOVER_TAIL_RE = re.compile(r"^(\[PEER-FAILOVER\]\s+\S+\s+failed\s*\([^)]*\)):\s*.*$")
_COOLDOWN_REASON_RE = re.compile(
    r"^(\[PEER-COOLDOWN\]\s+Skipping\s+\S+\s*\(\d+s\s+remaining),\s*reason:.*$"
)
_PREFLIGHT_ENV_ERR_RE = re.compile(r"^(\[PREFLIGHT-ENVELOPE-ERROR\]\s+Prompt\s+'[^']+').*$")
_PREFLIGHT_OVERWRITE_RE = re.compile(
    r"^(\[PREFLIGHT-OVERWRITE-PARENT\]\s+Refusing\s+to\s+overwrite\s+existing\s+verdict\s+'[^']+').*$"
)


def is_progress_line(line: str) -> bool:
    """Return True when a stderr line carries a structured peer progress or warning tag."""
    return line.lstrip().startswith(_PROGRESS_LINE_PREFIXES)


def sanitize_progress_log_line(line: str) -> str:
    """Strip control characters and free-form error snippets before persisting metadata logs."""
    cleaned = " ".join(str(line or "").replace("\x00", " ").split())
    if m_fail := _FAILOVER_TAIL_RE.match(cleaned):
        cleaned = m_fail.group(1)
    elif m_cd := _COOLDOWN_REASON_RE.match(cleaned):
        cleaned = f"{m_cd.group(1)})"
    elif m_env := _PREFLIGHT_ENV_ERR_RE.match(cleaned):
        cleaned = m_env.group(1)
    elif cleaned.startswith("[PREFLIGHT-ENVELOPE-ERROR]"):
        cleaned = "[PREFLIGHT-ENVELOPE-ERROR] invalid envelope"
    elif m_ovr := _PREFLIGHT_OVERWRITE_RE.match(cleaned):
        cleaned = m_ovr.group(1)
    elif cleaned.startswith("[PREFLIGHT-OVERWRITE-PARENT]"):
        cleaned = "[PREFLIGHT-OVERWRITE-PARENT] parent verdict protected"
    return cleaned[:240]


_SAFE_CANCEL_REASON_RE = re.compile(r"^[a-z0-9_-]{1,40}$")


def format_liveness_state(evt: Mapping[str, Any]) -> str:
    """Format events.jsonl state token, appending safe cancellation reason on turn_ended."""
    etype = str(evt.get("type") or "")
    detail = str(evt.get("phase") or evt.get("outcome") or "")
    if etype == "turn_ended" and isinstance(evt.get("cancellation_context"), Mapping):
        reason = str(evt["cancellation_context"].get("reason") or "").strip()
        if _SAFE_CANCEL_REASON_RE.fullmatch(reason):
            return f"{etype}:{detail}({reason})"
    return f"{etype}:{detail}"
