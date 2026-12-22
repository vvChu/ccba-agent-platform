"""trace_regression.py - Phase 1 Offline Trace-to-Regression Self-Healing Harness (Issue #1105).

Provides a single Deep Seam orchestrator (`TraceRegressionHarness`) enforcing COND-01..06:
- COND-01: Offline cassette replay isolation using deterministic rule-based scorers only.
- COND-02: Hub-Infra boundary purity (zero network/Redis imports; static JSON files only).
- COND-03: Hard-reject any remediation touching untouchable security/constitution perimeters.
- COND-04: Rule-First triage guard separating corpus_gap & infra_fault from code/skill defects.
- COND-05: Deterministic canonical SHA-256 failure_signature deduplication.
- COND-06: Mandatory Human Gate (ADR-0045) — advisory diagnostics only, zero auto-merge.
"""

from __future__ import annotations

import asyncio
import fnmatch
import hashlib
import inspect
import json
import posixpath
import re
import unicodedata
from collections.abc import Awaitable, Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

from ._trace_regression_models import (
    DeterministicCheckSpec,
    EvalItemSpec,
    FailureClass,
    FailureTraceBundle,
    LockedRegressionCase,
    OfflineReplayResult,
    ScorerCheckOutcome,
    TraceTriageResult,
)
from .door_policy import (
    ONE_WAY_DOOR_MANIFEST,
    OneWayDoorCategory,
    match_one_way_categories,
)
from .evals.models import EvalItem
from .evals.scorers.rule_based import ExactMatchScorer, JsonSchemaScorer, RegexScorer

_DRIVE_PREFIX_RE = re.compile(r"^[A-Za-z]:")
_UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_VOLATILE_SIGNATURE_KEYS: frozenset[str] = frozenset(
    {
        "timestamp",
        "query_id",
        "session_id",
        "trace_id",
        "bundle_id",
        "duration_ms",
        "total_latency_ms",
    }
)
_HARD_REJECT_PATH_TOKENS: tuple[str, ...] = (
    "ccba-maskara",
    "ccba_maskara",
    "door_policy.py",
    "_door_evidence.py",
)
_INFRA_FAULT_OUTCOMES: frozenset[str] = frozenset(
    {
        "infra_timeout",
        "timeout",
        "upstream_5xx",
        "error_5xx",
        "service_unavailable",
        "gateway_timeout",
    }
)
_CORPUS_GAP_OUTCOMES: frozenset[str] = frozenset(
    {
        "no_results",
        "corpus_gap",
        "empty_retrieval",
    }
)
_PERIMETER_CATEGORIES: tuple[OneWayDoorCategory, ...] = (
    OneWayDoorCategory.AUTHZ_SECURITY,
    OneWayDoorCategory.HUB_CONSTITUTION,
)


