# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Vertical Slice PBT 3 Tầng Kiểu Bombadil trên `_mutex.py` & Kế Hoạch Vá 3 Bug Thực Tế

- **Ngày:** 2026-12-24
- **Trạng thái:** `COMPLETED` — Đã hoàn tất cả 2 Atomic Micro-PRs theo Fast-Path ADR-0067: **PR #1156** (`8c47c9cc`, Ticket 1 test-only Red vertical slice) và **PR #1159** (`93fe5dcd`, Ticket 2 vá 3 bất biến `INV-1..3` trong `_mutex.py` & flip 3 locked regression cases sang Green).
- **Nguồn đầu vào:**
  - Biên bản Brainstorm: [../brainstorm_bombadil_mutex_pipeline_2026-12-24.md](../brainstorm_bombadil_mutex_pipeline_2026-12-24.md)
  - Mã nguồn đã đối soát trực tiếp:
    - [../../../packages/ccba-harness/src/ccba_harness/_mutex.py](../../../packages/ccba-harness/src/ccba_harness/_mutex.py)
    - [../../../packages/ccba-harness/src/ccba_harness/trace_regression.py](../../../packages/ccba-harness/src/ccba_harness/trace_regression.py)
    - [../../../packages/ccba-harness/src/ccba_harness/_trace_regression_models.py](../../../packages/ccba-harness/src/ccba_harness/_trace_regression_models.py)
    - [../../../packages/ccba-harness/tests/test_mutex_hybrid.py](../../../packages/ccba-harness/tests/test_mutex_hybrid.py)

---

## 1. Dữ Kiện Thực Nghiệm Đã Xác Minh (Code-First Facts)

1. **`_mutex.py` có 3 lỗi thật xác minh trực tiếp qua đọc code + chạy `pytest`:**
   - **Bug #1 (`_mutex.py:183-232`, `INV-1`):** Khi `existing_pid` còn sống và `age < expire_seconds`, lệnh `raise TimeoutError(...)` (dòng `218`) nằm trong khối `try:` (dòng `183`) có `except Exception: pass` (dòng `223`). `TimeoutError` bị nuốt rồi dòng `232` (`assert fd is not None`) nổ `AssertionError` và bị `except Exception` dòng `253` chuyển ăn may thành `TimeoutError("Failed to acquire...")` (đứt hợp đồng thông điệp, có `exc.__cause__` là `AssertionError`, và gãy khác hành vi dưới `python -O`).
   - **Bug #2 (`_mutex.py:104-113`, `281-291`, `INV-2`):** Khi reentrant (`lock1` có `_reentrant=False`, `lock2` có `_reentrant=True`, `count=2`), nếu `lock1.release()` gọi trước `lock2.release()`, `lock1` gọi `_active_locks.pop(resolved_path, None)` và unlock/unlink OS file lock sớm trong khi `lock2` vẫn tưởng đang giữ lock.
   - **Bug #3 (`_mutex.py:281-291`, `INV-3`):** Gọi `release()` trên instance chưa hề acquire (`is_locked=False`, `_reentrant=False`) vẫn unconditional chạy `_active_locks.pop(resolved_path, None)`, phá tracking reentrancy của owner hợp lệ trên cùng `lock_path`.
2. **Schema `FailureTraceBundle` & `TraceRegressionHarness` tương thích trực tiếp (`0` dòng sửa `trace_regression.py` hay `door_policy.py`):**
   - `input_payload: dict[str, Any] | str` nhận trực tiếp `{"seed": int, "actions": list[dict]}`.
   - `DeterministicCheckSpec` hỗ trợ `"exact_match"` / `"json_schema"` / `"regex"` cho `replay_offline()`.
   - **Bẫy `COND-04` (`trace_regression.py:163-175`):** `_is_infra_fault_record()` sẽ gắn `infra_fault` (chặn `lock_regression_case()`) nếu `span_tree` chứa chuỗi `"timeout"` trần ở `error`/`status`/`outcome`. Adapter bắt buộc dùng `status="invariant_violation"` và mã lỗi đặc trưng (`swallowed_timeout_error`, `premature_reentrant_unlock`, `unheld_release_clobber`).
3. **Nền kiểm thử hiện tại:** `test_mutex_hybrid.py` đang `8/8 PASS` (`0.84s`), `packages/ccba-harness/pyproject.toml` đã có `hypothesis>=6.100.0` (profile `ccba_ci`).

---

## 2. Cây Quyết Định Đã Khóa (Decision Log)

