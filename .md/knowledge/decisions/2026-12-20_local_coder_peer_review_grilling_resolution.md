# Quyết Định `/ccba-grilling` (`Q1`–`Q4`) — Hợp Nhất & Tối Ưu Chất Lượng Peer Review Local (`local-coder`)

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — PR #1103 @ b769417f + dgx-spark-toolkit PR #432 @ e68c41e (TRIHT 12/12 PASS, 8/8 & 6/6 CI PASS, A/B Replay Verified)]`  
> **Cổng bàn giao:** `Fast-Path` (`3` tệp nguồn `ccba-harness`: `_peer_profiles.py`, `_peer_watchdog.py`, `peer.py`, ước lượng `~30` LOC logic diff `<= 200` LOC, không phá vỡ Public Seam) + `1` tệp hạ tầng `dgx-spark-toolkit` (`litellm_config.yaml`, `3` dòng) + `1` cấu hình host (`~/.grok/config.toml`, `1` dòng) + cập nhật unit tests  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Dữ Kiện Thực Đo (`[đo thực tế]`)

1. **Kiểm toán 2 lượt review local tại phiên `062c8f87-0937-4baa-831b-5366a1a97c45` và 9 lượt lịch sử trong `.md/peer_exchange/`:**
   - `qwen-local-primary` (`sid=50ecd4bb`, Plan Audit `grok_pa1_cross_family_failover_plan.md`): `147,019` input / `149,674` total tokens, `560` reasoning tokens, `310.6s`, `APPROVE_PLAN`. Gọi `read_file` **đọc trùng nguyên 7 tệp 2 lần** (calls 1–7 và 11–17) và mắc **3 lỗi hallucination**:
     1. Bịa hàm `_resolve_model_family() -> "op"` và giá Opus `$0.375/$0.15/$1.50` (thực tế [telemetry.py](../../../packages/ccba-harness/src/ccba_harness/telemetry.py) dùng substring matcher và giá `(5.00, 0.50, 25.00)`).
     2. Khẳng định sai `is_local_model("copilot-gpt-4-1")` trả về `True` (thực tế `_LOCAL_MODEL_PREFIXES` tại [_peer_refusal_guard.py](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) không chứa `copilot-`).
     3. Nhầm vị trí `resolve_verdict_model_flags()` ở `door_policy.py` (thực tế ở [_peer_failover_signals.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py)).
   - `local-coder` (`sid=ccaca665`, Post-Impl `grok_review_pa1_cross_family_failover.md`): `221,666` input / `233,118` total tokens, `8,280` reasoning tokens, `385.0s` (`258s` ở `streaming_reasoning` Turn 2), `APPROVE`. Xác minh chính xác 6/6 hạng mục audit, không đọc lặp file, chỉ mắc 1 nhận xét phụ tự mâu thuẫn (`m == p` vs `m.startswith(p)` tại dòng 111; thực tế code dùng `m.startswith(f"{p}-")` / `m.startswith(f"{p}.")`).
   - Toàn bộ 9 lượt local lịch sử (`8` `qwen-local-primary`, `1` `local-coder`): `cost_usd = $0.0`, tỷ lệ bắt lỗi `blocking: true` đạt **1/9** (`grok_peer_p1_failfast_local_qwen_plan.md`, `blk=2`).