def _iter_leaf_strings(value: Any) -> Iterator[str]:
    """Yield every decoded raw string leaf (both dict keys and values) without json.dumps."""
    if isinstance(value, str):
        if value:
            yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and key:
                yield key
            yield from _iter_leaf_strings(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _iter_leaf_strings(item)


def _verify_maskara_clean_payload(payload: Any) -> None:
    """Scan every raw string leaf with MaskaraScanner(include_pii=True); fail-closed on ImportError."""
    try:
        from ccba_maskara import MaskaraScanner
    except ImportError as exc:
        raise RuntimeError(
            "ccba-maskara is required for fail-closed COND-MASKARA-SCAN verification"
        ) from exc

    scanner = MaskaraScanner()
    for leaf in _iter_leaf_strings(payload):
        findings = scanner.scan_text(leaf, include_pii=True)
        if findings:
            first = findings[0]
            rule_label = str(
                first.get("rule_id")
                or first.get("rule_name")
                or first.get("type")
                or "SENSITIVE_DATA"
            )
            raise ValueError(
                f"COND-MASKARA-SCAN violation: unredacted secret or PII detected ({rule_label})"
            )


def _normalize_target_path(raw_path: str) -> tuple[str, bool]:
    """Normalize a candidate path to POSIX lowercase, stripping Win32 trailing dots/spaces."""
    cleaned = raw_path.strip().replace("\\", "/")
    cleaned = _DRIVE_PREFIX_RE.sub("", cleaned).lstrip("/")
    if not cleaned or "\x00" in cleaned:
        return ("", True)
    norm = posixpath.normpath(cleaned)
    raw_parts = norm.split("/")
    if norm in ("", ".", "..") or ".." in raw_parts:
        return (norm, True)
    canon_parts: list[str] = []
    for part in raw_parts:
        stripped = part.rstrip(". ")
        if not stripped or stripped in (".", ".."):
            return (norm, True)
        canon_parts.append(stripped.casefold())
    return ("/".join(canon_parts), False)


def _check_security_perimeter(target_paths: Sequence[str]) -> str | None:
    """Return rejection reason if any candidate path touches COND-03 untouchable perimeters."""
    for raw_path in target_paths:
        norm_cf, is_unsafe = _normalize_target_path(raw_path)
        if is_unsafe:
            return f"Unsafe or traversal target path rejected: '{raw_path}'"
        parts = norm_cf.split("/")
        if "agents.md" in parts or any(tok in norm_cf for tok in _HARD_REJECT_PATH_TOKENS):
            return f"Protected security/constitution file rejected: '{raw_path}'"
        for category in _PERIMETER_CATEGORIES:
            patterns = ONE_WAY_DOOR_MANIFEST.get(category, ())
            if any(fnmatch.fnmatchcase(norm_cf, pat.casefold()) for pat in patterns):
                return f"Protected {category.value} perimeter matched: '{raw_path}'"
        matched = match_one_way_categories([norm_cf])
        for category in _PERIMETER_CATEGORIES:
            if category in matched:
                return f"Protected {category.value} rule matched: '{raw_path}'"
    return None


def _is_infra_fault_record(record: dict[str, Any]) -> bool:
    """Return True if a span/tool record signals an HTTP 5xx or infrastructure timeout."""
    for key in ("status_code", "http_status"):
        val = record.get(key)
        if isinstance(val, int) and 500 <= val <= 599:
            return True
    for key in ("error", "status", "outcome", "error_type"):
        val = record.get(key)
        if isinstance(val, str):
            low = val.casefold()
            if "infra_timeout" in low or "5xx" in low or low in _INFRA_FAULT_OUTCOMES:
                return True
    return False


def _detect_infra_fault(bundle: FailureTraceBundle) -> str | None:
    """Evaluate COND-04 infra_fault predicates against config_snapshot, spans, and tool outputs."""
    outcome = bundle.config_snapshot.get("outcome")
    if isinstance(outcome, str) and outcome.casefold() in _INFRA_FAULT_OUTCOMES:
        return f"QueryTracer outcome '{outcome}' classified as infra_fault"
    if _is_infra_fault_record(bundle.config_snapshot):
        return "config_snapshot indicates infrastructure timeout or HTTP 5xx"
    for span in bundle.span_tree:
        if _is_infra_fault_record(span):
            action = str(span.get("action") or "span")
            return f"Span '{action}' recorded infrastructure timeout or HTTP 5xx"
    for tool_out in bundle.tool_outputs:
        if _is_infra_fault_record(tool_out):
            return "Tool output recorded infrastructure timeout or HTTP 5xx"
    return None


def _detect_corpus_gap(bundle: FailureTraceBundle) -> str | None:
    """Evaluate COND-04 corpus_gap predicates (retrieval_hits==0, empty citations, no_results)."""
    if bundle.retrieval_hits == 0:
        return "retrieval_hits == 0 indicates missing knowledge corpus coverage"
    if bundle.citation_nodes is not None and len(bundle.citation_nodes) == 0:
        return "citation_nodes == [] indicates ungrounded/missing corpus citations"
    outcome = bundle.config_snapshot.get("outcome")
    if isinstance(outcome, str) and outcome.casefold() in _CORPUS_GAP_OUTCOMES:
        return f"QueryTracer outcome '{outcome}' classified as corpus_gap"
    for span in bundle.span_tree:
        action = str(span.get("action") or "").casefold()
        if "retriev" in action and span.get("result_count") == 0:
            return f"Retrieval span '{span.get('action')}' returned result_count == 0"
    return None


def _canonicalize_for_signature(value: Any) -> Any:
    """Recursively normalize values for deterministic COND-05 failure signature hashing."""
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFKC", value).strip()
        return _UUID_RE.sub("<UUID>", normalized)
    if isinstance(value, dict):
        return {
            unicodedata.normalize("NFKC", str(k)): _canonicalize_for_signature(v)
            for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))
            if str(k) not in _VOLATILE_SIGNATURE_KEYS
        }
    if isinstance(value, list):
        return [_canonicalize_for_signature(item) for item in value]
    return value


