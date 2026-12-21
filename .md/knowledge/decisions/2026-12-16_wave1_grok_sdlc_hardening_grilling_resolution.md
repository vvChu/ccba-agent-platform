# Quyết Định `/ccba-grilling` (`Q1`–`Q5`) — Wave 1 Grok SDLC Hardening: Khép Vòng ADR-0067 Trên CI & Dọn Suppression Virus

> **Ngày chốt:** 2026-12-16  
> **Trạng thái:** `[COMPLETED — PR #1095 @ f6924a5b, PR #1113 @ 8330360a; Issue #1096 OPEN]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`2` Atomic Micro-PRs tuần tự: chạm `.github/workflows/pr-verifier.yml` (`HUB_CONSTITUTION`) + `packages/*/src`, `verifier.py`, `scripts/governance/check_dependency_contracts.py`, `docs/adr/0061-*.md`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query 1 (`--in pdf --out text`): `MATCH` → `pdf_preprocessor.v1` (`ccba_pdf_prep:PDFProcessingPipeline`, cấm `fitz`, `pymupdf`)
> - Query 2 (`--in prompt --out chat_completion`): `MATCH` → `ai_chat.v1` (`ccba_ai:ai`)

---

## 1. Bối Cảnh & Bằng Chứng Thực Đo (`[đo thực tế]`)

Đối chiếu codebase `ccba-agent-platform` theo 4 bài học trong *Reinventing the SDLC around superintelligence* (Grok Build, 14/12/2026):

1. **Lệch pha `ADR-0067` trong CI ([pr-verifier.yml](../../../.github/workflows/pr-verifier.yml)):**
   - Workflow hiện chạy 3 phân loại song song: bash `DANGER_LEVEL`, bash `IS_TWO_WAY_DOOR`, và `ccba-harness door-triage` (`#L131-L140`), nhưng bước chặn cuối `Enforce Danger Triage Gate` (`#L293-L314`) vẫn bám `DANGER_LEVEL` (`LOW`-danger fail `verify-patch` vẫn `exit 0`).
   - Thiếu `concurrency` group cho cùng PR, thiếu `if: always()` trên gate cuối, script JS dùng `|| "0"` (`#L205-L206`), truyền `$CHANGED_FILES` unquoted (`#L67,#L131`), và chưa thu hồi `APPROVE` cũ của bot khi PR leo thang tầng sau khi push/edit.
   - `ccba-harness door-triage` đã có sẵn `--enforce-tradeoff-card --pr-body-file` ([architecture.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py#L296-L299)) và `evaluate_backpressure_queue` ([backpressure.py](../../../packages/ccba-harness/src/ccba_harness/backpressure.py#L158-L202)) nhưng chưa được nối vào `pr-verifier.yml`.
   - `pull_request.types` (`#L5`) thiếu `edited`, nên sửa PR body để bổ sung `Tradeoff Card` sẽ không tự chạy lại workflow.
2. **Suppression Virus trong `packages/*/src` (`434` files, phạm vi quét của `check_dependency_contracts.py:640-651`):**
   - `5` chỗ `# ccba:allow-raw-bypass` (`pymupdf`) trong `packages/*/src`: [gemini.py](../../../packages/mdconverter/src/mdconverter/core/gemini.py#L295) chỉ đếm trang (trả `int | None`, không raise) trong khi `mdconverter` đã phụ thuộc `ccba-pdf-prep` ([pyproject.toml](../../../packages/mdconverter/pyproject.toml#L29)) và `ccba_pdf_prep` đã export `get_pdf_page_count` ([`__init__.py`](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/__init__.py#L35)); `4` chỗ low-level `pymupdf` còn lại nằm ở `ccba-legal-intel` (`formula_harvester.py:711`, `provenance.py:34`) và `ccba-qc-core` (`discovery.py:84`, `pipeline.py:32` kèm `# noqa: TID251`). Lưu ý thêm `1` chỗ thứ 6 nằm ngoài scope quét tại [analyze_pdfs.py](../../../packages/mdconverter/scripts/analyze_pdfs.py#L23).
   - Xác minh trực tiếp `extract_text_from_pdf` ([manipulation.py](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/manipulation.py#L193-L226)): hàm trích toàn bộ trang qua `pypdf` thành `1` chuỗi phẳng (`"\n".join(text_parts)`), **không** phân trang và **không** có `search_limit`, nên không thể thay trực tiếp `find_index_pages` ([discovery.py](../../../packages/ccba-qc-core/src/ccba_qc_core/discovery.py#L81-L101)) nếu không mở rộng Public API `ccba_pdf_prep`.
   - `scripts/governance/check_dependency_contracts.py` đã có cờ `--strict-quarantine` (`#L737`), fail-closed `CatalogSnapshotMissing` khi thiếu Hub snapshot (`#L88-L102`), nên chỉ được bật trong `_resolve_ci_preset_commands` ([verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L433)) khi **`is_hub` là `True`**.
   - `10` chỗ raw model default lỗi thời: [core.py](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/core.py#L100-L282) (`5` chỗ `"qwen-local-primary"` / `"gemini-3.7-flash"` — caller chính `mdconverter/core/pipeline.py:444-475` đi qua `GatewayProvider` → `ccba_ai.AsyncAIClient` hỗ trợ virtual tier alias), [semantic.py](../../../packages/ccba-harness/src/ccba_harness/evals/scorers/semantic.py#L27) (`"gemini-3.7-flash"` đi qua `ccba_ai.async_ai`), [streamer.py](../../../packages/ccba-harness/src/ccba_harness/streamer.py#L132-L320) & [telemetry.py](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L162-L437) (`4` chỗ `"gemini-pro"`).
   - `8` đường dẫn ổ đĩa cá nhân (`D:/GitHubProjects/...`, `C:/GitHubProjects/...`) tại [_registry_discovery.py](../../../packages/ccba-legal-intel/src/ccba_legal/_registry_discovery.py#L81-L132), [engine.py](../../../packages/ccba-legal-intel/src/ccba_legal/engine.py#L176-L177), và [sync/engine.py](../../../packages/ccba-legal-intel/src/ccba_legal/sync/engine.py#L205-L206).

---

## 2. Biên Bản Quyết Định (`Q1`–`Q5`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Phạm vi)** | Tập trung **Wave 1**: (A) Khép vòng ADR-0067 trên CI (`pr-verifier.yml`) + (B) Dọn 3 ổ Suppression Virus trọng tâm; tách **Wave 2** (Rule Ablation trên `session_learnings.md`/`docs/rules/` + `hypothesis` Property-Based Testing cho `door_policy`, `peer`, `sync_spoke`) sang đợt sau | Giữ Wave 1 không thêm dependency mới, tập trung giá trị cao và giới hạn blast radius từng Micro-PR |
| **Q2 (Ma trận CI 3 tầng)** | Hợp nhất [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml) về **1 nguồn sự thật `door-triage`**, bỏ bash `DANGER_LEVEL` & `IS_TWO_WAY_DOOR`: (1) `ONE_WAY_DOOR` chạy `verify-patch --preset ci` + `--enforce-tradeoff-card --pr-body-file` (thêm `edited` vào `pull_request.types`), hard-block `exit 1`; (2) `PAVED_ROAD` chạy `verify-patch --preset code`, hard-block `exit 1` nếu fail (`VERIFY_EXIT != 0` hoặc `MASKARA_EXIT != 0`), khi xanh gắn `paved-road` và Bot Auto-Approve **chỉ khi `!sampled_for_audit`** (`sampled_for_audit == true` gắn `sample-audit` & không auto-approve); (3) `TWO_WAY_DOOR` giữ fast path (`two-way-door` + Bot Auto-Approve). Thêm `concurrency`, `if: always()`, parse exit code chặt (thiếu/rỗng → `1`), và tự dismiss `APPROVE` cũ của bot khi lượt hiện tại không auto-approve | Xóa lệch pha giữa `DANGER_LEVEL` cũ với ADR-0067, thực thi đúng ADR-0058 và chặn race/stale-approval |
| **Q3 (Backpressure CI)** | Gắn nhãn đồng bộ cả 3 tầng (`two-way-door`, `paved-road`, `one-way-door`, và `sample-audit`), paginate toàn bộ PR mở mang nhãn `one-way-door`, tính `age_hours` từ `created_at` UTC, loại trừ PR hiện tại, và gọi `evaluate_backpressure_queue` (`is_existing_pr_update` cho `synchronize`/`edited`, `is_hotfix` cho `hotfix/*`) để hiển thị **Soft Advisory warning banner** (nếu API lỗi/rate-limit hiện banner `Unavailable`, không giả lập queue rỗng) | Đúng hợp đồng `backpressure.py:158-202` và tránh `updated_at` / thiếu trang làm sai tuổi hàng đợi |
| **Q4 (Dọn Suppression)** | Dọn đúng **3 ổ virus**: (1) thay `pymupdf` trong `mdconverter/core/gemini.py` bằng `ccba_pdf_prep.get_pdf_page_count` (giữ trả `None` khi lỗi); chuyển 4 điểm `pymupdf` low-level trong `packages/*/src` sang `# ccba:quarantine seam_id=pdf_preprocessor.v1 reason=seam_capability_gap until=2027-03-31 issue=...` (cùng commit sửa `ADR-0061:76-80` & `VALID_QUARANTINE_REASONS` thêm `seam_capability_gap`, tạo Issue trước); chỉ bật `check_dependency_contracts.py --strict-quarantine` trong `_resolve_ci_preset_commands` **khi `is_hub` là `True`** (`verifier.py:433`); (2) đổi 10 raw model default sang `"tier-local"` / `"tier-fast"` (giữ `ccba-pdf-prep` sạch `import ccba_ai`, chỉ dùng cho caller qua AI Gateway) hoặc `"unknown"` (telemetry fallback) kèm cập nhật tests; (3) xóa 8 đường dẫn cá nhân `C:/D:/GitHubProjects/...` trong `ccba-legal-intel`. Ghi nhận site thứ 6 `packages/mdconverter/scripts/analyze_pdfs.py:23` vào tracking issue. Giữ nguyên Nhóm 4 | Diệt đúng các mẫu miễn trừ lây nhiễm, giữ an toàn Spoke (`is_hub` guard) và giữ Leaf Foundation Purity |
| **Q5 (Cắt lát PR & Audit)** | Cắt Wave 1 thành **2 Atomic Micro-PRs tuần tự**: **PR 1** (`ci/adr-0067-pr-verifier-gate`) → **PR 2** (`refactor/prune-suppression-virus-strict-quarantine`, tạo 1 GitHub Issue tracking 4 điểm `src` + `analyze_pdfs.py` hạn `2027-03-31`). Gửi Peer Plan Audit qua `ccba-peer` và chờ `proceed` trước khi sửa mã | Tách rủi ro CI workflow khỏi refactor đa package, bảo đảm từng lát nhỏ, dễ kiểm định và rollback |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Cập Nhật Sau Peer Pass 1)

### PR 1: `ci/adr-0067-pr-verifier-gate`
1. **Cập nhật [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml):**
   - Thêm `edited` vào `on.pull_request.types` và cấu hình `concurrency: { group: pr-verifier-${{ github.event.pull_request.number }}, cancel-in-progress: true }`.
   - Loại bỏ khối bash `DANGER_LEVEL` và `IS_TWO_WAY_DOOR`. Ghi PR body từ `env: PR_BODY: ${{ github.event.pull_request.body }}` ra `.reports/pr_body.md` qua Python.
   - Đọc danh sách file thay đổi bằng `git diff -z --name-only "$BASE_REF"...HEAD` trong **1 lệnh Python duy nhất** truyền vào `python -m ccba_harness door-triage --logic-loc "$TOTAL_LOC" --pr-number ... --repo ... --enforce-tradeoff-card --pr-body-file .reports/pr_body.md --json -- ... > .reports/door_triage.json` (tuyệt đối không dùng `xargs` chia batch) và truyền thẳng mã thoát của `door-triage` ra `door_exit`.
   - Chọn preset `verify-patch`: `ci` nếu `DOOR_TYPE == "ONE_WAY_DOOR"`, `code` nếu `PAVED_ROAD` hoặc `TWO_WAY_DOOR`.
   - Bước `Post PR Comment & Diagnostic Summary` (`if: always()`):
     - Dùng `github.paginate` cho `listComments` (tránh lặp comment khi thread > 100 comments) và `pulls.list` tìm PR mở nhãn `one-way-door` (tính `age_hours` từ `created_at` UTC, bỏ qua PR hiện tại, gọi `evaluate_backpressure_queue` qua JSON; nếu API lỗi thì hiển thị banner `Backpressure Queue: Unavailable`).
     - Gắn nhãn độc quyền theo `DOOR_TYPE` (`two-way-door` / `paved-road` / `one-way-door`) + `sample-audit`.
     - Kiểm tra chính xác chuỗi env `=== "0"` cho `MASKARA_EXIT`, `DOOR_EXIT`, `VERIFY_EXIT` (không dùng `|| "0"` và không dùng `parseInt` vì `parseInt("0abc")` trả `0`). Nếu đạt auto-approve (`MASKARA_EXIT === "0" && DOOR_EXIT === "0" && VERIFY_EXIT === "0"` và `TWO_WAY_DOOR` hoặc `PAVED_ROAD && !sampledForAudit`) → `createReview(APPROVE)`; ngược lại → tìm & `dismissReview` các `APPROVE` trước đó của bot (`github-actions[bot]`) để không để lại approval cũ sau khi PR leo tầng. Bọc `try/catch` cảnh báo cho fork PR token read-only.
   - Bước Gate cuối dùng **`if: always()`**: validate `MASKARA_EXIT`, `DOOR_EXIT`, `VERIFY_EXIT` đều bằng chuỗi chính xác `"0"`, mọi trường hợp rỗng/thiếu/khác `"0"` đều `exit 1`.
2. **Contract tests:** Thêm `tests/governance/test_pr_verifier_workflow.py` kiểm tra YAML [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml) (`concurrency`, `edited`, `git diff -z` 1 lần gọi, `--enforce-tradeoff-card`, không còn `DANGER_LEVEL`, `if: always()` gate fail-closed, `dismissReview`, `backpressure` dùng `created_at` + pagination).

### PR 2: `refactor/prune-suppression-virus-strict-quarantine`
1. **Tạo 1 GitHub Issue** theo dõi `4` điểm quarantine `pymupdf` low-level trong `packages/*/src` (kèm ghi nhận điểm thứ 6 tại `packages/mdconverter/scripts/analyze_pdfs.py:23`), hạn `2027-03-31`, lấy URL khớp `ISSUE_URL_PATTERN`.
2. **Governance quarantine reason & Hub-only CI gate:**
   - Cập nhật [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md#L76-L80) và `VALID_QUARANTINE_REASONS` trong [check_dependency_contracts.py](../../../scripts/governance/check_dependency_contracts.py#L60-L65) để hợp thức hóa lý do thứ 5 `seam_capability_gap` (cho thao tác chưa có public seam tương ứng, có issue & `until`).
   - Trong `_resolve_ci_preset_commands` ([verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L433-L450)), **chỉ khi `is_hub` là `True`**, thêm `f"{python_exec} scripts/governance/check_dependency_contracts.py --strict-quarantine"`. Cập nhật [test_verify_patch.py](../../../packages/ccba-harness/tests/test_verify_patch.py#L318-L324) (giữ snapshot `any(...)`, bổ sung fixture tường minh `is_hub=False` vắng `--strict-quarantine` và `is_hub=True` có `--strict-quarantine`) + đồng bộ `covered_sha256` trong `packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md`.
3. **Xóa 5 `# ccba:allow-raw-bypass` trong `packages/*/src` (cùng 1 commit với `--strict-quarantine`):**
   - Thay `import pymupdf` trong [gemini.py](../../../packages/mdconverter/src/mdconverter/core/gemini.py#L291-L303) bằng `from ccba_pdf_prep import get_pdf_page_count` bọc `try/except Exception: return None` để bảo toàn hành vi `int | None`.
   - Chuyển `4` điểm `pymupdf` low-level (`formula_harvester.py:711`, `provenance.py:34`, `discovery.py:84`, `pipeline.py:32` — giữ `# noqa: TID251` trên `ccba-qc-core`) sang `# ccba:quarantine seam_id=pdf_preprocessor.v1 reason=seam_capability_gap until=2027-03-31 issue=https://github.com/vvChu/ccba-agent-platform/issues/<N>`.
4. **Dọn 10 raw model defaults & 8 đường dẫn cá nhân + tests:**
   - [core.py](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/core.py#L100-L282): `"qwen-local-primary"` → `"tier-local"`, `"gemini-3.7-flash"` → `"tier-fast"`.
   - [semantic.py](../../../packages/ccba-harness/src/ccba_harness/evals/scorers/semantic.py#L27): `"gemini-3.7-flash"` → `"tier-fast"`.
   - [streamer.py](../../../packages/ccba-harness/src/ccba_harness/streamer.py#L132-L320) & [telemetry.py](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L162-L437): `"gemini-pro"` → `"unknown"`.
   - Xóa 8 nhánh `D:/GitHubProjects/...` & `C:/GitHubProjects/...` trong `ccba-legal-intel` (`_registry_discovery.py`, `engine.py`, `sync/engine.py`).
   - Cập nhật assertions/fixtures ở `packages/ccba-pdf-prep/tests/test_pipeline.py:41`, `packages/ccba-harness/tests/`, `tests/governance/test_telemetry_dashboard.py:67`, `tests/governance/test_telemetry_streamer.py:113,151,205`.

### Kiểm Chứng Bắt Buộc Sau Mỗi PR (Trước Merge)
- `.venv/bin/python -m ccba_harness verify-patch --preset ci`
- `.venv/bin/python scripts/governance/check_dependency_contracts.py --strict-quarantine`
- `.venv/bin/python scripts/governance/check_hardcoded_parameters.py --dir packages/`
- Post-Impl `code_review` (`resume_session_id: "new"`) qua `ccba-peer` tới `blocking == 0` + `ccba-harness door-triage ... --require-post-impl-review`.

---

## 4. Kết Quả Peer Plan Audit (`ccba-peer`)

### Pass 1 (`audit_plan`, `session_id: 03ff7392-67ac-408b-ba1b-eab8d2cf6b60`, `grok-4.7-build`, `\$0.6614`) — `REVISE_PLAN` (`6` blocking, `1` advisory)

| ID | Triage (`§20.3`) | Bằng chứng `file:line` & Xử lý trong Kế hoạch |
| :--- | :--- | :--- |
| `COND-CI-RACE` | `[ADOPT_AS_IS]` | `pr-verifier.yml:205-206, 267-313` dùng `\|\| "0"` & thiếu `concurrency` / `if: always()` / `dismissReview` → Bổ sung `concurrency`, `if: always()`, strict exit check, auto-dismiss `APPROVE` cũ khi không auto-approve, bọc fork errors |
| `COND-CI-FILES` | `[ADOPT_AS_IS]` | `architecture.py:292`, `pr-verifier.yml:60,131`, `door_policy.py:419` → Truyền trọn danh sách `git diff -z` trong 1 tiến trình Python `door-triage -- ...`, bỏ `xargs` |
| `COND-BP-CONTRACT` | `[ADOPT_AS_IS]` | `backpressure.py:158-202` → Paginate `pulls.list`, tính tuổi từ `created_at` UTC, trừ PR hiện tại, lỗi API hiện banner `Unavailable` (không dùng `[]`) |
| `COND-QUARANTINE-CONTRACT` | `[ADOPT_ADAPTED]` | Đã kiểm chứng `manipulation.py:193-226`: `extract_text_from_pdf` trả `1` chuỗi phẳng toàn tài liệu không ranh giới trang hay `search_limit`, không thay được `discovery.find_index_pages` (`discovery.py:81-101`, `list[int]`, `search_limit=15`). Giữ `4` điểm quarantine `src` (đều mở rộng `ADR-0061:76-80` + `VALID_QUARANTINE_REASONS` trong PR 2), bọc `None`-on-error cho `gemini._get_pdf_page_count` (`gemini.py:291-303` vs `core.py:318-340`), tạo Issue trước khi đặt marker |
| `COND-HUB-GUARD` | `[ADOPT_AS_IS]` | `verifier.py:433`, `check_dependency_contracts.py:88-102` → Ghi rõ chỉ bật `--strict-quarantine` khi `is_hub` là `True` trong cả bảng Q4 lẫn Section 3; giữ nguyên nhánh non-Hub trong `test_verify_patch.py:318-324` |
| `COND-MODEL-ALIAS` | `[ADOPT_AS_IS]` | Đã kiểm chứng `pipeline.py:444-475` → `providers/gemini.py:21-44` (`ccba_ai.AsyncAIClient`) và `semantic.py:286-288` (`ccba_ai.async_ai`) đều qua AI Gateway nhận `"tier-local"` / `"tier-fast"`; giữ `ccba_pdf_prep` không `import ccba_ai`; cập nhật tường minh các test fixtures (`test_pipeline.py:41`, `test_telemetry*.py`) |
| `COND-ANALYZE-PDFS` *(Advisory)* | `[ADOPT_AS_IS]` | `packages/mdconverter/scripts/analyze_pdfs.py:23` nằm ngoài scope quét `src`/`scripts` — ghi nhận vào cùng tracking issue |

### Pass 2 (`signoff_diff`, `session_id: 9a37eebb-8808-4cc1-a84f-56473ff632b6`, `grok-4.7-build`, `\$0.3238`) — `APPROVE_WITH_CONDITIONS` (`0` blocking, `1` advisory, `risk_score: 2`)

- **Kết quả:** Đóng `6/6` blocking conditions + `COND-ANALYZE-PDFS`.
- **`COND-TEST-ANCHOR` *(Advisory)* — `[ADOPT_AS_IS]`:** Đã sửa đúng đường dẫn `packages/ccba-harness/tests/test_verify_patch.py:318-324` (thay cho `tests/governance/test_verify_patch.py`), bổ sung fixture tường minh `is_hub=False` (vắng `--strict-quarantine`) và `is_hub=True` (có `--strict-quarantine`), kiểm tra chính xác chuỗi `"0"` (tránh `parseInt`) trong JS và truyền nguyên exit code của `door-triage` ra `DOOR_EXIT`.

---

## 5. Kết Quả Triển Khai & Nghiệm Thu Thực Tế

- **PR #1095 (`ci/adr-0067-pr-verifier-gate` → squash-merge `f6924a5b`):**
  - Hợp nhất [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml) về `door-triage` SSOT (chạy từ detached worktree `origin/${{ github.base_ref }}`), thêm trigger `edited`, `concurrency`, `preset = "ci"` cho mọi tầng door, nhãn độc quyền (`two-way-door` / `paved-road` / `one-way-door` + `sample-audit`), `Backpressure` Soft Advisory (`created_at` UTC + paginate), và cổng cuối `if: always()` fail-closed (`MASKARA_EXIT`, `DOOR_EXIT`, `VERIFY_EXIT`, `STALE_APPROVAL_REMAINS`).
  - Thêm `tests/governance/test_pr_verifier_workflow.py` (`7` contract + behavioral tests).
  - Post-Impl Peer Review (`ccba-peer`, `grok-4.7-build`): `7fa60a46` (`3` blocking + `1` advisory, đã vá ở `5278513e`) → `c1e3e35c` **`APPROVE_WITH_CONDITIONS`** (`0` blocking, `1` advisory `COND-EDITABLE-SHADOW` đối chứng `hatchling` `.pth`, Risk `2`).
  - CI GitHub Actions: **`8/8` SUCCESS**.
- **PR #1113 (`refactor/prune-suppression-virus-strict-quarantine` → squash-merge `8330360a`, `Refs #1096`):**
  - Tạo Issue `#1096` (`OPEN`) theo dõi `4` điểm quarantine `pymupdf` low-level trong `packages/*/src` (hạn `2027-03-31`) và `packages/mdconverter/scripts/analyze_pdfs.py:23`.
  - Cập nhật [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md#L76-L81) & `VALID_QUARANTINE_REASONS` (`seam_capability_gap`), bật `check_dependency_contracts.py --strict-quarantine` trong `verify-patch --preset ci` (**Hub-only `if is_hub:`**), dọn `5/5` legacy `allow-raw-bypass`, `10` stale raw model defaults (`tier-local` / `tier-fast` / `unknown`), `8` đường dẫn ổ đĩa cá nhân `C:/D:/GitHubProjects/...`, cập nhật tests và đồng bộ `covered_sha256` trên `verify-ccba-{harness,pdf-prep,qc-core}`.
  - Rebase gọn lên `93bb3129` (`f35e293a`), `verify-patch --preset ci`: **`8/8` PASS** (`27.9s`), `check_hardcoded_parameters.py`: `0` vi phạm, Maskara: `[PASS]`.
  - Post-Impl Peer Review (`ccba-peer`, `grok-4.7-build`): `c04be4e3` **`APPROVE_WITH_CONDITIONS`** (`0` blocking, `2` advisory doc nits tồn tại sẵn: `COND-01` dòng "13 vị trí" trong `ADR-0061:86` + `COND-02` lệch chữ `sync_commit` tại `verify-ccba-qc-core/SKILL.md:50`, Risk `2`).
  - CI GitHub Actions: **`8/8` SUCCESS**; cổng ADR-0067 dogfood trực tiếp trên PR #1113 tự gắn nhãn `one-way-door`, `Tradeoff Card Gate: PASSED`, `Backpressure Queue: Healthy (0 open, oldest 0h)`, `Logic Diff Size: 157 LOC`, `Maskara: PASSED`, `Verifier: PASSED`.
