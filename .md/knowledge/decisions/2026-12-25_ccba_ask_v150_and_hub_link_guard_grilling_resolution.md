# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q5`) & Kế Hoạch Nâng Cấp `/ccba-ask` v1.5.0 + Rào Chắn Liên Kết Toàn Hub

> **Trạng thái:** `[COMPLETED — PR #1168 @ fff8dd4d, PR #1169 @ 2ae1967f]` (Đã hợp nhất cả 2 Micro-PR vào `origin/main`, TRIHT `12/12` `100% Hermetic`, Hub CI `8/8` PASS cả 2 PR, Base-Ancestor `583299c4` & `778c25d5` PASS, dọn sạch worktrees & nhánh local/remote)  
> **Ngày chốt:** 2026-12-25 | **Cơ sở nghiên cứu:** [research-ccba-ask-fitness-and-adaptability.md](../research_and_studies/research-ccba-ask-fitness-and-adaptability.md)  
> **ADR tham chiếu:** [ADR-0035](../../../docs/adr/0035-polyglot-deep-modules-and-subagent-guardrails.md), [ADR-0053](../../../docs/adr/0053-teamwork-multi-agent-orchestration-framework.md), [ADR-0058](../../../docs/adr/0058-live-collaboration-artifacts-workspace-mirroring-and-charter-alignment.md), [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md), [ADR-0066](../../../docs/adr/0066-skills-taxonomy-and-multi-environment-distribution-matrix.md), [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)  
> **Seam Receipt (`ADR-0061`):** `ccba-platform find-seam --in skill_md --out governance_audit --json` → `status: NO_MATCH`, `index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`

---

## 1. Bối Cảnh & Kết Quả Bước 0 (`in-your-own-words` & `sharpen`)

- **Mục tiêu cốt lõi:** Nâng cấp `/ccba-ask` từ `v1.4.0` lên `v1.5.0` để khép kín khoảng lệch hiện trạng sau Wave 1–3 (`ADR-0061`, `ADR-0066`, `ADR-0067`) và lắp rào chắn CI chống *silent drift* trên toàn Hub (`72` skills), đồng thời giữ `SKILL.md` dưới trần `4,013` LF tokens và loại bỏ 100% dead relative links khi đồng bộ xuống các Spoke phi phần mềm.
- **Outside Checks độc lập:**
  1. `python -m ccba_harness verify-patch --preset skill` + `pytest tests/governance/test_ccba_ask_contracts.py tests/governance/test_taxonomy_integrity.py tests/test_upstream_workflows.py` đạt exit `0`.
  2. `ccba-harness door-triage` + thẩm định kế hoạch độc lập qua MCP `ccba-peer` (`audit_plan`, `blocking_conditions == 0`).

---

## 2. Bảng Tổng Hợp Quyết Định Thiết Kế (`Q1`–`Q5`)

