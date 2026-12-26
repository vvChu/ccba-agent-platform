# Brainstorm Session: Bombadil-Style Property-Based Testing Pipeline cho `ccba-harness`

## 1. Intake
- **Ngày:** 2026-12-24
- **Trạng thái:** `COMPLETED` — Đã hoàn tất 2 Atomic Micro-PRs: **PR #1156** (`8c47c9cc`, Ticket 1 Red PBT slice) & **PR #1159** (`93fe5dcd`, Ticket 2 vá 3 bất biến `INV-1..3` & flip Green).
- **Chủ đề:** `software` — Phần mềm & Tự động hóa Agentic (`/ccba-ask` Chế độ B)
- **Nguồn đầu vào:**
  - X thread của `@dexhorthy`: `https://x.com/dexhorthy/status/2134725522882007249` (parent tweet `2134725522223509833`, clip 34s)
  - Full YouTube episode: `100x Faster UI Testing? Property-Based Testing with Bombadil (Antithesis)` (`https://youtu.be/u5QP7pgu1QY`, `1:04:55`, Boundary, 2026-12-11)
- **Ràng buộc:** Vertical slice mỏng nhất thông suốt 3 tầng trước khi mở rộng; tuân thủ KISS, Read-Only trong pha brainstorm, tôn trọng `COND-01..06` của `trace_regression.py` (không tự động chạm `door_policy.py` khi remediation).

---

## 2. Ý tưởng phát tán (Tagged)

- `(user)` Chọn ý tưởng (4): áp dụng tư duy Property-Based Testing / `Bombadil` cho **CLI / TUI / Agentic workflow**.
- `(user)` Kết hợp cả 3 tầng thành 1 pipeline khép kín theo đúng kiến trúc `Bombadil`:
  - **Generator/State:** fuzz state-machine của `peer` / `_mutex.py`.
  - **Oracle/Temporal Properties:** dùng `verifier.py` + `door_policy.py` làm bất biến kiểm tra thứ tự sự kiện (không pass giả, không để lock mồ côi).
  - **Shrinker/Regression:** đẩy chuỗi fail qua `trace_regression.py` để rút gọn thành regression test tối thiểu.
  - Đi 1 vertical slice mỏng nhất thông suốt cả 3 tầng trên một kịch bản nhỏ trước rồi mới mở rộng.
- `(AI)` **State-Machine Fuzzing cho CLI & `ccba-harness`**: định nghĩa safety invariants rồi sinh chuỗi action ngẫu nhiên có `seed`.
- `(AI)` **Temporal Properties (LTL) trên trace sự kiện**: kiểm tra thứ tự sự kiện runtime (ví dụ: không `done/merge` sau `FAIL`, không để lock mồ côi).
- `(AI)` **Tách LLM khỏi hot-loop kiểm thử**: dùng LLM 1 lần ở pha thiết kế để đề xuất extractors/invariants/weights; giao vòng lặp fuzz cho script tất định tốc độ cao.
- `(AI)` **Shrinking trace thành regression case tối thiểu**: viết hàm delta-debugging/greedy drop (~25–30 dòng) trước khi đóng gói vào `FailureTraceBundle`.
- `(AI)` **Dùng `verifier.py` làm gate ngoài tất định** (exit code `0/1`) thay vì nhồi temporal engine vào trong `verifier.py`.

---

## 3. Kết quả Party Mode (`Engineer` + `Skeptic`) — Edge cases thực tế từ code

### Phát hiện cụ thể trên `packages/ccba-harness/src/ccba_harness/_mutex.py`
1. **BUG TIỀM ẨN (Timeout bị nuốt → ghi đè lock sống) — dòng 183–224:**
   - Khi `existing_pid` còn sống và `age < expire_seconds` và `elapsed >= self.timeout`, dòng 214 `raise TimeoutError(...)` nằm **bên trong** `try:` (dòng 183) kết thúc bằng `except Exception: pass` (dòng 219). Kết quả: `TimeoutError` bị nuốt và code tiếp tục ghi đè lock metadata của process đang sống!
2. **Reentrant `release()` ngược thứ tự làm gãy mutual exclusion — dòng 281–291:**
   - Nếu `lock1.acquire()` (`_reentrant=False`, `count=1`) → `lock2.acquire()` (`_reentrant=True`, `count=2`) → caller gọi `lock1.release()` **trước** `lock2.release()`, `lock1` xóa sạch `_active_locks[resolved_path]` và unlock/unlink OS file lock trong khi `lock2` vẫn tưởng mình đang giữ lock.
