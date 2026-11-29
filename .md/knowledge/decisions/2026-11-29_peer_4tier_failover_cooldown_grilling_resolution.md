# Biên Bản Phỏng Vấn Grilling & Triển Khai Peer Failover 4 Tầng, Quota Cooldown & Sửa Lỗi `peer-co-review`

> **Ngày chốt Grilling & Triển khai:** `2026-11-29` | **Baseline Hub:** `main` @ `2b09abd4` | **Nhánh:** `feat/peer-4tier-failover-cooldown` | **Trạng thái:** `COMPLETED (PR #933 @ d2bf4acc)`
> **Biên lai Đối soát Seam ([ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md)):**
> - `ccba-platform find-seam --in prompt,profile --out verdict,telemetry --json` $\rightarrow$ tái sử dụng Seam hiện hữu `ccba_harness.peer` (`0` Public Seam mới, `index_sha256: 29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49`)
> - Các module tác động: [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py), [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py).
> **Impact-Based Handoff Gate ([ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)):** `ONE_WAY_DOOR` (`PUBLIC_API_SEAM` `ccba_harness.peer`) $\rightarrow$ đã vượt qua **Cross-Family Peer Plan Audit 2 vòng trên `claude-opus-4-6`** (`3cb70b2a-4c3c-4022-9667-d095ee8452cc` $\to$ `1cce1cf9-e0cd-445c-9ca5-54a06e69cb1a` **`APPROVE_PLAN`**, `risk_score: 2`, `blocking_conditions: 0`).

---

## 1. Bối Cảnh & Bằng Chứng Tiền Triển Khai (Canary + Live Quota Capture)

1. **Rà soát 107 models trên CCBA AI Gateway (`http://100.83.192.30:8090/v1`) & lỗi phối hợp khi Grok hết hạn ngạch:**
   - Thực thi Canary trực tiếp trên `claude-opus-5-5-high` (`audit_direct`, session `d8f30ecf-e8a9-4615-b2fb-f72d9e85f8b6`, `25.06s`): chứng minh mô hình có suy luận thật (`~14s` `phase_changed:streaming_reasoning` và block `"type": "reasoning"` trong `chat_history.jsonl`), nhưng `grok usage` trả về `reasoningTokens: 0` $\rightarrow$ gây báo động giả `COND-DEGRADED-REASONING`. Giải pháp: **Option A (`recover_session_reasoning_tokens`)** quét ngược `chat_history.jsonl` đến ranh giới `"type": "user"` gần nhất với ngưỡng `min_tokens=50`.
   - Bắt sống lỗi hết quota thực tế của `grok-4.7` tại session `ae0f09d8-39e5-4f6e-baab-47eaf0d7db60/updates.jsonl`: `"stop_reason":"rate_limit"`, `"is_rate_limited":true`, `"API error (status 429 Too Many Requests): subscription:free-usage-exhausted"`.
   - Lỗ hổng `peer-co-review`: [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py) truyền cứng `model=spec.get("model")` khiến worker bỏ qua toàn bộ chuỗi fallback khi model chính hết quota.

---

## 2. Bảng Chốt `4/4` Quyết Định Grilling (`Q1`–`Q4`)

| Mã | Chủ đề Frontier | Quyết định đã khóa & Ràng buộc thực thi |
| :---: | :--- | :--- |
| **`Q1`** | **Cấu hình Fallback 4 tầng chéo họ & tương thích ngược** | Thứ tự 4 tầng: **Tier 1** xAI (`grok-4.7`) $\to$ **Tier 2** Anthropic (`claude-opus-5-5-high` / `claude-opus-4-6`) $\to$ **Tier 3** Google Gemini 4 (`gemini-4-carbon-high` / `gemini-4-hydrogen-xhigh` / `gemini-38-flash`) $\to$ **Tier 4** Local DGX GPU `\$0` (`qwen-local` / `local-coder`, bỏ qua khi `prompt_bytes > CCBA_PEER_LOCAL_PROMPT_MAX_BYTES=40960`; `deep_spec_audit` fail-closed không có Tier 4). Giữ nguyên key `fallback_model` bằng model fallback đầu tiên khác `spec["model"]`. |
| **`Q2`** | **Selective User-Level Quota Cooldown** | Lưu tại `~/.grok/.ccba_quota_cooldown.json` (override `CCBA_PEER_COOLDOWN_FILE`, cô lập/tắt mặc định dưới `PYTEST_CURRENT_TEST` nếu không override), ghi atomic dưới `FileMutexLock`, TTL mặc định `1800s` (`CCBA_PEER_COOLDOWN_TTL`). Chỉ ghi cooldown khi lỗi thuộc lớp `QUOTA_EXHAUSTED` phát hiện qua `stderr`, `stdout` hoặc đuôi `64 KB` của `updates.jsonl`. Fail-open nếu toàn bộ ứng viên đang cooldown; bỏ qua khi có `--model` tường minh hoặc `CCBA_PEER_IGNORE_COOLDOWN=1`. |
| **`Q3`** | **Observability, Same-Family Advisory & FinOps** | Gắn `COND-SAME-FAMILY-REVIEW (blocking=False, source_profile="failover")` khi fallback chạy trên `gemini-*`, giữ nguyên schema `PeerVerdictTelemetry` (`extra="forbid"`). CLI `[PEER-SUMMARY]` nối hậu tố `| Model: <model> [FALLBACK] [SAME-FAMILY]` sau `Session ID:` để giữ tương thích test tiền tố; `--dry-run` hiển thị `Fallback Chain`. Bổ sung `grok`, `opus`, `carbon`/`hydrogen`/`neon` vào `_MODEL_FAMILY_RATE_CARDS` trong [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py). |
| **`Q4`** | **Sửa `peer-co-review`, Đóng gói 1 Atomic PR & Local Proxy Config** | Gỡ `model=spec.get("model")` khỏi `_run_co_review_workers` trong [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py) để các worker hưởng trọn chuỗi fallback 4 tầng. Đóng gói gọn trong `packages/ccba-harness` + tests + SOP docs; giữ nguyên cấu hình `~/.grok/config.toml` đang hoạt động ổn định với Option A. |

