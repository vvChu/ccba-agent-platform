"""_trace_regression_models.py - Strict Pydantic v2 contracts for Phase 1 trace-to-regression (Issue #1105).

Defines closed-schema (`extra="forbid"`) data contracts for offline production failure traces,
deterministic rule-based check specs, triage decisions, locked regression cases, and offline
cassette replay results. Zero network or database dependencies (COND-02).
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .evals.models import EvalItem

FailureClass = Literal[
    "corpus_gap",
    "infra_fault",
    "code_defect",
    "skill_drift",
    "security_perimeter_violation",
    "unknown",
]

DeterministicCheckKind = Literal["exact_match", "regex", "json_schema"]


class DeterministicCheckSpec(BaseModel):
    """Specification for a Phase 1 deterministic scorer check (no LLM rubric allowed)."""

    model_config = ConfigDict(extra="forbid")

    kind: DeterministicCheckKind
    name: str = Field(min_length=1)
    pattern: str | None = None
    required_keys: list[str] = Field(default_factory=list)
    case_sensitive: bool = False
    is_critical: bool = True

    @model_validator(mode="after")
    def _validate_kind_parameters(self) -> DeterministicCheckSpec:
        """Ensure required parameters match the selected deterministic scorer kind."""
        if self.kind == "regex":
            if not self.pattern:
                raise ValueError("Regex check requires a non-empty 'pattern'")
            try:
                re.compile(self.pattern)
            except re.error as exc:
                raise ValueError(f"Invalid regex pattern '{self.pattern}': {exc}") from exc
        elif self.kind == "json_schema":
            cleaned = [k for k in self.required_keys if k.strip()]
            if not cleaned or len(cleaned) != len(self.required_keys):
                raise ValueError("json_schema check requires non-empty 'required_keys'")
        return self


class EvalItemSpec(BaseModel):
    """Pydantic mirror of ccba_harness.evals.models.EvalItem for strict serialization."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    input_prompt: str | dict[str, Any]
    golden_answer: str | dict[str, Any] | None = None
    rubric: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def to_eval_item(self) -> EvalItem:
        """Convert this strict spec into an EvalRunner-compatible EvalItem dataclass."""
        return EvalItem(
            id=self.id,
            input_prompt=self.input_prompt,
            golden_answer=self.golden_answer,
            rubric=self.rubric,
            metadata=dict(self.metadata),
        )


class FailureTraceBundle(BaseModel):
    """Sanitized offline failure trace bundle with strict extra='forbid' contract."""

    model_config = ConfigDict(extra="forbid")

    bundle_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    source_repo: str = Field(min_length=1)
    config_snapshot: dict[str, Any] = Field(default_factory=dict)
    input_payload: dict[str, Any] | str
    retrieved_context: list[dict[str, Any]] = Field(default_factory=list)
    tool_outputs: list[dict[str, Any]] = Field(default_factory=list)
    span_tree: list[dict[str, Any]] = Field(default_factory=list)
    failure_class: FailureClass = "unknown"
    maskara_verified: bool
    target_paths: list[str] = Field(default_factory=list)
    retrieval_hits: int | None = Field(default=None, ge=0)
    citation_nodes: list[str] | None = None

    @classmethod
    def from_query_tracer_dict(
        cls,
        raw_trace: dict[str, Any],
        *,
        source_repo: str = "dgx-spark-toolkit",
        bundle_id: str | None = None,
        retrieved_context: list[dict[str, Any]] | None = None,
        tool_outputs: list[dict[str, Any]] | None = None,
        target_paths: list[str] | None = None,
        citation_nodes: list[str] | None = None,
        failure_class: FailureClass = "unknown",
        maskara_verified: bool = False,
    ) -> FailureTraceBundle:
        """Build a FailureTraceBundle offline from QueryTracer.finalize() dict (fail-closed)."""
        trace_id = str(raw_trace.get("query_id") or "").strip()
        if not trace_id:
            raise ValueError("QueryTracer payload missing non-empty 'query_id'")
        raw_steps = raw_trace.get("steps")
        steps = [dict(s) for s in raw_steps] if isinstance(raw_steps, list) else []
        raw_hits = raw_trace.get("result_count")
        retrieval_hits = int(raw_hits) if isinstance(raw_hits, int) else None
        config_keys = (
            "outcome",
            "result_count",
            "cache_hit",
            "model",
            "total_latency_ms",
            "timestamp",
        )
        return cls(
            bundle_id=bundle_id or f"bundle-{trace_id}",
            trace_id=trace_id,
            source_repo=source_repo,
            config_snapshot={k: raw_trace.get(k) for k in config_keys},
            input_payload={"user_query": str(raw_trace.get("user_query") or "")},
            retrieved_context=list(retrieved_context or []),
            tool_outputs=list(tool_outputs or []),
            span_tree=steps,
            failure_class=failure_class,
            maskara_verified=maskara_verified,
            target_paths=list(target_paths or []),
            retrieval_hits=retrieval_hits,
            citation_nodes=list(citation_nodes) if citation_nodes is not None else None,
        )


class TraceTriageResult(BaseModel):
    """Deterministic Rule-First triage decision with mandatory Phase 1 human gate (COND-06)."""

    model_config = ConfigDict(extra="forbid")

    bundle_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    resolved_class: FailureClass
    allowed_for_coding_agent: bool
    rejected_by_cond: str | None = None
    reason: str = Field(min_length=1)
    failure_signature: str = Field(min_length=1)
    worktree_instruction: str | None = None
    human_approval_required: bool = True
    auto_merge_allowed: bool = False

    @model_validator(mode="after")
    def _enforce_phase1_human_gate(self) -> TraceTriageResult:
        """Enforce COND-06: Phase 1 never permits unattended auto-merge."""
        if not self.human_approval_required or self.auto_merge_allowed:
            raise ValueError(
                "COND-06 violation: Phase 1 requires human_approval_required=True and auto_merge_allowed=False"
            )
        return self


class LockedRegressionCase(BaseModel):
    """Immutable deterministic regression case locked from a verified failure trace (COND-01/05/06)."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    source_bundle_id: str = Field(min_length=1)
    failure_signature: str = Field(min_length=1)
    eval_item: EvalItemSpec
    deterministic_checks: list[DeterministicCheckSpec] = Field(min_length=1)
    model_provenance: dict[str, Any] = Field(default_factory=dict)
    locked_by_commit: str = Field(min_length=1)
    human_approval_required: bool = True
    auto_merge_allowed: bool = False

    @model_validator(mode="after")
    def _enforce_phase1_human_gate(self) -> LockedRegressionCase:
        """Enforce COND-06: locked regression cases always require human sign-off."""
        if not self.human_approval_required or self.auto_merge_allowed:
            raise ValueError(
                "COND-06 violation: Phase 1 requires human_approval_required=True and auto_merge_allowed=False"
            )
        return self


class ScorerCheckOutcome(BaseModel):
    """Normalized result for one deterministic scorer during offline cassette replay."""

    model_config = ConfigDict(extra="forbid")

    check_name: str
    kind: DeterministicCheckKind
    score: float
    passed: bool
    is_critical_fail: bool = False
    reasoning: str = ""


class OfflineReplayResult(BaseModel):
    """Aggregate result of an offline deterministic cassette replay (COND-01)."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    failure_signature: str
    passed: bool
    composite_score: float
    scorer_outcomes: list[ScorerCheckOutcome] = Field(default_factory=list)
    cassette_isolated: bool = True
