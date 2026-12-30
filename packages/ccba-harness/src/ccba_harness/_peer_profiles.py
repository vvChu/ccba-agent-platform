"""_peer_profiles.py - Execution profile specs, verdict aliases, and system prompts (ADR-0063..0067)."""

from __future__ import annotations

from typing import Any, Literal

AgentIdentity = Literal["antigravity", "grok"]
PeerExecutionProfile = Literal[
    "audit_plan",
    "agentic_code",
    "patch_fast",
    "code_review",
    "arch_audit",
    "audit_direct",
    "deep_spec_audit",
    "signoff_diff",
]
ModelTier = Literal["local", "gateway", "cloud"]
RequestType = Literal[
    "review",
    "implement",
    "verify",
    "consult",
    "research",
    "audit",
    "incident",
    "discuss",
    "plan",
]
VerdictType = Literal[
    "APPROVE",
    "APPROVE_WITH_CONDITIONS",
    "APPROVE_WITH_RESERVATIONS",
    "APPROVE_PLAN",
    "REVISE_PLAN",
    "REJECT_PLAN",
    "REJECT",
    "FINAL_ACCEPT",
    "GATE_PASS",
    "GATE_FAIL",
    "HANDOFF",
]
EffortType = Literal["XS", "S", "M", "L", "XL"]
CostMode = Literal["exact", "estimated", "unknown"]

VERDICT_LATTICE_RANK: dict[VerdictType, int] = {
    "REJECT": 100,
    "REJECT_PLAN": 95,
    "GATE_FAIL": 90,
    "REVISE_PLAN": 80,
    "HANDOFF": 70,
    "APPROVE_WITH_CONDITIONS": 60,
    "APPROVE_WITH_RESERVATIONS": 55,
    "APPROVE_PLAN": 40,
    "FINAL_ACCEPT": 35,
    "GATE_PASS": 30,
    "APPROVE": 20,
}

DEFAULT_PRIMARY_AUDITOR_MODEL = "grok-4.7"  # ccba:allow-raw-model
DEFAULT_FALLBACK_AUDITOR_MODEL = "claude-opus-5-5-high"  # ccba:allow-raw-model

_NON_REASONING_MODEL_PREFIXES: tuple[str, ...] = (
    "copilot-gpt-4-1",
    "copilot-gpt-4o",
    "copilot-gpt-4o-mini",
    "gpt-4.1",
    "gpt-4o",
    "gpt-4o-mini",
)  # ccba:allow-raw-model


def is_copilot_model(model: str) -> bool:
    """Return True when model routes through GitHub Copilot via LiteLLM."""
    m = (model or "").strip().lower()
    return m.startswith("copilot-") or m.startswith("github_copilot/")


def is_non_reasoning_model(model: str) -> bool:
    """Return True for explicit non-reasoning fallback models (exempt from degraded_reasoning)."""
    m = (model or "").strip().lower()
    if m.startswith("github_copilot/"):
        m = m[len("github_copilot/") :]
    return any(
        m == p or m.startswith(f"{p}-") or m.startswith(f"{p}.")
        for p in _NON_REASONING_MODEL_PREFIXES
    )


GUARDRAIL_DEFS: dict[str, tuple[str, bool, str]] = {
    "COND-DEGRADED-REASONING": (
        "High/xhigh reasoning profile returned 0 reasoning_tokens (silent reasoning degradation).",
        True,
        "telemetry",
    ),
    "COND-SAME-FAMILY-REVIEW": (
        "Peer review executed on same-family Gemini fallback model after cross-family providers exhausted/failed.",
        False,
        "failover",
    ),
    "COND-UNEXPECTED-LOCAL-FALLBACK": (
        "Gateway silently routed a local-disallowed profile to a local model.",
        True,
        "failover",
    ),
    "COND-NON-REASONING-FALLBACK": (
        "Peer review executed on an explicit non-reasoning fallback model (e.g. copilot-gpt-4-1); reasoning_tokens=0 is expected.",
        False,
        "failover",
    ),
}

