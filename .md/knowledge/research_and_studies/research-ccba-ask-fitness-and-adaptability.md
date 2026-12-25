# Báo cáo Nghiên cứu: Đánh giá Mức độ Phản ánh Hiện trạng & Khả năng Thích ứng của Kỹ năng `/ccba-ask`

> **Ngày khảo sát:** 2026-12-25 | **Phiên bản đối chiếu:** `/ccba-ask` v1.4.0 (commit `ce2a424e`, PR #909; contract tests `76e698bb` & `3c1ee05a`; repo HEAD `8421362e` sau Wave 1–3 & PR #1163)  
> **Phương pháp:** `/ccba-research` Chế độ Phản biện Kép (`Solution Explorer / Proponent` + `Risk & Boundary Challenger`, mỗi nhánh 5/5 tool calls) kết hợp **Vòng 2 Self-Adversarial Verification** đối chiếu trực tiếp mã nguồn `SkillValidator`, `catalog.yaml` và `test_ccba_ask_contracts.py`.

---

## 1. Tóm tắt Thực thi (Executive Summary)

**Kết luận tổng quát: Đạt yêu cầu lõi (~75–80%) ở thời điểm v1.4.0, nhưng đang xuất hiện độ lệch hiện trạng (post-Wave 3 / ADR-0061 / ADR-0066 / ADR-0067) và 3 điểm nghẽn thích ứng cần tháo gỡ sớm.**

- **Về đáp ứng yêu cầu gốc (Đạt tốt):** `/ccba-ask` v1.4.0 giải quyết đúng các lỗi thực chiến phát hiện từ kiểm toán 543 transcript (khóa cứng chỉ đọc `Mention ≠ Invoke`, phân tuyến 3 chế độ A/B/C, Hợp đồng Đầu ra 4 khối, Progressive Disclosure L3 giữ `SKILL.md` ở `113` dòng / `3,733` LF tokens `[đo thực tế]`, kèm `test_ccba_ask_contracts.py` và 12 ca kiểm thử `eval_ccba_ask.json`).
- **Về phản ánh hiện trạng codebase (Có lệch pha rõ rệt ở 3 trục):**
  1. **Thiếu/lệch 2 trụ cột ADR sau v1.4.0:** `ADR-0061` (`ccba-platform find-seam --in <t> --out <t> --json`, `index_sha256`, `# ccba:quarantine`) vắng mặt ở `SKILL.md` và prompt recipes; `ADR-0063..0067` (`ccba-peer`, `door-triage --require-post-impl-review`, `ONE_WAY_DOOR`, Trade-Off Card, quy tắc `Plan != Post-Impl`) bị thu hẹp nhầm chỉ còn ở `/ccba-grilling`, vắng bóng hoàn toàn ở pha Review/PR/Release.
  2. **Ranh giới Hub–Spoke & Bundle (`ADR-0066`):** `ccba-ask` thuộc `bundle: _core`, `scope: universal`, nhưng `SKILL.md` chèn trực tiếp **8/23** liên kết ngoài `_core` (gồm 6 skill `_software`, 1 skill `_consulting`, và 1 skill `scope: hub` là `/ccba-review-proposal`) mà không gắn nhãn `[Hub]`/`[Spoke]`/`[bundle]` và không khai báo cơ chế Virtual Hub Fallback (`$CCBA_HUB_PATH`) ở Level 2. Trên các Spoke phi phần mềm (ví dụ `BIM` chỉ đồng bộ `[_core, _bim]`), 8 liên kết tương đối này trở thành đường dẫn không tồn tại cục bộ `[đo thực tế]`.
  3. **Bỏ sót điều phối tầng lõi & sai lệch nhỏ:** `/ccba-knowledge-loop` (`_core`, `universal`) không hiện diện tại Level 2 `SKILL.md`; ngưỡng `Smart Zone (~150k tokens)` tại `phase_boundaries.md` lệch với `CONTEXT.md` (`< 120k tokens`); `phase_boundaries.md` khuyến nghị gọi subagent nhưng không dẫn về `delegation_matrix.md`.
- **Về khả năng thích ứng với sự phát triển codebase (Trung bình — có nền móng tốt nhưng còn 3 bẫy drift):** Cơ chế fallback về `catalog.yaml`, tách 7 tệp L3 và luật *"đọc `SKILL.md` đích trước khi kết luận"* là nền tảng chống drift tốt. Tuy nhiên, `SKILL.md` chỉ còn **280 LF tokens headroom** (`3,733 / 4,013` `[đo thực tế]`), `resources/brainstorm_topics.yaml` hoàn toàn không được CI kiểm tra, và `SkillValidator` chỉ kiểm tra link tồn tại **trên Hub** chứ chưa kiểm tra tính khả dụng theo ranh giới `bundle`/`scope` trên Spoke.

---

## 2. Kết quả Nghiên cứu Chi tiết (Key Findings)

### 2.1. Tổng quan & Xu hướng (Hiện trạng Đã Tồn Tại & Điểm Đạt Yêu Cầu)

Các cấu phần sau **đã tồn tại và vận hành đúng thiết kế** `[đo thực tế]`:

| Trụ cột thiết kế | Hiện trạng đo thực tế trong codebase | Đánh giá |
| :--- | :--- | :--- |
| **Read-Only Lock (`Mention ≠ Invoke`)** | Khóa 3 tầng: `disable-model-invocation: true` (`SKILL.md:4`), callout `[!IMPORTANT]` (`SKILL.md:31-35`), và contract test `test_ccba_ask_read_only_lock_and_legacy_triggers` (`test_ccba_ask_contracts.py:32-47`). Ngoại lệ ghi duy nhất: Mode B Bước 5 sau khi user xác nhận. | **Đạt cao** |
| **3-Mode Intent Dispatch & Output Contract 4 khối** | Tách mạch Chế độ A (Router), B (Brainstorm Coach), C (Clarify & Explain) tại `SKILL.md:39-47`, chuẩn hóa 4 khối đầu ra (`SKILL.md:88-93`) và 4 công thức prompt 1-click (`builtin_vs_ccba.md:57-76`). | **Đạt cao** |
| **Progressive Disclosure L3** | `SKILL.md` gọn `113` dòng (`3,733` LF tokens); 7 tệp L3 tổng `13,068` LF tokens chỉ nạp có điều kiện (`brainstorm_templates.md`: `3,189`, `builtin_vs_ccba.md`: `2,771`, `brainstorm_techniques.md`: `2,256`, `phase_boundaries.md`: `1,444`, `brainstorm_topics.yaml`: `1,211`, `clarification_patterns.md`: `1,208`, `delegation_matrix.md`: `979`). | **Đạt cao** |
| **Ủy quyền 3 Cấp & Khóa An Toàn (`ADR-0035`)** | `references/delegation_matrix.md` khóa đầy đủ `depth limit = 1`, `type_name="research"`, `workspace="inherit"`, 3 công cụ đọc, `parallel <= 3`, `finish`, Single-Writer `apply_worker_patch.py` (`ADR-0053`), có fallback cho Claude Code/Cursor/CLI (`delegation_matrix.md:22`), được bảo vệ bởi `test_ccba_ask_zero_spoke_leakage_and_delegation_locks`. | **Đạt cao** |
| **Nền tảng Chống Drift Runtime** | Ủy thác skill chuyên ngành sang `../platform-loader/catalog.yaml` (`SKILL.md:37, 76`), bắt buộc đọc `SKILL.md` đích ở Chế độ C (`SKILL.md:47`, `clarification_patterns.md:24`), và kiểm tra trạng thái repo thực tế ở Chế độ A (`SKILL.md:45, 85`). | **Đạt tốt** |
| **Kiểm định Hợp đồng & Eval Hiện có** | `SkillValidator.audit_skill_directory()` kiểm tra relative Markdown links trên Hub + slash command allowlist (`ALLOWED_HOST_COMMANDS` gồm 16 lệnh host trong `_skill_content_checks.py:43-45`); `test_ccba_ask_contracts.py` (5 unit tests) và `eval_ccba_ask.json` (12 ca Tier-1). | **Đạt cơ bản** (còn khe hở Spoke & YAML) |

### 2.2. Kết quả Tự Phản Biện Vòng 2 (Kiểm chứng Giả định của Challenger)

Áp dụng kỷ luật kiểm chứng 2 vòng trước khi kết luận, 4 giả định ban đầu của `Risk & Boundary Challenger` đã được đối chiếu lại trực tiếp bằng mã nguồn:

1. **Bác bỏ một phần — *"CI có 0 kiểm tra link chết & slash commands"*:** Sai khi chỉ quét wrapper `scripts/validate_skills.py`. Thực tế `[đo thực tế]`, `packages/ccba-harness/src/ccba_harness/skill_validator.py:131-148` và `_skill_content_checks.py:137-204` **đã có** `validate_markdown_links_in_file` + `audit_slash_commands_in_file`, chạy qua `test_ccba_ask_contracts.py:111-113` và `test_taxonomy_integrity.py:199`. **Lỗ hổng thật được thu hẹp chính xác thành:** CI chỉ kiểm tra trên Hub (chưa kiểm tra cross-bundle/Hub-only link khi đồng bộ Spoke) và chưa kiểm tra `resources/brainstorm_topics.yaml`.
2. **Bác bỏ một phần — *"Toàn bộ luồng `Idea → Ship` thuộc `_software`"*:** Đo thực tế frontmatter 72 `SKILL.md` cho thấy 7 skill cốt lõi (`ccba-new-feature`, `ccba-to-spec`, `ccba-implement`, `ccba-teamwork`, `ccba-create-verification-skill`, `ccba-create-pr`, `ccba-release-feature`) đều thuộc `bundle: _core, scope: universal`. Chỉ chính xác **8/23** skill trong `SKILL.md` là ngoài `_core` (6 `_software`, 1 `_consulting`, 1 `_governance` với `scope: hub`).
3. **Bác bỏ — *"Nghi vấn `ccba-web-testing` bị xóa và các lệnh `/grill-me`, `/learn`, `/boost`, `/goal` không phải built-in"*:** Đo thực tế xác nhận toàn bộ **21/21** `required_skills` trong `brainstorm_topics.yaml` (gồm `ccba-web-testing`) và toàn bộ **14/14** lệnh trong `eval_ccba_ask.json` đều đang tồn tại (`exists=True`) trên Hub; đồng thời `_skill_content_checks.py:43-45` và runtime Antigravity xác nhận `/plan`, `/grill-me`, `/learn`, `/teamwork`, `/swarm`, `/boost`, `/goal`, `/compact`, `/schedule`, `/browser` đều là host slash commands hợp lệ. Điểm cần tinh chỉnh chỉ là làm rõ phạm vi đa client (Antigravity vs Claude Code/Codex).
4. **Xác nhận hoàn toàn (100% đúng bằng dữ liệu thực):** Lệch pha `ADR-0061` (`find-seam`/`ccba-platform`), lệch pha `ADR-0063..0067` (`ccba-peer`, `door-triage`, `ONE_WAY_DOOR`, `Plan != Post-Impl`), rò rỉ link `scope: hub` & cross-bundle sang Spoke (`ADR-0066`), thiếu `ccba-knowledge-loop` ở L2, thiếu CI cho `brainstorm_topics.yaml`, và áp lực trần `280` LF tokens.

### 2.3. Bẫy thường gặp & Rủi ro (Adversarial Risks & Current Drift)

| Mức độ | Lỗ hổng / Độ lệch đã xác thực (`[đo thực tế]`) | Tác động khi codebase tiếp tục phát triển |
| :---: | :--- | :--- |
| **HIGH** | **1. Lệch pha `ADR-0067` (Post-Impl & Merge Verification Gate) và `ccba-peer`:** `ADR-0067` chỉ xuất hiện 1 lần ở `builtin_vs_ccba.md:12` (gắn với `/ccba-grilling`). Bước 5–6 của `SKILL.md:66-70`, bảng `Symptom → Fix` (`builtin_vs_ccba.md:52`), và Prompt Recipe `/ccba-create-pr` (`builtin_vs_ccba.md:74-76`) đều **thiếu** `ccba-peer` MCP (`peer_co_review`/`peer_dispatch`), `ccba-harness door-triage --require-post-impl-review`, Trade-Off Card, và nguyên tắc `Plan != Post-Impl` (`blocking == 0`). | Người dùng hỏi *"xong code rồi làm gì tiếp?"* hoặc *"PR này có cần review gì nữa không?"* sẽ nhận tư vấn thiếu cổng bắt buộc cho thay đổi `ONE_WAY_DOOR` / `pre-live`, trái trực tiếp `AGENTS.md`. |
| **HIGH** | **2. Vắng mặt `ADR-0061` (`ccba-platform find-seam`) trong luồng chính:** `ccba-platform` (`bundle: _core, scope: hub`) không được nhắc ở bất kỳ đâu trong `ccba-ask`; `SKILL.md:51-70` và `brainstorm_topics.yaml:87-97` không có bước tra Seam (`ccba-platform find-seam --in <t> --out <t> --json`, `index_sha256`, `# ccba:quarantine`). | Làm suy yếu Cổng Reuse-First ngay từ điểm tư vấn đầu vào; người dùng dễ bỏ qua kiểm tra Seam trước khi bẻ spec/triển khai. |
| **HIGH** | **3. Ranh giới `ADR-0066` Hub–Spoke & Cross-Bundle Dead Links trên Spoke:** `ccba-ask` (`_core`, `universal`) đồng bộ tới mọi loại Spoke (`catalog.yaml` định nghĩa 7 loại dự án: `BIM` chỉ có `[_core, _bim]`; `Thẩm tra/Thiết kế/Kiểm định` chỉ có `[_core, _qc, _consulting]`; `Tác vụ Admin` chỉ có `[_core, _consulting]`). Tuy nhiên `SKILL.md` liên kết cứng tới `/ccba-review-proposal` (`scope: hub`), 6 skill `_software`, và 1 skill `_consulting` mà **không gắn nhãn vai trò `[Hub]`/`[Spoke]`/`[bundle]`** và không nêu quy tắc Virtual Hub Fallback (`$CCBA_HUB_PATH`) ngay ở L2. | Trên Spoke phi phần mềm, 7–8/23 link trong `SKILL.md` và 3–8/22 link trong `builtin_vs_ccba.md` là dead links cục bộ; Agent có nguy cơ gợi ý lệnh Hub-only (`/ccba-review-proposal`) ngay trên Spoke. |
| **HIGH** | **4. Điểm mù CI cho Silent Drift (`brainstorm_topics.yaml` & Cross-Bundle):** `SkillValidator` không quét `resources/brainstorm_topics.yaml` (`required_skills` dạng chuỗi thuần); `validate_markdown_links_in_file` chỉ kiểm tra on-disk tại Hub; `test_ccba_ask_contracts.py` khóa cứng 9 tên skill cũ của v1.4.0 thay vì kiểm chứng độ phủ với `catalog.yaml`. Ngoài ra `brainstorm_topics.yaml` đã bắt đầu lệch thực tế (`legal` thiếu `ccba-legal-intel`/`ccba-legal-ingest`; `bim_arch` thiếu `bigbim-vbpl-digest`; `software` nhắc rà API keys nhưng không gọi `ccba-maskara`). | Khi Wave 4+ đổi tên, hạ Tier 2A hoặc chuyển bundle bất kỳ skill nào trong `brainstorm_topics.yaml` hay `ccba-ask`, CI vẫn báo xanh trong khi tư vấn dần lỗi thời. |
| **MEDIUM** | **5. Trần Token Headroom chặt (`3,733 / 4,013` = còn `280` LF tokens) & Phân mảnh bản đồ ở 4 tệp:** Danh mục skill bị nhân bản thủ công tại `SKILL.md`, `builtin_vs_ccba.md`, `brainstorm_templates.md`, `brainstorm_topics.yaml`. `SKILL.md:37` còn hướng dẫn đối chiếu bản đồ cứng trước và chỉ đọc `catalog.yaml` cho chuyên ngành ngoài bản đồ. | Nếu cứ nhồi thêm ADR/skill mới trực tiếp vào `SKILL.md` sẽ vỡ trần `4,013` tokens của `test_ccba_ask_contracts.py:48` và tăng chi phí bảo trì tuyến tính. |
| **MEDIUM** | **6. Thiếu `/ccba-knowledge-loop` ở L2 & Mâu thuẫn nhỏ trong L3:** `ccba-knowledge-loop` (`_core`, `universal`) chỉ nằm trong L3 `builtin_vs_ccba.md:31-33`; `SKILL.md:4` khóa `disable-model-invocation: true` nhưng `SKILL.md:47` ghi *"Gõ `wait-what`, 'khoan đã, chưa hiểu'..."* dễ gây hiểu nhầm có thể gõ trơn không cần `/ccba-ask`; `phase_boundaries.md:26` ghi `Smart Zone (~150k tokens)` mâu thuẫn `CONTEXT.md` (`< 120k tokens`); `phase_boundaries.md:44-46` khuyên dùng Subagent nhưng không dẫn tới `delegation_matrix.md`. | Định tuyến nhầm tác vụ tri thức đa nguồn về Mode B thay vì `/ccba-knowledge-loop`; rủi ro quên khóa `ADR-0035` khi đi qua nhánh `phase_boundaries.md`. |
| **LOW** | **7. Khóa cứng hằng số/phiên bản của skill khác & Khóa tên Host:** `builtin_vs_ccba.md:36-41` hardcode `Zettelkasten Canonical v8.3`, `OKF v2.4`, `15-Gate CI`; `brainstorm_topics.yaml:90` hardcode `<= 120 ngày`; tiêu đề `brainstorm_templates.md:1` còn ghi `# ccba-brainstorm`; `builtin_vs_ccba.md:1, 7` gắn nhãn chỉ cho "Built-in Antigravity" và chưa nhắc `/schedule`/`/browser` hoặc ghi chú đa client (Claude Code/Codex). | Drift câu chữ khi skill đích nâng version (`v8.4`, `OKF v2.5`) hoặc khi người dùng chạy trên client khác. |

### 2.4. Bảo mật & Hiệu năng (Maskara & Deep Seams)

- **Maskara & Data Hygiene:** `test_ccba_ask_contracts.py:67-76` đã khóa chống rò rỉ token Spoke (`Command.md`, `Friday Alpha Arena`, `Adversarial Twin Mode`, `vvc-notes`), và `test_skills_docs_integrity.py:675` quét Maskara toàn bộ `*.md` trên Hub. Không phát hiện rò rỉ secret hay đường dẫn máy cục bộ trong `ccba-ask`.
- **Deep Seams & Token Economy:** `ccba-ask` giữ đúng `posture: seam-exempt` (Gate 0 & Gate 1 đạt, `GPI = 14.00 >= 12.0`). Do `disable-model-invocation: true`, `ccba-ask` **không tiêu tốn** ngân sách `mi_ceiling = 3500` ở chế độ passive baseline (`0` passive token overhead), nhưng khi được gọi thủ công vẫn chịu trần ratchet `4,013` LF tokens (`SKILL.md` đang ở `93.0%` trần). Mọi bổ sung mới cần ưu tiên **L3 + Capability-First + nén câu chữ L2** thay vì phình `SKILL.md`.

### 2.5. Ma trận Đánh giá Giải pháp (Giá trị × Độ phức tạp × Rủi ro × KISS)

| Hạng mục cải tiến | Phân loại | Giá trị | Độ phức tạp | Rủi ro | Điểm KISS | Ưu tiên |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **R1. Cập nhật phản ánh `ADR-0061` (`find-seam`) & `ADR-0067` (`ccba-peer`, `door-triage`, `Plan != Post-Impl`) + `/ccba-knowledge-loop` trong L2/L3** | Cần thay đổi code/doc hiện có | **Rất cao** | Thấp | Thấp | **Cao** (chỉ chỉnh ~15–25 dòng, vẫn giữ `< 3,900` tokens) | **P0** |
| **R2. Chuẩn hóa ranh giới Hub–Spoke (`ADR-0066`) trong `SKILL.md` & `builtin_vs_ccba.md`:** gắn tag `[Hub]`/`[_software]`/`[_consulting]`, thêm 1 dòng luật Virtual Hub Fallback (`$CCBA_HUB_PATH`) ở L2, tránh hard-link relative sang skill `scope: hub` | Cần thay đổi code/doc hiện có | **Cao** | Thấp | Thấp–Trung bình (cần đồng bộ `test_ccba_ask_contracts.py` nếu đổi link format) | **Cao** | **P0** |
| **R3. Bổ sung 2 kiểm định chống Silent Drift vào CI (`test_ccba_ask_contracts.py` / `SkillValidator`):** (a) kiểm tra 100% `required_skills` trong `brainstorm_topics.yaml` tồn tại trong `catalog.yaml`; (b) cảnh báo/chặn skill `bundle: _core, scope: universal` chèn relative link tới skill `scope: hub` | Cần triển khai mới (15–25 dòng pytest) | **Rất cao** | Thấp | Rất thấp | **Rất cao** | **P1** |
| **R4. Đồng bộ `brainstorm_topics.yaml` + sửa 4 lệch nhỏ ở L3** (`Smart Zone` đồng bộ `CONTEXT.md`, nối `phase_boundaries.md` $\to$ `delegation_matrix.md`, sửa rõ cú pháp `/ccba-ask wait-what`, gỡ hardcode `v8.3`/`OKF v2.4`, tổng quát hóa Host-Agnostic ở `builtin_vs_ccba.md`) | Cần thay đổi code/doc hiện có | **Trung bình–Cao** | Rất thấp | Rất thấp | **Rất cao** | **P1** |
| **R5. Chuyển `SKILL.md` sang sinh động (auto-generate) toàn bộ bản đồ từ `catalog.yaml`** | Cần triển khai mới | Trung bình | Cao | Cao (dễ hỏng câu chữ định hướng & vượt token cap) | **Thấp** (vi phạm KISS) | **Không khuyến nghị** |

---

## 3. Khuyến nghị Triển khai (Implementation Recommendations)

Đề xuất thực hiện gọn trong **1 Micro-PR (`<= 200 LOC`, nâng `/ccba-ask` lên `v1.5.0`)**, giữ nguyên toàn bộ điểm mạnh hiện có và không vượt trần `4,013` LF tokens:

1. **Khớp lại hiện trạng ADR-0061, ADR-0067 & `_core` (P0 — thay đổi `SKILL.md` & `references/builtin_vs_ccba.md`):**
   - Tại Bước 3 (`Spec & Slicing`, `SKILL.md:59-60`): bổ sung 1 cụm ngắn nhắc Reuse-First Gate `ccba-platform find-seam --in <t> --out <t> --json` (`ADR-0061`).
   - Tại Bước 5–6 (`Verification & Ship`, `SKILL.md:66-70`): bổ sung 1 dòng chốt cổng `ONE_WAY_DOOR`/`pre-live`: `ccba-harness door-triage --require-post-impl-review` + Post-Impl `ccba-peer` (`code_review`/`arch_audit`, `blocking == 0`, `Plan != Post-Impl`). Cập nhật tương ứng trong `builtin_vs_ccba.md` (bảng `Symptom → Fix` & Prompt Recipe `/ccba-create-pr`).
   - Tại Bước 1 (`Ideation`, `SKILL.md:53-56`): bổ sung 1 dòng dẫn `/ccba-knowledge-loop` (chu trình đa nguồn/wiki dài hạn) để đồng bộ với L3 và `test_ccba_ask_contracts.py`.
2. **Bảo vệ ranh giới Hub–Spoke `ADR-0066` (P0 — thay đổi `SKILL.md` & `references/builtin_vs_ccba.md`):**
   - Trong callout `Nguồn tin cậy` (`SKILL.md:37`): bổ sung 1 câu quy ước: *khi chạy trên Spoke, kiểm tra tệp kỹ năng tồn tại cục bộ trước; với skill gắn nhãn `[Hub]` hoặc thuộc bundle chưa cài, chỉ dùng đọc tham chiếu qua `$CCBA_HUB_PATH` hoặc đề xuất `/ccba-update-spoke`*.
   - Gắn nhãn tường minh `[Hub]` cho `/ccba-review-proposal` (`SKILL.md:74`) và chuyển từ relative Markdown link sang inline code (hoặc giữ link kèm phân khu `[Hub-only]` nếu muốn giữ parity kiểm tra trên Hub — xem Câu hỏi #1 ở Mục 5).
3. **Khóa Silent Drift bằng CI nhẹ theo KISS (P1 — thêm ~20 dòng vào `tests/governance/test_ccba_ask_contracts.py`):**
   - Thêm test xác minh 100% mục trong `resources/brainstorm_topics.yaml -> topics[*].required_skills` đều tồn tại trong `.agents/skills/*/SKILL.md` (hoặc `catalog.yaml`).
   - Thêm test cảnh báo/chặn mọi skill `scope: universal` tạo relative link trực tiếp sang skill `scope: hub` (trừ khi khai báo ngoại lệ rõ ràng).
   - Cập nhật thêm 2–3 ca vào `eval_ccba_ask.json` cho tình huống `ONE_WAY_DOOR` (`door-triage` + Post-Impl `ccba-peer`), `find-seam` (`ADR-0061`), và hỏi trên Spoke phi phần mềm.
4. **Dọn sạch drift cục bộ ở L3 (P1 — 0 token tăng vào `SKILL.md`):**
   - `resources/brainstorm_topics.yaml`: thêm `ccba-legal-intel`, `ccba-legal-ingest` (mục `legal`), `bigbim-vbpl-digest` (mục `bim_arch`), `ccba-maskara` (mục `software`); bỏ hardcode `<= 120 ngày` (dẫn về `/ccba-xia`).
   - `references/phase_boundaries.md`: đồng bộ cách diễn đạt ngưỡng `Smart Zone` theo `CONTEXT.md` (ngưỡng hiệu năng thực tế của model thay vì hằng số tĩnh `~150k`), và thêm 1 dòng dẫn chiếu tới `delegation_matrix.md` tại Mục 4 (`Subagent`).
   - `references/builtin_vs_ccba.md`: tổng quát hóa tiêu đề thành *"Lệnh Built-in của Host (VD: Antigravity / Claude Code / Cursor)"*, gỡ số version cứng của skill khác (`v8.3`, `OKF v2.4`, `15-Gate CI`), giữ `Close Calls` tập trung cho luồng lõi thay vì phình theo domain lẻ.
   - `SKILL.md:47`: diễn đạt rõ Chế độ C là *"Gọi `/ccba-ask wait-what` / `/ccba-ask giải thích ...`"* để khớp hoàn toàn với `disable-model-invocation: true`.

---

## 4. Tài liệu Tham chiếu & Citations (References & Citations)

### Nguồn sơ cấp đã kiểm chứng trong codebase
- [ccba-ask/SKILL.md](../../../.agents/skills/ccba-ask/SKILL.md) — L1–113 (`v1.4.0`, `3,733` LF tokens, `bundle: _core`, `scope: universal`, `disable-model-invocation: true`).
- [ccba-ask/references/phase_boundaries.md](../../../.agents/skills/ccba-ask/references/phase_boundaries.md) — L1–64 (cây quyết định 5 bậc, `Smart Zone ~150k` L26, nhánh Subagent L44–46).
- [ccba-ask/references/builtin_vs_ccba.md](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md) — L1–79 (đối chiếu 6 cặp built-in, 6 nhóm Close Calls, bảng Symptom → Fix, 4 Prompt Recipes).
- [ccba-ask/references/delegation_matrix.md](../../../.agents/skills/ccba-ask/references/delegation_matrix.md) — L1–39 (Ma trận ủy quyền 3 cấp, khóa `ADR-0035` / `ADR-0053`, fallback đa nền tảng L22).
- [ccba-ask/references/clarification_patterns.md](../../../.agents/skills/ccba-ask/references/clarification_patterns.md) — L1–43 (3 mẫu Chế độ C, luật đọc `SKILL.md` đích L24).
- [ccba-ask/references/brainstorm_templates.md](../../../.agents/skills/ccba-ask/references/brainstorm_templates.md) — L1–115 (tiêu đề cũ L1, Hybrid Rhythm 4 nhịp, ngoại lệ ghi Bước 5, Khung Cược Trước).
- [ccba-ask/resources/brainstorm_topics.yaml](../../../.agents/skills/ccba-ask/resources/brainstorm_topics.yaml) — L1–97 (4 chủ đề, 21 `required_skills`).
- [platform-loader/catalog.yaml](../../../.agents/skills/platform-loader/catalog.yaml) — 72 active skills, 7 nhóm bundle triển khai Spoke.
- [test_ccba_ask_contracts.py](../../../tests/governance/test_ccba_ask_contracts.py) — L1–124 (ratchet `<= 4013` tokens, top-9 skills, delegation locks, directory audit).
- [eval_ccba_ask.json](../../../.agents/skills/ccba-eval-gate/test_cases/eval_ccba_ask.json) — L1–148 (12 ca Tier-1 eval, 14 lệnh tham chiếu).
- [skill_validator.py](../../../packages/ccba-harness/src/ccba_harness/skill_validator.py) & [_skill_content_checks.py](../../../packages/ccba-harness/src/ccba_harness/_skill_content_checks.py) — `ALLOWED_HOST_COMMANDS` (L43–45), `validate_markdown_links_in_file` (L137), `audit_slash_commands_in_file` (L204).
- [AGENTS.md](../../../AGENTS.md), [CONTEXT.md](../../../CONTEXT.md), và [ccba-release-feature/SKILL.md](../../../.agents/skills/ccba-release-feature/SKILL.md) (xác nhận `TRIHT` L31 và `door-triage` L74/119/121/135).
- Bối cảnh thiết kế v1.4.0 & lịch sử active invariants (tệp runtime/nội bộ): `.md/scratch/pr_body_ccba_ask_v140.md`, `.md/knowledge/session_learnings.md`.

---

## 5. Câu hỏi chưa làm rõ (Unresolved Questions)

1. **Chính sách liên kết trên Spoke cho skill ngoài `_core` / `scope: hub`:** Trên Spoke phi phần mềm (ví dụ `BIM` chỉ đồng bộ `[_core, _bim]`), người dùng muốn `/ccba-ask/SKILL.md` (a) giữ relative link trên Hub nhưng thêm nhãn `[Hub]`/`[_software]` và chấp nhận link đó chỉ mở trên Hub, hay (b) thay các link ngoài `_core` sang dạng inline code `` `/ccba-...` `` để tránh 100% dead link cục bộ trên Spoke?
2. **Độ rộng phủ sóng của `test_ccba_ask_contracts.py`:** Có nên nới rộng hợp đồng từ danh sách tĩnh 9 skill sang kiểm tra theo thuộc tính (`tier: kernel` / `bundle: _core` quan trọng) hay giữ danh sách gọn theo dữ liệu telemetry thực tế định kỳ (ví dụ sau mỗi Wave lớn)?
3. **Ngưỡng `Smart Zone` chuẩn hóa:** `CONTEXT.md` đang ghi `< 120k tokens` trong khi `phase_boundaries.md` ghi `~150k tokens` — cần xác nhận nên thống nhất về `< 120k tokens` hay chuyển sang diễn đạt tương đối (*ngưỡng Smart Zone theo model hiện hành*) trên cả hai tệp.

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
