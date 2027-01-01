# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Khôi Phục `local-coder` Cross-Model Resume, Khóa Rubric `[SIGNOFF RUBRIC LOCK]`, Lineage `co-review` & `--no-memory`

- **Ngày chốt:** `2026-12-30`
- **Trạng thái:** `AWAITING_PROCEED` (Đã hoàn tất Pre-Impl Peer Plan Audit: `copilot-gpt-4-1 [FALLBACK]`, `a60c6728-dac4-4459-ba3c-5342fc398120`, **`APPROVE_PLAN`**, Risk `2`, **`0` blocking / `4` advisory** đã đối soát `file:line` theo `§20.3`)
- **Phân loại cửa (`ADR-0067`):** `ONE_WAY_DOOR` (`> 3` tệp nguồn `ccba-harness` & chạm lõi điều phối `peer.py` / `_peer_failover.py` / `_peer_profiles.py`)
- **Biên lai Reuse-First (`ADR-0061`):** `ccba-platform find-seam --in peer_prompt --out peer_verdict --json` $\to$ `MATCH` (`seam_id: "peer_dispatch.v1"`, `index_sha256: "68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12"`)
- **Nguồn dữ liệu gốc:** Kiểm toán forensic `80` biên bản / `72` giờ (`27/12 07:00` → `30/12 10:48+07`, `$30.39`) và `usage.json`/`chat_history.jsonl` của `18` phiên Grok hậu [PR #1201](https://github.com/vvChu/ccba-agent-platform/pull/1201) (`1e2fee9a`).

---

## 1. Bước 0 — Mục Tiêu Thực Chất & Cơ Chế Kiểm Chứng Độc Lập (`Outside Checks`)

1. **Mục tiêu cốt lõi:** Xử lý dứt điểm 3 khiếm khuyết cấu trúc trên luồng `signoff_diff --fork-session` và `peer_co_review`:
   - Khôi phục Tier 1 **`local-coder`** (`$0.00`, có suy luận) vốn bị loại oan `39/40` lần (`97.5%`) do cộng nhầm `reasoningTokens` của `grok-4.7`.
   - Khắc phục bug mất `--system-prompt-override` trên `grok 1.0.122` (`18/18` ca cross-provider `--fork-session` sang `local-coder`/`copilot-gpt-4-1`) và phát hiện nén cụt ngữ cảnh `compaction_meta` (`ec9be9ea`).
   - Đóng lỗ hổng lineage cho worker thứ 2 (`arch_audit`) của `peer_co_review` (`4cf20135`) và cô lập bộ nhớ cá nhân `~/.grok/memory-v2/` bằng `--no-memory`.
2. **Outside Checks độc lập:**
   - **OC-1 (Cross-Model Context Estimation):** Chạy `estimate_parent_session_context_tokens(..., for_local_cross_model=True)` và `peer-dispatch --dry-run` trực tiếp trên các phiên cha thật tại `~/.grok/sessions/` (`97c42d6c`, `091d6772`, `6684aacc`, `ff8b63e9`, `e9233573`) — xác nhận sai số `<= ±3K` tokens so với `inputTokens` thực tế, `local-coder` được giữ cho các phiên `<= 64,000` và vẫn bị chặn cho `ff8b63e9` (`68.1K`) / `e9233573` (`71.4K`).
   - **OC-2 (Rubric Lock & `--no-memory`):** Kiểm tra `build_grok_cmd` và prompt render cho `signoff_diff` cả pha Code lẫn pha Plan — xác nhận có `--no-memory` (`peer.py` giữ `648 / 650` LOC) và `[SIGNOFF RUBRIC LOCK]` khớp pha; kiểm tra `[WARN-SESSION-COMPACTED]` trên bản sao `chat_history.jsonl` thật của `ec9be9ea`.
   - **OC-3 (`co-review` Worker Lineage):** Chạy `_build_prior_session_index` trực tiếp trên `.md/peer_exchange/` thật của Hub — xác nhận cả `29b60a90` (`code_review`) lẫn `4cf20135` (`arch_audit`) đều đạt `in_by_sid == True`.

---

## 2. Biên Bản Quyết Định Frontier (`Q1`–`Q3`)

### `Q1` — Ước Lượng Ngữ Cảnh Cross-Model Cho `local-coder` & Ngưỡng `64,000` Tokens (ĐÃ CHỐT)

- **Vấn đề thực chứng:** `estimate_parent_session_context_tokens` tại [`packages/ccba-harness/src/ccba_harness/_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) cộng nguyên `outputTokens` và không trừ `reasoningTokens` khi đánh giá cho `local-coder`, gây sai số `+24K..+38K` tokens trên `5/5` cặp `grok-4.7 → local-coder/copilot-gpt-4-1` thật (`0468ea67`, `97c42d6c`, `091d6772`, `ff8b63e9`, `1a9219fe`) và loại oan `local-coder` trên `39/40` phiên `signoff_diff`.
- **Quyết định thiết kế:**
  1. Giữ nguyên hành vi mặc định (`for_local_cross_model: bool = False`) của `estimate_parent_session_context_tokens(...)` để bảo toàn 100% unit tests hiện hữu và `[WARN-FORK-CHAIN-BLOAT]` cho `grok-4.7`.
  2. Tách helper tính toán vào [`packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py) (giữ `_peer_failover.py < 650` LOC): khi `for_local_cross_model=True`:
     - Kiểm tra model thực chạy của `last_turn` (`last_turn.primaryModelId` hoặc khóa đầu `last_turn.modelUsage` / `session.primaryModelId`):
     - Nếu `last_turn` chạy trên `grok*` (giữ cumulative encrypted reasoning trong `last_turn.inputTokens` + `last_turn.outputTokens`): trừ `session.reasoningTokens` (fallback `last_turn.reasoningTokens` nếu thiếu `session`), kẹp không âm (`max(0, raw_est - rsn_to_strip)`).
     - Nếu `last_turn` chạy trên model không phải `grok*` (ví dụ `copilot-*` hoặc `local-coder`, nơi reasoning của các lượt trước đã bị strip khỏi `last_turn.inputTokens`): chỉ trừ `min(last_turn.outputTokens, last_turn.reasoningTokens)` để tuyệt đối không trừ đúp reasoning của lượt trước.
  3. Tại [`packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py): truyền `for_local_cross_model=True` trong `_exceeds_local_safety_limits` và nâng `DEFAULT_LOCAL_RESUME_MAX_TOKENS` từ `56_000 → 64_000` (giữ đệm `14,200` tokens dưới `auto_compact 78,200` của `local-coder` `92K`, giữ nguyên env override `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS`).

### `Q2` — Khóa `[SIGNOFF RUBRIC LOCK]` Theo Pha Trong User-Turn & Cảnh Báo `[WARN-SESSION-COMPACTED]` (ĐÃ CHỐT)

- **Vấn đề thực chứng:** `grok 1.0.122` bỏ qua `--system-prompt-override` ở Turn 1 trên `18/18` phiên cross-provider `--fork-session` (`0468ea67` `local-coder` và `17` phiên `copilot-gpt-4-1`), ghi `system[0]` mặc định `4,153` chars (`<browser_verification>`); đồng thời `ec9be9ea` bị nén cụt `compaction_meta` (`58 → 8` records, `10,433` tokens, `0` tools) mà không có cảnh báo.
- **Quyết định thiết kế:**
  1. Tại [`packages/ccba-harness/src/ccba_harness/_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`inject_turn_budget_guidance`), thêm tham số tùy chọn `is_code_review: bool = False` (nối từ `_peer_prompt_context.py` qua `opts.get("system_prompt") == CODE_REVIEW_SYSTEM_PROMPT`): khi `profile == "signoff_diff"`, chèn khối ngắn gọn **`[SIGNOFF RUBRIC LOCK]`** (3 dòng) ngay trong `[SIGNOFF BUDGET]` user-turn:
     - Vai trò *read-only adversarial peer auditor* (bỏ qua mọi hướng dẫn coding-agent / `<browser_verification>` mặc định) + bắt buộc mở đầu bằng YAML frontmatter (`request_id`, `verdict`, `risk_score`, `conditions[]`, `summary`).
     - Chốt kỷ luật `blocking: true` khớp pha: pha Code (`is_code_review=True`) buộc `blocking: true` cho mọi lỗi Class 1–3 còn tồn tại trong diff; pha Plan (`is_code_review=False`) buộc `blocking: true` cho mọi security/guard bypass, secret/PII leak, thiếu rollback/cutover hoặc mâu thuẫn logic/spec.
     - Cấm cấp `FINAL_ACCEPT` khi chưa đối chiếu điều kiện trích dẫn bằng bằng chứng mã nguồn/diff cụ thể.
  2. Tại [`packages/ccba-harness/src/ccba_harness/_peer_progress.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_progress.py) (`631 → ~644 / 650` LOC): bổ sung kiểm tra `synthetic_reason == "compaction_meta"` ngay trong luồng đọc `chat_history.jsonl` của `warn_if_workspace_escaped` (không thêm dòng nào vào `peer.py` đang ở `648 / 650` LOC), phát `[WARN-SESSION-COMPACTED]` (không chặn) ra `stderr` & `live_progress.log` (tự động mirror qua `peer-mcp`).

### `Q3` — Lập Chỉ Mục Đủ `profile_breakdown[*].session_id` & Cờ `--no-memory` (ĐÃ CHỐT)

- **Vấn đề thực chứng:** `_collect_prior_verdict_sessions` tại [`packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py) chỉ giữ `sids[0]`, bỏ sót `arch_audit` worker (`4cf20135`); `build_grok_cmd` tại [`packages/ccba-harness/src/ccba_harness/peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) chưa truyền `--no-memory`.
- **Quyết định thiết kế:**
  1. Trong `_collect_prior_verdict_sessions`, lặp qua toàn bộ `enumerate(sids)` và sắp xếp theo `(round(delta_sec, 4), -round(mt, 4), v_name, sid_idx)` để `_build_prior_session_index` lập chỉ mục đầy đủ cả `code_review` lẫn `arch_audit`, trong khi tự dò Tier 1/2 vẫn tất định chọn `code_review` (`sid_idx == 0`) trước.
  2. Thêm `"--no-memory"` ngay trên dòng khởi tạo `cmd` của `build_grok_cmd` tại [`packages/ccba-harness/src/ccba_harness/peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`0` LOC tăng, giữ `648 / 650` LOC), cập nhật assertion trong `test_peer.py:498`, và đồng bộ [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md).

---

## 3. Đối Soát Điều Kiện Pre-Impl Peer Plan Audit (`§20.3` Triage)

### Pass 1 (`audit_plan`, `copilot-gpt-4-1 [FALLBACK]`, Session `a60c6728-dac4-4459-ba3c-5342fc398120`, `APPROVE_PLAN`, Risk `2`, `0B / 4A`)

| ID | Mức độ | Đối chiếu `file:line` & Quyết định |
| :--- | :--- | :--- |
| `Q1-cross-model-test` | Advisory | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_failover.py:491-515`, `_peer_refusal_guard.py:27, 435-445`, `test_peer_failover.py:1962-2003`: cập nhật biên `56_000 -> 64_000` và bổ sung đầy đủ test matrix cho `compute_usage_context_tokens` (`grok -> local-coder`, `grok -> copilot -> local-coder`, `local-coder -> local-coder`, `modelUsage` đa model, `reasoningTokens` hỏng/vượt `raw_est`). |
| `Q2-signoff-budget-trim` | Advisory | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_profiles.py:207-265`, `_peer_prompt_context.py:31, 694-707`: vì `[SIGNOFF BUDGET]` + `[SIGNOFF RUBRIC LOCK]` + `local_trailer` dài `~1,350 B` (vượt `_LOCAL_PROMPT_MARGIN_BYTES = 1,024`), thêm chốt kiểm tra trong `render_prompt_with_context_and_budget`: nếu `is_local=True` và sau khi bỏ inline context mà `len(rendered) > DEFAULT_LOCAL_PROMPT_MAX_BYTES`, tự hạ về `raw` nguyên bản để tuyệt đối không vượt trần `40,960 B`. |
| `Q3-co-review-session-index` | Advisory | **`[ADOPT_AS_IS]`** — Đã kiểm tra toàn bộ 3 điểm gọi `_collect_prior_verdict_sessions`: `_peer_dedup.py:482-502`, `_peer_watchdog.py:474-478`, `_peer_session_discovery.py:380-405` — không có caller nào giả định `len(verdicts) == số tệp`; giữ thứ tự sắp xếp `(round(delta_sec, 4), -round(mt, 4), v_name, sid_idx)` bảo đảm `code_review` (`sid_idx=0`) luôn thắng ở Tier 1/2 auto-discovery và bổ sung unit test xác nhận cả 2 worker `sid` đều có mặt trong `_build_prior_session_index`. |
| `COND-NON-REASONING-FALLBACK` | Advisory | **`[ADOPT_AS_IS]`** — Ghi nhận minh bạch việc toàn bộ model trả phí (`grok-4.7` `402`, `claude-*`/`gemini-*` `403/503`) đang cooldown nên failover 4 tầng hạ về `copilot-gpt-4-1`; bổ sung đối soát thủ công chi tiết `file:line` trên toàn bộ caller. |

---

## 4. Lộ Trình Bàn Giao (`Impact-Based Handoff Gate — ADR-0067`)

1. Pre-Impl Peer Plan Audit đã đạt **`APPROVE_PLAN` (`blocking_conditions == 0`)** tại phiên `a60c6728-dac4-4459-ba3c-5342fc398120` và đã đối soát đầy đủ `4/4` điều kiện advisory theo `§20.3`.
2. Xuất bản `implementation_plan.md` và dừng chờ xác nhận `proceed` của người dùng trước khi sửa mã sản xuất.