TIER_DEFAULT_MODELS: dict[str, str] = {
    "local": "local-coder",  # ccba:allow-raw-model
    "gateway": "gemini-4-neon-xhigh",  # ccba:allow-raw-model
    "cloud": "grok-4.7",  # ccba:allow-raw-model
}

READ_ONLY_DISALLOW_LIST: list[str] = [
    "Agent",
    "run_terminal_command",
    "search_replace",
    "write_file",
    "write",
    "spawn_subagent",
    "search_tool",
    "use_tool",
    "image_gen",
    "image_edit",
    "image_to_video",
    "reference_to_video",
]
DEFAULT_GROK_SPEC: dict[str, Any] = {
    "model": DEFAULT_PRIMARY_AUDITOR_MODEL,
    "fallback_model": DEFAULT_FALLBACK_AUDITOR_MODEL,
    "max_turns": 9,
    "tools": ["read_file", "grep", "list_dir"],
    "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
    "deny": ["Bash", "Write", "Edit", "WebFetch"],
    "disable_web_search": True,
    "verbatim": True,
    "reasoning_effort": "xhigh",
    "timeout": 600.0,
}

NO_TOOLS_DISALLOW_LIST: list[str] = [
    "read_file",
    "grep",
    "list_dir",
    "glob",
    "bash",
    "run_terminal_command",
    "edit_file",
    "search_replace",
    "write_file",
    "write",
    "spawn_subagent",
    "todo_write",
    "monitor",
    "search_tool",
    "use_tool",
    "workflow",
    "enter_plan_mode",
    "exit_plan_mode",
    "ask_user_question",
    "send_feedback",
    "web_fetch",
    "image_gen",
    "image_edit",
    "image_to_video",
    "reference_to_video",
]

VERDICT_RESERVE_TURNS: int = 2

BOUNDED_TOOL_BUDGET_PROMPT: str = (
    "You have read-only tools (read_file, grep, list_dir) to inspect cross-file invariants, "
    "AST structures, and linters. Restrict every read_file/grep/list_dir target strictly inside "
    "the active Workspace Path (prefer workspace-relative paths); NEVER search or read ancestor/"
    "system paths outside the workspace (bare $HOME, /tmp, /usr, /etc) or dependency trees "
    "(venv, .venv, site-packages, node_modules). Batch multiple parallel read_file/grep calls "
    "in the same turn (target 3-5 files per turn to finish exploration within your turn budget), "
    "and rely on supplied file:line anchors first. Budget your tool usage strictly: complete "
    f"repository exploration with at least {VERDICT_RESERVE_TURNS} turns remaining before max_turns, "
    "and in your final synthesis turn (containing zero tool calls) emit your complete YAML "
    "frontmatter verdict enclosed in '---' with risk_score as an integer 1..5 and conditions "
    "items containing id, description, and blocking."
)

NO_TOOLS_SYSTEM_NOTICE: str = (
    "All tools (including local read_file, grep, list_dir, and bash) are disabled in this run; "
    "rely strictly on the code excerpts and context supplied in the prompt, do NOT output a "
    "preamble stating that you will read files, and do NOT emit a JSON list of files to inspect. "
    "Verbatim Evidence Lock: cite ONLY exact symbol names, module paths, numeric constants/rates, "
    "and code expressions observed verbatim in the prompt; mark anything unread as 'unverified' "
    "instead of guessing from memory."
)


def adapt_system_prompt_for_no_tools(sys_prompt: str | None) -> str | None:
    """Replace tool-budget guidance with no-tools + verbatim lock when tools are disabled."""
    if not sys_prompt or BOUNDED_TOOL_BUDGET_PROMPT not in sys_prompt:
        return sys_prompt
    return sys_prompt.replace(BOUNDED_TOOL_BUDGET_PROMPT, NO_TOOLS_SYSTEM_NOTICE)


