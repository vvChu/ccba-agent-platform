"""CCBA Harness package — Core Kernel public surface & deprecated shims (Wave 3A-2).

Root exports expose the 32-symbol Core Kernel (`__all__` / `_LAZY_EXPORTS`).
Legacy symbols remain temporarily accessible via `_DEPRECATED_SHIMS` (sunset 2027-06-30)
without caching in module globals so `DeprecationWarning` stays order-independent;
prefer importing from `ccba_harness.{evals,peer,governance}` directly.
"""

from __future__ import annotations

import importlib
import subprocess  # noqa: F401  # needed as patch target for tests
import warnings
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._engine import HarnessEngine
    from ._guard import HarnessGuard
    from ._mutex import FileMutexLock
    from ._parameter_cleanliness import ParameterViolation, scan_parameter_cleanliness
    from ._parameter_cleanliness import is_statutory_clause_match as is_statutory_clause_match
    from ._skill_frontmatter import (
        FRONTMATTER_PATTERN,
        SkillFrontmatterSpec,
        parse_markdown_frontmatter,
    )
    from ._state import HarnessLocal, HarnessState
    from ._trace_regression_models import FailureTraceBundle, LockedRegressionCase
    from ._workspace_roots import WorkspaceHubContext as WorkspaceHubContext
    from ._workspace_roots import resolve_workspace_and_hub_roots
    from .architecture import ADRMatch as ADRMatch
    from .architecture import WhyExplanation as WhyExplanation
    from .architecture import explain_architecture_why as explain_architecture_why
    from .backpressure import BackpressureStatus as BackpressureStatus
    from .backpressure import PendingReviewItem as PendingReviewItem
    from .backpressure import TradeoffCard, validate_tradeoff_card
    from .backpressure import evaluate_backpressure_queue as evaluate_backpressure_queue
    from .backpressure import parse_tradeoff_card as parse_tradeoff_card
    from .blast_radius import BlastRadiusReport as BlastRadiusReport
    from .blast_radius import analyze_blast_radius as analyze_blast_radius
    from .blast_radius import calculate_risk as calculate_risk
    from .blast_radius import extract_ast_references as extract_ast_references
    from .blast_radius import recommend_tests as recommend_tests
    from .cli import run_apply_anchor_patch_cli as run_apply_anchor_patch_cli
    from .cli import run_door_triage_cli, run_notify_cli, run_peer_dispatch_cli, run_peer_mcp_cli
    from .cli import run_peer_co_review_cli as run_peer_co_review_cli
    from .dashboard import generate_swarm_dashboard_html as generate_swarm_dashboard_html
    from .dashboard import render_swarm_dashboard as render_swarm_dashboard
    from .door_policy import ONE_WAY_DOOR_MANIFEST as ONE_WAY_DOOR_MANIFEST
    from .door_policy import DoorClassificationResult, classify_pr_door
    from .door_policy import DoorType as DoorType
    from .door_policy import OneWayDoorCategory as OneWayDoorCategory
    from .door_policy import RecentMergeRecord as RecentMergeRecord
    from .door_policy import compute_cumulative_streak as compute_cumulative_streak
    from .door_policy import extract_canonical_module as extract_canonical_module
    from .door_policy import is_sampled_for_audit as is_sampled_for_audit
    from .door_policy import is_two_way_door_only as is_two_way_door_only
    from .door_policy import load_recent_merges_from_git as load_recent_merges_from_git
    from .door_policy import match_one_way_categories as match_one_way_categories
    from .economy import EconomyAuditReport as EconomyAuditReport
    from .economy import SkillPromptMetrics as SkillPromptMetrics
    from .economy import TokenROIMetrics as TokenROIMetrics
    from .economy import analyze_skill_prompt_density as analyze_skill_prompt_density
    from .economy import audit_token_economy as audit_token_economy
    from .economy import calculate_role_aware_roi as calculate_role_aware_roi
    from .economy import detect_sentence_duplicates as detect_sentence_duplicates
    from .economy import generate_prompt_pruning_report as generate_prompt_pruning_report
    from .economy import scan_all_skills_economy as scan_all_skills_economy
    from .evals import DEFAULT_FLAT_INDEX_PATH as DEFAULT_FLAT_INDEX_PATH
    from .evals import DEFAULT_UNICLASS_INDEX_PATH as DEFAULT_UNICLASS_INDEX_PATH
    from .evals import AdaptiveDataSlicer as AdaptiveDataSlicer
    from .evals import AntiDebrisScorer as AntiDebrisScorer
    from .evals import AutoItemScorer as AutoItemScorer
    from .evals import BaseScorer as BaseScorer
    from .evals import BimClassificationScorer as BimClassificationScorer
    from .evals import DiagramSyntaxScorer as DiagramSyntaxScorer
    from .evals import DockerSandboxRunner as DockerSandboxRunner
    from .evals import DockerSandboxScorer as DockerSandboxScorer
    from .evals import DynamicPerturbationEngine as DynamicPerturbationEngine
    from .evals import EvalItem as EvalItem
    from .evals import EvalItemResult as EvalItemResult
    from .evals import EvalReport as EvalReport
    from .evals import EvalRunner, send_telegram_document
    from .evals import ExactMatchScorer as ExactMatchScorer
    from .evals import FailureLedger as FailureLedger
    from .evals import FailureSignal as FailureSignal
    from .evals import GitRatchetOptimizer as GitRatchetOptimizer
    from .evals import GitRatchetTuner as GitRatchetTuner
    from .evals import JsonSchemaScorer as JsonSchemaScorer
    from .evals import LeanStructuralScorer as LeanStructuralScorer
    from .evals import LegalFlatIndex as LegalFlatIndex
    from .evals import LegalVerbatimProvenanceScorer as LegalVerbatimProvenanceScorer
    from .evals import LengthBoundsScorer as LengthBoundsScorer
    from .evals import LLMRubricScorer as LLMRubricScorer
    from .evals import OfficeStandardScorer as OfficeStandardScorer
    from .evals import PcccParametricScorer as PcccParametricScorer
    from .evals import RatchetConfig as RatchetConfig
    from .evals import RatchetReport as RatchetReport
    from .evals import RatchetTrialResult as RatchetTrialResult
    from .evals import RegexScorer as RegexScorer
    from .evals import RegressionGateVerdict as RegressionGateVerdict
    from .evals import SandboxConfig as SandboxConfig
    from .evals import SandboxExecutionResult as SandboxExecutionResult
    from .evals import ScoreResult as ScoreResult
    from .evals import SkillVelocityTracker as SkillVelocityTracker
    from .evals import SkillVersionSnapshot as SkillVersionSnapshot
    from .evals import SkillVersionStore as SkillVersionStore
    from .evals import SlicedDataset as SlicedDataset
    from .evals import SlicingTier as SlicingTier
    from .evals import StatutoryDocument as StatutoryDocument
    from .evals import UniclassEntry as UniclassEntry
    from .evals import UniclassFlatIndex as UniclassFlatIndex
    from .evals import VelocitySignalState as VelocitySignalState
    from .evals import check_skill_mutation_allowed as check_skill_mutation_allowed
    from .evals import check_telegram_token_health as check_telegram_token_health
    from .evals import classify_slicing_tier as classify_slicing_tier
    from .evals import evaluate_regression_gate as evaluate_regression_gate
    from .evals import extract_code_blocks as extract_code_blocks
    from .evals import extract_failure_signals as extract_failure_signals
    from .evals import get_bim_classification_scorers as get_bim_classification_scorers
    from .evals import get_default_domain_scorers as get_default_domain_scorers
    from .evals import get_lean_structural_scorers as get_lean_structural_scorers
    from .evals import get_legal_scorers as get_legal_scorers
    from .evals import get_office_scorers as get_office_scorers
    from .evals import get_pccc_scorers as get_pccc_scorers
    from .evals import get_unapplied_failure_signals as get_unapplied_failure_signals
    from .evals import get_visual_diagram_scorers as get_visual_diagram_scorers
    from .evals import is_signal_applied as is_signal_applied
    from .evals import load_eval_dataset as load_eval_dataset
    from .evals import load_failure_ledger as load_failure_ledger
    from .evals import load_legal_flat_index as load_legal_flat_index
    from .evals import load_uniclass_flat_index as load_uniclass_flat_index
    from .evals import preserve_yaml_frontmatter as preserve_yaml_frontmatter
    from .evals import remaining_strategies as remaining_strategies
    from .evals import render_failure_patch as render_failure_patch
    from .evals import resolve_skill_stability_zone as resolve_skill_stability_zone
    from .evals import run_eval_pipeline as run_eval_pipeline
    from .evals import save_failure_ledger as save_failure_ledger
    from .evals import send_telegram_alert as send_telegram_alert
    from .execution import DetachedExecutionEngine
    from .fleet import FleetTelemetryReport as FleetTelemetryReport
    from .fleet import SpokeTelemetrySummary as SpokeTelemetrySummary
    from .fleet import aggregate_fleet_telemetry as aggregate_fleet_telemetry
    from .fleet import generate_fleet_dashboard_html as generate_fleet_dashboard_html
    from .fleet import render_fleet_dashboard as render_fleet_dashboard
    from .fleet import scan_spoke_telemetry as scan_spoke_telemetry
    from .gpi import CANONICAL_ANCHORS as CANONICAL_ANCHORS
    from .gpi import GPI_DEADBAND_LOWER as GPI_DEADBAND_LOWER
    from .gpi import GPI_DEADBAND_UPPER as GPI_DEADBAND_UPPER
    from .gpi import GPI_STANDALONE_THRESHOLD as GPI_STANDALONE_THRESHOLD
    from .gpi import MAX_METRIC_SCORE as MAX_METRIC_SCORE
    from .gpi import MIN_METRIC_SCORE as MIN_METRIC_SCORE
    from .gpi import WEIGHT_AUTONOMOUS_INVOCATION_A as WEIGHT_AUTONOMOUS_INVOCATION_A
    from .gpi import WEIGHT_INTERFACE_COMPLEXITY_K as WEIGHT_INTERFACE_COMPLEXITY_K
    from .gpi import WEIGHT_PARENT_COUPLING_P as WEIGHT_PARENT_COUPLING_P
    from .gpi import WEIGHT_REASONING_STEPS_S as WEIGHT_REASONING_STEPS_S
    from .gpi import ArchitectureTier, GPIMetrics, calculate_gpi, evaluate_two_stage_decision
    from .gpi import CanonicalAnchor as CanonicalAnchor
    from .gpi import DecisionRequest as DecisionRequest
    from .gpi import DecisionResult as DecisionResult
    from .healing import DiagnosticIssue as DiagnosticIssue
    from .healing import ErrorCategory as ErrorCategory
    from .healing import HealingAction as HealingAction
    from .healing import HealingReport as HealingReport
    from .healing import SelfHealingEngine as SelfHealingEngine
    from .orchestrator import EvalOrchestrator as EvalOrchestrator
    from .peer import PROFILE_SPECS as PROFILE_SPECS
    from .peer import TIER_DEFAULT_MODELS as TIER_DEFAULT_MODELS
    from .peer import VERDICT_LATTICE_RANK as VERDICT_LATTICE_RANK
    from .peer import AgentIdentity as AgentIdentity
    from .peer import AnchorPatchPayload as AnchorPatchPayload
    from .peer import AutoApplyResult as AutoApplyResult
    from .peer import CombinedTelemetry as CombinedTelemetry
    from .peer import CostMode as CostMode
    from .peer import EffortType as EffortType
    from .peer import FileChange as FileChange
    from .peer import FilePatch as FilePatch
    from .peer import ModelTier as ModelTier
    from .peer import PatchReplacement as PatchReplacement
    from .peer import PeerCondition as PeerCondition
    from .peer import PeerConsensusReport as PeerConsensusReport
    from .peer import PeerExecutionProfile as PeerExecutionProfile
    from .peer import PeerPromptEnvelope as PeerPromptEnvelope
    from .peer import PeerVerdictBlock as PeerVerdictBlock
    from .peer import PeerVerdictTelemetry as PeerVerdictTelemetry
    from .peer import ProfileTelemetryItem as ProfileTelemetryItem
    from .peer import RequestType as RequestType
    from .peer import VerdictType as VerdictType
    from .peer import apply_anchor_patch as apply_anchor_patch
    from .peer import atomic_write_text as atomic_write_text
    from .peer import auto_apply_and_verify_patch
    from .peer import build_grok_cmd as build_grok_cmd
    from .peer import classify_file_role as classify_file_role
    from .peer import compute_pending_queues as compute_pending_queues
    from .peer import extract_anchor_payload as extract_anchor_payload
    from .peer import extract_frontmatter as extract_frontmatter
    from .peer import extract_grok_session_telemetry as extract_grok_session_telemetry
    from .peer import flush_pending_peer_triggers as flush_pending_peer_triggers
    from .peer import get_git_toplevel as get_git_toplevel
    from .peer import inspect_session_liveness as inspect_session_liveness
    from .peer import invoke_grok_cli as invoke_grok_cli
    from .peer import orchestrate_peer_co_review as orchestrate_peer_co_review
    from .peer import parse_envelope_from_md as parse_envelope_from_md
    from .peer import parse_verdict_from_md as parse_verdict_from_md
    from .peer import publish_peer_message as publish_peer_message
    from .peer import recover_pending_anchor_transactions as recover_pending_anchor_transactions
    from .peer import render_consensus_report_markdown as render_consensus_report_markdown
    from .peer import render_prompt_header as render_prompt_header
    from .peer import render_verdict_header as render_verdict_header
    from .peer import run_sync_cycle as run_sync_cycle
    from .peer import safe_read_and_hash as safe_read_and_hash
    from .peer import scan_peer_exchange as scan_peer_exchange
    from .peer import synthesize_verdicts as synthesize_verdicts
    from .peer_gate import GateCheck as GateCheck
    from .peer_gate import GateResult as GateResult
    from .peer_gate import check_ast_function_length as check_ast_function_length
    from .peer_gate import check_hub_import_depth as check_hub_import_depth
    from .peer_gate import check_module_size_budget as check_module_size_budget
    from .peer_gate import check_redundant_comments as check_redundant_comments
    from .peer_gate import check_secret_ip_cleanliness as check_secret_ip_cleanliness
    from .peer_gate import print_summary_table as print_summary_table
    from .peer_gate import run_full_gate as run_full_gate
    from .peer_gate import run_implementation_gate as run_implementation_gate
    from .peer_gate import write_verdict_file as write_verdict_file
    from .skill_validator import SkillAuditIssue, SkillValidator
    from .streamer import AsyncTranscriptFollower as AsyncTranscriptFollower
    from .streamer import OfflineBufferManager as OfflineBufferManager
    from .streamer import StreamingConfig as StreamingConfig
    from .streamer import StreamingReport as StreamingReport
    from .streamer import StreamingStatus as StreamingStatus
    from .streamer import TelemetryEvent as TelemetryEvent
    from .streamer import TelemetryEventType as TelemetryEventType
    from .streamer import TelemetryStreamingBridge as TelemetryStreamingBridge
    from .telemetry import OtelSpanExporter as OtelSpanExporter
    from .telemetry import SubagentSessionMetrics as SubagentSessionMetrics
    from .telemetry import SwarmSessionTelemetryReport as SwarmSessionTelemetryReport
    from .telemetry import TokenEstimator as TokenEstimator
    from .telemetry import ToolCallRecord as ToolCallRecord
    from .telemetry import TranscriptStep as TranscriptStep
    from .telemetry import TurnRecord as TurnRecord
    from .telemetry import analyze_subagent_transcript as analyze_subagent_transcript
    from .telemetry import audit_swarm_session as audit_swarm_session
    from .telemetry import check_subagent_budget as check_subagent_budget
    from .telemetry import find_spawned_subagent_ids as find_spawned_subagent_ids
    from .telemetry import resolve_transcript_path as resolve_transcript_path
    from .telemetry import stream_transcript_steps as stream_transcript_steps
    from .trace_regression import TraceRegressionHarness
    from .verifier import CommandResult as CommandResult
    from .verifier import PatchVerificationReport as PatchVerificationReport
    from .verifier import check_harness_git_provenance as check_harness_git_provenance
    from .verifier import compute_file_lf_sha256 as compute_file_lf_sha256
    from .verifier import poll_loopback_readiness as poll_loopback_readiness
    from .verifier import resolve_preset_commands as resolve_preset_commands
    from .verifier import verify_document_artifact as verify_document_artifact
    from .verifier import verify_patch_execution as verify_patch_execution

