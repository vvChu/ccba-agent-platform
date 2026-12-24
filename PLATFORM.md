# CCBA Agent Services Platform

> **Vai trò:** Central Hub cho toàn bộ AI Agent services, skills, packages, rules và kiến trúc Hub-and-Spoke của CCBA.
> **Tài liệu tra cứu chi tiết (SSOT):** Không sao chép danh sách skill/script lẻ tại đây — xem các nguồn sự thật chuẩn hóa ở bảng bên dưới.

## Bản Đồ Kiến Trúc Tổng Thể

```text
ccba-agent-platform/                   ← Hub (Git-backed)
├── AGENTS.md                          ← Minimal Root Constitution (Layer 1 Anchor)
├── CLAUDE.md                          ← Claude Code Cross-Agent Parity Bridge
├── seam-contracts.yaml                ← Capability Contract Cards (ADR-0061)
├── pyproject.toml                     ← Workspace config & console scripts SSOT
├── docs/
│   ├── index.html                     ← Static Web Portal (The Map, Spine & Deep Seams)
│   ├── adr/                           ← Architectural Decision Records (ADRs)
│   ├── governance/                    ← Hub-Spoke Governance & Proposal Guides
│   ├── playbooks/                     ← Operational Playbooks (Server Spark)
│   ├── references/                    ← Integration References (AI Gateway SDK)
│   ├── research/                      ← Historical Audit Reports (2026-07)
│   ├── rules/                         ← Progressive Disclosure Rules (Layer 2)
│   ├── skills/                        ← Compiled Skill Docs, INDEX.md, FAQ.md & portals.yaml
│   └── sop/                           ← Standard Operating Procedures (Runbooks)
├── .agents/
│   ├── AGENTS.md                      ← Layer 1 Constitution Mirror
│   ├── skills/                        ← <!-- SKILL_COUNT_START -->72<!-- SKILL_COUNT_END --> active skills (ADR-0056/0057/0066)
│   └── templates/                     ← Shared templates
├── .md/
│   ├── knowledge/                     ← Decision logs, session learnings & LLM Wiki
│   └── peer_exchange/                 ← Bidirectional Peer Protocol (PEER_HANDSHAKE.md)
├── packages/                          ← <!-- PACKAGE_COUNT_START -->10<!-- PACKAGE_COUNT_END --> pip-installable Deep Modules
│   ├── ccba-ai/                       ← AI Gateway client & Multi-Tier Failover SDK
│   ├── ccba-diagram/                  ← Deterministic Excalidraw layout engines
│   ├── ccba-harness/                  ← Evaluation, governance & peer delegation harness
│   ├── ccba-legal-intel/              ← Legal intelligence, OKF v2.4 & RAG MCP server
│   ├── ccba-maskara/                  ← Secret detection & Vietnamese PII redaction
│   ├── ccba-notebooklm/               ← Google NotebookLM client & mock service
│   ├── ccba-ooxml/                    ← DOCX/PPTX/XLSX processing & offline validation
│   ├── ccba-pdf-prep/                 ← PDF preprocessing & PyMuPDF reader seams
│   ├── ccba-qc-core/                  ← Multi-disciplinary QC audit engine
│   └── mdconverter/                   ← Document-to-Markdown converter CLI/service
└── scripts/                           ← CLI tooling & governance engines (xem scripts/README.md)
    ├── platform_cli/                  ← Modular `ccba-platform` subcommands
    ├── governance/                    ← Catalog, skill docs & static invariant auditors
    ├── scaffolding/                   ← Arch stats updater & repo packaging helpers
    ├── spoke/                         ← Hub↔Spoke sync, bootstrap & adoption engines
    ├── eval/                          ← Harness evals & isolated test runners
    ├── hooks/                         ← Git hooks & fast SLA speed guard
    ├── legal/                         ← Legal sync utilities
    ├── security/                      ← Maskara rules & credential scanners
    ├── validation/                    ← PR comment & release cleanliness gates
    ├── cron/, deploy/, migration/, shell/
    └── tests/                         ← Hub tooling unit test suites
```

## Nguồn Sự Thật Duy Nhất (SSOT Pointers)

| Miền Tri Thức | Nguồn Chuẩn (SSOT) | Cách Tra Cứu / Kiểm Định |
| :--- | :--- | :--- |
| **Danh mục <!-- SKILL_COUNT_START -->72<!-- SKILL_COUNT_END --> Skills & Slash Commands** | [docs/skills/INDEX.md](docs/skills/INDEX.md) · [docs/index.html](docs/index.html) | `python scripts/governance/compile_skills_docs.py --check` |
| **Hợp đồng Deep Seams (ADR-0061)** | [seam-contracts.yaml](seam-contracts.yaml) · `packages/*/AGENTS.md` | `ccba-platform find-seam --in <t> --out <t> --json` |
| **Chi tiết từng Package** | `packages/*/README.md` · `packages/*/AGENTS.md` | `pytest packages/<pkg>/tests` |
| **Console Scripts & CLI Entrypoints** | [pyproject.toml](pyproject.toml) · [scripts/README.md](scripts/README.md) | `ccba-platform --help` |
| **Quy tắc & Guardrails (Layer 1–2)** | [AGENTS.md](AGENTS.md) · [docs/rules/](docs/rules/) | `pytest -m fast tests/governance/test_rule_invariants.py` |
| **Quyết định Kiến trúc (ADRs)** | [docs/adr/README.md](docs/adr/README.md) | Tự sinh qua `scripts/sync_hub_adr_matrix.py` |
| **Điều phối Ngang hàng (ADR-0063..0067)** | [.md/peer_exchange/PEER_HANDSHAKE.md](.md/peer_exchange/PEER_HANDSHAKE.md) | `ccba-harness peer-dispatch --dry-run` |

## Nguyên Tắc Kiến Trúc

1. **Hub chứa tools** — Skills, packages, rules, governance & templates dùng chung.
2. **Spoke chứa context** — Chỉ cấu hình cục bộ (`.md/workspace_context.yaml`), trỏ Hub qua `CCBA_HUB_PATH`.
3. **SSOT-first (chống drift)** — Không sao chép tay danh sách skills, exports hay console scripts sang nhiều tài liệu.
4. **Output về đích** — Kết quả dự án luôn lưu về thư mục Spoke tương ứng.
5. **Modular Deep Seams** — Mỗi package trong `packages/` cung cấp giao diện Core Kernel phẳng và Domain Facades độc lập.

## Repository

- **GitHub**: [vvChu/ccba-agent-platform](https://github.com/vvChu/ccba-agent-platform)
- **Local Path**: Thiết lập qua biến môi trường `CCBA_HUB_PATH` (không ghi cứng đường dẫn máy cá nhân).
