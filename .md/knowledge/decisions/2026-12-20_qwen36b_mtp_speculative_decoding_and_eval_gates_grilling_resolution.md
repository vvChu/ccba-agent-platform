# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Bật MTP Speculative Decoding trên `qwen36b` (`vLLM 0.26.0` + GB10) & Khóa Hồi Quy Eval Suite (Hướng #2 + #4)

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — dgx-spark-toolkit PR #439 @ 0d8908a (6/6 CI PASS, 82 passed, 3/3 bridge parity, Post-Impl FINAL_ACCEPT), MTP k=2 Live & Baseline Pinned]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`dgx-spark-toolkit` `PRIVATE`, `7` tệp: `docker-compose.yml`, `.env.example`, `.md/scripts/qwen_eval_{evaluators,history,suite}.py`, `tests/test_{gateway_fallback_tiering,qwen_eval_suite}.py`; `0` LOC thay đổi tại Hub; bắt buộc Pre-Impl `audit_plan` + Post-Impl `code_review` + `Tradeoff Card`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`  
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Dữ Kiện Thực Đo & Phản Biện Kép (Double-Pass Adversarial Review)

### 1.1. Vòng 1 — Code-First Research (`[đo thực tế]`, `[phân tích log]`, `[kiểm tra mã nguồn vLLM 0.26.0]`)

1. **Baseline đang chạy live (không làm lại):**
   - `dgx-spark-toolkit` (`master @ 233ea2f`): `PR #425` (`3a58d2a`: `ipc: host`, `LOCAL_PRIMARY_GPU_UTIL=0.55`, `Xid 154` circuit breaker), `PR #434` (`96bccc5`: `--max-model-len 131072 --enable-prompt-tokens-details`, `custom_callbacks.py` `102000`, `~/.grok/config.toml` `92000`), `PR #437` (`e04d467`) + `PR #438` (`233ea2f`: `local-coder` `C2 + bud=4608`, `T=0.4`, `top_p=0.90`, `pp=0.8`, `thinking_token_budget=4608`, `max_tokens=16384`).
   - Hub `ccba-agent-platform` (`main @ a3616a07`): `PR #1108` (`1472fdab`: `Concise Output <= 40 lines`), `PR #1109` (`a3616a07`: lưu trữ 2 biên bản trước tại [2026-12-20_local_coder_128k_and_prompt_cache_telemetry_grilling_resolution.md](2026-12-20_local_coder_128k_and_prompt_cache_telemetry_grilling_resolution.md) và [2026-12-20_local_coder_anti_loop_and_concise_latency_grilling_resolution.md](2026-12-20_local_coder_anti_loop_and_concise_latency_grilling_resolution.md)).
   - Live `local-coder` hiện tại (`[đo thực tế]`): **Ca A** (`29fc4dc8`, `--max-turns 4`) = **`190.8s`** (`0.0%` lặp, `76.1%` cache, `5,213` reason / `7,444` out tok, `3` blocking); **Ca B** (`2f9e11e8`, `--no-tools`) = **`148.53s`** (`0.0%` lặp, `97.5%` cache, `4,426` reason / `6,312` out tok, `3` advisory `C1`–`C3`).
2. **Khả năng hỗ trợ MTP của `vLLM 0.26.0` trên `Qwen3_5MoeForConditionalGeneration`:**
   - **Trọng số MTP có sẵn (`[đo thực tế]`):** `/models/model/mtp.safetensors` chứa **`1,560` tensors = `0.795 GiB`** (`785` BF16 + `775` FP8_E4M3, `1` lớp `mtp.layers.0` kiểu `full_attention` + `256` experts). `config.json` đã khai báo đủ `10` submodule BF16 của `mtp.*` trong `quantization_config.modules_to_not_convert`.
   - **`method` hợp lệ (`[kiểm tra mã nguồn vLLM 0.26.0]`):** Dùng **`"mtp"`**; `config/speculative.py:686-690` đánh dấu `"qwen3_next_mtp"` / `"qwen3_5_mtp"` là deprecated và tự chuyển sang `"mtp"`. `config/speculative.py:517-525` tự ánh xạ `qwen3_5_moe_text` → `Qwen3_5MoeMTP` (`model_executor/models/qwen3_5_mtp.py:308`).
   - **Backend thực tế đang chạy (`[phân tích log]`):** Full-attention dùng **`FLASH_ATTN` (FA2)**, 30 lớp linear attention dùng **Triton/FLA GDN**, MoE dùng **MARLIN FP8** (`VLLM_TEST_FORCE_FP8_MARLIN=1`), Linear FP8 dùng **CutlassFp8BlockScaledMMKernel**. *(Lưu ý: `ATTENTION_BACKEND=flashinfer` thiếu tiền tố `VLLM_` nên không kích hoạt FlashInfer, và `VLLM_USE_FLASHINFER_MOE_FP4=0` báo `Unknown vLLM environment variable` — giữ nguyên để cô lập biến số khi bật MTP.)* `Qwen3_5MultiTokenPredictor` (`qwen3_5_mtp.py:107`) tái sử dụng `Qwen3_5DecoderLayer(..., layer_type="full_attention")` nên tương thích nguyên bản với `FLASH_ATTN` + `MARLIN FP8`.
   - **Tương thích đồng thời toàn bộ tính năng đang chạy (`[kiểm tra mã nguồn vLLM 0.26.0]`):**
     - Mamba `align` + prefix caching: `qwen3_5_mtp.py:216-220` chỉ cấm `mamba_cache_mode="all"` và yêu cầu `align` (đúng mode mặc định); có fused GPU kernel `postprocess_mamba_align_gpu` (`v1/worker/mamba_utils.py:1103`) và nhánh `spec_sequence_masks` (`qwen_gdn_linear_attn.py:1375`).
     - `thinking_token_budget: 4608` + `presence_penalty: 0.8`: `v1/sample/rejection_sampler.py:321-348` áp dụng cả `apply_all_penalties()` lẫn `thinking_budget_state_holder.apply_to_logits(..., spec_token_ids=...)`; `thinking_budget_state.py:326-445` tự rollback về `in_think=True` khi token trước `</think>` bị reject.
     - `--enable-prompt-tokens-details`, `--reasoning-parser qwen3`, `--tool-call-parser qwen3_coder`, Vision (`SupportsMultiModal`, `llm_base_proposer.py:1377`), `async_scheduling=True` (`config/vllm.py:1040,1127`, chỉ tắt `cascade_attn`).
