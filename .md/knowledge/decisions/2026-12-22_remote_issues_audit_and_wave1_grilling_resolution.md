# Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai: Chuẩn Hóa Remote Backlog & Wave 1 Governance (`#1119`)

> **Trạng thái:** `[COMPLETED — PR #1127 @ ef62e304; Issue #1119 CLOSED; Issues #1122–#1126 CREATED]` — Pre-Impl Peer Plan Audit (`4982c4eb` $\to$ `c29e9d67`, `grok-4.7-build`) **`APPROVE_PLAN`** (`Risk: 2`, `0` blocking); Post-Impl `code_review` (`afae8258`, `grok-4.7-build`) **`APPROVE`** (`Risk: 2`, `0` blocking, `0` advisory); `verify-patch --preset ci` `8/8 PASS`; TRIHT `12/12 PASS`; Hub CI `8/8 PASS`
> **Ngày chốt Grilling:** `2026-12-22`
> **Nhánh Grilling:** Nhánh A — Standard Stress-Test (`Q1`–`Q5`)
> **Base Commit:** `main @ 83cf9fac`
> **ADR-0061 Seam Audit Receipt:** `ccba-platform find-seam --in markdown --out validation_report --json` → `status: NO_MATCH`, `index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> **Phân loại Cổng (`HUB-ADR 0067`):** `ONE_WAY_DOOR` (`HUB_CONSTITUTION`: `AGENTS.md`, `.agents/AGENTS.md`)

---

## 1. Bối Cảnh & Kết Quả Kiểm Chứng Thực Tế (`Double-Pass Audit`)

Rà soát 5 open issues trên `vvChu/ccba-agent-platform` (`#1096`, `#1105`, `#1119`, `#1120`, `#1121`, `0` open PRs, `0` claims) cho thấy 3 issue mở ngày `2026-12-22` chứa hạng mục đã hoàn thành (`OBE`) từ PR `#1113`/`#1115`/`#1116` và số liệu lệch thực tế trên `main`:

