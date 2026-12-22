# CCBA Agent Services Platform — Layer 1 Constitution

## Core Invariants

- **Hub vs Spoke**: `git remote get-url origin`: `ccba-agent-platform` = Hub, else Spoke (upstream loop).
- **Reuse-First Gate & Platform-Aware KISS v2.0 (ADR-0061)**: Run `ccba-platform find-seam --in <t> --out <t> --json` first; reuse Seams, paste `index_sha256` in plans, time-box `# ccba:quarantine` + issue.
- **Session Learnings Bootstrap**: Read `.md/knowledge/session_learnings.md` on Planning/SDLC start.
- **Automation-First Quality & Deterministic Hard Completion Lock (ADR-0058)**: Pass `python -m ccba_harness verify-patch` (exit 0) before done.
- **Post-Impl & Merge Verification Gate (ADR-0058 / ADR-0067)**: Impl/merge plans need `verify-patch`; `ONE_WAY_DOOR`/`pre-live` need `ccba-harness door-triage --require-post-impl-review` + fresh Post-Impl `code_review`/`arch_audit` (`blocking == 0`). Plan != Post-Impl.
- **Virtual Hub Fallback**: Spokes read missing skills from `[hub_path]/.agents/skills/<skill>/SKILL.md`.
- **Constitution Preservation**: `sync_spoke.py` uses Non-Destructive Section Merge, keeping custom Spoke sections.
- **Skills Governance & Two-Stage Decision Framework**: `ccba-*`/`bigbim-*` follow ADR-0057 (Gate 0/1, `GPI >= 12.0` Tier 2B) and pass `python scripts/validate_skills.py --file <path> --enforce-gpi`.
- **Legal Verbatim Grounding & Mandatory Acquisition Invariant (ADR-0059)**: Verbatim official gazette + SHA-256; zero mock clauses; acquire via `TVPLCrawler` or user.
- **Multi-Client Peer Claim Locking Invariant**: Skip active `in-progress`/Claim Notice (<24h issue, <4h PR); claim first; push `--force-with-lease`.
- **Single-User Multi-Device & Machine-State Decoupling**: Never commit absolute Hub paths; use `CCBA_HUB_PATH`.
- **Remote Mutation Idempotency & State Inspection Gate**: After `gh`/`git push`/sync interruption, inspect remote state before retry.
- **Parameter Externalization & Dynamic Scale Invariant**: Route LLMs via `ccba_ai.routing.choose_model()` / `ModelArchetype`; no hardcoded models, IPs, or paths.

## Progressive Disclosure

- **Rules**: [`runtime`](../docs/rules/execution_runtime_guardrails.md), [`coordination`](../docs/rules/execution_coordination_guardrails.md), [`git`](../docs/rules/git_conventions.md), [`quality`](../docs/rules/code_quality_standards.md), [`verify`](../docs/rules/code_quality_verification.md), [`research`](../docs/rules/knowledge_research_protocol.md), [`bugbot`](../.github/bugbot-rules.md)
- **Peer (ADR-0063..0067)**: `.md/peer_exchange/PEER_HANDSHAKE.md` — MCP `ccba-peer`, fallback `ccba-harness peer-dispatch` (§20).
- **Refs**: [`CONTEXT.md`](../CONTEXT.md), [`docs/adr/`](../docs/adr/), `packages/*/AGENTS.md`