2. **Phát hiện gốc từ hạ tầng LiteLLM / vLLM / Grok CLI:**
   - Trong `dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml` (`#L299-L356`), `qwen-local-primary` và `local-coder` **trỏ cùng 1 container vLLM `qwen36b`** (`Qwen 3.6 35B FP8`, `--max-model-len 98304`) với **bộ tham số giống hệt nhau 100%**: `temperature: 0.6`, `top_p: 0.95`, `presence_penalty: 0.3`, `repetition_penalty: 1.0`, `top_k: 20`, `thinking_token_budget: 8192`, `max_tokens: 16384`, `enable_thinking: true`.
   - `~/.grok/config.toml` đặt `context_window = 65536` cho `[model.local-coder]` — **đây là giới hạn chủ đích từ PR #1097** (đính chính lại giả định ban đầu về `98304`), vì `custom_callbacks.py` (`#L165-L169`, `#L1320-L1325`, `#L1354-L1370`) chặn cứng `LOCAL_DIRECT_MAX_INPUT_TOKENS = 80000` với `LOCAL_DIRECT_SAFETY_FACTOR = 1.17` (trần thực `68,376` tokens; nếu đặt `98304`, auto-compact 85% = `83,558 > 68,376` sẽ gây HTTP `400 Bad Request` trên session dài như `cbb030c6`).
   - `grok` CLI **không có flag `--temperature`**, nên tham số sampling bắt buộc điều chỉnh tại LiteLLM (`litellm_config.yaml`).
   - `dgx-spark-toolkit/services/ai-gateway/CLIENT_INTEGRATION_GUIDE.md` (`#L42`) đã ghi nhận benchmark: hạ `temperature: 0.1–0.2` cho bài toán kỹ thuật/code xác định giúp **giảm ~45% thinking tokens và rút thời gian phản hồi gần 2×** mà vẫn giữ độ chính xác.
3. **Hiện trạng guardrails & ngân sách LOC tại `ccba-harness`:**
   - Cơ chế minh bạch `[WARN-LOCAL-ONLY-REVIEW]` / `local_only_review` đã tồn tại sẵn từ PR #1100 (`architecture.py`, `_door_evidence.py`, `door_policy.py`).
   - `_peer_profiles.py`: `485/800` LOC (dư rộng).
   - `_peer_watchdog.py`: `639/650` LOC (dư `10` dòng — cần giữ gọn).
   - `peer.py`: `633/650` LOC (dư `16` dòng — cần giữ gọn).
   - `_peer_telemetry.py`: `786/800` LOC (sát trần — không sửa trong đợt này).

---

## 2. Biên Bản Quyết Định (`Q1`–`Q4`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Hợp nhất Alias & Tách Profile)** | Chuyển toàn bộ peer review fallback trong `ccba-harness` về duy nhất **`local-coder`** và tách riêng cấu hình LiteLLM của `local-coder` khỏi `qwen-local-primary` (giữ `qwen-local-primary` ở `temperature: 0.6` cho Open WebUI, Hermes suy luận mở và evals). | Loại bỏ phân mảnh cooldown/`by_model` vô nghĩa khi 2 alias hiện giống hệt nhau 100%, đồng thời không làm thay đổi hành vi của các consumer suy luận mở. |
| **Q2 (Sampling & Context Window)** | Cập nhật `local-coder` trong `dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml`: **`temperature: 0.2`**, **`top_p: 0.85`**, giữ `presence_penalty: 0.3`, **`thinking_token_budget: 6144`**, giữ `max_tokens: 16384`. **Đính chính khi triển khai (Rule 8):** **giữ nguyên `context_window = 65536`** cho `[model.local-coder]` trong `~/.grok/config.toml` (không nâng lên `98304`). | Giảm variance/hallucination tên hàm, cắt ~45% thinking tokens & độ trễ synthesis (~2–3 phút); giữ `65536` để auto-compact 85% (`55,706 × 1.17 = 65,176 ≤ 80,000`) không gây HTTP `400` trước guard `custom_callbacks.py`. |
| **Q3 (Kỷ luật Tool & Citation Grounding)** | Giữ nguyên `DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES = 160_000` và `DEFAULT_LOCAL_FAILOVER_MAX_TURNS = 4`. Bổ sung tham số `is_local: bool = False` vào `inject_turn_budget_guidance()` tại [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py): khi `is_local=True`, cấm đọc trùng `read_file`, ưu tiên `grep` + `offset/limit` với tệp `> 300` dòng, và ép khóa trích dẫn nguyên văn (`Verbatim Evidence Lock`) cho cả Turn 1 (local) lẫn `SYNTHESIS_FALLBACK_PROMPT`. | Không loại oan PR vừa 4–5 file (như PA1 ~105 KB) sau khi `context_window` đã lên `98304`; đánh trúng 3 nguyên nhân gốc gây hallucination và đọc lặp đo được ở phiên `062c8f87`. |
| **Q4 (Hậu kiểm KISS & Phạm vi đồng nhất)** | **Chưa thêm** post-verdict symbol/reasoning heuristic mới (giữ nguyên `[WARN-LOCAL-ONLY-REVIEW]`, tránh đẩy `_peer_telemetry.py` vượt trần `800` LOC và tránh false positive trên tên hàm mới đề xuất trong `audit_plan`). Chuyển đồng nhất cả `audit_plan`, `arch_audit`, `patch_fast` và `TIER_DEFAULT_MODELS["local"]` sang `local-coder`, nhưng **giữ `"qwen-local"`** trong `_LOCAL_MODEL_PREFIXES`, `telemetry.py` và `_peer_frontmatter.py` để tương thích ngược khi truyền `--model qwen-local`. Kiểm chứng bằng A/B replay trước khi cân nhắc bổ sung hậu kiểm. | Tuân thủ KISS & đo thực tế trước khi thêm độ phức tạp; giữ tương thích ngược 100% cho caller cũ. |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Sẵn Sàng Khi Có `proceed`)

