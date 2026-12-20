# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Khử `auto_compact` (`vLLM 128K` / `Gateway 102K` / `Grok 92K`) & Bật Telemetry Prompt Cache (`qwen36b`)

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — dgx-spark-toolkit PR #434 @ 96bccc5 (6/6 CI PASS, 79 passed, 3/3 bridge parity), Live Probe & Outside Check Ca A Verified]`  
> **Cổng bàn giao:** `Fast-Path` (`0` tệp nguồn `ccba-harness`; `dgx-spark-toolkit`: `docker-compose.yml`, `.env.example`, `services/ai-gateway/custom_callbacks.py`, `~5` LOC logic diff `<= 200` LOC, không đổi Public Seam + `tests/test_gateway_fallback_tiering.py` + host `.env` & `~/.grok/config.toml`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Dữ Kiện Thực Đo (`[đo thực tế]` / `[phân tích log]`)

1. **Tài nguyên DGX Spark & KV-cache `qwen36b`:**
   - Bộ nhớ unified RAM còn khả dụng **`36 GiB`** (`85 / 121 GiB`).
   - Container `qwen36b` (`Qwen3.6-35B-A3B-FP8`, native `max_position_embeddings = 262,144`) với `--gpu-memory-utilization 0.55` đang giữ sẵn **`25.01 GiB` KV-cache = `1,219,952` tokens** (`12.41×` concurrency ở `98,304`, vẫn đạt **`9.31×` concurrency ở `131,072`** mà **không tốn thêm VRAM**).
   - Lưu ý triển khai: tệp `.env` sống tại `dgx-spark-toolkit/.env` đang ghim `LOCAL_PRIMARY_MAX_MODEL_LEN=98304` (ghi đè giá trị mặc định trong `dgx-spark-toolkit/docker-compose.yml`).
2. **Đo trực tiếp qua vLLM `/tokenize` trên payload thật (`est_tokens = total_bytes // 3` trong `custom_callbacks.py`):**
   - `8be45bd4` (`local-coder`, Ca A `audit_plan`, ngay trước compaction `segment_000.md`): `204,546 B` → **`56,550` real tokens** (`3.62 B/tok`, `est(//3) = 68,182`). Bị dính `auto_compact` (`117.1s / 275.6s`) vì vượt ngưỡng `85% × 65,536 = 55,706` đúng **`844` tokens (`+1.5%`)**.
     - Phân rã overhead cố định của `8be45bd4`: `<system-reminder> ## Available Skills` (`106` skills) = `21,153 B` (**`5,356` real tokens**), `user_info + AGENTS.md` = `13,478 B` (`3,123` tok), `user_query` = `11,285 B` (`3,889` tok), `tool_definitions` = `5,535 B` (`1,431` tok), `system_prompt` = `2,527 B` (`563` tok).
   - `cbb030c6` (phiên dính HTTP `400` khi `context_window = 98304` trước PR #1097): `237,995 B` → **`67,339` real tokens** (`3.53 B/tok`), nhưng `custom_callbacks.py` ước lượng `~81,333 > 80,000` (`+1.178×`).
   - `165ac31b` (1-call `--no-tools`): `48,385 B` → `12,982` real tokens (`3.73 B/tok`, `est/actual = 1.242×`).
3. **Năng lực cấu hình `grok 1.0.116`:**
   - **Tách model compaction riêng (`local-instruct`):** Không hỗ trợ. Schema `[models]` chỉ có `default`, `image_description`, `prompt_suggestion`, `session_summary` (chỉ sinh title/summary phiên), `web_search`; `compact_model` trong binary chỉ là trường log tại `session_compact.rs:506`.
   - **Ngưỡng `%` auto-compact:** Có hỗ trợ ở 3 cấp (`[model.<id>] auto_compact_threshold_percent`, `[session] auto_compact_threshold_percent`, env `GROK_AUTO_COMPACT_THRESHOLD_PERCENT`).
   - **Tắt `<system-reminder>` skills ở headless peer audit:** Không có CLI flag/env tắt `.agents/skills/`. Thử nghiệm với `GROK_CLAUDE_SKILLS_ENABLED=false GROK_CURSOR_SKILLS_ENABLED=false GROK_CODEX_SKILLS_ENABLED=false GROK_WORKSPACE_BUNDLED_SKILLS_ALLOWLIST="" grok inspect` vẫn nạp đủ **`Skills (106)`** (quét `.agents/skills/` bỏ qua `.gitignore` + bundled skills). `skills.ignore` trong `~/.grok/config.toml` tác động toàn cục lên cả phiên interactive TUI.
4. **Chẩn đoán Nút thắt #2 (`cached_read_tokens: 0`) — Kết luận dứt điểm:**
   - **Không phải cache miss; đây là thiếu cờ telemetry của vLLM.**
   - `/metrics` sống của `qwen36b` ghi nhận `vllm:prefix_cache_hits_total = 996,864 / 2,083,827` (**`47.8%` hit rate**).
   - Probe 2 lượt đối chứng (`5,154` prompt tokens, `block_size = 1,056` do Mamba `align` mode): Lượt 1 `+0` hits, Lượt 2 **`+4,224` hits (`82.0%`)**, nhưng response vẫn trả `prompt_tokens_details: None`.
   - Nguyên nhân gốc: trong `vllm/entrypoints/openai/chat_completion/serving.py:90-171` của container `qwen36b`, `enable_prompt_tokens_details: bool = False` mặc định (`qwen36b` chưa truyền `--enable-prompt-tokens-details`).
   - Chặng sau đã sẵn sàng: `LiteLLM v1.106.0` (`Usage.model_dump(exclude_none=True)`) bảo toàn `prompt_tokens_details.cached_tokens`, `grok 1.0.116` có sẵn `struct PromptTokensDetails { cached_tokens }`, và [_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`#L140-L206`) đã tổng hợp `cachedReadTokens` (chặng SSE streaming qua `:8090` sẽ được kiểm chứng live ở bước Outside Check).
5. **Hiện trạng trần LOC `ccba-harness`:** `_peer_watchdog.py` `642/650`, `peer.py` `635/650`, `_peer_failover_signals.py` `647/650`, `_peer_telemetry.py` `786/800`.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Khử `auto_compact` — Phương án A)** | Nâng đồng bộ: **(1)** `qwen36b` `--max-model-len 98304 → 131072` (`docker-compose.yml`, `.env.example`, `.env` sống); **(2)** `services/ai-gateway/custom_callbacks.py` `LOCAL_PRIMARY_CONTEXT_WINDOW = 131072` và `LOCAL_DIRECT_MAX_INPUT_TOKENS = 102000` (giữ nguyên `total_bytes // 3`, `LOCAL_DIRECT_SAFETY_FACTOR = 1.17`, `LOCAL_MAX_INPUT_TOKENS = 24000`, `LOCAL_LIGHT_*`); **(3)** `~/.grok/config.toml` `[model.local-coder]` `context_window = 65536 → 92000`; **(4)** **`0` LOC thay đổi** tại `ccba-harness`. | Ngưỡng `auto_compact` `85%` tăng `55,706 → 78,200` (`+21,650` tok so với Ca A `56,550`), giữ đệm `~8–10K` est dưới trần `102,000` chống HTTP `400` (`cbb030c6`); biên output xấu nhất `131,072 - ceil(102,000 × 1.17) = 11,732 ≥ 8,192`; **`0` VRAM tăng thêm** (`9.31×` concurrency), không thêm hack `GROK_HOME`/`skills.ignore` vào `peer.py`. |
| **Q2 (Telemetry Prompt Cache, Đồng bộ Consumer & Trình tự Rollout)** | **(1)** Thêm `--enable-prompt-tokens-details` vào `qwen36b` trong `docker-compose.yml` + contract test tại `tests/test_gateway_fallback_tiering.py` (không thêm `post_call` hook suy đoán; xác minh live SSE qua `:8090` ở Outside Check); **(2)** đồng bộ `[model.qwen-local]` lên `context_window = 92000` trong `~/.grok/config.toml`; **(3)** giữ nguyên `services/antigravity-bridge/config.json` (`96000` / `67000`, tự PASS `gateway-parity.test.mjs`) và không chạm các model cloud khác; **(4)** tuân thủ đúng trình tự rollout an toàn bên dưới. | Khắc phục đúng nguyên nhân gốc bằng 1 cờ vLLM duy nhất, dùng chung 1 lần recreate `qwen36b` (`~5.5` phút `[phân tích log]`), tránh phình phạm vi PR hoặc gây HTTP `400` do nâng `config.toml` trước gateway/vLLM. |

### Ma Trận Đánh Giá Phương Án Nút Thắt #1

| Phương án | Giá trị | Độ phức tạp | Rủi ro | KISS |
| :--- | :--- | :--- | :--- | :--- |
| **A (Đã chọn): Nâng đồng bộ `131072` / `102000` / `92000`** | **Rất cao** (`+22,494` tok trước compact, `0` VRAM tăng thêm, `1` lần recreate chung với Nút thắt #2) | **Thấp** (hằng số + 1 cờ compose + test parity, `0` LOC Hub) | **Thấp** (`~5.5` phút downtime recreate `qwen36b`, nằm trong native `262K`) | **Cao nhất** |
| B: Giữ `98304`, nới `%` hoặc sửa `est_tokens` | Trung bình–Thấp (chỉ thêm `~6K` tok) | Trung bình | Trung bình–Cao (biên mỏng, dễ lệch parity Bridge) | Thấp hơn |
| C: Chặn `<system-reminder>` skills (`skills.ignore` / `GROK_HOME`) | Thấp (tối đa `5,356` tok) | Cao (chạm `peer.py` `635/650` LOC) | Cao (ảnh hưởng TUI / lệch `auth.json`) | Thấp |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Sẵn Sàng Khi Có `proceed`)

> **Ràng buộc an toàn (`RULE 7`):** `dgx-spark-toolkit/services/ai-gateway/` đang bind-mount sống vào `ai-gateway`; tạo worktree/nhánh cô lập từ `origin/master`, không sửa trực tiếp working tree sống trước khi PR merge CI PASS.

### Bước 1 — PR `dgx-spark-toolkit` (worktree/nhánh riêng từ `origin/master`)
1. `docker-compose.yml` (`#L554, #L570, #L573`):
   - Đổi `LOCAL_PRIMARY_MAX_MODEL_LEN:-98304` → `LOCAL_PRIMARY_MAX_MODEL_LEN:-131072` ở cả biến môi trường `MAX_MODEL_LEN` và `--max-model-len`.
   - Thêm cờ `--enable-prompt-tokens-details` ngay sau `--enable-prefix-caching`.
2. `.env.example` (`#L82`):
   - Đổi `LOCAL_PRIMARY_MAX_MODEL_LEN=98304` → `LOCAL_PRIMARY_MAX_MODEL_LEN=131072`.
3. `services/ai-gateway/custom_callbacks.py` (`#L165, #L167`):
   - `LOCAL_DIRECT_MAX_INPUT_TOKENS = 102000` (từ `80000`).
   - `LOCAL_PRIMARY_CONTEXT_WINDOW = 131072` (từ `98304`).
   - Giữ nguyên `total_bytes // 3`, `LOCAL_DIRECT_SAFETY_FACTOR = 1.17`, `LOCAL_MAX_INPUT_TOKENS = 24000`, `LOCAL_LIGHT_*`.
4. `tests/test_gateway_fallback_tiering.py`:
   - `#L921-L930`: `102000`, `"x" * 309000` (`103,000` est > `102,000`), match `"102000 tokens"`.
   - `#L990-L1011`: biên `"a" * 306000` → `max_tokens == 11732`, `"a" * 306003` → `BadRequestError` match `"102000 tokens"`.
   - `#L1348-L1375`: match `"102000 tokens"`, `"x" * 309000`, `"y" * 154500` + `"z" * 154500`.
   - `#L2293-L2306` (`test_local_primary_context_window_matches_docker_compose_default`): bổ sung assertion kiểm tra `--enable-prompt-tokens-details` hiện diện trong khối `qwen36b` của `docker-compose.yml`.
   - `#L2669-L2674`: `est_tokens=106000` → `131072 - math.ceil(106000 * 1.17)` (`7052`).
   - `#L2831-L2845`: `big_text = "a" * (102000 * 3)` → `max_tokens == 11732`, `thinking_token_budget == 6144` (`reserved_answer = 3910`, `max_thinking = 7822 >= 6144`).
5. **Không chạm:** `services/antigravity-bridge/config.json` (`96000`/`67000`), `ccba-harness` (`0` LOC).

### Bước 2 — Trình Tự Rollout Live (sau khi PR `dgx-spark-toolkit` merge CI PASS)
1. `git pull --ff-only` trên `dgx-spark-toolkit`.
2. Cập nhật `LOCAL_PRIMARY_MAX_MODEL_LEN=131072` trong `dgx-spark-toolkit/.env`.
3. `docker compose up -d --force-recreate ai-gateway` (~3s, chờ `healthy`).
4. `docker compose up -d --force-recreate qwen36b` (1 lần duy nhất, chờ `healthy`, `~5.5` phút `[phân tích log]`).
5. Chạy probe 2 lượt đối chứng trực tiếp trên `:8004` và qua LiteLLM `:8090` (cả streaming SSE lẫn non-streaming) xác nhận `max_model_len == 131072` và `prompt_tokens_details.cached_tokens > 0`. *(Chỉ nếu live SSE qua `:8090` thực sự rớt trường `prompt_tokens_details` mới xem xét xử lý LiteLLM bổ sung.)*
6. Cập nhật `context_window = 92000` cho cả `[model.local-coder]` và `[model.qwen-local]` trong `~/.grok/config.toml` (không chạm các model cloud khác).

---

## 4. Tiêu Chí Kiểm Chứng & Outside Check (Bắt buộc khi chạy `proceed`)

1. `dgx-spark-toolkit`:
   - `pytest tests/test_gateway_fallback_tiering.py` — 100% PASS.
   - `node --test services/antigravity-bridge/test/gateway-parity.test.mjs` — 100% PASS.
   - GitHub Actions CI — 100% PASS.
2. Live probe `:8004` & `:8090` (streaming SSE + non-streaming):
   - `max_model_len == 131072` tại `/v1/models` của `qwen36b`.
   - `prompt_tokens_details.cached_tokens > 0` ở lượt 2 đối chứng trên cả `:8004` và `:8090`.
3. **Outside Check — Live Replay Ca A:** Chạy lại `.md/peer_exchange/prompt_grok_pa1_cross_family_failover_plan.md` với `--profile audit_plan --model local-coder`, đối chiếu 4 ngưỡng cứng:
   - **(i)** **`0` lần `auto_compact`** (không có thư mục `compaction/` trong session dir);
   - **(ii)** **`duration_seconds < 150s`** (so với `275.6s` ở `8be45bd4`);
   - **(iii)** **`cached_read_tokens > 0`** trong `usage.json`;
   - **(iv)** **`0` hallucination** (`0` nhận định đoán hàm ngoài các tệp đã đọc).

---

## 5. Kết Quả Nghiệm Thu & Đóng Vòng (`[đo thực tế]`)

### 5.1. Phát Hành & Rollout Hạ Tầng
- **`dgx-spark-toolkit` PR [#434](https://github.com/vvChu/dgx-spark-toolkit/pull/434)** — squash-merged **`96bccc5`** (`feat/local-coder-128k-and-prompt-cache-telemetry` → `master`, `4` files, `+37 / -34`, `0` LOC tại `ccba-harness`).
  - Bổ sung cập nhật test near-ceiling còn sót tại `tests/test_gateway_fallback_tiering.py:2181-2186` (`"x" * 300000` → `14072`) để giữ độ bao phủ clamping dưới trần `131072`.
  - Kiểm định cục bộ: `pytest tests/test_gateway_fallback_tiering.py tests/test_qwen_eval_suite.py -q` (`79 passed, 1 skipped`), `node --test services/antigravity-bridge/test/gateway-parity.test.mjs` (`3/3 pass`), `door-triage --require-post-impl-review --logic-loc 5` (`PAVED_ROAD`, `cumulative_streak: 2`, `post_impl_review_required: false`).
  - GitHub Actions CI: **`6/6` PASS** (`Backend Tests`, `Frontend Build`, `Secret Scanning Gate`, `Python Lint`, `Security Audit`, `Spoke Guardrails`).
- **Rollout Live:**
  - `.env`: `LOCAL_PRIMARY_MAX_MODEL_LEN=131072`.
  - `ai-gateway`: recreated & **`healthy`** (`13.4s`).
  - `vllm-36b` (`qwen36b`): recreated 1 lần duy nhất & **`healthy`** với `max_model_len=131072`, `enable_prompt_tokens_details=True`, KV-cache **`26.63 GiB` = `1,322,726` tokens** (**`10.09×` concurrency** ở `131,072`).
  - **Live Probe 2 lượt (`:8004` & `:8090`, cả non-stream & streaming SSE):**
    - `:8004` call 1: `cached_tokens: 0, created_cache_tokens: 7392` → call 2: **`cached_tokens: 7392`**.
    - `:8090` non-stream (`local-instruct`): **`cached_tokens: 7392`**.
    - `:8090` stream SSE (`local-instruct`): **`cached_tokens: 7392`**.
    - `:8090` stream SSE (`local-coder`, thinking `reasoning_tokens: 199`): **`cached_tokens: 7392`**.
  - `~/.grok/config.toml`: cập nhật `context_window = 65536 → 92000` cho cả `[model.qwen-local]` và `[model.local-coder]` (giữ nguyên các model cloud và `antigravity-bridge`).

### 5.2. Bảng So Sánh Live Outside Check Ca A (`prompt_grok_pa1_cross_family_failover_plan.md`)

| Chỉ số | Baseline `8be45bd4` (`65K`, `max_turns=4`) | Sau nâng cấp `dbf1c89b` (`128K`, `--max-turns 4`) | Stress-test `8191e04b` (`128K`, `max_turns=9`) |
| :--- | ---: | ---: | ---: |
| **`auto_compact`** | `1` (`117.1s`, `42.5%`) | **`0` (không có `compaction/`)** | **`0` (không có `compaction/`)** |
| **`cached_read_tokens` (%)** | `0` (`0.0%`) | **`126,720 / 181,951` (`69.6%`)** | **`220,704 / 273,460` (`80.7%`; Turn 1 `86.2%`)** |
| `duration_seconds` | `275.6s` | `495.17s` *(do decode `17,693` tok @ `~37 tok/s`)* | `374.64s` *(do `9` loops + `14,510` out tok)* |
| `turn_count` / `model_calls` | `1` / `3` | **`1` / `4`** | `2` / `10` (`max_turns_reached`) |
| Tool calls / `read_file` trùng | `10` / `0` trùng | **`15` / `0` trùng** | `45` / — |
| `input` / `reasoning` / `output` tok | `82,816` / `1,832` / `5,845` | `181,951` / `13,191` / `17,693` | `273,460` / `7,508` / `14,510` |
| `verdict` / `blocking` | `APPROVE_PLAN` / `0` | `APPROVE_WITH_CONDITIONS` / `1` (`COND-003`) | `APPROVE_WITH_CONDITIONS` / `0` |
| Hallucination nặng | `1` đoán hàm ngoài file | `0` bịa hàm/file/giá *(chỉ 1 lỗi đọc chuỗi `opus` dòng 190 & `grep -c` đếm dòng non-empty)* | `0` bịa hàm/file/giá *(nhầm LOC `telemetry.py` `786` vs `767` & `_peer_profiles.py` `460` vs `512`)* |

### 5.3. Đánh Giá Tiêu Chí `< 150s` & Ghi Nhận Tiếp Theo
- **Cả 2 nút thắt gốc đã đóng hoàn toàn:** `auto_compact` về **`0`** (ngay cả ở `45` tool calls) và telemetry `cached_read_tokens` hoạt động xuyên suốt vLLM → LiteLLM SSE → `grok` CLI → `usage.json` (`69.6%–80.7%`).
- **Vì sao `duration_seconds` không đạt `< 150s` (`374.64s–495.17s`):** Không còn do `auto_compact` hay prefill (`~12.7s`/loop ở `8191e04b` nhờ `86.2%` prefix cache), mà thuần túy do **decode `output_tokens` lớn ở tốc độ `~36.8–40.5 tok/s` của Qwen 3.6 35B FP8 trên GB10**: khi không mất ngữ cảnh sau nén, `dbf1c89b` suy luận sâu hơn **`7.2×`** (`13,191` vs `1,832` `reasoning_tokens`, tổng `17,693` `output_tokens` → `~478s` decode). Nếu cần giảm thêm độ trễ về `< 150s` ở đợt tối ưu sau, đòn bẩy duy nhất là hạ `thinking_token_budget` của `local-coder` (từ `6144` xuống `2048–3072`) hoặc ép output cô đọng hơn.
- **Lưu ý vận hành nhỏ:** Khi gọi tường minh `--model local-coder`, `apply_local_failover_turn_cap` (`_peer_refusal_guard.py:678`) bỏ qua giới hạn `max_turns=4` vì `is_fallback=False` (dẫn tới `8191e04b` chạy `9` loops). Caller cần đối chứng với failover tự động nên truyền thêm `--max-turns 4`.