3. **Tác động VRAM / Unified Memory & Rủi ro `Xid 154` trên Blackwell GB10:**
   - **Hiện trạng live (`[đo thực tế]` + `[phân tích log]`):** Host còn **`28 GiB` available** (`92 / 121 GiB` used, Swap `6.9 / 31 GiB`). `qwen36b` (`limits.memory: 78G`, `GPU_UTIL=0.55` = `66.93 GiB`): `34.69 GiB` weights + `2.56 GiB` peak activation + `2.97 GiB` non-torch + `0.37 GiB` CUDA graphs (`PIECEWISE=19 max 128`, `FULL=11 max 64`) + **`26.63 GiB` KV-cache (`1,322,726` tok, `10.09×` ở 128K)**.
   - **Chi phí MTP (`[kiểm tra mã nguồn vLLM 0.26.0]`):** `embed_tokens` và `lm_head` **được chia sẻ pointer** với target model (`llm_base_proposer.py:1403-1576`) → weights tăng thêm chỉ **`~0.80 GiB`**; KV-cache thêm `1` lớp `full_attention` (`10 → 11`) và `MambaSpec` cộng `num_speculative_blocks = k` cho mỗi request đang chạy (`model_executor/layers/mamba/abstract.py:56`, `v1/kv_cache_interface.py:716`: `2 + k` blocks/req). Concurrency 128K dự kiến `~8.5–9.0×` (`[ước lượng lý thuyết — chưa kiểm chứng]`).
   - **Cấm dùng `--enforce-eager`:** Tắt cả `torch.compile` và CUDA graphs (`config/vllm.py:1162-1168`), làm sụp tốc độ 30 lớp GDN. Cả `FLASH_ATTN` FA2 và `GDNAttentionMetadataBuilder` đạt `AttentionCGSupport.UNIFORM_BATCH` → giữ `FULL_AND_PIECEWISE` cho target và `PIECEWISE` cho drafter.
4. **Hiện trạng Hướng #4 (`[đo thực tế]` trên `dgx-spark-toolkit`):**
   - `docker-compose.yml:527` đang dùng tag động `vllm/vllm-openai:latest`; digest thực tế đang chạy là `vllm/vllm-openai@sha256:ffb2d59b1c059a5bd8d781320c9f5189de8293693b7d95da54befddaa54abf52`.
   - `tests/test_qwen_eval_suite.py` kiểm định hermetic 4 module trong `.md/scripts/qwen_eval_{cases,evaluators,history,suite}.py`, chạy trong job `Backend Tests` của `.github/workflows/ci.yml:41-49`.

### 1.2. Vòng 2 — Self-Adversarial Review (4 Điểm Mù & Lỗi Stale Đã Phát Hiện)

1. **Bẫy băng thông `lm_head` trên GB10 (`[kiểm tra mã nguồn]` + `[ước lượng lý thuyết — chưa kiểm chứng]`):** `lm_head` (`248,320 × 2,048` BF16 = `0.95 GiB`). Với `mtp_num_hidden_layers == 1`, đặt `num_speculative_tokens = k > 1` phải chạy autoregressive `k` lần qua cùng `mtp.layers.0` + `lm_head` (`config/speculative.py:897-905`). Cần đo A/B thực tế giữa `k=2` và `k=3` trên ngữ cảnh Ca A/Ca B trước khi chốt giá trị cuối.
2. **Bẫy phình CUDA Graph `4×` & Rollback `gt=0` (`[kiểm tra mã nguồn vLLM 0.26.0]`):** `config/vllm.py:1793-1796` đặt `max_cudagraph_capture_size = min(max_num_seqs * (1 + k) * 2, 512)`. Với `max_num_seqs = 64`, bật `k=2..3` đẩy trần từ `128 → 384–512` (nguy cơ phân mảnh Unified Memory / `Xid 154`) → khóa `--compilation-config '{"max_cudagraph_capture_size": 128}'` (`compilation.py:1526-1548` tự làm tròn bội số `1+k`: `k=2 → [..., 126]`, `k=3 → [..., 128]`). Đồng thời `num_speculative_tokens` có ràng buộc Pydantic `gt=0` (`config/speculative.py:88`), nên rollback tắt MTP phải là gỡ cờ `--speculative-config` / `git revert` (không truyền `0`).
3. **Bẫy đo TPS tụt giả & thiếu block Mamba ở eval suite (`[kiểm tra mã nguồn]`):**
   - `_stream_once()` (`.md/scripts/qwen_eval_suite.py:819,959`) đang tính `tps = chunk_count / gen_dt` và không truyền `stream_options={"include_usage": True}`. Dưới MTP, mỗi SSE chunk chứa nhiều accepted tokens → TPS sẽ tụt giả `2×–3×` và kích hoạt báo động hồi quy sai.
   - `STABILITY-STREAM-CACHE-REPLAY` (`.md/scripts/qwen_eval_suite.py:997`) chỉ dùng prompt `~30` tok, nhỏ hơn Mamba `align` `block_size = 1,056` tok nên không hit prefix cache; case mới `STABILITY-SSE-PREFIX-CACHE` bắt buộc dùng prompt **`>= 2,400` tok** (`> 2 × 1,056`).
