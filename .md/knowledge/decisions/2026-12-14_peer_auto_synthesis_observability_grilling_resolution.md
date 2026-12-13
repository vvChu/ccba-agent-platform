# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Cơ Chế `max_turns_reached` & Auto-Synthesis Observability

> **Ngày chốt:** 2026-12-14  
> **Trạng thái:** `[IMPLEMENTED & VERIFIED — Ready for PR (feat/peer-auto-synthesis-observability)]`  
> **Cổng bàn giao:** Fast-Path (`3` tệp nguồn, `~12` LOC, `door-triage`: `PAVED_ROAD`, giữ nguyên tương thích ngược của `inspect_session_liveness`)  
> **ADR-0061 Audit Receipt:** `ccba-platform find-seam --in events.jsonl --out progress --json` $\rightarrow$ `NO_MATCH` (`index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`)

---

## 1. Bối cảnh & Bằng chứng thực đo (`[đo thực tế]`)

Phân tích trực tiếp `~/.grok/sessions/*/updates.jsonl` và `events.jsonl` từ chuỗi thực thi `IDOP-CCBA-WAY` (`6fb16614`) và `PR #1084`:

- **Tần suất chạm trần `max_turns`:** `10/10` phiên `code_review` gần nhất (gồm cả `7/7` phiên hậu restart MCP trên `IDOP-CCBA-WAY`) đều chạm `limit=8` ở Turn 1 (`turn_ended`, `outcome: "cancelled"`, `cancellation_context.reason: "max_turns_reached"`), sau đó tự kích hoạt Turn 2 không-tool (`SYNTHESIS_FALLBACK_PROMPT`) và hoàn tất bình thường. Tương tự, `4` phiên `audit_plan` gần nhất (`5b824bc4`, `64a30bae`, `1d9fde42`, `091c4635`) cũng chạm `limit=9`.
- **Chi phí & độ trễ trung bình (`7` phiên `code_review` hậu restart trên `IDOP-CCBA-WAY`):**
  - Turn 1 (`8` model calls, `26–33` tool calls): trung bình `\$0.3984` / `145.2s`.
  - Turn 2 Auto-Synthesis (`1` model call): trung bình `\$0.1335` / `162.7s`, **KV-cache hit đạt `87%–96%`** (chi phí thực sinh riêng do chuyển turn chỉ khoảng `1–2s` khởi tạo + `~\$0.01` input uncached), tổng thể bắt đúng `16` lỗi blocking thật trong khi mới tiêu thụ `35%` SuperGrok Lite weekly quota.
- **Khoảng trống hiển thị log hiện tại:** `_peer_watchdog.inspect_session_liveness()` chỉ ghép `f"{etype}:{detail}"` từ `evt["outcome"]` nên log chỉ hiện `state=turn_ended:cancelled` mà thiếu `cancellation_context.reason` (`max_turns_reached`) và không có dòng thông báo chuyển pha sang Auto-Synthesis Turn 2.

---

## 2. Các Quyết Định Đã Chốt (`Q1`–`Q2`)

### `Q1` — Chính sách `max_turns` cho `code_review` / `arch_audit`
- **Quyết định:** Giữ nguyên `max_turns = 8` (`code_review`, `arch_audit`) và `max_turns = 9` (`audit_plan`). Coi mô hình 2 pha (*8 turns đọc sâu codebase $\rightarrow$ 1 turn Auto-Synthesis không-tool tận dụng KV-cache*) là hành vi mặc định có chủ đích; giữ nguyên system prompt và `build_turn_budget_reminder` để không làm xáo trộn prefix KV-cache.

### `Q2` — Micro-patch Observability (`3` tệp, `~12` LOC, mọi module `< 650` LOC)
1. **`packages/ccba-harness/src/ccba_harness/_peer_watchdog.py`** (`641 -> ~644/650` LOC):
   - Trong `inspect_session_liveness()`, khi `etype == "turn_ended"` và `evt.get("cancellation_context")` là `dict` có `reason` khớp mẫu an toàn `^[a-z0-9_-]{1,40}$`, trả về `f"{etype}:{detail}({reason})"` (ví dụ `turn_ended:cancelled(max_turns_reached)`). Các sự kiện khác giữ nguyên định dạng cũ.
2. **`packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py`** (`606 -> 607/650` LOC):
   - Thêm prefix `"[PEER-AUTO-SYNTHESIS]"` vào `_PROGRESS_LINE_PREFIXES` để cả 3 kênh (MCP progress, stderr, progress log) nhận diện và cho phép đi qua bộ lọc an toàn.
3. **`packages/ccba-harness/src/ccba_harness/peer.py`** (`614 -> ~622/650` LOC):
   - Ngay tại điểm `is_max_turns_exhausted(eff_sid)` kích hoạt Turn 2 trong `_dispatch_grok_candidate()`, xác định lý do:
     `reason = "max_turns_reached" if "max_turns_reached" in str(inspect_session_liveness(eff_sid)[0] or "") else "preamble_only_stop"`.
   - Phát 1 dòng log chuẩn qua `_safe_write_stderr(f"{msg}\n")` + `append_live_progress_line(msg)` (an toàn single-writer dưới `CCBA_PEER_MCP_MANAGED=1`):
     `[PEER-AUTO-SYNTHESIS] model=<candidate> sid=<eff_sid[:8]> reason=<reason> -> turn2_synthesis`.

---

## 3. Kế Hoạch & Kết Quả Kiểm Chứng (`[đo thực tế]` trên `/tmp/wt-peer-auto-synth`)

1. **Định mức kích thước & AST (`< 650` LOC / module, `<= 50` LOC / function):**
   - `packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py`: `621/650` LOC.
   - `packages/ccba-harness/src/ccba_harness/_peer_watchdog.py`: `639/650` LOC.
   - `packages/ccba-harness/src/ccba_harness/peer.py`: `631/650` LOC.
2. **Unit tests & Verification Harness:**
   - `pytest` (`test_peer.py`, `test_peer_failover.py`, `test_peer_review_hardening.py`, `test_peer_mcp.py`, `test_peer_telemetry.py`): `141 passed in 3.40s`.
   - `ccba_harness verify-patch --preset ci`: `7/7 PASS` (`ruff check`, `ruff format --check`, `mypy packages/*/src`, `pytest`, `validate_skills.py --enforce-gpi`, `compile_catalog.py --check`, `sync_hub_adr_matrix.py --check`).
   - `run_verify_harness.py`: `8 passed in 0.34s`.
   - `door-triage --logic-loc 18`: `PAVED_ROAD`, `status: ok`.
3. **Outside Checks (độc lập):**
   - *Outside Check 1 (Real session replay `18505ee6` truncated tại dòng `593`):* `inspect_session_liveness` trả về `'turn_ended:cancelled(max_turns_reached)'`.
   - *Outside Check 2 (End-to-end 2-turn mock `grok` qua `ccba-harness peer-dispatch`):* exit `0`, ghi sạch cả `[PEER-PROGRESS] ... state=turn_ended:cancelled(max_turns_reached)` lẫn `[PEER-AUTO-SYNTHESIS] model=grok-4.7 sid=2f131b11 reason=max_turns_reached -> turn2_synthesis` qua stderr và `live_progress.log`.
4. **Docs Hygiene:** `wiki_health_linter.py` (`100% PASS`) & `validate_docs.py --changed` (`0` issues).
