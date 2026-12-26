# Danh sách Tickets: Vertical Slice PBT 3 Tầng Kiểu Bombadil trên `FileMutexLock`

Triển khai lát cắt dọc 3 tầng (**Seeded Generator + Temporal/Safety Oracle + Greedy Shrinker → `FailureTraceBundle` / `TraceRegressionHarness`**) chứng thực chu kỳ **Red → Green** cho 3 lỗi bất biến thật trong `FileMutexLock` theo 2 Atomic Micro-PRs ($\le 200$ LOC mỗi PR, Fast-Path ADR-0067, `0` thay đổi trên `trace_regression` và `door_policy`).

- **Trạng thái:** `COMPLETED` (2/2 tickets đã hoàn tất — **PR #1156** @ `8c47c9cc` & **PR #1159** @ `93fe5dcd`)
- **Spec tham chiếu:** [../../specs/spec-bombadil-mutex-pbt-slice.md](../../specs/spec-bombadil-mutex-pbt-slice.md)
- **Biên bản Grilling đã khóa:** [../../decisions/2026-12-24_bombadil_mutex_pbt_vertical_slice_grilling_resolution.md](../../decisions/2026-12-24_bombadil_mutex_pbt_vertical_slice_grilling_resolution.md)
- **ADR-0061 Seam Receipt:** `index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`

👉 Nguyên tắc: Chỉ thực hiện các ticket nằm ở Biên giới (Frontier) — là những ticket không bị chặn hoặc tất cả blockers của nó đã ở trạng thái `[x]` hoàn thành. Dọn sạch context (mở phiên mới `/ccba-implement`) giữa các ticket.

---

## Ticket 1: Vertical Slice PBT 3 Tầng Chứng Thực Red & Khóa `LockedRegressionCase` (Test-Only) — `[x] Đã hoàn thành (PR #1156, commit 8c47c9cc)`

**Nghiệp vụ cần làm:**
Xây dựng hoàn chỉnh vòng khép kín 3 tầng kiểm thử đặc tính (Generator có hạt giống cố định + Oracle 3 bất biến `INV-1..3` + Greedy Delta-Shrinker + adapter `< 25` dòng nối sang `FailureTraceBundle` và `TraceRegressionHarness`) trong bộ kiểm thử của `ccba-harness` mà không chỉnh sửa bất kỳ tệp mã sản xuất nào. Khi chạy trên `FileMutexLock` hiện hành, pipeline tự động phát hiện cả 3 lỗi bất biến (`swallowed_timeout_error`, `premature_reentrant_unlock`, `unheld_release_clobber`), rút gọn từng chuỗi vi phạm xuống tối thiểu ($\le 3$ bước), khóa thành `LockedRegressionCase` vượt qua Maskara và `COND-03`/`COND-04`, đồng thời xác nhận `replay_offline()` báo `passed=False` (kèm một test đối chứng dùng stub khóa sạch báo `passed=True` để chống pass giả và giữ CI xanh mà không dùng `xfail`).

**Phạm vi & Ngân sách Micro-PR:**
- **Loại:** Test-only (`1` tệp test mới, $\le 200$ LOC, `0` tệp sản xuất bị sửa).
- **Seam Anchor:** Tái sử dụng `FileMutexLock` + `TraceRegressionHarness` (không đổi Public API Seam; `0` chạm `trace_regression`, `door_policy`, `verifier`).
- **Cổng ADR-0067:** `TWO_WAY_DOOR` / Fast-Path.

**Bị chặn bởi:** Không có — đã hoàn thành (`PR #1156`, `8c47c9cc`).

**Tiêu chí nghiệm thu (Acceptance Criteria):**
- [x] Bộ sinh chuỗi hành động có `seed` cố định chạy in-process trên thư mục tạm với fake clock, no-op sleep và fake PID probe, hoàn thành toàn bộ file test trong `< 0.5s` (đạt SLA `RULE-2.3`).
- [x] Oracle phát hiện chính xác 3 bất biến `INV-1..3` và phát span với `status="invariant_violation"` cùng 3 mã lỗi đặc trưng (không chứa chuỗi `"timeout"` trần làm kích hoạt `COND-04`).
- [x] Greedy delta-shrinker rút gọn được từng chuỗi vi phạm về độ dài tối thiểu ($\le 3$ bước) mà vẫn giữ nguyên kết quả vi phạm của Oracle.
- [x] Adapter (`< 25` dòng) đóng gói chuỗi tối giản sang `FailureTraceBundle` nguyên bản; `TraceRegressionHarness.lock_regression_case()` trả `status == "locked"` (đạt Maskara scan, `COND-03`, `COND-04`, `COND-05` dedup SHA-256).
- [x] **Outside Check (Red + Đối chứng):** `replay_offline()` trả `passed=False` cho cả 3 trường hợp khóa trên `FileMutexLock` gốc, và trả `passed=True` khi chạy cùng harness với stub khóa sạch.
- [x] Mọi hàm mới có type hints đầy đủ, docstring Google style, độ dài hàm $\le 50$ dòng (`RULE-2.20`).
- [x] Lệnh xác thực tất định đạt mã thoát `0`:
  ```bash
  .venv/bin/python -m pytest packages/ccba-harness/tests/test_mutex_pbt_pipeline.py packages/ccba-harness/tests/test_mutex_hybrid.py packages/ccba-harness/tests/test_trace_regression.py -v && .venv/bin/python -m ccba_harness verify-patch --preset ci
  ```

---

## Ticket 2: Vá 3 Bất Biến `FileMutexLock` (`INV-1..3`) & Chuyển Toàn Bộ Regression Case sang Green — `[x] Đã hoàn thành (PR #1159, commit 93fe5dcd)`

**Nghiệp vụ cần làm:**
Khắc phục triệt để 3 lỗi bất biến đã được Ticket 1 chứng thực trên `FileMutexLock` — tách `TimeoutError` không bị nuốt khi đọc siêu dữ liệu và bỏ dựa vào `assert` ở runtime (`INV-1`), quản lý sở hữu `fd` và `thread_lock` dùng chung theo bộ đếm tham chiếu reentrant để chỉ nhả khóa hệ điều hành khi `count == 0` bất kể thứ tự hay lặp lại lời gọi `release()` (`INV-2`), và chặn sớm lời gọi `release()` trên thực thể chưa nắm giữ khóa (`INV-3`). Đồng thời chuyển toàn bộ 3 `LockedRegressionCase` cùng vòng fuzz đa hạt giống trong bộ test PBT sang khẳng định trạng thái **Green** (`replay_offline().passed is True`, `0` vi phạm), bảo toàn 100% các bài test mutex hiện có.

**Phạm vi & Ngân sách Micro-PR:**
- **Loại:** `1` tệp sản xuất nội bộ (`+35/-14` dòng) + cập nhật `1` tệp test từ Ticket 1 (`200` dòng tổng), tổng `+79/-57` (`136` LOC diff $\le 200$ LOC).
- **Seam Anchor:** `FileMutexLock` nội bộ của `ccba-harness` (`0` thay đổi Public API Seam, `0` chạm `trace_regression`, `door_policy`, `verifier`).
- **Cổng ADR-0067:** `PAVED_ROAD` / Fast-Path.

**Bị chặn bởi:** `[x]` Ticket 1 (`PR #1156`, `8c47c9cc`) — **Đã hoàn thành (`PR #1159`, `93fe5dcd`)**.

**Tiêu chí nghiệm thu (Acceptance Criteria):**
- [x] **`INV-1` đã vá:** Hết hạn chờ trên synthetic alive lock ném trực tiếp `TimeoutError` với thông điệp `"Timeout waiting to acquire"` và `exc.__cause__ is None` (hoạt động nhất quán cả khi chạy `python -O`).
- [x] **`INV-2` đã vá:** Giải phóng khóa ngoài trước khóa trong (hoặc giải phóng lặp hai lần) giữ nguyên khóa tệp OS và bảng theo dõi cho tới khi chủ sở hữu cuối cùng giải phóng (`count == 0`), sau đó dọn sạch tệp khóa không để lại khóa mồ côi.
- [x] **`INV-3` đã vá:** Gọi `release()` trên thực thể có `is_locked == False` là no-op tuyệt đối, không tác động tới `_active_locks` hay tệp khóa của thực thể đang giữ khóa.
- [x] **Outside Check (Green):** Cả 3 `LockedRegressionCase` từ Ticket 1 chuyển sang `TraceRegressionHarness.replay_offline().passed is True` (`composite_score == 100.0`), và vòng fuzz đa hạt giống (`60` seeds $\ge 50$) đạt `0` vi phạm trong `0.32s` (`< 0.5s`).
- [x] Toàn bộ 8/8 test cũ trong `test_mutex_hybrid.py` (bao gồm kiểm tra tái sử dụng instance, `inner_mutex._reentrant`, subprocess crash recovery) tiếp tục PASS không sửa đổi hợp đồng cũ.
- [x] Lệnh xác thực tất định đạt mã thoát `0` (gồm cả chế độ `python -O` kiểm chứng không phụ thuộc `assert`):
  ```bash
  .venv/bin/python -O -m pytest packages/ccba-harness/tests/test_mutex_hybrid.py packages/ccba-harness/tests/test_mutex_pbt_pipeline.py -v && .venv/bin/python -m ccba_harness verify-patch --preset ci
  ```