4. **Lỗi stale & thiếu metric Prometheus (`[kiểm tra mã nguồn]`):**
   - `INFRA-VLLM-DIRECT` (`.md/scripts/qwen_eval_suite.py:354`) vẫn hardcode `max_len == 98304` (sẽ FAIL trên live `131072` sau `PR #434`).
   - `parse_vllm_prometheus_metrics()` (`.md/scripts/qwen_eval_evaluators.py:488-496`) chưa đọc 3 counter MTP: `vllm:spec_decode_num_drafts_total`, `vllm:spec_decode_num_draft_tokens_total`, `vllm:spec_decode_num_accepted_tokens_total`.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 — Hướng #2 (MTP & CUDA Graph Cap)** | **Phương án A:** Kích hoạt `--speculative-config '{"method": "mtp", "num_speculative_tokens": ${LOCAL_PRIMARY_MTP_TOKENS:-2}}'` + `--compilation-config '{"max_cudagraph_capture_size": 128}'` trên `vllm-36b`. Giữ `FULL_AND_PIECEWISE`, `LOCAL_PRIMARY_GPU_UTIL=0.55`, `max_model_len=131072`, `max_num_seqs=64`, `FLASH_ATTN`/`MARLIN FP8`, `C2 + bud=4608`, `Concise Output`. | Tối ưu điểm ngọt băng thông `lm_head` trên GB10, tránh phình CUDA graph lên `512` (`Xid 154`), cô lập biến số; đo nhanh A/B `k=2` vs `k=3` khi rollout live để chọn điểm tối ưu thực đo. Rollback bằng gỡ cờ/`git revert` (do Pydantic `gt=0`). |
| **Q2 — Hướng #4 (Eval Gates, Pin Digest & Đóng Gói PR)** | **Phương án A:** Gom chung vào **1 PR atomic** trên `dgx-spark-toolkit` (`ONE_WAY_DOOR` `PRIVATE`: Pre-Impl `audit_plan` + Post-Impl `code_review` + `Tradeoff Card`, `0` file mới, `0` LOC Hub): pin `${VLLM_IMAGE:-vllm/vllm-openai@sha256:ffb2d59b1c059a5bd8d781320c9f5189de8293693b7d95da54befddaa54abf52}`, sửa stale `131072` & SSE `include_usage` TPS, thêm 3 khóa hồi quy (`STABILITY-LONGCTX-ANTI-LOOP`, `STABILITY-SSE-PREFIX-CACHE` `>= 2,400` tok, `mtp_acceptance_rate` Prometheus gate) kèm unit tests hermetic. | Khóa đồng bộ ngay từ lượt bật MTP, không để khoảng trống eval live bị gãy (`98304` & `chunk_count`), vẫn cho phép override `VLLM_IMAGE` qua `.env` khi chủ động nâng cấp. |

### Ma Trận Đánh Giá Phương Án

| Hạng mục / Phương án | Giá trị | Độ phức tạp | Rủi ro | KISS |
| :--- | :--- | :--- | :--- | :--- |
| **Q1-A (Đã chọn):** `method: "mtp"` (`k=${LOCAL_PRIMARY_MTP_TOKENS:-2}`) + cap `128` + A/B `2` vs `3` | **Rất cao** (mục tiêu `~55–65+ tok/s`, Ca A `< 150s`, Ca B `< 110s`) | **Thấp** (2 cờ compose + 1 env) | **Thấp** (giới hạn CUDA graph, giữ `GPU_UTIL=0.55`) | **Cao nhất** |
| Q1-B: Cứng `k=3`, không cap CUDA graph (`512`) | Cao nếu $\alpha_3$ cao | Thấp | Trung bình–Cao (`Xid 154` / fragmentation) | Trung bình |
| Q1-C: Cứng `k=1` bảo thủ | Trung bình (`Ca B ~105–112s`) | Thấp | Thấp nhất | Cao |
| **Q2-A (Đã chọn):** 1 PR atomic (MTP + pin `@sha256:` + sửa 2 bug eval + 3 gate + hermetic tests) | **Rất cao** | **Thấp–Trung bình** (`7` tệp sửa tại chỗ, `0` file mới) | **Thấp** | **Cao nhất** |
| Q2-B: Tách 2 PR riêng | Cao | Trung bình (`2×` CI + `2×` `code_review`) | Thấp | Trung bình |
| Q2-C: Bỏ qua `qwen_eval_suite.py` | Trung bình (lỗ hổng eval gãy) | Thấp | Trung bình | Thấp |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (1 PR Atomic trên `dgx-spark-toolkit`, Chờ `proceed`)

