---
name: ccba-to-spec
description: Turn the current conversation into a spec and publish it to the project
  issue tracker — no interview, just synthesis of what you've already discussed.
disable-model-invocation: true
bundle: _core
scope: universal
posture: seam-exempt
tier: kernel
user-invocable: true
command: /ccba-to-spec
metadata:
  version: "1.0.2"
  author: "CCBA Hub"
gpi:
  s: 4.0
  k: 2.0
  a: 1.0
  p: 1.0
triggers:
- ccba-to-spec
- spec
- soạn spec
- tạo spec
- đặc tả kỹ thuật
- ccba-to-tickets
- to-tickets
- ccba-to-questionnaire
- to-questionnaire
---

This skill synthesizes the current conversation context and codebase understanding into a spec (PRD) and publishes it to the project issue tracker. Do NOT interview the user — synthesize what you already know.

The issue tracker and triage label vocabulary should have been provided to you — run `/ccba-setup-skills` if not.

---

## Process

1. Explore the repo to understand the current state of the codebase. Use the project's domain glossary vocabulary and respect any ADRs in the area you're touching.
   - **Completion Criterion:** Domain vocabulary and applicable ADRs identified from codebase files.

2. **Reuse-First Seam Discovery (`ADR-0061`):** Run `ccba-platform find-seam --in <t> --out <t> --json` before sketching new seams. Paste `index_sha256` into the spec. Prefer existing high-level seams; if introducing a temporary bypass, require `# ccba:quarantine` with a linked issue and time-box. Confirm the chosen seams with the user.
   - **Completion Criterion:** `find-seam` receipt (`index_sha256`) recorded and seams confirmed.

3. **Door Classification & Post-Impl Gate (`ADR-0067`):** Classify the planned change as `TWO_WAY_DOOR`, `PAVED_ROAD`, or `ONE_WAY_DOOR` (`Blast Radius`). When touching `ONE_WAY_DOOR` or `pre-live`, declare the required `TradeoffCard` criteria and Post-Impl verification gate: `ccba-harness door-triage --require-post-impl-review` plus fresh Post-Impl `ccba-peer` (`code_review` / `arch_audit`, `blocking == 0`). Remember **`Plan != Post-Impl`**.
   - **Completion Criterion:** Door tier, `TradeoffCard` criteria (if applicable), and Post-Impl gate documented in spec.

4. Read [`references/spec_template.md`](references/spec_template.md), fill the template, and publish it to the project issue tracker with the `ready-for-agent` triage label. If no tracker is configured or using Local Markdown tracker, write to `.md/knowledge/specs/spec-{feature_slug}.md` (safe ASCII kebab-case).
   - **Completion Criterion:** Spec published to tracker or `.md/knowledge/specs/spec-{feature_slug}.md`.

---

## Atomic Micro-Task Slicing Invariant (Sprint 1 Rule)

Every spec decomposed into tickets MUST satisfy:

1. **Strict Blast Radius Budget:** Target diff **$\le 150-200$ lines of code** per ticket (excluding tests and markdown). Slice larger User Stories into sequential tracer-bullet tickets.
2. **Single Seam Anchor:** Touch at most **1 Public Deep Seam** registered in `catalog.yaml`.
3. **Deterministic Acceptance Command:** Declare an exact verification command exiting `0` (e.g. `pytest packages/<pkg>/tests/test_<feature>.py -v` or `python -m ccba_harness verify-patch --preset code`).
4. **Context Hygiene:** Execute each ticket in a fresh Agent session (`/ccba-implement` or `/ccba-tdd`).

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| [`references/spec_template.md`](references/spec_template.md) | Khuôn mẫu đặc tả kỹ thuật đầy đủ (`ADR-0061` Seam Receipt, `ADR-0067` Door Classification, Statechart pointer) |
| [`references/spec_decomposition.md`](references/spec_decomposition.md) | Kỹ thuật phân rã tài liệu đặc tả thành danh mục nhiệm vụ (tickets) chi tiết |
| [`references/interactive_questionnaire.md`](references/interactive_questionnaire.md) | Kỹ thuật xây dựng bảng khảo sát thu thập yêu cầu từ người dùng |
