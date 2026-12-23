# CCBA Agent Services Platform

> **Vai trò**: Central Hub cho tất cả AI Agent services, tools, skills và knowledge của CCBA.
> **Kiến trúc**: Hub-and-Spoke — Hub lưu trữ tập trung, mỗi project (Spoke) chỉ lưu config riêng.

## Cấu trúc Platform

```
ccba-agent-platform/                   ← Hub (Git-backed)
│
├── AGENTS.md                          ← Minimal Root Constitution (Layer 1 Anchor)
├── CLAUDE.md                          ← Claude Code Cross-Agent Parity Bridge
│
├── docs/                              ← Documentation & Reference
│   ├── adr/                           ←   Architectural Decision Records (ADRs)
│   ├── governance/                    ←   Platform Governance & Sync Architecture
│   ├── sop/                           ←   Standard Operating Procedures (SOP Runbooks)
│   └── rules/                         ←   Progressive Disclosure Rules (Guardrails, Git, Code Quality)
│
├── .agents/                           ← AI Agent configurations
│   ├── AGENTS.md                      ←   Layer 1 Constitution Mirror
│   ├── skills/                        ←   Reusable AI skills (<!-- SKILL_COUNT_START -->72<!-- SKILL_COUNT_END --> skills)
│   │   ├── ccba-legal-document-tracker/ ← Theo dõi VBPL
│   │   ├── ccba-completion-checklist/ ←   HSHT công trình
│   │   ├── ccba-seminar-builder/      ←   Chuẩn bị seminar
│   │   ├── ccba-long-form-writer/     ←   Viết tài liệu dài
│   │   ├── ccba-ai-gateway-sdk/       ←   Kết nối AI Gateway (Đa mô hình local GPU + cloud)
│   │   └── platform-loader/           ←   Bootstrap core + service routing
│   │
│   ├── workflows/                     ←   Workflows lưu trữ an toàn (.md.bak, hợp nhất vào skills)
│   └── templates/                     ←   Shared templates
│
├── .md/                               ← Central Knowledge Base (Layer 2)
│   ├── knowledge/                     ←   Tài liệu nghiên cứu, roadmap, spec kỹ thuật
│   │   └── session_learnings.md       ←     Tích lũy kinh nghiệm qua các phiên
│   ├── seminars/                      ←   Agenda, tóm tắt seminar
│   └── extracted_docs/                ←   Văn bản pháp luật trích xuất thô
│
├── packages/                          ← Internal service modules (pip installable)
│   ├── ccba-ai/                       ←   AI Gateway client, SEOAuditor & SDK
│   ├── ccba-harness/                  ←   Testing harness, Two-Stage Decision Framework & GPI Calculator (ADR 0057)
│   ├── ccba-legal-intel/              ←   Legal intelligence connectors, Spoke Vault Hydrator & Master Discovery
│   ├── ccba-maskara/                  ←   Secret detection and redaction engine
│   ├── ccba-notebooklm/               ←   Google NotebookLM wrapper & Mock client
│   ├── ccba-ooxml/                    ←   OOXML validation and parsing engine
│   ├── ccba-pdf-prep/                 ←   PDF processing (tiling, title-block, chunks)
│   └── mdconverter/                   ←   Document converter service
│
├── scripts/                           ← CLI & Lifecycle Hooks
│   ├── governance/                    ←   Documentation, Skills & Architecture Auditors (Deep Seam)
│   │   ├── protect_repo.py            ←     Deterministic Remote Repository Protection CLI Tool
│   │   └── sanitize_review_diff.py    ←     Maskara Review Diff Sanitizer & Pre-merge Audit Gate (Sprint 2)
│   ├── scaffolding/                   ←   Skill generation & AST scaffolding tools
│   ├── eval/                          ←   Process safety & evaluation gate runners
│   ├── hooks/                         ←   Git hooks & guards (privacy, naming, simplify)
│   ├── legal/                         ←   Legal ingestion, Google Drive sync & crawling utilities
│   ├── spoke/                         ←   Hub↔Spoke bootstrap, sync & migration tools (ADR 0044)
│   ├── tests/                         ←   Unit test suites
│   ├── ccba_platform_cli.py           ←   Unified Platform CLI Launcher (init, adopt, sync, protect-repo)
│   ├── doc_auditor.py                 ←   Governance Facade
│   ├── hook_runner.py                 ←   Unified Hook Runner CLI
│   ├── maskara.py                     ←   Maskara Privacy Engine CLI
│   ├── run_safe_eval_wrapper.py       ←   Safe Execution Sandbox (CI Gate wrapper)
│   ├── run_isolated_tests.py          ←   Cross-package Test Isolation Runner
│   ├── update_arch_stats.py           ←   Architecture Metrics Updater CLI
│   ├── validate_docs.py               ←   Documentation Accuracy Validator
│   ├── verify_telegram_alert.py       ←   Telegram Alert Verifier & Live Ping CLI
│   ├── peer_bridge_watcher.py         ←   Antigravity ↔ Grok Peer Bridge Watcher CLI
│   ├── peer_dispatch.py               ←   Level-2 Peer Agent Dispatcher & Budget Guardrail CLI (ADR-0063)
│   └── eval/run_boost_worktree.sh     ←   DGX-ChatOps Interactive Skill Boost Worktree Runner
│
└── pyproject.toml                     ← Root workspace config (uv)
```