> **Ràng buộc an toàn (`RULE 7`):** Tạo `git worktree` cô lập (`feat/qwen36b-mtp-and-eval-gates`) từ `origin/master`; tuyệt đối không sửa trực tiếp working tree sống hoặc restart `qwen36b`/`ai-gateway` trước khi PR merge CI `6/6` PASS.

1. **`docker-compose.yml` (`#L526-L583`):**
   - Pin `image: ${VLLM_IMAGE:-vllm/vllm-openai@sha256:ffb2d59b1c059a5bd8d781320c9f5189de8293693b7d95da54befddaa54abf52}`.
   - Thêm vào `command: >` (dạng single-quoted JSON y hệt `--limit-mm-per-prompt '{"image": 1}'` tại `#L568` — `COND-08`):
     - `--speculative-config '{"method": "mtp", "num_speculative_tokens": ${LOCAL_PRIMARY_MTP_TOKENS:-2}}'`
     - `--compilation-config '{"max_cudagraph_capture_size": 128}'`
2. **`.env.example` (`#L77-L84`):**
   - Thêm `LOCAL_PRIMARY_MTP_TOKENS=2` và comment tùy chọn `VLLM_IMAGE` (đồng thời xác minh trước khi recreate rằng host `.env` giữ `LOCAL_PRIMARY_GPU_UTIL=0.55`, lưu ý `.env.example:81` đang là `0.75` — `COND-09`).
3. **`.md/scripts/qwen_eval_evaluators.py` (`#L479-L511`):**
   - Thêm hàm thuần `evaluate_reasoning_repetition(reasoning_text: str, *, min_para_chars: int = 40, max_dup_ratio: float = 0.0) -> EvaluationOutcome` (`COND-07`, `COND-10`): loại bỏ fenced code blocks (` ```...``` `) và dòng bảng markdown (`|...|`), tách đoạn theo dòng trống, chuẩn hóa lowercase + gộp khoảng trắng, chỉ giữ đoạn có độ dài `>= min_para_chars` (`40`). Khi `total == 0`, **trả về `dup_ratio = 0.0` (`passed=True`, `score=1.0`, `metrics={"total_paras": 0, "unique_paras": 0, "dup_ratio": 0.0}`)** (không chia cho `0`). Khi `total > 0`, tính `dup_ratio = (total - unique) / total`, fail khi `dup_ratio > max_dup_ratio` (`0.0`).
   - Mở rộng `parse_vllm_prometheus_metrics()` đọc thêm `vllm:spec_decode_num_drafts_total`, `vllm:spec_decode_num_draft_tokens_total`, `vllm:spec_decode_num_accepted_tokens_total`.
4. **`.md/scripts/qwen_eval_history.py` (`#L58-L78, #L231-L258`):**
   - Giữ nguyên `stream_instruct_tps` và `stream_coder_tps` đo theo `chunk_count / gen_dt` (`COND-04`) để không lệch đơn vị với baseline `gateway:standard` đang pin; thêm `stream_instruct_tok_tps` / `stream_coder_tok_tps` (từ `usage.completion_tokens / gen_dt`, **chỉ ghi khi `completion_tokens > 0` và `tok_tps > 0`** theo guard `tps > 0` tại `qwen_eval_history.py:205` — `COND-12`) và `MetricSpec("mtp_acceptance_rate", "MTP Acceptance Rate", "ratio", "higher_better", 0.15, 0.05, True)`.
   - Mở rộng `extract_metrics(results, *, spec_decode_delta: Optional[Dict[str, float]] = None)` và `build_history_record()` truyền `spec_decode_delta=payload.get("spec_decode_delta")`: khi `draft_tokens_delta > 0`, gán `metrics["mtp_acceptance_rate"] = round(accepted_delta / draft_tokens_delta, 4)`; **bỏ qua key** khi `draft_tokens_delta <= 0` hoặc thiếu snapshot (`COND-02`, `COND-11`). Tuyệt đối không đọc từ `INFRA-VLLM-DIRECT.extra.vllm_metrics`.
