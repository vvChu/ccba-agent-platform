# CCBA Scripts Infrastructure & Domain Architecture

Tài liệu hướng dẫn cấu trúc thư mục `scripts/` thuộc CCBA Agent Platform.
**SSOT cho console scripts:** `[project.scripts]` trong [pyproject.toml](../pyproject.toml) (được kiểm chứng tự động bởi `tests/governance/test_live_docs_integrity.py`).

---

## Kiến Trúc Phân Tầng

```text
scripts/
├── [Standalone Entrypoints & Compatibility Facades]
│   ├── ccba_platform_cli.py          — Thin facade cho `ccba-platform` (triển khai ở platform_cli/)
│   ├── adopt_spoke.py                — Thin CLI delegate: Brownfield spoke adoption
│   ├── init_spoke.py                 — Thin CLI delegate: Greenfield spoke initialization
│   ├── sync_spoke.py                 — Thin CLI delegate: Hub→Spoke synchronization
│   ├── session_cleanup.py            — Workspace & session cleanup CLI
│   ├── promote_sandbox.py            — Sandbox promotion CLI
│   ├── peer_dispatch.py              — Level-2 peer dispatch CLI wrapper
│   ├── peer_bridge_watcher.py        — Peer exchange watcher CLI wrapper
│   ├── doc_auditor.py                — Deep Module: Governance & document validation engine
│   ├── maskara.py                    — Deep Module: Secret detection & redaction engine
│   ├── legal_sync.py                 — Thin adapter re-exporting ccba_legal.sync
│   ├── safe_pytest.py                — Scoped pytest execution wrapper
│   ├── safe_runner.py                — Detached background process runner
│   ├── sync_hub_adr_matrix.py        — ADR index & traceability matrix compiler
│   ├── update_arch_stats.py          — Thin facade delegating to scaffolding/arch_stats.py
│   ├── validate_cross_references.py  — Constitution cross-reference validator
│   ├── validate_docs.py              — Thin adapter wrapping DocumentAuditor
│   └── validate_skills.py            — Thin adapter wrapping skill validation gates
│
├── [Domain Implementation Subfolders]
│   ├── platform_cli/                 — Modular subcommands cho `ccba-platform`
│   ├── governance/                   — Catalog/docs compilers, static contract & hygiene auditors
│   ├── scaffolding/                  — Architecture stats updater & repomix packager
│   ├── spoke/                        — Spoke bootstrap, sync, adoption & knowledge compilation
│   ├── eval/                         — Harness CI gates, sandbox wrapper, isolated tests
│   ├── hooks/                        — Git hooks, antigravity bridge & fast SLA speed guard
│   ├── legal/                        — Legal intelligence & NotebookLM sync engines
│   ├── security/                     — Maskara rules, security stats, credential scanners
│   ├── validation/                   — PR comment auditing & release cleanliness gates
│   ├── cron/                         — Nightly Auto-Tuner daemon scripts
│   ├── deploy/                       — Deployment helpers
│   ├── migration/                    — One-off migration utilities
│   ├── shell/                        — Shell productivity aliases
│   └── tests/                        — Unit test suites cho Hub tooling
```

### Console Scripts (`pyproject.toml` `[project.scripts]`)

| Command | Target |
| :--- | :--- |
| `ccba-platform` | `scripts.ccba_platform_cli:main` |
| `ccba-decrypt-registry` | `scripts.spoke.decrypt_spoke_registry:decrypt_registry` |
| `ccba-gen-keys` | `scripts.spoke.generate_registry_keys:generate_keys` |
| `ccba-find-skills` | `scripts.spoke.find_skills:main` |
| `ccba-seo-audit` | `scripts.validation.seo_audit:main` |
| `ccba-eval` | `scripts.eval.run_harness_evals:main` |
| `ccba-test` | `scripts.eval.run_isolated_tests:main` |
| `ccba-compile-knowledge` | `scripts.spoke.compile_knowledge:main` |
| `ccba-legal-sync` | `scripts.legal.legal_sync:main` |
| `ccba-audit-pr` | `scripts.validation.audit_pr_comments:main` |
| `ccba-lint-imports` | `scripts.governance.check_dependency_contracts:main` |
| `ccba-spoke` | `scripts.spoke.spoke_cli:main` |

---

## Nguyên Tắc Vận Hành

1. **No Root Stubs**: Không tạo forwarding stub mới ở root `scripts/`; đăng ký console script trực tiếp trong `pyproject.toml`.
2. **KISS & Locality**: Logic triển khai nằm trong domain subfolder tương ứng; root chỉ giữ facades tương thích ngược và standalone entrypoints cần thiết.
3. **Process Safety**: Script chạy tiến trình nền bắt buộc dùng tiện ích từ `scripts.eval.process_safety`.
