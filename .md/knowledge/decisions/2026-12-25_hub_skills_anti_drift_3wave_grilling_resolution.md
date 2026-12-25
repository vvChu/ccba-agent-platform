# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) — Kế Hoạch Refactor Chống Drift 3 Sóng Trên `14` Hub Skills (`map.md` `v1.1`)

- **Ngày:** `2026-12-25`
- **Trạng thái:** `[COMPLETED — PR #1174 @ 60caac0d, PR #1175 @ 228fca30, PR #1176 @ 0a20b64a, PR #1184 @ 0bc8c528]` *(Pre-Impl `7dd2ac83` `0` blk + Post-Impl `0a3426ee` `0` blk; `verify-patch --preset ci` `8/8` PASS; `Base-Ancestor` PASS)*
- **Neo `HEAD`:** `7e352976` | **ADR-0061 Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af` (`NO_MATCH`, tái sử dụng `SkillValidator` + `check_skill_token_budget`)
- **Bản đồ Wayfinder:** [../../wayfinder/hub-skills-anti-drift-refactor/map.md](../../wayfinder/hub-skills-anti-drift-refactor/map.md)
- **Tài liệu & Mã nguồn đối soát trực tiếp:**
  - [../session_learnings.md](../session_learnings.md) (`RULE-1.7`, `RULE-1.18`, `RULE-1.20`, `RULE-1.23`, `RULE-1.27`, `RULE-1.28`, `RULE-2.4`, `RULE-3.1`, `RULE-3.5`, `RULE-4.20`, `RULE-4.21`)
  - [../research_and_studies/research-ccba-ask-fitness-and-adaptability.md](../research_and_studies/research-ccba-ask-fitness-and-adaptability.md)
  - [../../../docs/adr/0059-legal-verbatim-grounding-and-mandatory-acquisition-invariant.md](../../../docs/adr/0059-legal-verbatim-grounding-and-mandatory-acquisition-invariant.md)
  - [../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md)
  - [../../../docs/adr/0066-skills-taxonomy-and-multi-environment-distribution-matrix.md](../../../docs/adr/0066-skills-taxonomy-and-multi-environment-distribution-matrix.md)
  - [../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)
  - [../../../packages/ccba-harness/src/ccba_harness/door_policy.py](../../../packages/ccba-harness/src/ccba_harness/door_policy.py)
  - [../../../packages/ccba-harness/src/ccba_harness/economy.py](../../../packages/ccba-harness/src/ccba_harness/economy.py)
  - [../../../scripts/skill_token_budget_baseline.json](../../../scripts/skill_token_budget_baseline.json)
  - [../../../tests/governance/test_taxonomy_integrity.py](../../../tests/governance/test_taxonomy_integrity.py)

---

## 1. Dữ Kiện Thực Nghiệm Đã Xác Minh (Code-First & Verbatim Gazette Facts)

1. **Phát hiện `15+` lỗi trích dẫn sai số Điều & sai Phụ lục (`ADR-0059`) trong `ccba-completion-checklist/resources/checklist_master.yaml`:**
   - Đối chiếu trực tiếp toàn văn verbatim `nghi_dinh_207_2026_nd_cp.md` (`1,984` dòng) và `nghi_dinh_217_2026_nd_cp.md` tại kho pháp điển `../ccba-legal-knowledge/legal_docs/01_vbpl/` chứng minh bản sửa trước đây chỉ thay tên văn bản `NĐ 06` $\to$ `NĐ 207/2026` mà giữ nguyên số Điều cũ của `NĐ 06/2021`:
     - Danh mục HSHT ở `NĐ 207/2026` thuộc **`Điều 28` & `Phụ lục VII`** (không phải `Điều 27` / `Phụ lục VIb`).
     - Khảo sát xây dựng (`II.1..II.4`) đã chuyển sang **`NĐ 217/2026/NĐ-CP` `Điều 11, 12, 14, 15`** (trong `NĐ 207/2026`, `Điều 5–9` là Phân định trách nhiệm, Thí nghiệm, Quan trắc, Thí nghiệm đối chứng/Kiểm định, Giám định).
     - Nghiệm thu dịch lên **`Điều 22–24`**, Kiểm tra công tác nghiệm thu dịch lên **`Điều 25–27`**, Quản lý vật liệu & Trách nhiệm NT/CĐT ở **`Điều 14–16`**, Bảo trì ở **`Chương III Mục 2 (Điều 34–39)`** (không phải `Chương V`), Sự cố ở **`Chương IV (Điều 45–48)`**.
   - `Điều 52 Khoản 2 NĐ 207/2026` khẳng định `NĐ 06/2021/NĐ-CP` đã được sửa đổi, bổ sung theo `NĐ 35/2023`, `NĐ 175/2024`, `NĐ 14/2026`, `NĐ 67/2026` hết hiệu lực toàn bộ kể từ `01/07/2026`.
2. **Bẫy Token Ratchet & Bẫy Tích Lũy Streak `K >= 3 / 72h` ở Sóng B (`[đo thực tế]`):**
   - `4/6` skill Sóng B chỉ còn `6–13` LF tokens headroom trong `scripts/skill_token_budget_baseline.json` (`ccba-new-feature`: `5,840/5,846`; `ccba-platform`: `4,382/4,393`; `ccba-teamwork`: `5,682/5,693`; `ccba-create-pr`: `4,381/4,394`) và `ccba-release-feature` chỉ còn `43` tokens dưới trần `4,000` của `test_ccba_release_feature_contracts.py` (`3,957/4,000`).
   - Trong `door_policy.extract_canonical_module()` (`door_policy.py:166-188`), mỗi `.agents/skills/<skill>` là một canonical module riêng biệt (`streak = 1` $\to$ `PAVED_ROAD`), nhưng `scripts/skill_token_budget_baseline.json` thuộc module `"scripts"` và `catalog.yaml` thuộc `".agents/skills/platform-loader"`. Trong khi đó, `economy._scan_ratchet_entries()` cho phép giảm token `SKILL.md` xuống `<= 3,500` và PASS 100% khi chưa chạy `--ratchet-update`.
   - Kiểm tra `20/20` `verify-ccba-*/SKILL.md` xác nhận `0` chồng lấn `covered_paths` với `14` skills mục tiêu; `~/.gemini/config/skills/ccba-platform/SKILL.md` là tệp rời (`14,239B`, không phải symlink).
3. **Ranh giới Tương thích Ngược Spoke ở Sóng C (`[đo thực tế]`):**
   - Có chính xác `11` dòng chứa `.agents/workflows/` trong `.agents/skills/**/*.md` trên `5` skills (`ccba-adr-lifecycle`: `2`, `ccba-build-skill`: `6`, `ccba-contribute-to-hub`: `1`, `ccba-sync-upstream`: `1`, `ccba-xia`: `1`), thư mục `.agents/workflows/` đã xóa (`exists = False`) và `catalog.yaml["workflows"] == []`.
   - Ngược lại, `scripts/spoke/check_spoke_cleanliness.py`, `scripts/governance/check_spoke_leakage.py` và `tests/test_spoke_synchronizer.py` chủ đích giữ chuỗi `.agents/workflows/` để bảo vệ tương thích ngược cho Spoke đời cũ; `scripts/scaffolding/skill_generator.py:517` đang bị khóa bởi `tests/governance/test_skill_scaffolding_and_gpi.py:103`.

---

## 2. Cây Quyết Định Đã Khóa (Decision Log `Q1`–`Q4`)

| ID | Chủ đề Frontier | Quyết định đã khóa | Lý do & Ràng buộc |
| :--- | :--- | :--- | :--- |
| **Q1** | Phạm vi sửa Verbatim `ADR-0059` tại `WF-A1` (`ccba-completion-checklist`) | Mở rộng `WF-A1` hiệu đính đồng bộ **cả 3 tệp** `checklist_master.yaml`, `checklist_by_project.md`, `training_handout.md` theo đúng số Điều & `Phụ lục VII` verbatim của `NĐ 207/2026` và `Điều 11–15 NĐ 217/2026` (chỉ giữ nguyên `4` dòng ghi chú lịch sử chuyển tiếp `NĐ 06/2021` trước `01/07/2026`; `~100–130 LOC <= 200 LOC/PR`). | Chặn tận gốc lỗi truyền bá `15+` số Điều sai từ YAML sang bảng Markdown, tuân thủ tuyệt đối `ADR-0059` và `RULE-3.1`. |
| **Q2** | Cách ly Streak `ADR-0067` giữa `6` PR Sóng B & Rollup `WF-R1` | Giữ `6` PR độc lập 1-skill-1-PR (`WF-B1..WF-B6`, `--wave-mode mid-wave`, mỗi PR chỉ sửa thư mục `.agents/skills/<skill>/` của riêng mình, giữ nguyên frontmatter để không chạm `catalog.yaml` và không sửa `skill_token_budget_baseline.json` giữa sóng); dồn `--ratchet-update`, bump version và `3` SSOT writers về chốt 1 lần tại `WF-R1` (`--wave-mode pre-live`); đồng bộ bản rời `~/.gemini/config/skills/ccba-platform/SKILL.md` ngay khi đóng `WF-B1`. | Giữ `streak = 1` (`PAVED_ROAD`) trên mọi PR thực thi, triệt tiêu `100%` xung đột rebase trên `skill_token_budget_baseline.json` và `catalog.yaml`. |
| **Q3** | Khóa Hợp đồng CI Chống Hồi Quy cho `6` Skills Sóng B | Không tạo thêm 5 file test rời; bổ sung **`1` hàm `@pytest.mark.parametrize` duy nhất (~`25 LOC`) vào `tests/governance/test_taxonomy_integrity.py` tại `WF-R1`** kiểm tra cả `6` skills Sóng B trên 3 bất biến: `audit_skill_directory == []`, có neo `find-seam` (`ADR-0061`) + `door-triage` & `Plan != Post-Impl` (`ADR-0067`) trên `(SKILL.md + references/*.md)`, và `SKILL.md <= 3,600` LF tokens. | Tối giản theo KISS, không xung đột `tests/` trong lúc chạy song song `WF-B1..WF-B5`, khóa chặt biên an toàn `>= 400` tokens dưới trần `4,000`. |
| **Q4** | Ranh giới Khóa CI 3 Lớp ở Sóng C (`WF-C1`) & Tương thích ngược Spoke | Tại `WF-C1` (`~55–65 LOC`), dọn `11` dòng `.md` (delta `<= 0` LF tokens trên 3 baseline skills) và khóa CI 3 lớp không allowlist trong `test_taxonomy_integrity.py`: (1) cấm `.agents/workflows` (`/` & `\`) trên `100%` `.agents/skills/**/*.md` (trừ `.skill_versions/`), (2) khóa `not WORKFLOWS_DIR.exists()`, (3) khóa `catalog.yaml["workflows"] == []`. Giữ nguyên Spoke backward-compat guards trong `scripts/`, `eval_general_domain.json`, và tách thông báo Python CLI (`skill_generator.py:517`, `upstream_evaluator.py:737`) sang `Out of Scope`. | Ngăn hồi sinh `.agents/workflows/` trên Hub 100% mà không phá vỡ vệ sinh tương thích ngược trên Spoke cũ hay kéo refactor Python vào Sóng C. |

---

## 3. Cơ Chế Kiểm Chứng Độc Lập & Cổng Bàn Giao (`Outside Check` & `ADR-0067`)

- **Outside Checks:**
  1. **Sóng A (`WF-A1`, `WF-A2`):** Đối chiếu 1-1 từng cặp `(Mã hồ sơ -> Điều / Phụ lục)` với `nghi_dinh_207_2026_nd_cp.md` & `nghi_dinh_217_2026_nd_cp.md`; chạy `test_legal_registry_rag.py` + `validate_skills.py --enforce-gpi` + `verify-patch --preset skill`.
  2. **Sóng B (`WF-B1..WF-B6`):** Kiểm tra `ccba-harness door-triage <changed_files> --wave-mode mid-wave --json` trả `PAVED_ROAD` (`streak == 1`), `token_economy.py check-ratchet` xanh với `SKILL.md <= 3,550` LF tokens, và toàn bộ bộ test hợp đồng hiện hữu (`test_global_skills_integrity`, `test_platform_cli_doc_parity`, `test_orchestrator_parity`, `test_create_pr_workflow`, `test_ccba_release_feature_contracts`) PASS `100%`.
  3. **Sóng C (`WF-C1`) & Rollup (`WF-R1`):** Kiểm thử âm tính (*negative mutation proof*) chèn thử `.agents/workflows/x.md` vào một tệp `.md` tạm để xác nhận test mới bắt đỏ ngay; tại `WF-R1` xác nhận `4` khóa Sóng B biến mất khỏi `scripts/skill_token_budget_baseline.json` sau `--ratchet-update` và `verify-patch --preset ci` thoát mã `0`.
- **Cổng Bàn Giao (`ADR-0067` Impact-Based Handoff Gate & Đối Soát `§20.3`):**
  - **Phiên kiểm toán:** `7dd2ac83-4606-443f-bbaa-2483f7e38885` (`local-coder [FALLBACK] [LOCAL]`, biên bản `.md/peer_exchange/grok_plan_hub_skills_anti_drift_3wave.md`) — **`APPROVE_WITH_CONDITIONS`**, `Risk: 2`, **`Blocking Conditions: 0`**, `Advisory Conditions: 3`.
  - **Bảng đối soát `§20.3` kèm `file:line`:**
    1. `COND-SSOT-WRITER-BEHAVIOR` $\to$ **`[ADOPT_ADAPTED]`**: Kiểm tra `packages/ccba-harness/src/ccba_harness/verifier.py:31, 473`, `scripts/sync_hub_adr_matrix.py:194-256` và `scripts/governance/compile_skills_docs.py:117, 211` xác nhận cả hai writer đều đọc **thân bài `SKILL.md`**. Do đó mọi PR sửa thân `SKILL.md` (`WF-A2`, `WF-B1..WF-B6`, `WF-C1`) sẽ chạy kèm `compile_skills_docs.py --write` + `sync_hub_adr_matrix.py` ngay trong PR (kèm `### Tradeoff Card (ADR-0067)` `<= 30L` dưới `--wave-mode mid-wave` khi `docs/adr/TRACEABILITY_MATRIX.md` có diff khớp `door_policy.py:112, 496`), trong khi vẫn giữ nguyên không chạm `catalog.yaml` và `scripts/skill_token_budget_baseline.json` tới `WF-R1`.
    2. `COND-PARAMETRIZED-TEST-SCOPE` $\to$ **`[ADOPT_AS_IS]`**: Hàm `@pytest.mark.parametrize` tại `tests/governance/test_taxonomy_integrity.py` trong `WF-R1` đọc gộp `SKILL.md` + `sorted((skill_dir / "references").glob("*.md"))` để kiểm đủ `4` neo (`find-seam`, `index_sha256`, `door-triage`, `Plan != Post-Impl`) và kiểm riêng `SKILL.md <= 3,600` LF tokens.
    3. `COND-LEGAL-REGISTRY-SCHEMA` $\to$ **`[ADOPT_AS_IS]`**: Đối chiếu `.agents/skills/ccba-legal-document-tracker/resources/legal_registry.yaml:139, 192, 215` và `packages/ccba-legal-intel/src/ccba_legal/registry.py:146-210` xác nhận `replaced_by` + `status: superseded` là schema chuẩn hiện hành; bổ sung chạy `python scripts/legal/legal_rag_indexer.py` vào bước kiểm chứng `WF-A2`.
  - **Trạng thái dừng:** Đạt `blocking_conditions == 0`, dừng chờ Kỹ sư xác nhận `proceed` trước khi thực thi ticket Frontier đầu tiên.
