# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) — Hardening Peer Fail-Fast (`503`/`429`) & Local Qwen3.6-35B Guardrails

> **Ngày chốt:** `2026-12-19`  
> **Baseline:** `main @ 8fd7ab6f` (`PR #1094`)  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/ccba_platform_cli.py find-seam --in jsonl --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `count: 0`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` (thay đổi nội bộ `packages/ccba-harness`).  
> **Trạng thái:** `COMPLETED — PR #1097 @ c8598b14 (merged --squash, branch deleted, TRIHT 12/12 PASS, 8/8 CI PASS)`  
> **Báo cáo Peer Audit & Review (`ADR-0067`, `qwen-local-primary`, `no_tools: true`, `same_family: false`):**
> - **Plan Pass 1 (`audit_plan`):** `1910c0e1-43c9-4e93-9b1b-2f057482b49a` · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk: **`3`**, Blocking: **`2`** (`COND-1`, `COND-2`), Advisory: **`1`** (`COND-3`) · `121.3s`, `\$0.0000` (`.md/peer_exchange/grok_peer_p1_failfast_local_qwen_plan.md`)
> - **Plan Pass 2 (`signoff_diff`, `--fork-session`):** `9eb5cf4d-6731-46b3-96d2-c63dd3ff1480` · Verdict: **`APPROVE_PLAN`**, Risk: **`2`**, Blocking: **`0`**, Advisory: **`0`** · `36.21s`, `\$0.0000` (`.md/peer_exchange/grok_peer_p1_failfast_local_qwen_plan_signoff_p2.md`)
> - **Post-Impl (`code_review`, `resume_session_id: "new"`):** `09f009da-dbb5-4ea4-acda-7dabb0c3455f` · Verdict: **`APPROVE`**, Risk: **`2`**, Blocking: **`0`**, Advisory: **`0`** · `70.37s`, `\$0.0000`
> - **Post-Impl Delta (`signoff_diff`, `--fork-session`):** `41a14bf4-8c2a-4c8f-b6f7-84d1871de746` · Verdict: **`FINAL_ACCEPT`**, Risk: **`1`**, Blocking: **`0`**, Advisory: **`0`** · `36s`, `\$0.0000` (bao phủ sửa CodeRabbit `4988458077` `6d386827` + cast `figure_extractor.py:314` `d5210c31`).

---

## 1. Dữ Kiện Thực Đo Hậu Nâng Cấp `#1080` / `#1084` / `#1086` (`14/12`–`19/12`)

Đối soát `51` phiên headless Grok CLI (`39` hoàn tất, `12` lỗi), `40` biên bản verdict hợp lệ trên Hub + `IDOP-CCBA-WAY` + `dgx-spark-toolkit`, `200` dòng `live_progress.log`, và log gốc `~/.grok/logs/unified.jsonl`:

1. **Khi cloud còn quota (`14/12 05:34`–`16/12 08:17`):** `36/36` (`100%`) thành công, chi phí TB giảm `-22.3%` (`\$0.4966 -> \$0.3858`), `0` trùng log, `0` mất mirror worktree, `0` `same_family` / `degraded_reasoning`.
2. **Khi `grok-4.7` cạn balance `402` (`16/12 12:26`–`19/12 12:32`):** `12/15` phiên lỗi đốt **`1,982.4s` (`33.0` phút = `17.1%` tổng wall-clock)**:
   - **Claude `503 no eligible accounts` (`0624ce54`, `200b6da1`, `c199922b`, `cbbc8931` — `20.0` phút):** `:8045` trả `503 ... no eligible accounts are available` lặp `13–14` lần suốt `300s`, bị xếp nhầm `PROCESS_ERROR` (`0` cooldown).
   - **LiteLLM Gemini `429 all_deployments_in_cooldown` (`72d7cd46`, `bbfd9fb9`, `4c0c441c`, `d27c1e23`, `1e989806` — `12.1` phút):** `_GATEWAY_COOLDOWN_WAIT_RE` bỏ lọt `all_deployments_in_cooldown` / `Try again in 180 seconds`, chờ `134s–156s`/lượt thay vì abort ở `15s`, và rơi về TTL `1800s` thay vì `180s`.
   - **Local Qwen3.6-35B-A3B-FP8 tràn ngữ cảnh & sát nút timeout:** LiteLLM áp trần `LOCAL_DIRECT_MAX_INPUT_TOKENS = 80000` với `LOCAL_DIRECT_SAFETY_FACTOR = 1.17` (`68,376` real tokens). Phiên `cbb030c6` chạy tới Loop 4 là `63,951` tokens (`<= 68.4k`), rồi vỡ `81,333 > 80,000` ở Loop 7 vì `~/.grok/config.toml` đặt `context_window = 98304` (`85%` auto-compact = `83,558 > 68,376`). Ở `audit_direct` (`timeout = 120s`), `1a7b0156` mất `117.1s` (sát nút `2.9s`) và `2f06a643` mất `128.9s`.

---

