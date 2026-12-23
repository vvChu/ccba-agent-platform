# Biên Bản Phỏng Vấn Grilling & Bản Đồ Triển Khai Chi Tiết: Wave 3 (`#1121`, `#1123`–`#1126`)

> **Trạng thái:** `[COMPLETED — PR #1140–#1145 MERGED @ cdfcf980; Issues #1121, #1123–#1126 CLOSED]`
> **Ngày chốt Grilling:** `2026-12-23`
> **Nhánh Grilling:** Nhánh A — Standard Stress-Test (`Q1`–`Q5`)
> **Base Commit:** `main @ 44cccdc8`
> **ADR-0061 Seam Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af` (`maskara_scanner.v1`, `harness_verify.v1`, `peer_dispatch.v1`: `MATCH`; `namespace_facade`, `contract_violations`, `command_dispatch`, `sla_report`: `NO_MATCH`)
> **Pre-Impl Peer Plan Audit (`grok-4.7-build`):** Pass 1 `601fa805` (`REVISE_PLAN`, `8` blk / `1` adv) $\to$ Pass 2 `ae0e3b7c` **`APPROVE_WITH_CONDITIONS`** (`Risk: 2`, **`0` blocking**, `3` advisory đã đối soát `file:line` theo `§20.3`)
> **Tham chiếu:** [session_learnings.md](../session_learnings.md) (`RULE-1.23`, `RULE-1.27`, `RULE-2.20`, `RULE-2.21`, `RULE-4.20`–`4.22`), [2026-12-22_remote_issues_audit_and_wave1_grilling_resolution.md](2026-12-22_remote_issues_audit_and_wave1_grilling_resolution.md), [HUB-ADR 0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md), [HUB-ADR 0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)

---

## 1. Số Liệu Đo Thực Tế Trên `main @ 44cccdc8` (`Double-Pass Adversarial Research`)

- **3A (`#1123` — Namespace Facades):**
  - `packages/ccba-harness`: `250` symbols trong `__all__` & `_LAZY_EXPORTS` (`125` tệp `src/`, `44.472` LOC, `17` CLI; `6` Hub prod callers / `3` Spoke prod callers trên 4 Spoke cục bộ `IDOP-CCBA-WAY`, `ccba-legal-knowledge`, `IBST_UNIFIED_ERP`, `ctymmt_ai_native_organization`; `210/250` có `0` external callers).
  - `packages/ccba-ooxml`: `81` symbols trong `__all__` & `_LAZY_EXPORTS` (`69` tệp `src/`, `17.920` LOC; `8` Hub prod / `10` Spoke prod gồm `XlsxReader` & `XlsxMediaLimitError` tại `IDOP-CCBA-WAY`; `30/81` có `0` external callers; `21` private imports `ccba_ooxml.docx.cleanup._*` tại `.agents/skills/ccba-xu-ly-van-phong/scripts/office/helpers/`).
  - Remote Spokes (`dgx-spark-toolkit`, `ccba-ai-gateway`, `ccba-bim-knowledge`): `[chưa kiểm chứng remote]`.
- **3B (`#1124` — Implicit Invariants & PBT):**
  - [check_dependency_contracts.py](../../../scripts/governance/check_dependency_contracts.py) dài `789 / 800` LOC (`0` quarantines, `0` legacy bypasses trên `586` tệp).
  - **7 counterexamples đã chứng minh thực nghiệm:** `3B-CDC-1` (mượn thẻ rỗng `forbidden_substitute_imports`), `3B-CDC-2` (thiếu `visit_Call` cho `importlib.import_module`/`__import__`), `3B-CDC-3` (`enforce_quarantine_path=False` mặc định & khớp lỏng `"quarantine"`), `3B-MSK-1` (`errors="ignore"` + bare `.encode("utf-8")` làm lệch byte offset lộ đuôi API key), `3B-MSK-2` (backup dir `0775`, `.bak` `0664`, hạ quyền `0600 -> 0664`), `3B-MSK-3` (`"["` trần trong `_COLLECTION_PREFIXES` xuyên thủng `COND-MASKARA-SCAN` của `#1105`), `3B-MSK-4` (overlap regex làm lộ thân RSA Private Key & lệch sentinel `install_guardrails`).