| ID | Chủ đề Frontier | Quyết định đã khóa | Lý do & Ràng buộc |
| :--- | :--- | :--- | :--- |
| **Q1** | Cơ chế Generator / Shrinker & Schema Adapter | **Seeded random-walk generator + greedy delta-shrinker thuần Python (`~45–60` LOC)** nối qua adapter **`< 25` LOC** vào `FailureTraceBundle` / `TraceRegressionHarness` nguyên bản (`ExactMatchScorer` / `JsonSchemaScorer`). **0 thay đổi** trên `trace_regression.py` và `door_policy.py`. | Xuất thẳng `minimal_actions` JSON-serializable, không hack internal của Hypothesis, bảo toàn ranh giới `COND-01..06` và KISS. |
| **Q2** | Vị trí đặt Vertical Slice, Phạm vi Mô phỏng & Hợp đồng Oracle | Đặt tại `packages/ccba-harness/tests/test_mutex_pbt_pipeline.py` (không thêm module/export mới vào `src/ccba_harness/`). Chạy **in-process trên `tmp_path`** với pool `2–3` instance `FileMutexLock`, giữ OS lock thật, monkeypatch fake clock + `time.sleep` no-op + fake `_is_process_alive` (`< 0.5s`, đạt SLA `RULE-2.3`). Tập 5 actions (`acquire`, `release`, `write_alive_metadata`, `write_dead_metadata`, `advance_clock`), kiểm 3 bất biến (`INV-1..3`), gắn nhãn `status="invariant_violation"` né `COND-04`. | Đồng nhất tiền lệ `test_door_policy_properties.py`, tránh `ONE_WAY_DOOR: PUBLIC_API_SEAM`, chạy nhanh và không flaky. |
| **Q3** | Thứ tự Micro-PR & Thiết kế Vá `_mutex.py` | Tách **2 Atomic Micro-PRs nối tiếp** ($\le 200$ LOC mỗi PR, CI xanh 100% cả 2 PR): **(PR 1)** Test-only vertical slice chứng thực **Red** (`replay_offline().passed is False` trên 3 bug thật + stub đối chứng `passed is True`, không dùng `xfail`); **(PR 2)** Vá 3 bug trong `_mutex.py` (`~30–40` LOC: `except TimeoutError: raise` + bỏ dựa `assert fd is not None`; lưu `fd`/`thread_lock` theo ref-count trên `_active_locks[resolved_path]` chỉ giải phóng khi `count == 0`; guard `if not self.is_locked: return`) và flip 3 locked regression cases sang **`passed is True`** + multi-seed fuzz `0` violations. | Khóa bằng chứng Red→Green tách bạch trong lịch sử git, bảo toàn 100% contract của `test_mutex_hybrid.py` (`outer_mutex._fd`, `inner_mutex._reentrant`), chống cả out-of-order lẫn double-release. |

---

## 3. Cơ Chế Kiểm Chứng Độc Lập & Cổng Phân Nhánh (Outside Check & ADR-0067 Gate)

- **Outside Check:**
  - **Tại PR 1:** Pipeline tự fuzz → shrink về chuỗi $\le 3$ bước → `TraceRegressionHarness.lock_regression_case()` trả `status == "locked"` (pass Maskara + `COND-03` + `COND-04`) → `replay_offline()` trả `passed=False` trên `_mutex.py` gốc, trong khi cùng harness trả `passed=True` với clean stub.
  - **Tại PR 2:** Cùng 3 `LockedRegressionCase` đó `replay_offline()` tự chuyển sang `passed=True` sau khi vá `_mutex.py`; `test_mutex_hybrid.py` (`8/8`) + `python -m ccba_harness verify-patch` đạt exit `0`.
- **Phân loại Cổng Phân Nhánh (ADR-0067):**
  - **PR 1:** `1` tệp test (`<= 200` LOC), `0` tệp nguồn → **TWO_WAY_DOOR / Fast-Path**.
  - **PR 2:** `1` tệp nguồn nội bộ (`_mutex.py`, `~30–40` LOC) + `1` tệp test (`<= 200` LOC), không chạm `PUBLIC_API_SEAM` / `door_policy.py` / `HUB_CONSTITUTION` → **TWO_WAY_DOOR / Fast-Path**.
- **Trạng thái kết thúc:** `COMPLETED` — Đã hoàn tất toàn bộ 2 Atomic Micro-PRs (**PR #1156** @ `8c47c9cc` và **PR #1159** @ `93fe5dcd`; walkthrough ghi nhận tại PR `#1158` / `#1160`), toàn bộ Spec & Tickets đã được nghiệm thu.