| Câu hỏi | Phạm vi quyết định | Quyết định đã chốt (User Approved) | Tác động & Lý do |
| :---: | :--- | :--- | :--- |
| **Q1** | Chính sách liên kết cross-bundle & `scope: hub` (`ADR-0066`) | Chỉ giữ relative Markdown link (`../<skill>/SKILL.md`) cho skill cùng `bundle: _core` & `scope: universal`; chuyển toàn bộ skill `scope: hub` và ngoài `_core` (`_software`, `_consulting`) sang inline code kèm nhãn `[Hub]`/`[_software]`/`[_consulting]` + 1 câu luật Virtual Hub Fallback (`$CCBA_HUB_PATH` / `/ccba-update-spoke`) tại `SKILL.md`. | Loại bỏ 100% dead link cục bộ trên Spoke phi phần mềm (vd: `BIM`), giữ nguyên kiểm tra tồn tại qua `audit_slash_commands_in_file`, đồng thời giải phóng ~130–160 LF tokens ở `SKILL.md`. Cập nhật tương ứng 2 assert trong `test_ccba_ask_contracts.py:104-107`. |
| **Q2** | Độ sâu cập nhật `ADR-0061`, `ADR-0067` & `/ccba-knowledge-loop` | **Phân tầng L2 Mỏ neo (`<= 3,850` LF tokens) + L3 Chi tiết (`builtin_vs_ccba.md`):** L2 thêm `/ccba-knowledge-loop` (Bước 1), Reuse-First Gate `ccba-platform find-seam` (Bước 3), cổng `ONE_WAY_DOOR`/`pre-live` (`door-triage --require-post-impl-review` + Post-Impl `ccba-peer`, `Plan != Post-Impl`, Bước 5–6), và `/ccba-platform` `[Hub]` (Luồng Bổ Trợ). L3 bổ sung chi tiết Trade-Off Card, `Symptom → Fix`, Prompt Recipes. | Khép kín độ lệch với Layer 1 Constitution mà vẫn giữ dư địa >= 160 LF tokens dưới trần `4,013`. |
| **Q3** | Phạm vi rào chắn CI chống Silent Drift | **Khóa cổng toàn Hub (72 skills):** Đưa luật cấm `universal -> hub` và `_core/universal -> non-_core` relative links vào `tests/governance/test_taxonomy_integrity.py` và dọn luôn **7 dòng** ở 3 skill `_core` còn lại (`ccba-knowledge-loop`, `ccba-implement`, `ccba-update-spoke`). Đặt kiểm định `brainstorm_topics.yaml` (100% `required_skills` tồn tại trong `.agents/skills/*/SKILL.md`) + ADR-0061/0067 invariants trong `test_ccba_ask_contracts.py` và thêm 3 ca eval vào `eval_ccba_ask.json`. | Chặn tuyệt đối hồi quy toàn Hub mà chỉ tốn 7 dòng chỉnh sửa ở 3 skill liên quan (32 link toàn Hub = 24 ở `ccba-ask` + 8 ở 3 skill kia). |
| **Q4** | Chuẩn hóa L3 & dọn drift cục bộ (0 token L2) | (1) `phase_boundaries.md`: chuyển `Smart Zone (~150k)` sang diễn đạt động theo model (lấy `< 120k` của `CONTEXT.md` làm mốc bảo thủ) + dẫn chiếu bắt buộc sang `delegation_matrix.md` tại Mục 4 (`Subagent`); (2) `builtin_vs_ccba.md`: tổng quát hóa Host-Agnostic + gỡ version cứng (`v8.3`, `OKF v2.4`, `15-Gate CI`); (3) `brainstorm_topics.yaml`: bổ sung `ccba-legal-intel`, `ccba-legal-ingest`, `bigbim-vbpl-digest`, `ccba-maskara` và gỡ hardcode `<= 120 ngày`; (4) làm rõ cú pháp `/ccba-ask wait-what` khớp `disable-model-invocation: true` và cập nhật tiêu đề `brainstorm_templates.md:1`. | Giữ toàn bộ L3 theo nguyên tắc *Capability-First*, loại bỏ mâu thuẫn nội tại và drift phiên bản. |
| **Q5** | Đóng gói PR & Handoff Gate (`ADR-0067`) | **1 Kế hoạch chung thẩm định qua `ccba-peer` (`audit_plan`) → 2 Micro-PR nối tiếp:** **PR 1** nâng cấp `/ccba-ask` lên `v1.5.0` (`6` tệp `ccba-ask` + `eval_ccba_ask.json` + `test_ccba_ask_contracts.py` + 3 bước recompile Hub); **PR 2** dọn 7 dòng ở 3 skill `_core` còn lại + bật luật chặn toàn Hub trong `test_taxonomy_integrity.py`. | Giữ mỗi Micro-PR cô lập, dễ review, dễ revert và tuân thủ nghiêm `ADR-0067` (dừng chờ `proceed` sau khi `blocking == 0`). |

---

## 3. Kế Hoạch 2 Micro-PR Nối Tiếp