- **`#1120` (Mục 2 — `13` legacy `# ccba:allow-raw-bypass` & `--strict-quarantine`):** **OBE 100%** sau PR `#1113` (`8330360a`). Chạy `scripts/governance/check_dependency_contracts.py --dry-run-quarantine` trả về `0` legacy bypass và `4` quarantine hợp lệ (`#1096`, hạn `2027-03-31`); `verifier.py:453` đã bật `--strict-quarantine` mặc định trên Hub. Duy nhất 1 dòng ngoài scope linter tại `packages/mdconverter/scripts/analyze_pdfs.py:23` đã được track tại `#1096`.
- **`#1119` (Mục 2b — `8` deprecated scripts trong `docs/research/scripts_audit_report.md`):** **OBE 100%** — cả 8 script cũ từ báo cáo tháng `07/2026` đều đã bị xóa; `scripts/` hiện có `145` non-test `.py` files.
- **`#1121` (Số liệu nền & PBT):** Đo thực tế trên `main`: `ccba-harness` có `247` symbols trong `__all__` (`43.773` LOC), `ccba-ooxml` có `81` symbols (`17.920` LOC), `scripts/ccba_platform_cli.py` dài `796/800` LOC, và tổng test suite là `3.362` test functions (`2.247` package + `1.115` platform/scripts). Hạ tầng `hypothesis` PBT cho `door_policy.py`, `peer_failover` và `sync_spoke` đã có từ PR `#1115` (`5bd8982b`).
- **`#1105`:** `packages/ccba-harness/src/ccba_harness/healing.py` (`533` LOC) chỉ là CI-loop self-healing; chưa có `FailureTraceBundle`, `LockedRegressionCase`, offline cassette replay hay `COND-01..06` → cần triển khai mới hoàn toàn.
- **`#1096`:** Cả 4 vị trí quarantine `pymupdf` (`formula_harvester.py:711`, `provenance.py:34`, `discovery.py:84`, `pipeline.py:32`) + `analyze_pdfs.py:23` còn nguyên; `ccba-pdf-prep/manipulation.py` dùng `pypdf` nên cần bổ sung seam `pymupdf`-backed mới trong `ccba-pdf-prep`.

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q5`)

| Câu hỏi | Quyết định đã duyệt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Chiến lược tổng thể)** | Chuẩn hóa Backlog trên GitHub cho cả 5 issues trước, sau đó triển khai **Wave 1 (`#1119`)** làm mốc đầu tiên; tiếp nối `#1105` → `#1096` + Ollama → `#1120` (Skills) → sub-issues `#1121`. | Wave 1 giá trị cao, rủi ro thấp, mở đường governance sạch cho các sóng sau. |
| **Q2 (Ép cân `AGENTS.md`)** | Ép đồng bộ cả `AGENTS.md` (`9.511` chars) và `.agents/AGENTS.md` (`9.534` chars) xuống **`<= 3.000` ký tự**, giữ 2 heading cấp 2 (`## Core Invariants`, `## Progressive Disclosure`). Xóa chi tiết regex/AST/CLI đã có linter/Layer 2 cover. Chuyển 2 literal-prose tests (`tests/governance/test_skill_scaffolding_and_gpi.py:881-903` và `tests/test_agent_execution_guardrails.py:58-79`) sang kiểm tra mỏ neo ngữ nghĩa. Khóa trần `<= 3.000` chars trong `tests/governance/test_rule_invariants.py` và bộ validator tài liệu (`scripts/governance/`). | Bảo toàn 100% tương thích Non-Destructive Merge của `sync_spoke.py` và tránh trói cứng văn xuôi dài. |
| **Q3 (ADR `SUPERSEDED` & Doc Drift)** | Gắn `SUPERSEDED`/`DEPRECATED` bảo thủ cho **5 ADR bị thay thế hoàn toàn**: `0003` (`DEPRECATED`), `0008` (→ `0041`/`0060`), `0009` (→ `0051`/`0062`), `0025` (→ `0029`/`0055`), `0038` (→ `0049`). Nâng cấp `scripts/sync_hub_adr_matrix.py` tách 2 tiểu mục **Active ADRs** vs **Superseded / Historical ADRs** dưới heading hiện hữu. Sửa drift tại `CONTEXT.md`, `README.md`, và `.agents/skills/bigbim-vbpl-digest/SKILL.md` (theo `RULE-3.1`: `135/2025/QH15`, `206/207/217/2026/NĐ-CP`, `<= 180` chars) rồi chạy 3 bộ biên dịch (`compile_catalog.py`, `compile_skills_docs.py --write`, `sync_hub_adr_matrix.py`). | Giữ tương thích 100% với `tests/governance/test_sync_adr_matrix.py` và xóa sạch drift cửa ngõ. |
| **Q4 (Per-Probe Non-Regression)** | Áp dụng cơ chế 2 tầng: (1) Deterministic Per-Probe Suite (`@pytest.mark.parametrize`) trong `tests/governance/test_rule_invariants.py` kiểm chứng độc lập từng bất biến giữ lại trên cả 2 file `AGENTS.md`, sự tồn tại thực của tài liệu Layer 2 / linter tương ứng, và trần `<= 3.000` chars; (2) Independent Outside Check qua Peer Audit (`ccba-peer`). Không chạy multi-replicate live LLM A/B ở Wave 1. | Tốc độ `< 2.0s` trên CI, chi phí tối ưu, dành ngân sách ablation cho Wave 2 (`#1120`). |
| **Q5 (Chuẩn hóa Backlog GitHub)** | Bảo toàn lịch sử bằng comment + tách sub-issue: (1) Comment chốt scope `#1119` (bỏ 8 scripts OBE); (2) Comment `#1120` bỏ Mục 2 OBE, đổi Mục 1 sang 2 bước (*Static/GPI Hygiene* → *Targeted A/B*), tách Mục 3 (**Tier 4 Ollama**) thành 1 issue mới; (3) Giữ `#1121` làm Parent Tracking Issue (comment hiệu chỉnh số liệu thực tế) và tạo **4 sub-issues độc lập** (`3A` Namespace Facade, `3B` Implicit Invariants & PBT, `3C` Modularize `ccba_platform_cli.py`, `3D` Test Audit & 4 CI Health Metrics); (4) Comment kỹ thuật ngắn chốt seam boundary cho `#1105` và `#1096`. | Tránh Mega-Epic, bảo toàn dấu vết phê duyệt gốc, đảm bảo mỗi PR tiếp theo đạt chuẩn Atomic Micro-PR. |