_DEPRECATION_SUNSET = "2027-06-30"

__all__ = [
    "HarnessEngine",
    "HarnessGuard",
    "FileMutexLock",
    "HarnessLocal",
    "HarnessState",
    "DetachedExecutionEngine",
    "EvalRunner",
    "SkillValidator",
    "SkillAuditIssue",
    "ArchitectureTier",
    "GPIMetrics",
    "calculate_gpi",
    "evaluate_two_stage_decision",
    "auto_apply_and_verify_patch",
    "run_peer_dispatch_cli",
    "run_peer_mcp_cli",
    "DoorClassificationResult",
    "classify_pr_door",
    "TradeoffCard",
    "validate_tradeoff_card",
    "run_door_triage_cli",
    "run_notify_cli",
    "send_telegram_document",
    "FRONTMATTER_PATTERN",
    "SkillFrontmatterSpec",
    "parse_markdown_frontmatter",
    "ParameterViolation",
    "scan_parameter_cleanliness",
    "resolve_workspace_and_hub_roots",
    "FailureTraceBundle",
    "LockedRegressionCase",
    "TraceRegressionHarness",
]

# Unannotated ast.Assign so check_init_lazy_exports_parity inspects all keys.
_LAZY_EXPORTS = {
    "HarnessEngine": "ccba_harness._engine",
    "HarnessGuard": "ccba_harness._guard",
    "FileMutexLock": "ccba_harness._mutex",
    "HarnessLocal": "ccba_harness._state",
    "HarnessState": "ccba_harness._state",
    "DetachedExecutionEngine": "ccba_harness.execution",
    "EvalRunner": "ccba_harness.evals",
    "SkillValidator": "ccba_harness.skill_validator",
    "SkillAuditIssue": "ccba_harness.skill_validator",
    "ArchitectureTier": "ccba_harness.gpi",
    "GPIMetrics": "ccba_harness.gpi",
    "calculate_gpi": "ccba_harness.gpi",
    "evaluate_two_stage_decision": "ccba_harness.gpi",
    "auto_apply_and_verify_patch": "ccba_harness.peer",
    "run_peer_dispatch_cli": "ccba_harness.cli",
    "run_peer_mcp_cli": "ccba_harness.cli",
    "DoorClassificationResult": "ccba_harness.door_policy",
    "classify_pr_door": "ccba_harness.door_policy",
    "TradeoffCard": "ccba_harness.backpressure",
    "validate_tradeoff_card": "ccba_harness.backpressure",
    "run_door_triage_cli": "ccba_harness.cli",
    "run_notify_cli": "ccba_harness.cli",
    "send_telegram_document": "ccba_harness.evals",
    "FRONTMATTER_PATTERN": "ccba_harness._skill_frontmatter",
    "SkillFrontmatterSpec": "ccba_harness._skill_frontmatter",
    "parse_markdown_frontmatter": "ccba_harness._skill_frontmatter",
    "ParameterViolation": "ccba_harness._parameter_cleanliness",
    "scan_parameter_cleanliness": "ccba_harness._parameter_cleanliness",
    "resolve_workspace_and_hub_roots": "ccba_harness._workspace_roots",
    "FailureTraceBundle": "ccba_harness._trace_regression_models",
    "LockedRegressionCase": "ccba_harness._trace_regression_models",
    "TraceRegressionHarness": "ccba_harness.trace_regression",
}

