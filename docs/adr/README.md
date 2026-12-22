# 🏛️ CCBA Agent Services Platform — Architectural Decision Records (ADRs)

Tài liệu này lưu trữ toàn bộ các Quyết định Kiến trúc (ADRs) định hình nền tảng **CCBA Agent Services Platform (Hub)**, bao gồm Skills Framework, AI Gateway, Monorepo Packages, Governance, và Hub-Spoke Ecosystem.

*(Tệp này được biên dịch tự động bởi `scripts/sync_hub_adr_matrix.py` — Không chỉnh sửa thủ công)*

---

## 📑 Danh Mục Quyết Định Kiến Trúc (0001 — 0067)

### ✅ Active ADRs

| Mã ADR | Tiêu đề | Trạng thái |
| :--- | :--- | :---: |
| [HUB-ADR 0001](0001-standardize-skill-steps-format.md) | Standardize Skill Steps Format for Linter Validation | ✅ ACCEPTED |
| [HUB-ADR 0002](0002-hierarchical-skill-validation.md) | Hierarchical Skill Validation Parser with Keyword Exclusion | ✅ ACCEPTED |
| [HUB-ADR 0004](0004-academic-writing-microstructure-auditing.md) | Academic Writing Microstructure Auditing and Compliance Checks | ✅ ACCEPTED |
| [HUB-ADR 0005](0005-academic-paper-formatting-and-citations.md) | Academic Paper Title Page Formatting and Citation Auditing | ✅ ACCEPTED |
| [HUB-ADR 0006](0006-skills-quality-alignment-for-academic-writing.md) | Quality and Context Optimization for Academic Writing Skill | ✅ ACCEPTED |
| [HUB-ADR 0007](0007-multimodal-youtube-learning-and-transcription.md) | Multimodal Video Ingestion and Belief Archaeology Analysis | ✅ ACCEPTED |
| [HUB-ADR 0010](0010-skills-integration-and-rag-boundaries.md) | Phân Định Ranh Giới Tích Hợp Kỹ Năng Nghiên Cứu & Mẫu Thử | ✅ ACCEPTED |
| [HUB-ADR 0017](0017-dynamic-override-notebook-ids-via-environment-variables.md) | Dynamic Override of Notebook IDs via Environment Variables | ✅ ACCEPTED |
| [HUB-ADR 0018](0018-remove-idop-scaffolder-from-hub.md) | Loại bỏ skill ccba-idop-scaffolder khỏi Central Hub | ✅ ACCEPTED |
| [HUB-ADR 0019](0019-port-matt-pocock-engineering-skills.md) | Đồng bộ Quy trình Triển khai Kỹ nghệ từ Thượng nguồn & Dọn dẹp Thành phần Lỗi thời | ✅ ACCEPTED |
| [HUB-ADR 0020](0020-port-and-adapt-high-priority-upstream-skills.md) | Quyết định Port và Địa hóa nhóm Skill Upstream Ưu tiên cao | ✅ ACCEPTED |
| [HUB-ADR 0021](0021-dual-mode-workspace-and-bigbim-retention.md) | Dual-Mode Workspace & BIGBIM Skills Retention | ✅ ACCEPTED |
| [HUB-ADR 0022](0022-restrict-fast-flag-in-xia-challenge-gate.md) | Restrict --fast from fully bypassing the Challenge Hard Gate in ccba-xia | ✅ ACCEPTED |
| [HUB-ADR 0023](0023-skill-auto-tuner-integration-via-skillopt.md) | Tích hợp CCBA Skill Auto-Tuner dựa trên phương pháp Microsoft SkillOpt | ✅ ACCEPTED |
| [HUB-ADR 0024](0024-deepen-tvpl-crawler-module-interface.md) | Tái cấu trúc Sâu (Deep Module) cho Phân hệ TVPL VIP Crawler | ✅ ACCEPTED |
| [HUB-ADR 0026](0026-isolated-test-runner-and-timeout-policy.md) | Isolated Test Execution and Timeout Policy for Agent Stability | ✅ ACCEPTED |
| [HUB-ADR 0027](0027-deepen-notebooklm-service-module.md) | Deepen NotebookLMService Module & Separate Service Layer | ✅ ACCEPTED |
| [HUB-ADR 0028](0028-deepen-detached-execution-engine.md) | Deepen DetachedExecutionEngine in `scripts/eval/process_safety.py` | ✅ ACCEPTED |
| [HUB-ADR 0029](0029-ai-gateway-client-integration-contract.md) | AI Gateway Client Integration Contract & 4 Model Archetypes Standardization | ✅ ACCEPTED |
| [HUB-ADR 0030](0030-progressive-disclosure-and-instruction-budget-optimization.md) | Progressive Disclosure and Instruction Budget Optimization for AGENTS.md | ✅ ACCEPTED |
| [HUB-ADR 0031](0031-capability-first-instructions-and-stale-path-mitigation.md) | Capability-First Instructions and Stale Path Mitigation | ✅ ACCEPTED |
| [HUB-ADR 0032](0032-monorepo-hierarchical-agents-md.md) | Monorepo Hierarchical AGENTS.md for CCBA Packages | ✅ ACCEPTED |
| [HUB-ADR 0033](0033-automation-first-quality-enforcement.md) | Automation-First Code Quality Enforcement and Instruction Pruning | ✅ ACCEPTED |
| [HUB-ADR 0034](0034-cross-agent-parity-bridge.md) | Cross-Agent Parity Bridge for AGENTS.md and CLAUDE.md | ✅ ACCEPTED |
| [HUB-ADR 0035](0035-polyglot-deep-modules-and-subagent-guardrails.md) | Polyglot Deep Modules Enforcement and Sub-Agent Review Guardrails | ✅ ACCEPTED |
| [HUB-ADR 0036](0036-brownfield-spoke-adoption-and-non-destructive-onboarding.md) | Brownfield Spoke Adoption and Non-Destructive Onboarding | ✅ ACCEPTED |
| [HUB-ADR 0037](0037-constitution-driven-traceability-matrix.md) | Constitution-Driven Traceability Matrix Pattern & Dynamic Knowledge Pointers | ✅ ACCEPTED |
| [HUB-ADR 0039](0039-autonomous-crawler-to-spoke-ingestion-protocol.md) | Giao Thức Chuyển Giao Tự Động Từ VIP Crawler (Hub) Sang Ingestion Engine (Spoke) | ✅ ACCEPTED |
| [HUB-ADR 0040](0040-skills-hierarchy-and-automated-governance.md) | Phân Tầng Kỹ Năng Kim Tự Tháp 3 Tầng & Rào Chắn Quản Trị Tự Động (Hard CI Gate) | ✅ ACCEPTED |
| [HUB-ADR 0041](0041-hub-spoke-ecosystem-taxonomy-and-archetypes.md) | Hub-Spoke Ecosystem Taxonomy, Spoke Archetypes, and Extensibility Framework | ✅ ACCEPTED |
| [HUB-ADR 0042](0042-tiered-ai-pre-submission-gate-and-tri-repo-sync.md) | Tiered Multi-Severity AI Pre-Submission Gate and Tri-Repo Server Synchronization Protocol | ✅ ACCEPTED |
| [HUB-ADR 0043](0043-idop-active-dev-resilience-and-fallback.md) | Decoupled Resilience, Schema Contract Drift Gate, and Dual-Mode Authentication for IDOP-CCBA-WAY Active Development | ✅ ACCEPTED |
| [HUB-ADR 0044](0044-spoke-hub-package-bootstrap-standard.md) | Hub-Spoke Package Bootstrap Standardization & Editable Install Protocol | ✅ ACCEPTED |
| [HUB-ADR 0045](0045-hub-proposal-ingestion-governance.md) | Hub Proposal Ingestion & Lifecycle Governance Standard (Hybrid Gate & Supervised Self-Healing) | ✅ ACCEPTED |
| [HUB-ADR 0046](0046-personal-sandbox-lifecycle-and-charter-2026-alignment.md) | Personal Sandbox Spoke Lifecycle, Registry TTL, and CCBA Charter 2026 Alignment | ✅ ACCEPTED |
| [HUB-ADR 0047](0047-catalog-manifest-compiler-and-frontmatter-ssot.md) | Catalog Manifest Compiler & Frontmatter Single Source of Truth (SSOT) | ✅ ACCEPTED |
| [HUB-ADR 0048](0048-tvpl-vip-digital-pdf-priority-and-session-engine.md) | TVPL VIP Digital PDF Priority & Persistent Chrome Profile Session Engine | ✅ ACCEPTED |
| [HUB-ADR 0049](0049-okf-v2-4-universal-agent-centric-specification-and-cloud-vault.md) | OKF v2.4 Universal Agent-Centric Specification & Multi-Asset Cloud Vault | ✅ ACCEPTED |
| [HUB-ADR 0050](0050-automated-legal-sync-and-mock-data-isolation.md) | Automated Legal Sync Pipeline & Mock Data Isolation for Spokes | ✅ ACCEPTED |
| [HUB-ADR 0051](0051-hub-spoke-sync-hardening-constitution-preservation-and-virtual-fallback.md) | Hub-Spoke Sync Hardening, Constitution Preservation & Virtual Hub Fallback | ✅ ACCEPTED |
| [HUB-ADR 0052](0052-boost-deep-reasoning-protocol-and-escalation-gate.md) | Boost Deep Reasoning Protocol, Early Escalation & Multi-Agent Hierarchy | ✅ ACCEPTED |
| [HUB-ADR 0053](0053-teamwork-multi-agent-orchestration-framework.md) | Teamwork Multi-Agent Orchestration Framework & Exclusive Seam Protocol | ✅ ACCEPTED |
| [HUB-ADR 0054](0054-antigravity-lifecycle-hooks-and-security-bridge.md) | Antigravity Lifecycle Hooks & Security Bridge — Adapter Bridge Architecture | ✅ ACCEPTED |
| [HUB-ADR 0055](0055-ccba-ai-multi-tier-failover-and-mock-provider.md) | CCBA AI Multi-Tier Failover Matrix, Antigravity CLI Bridge, Local Ollama & Offline Mock Provider | ✅ ACCEPTED |
| [HUB-ADR 0056](0056-migrate-legacy-workflows-to-skills-and-standardize-ccba-namespace.md) | Migration of Legacy Workflows to Modern Skills and Direct CCBA Namespace Standardization | ✅ ACCEPTED |
| [HUB-ADR 0057](0057-two-stage-granularity-decision-framework-and-gpi.md) | Two-Stage Granularity Decision Framework, Granularity Placement Index (GPI), and 3-Tier Skills Architecture | ✅ ACCEPTED |
| [HUB-ADR 0058](0058-live-collaboration-artifacts-workspace-mirroring-and-charter-alignment.md) | Live Collaboration Artifacts, Workspace Mirroring, and CCBA Charter 11-Seat Review Alignment | ✅ ACCEPTED |
| [HUB-ADR 0059](0059-legal-verbatim-grounding-and-mandatory-acquisition-invariant.md) | Legal Verbatim Grounding, Zero-Hallucination Invariant, and Cryptographic Provenance Stamping | ✅ ACCEPTED |
| [HUB-ADR 0060](0060-4hub-federated-spokes-architecture.md) | 4-Hubs × Federated Spokes Architecture & Distributed Ecosystem Governance | ✅ ACCEPTED |
| [HUB-ADR 0061](0061-platform-aware-kiss-v2-and-quarantine-governance.md) | Platform-Aware KISS v2.0 & Capability Quarantine Governance | ✅ ACCEPTED |
| [HUB-ADR 0062](0062-declarative-synchronization-registry-and-auto-discovery.md) | Declarative Synchronization Registry, Fail-Closed Catalog Freshness Gate, and Topological Package Discovery | ✅ ACCEPTED |
| [HUB-ADR 0063](0063-level-2-peer-delegation-protocol-and-cost-guardrails.md) | Level-2 Peer Agent Delegation Protocol and Cost Guardrails (Grok ↔ Antigravity) | ✅ ACCEPTED |
| [HUB-ADR 0064](0064-peer-exchange-telemetry-and-model-provenance.md) | Peer Exchange Model Provenance, Token Usage Telemetry, and Zero-Hang Execution Lifecycle | ✅ ACCEPTED |
| [HUB-ADR 0065](0065-peer-runtime-hardening-and-topological-fail-closed.md) | Cương Xương Vận Hành Tác Nhân Ngang Hàng, Khóa Topo Fail-Closed và Chuẩn Hóa Phán Quyết | ✅ ACCEPTED |
| [HUB-ADR 0066](0066-skills-taxonomy-and-multi-environment-distribution-matrix.md) | Skills Taxonomy, Multi-Environment Distribution Matrix, and Slash Command Governance | ✅ ACCEPTED |
| [HUB-ADR 0067](0067-one-way-door-manifest-and-backpressure-circuit-breaker.md) | One-Way Door Manifest, Cumulative Escalation, and Backpressure Circuit-Breaker | ✅ ACCEPTED |

### ⚠️ Superseded / Historical ADRs

| Mã ADR | Tiêu đề | Trạng thái |
| :--- | :--- | :---: |
| [HUB-ADR 0003](0003-object-oriented-plan-management.md) | Object-Oriented Plan Management with File-based Concurrency Lock | ⚠️ DEPRECATED |
| [HUB-ADR 0008](0008-spoke-classification-and-functional-ownership.md) | Spoke Classification and Functional Ownership Mapping in CCBA | ⚠️ SUPERSEDED |
| [HUB-ADR 0009](0009-hub-spoke-sync-and-partition-strategy.md) | Hub-Spoke Synchronization and Directory Partitioning Strategy | ⚠️ SUPERSEDED |
| [HUB-ADR 0025](0025-ai-gateway-client-configuration-standardization.md) | Standardizing AI Gateway Client Configuration and Model Aliases | ⚠️ SUPERSEDED |
| [HUB-ADR 0038](0038-unified-okf-v2-bundle-specification.md) | Chuẩn Hóa Cấu Trúc Gói Tri Thức Hợp Nhất OKF Bundle v2.0 (Unified OKF v2.0 Bundle Specification) | ⚠️ SUPERSEDED |
