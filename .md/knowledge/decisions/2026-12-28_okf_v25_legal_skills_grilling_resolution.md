# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q2`) — Nâng Cấp Bộ Skills Pháp Lý & Seam Docs Lên Chuẩn OKF v2.5 Universal (`LEGAL_ADR_0046`)

- **Ngày:** `2026-12-28`
- **Trạng thái:** `[IMPLEMENTING — docs/upgrade-legal-skills-okf-v25]` *(Pre-Impl `6c3b6e5c` $\to$ `634dbe43` `APPROVE_PLAN`, Risk `2`, `0` blk)*
- **ADR-0061 Receipt (`index_sha256`):** `68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12` (tái sử dụng `legal_rag.v1`, `legal_ingest.v1`, `legal_advisor.v1`, `ooxml_processor.v1`)
- **Tài liệu & Mã nguồn đối soát:**
  - [../../../packages/ccba-legal-intel/AGENTS.md](../../../packages/ccba-legal-intel/AGENTS.md)
  - [../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py)
  - [../../../packages/ccba-legal-intel/src/ccba_legal/engine.py](../../../packages/ccba-legal-intel/src/ccba_legal/engine.py)
  - [../../../packages/ccba-legal-intel/src/ccba_legal/_bundle_assets.py](../../../packages/ccba-legal-intel/src/ccba_legal/_bundle_assets.py)
  - [../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py](../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py)
  - [../../../scripts/sync_hub_adr_matrix.py](../../../scripts/sync_hub_adr_matrix.py)
  - [../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)

## 1. Cây Quyết Định Đã Khóa (`Q1`–`Q2`)

| ID | Chủ đề Frontier | Quyết định | Lý do & Ràng buộc |
| :---: | :--- | :--- | :--- |
| **`Q1`** | Phạm vi đồng bộ tệp vệ tinh active & Ký hiệu cách ly `LEGAL_ADR_0046` | **ĐỒNG Ý** | Nâng đồng bộ `OKF v2.4` $\to$ `OKF v2.5` trên 4 skills chính, `packages/ccba-legal-intel/AGENTS.md`, `CONTEXT.md`, `docs/rules/knowledge_research_protocol.md`, và 7 tệp vệ tinh active (giữ nguyên độ dài `v2.4` $\to$ `v2.5` trên `ccba-update-spoke/SKILL.md` giữ `4293` tokens); không chạm ADR lịch sử (`0049`/`0050`), `.agents/proposals/` hay holdout `eval_*.json`. Trên Hub chỉ viết **`LEGAL_ADR_0046`** để tránh regex `sync_hub_adr_matrix.py` gán nhầm vào `HUB-ADR 0046` (*Personal Sandbox*). |
| **`Q2`** | Biên giới bản shim `resources/legal_registry.yaml` | **ĐỒNG Ý** | Giữ nguyên `.agents/skills/ccba-legal-document-tracker/resources/legal_registry.yaml` trong PR này để bảo toàn 100% cho `vvc-daemon.service` của Spoke `VvC_Notes` (chưa cài `ccba-legal-intel`) và `tests/test_legal_registry_rag.py` trên CI cô lập; ghi rõ chú thích ranh giới deprecation trong `ccba-legal-document-tracker/SKILL.md`. |

## 2. Đối Soát Thẩm Định Độc Lập Pre-Impl (`ccba-peer`, `§20.3`)

- **Pass 1 (`audit_plan`, `grok-4.7-build`, session `6c3b6e5c-2f05-442f-8524-9be12c25ebf9`):** `REVISE_PLAN` (`3` blocking, `1` advisory)
  - **`COND-CUTOVER`** $\to$ **`[ADOPT_ADAPTED]`**: Khóa đủ 3 trường Tradeoff Card (`Core Invariant`, `Invalidation Condition`, `Git Hunk Reference`), chạy Post-Impl `peer-co-review --profiles code_review arch_audit`, và khóa Spoke sync (`git pull --ff-only` Hub merged SHA $\to$ `CCBA_HUB_PATH` + `CCBA_SKIP_GIT_PULL=1` $\to$ dry-run $\to$ `--apply` vào worktree ngoài bind-mount $\to$ PR Spoke $\to$ `git pull --ff-only`).
  - **`COND-PARITY`** $\to$ **`[ADOPT_AS_IS]`**: Tách bạch rõ 3 chỉ số parity theo runtime `provenance.py` (`Gate 0 / Sub-Gate 5.5`, `Gate 9`, `Gate 11 >= 98.0%`).
  - **`COND-SSOT`** $\to$ **`[ADOPT_AS_IS]`**: Bổ sung `CONTEXT.md:37,367` và `docs/rules/knowledge_research_protocol.md:13,23` vào tập sửa active.
  - **`COND-PRESERVE`** $\to$ **`[ADOPT_AS_IS]`**: Khóa nguyên markers `test_taxonomy_integrity.py`, 8 tên CLI `test_cli_doc_parity.py`, `mi_ceiling=3500`, baseline `4293`, `LEGAL_ADR_0046`, và 5 câu query tại `test_skill_taxonomy_and_gates.py`.
- **Pass 2 (`signoff_diff --fork-session`, `copilot-gpt-4-1`, session `634dbe43-ed15-48de-8855-0d7d8215f479`):** **`APPROVE_PLAN`** (`Risk: 2`, `Blocking Conditions: 0`, advisory `COND-NON-REASONING-FALLBACK` đã ghi nhận `[ADOPT_AS_IS]`).
