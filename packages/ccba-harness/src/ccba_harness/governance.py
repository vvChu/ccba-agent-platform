"""Governance facade exposing CCBA Harness policy, gate, GPI, and verification seams (Wave 3A-2)."""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._parameter_cleanliness import (
        ParameterViolation,
        is_statutory_clause_match,
        scan_parameter_cleanliness,
    )
    from ._skill_frontmatter import (
        FRONTMATTER_PATTERN,
        SkillFrontmatterSpec,
        parse_markdown_frontmatter,
    )
    from ._workspace_roots import WorkspaceHubContext, resolve_workspace_and_hub_roots
    from .architecture import ADRMatch, WhyExplanation, explain_architecture_why
    from .backpressure import (
        BackpressureStatus,
        TradeoffCard,
        evaluate_backpressure_queue,
        validate_tradeoff_card,
    )
    from .blast_radius import BlastRadiusReport, analyze_blast_radius
    from .cli import (
        run_apply_anchor_patch_cli,
        run_door_triage_cli,
        run_notify_cli,
        run_peer_co_review_cli,
        run_peer_dispatch_cli,
        run_peer_mcp_cli,
    )
    from .door_policy import (
        DoorClassificationResult,
        OneWayDoorCategory,
        classify_pr_door,
        compute_cumulative_streak,
        is_sampled_for_audit,
    )
    from .gpi import (
        GPI_STANDALONE_THRESHOLD,
        ArchitectureTier,
        DecisionRequest,
        DecisionResult,
        GPIMetrics,
        calculate_gpi,
        evaluate_two_stage_decision,
    )
    from .peer_gate import (
        GateCheck,
        GateResult,
        check_ast_function_length,
        check_module_size_budget,
        check_redundant_comments,
        run_full_gate,
        run_implementation_gate,
    )
    from .skill_validator import SkillAuditIssue, SkillValidator
    from .verifier import (
        check_harness_git_provenance,
        compute_file_lf_sha256,
        poll_loopback_readiness,
    )

__all__ = [
    "ADRMatch",
    "ArchitectureTier",
    "BackpressureStatus",
    "BlastRadiusReport",
    "DecisionRequest",
    "DecisionResult",
    "DoorClassificationResult",
    "FRONTMATTER_PATTERN",
    "GPI_STANDALONE_THRESHOLD",
    "GPIMetrics",
    "GateCheck",
    "GateResult",
    "OneWayDoorCategory",
    "ParameterViolation",
    "SkillAuditIssue",
    "SkillFrontmatterSpec",
    "SkillValidator",
    "TradeoffCard",
    "WhyExplanation",
    "WorkspaceHubContext",
    "analyze_blast_radius",
    "calculate_gpi",
    "check_ast_function_length",
    "check_harness_git_provenance",
    "check_module_size_budget",
    "check_redundant_comments",
    "classify_pr_door",
    "compute_cumulative_streak",
    "compute_file_lf_sha256",
    "evaluate_backpressure_queue",
    "evaluate_two_stage_decision",
    "explain_architecture_why",
    "is_sampled_for_audit",
    "is_statutory_clause_match",
    "parse_markdown_frontmatter",
    "poll_loopback_readiness",
    "resolve_workspace_and_hub_roots",
    "run_apply_anchor_patch_cli",
    "run_door_triage_cli",
    "run_full_gate",
    "run_implementation_gate",
    "run_notify_cli",
    "run_peer_co_review_cli",
    "run_peer_dispatch_cli",
    "run_peer_mcp_cli",
    "scan_parameter_cleanliness",
    "validate_tradeoff_card",
]

_LAZY_EXPORTS = {
    "ADRMatch": "ccba_harness.architecture",
    "WhyExplanation": "ccba_harness.architecture",
    "explain_architecture_why": "ccba_harness.architecture",
    "BackpressureStatus": "ccba_harness.backpressure",
    "TradeoffCard": "ccba_harness.backpressure",
    "evaluate_backpressure_queue": "ccba_harness.backpressure",
    "validate_tradeoff_card": "ccba_harness.backpressure",
    "BlastRadiusReport": "ccba_harness.blast_radius",
    "analyze_blast_radius": "ccba_harness.blast_radius",
    "run_apply_anchor_patch_cli": "ccba_harness.cli",
    "run_door_triage_cli": "ccba_harness.cli",
    "run_notify_cli": "ccba_harness.cli",
    "run_peer_co_review_cli": "ccba_harness.cli",
    "run_peer_dispatch_cli": "ccba_harness.cli",
    "run_peer_mcp_cli": "ccba_harness.cli",
    "DoorClassificationResult": "ccba_harness.door_policy",
    "OneWayDoorCategory": "ccba_harness.door_policy",
    "classify_pr_door": "ccba_harness.door_policy",
    "compute_cumulative_streak": "ccba_harness.door_policy",
    "is_sampled_for_audit": "ccba_harness.door_policy",
    "ArchitectureTier": "ccba_harness.gpi",
    "DecisionRequest": "ccba_harness.gpi",
    "DecisionResult": "ccba_harness.gpi",
    "GPI_STANDALONE_THRESHOLD": "ccba_harness.gpi",
    "GPIMetrics": "ccba_harness.gpi",
    "calculate_gpi": "ccba_harness.gpi",
    "evaluate_two_stage_decision": "ccba_harness.gpi",
    "GateCheck": "ccba_harness.peer_gate",
    "GateResult": "ccba_harness.peer_gate",
    "check_ast_function_length": "ccba_harness.peer_gate",
    "check_module_size_budget": "ccba_harness.peer_gate",
    "check_redundant_comments": "ccba_harness.peer_gate",
    "run_full_gate": "ccba_harness.peer_gate",
    "run_implementation_gate": "ccba_harness.peer_gate",
    "SkillAuditIssue": "ccba_harness.skill_validator",
    "SkillValidator": "ccba_harness.skill_validator",
    "FRONTMATTER_PATTERN": "ccba_harness._skill_frontmatter",
    "SkillFrontmatterSpec": "ccba_harness._skill_frontmatter",
    "parse_markdown_frontmatter": "ccba_harness._skill_frontmatter",
    "ParameterViolation": "ccba_harness._parameter_cleanliness",
    "is_statutory_clause_match": "ccba_harness._parameter_cleanliness",
    "scan_parameter_cleanliness": "ccba_harness._parameter_cleanliness",
    "WorkspaceHubContext": "ccba_harness._workspace_roots",
    "resolve_workspace_and_hub_roots": "ccba_harness._workspace_roots",
    "check_harness_git_provenance": "ccba_harness.verifier",
    "compute_file_lf_sha256": "ccba_harness.verifier",
    "poll_loopback_readiness": "ccba_harness.verifier",
}


def __getattr__(name: str) -> Any:
    """Lazy import governance facade attributes per PEP 562."""
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is not None:
        mod = importlib.import_module(module_name)
        value = getattr(mod, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def __dir__() -> list[str]:
    """Expose governance facade attributes to introspection per PEP 562."""
    return sorted(set(globals().keys()) | set(__all__))