## Phân loại Kỹ năng (Skills Classification)

Hệ thống kỹ năng (<!-- SKILL_COUNT_START -->72<!-- SKILL_COUNT_END --> skills) được phân làm hai loại chính dựa trên cơ chế kích hoạt và tương tác:

### 1. Kỹ năng kích hoạt bởi User (User-Invocable Skills)
Là các kỹ năng nhận lệnh trực tiếp từ người dùng thông qua Slash Commands (`/ccba-*` hoặc `/bigbim-*`):
*   **Quản lý Tài liệu & Quy trình:** `ccba-docs-manager` (qua `/ccba-docs-manager`), `ccba-handoff` (qua `/ccba-handoff`), `ccba-update-spoke` (qua `/ccba-update-spoke`).
*   **Soạn thảo & Đóng gói:** `ccba-copywriting` (qua `/ccba-copywriting`), `ccba-design` (thiết kế slides/brief), `ccba-init-spoke` (khởi tạo Spoke).
*   **Nghiệp vụ Xây dựng & Tư vấn:** `ccba-legal-document-tracker` (qua `/ccba-legal-document-tracker`), `ccba-completion-checklist` (quản lý HSHT), `ccba-seminar-builder` (qua `/ccba-seminar-builder`).
*   **Kỹ thuật Phần mềm & Kiểm thử:** `ccba-code-review` (rà soát code), `ccba-xia` (port/clone tính năng qua `/ccba-xia`).
*   **Điều phối & Thẩm định:** `ccba-ai-qc` (qua `/ccba-ai-qc`), `ccba-grilling` (hỏi xoáy để test thiết kế), `ccba-wayfinder` (vạch bản đồ giải quyết bài toán mù mờ).

### 2. Kỹ năng kích hoạt tự động bởi Model (Model-Triggered / Helper Skills)
Là các thư viện bổ trợ, middleware, hoặc các cấu hình tự động kích hoạt bởi model khi thực hiện tác vụ:
*   **Bootstrap & Kết nối:** `platform-loader` (bootstrap hệ thống), `ccba-ai-gateway-sdk` (giao tiếp AI Gateway).
*   **Quy chuẩn & Pipeline (Tier 2A References):** `ccba-ai-gateway-sdk/references/` (`llm_pipeline_patterns.md`, `api_circuit_breaker.md`), `ccba-implement/references/` (`append_only_logger_pattern.md`, `file_stability_guard_pattern.md`).
*   **Bảo mật & Kiểm định:** `ccba-maskara` (tự động quét/redact keys), `ccba-docs-validator` (linter tài liệu), `ccba-eval-gate` (kiểm định chất lượng, test cases domain BIGBIM/Legal/QC/Orchestration), `scripts/cron/run_nightly_tuner.sh` (Nightly Auto-Tuner daemon tối ưu hóa prompt qua Git worktree độc lập), `scripts/eval/run_boost_worktree.sh` (Interactive Deep Boost runner qua worktree cô lập `.worktrees/boost-...` điều phối từ `dgx-chatops` user service `systemctl --user`), `scripts/eval/check_nightly_status.py` (Dual-Mode Status Inspector kiểm toán và trực quan hóa tiến trình Auto-Tuner).
*   **Master Skills với Progressive References:** `ccba-markdown-document-processing` (xử lý tài liệu Markdown), `ccba-ai-qc` (thẩm tra thiết kế đa bộ môn).
*   **Phát hiện rủi ro (BIGBIM):** `bigbim-rase`, `bigbim-governance`, `bigbim-classification`, `bigbim-risk`, `bigbim-vbpl-digest`.
*   **Thư viện phân tích file:** `ccba-pdf`, `ccba-pptx`, `ccba-docx` (các parser/manipulator định dạng OOXML/PDF).
*   **Hỗ trợ phát triển:** `ccba-diagnosing-bugs` (chẩn đoán bug), `ccba-writing-great-skills` (quy chuẩn thiết kế skill).