### Lớp 1 — Hạ tầng (`dgx-spark-toolkit` — PR/worktree riêng + restart `ai-gateway` & host config)
1. **`dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml` (`#L299-L312`):**
   - Trên `local-coder`: `temperature: 0.6` → `0.2`, `top_p: 0.95` → `0.85`, `thinking_token_budget: 8192` → `6144` (giữ `presence_penalty: 0.3`, `max_tokens: 16384`).
   - Giữ nguyên hoàn toàn `qwen-local-primary` (`#L337-L356`).
2. **Host `~/.grok/config.toml`:**
   - **Giữ nguyên `context_window = 65536`** dưới `[model.local-coder]` (đã hoàn nguyên từ `98304` sau khi xác minh `LOCAL_DIRECT_MAX_INPUT_TOKENS = 80000` / `1.17 = 68,376` tại `custom_callbacks.py`).

### Lớp 2 — Hub (`ccba-agent-platform`, nhánh/worktree `feat/local-coder-peer-quality` từ `origin/main`)
1. **[_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`485` → `~510` LOC, trần `< 800`):**
   - Đổi `"qwen-local"` → `"local-coder"` tại: `TIER_DEFAULT_MODELS["local"]` (`#L114`), `audit_plan.fallback_models` (`#L293`), `patch_fast.model` (`#L325`), `arch_audit.fallback_models` (`#L371`).
   - Thêm tham số keyword-only `is_local: bool = False` vào `inject_turn_budget_guidance()` (`#L191-L225`): khi `is_local=True`, bổ sung 2 gạch đầu dòng chống đọc lặp (`read_file` tối đa 1 lần/tệp hoặc vùng dòng; ưu tiên `grep` + `offset/limit` với tệp `> 300` dòng) và **Verbatim Evidence Lock** (mọi tên hàm, module, hằng số/bảng giá và nhận xét rút gọn biểu thức kể cả `blocking: false` phải xuất hiện nguyên văn trong prompt hoặc tool output đã đọc; nếu chưa đọc thì ghi rõ `unverified`).
   - Bổ sung 1 câu Verbatim Evidence Lock vào `SYNTHESIS_FALLBACK_PROMPT` (`#L274-L282`).
2. **[_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`639` → `~642` LOC, trần `< 650`):**
   - Tại `prepare_effective_prompt_file()` (`#L265-L293`), đọc `is_local=bool(opts.get("_is_local_candidate"))` và truyền vào `inject_turn_budget_guidance(...)`.
   - Kiểm tra `strip_internal_grok_opts()` để chắc chắn key nội bộ `_is_local_candidate` bị lọc bỏ trước khi build command `grok` CLI.
3. **[peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`633` → `~635` LOC, trần `< 650`):**
   - Tại `_execute_candidate_once()` (`#L459-L465`), gắn `"_is_local_candidate": is_local_model(candidate)` vào bản sao `eff_opts` trước khi gọi `prepare_effective_prompt_file(...)`.
4. **Unit tests & docs đồng bộ:**
   - Cập nhật kỳ vọng `local-coder` trong [test_peer.py](../../../packages/ccba-harness/tests/test_peer.py) (`#L704-L708`, `#L1051`), [test_peer_failover.py](../../../packages/ccba-harness/tests/test_peer_failover.py) (`#L25`), và `tests/test_peer_review_hardening.py`.
   - Thêm unit test cho `is_local=True` (anti-duplicate-read + Verbatim Evidence Lock + `SYNTHESIS_FALLBACK_PROMPT`) và giữ test tương thích ngược khi truyền `--model qwen-local`.
   - Đồng bộ dòng mô tả fallback mặc định trong `.md/peer_exchange/PEER_HANDSHAKE.md` (nếu còn nhắc `qwen-local` làm mặc định).