---

## 3. Thẩm Định Độc Lập Chéo Họ (`claude-opus-4-6` Plan Audit — ADR-0067)

| Vòng | Model | Session ID | Phán quyết | Risk | Blocking | Tóm tắt Kết quả |
| :---: | :--- | :--- | :---: | :-: | :-: | :--- |
| **Pass 1** | `claude-opus-4-6` | `3cb70b2a-4c3c-4022-9667-d095ee8452cc` | `REVISE_PLAN` | `3` | `2` | Chặn `COND-01` (khớp cấu trúc `PeerVerdictTelemetry` + giới hạn LOC) & `COND-02` (ràng buộc `updates.jsonl` + fail-open/cooldown bypass), kèm `COND-03..07` (`blocking: false`). |
| **Pass 2** | `claude-opus-4-6` | `1cce1cf9-e0cd-445c-9ca5-54a06e69cb1a` | **`APPROVE_PLAN`** | `2` | **`0`** | Xác nhận khép sạch `COND-01..07`; bổ sung 4 ghi chú nối dây `COND-P2-01..04` (`blocking: false`), tất cả đã được tiếp thu 100% vào code. |

### Ma trận Phân loại Điều kiện (§20.3 3-Label Triage Matrix)

| ID | Vòng | Phân loại | Áp dụng trong Triển khai |
| :--- | :---: | :--- | :--- |
| `COND-01..02` | Pass 1 *(blocking)* | `[ADOPT_AS_IS]` | Tách `_peer_failover.py` giữ `peer.py <= 781/800` LOC; bảo toàn `PeerVerdictTelemetry` (`extra="forbid"`); đọc tối đa `64 KB` cuối `updates.jsonl`; ghi atomic dưới `FileMutexLock`; fail-open khi hết ứng viên; cô lập cooldown trong pytest. |
| `COND-03..07` | Pass 1 *(advisory)* | `[ADOPT_AS_IS]` | Thêm `format_summary_model_suffix` hậu `Session ID:`; chuẩn hóa ngưỡng `min_tokens=50` cho `recover_session_reasoning_tokens`; bao phủ test unit trong [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py). |
| `COND-P2-01..04` | Pass 2 *(advisory)* | `[ADOPT_AS_IS]` | Nối `diag_out` qua đủ chuỗi `_spawn_and_poll_grok` (giữ nguyên 5 positional args & return 2-tuple cho test cũ) $\to$ `_run_single_grok_attempt` $\to$ `_execute_candidate_once` $\to$ `_dispatch_grok_candidate` (kể cả synthesis recursion) $\to$ `invoke_grok_cli`. |

---

## 4. Tóm Tắt Thay Đổi Đã Triển Khai

1. **Tạo mới [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py):** Quản lý selective quota cooldown (`load_active_cooldowns`, `record_quota_cooldown`), phân loại lỗi quota từ `stderr`/`stdout`/tail 64 KB `updates.jsonl`, lọc ứng viên theo `CCBA_PEER_LOCAL_PROMPT_MAX_BYTES` (`40,960` bytes) & cooldown, vòng lặp `run_candidates_with_failover`, `format_summary_model_suffix`, và `recover_session_reasoning_tokens` (`min_tokens=50`).
2. **Cập nhật [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) & [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py):** Cấu hình 4 tầng `fallback_models` trên cả 8 `PROFILE_SPECS`, nâng cấp `_resolve_target_models()`, nối `diag_out` qua từng lượt thử, giữ nguyên hàm công khai & budget `< 800` LOC / module (`fn <= 50` LOC).
3. **Sửa lỗi [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py):** Xóa `model=spec.get("model")` trong `_run_co_review_workers` để `peer-co-review` dùng trọn chuỗi failover 4 tầng.
4. **Cập nhật [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) & [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py):** Gắn `COND-SAME-FAMILY-REVIEW (blocking=False)` khi fallback sang `gemini-*`, tích hợp `recover_session_reasoning_tokens`, hiển thị `[FALLBACK]` / `[SAME-FAMILY]` & `Fallback Chain`, và bổ sung rate cards cho `grok`, `opus`, `carbon`/`hydrogen`/`neon`.
5. **Kiểm thử & Tài liệu SOP:** Cập nhật [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py), [`test_telemetry.py`](../../../packages/ccba-harness/tests/test_telemetry.py), thêm [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py), đồng bộ [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md) và [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md).