---

## 3. Kế Hoạch Triển Khai Đợt 1 (Chờ Peer Plan Audit & Xác Nhận `proceed`)

### Pha A — Chuẩn Hóa Backlog Trên Remote Repo (`vvChu/ccba-agent-platform`)
- Thực hiện qua `gh issue comment` và `gh issue create` (kiểm tra idempotency remote trước khi tạo issue mới theo quy tắc Remote Mutation Idempotency):
  1. Comment chuẩn hóa trên `#1119`, `#1120`, `#1121`, `#1105`, `#1096`.
  2. Tạo 1 issue tách riêng cho **Tier 4 Local Ollama audit (`ccba-ai`)** (liên kết `Refs #1120`).
  3. Tạo 4 sub-issues dưới parent `#1121`: `(3A)` Namespace Facade `ccba-harness`/`ccba-ooxml`, `(3B)` Implicit Invariants & PBT (`check_dependency_contracts.py` & `ccba-maskara`), `(3C)` Modularize `ccba_platform_cli.py` & hợp nhất `scripts/`, `(3D)` Test suite audit & 4 CI health metrics.

### Pha B — Triển Khai Atomic PR Wave 1 (`#1119`, nhánh `refactor/wave1-governance-cleanup`)
1. **Ép cân Layer 1 Constitution (`AGENTS.md` & `.agents/AGENTS.md`):**
   - Nén đồng bộ cả 2 file xuống `<= 3.000` ký tự (mục tiêu `~2.400–2.850` chars), giữ nguyên 2 heading cấp 2 (`## Core Invariants`, `## Progressive Disclosure`) và **đóng băng 100% tiêu đề in đậm (`**...**`)** của tất cả các bullet giữ lại (chỉ rút gọn phần thân sau dấu `:`) để bảo toàn deduplication qua `normalize_invariant_key()` (`scripts/spoke/sync/graduation.py:56-69,114-117`) (`COND-INVARIANT-KEYS`).
   - Bổ sung chốt chặn `MAX_AGENTS_MD_CHARS = 3000` **chỉ áp dụng cho Hub root `AGENTS.md` và Hub `.agents/AGENTS.md`** (`is_hub` guard: `(project_root / "packages" / "ccba-harness").is_dir()` và `(project_root / "AGENTS.md").is_file()`, tránh false-fail trên Spoke theo `COND-SPOKE-BUDGET`) vào `tests/governance/test_rule_invariants.py` (kèm Deterministic Per-Probe Suite `@pytest.mark.parametrize`) và stat trực tiếp 2 đường dẫn Hub này trong `scripts/governance/cli.py:run_docs_validation_cli` (`COND-CLI-EXPLICIT-STAT`, vì vòng lặp `cli.py:108-125` vốn bỏ qua root `AGENTS.md` và `.agents/AGENTS.md`).
   - Thêm `RETIRED_HUB_INVARIANT_KEYS` (2 key `L20`/`L21` đã chuyển sang linter, so sánh sau `normalize_invariant_key()` tại `scripts/spoke/sync/graduation.py:65-69,114-117`) kèm unit test phủ cả biến thể có và không có hậu tố `(ADR-0061)`.
2. **Xóa tài sản chết (`Zero-Regret Deletion`) & đồng bộ marker kiến trúc (`COND-ARCH-MARKER`):**
   - Xóa toàn bộ `68` tệp `.agents/workflows/*.md.bak` (Git history lưu đầy đủ).
   - Chạy `python scripts/update_arch_stats.py` để cập nhật marker `ARCHIVED_WORKFLOW_COUNT` trong `README.md:36` (`68 -> 0`) tránh lỗi `drift_auditor.check_marker_drift` (`scripts/governance/drift_auditor.py:153-163`), và cập nhật văn xuôi `*.md.bak` tại `README.md:36,90` và `CONTEXT.md:143`.
