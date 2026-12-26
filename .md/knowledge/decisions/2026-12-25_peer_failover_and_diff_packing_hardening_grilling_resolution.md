# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`): Tối Ưu Failover `ACCOUNT_FORBIDDEN`/`402` & Auto-Diff Exclusion Cho `ccba-peer`

> **Ngày chốt:** 2026-12-25  
> **Trạng thái:** `IMPLEMENTED & VERIFIED` — Commit `b7424b71` trên nhánh `feat/peer-failover-and-diff-exclusion` (`/tmp/wt-peer-failover-diff`, sẵn sàng mở PR; Pre-Impl `715fdddc` $\to$ `30e274f6` `APPROVE_PLAN`, Post-Impl `0d4bf5ca` `APPROVE_WITH_CONDITIONS` Risk `2`, `0` blocking, `verify-patch --preset ci` `8/8` PASS, `310/310` tests PASS)  
> **Seam Receipt (`ADR-0061`):** `status: MATCH` (`peer_dispatch.v1`, `ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`), `index_sha256: 4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`  
> **Phạm vi tác động:** `5` tệp nguồn `ccba-harness` (`> 3` tệp, phạm vi Seam `peer_dispatch.v1` — thuộc nhánh bắt buộc Peer Plan Audit theo `ADR-0067`)

---

## 1. Bối Cảnh & Bằng Chứng Thực Đo

Từ kiểm toán trực tiếp 2 phiên thực chiến ngày 2026-12-25 (`b073395c-3ccc-4436-aae5-3a15ba8c5eda` và `c06fe66c-ed5f-4587-9dcb-7f90e3595b99`) cùng `updates.jsonl` / `chat_history.jsonl`:

1. **Auto-Diff Injection bị vô hiệu bởi `docs/index.html` (`248,222 B`):** Trong PR `#1184` (`task-372`, phiên `0a3426ee`), `docs/index.html` bị `_is_non_production_review_path` xếp vào `prod` và không nằm trong `_is_excluded_diff_path`. Hunk diff minified vượt trần `24 KB` → đẩy vào `om_prod` → kích hoạt `if is_np and om_prod: continue` (`_peer_prompt_context.py:294`), loại sạch toàn bộ `16` tệp `.md`/`tests/` còn lại ra `[OMITTED FROM INLINE DIFF]` dù mới dùng ~`2 KB / 24 KB`, buộc `local-coder` tốn `20` tool calls / `88s`. Ngoài ra, nếu đưa `docs/index.html` vào `target_files`, `compute_target_files_bytes` vượt trần `160 KB` khiến `local-coder` bị bỏ qua và rơi xuống `copilot-gpt-4-1` không reasoning (tương tự `task-201`).
2. **LiteLLM che mặt nạ `ACCOUNT_FORBIDDEN` bằng `429 all_deployments_in_cooldown (180s)` + chờ `15s`:** Trên cả 3 phiên `af9305d4`, `5b41b7dc`, `2bbd588b`, `updates.jsonl` ghi `[1] 503 ACCOUNT_FORBIDDEN` (`ts+0s`), `[2] 503 ACCOUNT_FORBIDDEN` (`ts+2s`), `[3] 429 all_deployments_in_cooldown: Try again in 180 seconds` (`ts+6s`), rồi đến `ts+15s` watchdog mới abort. Vì `_signals_from_turn_events` chỉ đọc event `retrying` cuối cùng, lỗi `ACCOUNT_FORBIDDEN` bị hạ nhầm thành `QUOTA_EXHAUSTED` (cooldown `180s` thay vì `14,400s`), khiến mỗi phiên đều đâm lại vào tài khoản bị `TOS_VIOLATION` và lãng phí `16–17s`.
3. **Lỗi hết số dư tài khoản (`402` / `INSUFFICIENT_BALANCE`) chỉ cooldown `30` phút:** `_SUBSCRIPTION_EXHAUSTION_RE` chưa khớp `status 402 Payment Required` (`Grok Build usage balance exhausted`) và `INSUFFICIENT_BALANCE`, nên cứ mỗi `1800s` hệ thống lại gọi lại các model đã cạn số dư.

---

## 2. Bảng Quyết Định Chốt (`Q1`–`Q4`)