# Deprecated root re-exports (sunset 2027-06-30); prefer ccba_harness.{evals,peer,governance}.
_DEPRECATED_SHIMS = {
    "ADRMatch": "ccba_harness.architecture",
    "AdaptiveDataSlicer": "ccba_harness.evals",
    "AgentIdentity": "ccba_harness.peer",
    "AnchorPatchPayload": "ccba_harness.peer",
    "AntiDebrisScorer": "ccba_harness.evals",
    "AsyncTranscriptFollower": "ccba_harness.streamer",
    "AutoApplyResult": "ccba_harness.peer",
    "AutoItemScorer": "ccba_harness.evals",
    "BackpressureStatus": "ccba_harness.backpressure",
    "BaseScorer": "ccba_harness.evals",
    "BimClassificationScorer": "ccba_harness.evals",
    "BlastRadiusReport": "ccba_harness.blast_radius",
    "CANONICAL_ANCHORS": "ccba_harness.gpi",
    "CanonicalAnchor": "ccba_harness.gpi",
    "CombinedTelemetry": "ccba_harness.peer",
    "CommandResult": "ccba_harness.verifier",
    "CostMode": "ccba_harness.peer",
    "DEFAULT_FLAT_INDEX_PATH": "ccba_harness.evals",
    "DEFAULT_UNICLASS_INDEX_PATH": "ccba_harness.evals",
    "DecisionRequest": "ccba_harness.gpi",
    "DecisionResult": "ccba_harness.gpi",
    "DiagnosticIssue": "ccba_harness.healing",
    "DiagramSyntaxScorer": "ccba_harness.evals",
    "DockerSandboxRunner": "ccba_harness.evals",
    "DockerSandboxScorer": "ccba_harness.evals",
    "DoorType": "ccba_harness.door_policy",
    "DynamicPerturbationEngine": "ccba_harness.evals",
    "EconomyAuditReport": "ccba_harness.economy",
    "EffortType": "ccba_harness.peer",
    "ErrorCategory": "ccba_harness.healing",
    "EvalItem": "ccba_harness.evals",
    "EvalItemResult": "ccba_harness.evals",
    "EvalOrchestrator": "ccba_harness.orchestrator",
    "EvalReport": "ccba_harness.evals",
    "ExactMatchScorer": "ccba_harness.evals",
    "FailureLedger": "ccba_harness.evals",
    "FailureSignal": "ccba_harness.evals",
    "FileChange": "ccba_harness.peer",
    "FilePatch": "ccba_harness.peer",
    "FleetTelemetryReport": "ccba_harness.fleet",
    "GPI_DEADBAND_LOWER": "ccba_harness.gpi",
    "GPI_DEADBAND_UPPER": "ccba_harness.gpi",
    "GPI_STANDALONE_THRESHOLD": "ccba_harness.gpi",
    "GateCheck": "ccba_harness.peer_gate",
    "GateResult": "ccba_harness.peer_gate",
    "GitRatchetOptimizer": "ccba_harness.evals",
    "GitRatchetTuner": "ccba_harness.evals",
    "HealingAction": "ccba_harness.healing",
    "HealingReport": "ccba_harness.healing",
    "JsonSchemaScorer": "ccba_harness.evals",
    "LLMRubricScorer": "ccba_harness.evals",
    "LeanStructuralScorer": "ccba_harness.evals",
    "LegalFlatIndex": "ccba_harness.evals",
    "LegalVerbatimProvenanceScorer": "ccba_harness.evals",
    "LengthBoundsScorer": "ccba_harness.evals",
    "MAX_METRIC_SCORE": "ccba_harness.gpi",
    "MIN_METRIC_SCORE": "ccba_harness.gpi",
    "ModelTier": "ccba_harness.peer",
    "ONE_WAY_DOOR_MANIFEST": "ccba_harness.door_policy",
    "OfficeStandardScorer": "ccba_harness.evals",
    "OfflineBufferManager": "ccba_harness.streamer",
    "OneWayDoorCategory": "ccba_harness.door_policy",
    "OtelSpanExporter": "ccba_harness.telemetry",
    "PROFILE_SPECS": "ccba_harness.peer",
    "PatchReplacement": "ccba_harness.peer",
    "PatchVerificationReport": "ccba_harness.verifier",
    "PcccParametricScorer": "ccba_harness.evals",
    "PeerCondition": "ccba_harness.peer",
    "PeerConsensusReport": "ccba_harness.peer",
    "PeerExecutionProfile": "ccba_harness.peer",
    "PeerPromptEnvelope": "ccba_harness.peer",
    "PeerVerdictBlock": "ccba_harness.peer",
    "PeerVerdictTelemetry": "ccba_harness.peer",
    "PendingReviewItem": "ccba_harness.backpressure",
    "ProfileTelemetryItem": "ccba_harness.peer",
    "RatchetConfig": "ccba_harness.evals",
    "RatchetReport": "ccba_harness.evals",
    "RatchetTrialResult": "ccba_harness.evals",
    "RecentMergeRecord": "ccba_harness.door_policy",
    "RegexScorer": "ccba_harness.evals",
    "RegressionGateVerdict": "ccba_harness.evals",
    "RequestType": "ccba_harness.peer",
    "SandboxConfig": "ccba_harness.evals",
    "SandboxExecutionResult": "ccba_harness.evals",
    "ScoreResult": "ccba_harness.evals",
    "SelfHealingEngine": "ccba_harness.healing",
    "SkillPromptMetrics": "ccba_harness.economy",
    "SkillVelocityTracker": "ccba_harness.evals",
    "SkillVersionSnapshot": "ccba_harness.evals",
    "SkillVersionStore": "ccba_harness.evals",
    "SlicedDataset": "ccba_harness.evals",
    "SlicingTier": "ccba_harness.evals",
    "SpokeTelemetrySummary": "ccba_harness.fleet",
    "StatutoryDocument": "ccba_harness.evals",
    "StreamingConfig": "ccba_harness.streamer",
    "StreamingReport": "ccba_harness.streamer",
    "StreamingStatus": "ccba_harness.streamer",
    "SubagentSessionMetrics": "ccba_harness.telemetry",
    "SwarmSessionTelemetryReport": "ccba_harness.telemetry",
    "TIER_DEFAULT_MODELS": "ccba_harness.peer",
    "TelemetryEvent": "ccba_harness.streamer",
    "TelemetryEventType": "ccba_harness.streamer",
    "TelemetryStreamingBridge": "ccba_harness.streamer",
    "TokenEstimator": "ccba_harness.telemetry",
    "TokenROIMetrics": "ccba_harness.economy",
    "ToolCallRecord": "ccba_harness.telemetry",
    "TranscriptStep": "ccba_harness.telemetry",
    "TurnRecord": "ccba_harness.telemetry",
    "UniclassEntry": "ccba_harness.evals",
    "UniclassFlatIndex": "ccba_harness.evals",
    "VERDICT_LATTICE_RANK": "ccba_harness.peer",
    "VelocitySignalState": "ccba_harness.evals",
    "VerdictType": "ccba_harness.peer",
    "WEIGHT_AUTONOMOUS_INVOCATION_A": "ccba_harness.gpi",
    "WEIGHT_INTERFACE_COMPLEXITY_K": "ccba_harness.gpi",
    "WEIGHT_PARENT_COUPLING_P": "ccba_harness.gpi",
    "WEIGHT_REASONING_STEPS_S": "ccba_harness.gpi",
    "WhyExplanation": "ccba_harness.architecture",
    "WorkspaceHubContext": "ccba_harness._workspace_roots",
    "aggregate_fleet_telemetry": "ccba_harness.fleet",
    "analyze_blast_radius": "ccba_harness.blast_radius",
    "analyze_skill_prompt_density": "ccba_harness.economy",
    "analyze_subagent_transcript": "ccba_harness.telemetry",
    "apply_anchor_patch": "ccba_harness.peer",
    "atomic_write_text": "ccba_harness.peer",
    "audit_swarm_session": "ccba_harness.telemetry",
    "audit_token_economy": "ccba_harness.economy",
    "build_grok_cmd": "ccba_harness.peer",
    "calculate_risk": "ccba_harness.blast_radius",
    "calculate_role_aware_roi": "ccba_harness.economy",
    "check_ast_function_length": "ccba_harness.peer_gate",
    "check_harness_git_provenance": "ccba_harness.verifier",
    "check_hub_import_depth": "ccba_harness.peer_gate",
    "check_module_size_budget": "ccba_harness.peer_gate",
    "check_redundant_comments": "ccba_harness.peer_gate",
    "check_secret_ip_cleanliness": "ccba_harness.peer_gate",
    "check_skill_mutation_allowed": "ccba_harness.evals",
    "check_subagent_budget": "ccba_harness.telemetry",
    "check_telegram_token_health": "ccba_harness.evals",
    "classify_file_role": "ccba_harness.peer",
    "classify_slicing_tier": "ccba_harness.evals",
    "compute_cumulative_streak": "ccba_harness.door_policy",
    "compute_file_lf_sha256": "ccba_harness.verifier",
    "compute_pending_queues": "ccba_harness.peer",
    "detect_sentence_duplicates": "ccba_harness.economy",
    "evaluate_backpressure_queue": "ccba_harness.backpressure",
    "evaluate_regression_gate": "ccba_harness.evals",
    "explain_architecture_why": "ccba_harness.architecture",
    "extract_anchor_payload": "ccba_harness.peer",
    "extract_ast_references": "ccba_harness.blast_radius",
    "extract_canonical_module": "ccba_harness.door_policy",
    "extract_code_blocks": "ccba_harness.evals",
    "extract_failure_signals": "ccba_harness.evals",
    "extract_frontmatter": "ccba_harness.peer",
    "extract_grok_session_telemetry": "ccba_harness.peer",
    "find_spawned_subagent_ids": "ccba_harness.telemetry",
    "flush_pending_peer_triggers": "ccba_harness.peer",
    "generate_fleet_dashboard_html": "ccba_harness.fleet",
    "generate_prompt_pruning_report": "ccba_harness.economy",
    "generate_swarm_dashboard_html": "ccba_harness.dashboard",
    "get_bim_classification_scorers": "ccba_harness.evals",
    "get_default_domain_scorers": "ccba_harness.evals",
    "get_git_toplevel": "ccba_harness.peer",
    "get_lean_structural_scorers": "ccba_harness.evals",
    "get_legal_scorers": "ccba_harness.evals",
    "get_office_scorers": "ccba_harness.evals",
    "get_pccc_scorers": "ccba_harness.evals",
    "get_unapplied_failure_signals": "ccba_harness.evals",
    "get_visual_diagram_scorers": "ccba_harness.evals",
    "inspect_session_liveness": "ccba_harness.peer",
    "invoke_grok_cli": "ccba_harness.peer",
    "is_sampled_for_audit": "ccba_harness.door_policy",
    "is_signal_applied": "ccba_harness.evals",
    "is_statutory_clause_match": "ccba_harness._parameter_cleanliness",
    "is_two_way_door_only": "ccba_harness.door_policy",
    "load_eval_dataset": "ccba_harness.evals",
    "load_failure_ledger": "ccba_harness.evals",
    "load_legal_flat_index": "ccba_harness.evals",
    "load_recent_merges_from_git": "ccba_harness.door_policy",
    "load_uniclass_flat_index": "ccba_harness.evals",
    "match_one_way_categories": "ccba_harness.door_policy",
    "orchestrate_peer_co_review": "ccba_harness.peer",
    "parse_envelope_from_md": "ccba_harness.peer",
    "parse_tradeoff_card": "ccba_harness.backpressure",
    "parse_verdict_from_md": "ccba_harness.peer",
    "poll_loopback_readiness": "ccba_harness.verifier",
    "preserve_yaml_frontmatter": "ccba_harness.evals",
    "print_summary_table": "ccba_harness.peer_gate",
    "publish_peer_message": "ccba_harness.peer",
    "recommend_tests": "ccba_harness.blast_radius",
    "recover_pending_anchor_transactions": "ccba_harness.peer",
    "remaining_strategies": "ccba_harness.evals",
    "render_consensus_report_markdown": "ccba_harness.peer",
    "render_failure_patch": "ccba_harness.evals",
    "render_fleet_dashboard": "ccba_harness.fleet",
    "render_prompt_header": "ccba_harness.peer",
    "render_swarm_dashboard": "ccba_harness.dashboard",
    "render_verdict_header": "ccba_harness.peer",
    "resolve_preset_commands": "ccba_harness.verifier",
    "resolve_skill_stability_zone": "ccba_harness.evals",
    "resolve_transcript_path": "ccba_harness.telemetry",
    "run_apply_anchor_patch_cli": "ccba_harness.cli",
    "run_eval_pipeline": "ccba_harness.evals",
    "run_full_gate": "ccba_harness.peer_gate",
    "run_implementation_gate": "ccba_harness.peer_gate",
    "run_peer_co_review_cli": "ccba_harness.cli",
    "run_sync_cycle": "ccba_harness.peer",
    "safe_read_and_hash": "ccba_harness.peer",
    "save_failure_ledger": "ccba_harness.evals",
    "scan_all_skills_economy": "ccba_harness.economy",
    "scan_peer_exchange": "ccba_harness.peer",
    "scan_spoke_telemetry": "ccba_harness.fleet",
    "send_telegram_alert": "ccba_harness.evals",
    "stream_transcript_steps": "ccba_harness.telemetry",
    "synthesize_verdicts": "ccba_harness.peer",
    "verify_document_artifact": "ccba_harness.verifier",
    "verify_patch_execution": "ccba_harness.verifier",
    "write_verdict_file": "ccba_harness.peer_gate",
}


def __getattr__(name: str) -> Any:
    """Lazy import Core Kernel attributes and warn on deprecated root shims per PEP 562."""
    module_name = _LAZY_EXPORTS.get(name)
    if module_name is not None:
        mod = importlib.import_module(module_name)
        value = getattr(mod, name)
        globals()[name] = value
        return value
    shim_module = _DEPRECATED_SHIMS.get(name)
    if shim_module is not None:
        warnings.warn(
            f"Importing '{name}' from 'ccba_harness' is deprecated and will be removed after "
            f"{_DEPRECATION_SUNSET}; import from '{shim_module}' (or ccba_harness.{{evals,peer,governance}}) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        return getattr(importlib.import_module(shim_module), name)
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


def __dir__() -> list[str]:
    """Expose Core Kernel and deprecated shim attributes to introspection per PEP 562."""
    return sorted(set(globals().keys()) | set(__all__) | set(_DEPRECATED_SHIMS.keys()))
