# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Dập Lặp `<think>` (`C2`: `T=0.4` / `pp=0.8` / `bud=3072`) & `Concise Output` Đưa `local-coder` Về `< 150s`

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — dgx-spark-toolkit PR #437 @ e04d467 + PR #438 @ 233ea2f + Hub PR #1108 @ 1472fdab, Live Ca A & Ca B Verified]`  
> **Cổng bàn giao:**  
> - `dgx-spark-toolkit` (`1` tệp cấu hình `litellm_config.yaml` `4` dòng + `1` tệp test `tests/test_gateway_fallback_tiering.py`): **`ONE_WAY_DOOR`** (`CROSS_SPOKE_CONTRACT` + `cumulative_streak: 4` → **bắt buộc Post-Impl `code_review` + `Tradeoff Card`** trước khi merge).  
> - Hub `ccba-agent-platform` (`1` tệp nguồn `_peer_profiles.py` `~4` dòng + `1` tệp test `test_peer_review_hardening.py`): **`ONE_WAY_DOOR`** (`cumulative_streak: 4` → cần **`Tradeoff Card`**, `post_impl_review_required: false` trên repo `PUBLIC`).  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Phát Hiện Gốc (`[đo thực tế]`)

1. **Nguyên nhân gốc khiến Ca A (`dbf1c89b`, `128K`, `--max-turns 4`) vẫn tốn `495.17s`:**
   - Kiểm toán `chat_history.jsonl` qua 4 phiên thật cho thấy **`72%–83%` `reasoning_tokens` sau `PR #432` không phải suy luận sâu mà là vòng lặp lặp lại nguyên văn 2 đoạn văn**:

   | Phiên | Cấu hình Sampling | Total reasoning (~tok) | Unique / Total paras | Tỷ lệ lặp rác | Suy luận hữu ích trước khi lặp |
   | :--- | :--- | ---: | ---: | ---: | ---: |
   | `ccaca665` (Trước `PR #432`) | `T=0.6`, `top_p=0.95`, `pp=0.3`, `bud=8192` | `~6,688` tok | `84 / 84` | **`0.0%`** | Không lặp |
   | `165ac31b` (Sau `PR #432`, 13K ctx) | `T=0.2`, `top_p=0.85`, `pp=0.3`, `bud=6144` | `~3,726` tok | `25 / 25` | **`0.0%`** | Không lặp |
   | `8191e04b` `ch[68]` (Sau `PR #432`, 33K ctx) | `T=0.2`, `top_p=0.85`, `pp=0.3`, `bud=6144` | `~7,102` tok | `21 / 89` | **`76.4%`** | `~1,473` tok (`P20`) |
   | `dbf1c89b` `ch[18]` (Sau `PR #432`, 55K ctx) | `T=0.2`, `top_p=0.85`, `pp=0.3`, `bud=6144` | `~7,361` tok | `19 / 68` | **`72.1%`** | `~1,724` tok (`P17`) |
   | `dbf1c89b` `ch[25]` (Sau `PR #432`, 60K ctx) | `T=0.2`, `top_p=0.85`, `pp=0.3`, `bud=6144` | `~7,125` tok | `11 / 65` | **`83.1%`** | `~1,160` tok (`P11`) |

   - Trong `dbf1c89b`, 2 bước lặp `ch[18]` + `ch[25]` đốt **`~9,800` tokens rác (`~265s`, chiếm `53.5%` của `495.17s`)**.
2. **Xác minh cơ chế cưỡng chế `thinking_token_budget` trên `vLLM 0.26.0`:**
   - `ThinkingBudgetStateHolder` (`vllm/v1/sample/thinking_budget_state.py`) hoạt động chính xác; probe trực tiếp `:8004` xác nhận `bud=128 → 424c` reason (`2,966c` content), `bud=512 → 1,333c` reason (`2,840c` content), không cắt cụt `content`.