## 2. Các Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q4`)

### `Q1` — Phạm Vi, Ranh Giới Repo vs. Host Config & Ngân Sách LOC (`RULE-2.20`)
- **Trong Hub repo (`ccba-agent-platform`, 1 PR thống nhất):** Triển khai 3 hạng mục mã nguồn trên `4` tệp nguồn + `PEER_HANDSHAKE.md`, giữ toàn bộ `8` module bị khóa dưới `< 650` LOC:
  - [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`621/650` $\rightarrow$ `~638` LOC)
  - [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`650/800` $\rightarrow$ `~676` LOC, ngoài danh sách khóa `650`)
  - [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`631/650` $\rightarrow$ `~633` LOC)
  - [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`422/800` $\rightarrow$ `~423` LOC)
  - Giữ nguyên `0` sửa đổi `_peer_failover.py` (`614/650`) và `_peer_watchdog.py` (`639/650`). Mọi hàm `<= 50` LOC.
- **Ngoài git repo (Host Config):** Cập nhật `context_window = 65536` trong `~/.grok/config.toml` cho **cả `[model.qwen-local]` (L17) lẫn `[model.local-coder]` (L24)** (ngưỡng auto-compact `85% = 55,706` real tokens $\times 1.17 = 65,176 \le 80,000$).

### `Q2` — Chính Sách Fail-Fast, Cooldown TTL & Chống False-Positive (`P1`)
- **Không** gộp `no eligible accounts are available` vào `_SUBSCRIPTION_EXHAUSTION_RE` (tránh bị khóa `14,400s` = 4 giờ tại [`_peer_failover.py:121-130`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L121-L130)).
- Trong [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L16-L36):
  - Thêm `_NO_ELIGIBLE_ACCOUNTS_RE = re.compile(r"no\s+eligible\s+accounts\s+are\s+available", re.IGNORECASE)` và `_ALL_DEPLOYMENTS_COOLDOWN_RE = re.compile(r"all_deployments_in_cooldown", re.IGNORECASE)`.
  - Mở rộng `_GATEWAY_COOLDOWN_WAIT_RE` thành `r"(?:Cooldown\s+wait|Try\s+again\s+in)\s+(\d+(?:\.\d+)?)\s*(?:s|sec(?:ond)?s?)\b"` (giữ nguyên 1 capture group cho `_resolve_cooldown_ttl()` tại [`_peer_failover.py:131-141`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L131-L141) $\rightarrow$ tự parse đúng `180s`/`60s` của LiteLLM).
  - Mở rộng `_QUOTA_PATTERNS` nhận diện thêm `no\s+eligible\s+accounts\s+are\s+available|all_deployments_in_cooldown` $\rightarrow$ `503 no eligible accounts` phân loại `QUOTA_EXHAUSTED` với TTL mặc định `1800s`.
  - Trong `has_terminal_quota_retry()` (`:341-361`): abort sau `15s` khi khớp `_SUBSCRIPTION_EXHAUSTION_RE`, `_NO_ELIGIBLE_ACCOUNTS_RE`, `_ALL_DEPLOYMENTS_COOLDOWN_RE`, hoặc `_GATEWAY_COOLDOWN_WAIT_RE` có `wait_s >= min_cooldown_wait_s` (`60.0s`).
- Trong `_signals_from_turn_completed()` (`:254-280`): truyền `tc_idx` của `turn_completed[-1]`; khi `not tc_quota`, `sr in ("cancelled", "error")`, `0 <= retrying_idx < tc_idx`, và **mọi event nằm giữa `retrying_idx` và `tc_idx` đều có `sessionUpdate in ("retry_state", "tool_call_update")`** (`COND-1` `[ADOPT_ADAPTED]`) $\rightarrow$ kiểm tra `_is_quota_update(events[retrying_idx], retry_msg)` để bắt đúng cả chuỗi `retrying(503) -> exhausted(300s) -> turn_completed(error)` (`0624ce54`) lẫn chuỗi có flush `tool_call_update` xen giữa (`72d7cd46`/`1e989806`), mà vẫn chặn false-positive khi có recovery thực (`agent_message_chunk`/`agent_thought_chunk`/`tool_call`).

### `Q3` — Phạm Vi Kẹp `max_turns <= 4` + `tool_cap <= 8` & Timeout `audit_direct` `240s`
- Trong [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py): thêm `DEFAULT_LOCAL_FAILOVER_MAX_TURNS = 4` và `apply_local_failover_turn_cap(opts, candidate, *, is_fallback, emit_log=True)`:
  - Cấu hình qua `CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS` (mặc định `4`, `<= 0` để tắt).
  - Chỉ kích hoạt khi `is_fallback=True`, `is_local_model(candidate)`, `not opts.get("is_synthesis_turn")`, `bool(opts.get("tools"))`, và `cur_max_turns > cap`. Giữ nguyên explicit `--model` (`is_fallback=False`) và các profile có `max_turns <= 4`.
  - Trả bản sao dict `{**opts, "max_turns": cap}` (không mutate `opts` gốc), gọi `1` dòng trong [`peer.py:459-464`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L459-L464) **trước** `prepare_effective_prompt_file()`, và phát `[PEER-LOCAL-GUARD] Clamping max_turns <old>-><new> for local failover model=<candidate>` qua stderr + `append_live_progress_line`.