5. **`.md/scripts/qwen_eval_suite.py` (`#L342-L377, #L746-L830, #L993-L1040, #L1107-L1142`):**
   - Đọc `expected_max_model_len` từ `docker-compose.yml` bằng regex `LOCAL_PRIMARY_MAX_MODEL_LEN:-(\d+)` (fallback `131072` nếu file vắng mặt) trong `_check_vllm_direct_parity()`.
   - Truyền `stream_options={"include_usage": True}` trong `_stream_once()`; **đọc `evt.get("usage")` TRƯỚC `if not choices: continue` (`#L799-L801` — `COND-01`)** để lấy `usage.completion_tokens` (`tok_tps = completion_tokens / gen_dt`) và `usage.prompt_tokens_details.cached_tokens`, đồng thời giữ `tps = chunk_count / gen_dt` (`COND-04`).
   - Thêm `STABILITY-LONGCTX-ANTI-LOOP` (`local-coder`, ngữ cảnh `~6K–8K` tok, kiểm `evaluate_reasoning_repetition()` `dup_ratio == 0.0` và `content` không rỗng).
   - Thêm `STABILITY-SSE-PREFIX-CACHE` (gọi `_stream_once(..., bypass_cache=False)` — `COND-03` — 2 lượt giống nhau trên `local-coder` qua `:8090` với prompt `>= 2,400` tok `> 2 × 1,056`; streaming `local-coder` đã tự bypass Redis qua `_bypass_cache_for_streaming_local_thinking` tại `custom_callbacks.py:929-946`, assert lượt 2 `cached_tokens > 0` và vẫn giữ `reasoning_content`).
   - Lấy Prometheus start snapshot **trước** các check trong `execute_suite()` và end snapshot **sau** `run_stability_checks()` (`COND-02`); tính `mtp_acceptance_rate = accepted_delta / draft_tokens_delta` và `mtp_mean_accepted_len = 1.0 + accepted_delta / drafts_delta` chỉ khi `draft_tokens_delta > 0` / `drafts_delta > 0`.
6. **`tests/test_gateway_fallback_tiering.py` (`#L2293-L2308`):**
   - Cắt slice `vllm-36b` từ `"  vllm-36b:\n"` tới `"restart:"` (sửa lỗi `container_name: qwen36b` đứng *sau* dòng `image:` tại `#L527-L528` — `COND-05`), assert chứa `@sha256:`, `--speculative-config`, `--compilation-config`, `--enable-prompt-tokens-details`, và assert qua `shlex.split` rằng mỗi JSON value sau `--limit-mm-per-prompt`, `--speculative-config`, `--compilation-config` là **đúng 1 argv token** (`COND-08`).
7. **`tests/test_qwen_eval_suite.py`:**
   - Cập nhật mock `max_model_len: 131072` (từ `98304`).
   - Thêm unit tests hermetic cho: `evaluate_reasoning_repetition()` (bỏ qua fenced code/bảng/đoạn ngắn, bắt lặp chính xác), Prometheus `spec_decode_*` parser, `_stream_once()` đọc `usage` chunk `choices: []` trước guard (`completion_tokens`, `tok_tps` giữ nguyên `chunk_count` `tps`, `cached_tokens`), `STABILITY-SSE-PREFIX-CACHE` (`bypass_cache=False`), `STABILITY-LONGCTX-ANTI-LOOP`, và `mtp_acceptance_rate` delta/gate (bỏ qua khi `draft_delta <= 0`).

---

## 4. Trình Tự Rollout & Outside Check Bắt Buộc (Sau `proceed` + Merge PR)

1. Kiểm định trước merge: `pytest tests/test_gateway_fallback_tiering.py tests/test_qwen_eval_suite.py -q`, `node --test services/antigravity-bridge/test/gateway-parity.test.mjs`, Post-Impl `code_review` (phiên gốc mới `resume_session_id: "new"`, hội tụ `blocking == 0`), `door-triage --require-post-impl-review --enforce-tradeoff-card`, GitHub CI `6/6` PASS.
2. Rollout live & Rollback an toàn (`COND-06`, `COND-09`):
   - Trước khi recreate, ghi nhận `RepoDigest` đang chạy (`vllm/vllm-openai@sha256:ffb2d59b1c059a5bd8d781320c9f5189de8293693b7d95da54befddaa54abf52`) và xác nhận host `.env` đặt `LOCAL_PRIMARY_GPU_UTIL=0.55`.
   - `git pull --ff-only` → `docker compose up -d --wait --force-recreate vllm-36b` (`k=2`). Kiểm tra startup log (`Qwen3_5MoeMTP`, `Mamba align`, CUDA graph pool, KV-cache GiB) và `nvidia-smi --query-gpu=gpu_recovery_action` = `None`.
   - **Rollback chính xác (không dùng `git revert` về `:latest`):** Nếu startup lỗi, chậm hơn baseline hoặc crash-loop (lưu ý `healthcheck.start_period: 10m`, `restart: unless-stopped`, và `smart_watchdog.py:93-98` chỉ cô lập lỗi CUDA sau `VLLM_CRASHLOOP_RESTART_THRESHOLD = 5`, không tự cô lập lỗi cấu hình MTP non-CUDA), gỡ cờ `--speculative-config` nhưng **giữ nguyên image digest đã pin** `vllm/vllm-openai@sha256:ffb2d59b...` rồi `docker compose up -d --wait --force-recreate vllm-36b`.
3. A/B benchmark nhanh `k=2` vs `k=3` (override `.env` `LOCAL_PRIMARY_MTP_TOKENS=3` + recreate `vllm-36b` nếu cần đo so sánh) trên payload Ca A/Ca B; chốt giá trị tối ưu (nếu `k=3` thắng rõ thì mở PR follow-up 1 dòng).
4. **Outside Check độc lập bắt buộc (`NO_PROXY=127.0.0.1,localhost`):**
   - **Ca A** (`prompt_grok_pa1_cross_family_failover_plan.md`, `--profile audit_plan --model local-coder --max-turns 4`): **`< 150s`**, `cached_read_tokens > 60%`, `dup == 0.0%`, `0` `auto_compact`, `0` hallucination.
   - **Ca B** (`prompt_grok_peer_p1_failfast_local_qwen_plan.md`, `--profile audit_plan --no-tools --model local-coder`): **`< 110s`**, `dup == 0.0%`, `0` hallucination.
   - **Eval Suite Baseline:** `NO_PROXY=127.0.0.1,localhost python3 .md/scripts/qwen_eval_suite.py --mode gateway --profile standard --tag mtp-v1 --pin-baseline --fail-on-regression` → `100%` PASS (giữ `stream_*_tps` so sánh đồng nhất với baseline cũ; `stream_*_tok_tps` và `mtp_acceptance_rate` ghi nhận làm baseline MTP mới).

