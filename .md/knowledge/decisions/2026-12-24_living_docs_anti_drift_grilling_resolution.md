# Biên Bản Quyết Định `/ccba-grilling`: Chuẩn Hóa Living Docs & Kiến Trúc Chống Lạc Hậu 3 Tầng

> **Ngày:** `2026-12-24`  
> **Trạng thái:** **`COMPLETED`** (`PR #1153` @ `6eed2504`, `PR #1154` @ `f36ee08f`)  
> **Conversation:** `c6033576-95ab-41a2-bfba-c90f1b11e414`  
> **Phạm vi:** PR-A (`#1153`, Living Docs Sync & Root Snapshot Cleanup) + PR-B (`#1154`, `ONE_WAY_DOOR` — `CONTEXT.md`, `docs/rules/code_quality_verification.md`, `arch_stats.py`, `test_live_docs_integrity.py`)  
> **ADR liên quan:** [ADR-0050](../../../docs/adr/0050-automated-legal-sync-and-mock-data-isolation.md), [ADR-0056](../../../docs/adr/0056-migrate-legacy-workflows-to-skills-and-standardize-ccba-namespace.md), [ADR-0058](../../../docs/adr/0058-live-collaboration-artifacts-workspace-mirroring-and-charter-alignment.md), [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md), [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)  
> **Peer Review:** Pre-Impl Pass 1 `432e8874` (`APPROVE_WITH_CONDITIONS`, `4` blk / `2` adv) → Pass 2 `9bc7d5f0` (**`APPROVE_PLAN`**, Risk `1`, `0` blk); Post-Impl `code_review` `325b0d70` (**`FINAL_ACCEPT`**, Risk `1`, `0` blk, `copilot-gpt-4-1 [FALLBACK]`)

---

## 1. Quyết Định Đã Chốt (`Q1`–`Q6`)

| ID | Quyết định | Lý do / Bằng chứng |
| :--- | :--- | :--- |
| **Q1** | Chia **2 PR tách biệt A + B**; giữ nguyên `docs/adr/*`, `docs/skills/*` (tự sinh), `docs/research/*`, `SECURITY.md`, và `program.md` | `docs/skills/` (74 file) tự sinh qua `compile_skills_docs.py`; `program.md` đang được `ccba_harness/evals/_tuner_models.py` & `runner.py:598` đọc; `docs/adr/` & `docs/research/` là hồ sơ lịch sử. |
| **Q2** | `git rm audit_report.md walkthrough.md PROJECT.md` khỏi root | 3 snapshot/spec cũ đã đóng, không có mã nguồn/test đọc bản root; nội dung vẫn còn trong Git history (nhất quán Wave 1). |
| **Q3** | Giữ `PLATFORM.md` kèm marker `SKILL_COUNT` / `PACKAGE_COUNT`, tinh gọn thành bản đồ kiến trúc cấp cao + trỏ SSOT | `ci.yml:140` (`pymarkdown scan`), `update_arch_stats.py`, `drift_auditor.py:73` theo dõi `PLATFORM.md`. |
| **Q4** | Chuẩn hóa `packages/*/README.md` theo khuôn 15–35 dòng (tạo mới cho `ccba-harness`, `ccba-legal-intel`, `ccba-notebooklm`; cập nhật `ccba-pdf-prep`, `ccba-ooxml`, `ccba-maskara`; dọn path cứng ở `ccba-ai`), trỏ sang `AGENTS.md` | Cả 10 package đã có `AGENTS.md` chính xác; tránh sao chép lặp danh sách export. |
| **Q5** | Áp dụng cơ chế chống lạc hậu 3 tầng tối giản: (1) bỏ dữ liệu biến động khỏi văn bản tay, (2) thêm `SEAM_CARD_COUNT` vào `scripts/scaffolding/arch_stats.py`, (3) thêm `tests/governance/test_live_docs_integrity.py` (`@pytest.mark.fast`) | Đóng khoảng trống kiểm định đối với `PLATFORM.md`, `CONTRIBUTING.md`, `scripts/README.md`, `packages/*/README.md`, `docs/sop/*`, `docs/governance/*`, `docs/references/*`, `docs/playbooks/*`. |
| **Q6** | Ghi chi tiết PR `#1149` (`_peer_prompt_context.py`, `CCBA_PEER_AUTO_CONTEXT=0`) tại `.md/peer_exchange/PEER_HANDSHAKE.md` và `.md/peer_exchange/README.md`; giữ nguyên `docs/rules/execution_coordination_guardrails.md` | `execution_coordination_guardrails.md` nặng `23,620 B` / trần `24,576 B` (`956 B` headroom) và đã link `PEER_HANDSHAKE.md` ở L152. |