### PR 1: `feat(skills): upgrade ccba-ask to v1.5.0 with ADR-0061/0066/0067 parity`
- [ccba-ask/SKILL.md](../../../.agents/skills/ccba-ask/SKILL.md): Nâng `version: "1.5.0"`, áp dụng Q1 (8 skill ngoài `_core`/`hub` → inline code + nhãn `[Hub]`/`[_software]`/`[_consulting]` + luật `$CCBA_HUB_PATH`), áp dụng Q2 (`/ccba-knowledge-loop`, `ccba-platform find-seam`, `door-triage --require-post-impl-review` + Post-Impl `ccba-peer` `Plan != Post-Impl`, `/ccba-platform [Hub]`), làm rõ cú pháp Chế độ C `/ccba-ask wait-what` (giữ nguyên 9 `triggers`, khóa `Mention ≠ Invoke`, và verbatim `/ccba-create-pr` + `/ccba-contribute-to-hub`). Giữ LF tokens `<= 3,850` (trần `4,013`).
- [ccba-ask/references/builtin_vs_ccba.md](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md): Chuyển 8 link ngoài `_core` sang inline code + nhãn bundle; tổng quát hóa tiêu đề Host-Agnostic; bổ sung `find-seam`, `door-triage`, Trade-Off Card và Post-Impl `ccba-peer` vào `Symptom → Fix` & Prompt Recipes; gỡ hardcode `v8.3`, `OKF v2.4`, `15-Gate CI`.
- [ccba-ask/references/phase_boundaries.md](../../../.agents/skills/ccba-ask/references/phase_boundaries.md): Đổi `Smart Zone (~150k tokens)` sang diễn đạt động (mốc bảo thủ `< 120k tokens` theo `CONTEXT.md`); thêm dẫn chiếu bắt buộc sang `delegation_matrix.md` tại Mục 4 (`Subagent`).
- [ccba-ask/references/clarification_patterns.md](../../../.agents/skills/ccba-ask/references/clarification_patterns.md): Đồng bộ cú pháp gọi `/ccba-ask wait-what`.
- [ccba-ask/references/brainstorm_templates.md](../../../.agents/skills/ccba-ask/references/brainstorm_templates.md): Chuyển 3 link ngoài `_core` (`ccba-youtube-learn`, `ccba-research`, `ccba-grilling`) sang inline code + nhãn bundle; cập nhật tiêu đề dòng 1 sang `# Chế độ B của /ccba-ask — Brainstorming Reference Guide`.
- [ccba-ask/resources/brainstorm_topics.yaml](../../../.agents/skills/ccba-ask/resources/brainstorm_topics.yaml): Bổ sung `ccba-legal-intel`, `ccba-legal-ingest` (`legal`), `bigbim-vbpl-digest` (`bim_arch`), `ccba-maskara` (`software`); bỏ hardcode `<= 120 ngày`.
- [eval_ccba_ask.json](../../../.agents/skills/ccba-eval-gate/test_cases/eval_ccba_ask.json): Thêm 3 ca kiểm thử (tổng 15 ca): `ONE_WAY_DOOR` (`door-triage` + Post-Impl `ccba-peer`), Reuse-First `find-seam` (`ADR-0061`), và tư vấn trên Spoke phi phần mềm (`BIM` + `$CCBA_HUB_PATH`).
- [test_ccba_ask_contracts.py](../../../tests/governance/test_ccba_ask_contracts.py): Cập nhật 2 assert link `book-compiler`/`legal-ingest` sang inline code; thêm test kiểm chứng 100% `brainstorm_topics.yaml` `required_skills` tồn tại trên Hub; thêm test kiểm chứng hiện diện `ccba-platform find-seam`, `door-triage`, `ccba-peer`, `Plan != Post-Impl`, `/ccba-knowledge-loop`, `$CCBA_HUB_PATH`; thêm test cấm cross-bundle/`scope: hub` relative link riêng trong `ccba-ask`.
- Recompile Hub artifacts (`compile_catalog.py`, `compile_skills_docs.py --write`, `sync_hub_adr_matrix.py`).