3. **Chuẩn hóa vòng đời ADR (`COND-ADR-0025`):**
   - Gắn dòng `* **Status:** ...` ngay đầu 5 tệp ADR (`0003`: `DEPRECATED`; `0008`: `SUPERSEDED by HUB-ADR 0041, HUB-ADR 0060`; `0009`: `SUPERSEDED by HUB-ADR 0051, HUB-ADR 0062`; `0025`: thay dòng `Status: Approved` tại `:4` bằng `* **Status:** SUPERSEDED by HUB-ADR 0029, HUB-ADR 0055` để tránh rơi vào nhánh `DEPRECATED` từ `:16`; `0038`: `SUPERSEDED by HUB-ADR 0049`).
   - Cập nhật `scripts/sync_hub_adr_matrix.py:320-349` giữ nguyên H2 `## 📑 Danh Mục Quyết Định Kiến Trúc ({first_num} — {last_num})` và cell `⚠️ SUPERSEDED`, tách 2 tiểu mục H3 `### ✅ Active ADRs` vs `### ⚠️ Superseded / Historical ADRs`, giữ xanh `tests/governance/test_sync_adr_matrix.py:224-227`.
4. **Sửa Doc Drift & Tái biên dịch SSOT (`COND-TAXONOMY-175`):**
   - Cập nhật `CONTEXT.md` (`77 Active Skills`, `62 SharePoint Lists / 710 Columns`, `OKF v2.4`), `README.md` (`OKF v2.4`), và `.agents/skills/bigbim-vbpl-digest/SKILL.md:3,67` (cập nhật `description` theo `RULE-3.1`: `135/2025/QH15`, `206/207/217/2026/NĐ-CP`, `<= 180` chars, giữ `Không dùng cho...`, đồng thời giữ alias chuyển tiếp `NĐ 175` trong `Trigger Keywords` để không làm gãy định tuyến câu hỏi cũ; xác nhận `0` pin `covered_sha256` trong `verify-*`).
   - Chạy đủ bộ biên dịch: `compile_catalog.py`, `compile_skills_docs.py --write`, `sync_hub_adr_matrix.py`, `update_arch_stats.py`.
5. **Cổng Xác Minh Bắt Buộc (`ADR-0058` / `HUB-ADR 0067`):**
   - Chạy `python -m ccba_harness verify-patch --preset ci` (exit `0`), `python scripts/validate_docs.py . --src scripts,packages --changed`, `python scripts/validate_skills.py --file .agents/skills/bigbim-vbpl-digest/SKILL.md --enforce-gpi`, và `pytest tests/governance/ tests/test_agent_execution_guardrails.py scripts/tests/test_spoke_sync_modules.py` (bao gồm `tests/governance/test_skill_taxonomy_and_gates.py:299-304`).
   - Chạy Post-Impl `code_review` (phiên gốc mới `resume_session_id: "new"`, hội tụ `blocking == 0`) và `ccba-harness door-triage ... --enforce-tradeoff-card --require-post-impl-review` kèm bảng đối chiếu byte/char trước–sau trước khi merge PR.

---

## 3.5. Nhật Ký Đối Soát Peer Plan Audit (`Pass 1: 4982c4eb` — `grok-4.7-build`)