## Service Modules

| Package | Mô tả | Install |
|---------|--------|---------|
| `ccba-ai` | AI Gateway client & SDK (v1.2.0) — Đa mô hình, Drop Params Embedding, Streaming Token Floor & Auto-Timeout Scaling | `pip install -e "packages/ccba-ai"` |
| `ccba-harness` | Testing harness, Two-Stage Granularity Decision Framework & GPI Calculator (ADR 0057), multi-scorer evaluation engine (SSOT Domain Archetypes `archetypes.py` with dedicated `bim_governance` and `bim_rase` subdomains, Domain Mock Simulation `simulation.py`, Orchestration Scorers, Token Budget Tracker, Real LLM Task Adapter, Auto-Tuner, DGX-ChatOps Interactive Skill Boost Action Buttons) | `pip install -e "packages/ccba-harness"` |
| `ccba-legal-intel` | Legal intelligence services, legislative consolidator, OKF v2.4 GoldStandard, Modular Standard Converter & Dual-Dispatch Orchestrator, Gate 4, Federated RAG, Multi-Pass Legal OCR Text Normalizers, Multi-Scope GoogleDriveIngestor & Decoupled drive_client | `pip install -e "packages/ccba-legal-intel"` |
| `ccba-maskara` | Secret detection, redaction and commit privacy engine | `pip install -e "packages/ccba-maskara"` |
| `ccba-notebooklm` | Google NotebookLM API wrapper & mock client | `pip install -e "packages/ccba-notebooklm"` |
| `ccba-ooxml` | OOXML document structure integrity & offline schema validator | `pip install -e "packages/ccba-ooxml"` |
| `ccba-pdf-prep` | PDF Preprocessing pipeline (tiling, title-block, chunks) | `pip install -e "packages/ccba-pdf-prep"` |
| `ccba-qc-core` | Core engine thẩm tra chất lượng thiết kế đa bộ môn (QC Audit Pipeline, Quad-View Vision, Semantic Map-Reduce) và Deep Seam `PcccJurisdictionRouter` phân định thẩm quyền thẩm định PCCC tất định (ADR-0035, ADR-0059) | `pip install -e "packages/ccba-qc-core"` |
| `mdconverter` | Document-to-Markdown converter service | `pip install -e "packages/mdconverter"` |

## Cách sử dụng

### Khi mở bất kỳ project nào

1. Agent tự động đọc `user_global` rules → biết Hub location
2. Agent truy cập Hub để lấy skills, rules, knowledge
3. Agent đọc `.md/workspace_context.yaml` của project (nếu có) để lấy local overrides
4. Xử lý công việc bằng skills từ Hub
5. Lưu output cuối cùng về project folder

### Khi cần skill mới

1. Tạo folder trong `.agents/skills/{tên-skill}/`
2. Viết `SKILL.md` theo format chuẩn (YAML frontmatter + instructions)
3. Thêm data/, templates/ nếu cần
4. Đăng ký trong `catalog.yaml`

### Khi thêm service module mới

1. Tạo folder trong `packages/{tên-service}/`
2. Thêm `pyproject.toml` với dependencies riêng
3. Tạo `src/{package_name}/` + `tests/`
4. Install: `pip install -e packages/{tên-service}`

### Khi mở project mới (Spoke)

1. Tạo `.md/workspace_context.yaml` với Hub reference
2. Ghi lại local settings đặc thù (output format, focus area)
3. Done — Agent sẽ kết hợp Hub skills + local context

## Principles

1. **Hub chứa tools** — Skills, workflows, knowledge, rules, packages
2. **Spoke chứa context** — Chỉ local config đặc thù
3. **Output về đích** — Kết quả cuối cùng lưu tại project folder
4. **Git-backed** — Mọi thay đổi tracked, có thể rollback
5. **Modular services** — Mỗi package là 1 service độc lập, pip-installable
6. **Rules enforce identity** — Đảm bảo output mang bản sắc CCBA

## Repository

- **GitHub**: [vvChu/ccba-agent-platform](https://github.com/vvChu/ccba-agent-platform)
- **Local**: `D:\GitHubProjects\ccba-agent-platform`