3. **Unheld `release()` xóa nhầm tracking entry — dòng 282–291:**
   - Gọi `lock_unheld.release()` trên instance chưa hề acquire (`is_locked=False`, `_reentrant=False`) vẫn thực thi `_active_locks.pop(resolved_path, None)`, phá tracking reentrancy của lock đang hợp lệ trên cùng `lock_path`.

### Ranh giới với `trace_regression.py` (`Engineer` + `Skeptic`)
- **`(Engineer)`:** Giữ `shrink(events, oracle)` làm pure function nhỏ nằm ngoài `TraceRegressionHarness`; chỉ đẩy chuỗi đã rút gọn + `seed` + `failure_signature` vào `FailureTraceBundle` để tận dụng sẵn `COND-01` (offline replay), `COND-04` (triage), `COND-05` (SHA-256 dedup), Maskara scan.
- **`(Skeptic)`:** Đừng ép `door_policy.py` làm runtime temporal engine (`door_policy.py` là static PR classifier & verdict lineage checker, đồng thời nằm trong `_HARD_REJECT_PATH_TOKENS` của `trace_regression.py`). Ngoài ra, nếu fuzz dùng `os.kill(pid, 0)` hoặc sleep/clock thật thì test chậm và flaky — phải tiêm clock/PID probe giả cho vertical slice.

---

## 4. Nhóm phân loại & Ưu tiên

| Nhóm | Hạng mục | Trạng thái | Ưu tiên (mời user chốt) |
| :--- | :--- | :--- | :--- |
| **A. Lỗi thật phát hiện sẵn** | 3 edge case trong `_mutex.py` (Timeout bị nuốt dòng 214–219; out-of-order reentrant release; unheld release pop `_active_locks`) | Đã vá hoàn tất (`PR #1159` @ `93fe5dcd`) | `COMPLETED` |
| **B. Vertical Slice 3 tầng** | Generator (`seed` + 4 actions trên `FileMutexLock` với fake clock/PID) → Oracle (`check_trace` 2 bất biến) → Shrinker (greedy drop) → `FailureTraceBundle` | Đã hoàn tất Red→Green (`PR #1156` & `PR #1159`) | `COMPLETED` |
| **C. Ranh giới tích hợp** | `verifier.py` giữ vai trò exit-code gate ngoài; không sửa `door_policy.py`; không nhét domain mutex vào `TraceRegressionHarness` | Đã kiểm chứng & giữ nguyên (`PR #1156` & `PR #1159`) | `COMPLETED` |
| **D. Mở rộng sau MVP** | Weighted actions / swarm testing / LTL cho `peer` multi-process & agent trace | Backlog | Để sau |

---

## 5. Action items đề xuất

1. **Chốt hợp đồng vertical slice & tách bug-fix khỏi fuzz harness:** dùng `/ccba-grilling` hoặc `/ccba-to-spec` để khóa rõ phạm vi ticket đầu tiên (có sửa luôn 3 bug `_mutex.py` sau khi fuzz bắt được để làm chứng thực red→green không).
2. **Triển khai Micro-PR đầu tiên (≤ 200 LOC):** thêm bộ fuzz + oracle + greedy shrinker test-only (chạy dưới `pytest` / `ccba-harness verify-patch`), xác nhận tái hiện đúng 3 failure case trên `_mutex.py` mà không cần sửa `door_policy.py` hay `TraceRegressionHarness`.
3. **Nối vào `trace_regression.py`:** đóng gói minimal failing trace thành `FailureTraceBundle` → kiểm chứng `failure_signature` ổn định & pass Maskara scan.

---

## 6. Khung Cược Trước (Pre-Flight Conviction Handoff)

```markdown
🎯 Cược của tôi: Dùng vertical slice PBT (Generator + Temporal/Safety Oracle + Greedy Shrinker) với fake clock/PID trên `_mutex.py` sẽ tự động tái hiện cả 3 bug thật vừa soi bằng code (Timeout bị nuốt, out-of-order reentrant release, unheld release pop) trong < 1 giây mà không cần chạm `door_policy.py` hay `TraceRegressionHarness` (độ tin tưởng: 85%).
💣 Điểm gãy: Nếu fake clock/PID hoặc single-thread stub che mất tương tác `fcntl.flock` / Windows `msvcrt.locking`, hoặc nếu `trace_regression.py` yêu cầu schema replay không khớp với event trace của mutex (buộc phải viết adapter nặng > 50 dòng).
🔍 Câu hỏi ép cung AI: Nếu chỉ được chọn 1 trong 3 bug `_mutex.py` để làm kịch bản chứng minh end-to-end đầu tiên mà không sửa code sản phẩm sớm, và giữ adapter nối `trace_regression.py` dưới 30 dòng, điểm gãy kiến trúc lớn nhất ở đây là gì?
```