| Condition ID | Mức độ | Phân loại §20.3 | Bằng chứng mã nguồn (`file:line`) & Cách xử lý |
| :--- | :---: | :---: | :--- |
| `COND-ARCH-MARKER` | Blocking | `[ADOPT_AS_IS]` | `scripts/scaffolding/arch_stats.py:45,56`, `scripts/governance/drift_auditor.py:153-163`, `README.md:36,90`, `CONTEXT.md:143`: thêm `python scripts/update_arch_stats.py` và cập nhật prose `*.md.bak`. |
| `COND-SPOKE-BUDGET` | Blocking | `[ADOPT_AS_IS]` | `scripts/governance/coordinator.py:94-109`, `scripts/spoke/sync/coordinator.py:707-708,1039-1040`: giới hạn check `MAX_AGENTS_MD_CHARS = 3000` chỉ chạy trên Hub root `AGENTS.md` và Hub `.agents/AGENTS.md`. |
| `COND-INVARIANT-KEYS` | Blocking | `[ADOPT_AS_IS]` | `scripts/spoke/sync/graduation.py:56-69,114-117`: đóng băng 100% bold title của các invariant giữ lại, chỉ rút gọn phần sau `:`; thêm `RETIRED_HUB_INVARIANT_KEYS` cho 2 key `L20`/`L21` để Spokes tự dọn sạch khi sync. |
| `COND-ADR-0025` | Blocking | `[ADOPT_AS_IS]` | `docs/adr/0025-ai-gateway-client-configuration-standardization.md:4,16`, `scripts/sync_hub_adr_matrix.py:108-122`, `tests/governance/test_sync_adr_matrix.py:224-227`: thay `:4` thành `* **Status:** SUPERSEDED by HUB-ADR 0029, HUB-ADR 0055`, giữ H2 `Danh Mục Quyết Định Kiến Trúc` và cell `⚠️ SUPERSEDED`. |
| `COND-TAXONOMY-175` | Advisory | `[ADOPT_AS_IS]` | `tests/governance/test_skill_taxonomy_and_gates.py:299-304` + grep `verify-*` (`0` pin `covered_sha256`): chạy lại test taxonomy và giữ `NĐ 175` làm alias chuyển tiếp ở `:67`. |
| `COND-CLI-EXPLICIT-STAT` *(Pass 2: `c29e9d67`)* | Advisory | `[ADOPT_AS_IS]` | `scripts/governance/cli.py:108-125` bỏ qua `.agents/AGENTS.md` & root `AGENTS.md` trong vòng quét → stat trực tiếp 2 đường dẫn Hub trong `run_docs_validation_cli`; so sánh `RETIRED_HUB_INVARIANT_KEYS` sau `normalize_invariant_key()` (`graduation.py:65-69`) kèm test cả 2 biến thể có/không có `(ADR-0061)`. |

---

## 4. Tradeoff Card Dự Kiến (`HUB-ADR 0067`)

- **Core Invariant:** Giữ nguyên 100% bất biến thể chế Layer 1 trên cả `AGENTS.md` và `.agents/AGENTS.md` trong ngưỡng `<= 3.000` ký tự, bảo toàn Non-Destructive Section Merge cho `sync_spoke.py`, và cưỡng chế tự động bằng Deterministic Per-Probe Suite + `validate_docs.py`.
- **Invalidation Condition:** Rollback hoặc khôi phục bất biến nếu bất kỳ probe độc lập nào sụt, nếu `sync_spoke.py` gặp lỗi merge trên Spokes, hoặc nếu kiểm toán thực tế cho thấy Agent bỏ sót quy tắc vì thiếu mỏ neo ở Layer 1.
- **Git Hunk Reference:** `AGENTS.md:L1-L23`, `.agents/AGENTS.md:L1-L23`, `scripts/governance/cli.py:L18-L41`, `scripts/spoke/sync/graduation.py:L55-L61`, `scripts/sync_hub_adr_matrix.py:L315-L353`, `tests/governance/test_rule_invariants.py:L152-L309`.

---

## 5. Bảng Đối Chiếu Kích Thước Tài Liệu Trước / Sau (Wave 1 `#1119`)

| Tệp tài liệu | Trước (`origin/main`) | Sau (Wave 1) | Chênh lệch |
| :--- | ---: | ---: | ---: |
| `AGENTS.md` | `9,511` chars (`10,359 B`) | `2,678` chars (`2,683 B`) | **`-6,833` chars (`-71.8%`)** |
| `.agents/AGENTS.md` | `9,534` chars (`10,382 B`) | `2,705` chars (`2,710 B`) | **`-6,829` chars (`-71.6%`)** |
| `.agents/workflows/*.md.bak` | `68` files | `0` files | **`-68` files (`-100%`)** |
| `CONTEXT.md` | `43,791` chars (`50,966 B`) | `43,819` chars (`50,993 B`) | `+28` chars (`+0.1%`) |
| `README.md` | `20,955` chars (`24,246 B`) | `20,980` chars (`24,276 B`) | `+25` chars (`+0.1%`) |
| `docs/adr/README.md` | `10,319` chars (`10,683 B`) | `10,449` chars (`10,837 B`) | `+130` chars (`+1.3%`) |
| `.agents/skills/bigbim-vbpl-digest/SKILL.md` | `5,905` chars (`7,013 B`) | `6,049` chars (`7,164 B`) | `+144` chars (`+2.4%`) |
| `docs/skills/INDEX.md` | `16,363` chars (`18,165 B`) | `16,363` chars (`18,163 B`) | `0` chars (`0.0%`) |