- Trong [`_peer_profiles.py:164`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L164): đổi `tool_cap = min(15, explore_cap * 4) if max_turns <= 10 else explore_cap * 4` (`<= 8` tool calls ở `max_turns = 4`, giữ nguyên `<= 15` cho `max_turns = 8..10`).
- Trong [`_peer_profiles.py:356`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L356): nâng `PROFILE_SPECS["audit_direct"]["timeout"]` từ `120.0` $\rightarrow$ `240.0` (giữ nguyên `patch_fast` `120.0`), đồng bộ `.md/peer_exchange/PEER_HANDSHAKE.md` dòng `59`.

### `Q4` — Cổng Kiểm Định (`ADR-0058` / `ADR-0067`) & 2 Outside Checks
1. **Plan Audit (`ADR-0067` — `PASSED`):** Đã hội tụ 2 vòng trên `qwen-local-primary` (`1910c0e1` $\rightarrow$ `9eb5cf4d`, **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `0` advisory).
2. **Triển khai & Kiểm chứng tự động (trên git worktree cô lập từ `origin/main`):**
   - Bổ sung bộ unit tests (`COND-2` `[ADOPT_AS_IS]`) vào `test_peer_review_hardening.py` (3 regex mới, TTL `1800s`/`180s`/`14400s`, interleaved `tool_call_update` + anti-false-positive `agent_message_chunk`, `apply_local_failover_turn_cap` mọi nhánh) và `test_peer_profiles_routing.py` (`audit_direct` `240.0s`, `tool_cap <= 8` ở `max_turns=4` vs `<= 15` ở `max_turns=8`).
   - `verify-patch --preset ci` (`7/7` gates) + targeted `pytest` (`test_peer*.py`, `test_cli_contract_parity.py`) + đồng bộ `covered_sha256` trong `verify-ccba-harness/SKILL.md`.
   - **Outside Check 1 (Replay `updates.jsonl` thực tế):** Chạy `has_terminal_quota_retry()`, `classify_dispatch_failure()`, `_resolve_cooldown_ttl()` trực tiếp trên `updates.jsonl` của `0624ce54` (`503`), `72d7cd46` (`429`), `1e989806` (`429`) xác nhận fail-fast `True`, `QUOTA_EXHAUSTED`, TTL `1800s` & `180s`.
   - **Outside Check 2 (Mock failover `peer-dispatch` $\rightarrow$ `qwen-local`):** Xác nhận `--max-turns 4`, `[TURN BUDGET]` có `<= 8 total tool calls`, dòng `[PEER-LOCAL-GUARD]` trong `live_progress.log`, và `audit_direct` timeout `240.0s`.
   - Cập nhật `~/.grok/config.toml` (`context_window = 65536` cho `qwen-local` & `local-coder`), chạy Post-Impl `code_review` (`resume_session_id: "new"`) và `door-triage --require-post-impl-review` đạt `blocking == 0`.

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (`[TRIAGE-GATE §20.3]`)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Hành động chốt |
| :--- | :---: | :---: | :---: | :--- |
| `COND-1` | Pass 1 | `blocking: true` | **`[ADOPT_ADAPTED]`** | Đối chiếu [`_peer_failover_signals.py:254-306`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L254-L306) & trace `72d7cd46`/`1e989806`: mở rộng điều kiện event xen giữa từ `== "retry_state"` sang `in ("retry_state", "tool_call_update")`, vẫn chặn recovery thực (`agent_message_chunk`, `agent_thought_chunk`, `tool_call`). Đã xác nhận sạch ở Pass 2 `9eb5cf4d`. |
| `COND-2` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Bổ sung danh mục unit tests rõ ràng (`test_peer_review_hardening.py` + `test_peer_profiles_routing.py`) bao phủ 3 regex mới, TTL `1800s`/`180s`/`14400s`, interleaved events, `apply_local_failover_turn_cap`, `tool_cap`, và `audit_direct` `240s` cùng `verify-patch --preset ci`. Đã xác nhận sạch ở Pass 2 `9eb5cf4d`. |
| `COND-3` | Pass 1 | `blocking: false` | **`[REBUT_WITH_EVIDENCE]`** | Đối chiếu [`_peer_progress.py:329-353`](../../../packages/ccba-harness/src/ccba_harness/_peer_progress.py#L329-L353) & [`peer.py:495-496`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L495-L496): `append_live_progress_line` chỉ ghi file log (không ghi `sys.stderr`) và bỏ qua khi `CCBA_PEER_MCP_MANAGED=1`, đảm bảo `0` trùng lặp ở cả CLI lẫn MCP. Đã xác nhận ở Pass 2 `9eb5cf4d`. |