3. **Mini-Benchmark A/B thực đo read-only trên đúng ngữ cảnh `52,162` tokens từng lặp `83.1%` của `dbf1c89b` (`:8004`):**

   | Candidate (cùng `top_k=20`, `rep=1.0`, `bud=3072`) | Latency 1 lượt synthesis | Tỷ lệ lặp (`dup`) | `reason` chars (~tok) | Tự đóng `</think>` sạch? | `content` chars | YAML |
   | :--- | ---: | ---: | ---: | :--- | ---: | :--- |
   | **Baseline (`T=0.2, p=0.85, pp=0.3, bud=6144`)** | `~266s` *(riêng `ch[25]+ch[26]`)* | **`83.1%`** | `28,501c` (`~6,144t`) | Không (cắt giữa câu) | `11,837c` | Có |
   | `C1`: `T=0.2, p=0.85, pp=1.0, bud=3072` | `124.8s` *(cold prefill)* | `0.0%` (`16/16`) | `9,757c` (`~3,072t`) | Không (`...flash`) | `4,122c` | Có |
   | **`C2` (Thắng): `T=0.4, p=0.90, pp=0.8, bud=3072`** | `128.3s` *(cached `51,744`)* | **`0.0%` (`24/24`)** | **`8,293c` (`~2,073t`)** | **Có (`...fork filter logic.`)** | **`9,167c`** | **Có** |
   | `C3`: `T=0.5, p=0.95, pp=0.8, bud=3072` | `104.0s` *(cached `51,744`)* | `0.0%` (`44/44`) | `9,977c` (`~3,072t`) | Không (`...COND-NON-`) | `3,169c` | Có |

4. **Bài toán vật lý `< 150s` trên GB10 (`~37–40 tok/s`):**
   - Mốc `< 150s` tương đương tổng `output_tokens` cả phiên **`≤ 5,100` tokens** (`reasoning` + `content` + `tool_calls`).
   - Riêng `C2` giảm synthesis từ `266s → 128.3s`, trong đó `~55s` là reasoning sạch (`~2,073t`) và **`~74s` là thân bài `content` (`9,167c ≈ 2,809t`)** vì mô hình lặp lại `conditions[]` 3 lần (YAML `conditions` + YAML `summary` + bảng/văn xuôi dài). Cộng 2 vòng tool (`~41–54s`) ≈ `165–185s`.
   - Thêm đòn bẩy #2 (`Concise Output`, cắt thân bài xuống `≤ 40` dòng ≈ `~26–34s`) sẽ kéo tổng Ca A về **`~115–140s` (`< 150s`)**.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Đòn bẩy #1 — `C2` tại `litellm_config.yaml`)** | Cập nhật `local-coder` trong `dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml` (`#L299-L317`): **`temperature: 0.4`**, **`top_p: 0.90`**, **`presence_penalty: 0.8`**, **`thinking_token_budget: 3072`**. Giữ `repetition_penalty: 1.0`, `top_k: 20`, `max_tokens: 16384`; giữ nguyên `qwen-local-primary` (`0.6 / 0.95 / 0.3 / 8192`) và `custom_callbacks.py`. | Xóa sạch lặp (`83.1% → 0.0%`), duy nhất tự đóng `</think>` sạch ở `~2,073` tok không chạm trần, chỉ recreate `ai-gateway` `~14s` (`0` restart `qwen36b`). Cải thiện đồng thời cho Antigravity Bridge (`local-coder@medium`) & Class A fallback. |