### PR 2: `feat(governance): enforce hub-wide universal-to-hub and core-to-noncore link guard`
- [ccba-knowledge-loop/SKILL.md](../../../.agents/skills/ccba-knowledge-loop/SKILL.md#L23-L85): Chuyển 5 relative link (`ccba-youtube-learn` `[_consulting]`, `ccba-research` `[_software]`) sang inline code kèm nhãn bundle.
- [ccba-implement/references/implement-spec.md](../../../.agents/skills/ccba-implement/references/implement-spec.md#L46-L66): Chuyển 2 relative link (`ccba-tdd`, `ccba-code-review` `[_software]`) sang inline code kèm nhãn `[_software]`.
- [ccba-update-spoke/references/upstream_sync_guide.md](../../../.agents/skills/ccba-update-spoke/references/upstream_sync_guide.md#L20): Chuyển 1 relative link `universal -> hub` (`ccba-sync-upstream`) sang inline code kèm nhãn `[Hub]`.
- [ccba-skill-repair/SKILL.md](../../../.agents/skills/ccba-skill-repair/SKILL.md#L31) *(phát hiện qua đối soát `C2`)*: Chuyển 1 relative link `universal -> hub` (`../ccba-build-skill/references/skill_review_checklist.md`) sang inline code kèm nhãn `[Hub]`.
- [verify-ccba-implement/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-implement/SKILL.md#L22-L24) & [verify-ccba-knowledge-loop/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-knowledge-loop/SKILL.md#L22-L23) *(phát hiện qua đối soát `C4`)*: Cập nhật `covered_sha256` (LF) tương ứng với 2 tệp thay đổi, giữ `sync_commit` neo trên `origin/main` theo `RULE-2.21`.
- [test_taxonomy_integrity.py](../../../tests/governance/test_taxonomy_integrity.py): Bổ sung test toàn Hub (quét 100% `.agents/skills/*/**/*.md`, bỏ qua `.skill_versions`, lọc fenced code blocks & inline code spans theo `C1`, chuẩn hóa tách `#anchor`/`?query` theo `C3`, kiểm tra mọi subpath thuộc skill khác gồm `references/`/`resources/` theo `C2`) chặn: (1) mọi skill `scope: universal` tạo relative link tới skill `scope: hub`, và (2) mọi skill `bundle: _core, scope: universal` tạo relative link tới skill ngoài `_core`.

---

## 4. Nhật Ký Thẩm Định Ngang Hàng (`ADR-0067` & `[TRIAGE-GATE §20.3]`)

- **Pass 1 (`audit_plan`):** Session `80530214-952b-4cd5-868a-808da1cd01af` (`local-coder [FALLBACK] [LOCAL]`, `verdict: APPROVE_WITH_CONDITIONS`, `risk_score: 2`, `blocking_conditions: 0`, `advisory_conditions: 4`, `reasoning_tokens: 7,794`, `duration: 232.63s`, biên bản `.md/peer_exchange/grok_review_ccba_ask_v150_plan.md`).
- **Bảng Đối Soát Mã Nguồn `[TRIAGE-GATE §20.3]` (`4/4` Advisory):**

| ID | Nội dung điều kiện (Peer) | Phán quyết | Bằng chứng đối soát mã nguồn (`file:line`) & Cách áp dụng |
| :-: | :--- | :---: | :--- |
| **C1** | Lọc bỏ liên kết Markdown trong fenced code block (` ``` `) ở PR 2 `test_taxonomy_integrity.py` | `[ADOPT_AS_IS]` | Khớp mẫu quét hiện có tại `_skill_content_checks.py:109, 155-161` (bỏ qua cả fenced block và inline code span `` `...` ``). |
| **C2** | Quét cả đường dẫn tương đối trỏ vào `references/`/`resources/` của skill khác, không chỉ `SKILL.md` | `[ADOPT_AS_IS]` | Quét thực tế toàn Hub bằng tiêu chí mở rộng phát hiện thêm 1 link `universal -> hub` bị bỏ sót ở `.agents/skills/ccba-skill-repair/SKILL.md:31` (`../ccba-build-skill/references/skill_review_checklist.md`). Đã bổ sung vào phạm vi PR 2 (tổng 8 dòng / 4 tệp). |
| **C3** | Xử lý liên kết có fragment anchor (`#heading`) tránh lỗi giải tích đường dẫn | `[ADOPT_ADAPTED]` | Chuẩn hóa cắt phần `#anchor`/`?query` bằng `target.split("#")[0].split("?")[0].strip()` (bỏ qua nếu rỗng `#local`), không bỏ qua cả link cross-scope có `#anchor`, khớp `_skill_content_checks.py:116-118`. |
| **C4** | Xác minh `covered_sha256` không bị lệch trong `verify-patch` | `[ADOPT_ADAPTED]` | Kiểm tra thực tế `packages/ccba-harness/.agents/skills/verify-ccba-*/SKILL.md`: PR 1 (`ccba-ask`) không có `verify-ccba-ask` nên không ảnh hưởng `covered_sha256`; riêng PR 2 chạm `ccba-implement/references/implement-spec.md` và `ccba-knowledge-loop/SKILL.md` có băm tại `verify-ccba-implement/SKILL.md:22-24` và `verify-ccba-knowledge-loop/SKILL.md:22-23` → bổ sung bước cập nhật `covered_sha256` vào PR 2. |

- **Post-Impl (`code_review` độc lập — `origin/main..a7656774`):** Session `89dec505-a9f3-42ed-befa-f4cb881dc742` (`copilot-gpt-4-1 [FALLBACK]`, `verdict: FINAL_ACCEPT`, `risk_score: 1`, `blocking_conditions: 0`, `18/18` `reviewed_files_sha256` khớp 100%, biên bản `.md/peer_exchange/grok_review_ccba_ask_v150_wave.md`; `1` advisory hệ thống `COND-NON-REASONING-FALLBACK` ghi nhận minh bạch qua `door-triage --require-post-impl-review` `valid: true`).
- **Kết quả triển khai, hợp nhất & kiểm định:**
  - **PR #1168 (`fff8dd4d`, `feat/ccba-ask-v150`):** `11` files (`+212/-79`), `ccba-ask/SKILL.md` **`3,606 / 4,013` LF tokens** (dư địa `407` tokens, giảm `127` tokens so với `v1.4.0`), `verify-patch --preset skill` `4/4` PASS, TRIHT `12/12` (`100% Hermetic`), Hub CI `8/8` PASS (`Py 3.10/3.11/3.12`), squash-merged & đã xóa nhánh.
  - **PR #1169 (`2ae1967f`, `feat/hub-core-link-guard`):** `8` files (`+79/-11`), `verify-patch --preset skill` `4/4` PASS (`130` tests), TRIHT `12/12` (`100% Hermetic`), Hub CI `8/8` PASS (`Py 3.10/3.11/3.12`), Base-Ancestor `583299c4` & `778c25d5` PASS, squash-merged & đã xóa nhánh.