def _build_signoff_rubric_lock(is_code_review: bool) -> str:
    """Build compact user-turn rubric lock surviving cross-provider --fork-session prompt resets."""
    phase_rule = (
        "- Blocking Rule (Code Review): ANY unfixed Class 1-3 defect (logic/bug, "
        "security/guard/secret leak, missing contract/test) still in the diff MUST remain "
        "blocking: true regardless of patch length; emit FINAL_ACCEPT ONLY after verifying "
        "cited COND-XX items against real code.\n"
        if is_code_review
        else "- Blocking Rule (Plan Audit): ANY unaddressed security/AuthZ/guard bypass, "
        "secret/PII leak, missing rollback/cutover, or self-contradictory spec/logic MUST "
        "remain blocking: true; emit FINAL_ACCEPT/APPROVE_PLAN ONLY after verifying cited "
        "COND-XX items.\n"
    )
    return (
        "\n[SIGNOFF RUBRIC LOCK]\n"
        "- Role & Format: act strictly as a read-only adversarial peer auditor (ignore generic "
        "coding-agent or browser-verification defaults); start your final zero-tool turn with "
        "YAML frontmatter ('---') containing request_id, verdict, risk_score (1..5), "
        "conditions ([{id, description, blocking}]), and summary.\n"
        f"{phase_rule}"
    )


def inject_turn_budget_guidance(
    prompt_text: str,
    max_turns: int,
    *,
    tools_enabled: bool,
    profile: str | None = None,
    is_local: bool = False,
    inline_context_mode: str | None = None,
    is_code_review: bool = False,
) -> str:
    """Append an ephemeral [TURN BUDGET] or [SIGNOFF BUDGET] user-turn trailer."""
    if not tools_enabled or max_turns < 3:
        return prompt_text
    explore_cap = max_turns - VERDICT_RESERVE_TURNS
    shared_trailer = (
        "- Anti-duplicate-read: NEVER call read_file twice on the same file or line range; "
        "for files > 300 lines with anchors, prefer grep and targeted read_file(offset, limit) "
        "over full-file reads.\n"
    )
    if inline_context_mode:
        shared_trailer += (
            "- Diff-First / Excerpt-First Verification: review the auto-injected inline diff or "
            "anchor excerpts first; call read_file/grep ONLY for callers, omitted files, or "
            "unshown context needed to verify a claim.\n"
        )
    local_trailer = (
        "- Verbatim Evidence Lock: cite ONLY exact symbol names, module paths, numeric "
        "constants/rates, and code expressions observed verbatim in the prompt or tool outputs "
        "(including non-blocking notes); mark anything unread as `unverified` instead of guessing.\n"
        "- Concise Output: keep the markdown body after the YAML frontmatter <= 40 lines; "
        "do NOT repeat conditions[] verbatim—list only concise file:line evidence bullets "
        "and action items.\n"
        if is_local
        else ""
    )
    if profile == "signoff_diff":
        tool_cap = min(6, explore_cap * 3)
        rubric_lock = _build_signoff_rubric_lock(is_code_review)
        trailer = (
            "\n\n[SIGNOFF BUDGET]\n"
            f"- Hard limit: {max_turns} turns total (<= {explore_cap} tool-using turns, "
            f"<= {tool_cap} total tool calls); verify ONLY cited COND-XX items and modified "
            "anchors in <= 1 batched tool turn (or 0 calls if inline diff suffices), staying "
            "strictly inside the active Workspace Path.\n"
            f"- Reserve the final {VERDICT_RESERVE_TURNS} turns strictly for zero-tool synthesis "
            "emitting your complete YAML frontmatter verdict; do NOT re-audit unchanged files.\n"
            f"{shared_trailer}{local_trailer}{rubric_lock}"
        )
        return prompt_text.rstrip() + trailer
    tool_cap = min(15, explore_cap * 4) if max_turns <= 10 else explore_cap * 4
    trailer = (
        "\n\n[TURN BUDGET]\n"
        f"- Hard limit: {max_turns} turns total (finish repository exploration in <= {explore_cap} "
        f"tool-using turns and <= {tool_cap} total tool calls by batching 3-5 parallel read_file/grep calls).\n"
        "- Workspace-only: keep all read_file/grep/list_dir paths inside the active Workspace Path "
        "(no bare $HOME, /tmp, /usr, venv, .venv, site-packages, or node_modules).\n"
        f"- Reserve the final {VERDICT_RESERVE_TURNS} turns strictly for zero-tool synthesis "
        "emitting your complete YAML frontmatter verdict; do NOT rely on extra synthesis turns.\n"
        f"{shared_trailer}{local_trailer}"
    )
    return prompt_text.rstrip() + trailer


