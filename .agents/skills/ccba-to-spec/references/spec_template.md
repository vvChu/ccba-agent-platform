# Khuôn Mẫu Đặc Tả Kỹ Thuật (`ccba-to-spec` — L3)

Tài liệu tham chiếu Level 3 cho [SKILL.md](../SKILL.md). Điền đầy đủ các mục bên dưới khi xuất spec lên issue tracker hoặc `.md/knowledge/specs/spec-{feature_slug}.md`.

```markdown
## Problem Statement

The problem that the user is facing, from the user's perspective.

## Solution

The solution to the problem, from the user's perspective.

## ADR-0061 Seam Receipt & ADR-0067 Door Classification

- **Reuse-First Receipt (`ADR-0061`):** `ccba-platform find-seam --in <t> --out <t> --json` -> `MATCH | NO_MATCH` | `index_sha256`: `<hash>`
- **Quarantine Plan (if any):** `# ccba:quarantine` requires linked issue + time-box expiry.
- **Door Classification (`ADR-0067`):** `TWO_WAY_DOOR | PAVED_ROAD | ONE_WAY_DOOR` | **Blast Radius:** `<Localized | Package-wide | Monorepo-wide | Spoke-affecting>`
- **Post-Impl Verification Gate (`Plan != Post-Impl`):** For `ONE_WAY_DOOR` / `pre-live`, require `ccba-harness door-triage --require-post-impl-review` + fresh Post-Impl `ccba-peer` (`code_review` / `arch_audit`, `blocking == 0`) + `TradeoffCard` (`<= 30` lines).

## User Stories

A numbered list covering all aspects of the feature:

1. As an <actor>, I want a <feature>, so that <benefit>

## Implementation Decisions

- Modules and public interfaces that will be built/modified
- Technical clarifications, architectural decisions, schema/API contracts
- Do NOT include specific file paths or code snippets unless trimmed from a prototype (state machine, reducer, schema, type shape).
- **Experiment-Settled vs. Product Choices (`sharpen` v0.15.42):** Settle open technical questions empirically via quick benchmark/prototype; reserve open questions strictly for product/preference choices.
- **Stateful & Concurrent Behavior Statechart Pointer (`statechart` v0.15.42):** For state transitions, retry/fallback loops, background workers, or race-sensitive flows, read [statechart_verification_guide.md](../../ccba-mermaid-diagram/references/statechart_verification_guide.md) and include a verified `stateDiagram-v2` (with `breaks`, `mayBreak`, `bugPath`, `repeats` classes).

## Testing Decisions

- What makes a good test (external behavior only, not implementation details)
- Which modules/seams will be tested and prior art in the codebase

## Out of Scope

Things intentionally excluded from this spec.

## Further Notes

Any additional notes or constraints.
```