def _build_scorer(
    spec: DeterministicCheckSpec,
) -> ExactMatchScorer | RegexScorer | JsonSchemaScorer:
    """Instantiate the corresponding Phase 1 deterministic scorer from a check spec."""
    if spec.kind == "exact_match":
        return ExactMatchScorer(
            name=spec.name,
            is_critical=spec.is_critical,
            case_sensitive=spec.case_sensitive,
        )
    if spec.kind == "regex":
        flags = re.DOTALL if spec.case_sensitive else (re.IGNORECASE | re.DOTALL)
        return RegexScorer(
            pattern=spec.pattern or "",
            name=spec.name,
            is_critical=spec.is_critical,
            flags=flags,
        )
    return JsonSchemaScorer(
        required_keys=list(spec.required_keys),
        name=spec.name,
        is_critical=spec.is_critical,
    )


def _load_existing_cases(store_path: Path) -> list[LockedRegressionCase]:
    """Read and Maskara-verify LockedRegressionCase records from a static JSONL file."""
    if not store_path.is_file():
        return []
    cases: list[LockedRegressionCase] = []
    for raw_line in store_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        case = LockedRegressionCase.model_validate_json(line)
        _verify_maskara_clean_payload(case.model_dump(mode="python"))
        cases.append(case)
    return cases