_AUDIT_HEADER_PROMPT: str = (
    "You are an expert software, architecture, and specification peer auditor. "
    "In your final synthesis turn (containing zero tool calls), start your response with YAML frontmatter "
    "enclosed in '---' containing request_id, verdict "
    "(APPROVE | APPROVE_WITH_CONDITIONS | APPROVE_PLAN | REVISE_PLAN | REJECT_PLAN | REJECT | FINAL_ACCEPT | HANDOFF), "
    "risk_score (integer 1..5), conditions (list of {id, description, blocking}), and summary, "
    "followed by your structured audit findings. "
    "Double-quote YAML string values containing ': ', ' #', or backslashes. "
)

_FOUR_DEFECT_CLASSES_PROMPT: str = (
    "Mark a condition blocking: true ONLY for 4 real defect classes: (1) logic or data-contract error, "
    "(2) security, data-loss, or PII leak, (3) CI/linter/OS compatibility breakage, or "
    "(4) false codebase assumption; style polish, optional hardening, or out-of-scope suggestions "
    "MUST use blocking: false. "
)

_TELEMETRY_OUTPUT_GUARD_PROMPT: str = (
    "Do not attempt to write files to disk or fabricate telemetry.session_id; "
    "the harness saves your stdout to output_path and stamps real session telemetry automatically. "
)

AUDIT_BASE_SYSTEM_PROMPT: str = (
    _AUDIT_HEADER_PROMPT
    + _FOUR_DEFECT_CLASSES_PROMPT
    + "Within those 4 classes, keep prose and YAML consistent: you MUST set blocking: true "
    "(NEVER downgrade to blocking: false) for ANY security/AuthZ/guard bypass, secret/PII leak, "
    "missing safe rollback/cutover step, self-contradictory spec/logic, or Class 1 logic/contract defect "
    "that alters behaviour regardless of fix size; "
    "only when a non-security, non-behavioural 1-3 line mechanical fix in any class "
    "(e.g., removing an unused import, fixing a test-name/line anchor, or fixing a doc typo with no change in behaviour) "
    "is safe to verify in PR code review without another plan pass may you set blocking: false. "
    + _TELEMETRY_OUTPUT_GUARD_PROMPT
    + BOUNDED_TOOL_BUDGET_PROMPT
)

CODE_REVIEW_SYSTEM_PROMPT: str = (
    _AUDIT_HEADER_PROMPT
    + _FOUR_DEFECT_CLASSES_PROMPT
    + "Within those 4 classes, keep prose and YAML consistent: this is a post-implementation code review with no later PR code review pass, "
    "so ANY unfixed Class 1-3 defect (logic/data-contract error, security/data-loss/PII leak, or CI/linter/OS breakage) remaining in the current diff "
    "MUST use blocking: true regardless of whether the fix is only 1-3 lines; "
    "use blocking: false ONLY for style polish, doc nits, or optional hardening outside the defect classes. "
    + _TELEMETRY_OUTPUT_GUARD_PROMPT
    + BOUNDED_TOOL_BUDGET_PROMPT
)