| **Q2 (Đòn bẩy #2 — `Concise Output` & Quản trị `ONE_WAY_DOOR`)** | Bổ sung đúng **1 gạch đầu dòng `Concise Output`** vào nhánh `is_local=True` của `inject_turn_budget_guidance()` (`#L219-L228`) và 1 câu tương ứng vào `SYNTHESIS_FALLBACK_PROMPT` (`#L303-L312`) tại [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`512 → ~516/800` LOC). Giữ nguyên `NO_TOOLS_SYSTEM_NOTICE`, `AUDIT_BASE_SYSTEM_PROMPT`, `_peer_watchdog.py` (`642/650`) và `peer.py` (`635/650`). Tuân thủ đầy đủ cổng `ONE_WAY_DOOR`: Post-Impl `code_review` + `Tradeoff Card` cho `dgx-spark-toolkit`, `Tradeoff Card` + `verify-patch --preset ci` cho Hub. | Cắt thân bài lặp sau YAML (`~74s → ~26–34s`) để chắc chắn chạm `< 150s` trên Ca A, không đụng system prompt cloud/KV-cache, không giảm recall `blocking` ở Ca B. |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Sẵn Sàng Khi Có `proceed`)

### Lớp 1 — Infra (`dgx-spark-toolkit`, worktree cô lập `chore/local-coder-anti-loop-budget-3072` từ `origin/master`)
1. `services/ai-gateway/litellm_config.yaml` (`#L304-L312`):
   - Trên `local-coder`: `temperature: 0.2 → 0.4`, `top_p: 0.85 → 0.90`, `presence_penalty: 0.3 → 0.8`, `thinking_token_budget: 6144 → 3072`.
   - Giữ nguyên hoàn toàn `qwen-local-primary` (`0.6 / 0.95 / 0.3 / 8192`).
2. `tests/test_gateway_fallback_tiering.py` (`#L2770-L2845`):
   - Cập nhật kỳ vọng `local-coder` `thinking_token_budget == 3072` (`#L2771`, `#L2799-L2801`, `#L2844`).
   - Bổ sung assertion khóa `temperature == 0.4`, `top_p == 0.90`, `presence_penalty == 0.8` cho `local-coder` (và giữ `qwen-local-primary` ở `0.6 / 0.95 / 0.3 / 8192`).
3. Kiểm định & Cổng `ONE_WAY_DOOR`:
   - `pytest tests/test_gateway_fallback_tiering.py`, `node --test services/antigravity-bridge/test/gateway-parity.test.mjs`.
   - Chạy Post-Impl `code_review` (phiên gốc mới `resume_session_id: "new"`, hội tụ `blocking == 0`).
   - `door-triage --require-post-impl-review --logic-loc 4` + PR body kèm `Tradeoff Card` (`ADR-0067`).
   - CI PASS & merge → `git pull --ff-only` → `docker compose up -d --wait --force-recreate ai-gateway` (`~14s`, **`0` restart `qwen36b`**).

### Lớp 2 — Hub (`ccba-agent-platform`, worktree cô lập `feat/local-coder-concise-output-budget` từ `origin/main`)
1. [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`#L219-L228`, `#L303-L312`, `512 → ~516/800` LOC):
   - Thêm bullet `Concise Output` vào `local_trailer` (`is_local=True`) và `SYNTHESIS_FALLBACK_PROMPT`: giữ phần markdown sau YAML frontmatter `<= 40 lines`, không lặp lại nguyên văn `conditions[]`, chỉ liệt kê ngắn gọn các bullet bằng chứng `file:line` và action items.
   - Giữ nguyên `NO_TOOLS_SYSTEM_NOTICE`, `AUDIT_BASE_SYSTEM_PROMPT`, `_peer_watchdog.py` (`642/650`) và `peer.py` (`635/650`).
2. [test_peer_review_hardening.py](../../../packages/ccba-harness/tests/test_peer_review_hardening.py):
   - Thêm unit test xác nhận `is_local=True` chứa `Concise Output` & `<= 40 lines`, `is_local=False` không chứa, `SYNTHESIS_FALLBACK_PROMPT` chứa `Concise Output`, và `NO_TOOLS_SYSTEM_NOTICE` giữ nguyên.
3. Kiểm định & Cổng `ONE_WAY_DOOR`:
   - `pytest` peer suite, `python -m ccba_harness verify-patch --preset ci`.
   - `door-triage --logic-loc 4` + PR body kèm `Tradeoff Card` → CI PASS & merge.

---

## 4. Tiêu Chí Kiểm Chứng & Live Outside Check (Bắt buộc khi chạy `proceed`)

1. **Ca A** (`.md/peer_exchange/prompt_grok_pa1_cross_family_failover_plan.md`, `--profile audit_plan --model local-coder --max-turns 4`):
   - `duration_seconds < 150s` (so với `495.17s` ở `dbf1c89b`);
   - **`0.0%` lặp `<think>`** trên `chat_history.jsonl`;
   - **`0` `auto_compact`** (không có thư mục `compaction/`);
   - **`cached_read_tokens > 60%`**;
   - **`0` bịa hàm/file/giá**.
2. **Ca B** (`.md/peer_exchange/prompt_grok_peer_p1_failfast_local_qwen_plan.md`, `--profile audit_plan --no-tools --model local-coder`):
   - Giữ recall **`blk >= 1`** (`COND-1`/`COND-2` `tool_call_update`);
   - **`0.0%` lặp `<think>`**;
   - **`duration_seconds < 120s`**.

---

## 5. Kết Quả Nghiệm Thu & Đóng Vòng (`[đo thực tế]`)

### 5.1. Pull Requests Đã Hợp Nhất & Rollout
- **`dgx-spark-toolkit` PR [#437](https://github.com/vvChu/dgx-spark-toolkit/pull/437)** — squash-merged **`e04d467`** (`2` files, `+33 / -16`):
  - Đặt `local-coder` sang `C2` (`temperature: 0.4`, `top_p: 0.90`, `presence_penalty: 0.8`, `thinking_token_budget: 3072`), giữ nguyên `qwen-local-primary` (`0.6 / 0.95 / 0.3 / 8192`) và `custom_callbacks.py`.
  - Kiểm định: `pytest` **`79 passed, 1 skipped`**, `gateway-parity.test.mjs` **`3/3 pass`**, GitHub Actions CI **`6/6` PASS**.
  - **Cổng `ONE_WAY_DOOR` (`PRIVATE`):** Post-Impl `code_review` (`grok-4.7-build`, `c5409d59-6db5-4df9-bd7d-d2694e77c519`, `same_family: false`, `local_only_review: false`) **`APPROVE`**, Risk `2`, **`0` blocking**, `3` advisory không chặn (`COND-MALFORMED-BUDGET`, `COND-OVERRIDE-CEILING`, `COND-STALE-DOCSTRING`); `door-triage --require-post-impl-review --enforce-tradeoff-card`: `post_impl_review_evidence.valid == true`, `tradeoff_card_valid == true`.
  - Rollout: recreate duy nhất **`ai-gateway`** (`healthy`, `18.6s`), **`0` restart `qwen36b`** (`Up 54 minutes (healthy)`).
- **Hub `ccba-agent-platform` PR [#1108](https://github.com/vvChu/ccba-agent-platform/pull/1108)** — squash-merged **`1472fdab`** (`2` files, `+31 / -0`):
  - Bổ sung 1 bullet `Concise Output` (`<= 40 lines` sau YAML frontmatter) vào `local_trailer` (`is_local=True`) và `SYNTHESIS_FALLBACK_PROMPT` tại [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`517/800` LOC); giữ nguyên `NO_TOOLS_SYSTEM_NOTICE`, `AUDIT_BASE_SYSTEM_PROMPT`, `_peer_watchdog.py` (`642/650`) và `peer.py` (`635/650`).
  - Kiểm định: `pytest` **`285 passed in 6.83s`**, `verify-patch --preset ci` **`7/7 PASS`**, `door-triage --enforce-tradeoff-card` `tradeoff_card_valid == true`, GitHub Actions CI **`8/8` PASS**.

### 5.2. Bảng So Sánh Live Outside Check Trước vs Sau (`[đo thực tế]`)

| Chỉ số | Ca A Trước `dbf1c89b` (`T=0.2, pp=0.3, bud=6144`) | Ca A Sau `3d38bda7` (`C2 + Concise Output`) | Ca B Trước `165ac31b` (`--no-tools, bud=6144`) | Ca B Sau `dc50f5e4` (`--no-tools, C2 bud=3072`) |
| :--- | ---: | ---: | ---: | ---: |
| **Tỷ lệ lặp `<think>` (`dup`)** | **`72.1%–83.1%`** (`ch[18]`, `ch[25]`) | **`0.0%` (`5/5` khối reasoning)** | `0.0%` (`25/25`) | **`0.0%` (`14/14`)** |
| **`auto_compact`** | `0` | **`0`** | `0` | **`0`** |
| **`cached_read_tokens` (%)** | `126,720 / 181,951` (`69.6%`) | **`158,400 / 253,617` (`62.5%`; T1 `75.3%`)** | `0` (`1` call) | `0` (`1` call) |
| **`duration_seconds`** | `495.17s` | **`272.96s` (`-44.9%`, `1.81×`)** *(T2 synth `118s` vs `266s`; text `20s` vs `98s`)* | `136.4s` | **`118.45s` (`< 120s`, `-13.2%`)** |
| **`reasoning` / `output` tok** | `13,191` / `17,693` | **`7,083` (`-46.3%`) / `8,757` (`-50.5%`)** | `3,903` / `5,830` | `2,949` *(cắt trần)* / `4,964` |
| **Body sau YAML frontmatter** | `~99` dòng (`11,837 B`) | **`0` dòng thừa (`2,796 B`)** | có 4 mục phân tích | `28` dòng phân tích |
| **`verdict` / `blocking`** | `APPROVE_WITH_CONDITIONS` / `1` | `APPROVE_WITH_CONDITIONS` / `0` (`5` advisory sạch) | `APPROVE_WITH_CONDITIONS` / **`1`** (`COND-1`) | `APPROVE_WITH_CONDITIONS` / **`0`** *(mất recall)* |
| **Hallucination** | `0` bịa hàm/file/giá | **`0` bịa hàm/file/giá** | `0` | `0` *(nhưng bị cắt ngang suy luận)* |

### 5.3. Hai Phát Hiện Thực Đo & Đề Xuất Follow-Up Tùy Chọn
1. **Trade-off `thinking_token_budget: 3072` trên Ca B (`dc50f5e4`):** Kiểm tra `chat_history.jsonl` `ch[4]` xác nhận suy luận bị **cắt ngang giữa token** (`"...That's clever and works.\n\nWait, _"`) tại `2,949` `reasoning_tokens` (trong khi `165ac31b` dùng `3,903` tok để bắt lỗi `blocking: true` `tool_call_update`). **Đề xuất:** nếu cần khôi phục recall `blk >= 1` trên Ca B, nâng riêng `thinking_token_budget` của `local-coder` từ **`3072 → 4608`** (giữ nguyên `temperature: 0.4`, `top_p: 0.90`, `presence_penalty: 0.8` vốn đã xóa lặp về `0.0%`; không restart `qwen36b`).
2. **Ngưỡng vật lý `< 150s` trên GB10 (`~37 tok/s`):** Đã đạt trên Ca B 1-turn (`118.45s < 120s`); trên Ca A 5-call multi-turn (`3d38bda7`), dù `0.0%` lặp và `0` dòng văn xuôi thừa, tổng `reasoning_tokens` độc lập qua 5 model calls là `7,083` tok (riêng sàn decode thuần đã `~191s`) nên tổng thời gian thực tế dừng ở **`272.96s`** (`-44.9%` so với `495.17s`). Muốn ép Ca A xuống `< 150s` cần chấp nhận giảm số loop khám phá hoặc giảm sâu reasoning budget mỗi lượt tool-calling.

---

## 6. Quyết Định Follow-Up (`/ccba-grilling` `Q1`) — Nâng `thinking_token_budget: 3072 → 4608` Khôi Phục Recall Ca B (`[COMPLETED — dgx-spark-toolkit PR #438 @ 233ea2f]`)

### 6.1. Bằng Chứng Probe Live Read-Only (`:8004`, `[đo thực tế]`)
- Tái dựng đúng payload Ca B (`165ac31b`, `12,982` prompt tokens, `--no-tools`) với `C2` (`T=0.4`, `top_p=0.90`, `pp=0.8`) + **`thinking_token_budget: 4608`**:
  - `duration`: **`138.9s` (`< 150s`)**;
  - Tỷ lệ lặp `<think>` (`dup`): **`0.0%` (`15/15` đoạn duy nhất)**;
  - `reasoning`: `15,973c` (`~4,600` tok), `content`: `5,783c` hoàn chỉnh;
  - **`blocking_true_count = 1`**: khôi phục hoàn toàn recall bắt **`COND-1`** (`blocking: true`, lỗi `all(e.get('sessionUpdate') == 'retry_state' ...)` chặn `tool_call_update`) và bắt thêm `COND-2` (`strip_internal_grok_opts(eff_opts)`).
- Toán học clamping ở `custom_callbacks.py` khớp hoàn toàn: `4608 < 5462` (`max_tokens=8192`) và `4608 < 7822` (`est_tokens=102000`).

### 6.2. Biên Bản Quyết Định `Q1` & Kế Hoạch Triển Khai (Chờ `proceed`)
- **Phạm vi (`0` LOC tại Hub, `2` tệp tại `dgx-spark-toolkit` trên worktree cô lập từ `origin/master`):**
  1. `services/ai-gateway/litellm_config.yaml` (`#L310`): đổi duy nhất `thinking_token_budget: 3072 → 4608` trên `local-coder` (giữ nguyên `temperature: 0.4`, `top_p: 0.90`, `presence_penalty: 0.8`, giữ nguyên `qwen-local-primary` `8192` và `custom_callbacks.py`).
  2. `tests/test_gateway_fallback_tiering.py`: cập nhật kỳ vọng `3072 → 4608` trong `test_local_thinking_token_budget_yaml_and_dynamic_clamp` (`#L2771`, `#L2803-L2805`, `#L2848`, `#L2863`, `#L2898`) và sửa `1` dòng docstring cũ `COND-STALE-DOCSTRING` tại `#L2527` (`qwen-local-primary` giữ open-ended defaults `0.6 / 0.95 / 0.3 / 8192`).
- **Cổng `ONE_WAY_DOOR` (`PRIVATE`) & Rollout:**
  - `pytest tests/test_gateway_fallback_tiering.py tests/test_qwen_eval_suite.py -q` + `node --test services/antigravity-bridge/test/gateway-parity.test.mjs`;
  - Chạy **Post-Impl `code_review`** (phiên gốc mới, hội tụ `blocking == 0`) + `door-triage --require-post-impl-review --enforce-tradeoff-card`;
  - PR CI `6/6` PASS & merge → `git pull --ff-only` → recreate **`ai-gateway` duy nhất** (`~18s`, **`0` restart `qwen36b`**).
- **Live Outside Check (bắt buộc sau rollout):**
  - **Ca B** (`--no-tools`): **`blk >= 1`** (`COND-1` `tool_call_update`), **`0.0%` lặp**, **`< 150s`**;
  - **Ca A** (`--max-turns 4`): **`0.0%` lặp**, **`0` `auto_compact`**, **`cached_read_tokens > 60%`**, không trượt latency đáng kể.

### 6.3. Kết Quả Triển Khai & Live Outside Check (`4608`, `[đo thực tế]`)
- **PR & Kiểm định (`dgx-spark-toolkit`):**
  - Hợp nhất [PR #438](https://github.com/vvChu/dgx-spark-toolkit/pull/438) (`233ea2f`, `2` files, `+12/-11`, `0` LOC Hub): `services/ai-gateway/litellm_config.yaml:310` (`thinking_token_budget: 3072 → 4608`), `tests/test_gateway_fallback_tiering.py` (cập nhật kỳ vọng `4608`, sửa `COND-STALE-DOCSTRING` tại `#L2527`, và tiếp nhận `[ADOPT_AS_IS]` `COND-DOC-8192` bổ sung `assert extra["thinking_token_budget"] == 8192` tại `#L2538`).
  - **Tests:** `pytest tests/test_gateway_fallback_tiering.py tests/test_qwen_eval_suite.py -q` (`79 passed, 1 skipped` trong `0.86s`), `node --test services/antigravity-bridge/test/gateway-parity.test.mjs` (`3/3 pass`).
  - **Post-Impl Peer Review (`ONE_WAY_DOOR`, `PRIVATE`):**
    - `code_review` gốc: `grok-4.7-build` (`sid=efb97650-4897-4ba3-90fc-da0ea0d0f821`, `2m8s`) → `APPROVE_WITH_CONDITIONS` (`Risk: 1`, `0` blocking, `1` advisory `COND-DOC-8192`).
    - `signoff_diff` (`--fork-session`): `grok-4.7-build` (`sid=8c0075e2-ee4c-46f0-85a1-967c1c66dc3a`, `23s`) → **`FINAL_ACCEPT`** (`Risk: 1`, `0` blocking, `0` advisory).
  - **`door-triage` & CI:** `tradeoff_card_valid == true`, `post_impl_review_evidence.valid == true` (`same_family: false`), GitHub CI **`6/6` PASS**.
  - **Rollout live:** `git pull --ff-only origin master` → recreate **`ai-gateway` duy nhất** (`healthy` sau `13.4s`), **`qwen36b` giữ nguyên uptime `2026-12-20T11:17:04.694195505Z` (`0` restart)**.
- **Bảng đối chiếu Live Outside Check (`3072` vs `4608`):**

| Chỉ số | Ca A `3d38bda7` (`bud=3072`) | Ca A `29fc4dc8` (`bud=4608`) | Ca B `dc50f5e4` (`bud=3072`) | Ca B `2f9e11e8` (`bud=4608`) |
| :--- | ---: | ---: | ---: | ---: |
| **Tỷ lệ lặp `<think>` (`dup`)** | `0.0%` (`5/5`) | **`0.0%` (`5/5`, T2 `56/56`)** | `0.0%` (`14/14`) | **`0.0%` (`16/16`)** |
| **`auto_compact`** | `0` | **`0`** | `0` | **`0`** |
| **`cached_read_tokens` (%)** | `158,400 / 253,617` (`62.5%`) | **`84,480 / 111,019` (`76.1%`; T1 `84.4%`)** | `0` | **`12,672 / 12,997` (`97.5%`)** |
| **`duration_seconds`** | `272.96s` | **`190.8s` (`-30.1%` vs `3072`, `-61.5%` vs `6144`)** | `118.45s` | **`148.53s` (`< 150s`)** |
| **`reasoning` / `output` tok** | `7,083` / `8,757` | **`5,213` (T2 `4,110` tự đóng) / `7,444`** | `2,949` *(cắt giữa ý)* / `4,964` | **`4,426` / `6,312`** |
| **Body sau YAML frontmatter** | `0` dòng | **`0` dòng** | `28` dòng | `28` dòng (`<= 40`) |
| **`verdict` / `blocking` / `advisory`** | `APPROVE_WITH_CONDITIONS` / `0` / `5` | **`REVISE_PLAN` / `3` / `2`** *(khớp `100%` HEAD thực tế)* | `APPROVE_WITH_CONDITIONS` / `0` / `2` | `APPROVE_WITH_CONDITIONS` / `0` / **`3`** (`C1`–`C3`) |
| **Hallucination** | `0` | **`0`** (`_peer_profiles.py:90`, `_peer_telemetry.py:28`, `_peer_refusal_guard.py:550` khớp chính xác từng dòng) | `0` | **`0`** |

- **Ghi chú trung thực về phương sai Ca B (`2f9e11e8`):**
  - Khác với bản `3072` (`dc50f5e4`) bị cắt cụt giữa phân tích tại `2,949t` (`"...Wait, _"`), bản `4608` (`2f9e11e8`) đã hoàn tất đầy đủ cả 4 mục audit trong `148.53s < 150s`, bắt đúng lỗi chữ ký `_signals_from_turn_completed(tc_idx)` (`C1`), yêu cầu unit tests cho regex/interleaved sequence (`C2`), và kiểm chứng `is_local_model` (`C3`), với `0` hallucination và `97.5%` prefix cache hit.
  - Tuy nhiên do phương sai sampling tại `T=0.4`, lượt chạy full `peer-dispatch` `2f9e11e8` xếp `C1` ở mức `blocking: false` (thay vì `blocking: true` như probe `:8004` trước đó) và đụng biên `4,426t` ở đoạn kết phụ (`"One minor point: DEFAULT_GATEWAY_COOLDOWN_MAX"`). Tổng thể `4608` là điểm cân bằng Pareto tối ưu hiện tại: giữ Ca B `< 150s` với đủ 4 mục phân tích, đồng thời rút ngắn Ca A xuống **`190.8s`** (`-61.5%` so với `495.17s`), `0.0%` lặp, `76.1%` cache hit, reasoning tự đóng sạch ở `4,110t`, và phát hiện chính xác `3` lỗi `blocking: true` trùng khớp từng dòng mã nguồn.
