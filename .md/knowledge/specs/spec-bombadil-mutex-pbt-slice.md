# Spec: Vertical Slice Property-Based Testing 3 Tầng Kiểu Bombadil trên `FileMutexLock` & Vá 3 Lỗi Bất Biến

- **Trạng thái:** `COMPLETED` — Đã triển khai và hợp nhất đủ 2 Atomic Micro-PRs theo Fast-Path ADR-0067 (**PR #1156** @ `8c47c9cc` & **PR #1159** @ `93fe5dcd`).
- **Nguồn quyết định đã khóa:** [../decisions/2026-12-24_bombadil_mutex_pbt_vertical_slice_grilling_resolution.md](../decisions/2026-12-24_bombadil_mutex_pbt_vertical_slice_grilling_resolution.md)
- **Danh sách Tickets thực thi:** [../issues/bombadil-mutex-pbt-slice/tickets.md](../issues/bombadil-mutex-pbt-slice/tickets.md)
- **ADR-0061 Reuse-First Receipt:** `ccba-platform find-seam --in trace --out regression --json` / `--in lock --out mutex --json` → `index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af` (`status: NO_MATCH` cho seam PBT mới; tái sử dụng nguyên bản seam hiện hữu `TraceRegressionHarness` + `FileMutexLock` + `verifier.py`, không tạo Public Deep Seam dư thừa).

---

## Problem Statement

Bộ kiểm thử khóa tệp hiện tại chỉ bao phủ các kịch bản mẫu cố định (*example-based*), dẫn đến hai hệ quả thực tế:
1. **Điểm mù chuỗi tương tác trạng thái (Stateful blind spots):** Các chuỗi tương tác bất thường trên `FileMutexLock` (như giải phóng khóa reentrant ngược thứ tự, gọi `release()` trên thực thể chưa nắm giữ khóa, hoặc hết hạn chờ khi tệp khóa chứa siêu dữ liệu của tiến trình đang sống) không được các bài test ví dụ đơn lẻ phát hiện — dù ba lỗi này đã tồn tại thật trong mã nguồn.
2. **Thiếu vòng khép kín săn lỗi → rút gọn → khóa hồi quy:** Khi một chuỗi thao tác dài làm gãy bất biến, đội ngũ chưa có cơ chế tự động rút gọn chuỗi thao tác về ca tái hiện tối thiểu (shrinking kiểu `Bombadil`) rồi đóng gói thẳng vào hợp đồng `FailureTraceBundle` / `TraceRegressionHarness` để khóa thành bài kiểm thử hồi quy ngoại tuyến (`LockedRegressionCase`).

---

## Solution

Xây dựng một **lát cắt dọc (vertical slice) 3 tầng khép kín** theo kiến trúc `Bombadil` áp dụng trên `FileMutexLock`, tái sử dụng hoàn toàn hạ tầng `TraceRegressionHarness` sẵn có mà không sửa đổi chính sách cổng hay động cơ hồi quy:
1. **Tầng Generator & State:** Sinh chuỗi thao tác có hạt giống cố định (*seeded random-walk*) trên tập thực thể `FileMutexLock` dùng chung một đường dẫn khóa trong tiến trình (in-process) với đồng hồ và bộ kiểm tiến trình giả lập để chạy siêu nhanh (`< 0.5s`).
2. **Tầng Oracle & Bất biến (Safety + Temporal Properties):** Đánh giá ba bất biến cốt lõi (`INV-1` không nuốt `TimeoutError`, `INV-2` bảo toàn sở hữu reentrant khi giải phóng ngược thứ tự, `INV-3` cô lập lời gọi `release()` chưa giữ khóa và không để lại khóa mồ côi).
3. **Tầng Shrinker & Regression:** Rút gọn chuỗi vi phạm về độ dài tối thiểu ($\le 3$ bước) bằng thuật toán *greedy delta-shrink*, ánh xạ qua adapter mỏng (`< 25` dòng) sang `FailureTraceBundle`, khóa qua `TraceRegressionHarness.lock_regression_case()` và tái chạy ngoại tuyến bằng `replay_offline()`.
4. **Chu kỳ chứng thực Red → Green tách thành 2 Micro-PR:** PR 1 đưa lát cắt kiểm thử vào và khẳng định bắt/rút gọn/khóa được đúng 3 lỗi thật ở trạng thái Red (`replay_offline().passed is False`); PR 2 vá triệt để 3 lỗi trong `FileMutexLock` và chuyển toàn bộ regression case sang Green (`passed is True`).

---

## User Stories

1. As a platform engineer, I want a deterministic seeded generator of lock lifecycle actions, so that every discovered failure sequence can be reproduced identically across machines and CI runs.
2. As a platform engineer, I want the generator to execute in-process with fake clock, no-op sleep, and fake PID liveness hooks while exercising real OS file lock handles on a temporary directory, so that fuzzing stays under 0.5 seconds and complies with the fast-test SLA.
3. As a platform engineer, I want a temporal and safety oracle checking that synthetic alive-lock expiration raises a clean `TimeoutError` without being swallowed into an `AssertionError`, so that timeout contracts never break silently under optimized Python (`-O`) or error-message checks.
4. As a platform engineer, I want an invariant oracle verifying that releasing an outer reentrant lock before an inner reentrant lock never unlocks or unlinks the shared OS lock prematurely, so that mutual exclusion holds regardless of release order.
5. As a platform engineer, I want an invariant oracle verifying that calling `release()` on an unheld lock instance is a strict no-op that never clears active reentrancy tracking or leaves orphan lock files, so that defensive cleanup code cannot corrupt live owners.
6. As a platform engineer, I want a greedy delta-shrinker that reduces any failing action trace to a minimal reproducible sequence (at most 3 steps for the target mutex defects), so that root-cause triage takes seconds instead of reading long random logs.
7. As a platform engineer, I want a lightweight adapter (`< 25` lines) converting a shrunk failure sequence into an unmodified `FailureTraceBundle`, so that the pipeline reuses `TraceRegressionHarness` without altering existing regression infrastructure or touching protected security policy modules.
8. As a platform engineer, I want failure spans emitted by the adapter to use explicit invariant-violation codes instead of bare `"timeout"` tokens, so that `TraceRegressionHarness` rule-first triage (`COND-04`) classifies real mutex bugs as `code_defect` rather than blocking them as `infra_fault`.
9. As a platform engineer, I want locked failure traces to pass fail-closed Maskara scanning (`COND-MASKARA-SCAN`) and security perimeter checks (`COND-03`) automatically, so that every locked mutex regression case satisfies platform governance invariants.
10. As a platform engineer, I want `TraceRegressionHarness.replay_offline()` to evaluate locked mutex traces deterministically using built-in `ExactMatchScorer` or `JsonSchemaScorer`, so that offline cassette replay requires zero LLM calls and zero network access (`COND-01`, `COND-02`).
11. As a platform engineer, I want a positive control test using a clean lock stub inside the first PR, so that the verification suite proves the oracle and offline replay distinguish passing behavior from failing behavior without relying on fragile `xfail` markers.
12. As a platform engineer, I want the test-only Red proof and the production mutex fix split into two sequential atomic Micro-PRs ($\le 200$ LOC each), so that CI stays green at every commit while git history preserves verifiable Red-before-Fix evidence.
13. As a maintainer of `ccba-harness`, I want the reentrant lock fix to preserve all existing public attributes and legacy unit-test contracts (including instance reusability, inner reentrant flags, and file descriptor lifecycle), so that zero existing callers or tests regress.
14. As a CI gatekeeper, I want the entire PBT slice and mutex fix to pass `python -m ccba_harness verify-patch` without expanding public API exports, so that both Micro-PRs remain safely within the Two-Way Door Fast-Path budget.

---

## Implementation Decisions

### 1. Ranh Giới Module & Điểm Neo Seam (Single Seam Anchor)
- **Seam tái sử dụng:** Neo duy nhất vào seam nội bộ của `ccba-harness` (`FileMutexLock` là đối tượng kiểm thử và `TraceRegressionHarness` là điểm chốt khóa/replay hồi quy). Không đăng ký hoặc sửa bất kỳ Public API Seam mới nào ở tầng gói (`__init__.py`), giữ thay đổi ở mức `TWO_WAY_DOOR / Fast-Path` theo ADR-0067.
- **Bất biến không xâm phạm:** Tuyệt đối **0 thay đổi** đối với `TraceRegressionHarness`, mô hình hợp đồng `FailureTraceBundle` / `LockedRegressionCase`, và `door_policy` (tệp nằm trong danh sách chặn `COND-03`).
- **Tầng điều phối kiểm thử:** Đặt toàn bộ lát cắt dọc PBT (Generator + Oracle + Greedy Shrinker + Adapter `< 25` dòng) trong bộ test của gói `ccba-harness`, nối với cổng ngoài `verifier` thông qua lệnh chạy kiểm thử chuẩn.

### 2. Hợp Đồng Dữ Liệu Adapter & Tránh Bẫy `COND-04`
- **Hình dạng payload đầu vào (`input_payload`):** Từ điển JSON thuần gồm `seed` và danh sách tối giản `actions`, mỗi action là từ điển có khóa `op` thuộc 5 phép toán (`acquire`, `release`, `write_alive_metadata`, `write_dead_metadata`, `advance_clock`) và `slot` / `delta_seconds` tương ứng.
- **Hình dạng `span_tree` né `COND-04`:** Mỗi vi phạm phát ra span có `status: "invariant_violation"` và `error` thuộc đúng 3 mã định danh tường minh:
  - `swallowed_timeout_error` (`INV-1`)
  - `premature_reentrant_unlock` (`INV-2`)
  - `unheld_release_clobber` (`INV-3`)
  - Cấm đặt giá trị `"timeout"` trần vào các trường `error`, `status`, `outcome`, `error_type` để `TraceRegressionHarness` không phân loại nhầm thành `infra_fault`.
- **Chiến lược chấm điểm `replay_offline()`:** Hàm `candidate_fn(eval_item)` tái chạy chuỗi `actions` trên `FileMutexLock` mới và trả kết quả chuẩn hóa (`"OK"` khi `0` vi phạm, hoặc chuỗi mô tả mã vi phạm). Khóa bằng `DeterministicCheckSpec(kind="exact_match", ...)` với `golden_answer="OK"`.

### 3. Sơ Đồ Máy Trạng Thái & Đường Dẫn Phản Chứng (`stateDiagram-v2`)

Mô hình hóa trực tiếp 3 đường dẫn lỗi xác minh bằng thực nghiệm trên `FileMutexLock` trước khi vá (tổng 14 cạnh $\le 20$, mọi `class` chỉ gán lên trạng thái lá):

```mermaid
stateDiagram-v2
  classDef breaks fill:#f8d0d0,stroke:#b00020,stroke-width:2px,color:#3b0008
  classDef mayBreak fill:#fff3cd,stroke:#8a6d00,stroke-width:2px,color:#3d3200
  classDef bugPath fill:#fde2c8,stroke:#c2410c,stroke-width:2px,color:#3b1204
  classDef repeats fill:#e6e6fa,stroke:#4c1d95,stroke-width:2px,color:#1e1033

  state "Unlocked: Chưa giữ khóa" as Unlocked
  state "BUG-PATH: HeldSingle - Giữ khóa bậc 1" as HeldSingle
  state "BUG-PATH: HeldReentrant - Giữ khóa bậc 2" as HeldReentrant
  state "REPEATS: ContendedRetry - Chờ lock sống" as ContendedRetry
  state "BREAKS: SwallowedTimeout - Nuốt TimeoutError INV-1" as SwallowedTimeout
  state "BREAKS: PrematureUnlock - Nhả OS lock sớm INV-2" as PrematureUnlock
  state "BREAKS: TrackingClobbered - Xóa nhầm tracking INV-3" as TrackingClobbered

  [*] --> Unlocked
  Unlocked --> HeldSingle: when slot 1 acquires
  HeldSingle --> Unlocked: when slot 1 releases cleanly
  HeldSingle --> HeldReentrant: when slot 2 re-enters same thread
  HeldReentrant --> HeldSingle: when slot 2 releases first
  HeldReentrant --> PrematureUnlock: when slot 1 releases before slot 2
  HeldSingle --> TrackingClobbered: when unheld slot calls release
  Unlocked --> ContendedRetry: when alive metadata blocks acquire
  ContendedRetry --> ContendedRetry: when elapsed below timeout
  ContendedRetry --> HeldSingle: when alive metadata expires
  ContendedRetry --> SwallowedTimeout: when timeout swallowed before assert
  SwallowedTimeout --> [*]
  PrematureUnlock --> [*]
  TrackingClobbered --> [*]

  class SwallowedTimeout breaks
  class PrematureUnlock breaks
  class TrackingClobbered breaks
  class HeldSingle bugPath
  class HeldReentrant bugPath
  class ContendedRetry repeats
```

**Đường dẫn phản chứng tối thiểu (`bug_path`) mục tiêu để shrinker trích xuất:**
```yaml
bug_path_inv1:
  - {from: Unlocked, to: ContendedRetry, when: "alive metadata blocks acquire"}
  - {from: ContendedRetry, to: SwallowedTimeout, when: "timeout swallowed before assert"}
bug_path_inv2:
  - {from: Unlocked, to: HeldSingle, when: "slot 1 acquires"}
  - {from: HeldSingle, to: HeldReentrant, when: "slot 2 re-enters same thread"}
  - {from: HeldReentrant, to: PrematureUnlock, when: "slot 1 releases before slot 2"}
bug_path_inv3:
  - {from: Unlocked, to: HeldSingle, when: "slot 1 acquires"}
  - {from: HeldSingle, to: TrackingClobbered, when: "unheld slot calls release"}
hidden_steps:
  - "write_dead_metadata -> HeldSingle (đường phục hồi stale PID bình thường, đã lược bỏ để tập trung 3 đường dẫn lỗi)"
```

### 4. Thiết Kế Vá 3 Bất Biến Trong `FileMutexLock` (Micro-PR 2)
- **Vá `INV-1`:** Tách ngoại lệ `TimeoutError` tường minh (`except TimeoutError: raise`) trước khối bắt lỗi đọc siêu dữ liệu (`except Exception: pass`) và bỏ phụ thuộc vào câu lệnh `assert` đối với file descriptor khi vòng lặp đã xử lý `TimeoutError`.
- **Vá `INV-2`:** Chuyển quyền giữ `fd` và `thread_lock` dùng chung vào mục theo dõi đang hoạt động theo khóa đường dẫn (`_active_locks`) gắn với bộ đếm tham chiếu (`count`). Mỗi lần `release()` hợp lệ giảm `count` đi `1`, đặt lại trạng thái của thực thể gọi (`is_locked`, `_reentrant`, `_fd`, `_thread_lock_acquired`), và **chỉ mở khóa/đóng/xóa tệp OS cùng nhả `thread_lock` khi `count` chạm `0`**. Cách này giải quyết triệt để cả giải phóng ngược thứ tự lẫn giải phóng lặp hai lần.
- **Vá `INV-3`:** Thêm rào chắn ngay đầu `release()` — nếu thực thể không ở trạng thái `is_locked` thì thoát sớm ngay lập tức, tuyệt đối không chỉnh sửa bảng theo dõi khóa đang hoạt động.

### 5. Lựa Chọn Đã Chốt Bằng Thực Nghiệm (`Experiment-Settled`)
- Đã kiểm chứng trực tiếp bằng chạy `pytest` trên bộ test hiện hành (`8/8 PASS` trong `0.84s`) và đối soát mã nguồn `FileMutexLock` & `TraceRegressionHarness`: xác nhận hành vi nuốt `TimeoutError` thực chất rơi vào `AssertionError` chứ không ghi đè tệp khóa, đồng thời xác nhận `COND-04` chặn chuỗi `"timeout"` trần. Không còn câu hỏi mở nào cần phỏng vấn thêm.

---

## Testing Decisions

- **Nguyên tắc viết test tốt:** Kiểm tra hành vi bên ngoài của `FileMutexLock` (trạng thái khóa, khả năng tái sử dụng, ngoại lệ và nguyên nhân ngoại lệ, sự tồn tại tệp khóa, khả năng tái nhập và mutual exclusion) kết hợp trạng thái công khai của `TraceRegressionHarness` (`status`, `failure_signature`, `replay_offline().passed`); không khóa cứng vào chi tiết nội bộ không cần thiết.
- **Module được kiểm thử:** `FileMutexLock` (trực tiếp + qua replay ngoại tuyến) và đường nối đầu-cuối sang `TraceRegressionHarness`.
- **Tiền lệ trong codebase (Prior Art):**
  - Bộ test hợp đồng & đồng thời hiện hữu của mutex (`test_mutex_hybrid.py` — `8` test).
  - Bộ test đặc tính property-based của harness (`test_door_policy_properties.py`).
  - Bộ test hợp đồng `COND-01..06` và Maskara của hồi quy trace (`test_trace_regression.py`).
- **Cơ chế Outside Check (Red → Green):**
  - **PR 1:** Pipeline fuzz → shrink ($\le 3$ bước) → khóa `LockedRegressionCase` (`status == "locked"`) → `replay_offline().passed is False` cho cả 3 lỗi `INV-1..3`, kèm test đối chứng stub sạch cho `passed is True`.
  - **PR 2:** Cùng 3 `LockedRegressionCase` đó tự chuyển sang `replay_offline().passed is True` sau khi vá `FileMutexLock`, đồng thời fuzz đa hạt giống đạt `0` vi phạm và toàn bộ bộ test mutex cũ tiếp tục xanh `100%`.

---

## Out of Scope

- Không mở rộng fuzzing sang tầng điều phối `peer` đa tiến trình (`subprocess` thật) hay `watchdog` trong lát cắt đầu tiên này.
- Không sửa đổi `TraceRegressionHarness`, `_trace_regression_models`, `door_policy`, hoặc `verifier`.
- Không tạo module công khai hay export mới trong `ccba_harness.__init__` (chỉ cân nhắc promote thành seam dùng chung sau khi lát cắt 1 chứng minh xong hiệu quả).
- Không triển khai học trọng số hành động từ trace cũ (targeted PBT / weighted swarm) ở vòng MVP này.

---

## Further Notes

- Mỗi ticket trong [tickets.md](../issues/bombadil-mutex-pbt-slice/tickets.md) được thiết kế để thực thi trong một phiên sạch (`/ccba-implement` hoặc khởi tạo nhánh qua `/ccba-new-feature`) và kết thúc bằng cổng xác thực tất định `python -m ccba_harness verify-patch`.
- Toàn bộ bộ test mới phải đáp ứng SLA tốc độ `RULE-2.3` (`< 2s` cho fast suite) và đạt `0` vi phạm `ruff` / `mypy` / AST LOC limit (`RULE-2.20`: hàm $\le 50$ dòng, module $\le 800$ dòng).