---

## 4. Tiêu Chí Kiểm Chứng & Outside Check (Bắt buộc khi chạy `proceed`)

1. `python -m pytest packages/ccba-harness/tests/test_peer*.py packages/ccba-harness/tests/test_door_policy.py` — 100% PASS.
2. `python -m ccba_harness verify-patch --preset ci` — `7/7` PASS.
3. `ccba-harness door-triage --require-post-impl-review --logic-loc <N> <changed_files...>` (và chạy Post-Impl review nếu phân loại `ONE_WAY_DOOR`).
4. **Outside Check — A/B Replay định lượng:** Replay trực tiếp trên 2 prompt thật đã lưu (`prompt_grok_pa1_cross_family_failover_plan.md` và `prompt_grok_peer_p1_failfast_local_qwen_plan.md`) bằng `local-coder` mới, đối chiếu 4 chỉ số:
   - **(i)** `0` hallucinated symbols / file paths / pricing;
   - **(ii)** `0` duplicate `read_file` calls;
   - **(iii)** `duration_seconds` giảm rõ so với baseline (`310.6s` / `385.0s`);
   - **(iv)** giữ nguyên khả năng phát hiện `blocking >= 1` trên ca lỗi thực `peer_p1_failfast_local_qwen`.

---

## 5. Kết Quả Nghiệm Thu & Đóng Vòng (`[đo thực tế]`)

### 5.1. Pull Requests Đã Hợp Nhất
- **Hub `ccba-agent-platform`:** PR [#1103](https://github.com/vvChu/ccba-agent-platform/pull/1103) — `b769417f` (`feat/local-coder-peer-quality` → `main`, `9` files, `+112 / -16`, `8/8` CI PASS, TRIHT Cổng 0.1 `PASS`, Cổng 0.2 `12/12` targets PASS, Cổng 0.3 `PASS`, `door-triage` `PAVED_ROAD`).
- **Infra `dgx-spark-toolkit`:** PR [#432](https://github.com/vvChu/dgx-spark-toolkit/pull/432) — `e68c41e` (`chore/local-coder-audit-sampling` → `master`, `litellm_config.yaml` + `test_gateway_fallback_tiering.py`, `6/6` CI PASS, `64 passed`, live `ai-gateway` `healthy`).

### 5.2. Bảng So Sánh A/B Replay Trước vs Sau (`[đo thực tế]`)

| Chỉ số | Ca A Trước (`50ecd4bb`, `qwen-local-primary`) | Ca A Sau (`8be45bd4`, `local-coder`) | Ca B Trước (`grok_peer_p1_failfast`) | Ca B Sau (`1d7835b2`, `local-coder`, `no_tools`) |
|---|---:|---:|---:|---:|
| `duration_seconds` | `310.6s` | **`275.6s` (`-11.3%`)** | `121.3s` | **`31.2s` (`-74.3%`, `3.9×`)** |
| `turn_count` | `2` (auto-synth) | **`1`** | `1` | `1` |
| Tool calls / `read_file` trùng | `19` / `7` trùng | **`10` / `0` trùng** | `0` / `0` | `0` / `0` |
| Input / Reasoning tokens | `147,019` / `560` | **`82,816` (`-43.7%`) / `1,832` (`3.3×`)** | — / `2,646` | `13,520` / `202` |
| Hallucination / Recall `blocking` | `3` lỗi bịa nặng (`_resolve_model_family`, `$0.375`, `is_local_model("copilot-gpt-4-1")`) | Xóa bỏ cả 3; còn `1` nhận định chưa đọc file (`_peer_failover.py:70` / `resolve_verdict_model_flags`) | `APPROVE_WITH_CONDITIONS`, `blk=2` | **`APPROVE_WITH_CONDITIONS`, `blk=1`** (`COND-2` `tool_call_update` xen giữa) |