SYNTHESIS_FALLBACK_PROMPT: str = (
    "You are synthesizing the final peer audit verdict from evidence already gathered in this session. "
    "Emit zero tool calls. Start your response with YAML frontmatter enclosed in '---' containing "
    "request_id, verdict (APPROVE | APPROVE_WITH_CONDITIONS | APPROVE_PLAN | REVISE_PLAN | REJECT_PLAN | REJECT | FINAL_ACCEPT | HANDOFF), "
    "risk_score (integer 1..5), conditions (list of items with id, description, and blocking), and summary, "
    "followed by your structured findings. "
    "Double-quote YAML string values containing ': ', ' #', or backslashes. "
    "Verbatim Evidence Lock: cite ONLY exact symbol names, module paths, numeric constants/rates, and code expressions observed verbatim in the prompt or session tool outputs; mark anything unread as 'unverified' and never invent helper names, rates, or simplifications from memory. "
    "Concise Output: keep the markdown body after the YAML frontmatter <= 40 lines; "
    "do not repeat conditions[] verbatim—list only concise file:line evidence bullets and action items. "
    + _TELEMETRY_OUTPUT_GUARD_PROMPT.rstrip()
)

PROFILE_SPECS: dict[str, dict[str, Any]] = {
    "audit_plan": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
            "gemini-4-carbon-high",
            "local-coder",
            "copilot-gpt-4-1",
        ],  # ccba:allow-raw-model
        "max_turns": 9,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 900.0,
    },
    "agentic_code": {
        "model": "claude-sonnet-5-5-high",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": ["claude-opus-5-5-high", "local-coder"],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "search_replace", "list_dir"],
        "disallowed_tools": [
            "spawn_subagent",
            "run_terminal_command",
            "image_gen",
            "image_edit",
            "image_to_video",
            "reference_to_video",
        ],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "timeout": 600.0,
    },
    "patch_fast": {
        "model": "local-coder",  # ccba:allow-raw-model
        "fallback_model": "gemini-4-neon-xhigh",  # ccba:allow-raw-model
        "fallback_models": ["gemini-4-neon-xhigh", "claude-sonnet-5-5"],  # ccba:allow-raw-model
        "max_turns": 1,
        "tools": None,
        "disallowed_tools": list(NO_TOOLS_DISALLOW_LIST),
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": None,
        "timeout": 120.0,
        "deny": ["*"],
        "system_prompt": (
            "You are a pure JSON and markdown patch generator. "
            "You MUST start your response with YAML frontmatter enclosed in --- containing request_id, verdict: HANDOFF, and summary, "
            "followed directly by a ```json block containing the AnchorPatchPayload. "
            "DO NOT chat, DO NOT explain, DO NOT output introductory prose. "
            "Respond immediately with the required formatted blocks."
        ),
    },
    "code_review": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
            "gemini-4-hydrogen-xhigh",
            "local-coder",
            "copilot-gpt-4-1",
        ],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": CODE_REVIEW_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
    "arch_audit": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
            "gemini-4-carbon-high",
            "local-coder",
        ],  # ccba:allow-raw-model
        "max_turns": 8,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
    "audit_direct": {
        "model": "local-coder",  # ccba:allow-raw-model
        "fallback_model": "copilot-gpt-4-1",  # ccba:allow-raw-model
        "fallback_models": [
            "copilot-gpt-4-1",
            "gemini-4-neon-xhigh",
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
        ],  # ccba:allow-raw-model
        "max_turns": 3,
        "tools": None,
        "disallowed_tools": list(NO_TOOLS_DISALLOW_LIST),
        "deny": ["*"],
        "disable_web_search": True,
        "verbatim": True,
        "reasoning_effort": "high",
        "system_prompt": (
            "You are an expert software and system architecture auditor. Start your response "
            "immediately with YAML frontmatter enclosed in '---' containing request_id, verdict "
            "(APPROVE | APPROVE_WITH_CONDITIONS | REVISE_PLAN | REJECT | HANDOFF), risk_score (integer 1..5), "
            "conditions (list of {id, description, blocking}), and summary, followed by your architectural audit findings. "
            "Double-quote YAML string values containing ': ', ' #', or backslashes. "
            + _FOUR_DEFECT_CLASSES_PROMPT
            + "For any unfixed Class 1-3 defect in the supplied code/diff, you MUST set blocking: true regardless of fix length (1-3 lines included); "
            "use blocking: false only for style or optional hardening. " + NO_TOOLS_SYSTEM_NOTICE
        ),
        "timeout": 240.0,
    },
    "deep_spec_audit": {
        "model": "grok-4.7",  # ccba:allow-raw-model
        "fallback_model": "claude-opus-5-5-high",  # ccba:allow-raw-model
        "fallback_models": [
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
            "gemini-4-carbon-high",
        ],  # ccba:allow-raw-model
        "max_turns": 25,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "output_format": "json",
        "reasoning_effort": "xhigh",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 900.0,
    },
    "signoff_diff": {
        "model": "local-coder",  # ccba:allow-raw-model
        "fallback_model": "copilot-gpt-4-1",  # ccba:allow-raw-model
        "fallback_models": [
            "copilot-gpt-4-1",
            "claude-opus-5-5-high",
            "apikeyfun-claude-opus-5-5",
            "gemini-4-carbon-high",
            "gemini-4-hydrogen-xhigh",
            "grok-4.7",
        ],  # ccba:allow-raw-model
        "max_turns": 4,
        "tools": ["read_file", "grep", "list_dir"],
        "disallowed_tools": list(READ_ONLY_DISALLOW_LIST),
        "deny": ["Bash", "Write", "Edit", "WebFetch"],
        "disable_web_search": True,
        "verbatim": True,
        "fork_session": True,
        "output_format": "json",
        "reasoning_effort": "high",
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "timeout": 600.0,
    },
}