| Câu hỏi | Quyết định chốt | Ràng buộc bảo toàn |
| :---: | :--- | :--- |
| **`Q1`** | Gom trọn **A + B + C** vào **1 Micro-PR** trong `ccba-harness`; tách **D1** (gỡ tài khoản `TOS_VIOLATION` / nạp credit trên gateway) ra thao tác hạ tầng ngoài repo; hoãn **D2** (`--no-memory --no-plan` / skill reminder overhead) sang benchmark độc lập. | Giữ `peer.py` bất biến (`648 / 650L`, `RULE-2.20`); không tắt `--tools` ở Turn 2 Auto-Synthesis (bảo toàn KV-cache); không nâng `local-coder` turn cap `4`. |
| **`Q2`** | Đưa `docs/index.html` cùng nhóm artifact minified/sourcemap (`*.min.js`, `*.min.css`, `*.map`) vào `_DIFF_EXCLUDED_PATHSPECS` + `_is_excluded_diff_path` (`_peer_prompt_context.py`), đồng thời bỏ qua nhóm loại trừ này khi cộng byte trong `compute_target_files_bytes` (`_peer_refusal_guard.py`). | Giữ nguyên 100% Hypothesis PBT `strict prod-first` (`test_peer_prompt_context.py:345`); không sửa `_is_non_production_review_path` trong `_door_evidence.py` để tránh hở cổng `audit_direct` trên Spoke web; vẫn ghi `reviewed_files_sha256` đầy đủ. |
| **`Q3`** | Trong `_peer_failover_signals.py`, quét toàn bộ `retry_state` của current turn (khi lượt kết thúc lỗi/cancelled hoặc chưa hồi phục theo `is_unrecovered_retry_gap`): nếu bất kỳ attempt nào khớp `_ACCOUNT_FORBIDDEN_RE`, nâng cấp phân loại lên `ACCOUNT_FORBIDDEN` (cooldown `4h`) kể cả khi attempt sau bị bọc thành `429 all_deployments_in_cooldown`. Trong `_peer_watchdog.py`, tách ngưỡng abort nhanh `ACCOUNT_FORBIDDEN_ABORT_AGE_SECONDS = 3.0s` riêng cho `ACCOUNT_FORBIDDEN`. | Giữ nguyên `STUCK_QUOTA_RETRY_AGE_SECONDS = 15.0s` cho `429 Cooldown wait` nhằm bảo toàn contract test `test_peer_failover.py:2098-2099`; giữ nguyên ranh giới phân tách `SANDBOX_PROXY_BLOCKED`. |
| **`Q4`** | Bổ sung `_BILLING_EXHAUSTION_RE` (`payment\s+required`, `\bstatus\s+402\b`, `usage\s+balance\s+exhausted`, `insufficient[_ ](?:account[_ ])?(?:balance\|credit\|credits)`, `credit\s+balance\s+is\s+too\s+low`) nối chung vào nhánh long-TTL `4h` (`DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS = 14400.0`) của `_resolve_cooldown_ttl` và nhánh terminal của `has_terminal_quota_retry`. | Giữ nguyên reason code `QUOTA_EXHAUSTED` để không phá `test_peer_failover.py:123`; tôn trọng `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`, `CCBA_PEER_COOLDOWN_TTL` và lệnh xả `ccba-harness peer-cooldown --clear`. |

---

## 3. Kế Hoạch Kiểm Chứng Độc Lập (*Outside Checks*)

1. **Replay Test 1 (`docs/index.html` + minified artifacts):** Tạo repo git giả lập có `docs/index.html` (`> 30 KB` diff minified) + tệp `.md`/`tests/` → xác minh `enrich_prompt_with_workspace_context` trả `diff_complete` (`5` turns) với đầy đủ diff `.md`/`tests/`, và `compute_target_files_bytes` bỏ qua `docs/index.html` / `*.min.js` nên không loại nhầm `local-coder`.
2. **Replay Test 2 (Masked `ACCOUNT_FORBIDDEN` + `3.0s` abort):** Nạp chuỗi `updates.jsonl` verbatim từ `af9305d4` (`[503 ACCOUNT_FORBIDDEN, 503 ACCOUNT_FORBIDDEN, 429 all_deployments_in_cooldown (180s)]`) → xác minh:
   - `_should_abort_liveness_state("phase_changed:waiting_for_model", 3.0, sid)` trả `True` ngay sau attempt `ACCOUNT_FORBIDDEN`, trong khi ca `429 Cooldown wait` vẫn trả `False` ở `10.0s` và `True` ở `15.0s`.
   - `handle_candidate_failure` trả `"ACCOUNT_FORBIDDEN"` và ghi cooldown `14,400s` (4h) thay vì `180s`.