---

## 2. Đính Chính Pháp Lý & Kiểm Chứng §20.3

- **Đính chính Nghị định `105/2025/NĐ-CP`:** Vẫn đang hiệu lực (hướng dẫn Luật PCCC & CNCH `55/2024/QH15`, khớp `docs/adr/0050` và `docs/rules/execution_coordination_guardrails.md:19`).
- **Triage Pass 1 (`432e8874`) → Pass 2 (`9bc7d5f0`):**
  - `c1` `[ADOPT_ADAPTED]`: Gắn nhãn tường minh `[NEW]` / `[MODIFY]` / `[DELETE]` cho mọi tệp PR-A & PR-B.
  - `c2` `[ADOPT_ADAPTED]`: Xác nhận `scripts/scaffolding/arch_stats.py:33-59` là Hub-only; mở rộng `SEAM_CARD_COUNT` fail-closed `ValueError` khi file `seam-contracts.yaml` tồn tại mà sai schema.
  - `c3` `[ADOPT_AS_IS]`: Phát hiện bypass thực tế tại `packages/ccba-harness/src/ccba_harness/_skill_content_checks.py:217-225` (`audit_slash_commands_in_file()` bỏ qua code fences nên lọt `/workflow_pccc_cdt_tuthamdinh`, `/ccba-to-questionnaire` và `D:\GitHubProjects\...` trong khối mã). PR-B bổ sung quét toàn văn cả code fences và unit tests chống bypass.
  - `c4` `[ADOPT_AS_IS]`: PR-A chạy và ghi nhận đầy đủ log xanh `pymarkdown`, `compile_skills_docs.py --check`, `validate_skills.py --check`, `validate_docs.py`, `wiki_health_linter.py` và unit tests liên quan.
  - `c5` `[ADOPT_AS_IS]` & `COND-NON-REASONING-FALLBACK` `[ADOPT_ADAPTED]`: Đã đối chiếu thủ công `file:line` và khóa kiểm tra tự động ở PR-B.

---

## 3. Kết Quả Triển Khai & Bài Học Hậu Kiểm

| PR | Commit (`origin/main`) | Cổng CI / Review | Ghi chú thực chứng |
| :--- | :--- | :--- | :--- |
| **PR-A `#1153`** | `6eed2504` (`+380 / -975`, `25` files) | `8/8` CI `SUCCESS` (gồm `Lint Markdown` / `pymarkdown`) | `door-triage` phân loại đường dẫn `docs/governance/*` & `packages/ccba-maskara/README.md` thành `ONE_WAY_DOOR` (`AUTHZ_SECURITY`, `HUB_CONSTITUTION`) → đã bổ sung Tradeoff Card (`PLATFORM.md#L1-L28`) qua `gh api PATCH` và re-verify xanh. |
| **PR-B `#1154`** | `f36ee08f` (kèm fix `1a6d314e`, `6` files) | `8/8` CI `SUCCESS`, `verify-patch --preset ci` `8/8`, Post-Impl `325b0d70` **`FINAL_ACCEPT`** (`Risk 1`, `0` blk) | (1) `test_live_docs_integrity.py` bắt ngay 1 link gãy thật ở `.md/peer_exchange/PEER_HANDSHAKE.md:62` (`../docs/...` → `../../docs/...`) ngay lần chạy đầu; (2) CI **Python 3.10** bắt lỗi thiếu `tomllib` → sửa theo đúng chuẩn repo (`try: import tomllib except ModuleNotFoundError: import tomli as tomllib`) tại `1a6d314e`; (3) `update_arch_stats.py` idempotent 2 lượt (`SEAM_CARD_COUNT: 20`). |