_VERDICT_ALIASES: dict[str, str] = {
    "CONDITIONAL_APPROVAL": "APPROVE_WITH_CONDITIONS",
    "CONDITIONAL_APPROVE": "APPROVE_WITH_CONDITIONS",
    "APPROVE_CONDITIONAL": "APPROVE_WITH_CONDITIONS",
    "APPROVED_WITH_CONDITIONS": "APPROVE_WITH_CONDITIONS",
    "APPROVED_WITH_RESERVATIONS": "APPROVE_WITH_RESERVATIONS",
    "APPROVED": "APPROVE",
    "APPROVED_PLAN": "APPROVE_PLAN",
    "IMPLEMENTATION_READY": "APPROVE",
    "PLAN_SUBMITTED": "APPROVE_PLAN",
    "REJECTED": "REJECT",
    "REJECTED_PLAN": "REJECT_PLAN",
    "REVISE": "REVISE_PLAN",
    "REVISE_IMPL": "REVISE_PLAN",
    "REVISE_CODE": "REVISE_PLAN",
    "NEEDS_REVISION": "REVISE_PLAN",
    "REQUEST_CHANGES": "REVISE_PLAN",
    "CHANGES_REQUESTED": "REVISE_PLAN",
    "CONDITIONAL": "APPROVE_WITH_CONDITIONS",
    "CONDITIONAL_PASS": "APPROVE_WITH_CONDITIONS",
    "ACCEPTED_WITH_REVISED_CONDITIONS": "APPROVE_WITH_CONDITIONS",
    "PASS": "GATE_PASS",
    "FAIL": "GATE_FAIL",
    "APPROVE_CODE": "FINAL_ACCEPT",
    "CONDITIONAL_GO": "APPROVE_WITH_CONDITIONS",
    "APPROVE_WITH_CORRECTIONS": "APPROVE_WITH_CONDITIONS",
}