3. **Replay Test 3 (`402` / `INSUFFICIENT_BALANCE` 4h TTL):** Xác minh `_resolve_cooldown_ttl` trả `14,400s` cho `402 Payment Required: Grok Build usage balance exhausted` và `INSUFFICIENT_BALANCE`, `classify_dispatch_failure` giữ nguyên `"QUOTA_EXHAUSTED"`, và `has_terminal_quota_retry` trả `True`.
4. **Cổng chất lượng & tài liệu:** `.venv/bin/python -m pytest packages/ccba-harness/tests/test_peer*.py -q`, `.venv/bin/python -m ccba_harness verify-patch --preset ci`, `door-triage`, và Post-Impl `ccba-peer` `code_review`.

---

## 4. Nhật Ký Đối Soát Peer Plan Audit (`§20.3`)

### Pass 1 — `audit_plan` (`715fdddc-7f72-44a3-a2a8-96f2d20976b5`, `copilot-gpt-4-1 [FALLBACK]`, `APPROVE_WITH_CONDITIONS`, Risk `3`, `4` Blocking / `2` Advisory)

Biên bản: `.md/peer_exchange/grok_plan_peer_failover_and_diff_packing.md`.

| Điều kiện | Blocking | Phân loại `§20.3` | Bằng chứng mã nguồn (`file:line`) & Giải pháp tích hợp |
| :--- | :---: | :---: | :--- |
| **`circular-import-guard`** | `true` | `[ADOPT_AS_IS]` | `_peer_prompt_context.py:21` đã import `DEFAULT_LOCAL_PROMPT_MAX_BYTES` từ `_peer_refusal_guard.py`. Đặt hàm thuần từ vựng `is_excluded_peer_artifact_path(rel: str) -> bool` tại `_peer_refusal_guard.py` (không import ngược `_peer_prompt_context.py`); `_peer_prompt_context.py::_is_excluded_diff_path` gọi lại cùng chiều import sẵn có (100% acyclic, không tạo tệp mới). |
| **`diff-exclusion-spec-contract`** | `true` | `[ADOPT_AS_IS]` | Đồng bộ 1:1 `_DIFF_EXCLUDED_PATHSPECS` (`_peer_prompt_context.py:36-42`) với `is_excluded_peer_artifact_path` (`docs/index.html`, `*.min.js`, `*.min.css`, `*.map`, lockfiles, `.md/peer_exchange`). `compute_target_files_bytes` (`_peer_refusal_guard.py:369-390`) chuẩn hóa `cand.relative_to(root_res).as_posix()` trước khi kiểm tra; thêm cả positive & negative tests (`src/docs/index.html`, `src/min.js` không bị loại nhầm) và giữ nguyên PBT `test_peer_prompt_context.py:330-355`. |
| **`billing-cooldown-contract`** | `true` | `[ADOPT_AS_IS]` | Khóa chặt `_BILLING_EXHAUSTION_RE` tại `_peer_failover_signals.py:18-45` (`\b(?:status\s+\|HTTP\s+)?402\b\|payment\s+required\|usage\s+balance\s+exhausted\|insufficient[_ ](?:account[_ ])?(?:balance\|credit\|credits)\|credit\s+balance\s+is\s+too\s+low`), chỉ nối vào nhánh `14400s` của `_resolve_cooldown_ttl` (`_peer_failover.py:114-140`) và `has_terminal_quota_retry`, giữ nguyên mã `QUOTA_EXHAUSTED` (`test_peer_failover.py:123`), thêm cả positive & negative tests chống match warning thường. |
| **`failover-retry-gap-falsepos`** | `true` | `[ADOPT_AS_IS]` | Bổ sung helper `_find_unrecovered_forbidden_retry(events, end_idx=None)` trong `_peer_failover_signals.py` tái sử dụng `_slice_current_turn` (`:194-206`) và `is_unrecovered_retry_gap` (`_door_evidence.py:467-476`): chỉ khớp `retry_state(retrying\|exhausted\|failed)` ở current turn khi toàn bộ phần sau chưa có `recovered`/`cleared`/`agent_message_chunk`/`tool_call`. `_should_abort_liveness_state` (`_peer_watchdog.py:346-368`) chỉ abort ở `age_s >= 3.0s` khi `last_state == "phase_changed:waiting_for_model"`. Thêm đủ 5 ca regression test (unmasked chain, cancelled turn, recovered mid-turn, prior-turn stale, phase race). |
| **`line-budget-guard`** | `false` | `[ADOPT_AS_IS]` | Giữ `peer.py` bất biến (`648/650L`), mọi hàm `<= 50L`, mọi module `< 800L` (hiện `622–693L`), kiểm định qua `verify-patch --preset ci` (`ruff`, `mypy`, AST LOC gate). |
| **`COND-NON-REASONING-FALLBACK`** | `false` | `[ADOPT_ADAPTED]` | Ghi nhận Pass 1 rơi về `copilot-gpt-4-1` vì `target_files` (`296 KB`) chứa 3 tệp test lớn vượt `160 KB`; tiếp tục Pass 2 `signoff_diff` khép `4` blocking và bắt buộc chạy Post-Impl `code_review` phiên mới sau triển khai. |