- **3C (`#1125` — Modularize `ccba_platform_cli.py`):**
  - [ccba_platform_cli.py](../../../scripts/ccba_platform_cli.py) dài `796 / 800` LOC (`10` subcommands; `44%` là logic `ingest-legal`); `scripts/` có `154` non-test `.py` (`24` top-level).
- **3D (`#1126` — Test Suite & 4 CI Health Metrics):**
  - Tổng `3.522` test functions (`383` tệp: `2.264` pkg + `135` `verify-*` + `645` `tests/` + `478` `scripts/tests/`).
  - Fast suite `-m fast -n 4` (`16.45s`) có `2` test `> 2.0s` + `10` test unmarked `> 2.0s` trong PR CI + `3` test non-hermetic; `nightly-slow-tests.yml` gọi `scripts/hooks/test_speed_guard.py` không tham số nên luôn là no-op (`0` tệp).
  - `72` active skills (`51` `dmi=True` tốn `0` background tokens, `21` autonomous `dmi=False`, `13` `model`-only).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q5`)

| Câu hỏi | Quyết định đã duyệt | Ràng buộc thực thi |
| :--- | :--- | :--- |
| **`Q1` (Thứ tự & 6 Micro-PRs)** | Đảo thứ tự sang **`3C (#1125) → 3B-1 & 3B-2 (#1124) → [3A-0 Exploratory] → 3A-1 & 3A-2 (#1123) → 3D (#1126)`** tuần tự (`1` active PR/worktree). | Vì `.github/workflows/pr-verifier.yml` tính `total_loc = insertions + deletions`, các PR tách file >200 diff LOC chuẩn bị sẵn **Tradeoff Card (`<= 30L` hunk)** + Post-Impl `code_review`. |
| **`Q2` (Facade & `_DEPRECATED_SHIMS` ở `3A`)** | Chuẩn hóa **`ccba_harness.{evals,peer,governance}`** (không tạo alias `.eval` trùng) và **`ccba_ooxml.{docx,pptx,xlsx,form_filler}`**; phát `DeprecationWarning` chuẩn Python (`stacklevel=2`, sunset `2027-06-30`). | Gỡ deprecated symbols khỏi cả `__all__` & `_LAZY_EXPORTS`, chuyển sang `_DEPRECATED_SHIMS` + `if TYPE_CHECKING: from .sub import Name as Name` (`mypy --strict` `rc=0`); nâng cấp test nội bộ Hub sang Facade mới. |
| **`Q3` (Dialect PII & AST ở `3B`)** | Bảo toàn hợp đồng **3 Dialect PII** (`maskara`: 5/5; `bracket_suffix`: skip `cccd`/`cmnd`; `bracket_prefix`: skip `ip-private`) thành Explicit PBT Invariant; mở rộng `visit_Call` bắt dynamic imports (`importlib`/`__import__` kể cả alias), không cấm tràn lan `urllib`/`requests`. | Vá đủ `surrogateescape` cả decode & encode, POSIX `0o700`/`0o600` + `win32` `S_IWRITE`, bỏ `"["` trần, covering-span union `[min_start, max_end)` + cập nhật statechart `bug_path_3` trong `verify-ccba-maskara`. |
| **`Q4` (Chỉ số 2 Skills Ratchet)** | Đính chính `#1121` & `#1126` và khóa **One-Way Downward Ratchet (`<=`)**: `Active <= 72`, `Autonomous (dmi=False) <= 21` (`Model-only <= 13`), `mi_ceiling <= 3500` LF tokens. | Cấm 100% skill `dmi=False` trong `scripts/skill_token_budget_baseline.json`; chuyển pin cứng `== 72` sang đối xứng 1:1 `portals.yaml == index.html == active_skills` kèm `<= 72`. |
| **`Q5` (Fast Test SLA & Test Audit)** | Khóa tổng `setup + call + teardown` qua 1 lượt `pytest -m fast --junitxml=...`: **`< 2.0s`/test local**, **`< 3.0s`/test shared GitHub Actions runners** (`_is_truthy_ci_env()`). | Tối ưu/mock sleep & nested `pytest`, nâng `CodeGroundingEngine` fixture lên `scope="class"`, chuyển `2` bài DPI tiling nặng sang `@pytest.mark.slow`, cô lập `3` test non-hermetic (`Zero-Weakening`). |

---

## 3. Nhật Ký Đối Soát Pre-Impl Peer Plan Audit (`601fa805` $\to$ `ae0e3b7c`)

- **Pass 1 (`601fa805`, `8` blocking + `1` advisory — toàn bộ `[ADOPT_AS_IS]` / `[ADOPT_ADAPTED]`):** `COND-MSK1-SURROGATE-ENCODE`, `COND-MSK4-COVERAGE`, `COND-MSK2-MODE-WIN32`, `COND-SHIM-PARITY-MYPY`, `COND-CDC3-FLAG-OFF`, `COND-SYNC-ROLLBACK` (xác nhận `--spoke`, `--rollback`, `--list-backups`, `--prune-unscoped` đã có sẵn tại `scripts/spoke/sync/cli.py`), `COND-FAST-SLA-WALLCLOCK`, `COND-CLI-SUBPROCESS-PATCH`, `COND-SKILL-PRIVATE-UNSCANNED`.
- **Pass 2 (`ae0e3b7c`, `0` blocking + `3` advisory — toàn bộ `[ADOPT_AS_IS]`):** `COND-MSK4-TEST-TAIL`, `COND-PEER-SUBMODULE`, `COND-SLA-PHASE-SUM`.
- **Biên bản chi tiết (gitignored, ghi bằng backticks theo `RULE-3.5`):** `.md/peer_exchange/grok_review_wave3_master_map_plan.md`, `.md/peer_exchange/grok_review_wave3_master_map_plan_signoff_p2.md`.

---

## 4. Kết Quả Thực Thi 6 Atomic Micro-PRs (Cập Nhật Đến `PR-6`)

| PR | Sub-issue | Nội dung & Merge Commit | Trạng thái |
| :--- | :--- | :--- | :--- |
| **PR-1 (`3C`)** | `#1125` | `PR #1140 @ 466069c0` — Tách `scripts/ccba_platform_cli.py` (`796 -> 173L`) sang `scripts/platform_cli/`, `test_platform_cli_doc_parity.py`. | `MERGED` / `#1125 CLOSED` |
| **PR-2 (`3B-1`)** | `#1124` | `PR #1141 @ 3f8f8932` — `check_dependency_contracts.py` (`_dependency_quarantine.py`, `_dependency_exports.py`), dynamic imports, `6` PBT `hypothesis`. | `MERGED` |
| **PR-3 (`3B-2`)** | `#1124` | `PR #1142 @ 4eaf7ab1` — Hardening `ccba-maskara` (`surrogateescape`, `O_NOFOLLOW`/`fchmod`/`win32`, bỏ `"["`, covering-span union), `6` PBT + `1` regression. | `MERGED` / `#1124 CLOSED` |
| **PR-4 (`3A-1`)** | `#1123` | `PR #1143 @ afae9eac` — Thu gọn `ccba_ooxml.__all__` `81 -> 22` + `59` uncached `_DEPRECATED_SHIMS` (sunset `2027-06-30`), `include_skill_scripts=True`. | `MERGED` |
| **PR-5 (`3A-2`)** | `#1123` | `PR #1144 @ b2de99e1` — Facade `ccba_harness.governance` (`47` seams), thu gọn `ccba_harness.__all__` `250 -> 32` + `218` uncached `_DEPRECATED_SHIMS`. | `MERGED` / `#1123 CLOSED` |
| **PR-6 (`3D`)** | `#1126` | `PR #1145 @ cdfcf980` — Khóa 4 CI Health Metrics (`AGENTS.md` symmetry, `Q4` ratchet `<= 72 / <= 21 / <= 13 / mi_ceiling 3500`, `strict_quarantine=True` + `GOV-EXPORT-PARITY-GATE`, `test_speed_guard.py --all-fast --strict` `-o junit_duration_report=total` + `nightly-slow-tests.yml`), tối ưu 13 test chậm + `7` `CodeGroundingEngine` class fixture (`1,438/1,438 <= 2.0s`, `53.80s → 34s`), cô lập `3` test non-hermetic. | `MERGED` / `#1126 & #1121 CLOSED` |