class TraceRegressionHarness:
    """Deep Seam orchestrator for Phase 1 offline trace-to-regression self-healing (COND-01..06)."""

    def verify_maskara_clean(self, bundle: FailureTraceBundle) -> None:
        """Fail-closed check requiring maskara_verified=True and zero secrets/PII across all leaves."""
        if not bundle.maskara_verified:
            raise ValueError(
                "COND-MASKARA-SCAN violation: bundle.maskara_verified must be True before ingestion"
            )
        _verify_maskara_clean_payload(bundle.model_dump(mode="python"))

    def load_bundle(self, json_path: Path | str) -> FailureTraceBundle:
        """Load and validate a static FailureTraceBundle JSON file offline (COND-02 + Maskara)."""
        path = Path(json_path)
        if not path.is_file():
            raise FileNotFoundError(f"Failure trace JSON file not found: {path}")
        raw = json.loads(path.read_text(encoding="utf-8"))
        bundle = FailureTraceBundle.model_validate(raw)
        self.verify_maskara_clean(bundle)
        return bundle

    def compute_failure_signature(
        self,
        bundle: FailureTraceBundle,
        resolved_class: FailureClass,
    ) -> str:
        """Compute deterministic SHA-256 signature stripping volatile timestamps and IDs (COND-05)."""
        span_fingerprint = [
            {
                "action": span.get("action"),
                "error": span.get("error"),
                "status": span.get("status"),
                "status_code": span.get("status_code"),
            }
            for span in bundle.span_tree
        ]
        canonical_payload = _canonicalize_for_signature(
            {
                "source_repo": bundle.source_repo,
                "resolved_class": resolved_class,
                "input_payload": bundle.input_payload,
                "span_fingerprint": span_fingerprint,
                "target_paths": sorted(bundle.target_paths),
            }
        )
        encoded = json.dumps(canonical_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def _blocked_triage(
        self,
        bundle: FailureTraceBundle,
        resolved_class: FailureClass,
        cond_id: str,
        reason: str,
    ) -> TraceTriageResult:
        """Build a standardized fail-closed blocked triage result."""
        return TraceTriageResult(
            bundle_id=bundle.bundle_id,
            trace_id=bundle.trace_id,
            resolved_class=resolved_class,
            allowed_for_coding_agent=False,
            rejected_by_cond=cond_id,
            reason=reason,
            failure_signature=self.compute_failure_signature(bundle, resolved_class),
        )

    def triage_bundle(self, bundle: FailureTraceBundle) -> TraceTriageResult:
        """Run Maskara check, COND-03 security perimeter guard, then COND-04 rule-first triage."""
        self.verify_maskara_clean(bundle)

        # COND-03 always runs before COND-04 so perimeter violations are never masked as timeouts.
        if (reason := _check_security_perimeter(bundle.target_paths)) is not None:
            return self._blocked_triage(bundle, "security_perimeter_violation", "COND-03", reason)
        if (reason := _detect_infra_fault(bundle)) is not None:
            return self._blocked_triage(bundle, "infra_fault", "COND-04", reason)
        if (reason := _detect_corpus_gap(bundle)) is not None:
            return self._blocked_triage(bundle, "corpus_gap", "COND-04", reason)

        resolved: FailureClass = (
            bundle.failure_class
            if bundle.failure_class in ("code_defect", "skill_drift")
            else "code_defect"
        )
        sig = self.compute_failure_signature(bundle, resolved)
        return TraceTriageResult(
            bundle_id=bundle.bundle_id,
            trace_id=bundle.trace_id,
            resolved_class=resolved,
            allowed_for_coding_agent=True,
            rejected_by_cond=None,
            reason=f"Passed COND-03 & COND-04; ready for human-gated worktree fix ({resolved})",
            failure_signature=sig,
            worktree_instruction=(
                f"Create an isolated git worktree to investigate bundle '{bundle.bundle_id}' "
                f"(signature={sig[:12]}) and submit a human-reviewed PR (COND-06)."
            ),
        )

    def lock_regression_case(
        self,
        bundle: FailureTraceBundle,
        *,
        checks: Sequence[DeterministicCheckSpec],
        locked_by_commit: str,
        model_provenance: dict[str, Any] | None = None,
        golden_answer: str | dict[str, Any] | None = None,
        store_path: Path | str | None = None,
    ) -> tuple[LockedRegressionCase | None, str]:
        """Triage a trace and lock a deduplicated offline LockedRegressionCase (COND-01/03/04/05/06)."""
        triage = self.triage_bundle(bundle)
        if not triage.allowed_for_coding_agent:
            return (None, "blocked_by_guard")

        path_obj = Path(store_path) if store_path is not None else None
        if path_obj is not None:
            for existing in _load_existing_cases(path_obj):
                if existing.failure_signature == triage.failure_signature:
                    return (existing, "duplicate_skipped")

        eval_spec = EvalItemSpec(
            id=f"reg-{triage.failure_signature[:12]}",
            input_prompt=bundle.input_payload,
            golden_answer=golden_answer,
            metadata={
                "source_repo": bundle.source_repo,
                "resolved_class": triage.resolved_class,
                "cassette": {
                    "retrieved_context": bundle.retrieved_context,
                    "tool_outputs": bundle.tool_outputs,
                    "config_snapshot": bundle.config_snapshot,
                },
            },
        )
        case = LockedRegressionCase(
            case_id=f"case-{triage.failure_signature[:12]}",
            source_bundle_id=bundle.bundle_id,
            failure_signature=triage.failure_signature,
            eval_item=eval_spec,
            deterministic_checks=list(checks),
            model_provenance=dict(model_provenance or {}),
            locked_by_commit=locked_by_commit,
        )
        _verify_maskara_clean_payload(case.model_dump(mode="python"))
        if path_obj is not None:
            path_obj.parent.mkdir(parents=True, exist_ok=True)
            with path_obj.open("a", encoding="utf-8") as handle:
                handle.write(case.model_dump_json() + "\n")
        return (case, "locked")

    async def replay_offline_async(
        self,
        case: LockedRegressionCase,
        candidate_fn: Callable[[EvalItem], Awaitable[Any] | Any],
    ) -> OfflineReplayResult:
        """Replay a locked regression case 100% offline with frozen cassette context (COND-01)."""
        _verify_maskara_clean_payload(case.model_dump(mode="python"))
        eval_item = case.eval_item.to_eval_item()
        raw_out = candidate_fn(eval_item)
        output = await raw_out if inspect.isawaitable(raw_out) else raw_out

        outcomes: list[ScorerCheckOutcome] = []
        for spec in case.deterministic_checks:
            scorer = _build_scorer(spec)
            res = await scorer.score(output, eval_item)
            outcomes.append(
                ScorerCheckOutcome(
                    check_name=spec.name,
                    kind=spec.kind,
                    score=res.score,
                    passed=(res.score >= 1.0 and not res.is_critical_fail),
                    is_critical_fail=res.is_critical_fail,
                    reasoning=res.reasoning or "",
                )
            )

        composite = (
            round(sum(o.score for o in outcomes) / len(outcomes) * 100.0, 2) if outcomes else 0.0
        )
        all_passed = bool(outcomes) and all(o.passed for o in outcomes)
        return OfflineReplayResult(
            case_id=case.case_id,
            failure_signature=case.failure_signature,
            passed=all_passed,
            composite_score=composite,
            scorer_outcomes=outcomes,
            cassette_isolated=True,
        )

    def replay_offline(
        self,
        case: LockedRegressionCase,
        candidate_fn: Callable[[EvalItem], Awaitable[Any] | Any],
    ) -> OfflineReplayResult:
        """Synchronous wrapper for replay_offline_async; rejects active event loops safely."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.replay_offline_async(case, candidate_fn))
        raise RuntimeError(
            "replay_offline() cannot run inside an active event loop; await replay_offline_async()"
        )