### Pass 2 — `signoff_diff` (`30e274f6-8e48-4e96-a78f-8084a7989715`, `copilot-gpt-4-1 [FALLBACK]`, **`APPROVE_PLAN`**, Risk `2`, `0` Blocking / `6` Advisory xác nhận đã đóng)

Biên bản: `.md/peer_exchange/grok_plan_peer_failover_and_diff_packing_signoff_p2.md` (`16.17s`, `0.0s` failover overhead nhờ cooldown skip + cross-provider fork guard). Toàn bộ `4/4` điều kiện blocking từ Pass 1 (`circular-import-guard`, `diff-exclusion-spec-contract`, `billing-cooldown-contract`, `failover-retry-gap-falsepos`) và `line-budget-guard` đã được nghiệm thu `Adopted as is`; `COND-NON-REASONING-FALLBACK` đã ghi nhận và sẽ khép kín bằng Post-Impl `code_review` phiên mới (`resume_session_id: "new"`) sau khi triển khai.

### Post-Impl — `code_review` (`0d4bf5ca-6329-4231-8545-422bea11890b`, `local-coder [FALLBACK] [LOCAL]`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` Blocking / `4` Advisory)

Biên bản: `.md/peer_exchange/grok_review_peer_failover_and_diff_packing_code.md` (`221.68s`, `7,867` reasoning tokens, `reviewed_files_sha256` đóng dấu toàn bộ `8` tệp nguồn/test). Đối soát `§20.3`:
- **`COND-1` (`# noqa: F401` tại `_peer_failover.py:15`)** → `[REBUT_WITH_EVIDENCE]`: `_QUOTA_PATTERNS` (`_peer_failover.py:19`) không dùng trực tiếp trong thân file mà chỉ re-export tương thích ngược; giữ `# noqa: F401` nhất quán với block `:40` và bảo toàn `reviewed_files_sha256`.
- **`COND-2` (trade-off `3.0s` tại `_peer_watchdog.py:346`)** → `[REBUT_WITH_EVIDENCE]`: `_should_abort_liveness_state` (`_peer_watchdog.py:362-367`) chỉ kích hoạt `3.0s` sau khi `has_account_forbidden_retry` xác nhận `updates.jsonl` đã có `retry_state` khớp `_ACCOUNT_FORBIDDEN_RE` (`TOS_VIOLATION`/`account disabled`), không thể nổ bởi transient network hiccup hay warm-up bình thường.
- **`COND-3` (`lstrip("/")` tại `_peer_refusal_guard.py:373`)** → `[REBUT_WITH_EVIDENCE]`: nhất quán 1:1 với `_is_non_production_review_path` (`_door_evidence.py:334`) và nhận đầu vào đã chuẩn hóa qua `cand.relative_to(root_res).as_posix()` / `_normalize_safe_rel_path`.
- **`COND-4` (độ rộng `402` trong `_BILLING_EXHAUSTION_RE`)** → `[ADOPT_ADAPTED]`: regex chỉ chạy trong `_resolve_cooldown_ttl` sau khi đã phân loại failure là `QUOTA_EXHAUSTED` (`_peer_failover.py:130`) hoặc bên trong `retry_state(retrying)` (`_peer_failover_signals.py:368`), đồng bộ với `_QUOTA_PATTERNS`.