---

## 5. Đối Soát Pre-Impl Peer Plan Audit (`audit_plan`, Pass 1: `grok-4.7-build`, `c7ce3614-68cf-4a5a-8699-472d3f080f50`)

- **Verdict Pass 1:** `REVISE_PLAN` (`Risk: 4`, `7` blocking + `2` advisory, `$0.5826`, `212.47s`, `degraded_reasoning: false`).
- **Triage theo §20.3 (đã kiểm chứng trực tiếp mã nguồn `dgx-spark-toolkit`):**

| ID | Mức | Disposition | Bằng chứng `file:line` & Điều chỉnh |
| :--- | :--- | :--- | :--- |
| `COND-01` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_suite.py:799-801` — đọc `evt.get("usage")` TRƯỚC `if not choices: continue`. |
| `COND-02` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_suite.py:352-364,1108-1127`, `.md/scripts/qwen_eval_history.py:469` — lấy snapshot Prometheus đầu–cuối `execute_suite()`, bỏ qua `mtp_acceptance_rate` khi `draft_delta <= 0`. |
| `COND-03` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_suite.py:757-759`, `services/ai-gateway/custom_callbacks.py:138-141,929-946` — `STABILITY-SSE-PREFIX-CACHE` gọi `_stream_once(..., bypass_cache=False)` (streaming `local-coder` đã tự bypass Redis). |
| `COND-04` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_suite.py:819`, `.md/scripts/qwen_eval_history.py:59-62` — giữ `stream_*_tps` theo `chunk_count / gen_dt`; tách metric mới `stream_*_tok_tps` theo `usage.completion_tokens / gen_dt`. |
| `COND-05` | `blocking` | `[ADOPT_AS_IS]` | `docker-compose.yml:527-528`, `tests/test_gateway_fallback_tiering.py:2306` — cắt slice từ `"  vllm-36b:\n"` tới `"restart:"` để assert `@sha256:` trên dòng `image:`. |
| `COND-06` | `blocking` | `[ADOPT_AS_IS]` | `docker-compose.yml:527,540,582`, `scripts/smart_watchdog.py:93-98` — rollback giữ nguyên digest đã pin (không `git revert` về `:latest`), ghi rõ ngưỡng CUDA-only `5` restarts. |
| `COND-07` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_evaluators.py` — chốt contract `evaluate_reasoning_repetition`: bỏ fenced code + table rows, `len >= 40`, normalize, `max_dup_ratio = 0.0`. |
| `COND-08` | `advisory` | `[ADOPT_AS_IS]` | `docker-compose.yml:568` — giữ single-quoted JSON trong `command: >` và thêm test `shlex.split` xác nhận mỗi JSON là 1 argv token. |
| `COND-09` | `advisory` | `[ADOPT_ADAPTED]` | `.env.example:81` (`0.75`) vs `docker-compose.yml:553,569` (`0.55`) & host `.env` thực tế đã kiểm chứng `0.55`; ghi bước pre-check `.env` trước recreate. Các trích dẫn `vLLM 0.26.0` và `RepoDigest` `sha256:ffb2d59b...` đã kiểm chứng trực tiếp từ container sống `qwen36b`. |

### Pass 2 (`signoff_diff`, `grok-4.7-build`, `f5b97f39-d220-4293-9df1-a68d6106b01f`)
- **Verdict Pass 2:** `REVISE_PLAN` (`Risk: 3`, `2` blocking + `1` advisory, `$0.2143`, `144.22s`, `degraded_reasoning: false`; `COND-01..06`, `COND-08..09` đã được chấp thuận).
- **Triage `COND-10..12`:**

| ID | Mức | Disposition | Bằng chứng `file:line` & Điều chỉnh |
| :--- | :--- | :--- | :--- |
| `COND-10` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_evaluators.py` — guard `total == 0` trả về `dup_ratio = 0.0` (`passed=True`, `score=1.0`), cấm chia cho `0`. |
| `COND-11` | `blocking` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_history.py:469` — xóa câu cũ `INFRA-VLLM-DIRECT` trong bản kế hoạch gốc; truyền `spec_decode_delta=payload.get("spec_decode_delta")` vào `extract_metrics()`, chỉ ghi `mtp_acceptance_rate` khi `draft_tokens_delta > 0`. |
| `COND-12` | `advisory` | `[ADOPT_AS_IS]` | `.md/scripts/qwen_eval_history.py:205` — chỉ ghi `stream_instruct_tok_tps` / `stream_coder_tok_tps` khi `completion_tokens > 0` và `tok_tps > 0`. |

### Pass 3 (`signoff_diff`, `grok-4.7-build`, `a50b61c8-820b-436c-b264-6b87d15e7cfd`)
- **Verdict Pass 3:** **`APPROVE_PLAN`** (`Risk: 3`, **`0` blocking**, **`0` advisory**, `$0.2779`, `48.17s`, `degraded_reasoning: false`; tổng 3 pass: `$1.0748`).
- **Tất cả điều kiện đã đóng sạch (`COND-01..12`):** guard `total == 0`, snapshot Prometheus đầu–cuối truyền qua `build_history_record(..., spec_decode_delta=...)`, `bypass_cache=False` cho `STABILITY-SSE-PREFIX-CACHE`, tách `stream_*_tok_tps` (omitted khi `completion_tokens <= 0` hoặc `tok_tps <= 0`), slice `vllm-36b` gồm dòng `image:` `@sha256:` + `shlex.split` 1 argv token, và rollback giữ nguyên digest đã pin.
- **Lưu ý hậu kiểm (Residual):** Đợt `APPROVE_PLAN` chỉ duyệt kế hoạch; sau khi triển khai vẫn bắt buộc chạy `Post-Impl code_review` (phiên gốc mới `resume_session_id: "new"`) + `door-triage --require-post-impl-review --enforce-tradeoff-card` + CI `6/6` PASS trước khi merge và recreate `vllm-36b`.

---

## 6. Kết Quả Triển Khai, A/B `k=2` vs `k=3` & Outside Check (`[đo thực tế]`)

### 6.1. Phát Hành, Post-Impl Review & Rollout
- **`dgx-spark-toolkit` PR [#439](https://github.com/vvChu/dgx-spark-toolkit/pull/439)** — squash-merged **`0d8908a`** (`7` files, `+385 / -16`, `0` file mới, `0` LOC Hub):
  - Pin `${VLLM_IMAGE:-vllm/vllm-openai@sha256:ffb2d59b1c059a5bd8d781320c9f5189de8293693b7d95da54befddaa54abf52}`, bật `--speculative-config '{"method": "mtp", "num_speculative_tokens": ${LOCAL_PRIMARY_MTP_TOKENS:-2}}'` và `--compilation-config '{"max_cudagraph_capture_size": 128}'`.
  - Hoàn thiện 3 eval gates (`STABILITY-LONGCTX-ANTI-LOOP`, `STABILITY-SSE-PREFIX-CACHE >= 2,400` tok `bypass_cache=False`, `mtp_acceptance_rate` snapshot đầu–cuối), sửa stale `131072` & SSE `include_usage` đọc `usage` trước `if not choices:`, giữ `stream_*_tps` và tách `stream_*_tok_tps`.
- **Kiểm định cục bộ & CI:** `verify-patch` `3/3 PASS` (`pytest` `82 passed, 1 skipped`, `gateway-parity.test.mjs` `3/3 pass`, `flake8` `0`), `check_spoke_cleanliness.py` & `check_hub_import_depth.py` `0` vi phạm, GitHub Actions CI **`6/6` PASS**.
- **Post-Impl Peer Review (`ONE_WAY_DOOR`, `PRIVATE`, phiên gốc mới):**
  - `code_review`: `grok-4.7-build` (`e384f43b-ee2f-447a-93d2-cb4984201972`, `Risk: 3`, `1` blocking `spec-decode-alias-sum` → vá tại `d395fd2` gom theo raw metric name, ưu tiên `*_total`, cộng đa `engine`; `1` advisory `prefix-cache-threshold-not-enforced` → thêm `prompt_r2 >= 2400`; `2` advisory rebut theo contract `APPROVE_PLAN`).
  - `signoff_diff` (`--fork-session`): `grok-4.7-build` (`26a83285-7096-4dc6-b025-1f7ba0b9ec3a`) → **`FINAL_ACCEPT`** (`Risk: 2`, `0` blocking).
  - `door-triage --require-post-impl-review --enforce-tradeoff-card`: `tradeoff_card_valid == true`, `post_impl_review_evidence.valid == true` (`same_family: false`, `local_only_review: false`).
- **Startup thực tế `qwen36b` (`k=2`):** `Qwen3_5MoeMTP`, `Mamba align`, `embed_tokens`/`lm_head` shared pointer (`35.5 GiB` vs `34.69 GiB`, `+0.81 GiB`), KV-cache **`24.98 GiB` (`1,077,703` tok, `8.22×` concurrency ở `131,072`)**, CUDA graph pool **`0.30 GiB`** (giảm từ `0.37 GiB`), RAM trống `32 GiB`, `nvidia-smi` recovery **`None`**, `ai-gateway` `0` restart.

### 6.2. Bảng Đối Chứng A/B `MTP k=2` vs `MTP k=3` (Đường Cong Context + Eval 32 Checks)

| Chỉ số | Baseline `pr-408` (no-MTP) | **`MTP k=2` (Đã chọn)** | `MTP k=3` | Nhận xét |
| :--- | ---: | ---: | ---: | :--- |
| **Pass rate (`standard`)** | `30/30` | **`32/32` (`100.0%`)** | `31/32` (`CODE-PYTHON-FAST` fail) | **`k=2` thắng** |
| **KV-cache / CUDA graph** | `26.63 GiB` / `0.37 GiB` | **`24.98 GiB` (`8.22×`) / `0.30 GiB`** | `24.88 GiB` (`8.01×`) / `0.41 GiB` | **`k=2` thắng** |
| **`mtp_acceptance_rate` / `mean_len`** | — | **`79.92%` / `2.598`** | `70.51%` / `3.115` | **`k=2` (+9.4 pp)** |
| **Non-Stream Median TPS** | `42.23 tok/s` | **`59.62 tok/s` (`+41.2%`)** | `60.45 tok/s` | Ngang nhau (`+1.4%`) |
| **`stream_coder_tok_tps`** | `37.65 tok/s` | **`62.13 tok/s` (`+65.0%`)** *(chunk `23.42`)* | `61.15 tok/s` *(chunk `19.14`)* | **`k=2` thắng** |
| **`stream_instruct_tok_tps`** | `35.47 tok/s` | **`49.65 tok/s` (`+40.0%`)** | `43.64 tok/s` | **`k=2` (+13.8%)** |
| **`load_c1_lat_p95` / `load_c8_lat_p95`** | `4.279s` / `10.704s` | **`4.038s` / `7.930s` (`-25.9%`)** | `4.707s` / `8.911s` | **`k=2` thắng** |
| **`longctx_speedup`** | `1.765×` | **`7.99×`** | `7.14×` | **`k=2` thắng** |
| **Sweep `836` tok (`~1K`)** | `~38 tok/s` | **`60.21 tok/s`** (`43.1 ms/draft`) | `55.44 tok/s` (`54.4 ms/draft`) | **`k=2` (+8.6%)** |
| **Sweep `10.5K` / `28.3K` / `48.5K`** | `~38–42 tok/s` | `52.41` / `45.97` / `36.93 tok/s` | **`54.94`** / `46.17` / **`37.79 tok/s`** | Gần như ngang nhau (`+0.4%–4.8%`) |
| **`STABILITY-SSE-PREFIX-CACHE`** | — | **`r2_cached=2144` (`62.56 tok/s`)** | `r2_cached=2144` (`65.92 tok/s`) | Cả hai PASS |
| **`STABILITY-LONGCTX-ANTI-LOOP`** | — | **`dup=0.0000` (`7/7`)** | `dup=0.0000` (`8/8`) | Cả hai PASS |

### 6.3. Kết Quả Outside Check & Phát Hiện Vật Lý Quan Trọng Về Context Dài (`84K`)
- **Ca B (`463640d0`, `12,997` tok, `--no-tools`, `MTP k=2`):** **`138.3s`** (giảm `-10.2s` so với `148.53s` dù sinh nhiều hơn `74` tok, `6,386` out tok, decode thực **`47.6–50.4 tok/s`**), **`0.0%` lặp (`15/15`)**, **`0` hallucination**, **khôi phục `blocking: true` (`COND-01`)** (`mean_len=2.492`, `p0=83.5%`, `p1=65.7%`). *(So với `k=3` `d456b08d`: `171.35s`, `8,167` tok = `47.7 tok/s`, `blk=0`.)*
- **Ca A (`fec94539`, `MTP k=2`):** **`0.0%` lặp (`5/5`, T2 `50/50`)**, **`0` `auto_compact`**, `mean_len=2.501` (`p0=83.0%`, `p1=67.1%`, `accept=75.0%`), **`2` blocking** khớp dòng code thực tế; nhưng tổng thời gian dừng ở **`272.55s`** vì phiên này nạp tới **`~84K` KV-cache (`KV = 7.8%`, `input = 255,444`, cache `53.3%`)**.
- **Phát hiện vật lý tuyến tính (`+0.50 ms / 1K` tok):** `ms/draft` tăng tuyến tính từ `43.1 ms` (`835` tok) → `48.4 ms` (`10.5K`) → `57.7 ms` (`28.3K`) → `66.7 ms` (`48.5K`) → **`~75 ms` (`84K`, chỉ `~31.5 tok/s`)** do `10` lớp target `full_attention` + `2` lượt draft `mtp.layers.0` quét KV-cache dưới `FLASH_ATTN` FA2. **Kết luận trung thực:**
  - `MTP k=2` là **cú hích lớn ở vùng `1K–28K` (`+15%..+65%`, đỉnh `62.1–64.9 tok/s`, `C8 -25.9%`)** và **đã chốt giữ mặc định `k=2` + pin làm baseline `gateway:standard` mới (`32/32`, `mtp_acc=0.7992`)**.
  - Mục tiêu `Ca B < 110s` (hiện `138.3s`) và `Ca A @ 84K < 150s` (hiện `272.55s`) **chưa đạt bằng MTP thuần** do hai yếu tố khác nhau: Ca B (`4,439` reason + `1,947` content = `6,386` tok @ `48 tok/s` ≈ `133s` sàn decode); Ca A bị nghẽn băng thông quét KV-cache `full_attention` ở `84K` dưới `FLASH_ATTN` FA2.
  - **Hướng tối ưu tiếp theo (nếu cần ép sâu hơn `84K < 150s`):** thử nghiệm riêng `VLLM_ATTENTION_BACKEND=FLASHINFER` (sửa lỗi thiếu tiền tố `VLLM_` trong `docker-compose.yml:552`) hoặc `--kv-cache-dtype fp8` để cắt một nửa băng thông quét KV-cache trên `10+1` lớp `full_attention`.
