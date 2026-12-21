# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Giải Nghẽn Decode Context Dài (`48K–84K`) trên `qwen36b` bằng `FLASHINFER + fp8` KV-Cache & Khóa Hồi Quy `48K` TPS

> **Ngày chốt:** 2026-12-21  
> **Trạng thái:** `[COMPLETED — dgx-spark-toolkit PR #440 @ 1415e77 (6/6 CI PASS, 83 passed, 3/3 bridge parity, Post-Impl FINAL_ACCEPT), FLASHINFER + fp8 Live & 33/33 Baseline Pinned]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`dgx-spark-toolkit` `PRIVATE`, `6` tệp sửa tại chỗ, `0` tệp mới, `0` LOC Hub: `docker-compose.yml`, `.env.example`, `.md/scripts/qwen_eval_suite.py`, `.md/scripts/qwen_eval_history.py`, `tests/test_gateway_fallback_tiering.py`, `tests/test_qwen_eval_suite.py`; bắt buộc Pre-Impl `audit_plan` + Post-Impl `code_review` + `Tradeoff Card`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`  
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Dữ Kiện Thực Đo & Phản Biện Kép (Double-Pass Adversarial Review)

### 1.1. Vòng 1 — Code-First Research (`[đo thực tế]`, `[kiểm tra mã nguồn vLLM 0.26.0]`)

1. **Nguyên nhân gốc độ dốc `+0.476 ms / 1K tok` dưới `FLASH_ATTN` FA2:**
   - `Qwen3.6` (`sm_121`, GB10 `48 SMs`, LPDDR5x `273 GB/s` peak / `~220 GB/s` thực): `16` Q-heads / `2` KV-heads (`GQA 8:1`), `head_dim=256`, `10` lớp `full_attention` target + `1` lớp `mtp.layers.0` (`2` lượt draft với `MTP k=2`). Tổng KV BF16 quét mỗi bước draft = `25.17 MB / 1K tok` (sàn băng thông lý thuyết `~0.114 ms / 1K tok`).
   - Trên `sm_121`, `get_flash_attn_version() == 2` (`FA3=False`, `FA4=False`). `flash_attn_interface.py:309-310` cấm `num_splits > 1`, `flash_attn.py:326-335` chỉ bật packed-GQA khi `max_query_len == 1` (dưới `MTP k=2`, `max_query_len = 3`), và `flash_attn.py:178-188` cấm `--kv-cache-dtype fp8`.
2. **Đính chính biến môi trường chết (`RULE 8`):**
   - `VLLM_ATTENTION_BACKEND` **không tồn tại** trong `vllm/envs.py`, còn `ATTENTION_BACKEND=flashinfer` tại `docker-compose.yml:552` là biến chết bị bỏ qua. Cơ chế hợp lệ duy nhất là cờ CLI `--attention-backend <ENUM>` (`engine/arg_utils.py:930`) và `--kv-cache-dtype <DTYPE>`.
3. **So sánh 3 ứng viên hợp lệ trong `vLLM 0.26.0` + `FlashInfer 0.6.14`:**
   - **`FLASHINFER` (`auto` / `fp8`):** `prepare_kernel_block_sizes()` (`v1/worker/utils.py:351-392`) tự virtual-split khối Mamba `align` (`1,072` / `2,128`) thành `page_size=16`, đi qua `BatchPrefillWithPagedKVCacheWrapper` (`backend="fa2"`, `disable_split_kv=False`, packed-GQA `8:1`). Cả 4 kernel `head_dim=256` (`bf16/bf16`, `bf16/e4m3`, prefill + decode) đều `PREBUILT=True` trong `flashinfer_jit_cache`. Hỗ trợ `--kv-cache-dtype fp8` (`Q=bfloat16`, `KV=fp8_e4m3` trên `sm_121`). `MMEncoderAttention` (ViT) chọn độc lập qua `CudaPlatform.get_vit_attn_backend()`, giữ nguyên `FLASH_ATTN`.
   - **`TRITON_ATTN` (`fp8_per_token_head`):** Giữ `AttentionCGSupport.ALWAYS` (`FULL_AND_PIECEWISE`) và hỗ trợ lượng tử hóa động per-(token, head) (`block_size=2,096`).
   - Đã loại `HPC_ATTN` (không hỗ trợ `head_dim=256`), `FLEX_ATTENTION` (không hỗ trợ `fp8` KV), `TURBOQUANT` (nén lossy 3–4 bit, `supports_spec_as_decode=False`).

### 1.2. Vòng 2 — Self-Adversarial Review (4 Điểm Mù Đã Kiểm Chứng)

1. **`TRITON_ATTN` tắt 3D Split-KV dưới `MTP k=2` (`triton_unified_attention.py:1041-1050`):** Điều kiện `use_3d` cấm `max_seqlen_q > 1`; ở `MTP k=2` (`max_seqlen_q=3`, `batch=1`) chỉ launch grid 2D `(2, 2)` = **`4/48 SMs`**.
2. **`FLASHINFER` hạ `FULL_AND_PIECEWISE → PIECEWISE` (`flashinfer.py:934`, `compilation.py:1443`):** Do `supports_trtllm_attention(is_prefill=False) == False` trên `sm_121`, vLLM tách 30 lớp GDN + 10 attention ra chạy eager kèm `plan()` mỗi bước → chịu thuế `~4–5 ms/draft` ở prompt ngắn (`~1K`), bù lại thắng lớn ở `29K–84K`.
3. **`fp8` KV thiếu calibration scale (`kv_cache.py:151`):** `/models/model/model.safetensors.index.json` có `0` tensor `k_scale`/`v_scale` → dùng tĩnh `k/v_scale = 1.0` (chỉ có `22` tensor `q_norm`/`k_norm`, `V` không có norm). Bắt buộc xác minh chất lượng qua `32` eval checks + `TOOL-SELECT-LEGAL` `3/3` + Ca A/Ca B.
4. **Nhân đôi `block_size` dưới Mamba `align` (`platforms/interface.py:870-935`):** BF16 = `1,072` tok → `fp8` = **`2,128` tok** → `fp8_per_token_head` = `2,096` tok. Ngưỡng `STABILITY-SSE-PREFIX-CACHE` cũ (`ntok=3000`, `3,348` tok `< 2 × 2,128 = 4,256`) phải nâng lên `ntok=4500` (`4,980` tok, `>= 4,300`).

---

## 2. Quyết Định `/ccba-grilling` (`Q1`–`Q2`)

| Câu hỏi | Quyết định | Ràng buộc |
| :--- | :--- | :--- |
| **Q1 — Chiến lược A/B & Cổng thắng** | **Phương án A:** Đo đối chứng 3 ứng viên (`FLASHINFER + auto`, `FLASHINFER + fp8`, `TRITON_ATTN + fp8_per_token_head`) với baseline `FLASH_ATTN + auto`. | Giữ pinned `@sha256:ffb2d59b...`, `MTP k=2`, `max_cudagraph_capture_size=128`, `GPU_UTIL=0.55`, `max_model_len=131072`, `C2 + bud=4608`. |
| **Q2 — Thứ tự thực thi** | **Phương án A (Benchmark-First):** Đo Pha 1 ngoài git (`.md/scratch/compose.ab_override.yml`), chỉ mở **1 PR atomic (`ONE_WAY_DOOR`)** ở Pha 2 khi có ứng viên vượt cổng. | Rollback tức thì bằng 2 env `LOCAL_PRIMARY_ATTN_BACKEND=FLASH_ATTN`, `LOCAL_PRIMARY_KV_CACHE_DTYPE=auto` (giữ nguyên digest đã pin). |

---

## 3. Kết Quả Thực Đo Pha 1 (`[đo thực tế]`)

### 3.1. Ma Trận A/B 5 Mốc Context (`bench_longctx_ab.py`, `qwen36b`, `MTP k=2`, `GPU_UTIL=0.55`)

| Chỉ số | `flash_attn_auto` (Baseline) | `flashinfer_auto` | **`flashinfer_fp8` (Thắng)** | `triton_fp8_pth` |
| :--- | ---: | ---: | ---: | ---: |
| **`block_size`** | `1,072` | `1,072` | **`2,128`** | `2,096` |
| **CUDA graph mode / pool** | `FULL_AND_PIECEWISE` / `0.37 GiB` | `PIECEWISE` / `0.49 GiB` | **`PIECEWISE` / `0.44 GiB`** | `FULL_AND_PIECEWISE` / `0.74 GiB` |
| **KV-cache (128K conc.)** | `1,170,909` (`8.93×`) | `1,169,938` (`8.93×`) | **`1,939,511` (`14.80×`, `+65.7%`)** | `1,967,827` (`15.01×`) |
| **`~1K` (`~1,030` tok) `tok/s` (`ms/d`)** | `58.68` (`41.30`) | `52.97` (`46.42`, `-9.7%`) | **`54.09` (`45.84`, `-7.8%`)** | `56.84` (`41.23`, `-3.1%`) |
| **`~10.9K` tok** | `54.79` (`45.26`) | `48.89` (`46.84`, `-10.8%`) | **`51.64` (`46.47`, `-5.7%`)** | `41.71` (`55.32`, `-23.9%`) |
| **`~29.6K` tok** | `44.99` (`54.73`) | `49.35` (`50.03`, `+9.7%`) | **`50.75` (`47.29`, `+12.8%`)** | `29.50` (`82.00`, `-34.4%`) |
| **`~50.8K` tok** | `36.75` (`64.79`) | `44.58` (`53.71`, `+21.3%`) | **`49.19` (`49.18`, `+33.9%`)** | `21.14` (`110.89`, `-42.5%`) |
| **`~84.4K` tok** | `30.38` (`80.94`) | `40.85` (`58.49`, `+34.5%`) | **`46.82` (`50.06`, `+54.1%`)** | `14.65` (`157.51`, `-51.8%`) |
| **Độ dốc `ms/draft` (`1K→84K`)** | `+0.476 ms/1K` | `+0.145 ms/1K` | **`+0.051 ms/1K` (`9.3×` phẳng hơn)** | `+1.395 ms/1K` (`4/48 SMs`) |
| **Prefill TTFT @ `84.4K`** | `25.51s` | `26.49s` | **`29.10s`** (`+14.1%`) | `77.21s` (`3.0×` chậm hơn) |
| **`vision_longctx` (std)** | `2/2` (`7.99×`) | `2/2` (`8.01×`) | **`2/2` (`5.68×`, `14,896 = 7×2,128`)** | `2/2` (`4.19×`, `14,672`) |
| **`stability` (quick)** | — | `8/8` (`dup=0%`) | `7/8` (`dup=0%`, `r2=0` @ `3,348`) | `7/8` (`dup=0%`, `r2=0` @ `3,348`) |
| **`Xid 154` / `RestartCount`** | `None` / `0` | `None` / `0` | **`None` / `0`** | `None` / `0` |

### 3.2. Kiểm Định Trọn Bộ & Outside Check trên `FLASHINFER + fp8`

- **Full `gateway:standard` (`ab-winner-flashinfer-fp8-full`):** `30/32` PASS (`Mean: 0.945`, `mtp_acceptance_rate=0.8007`, `mean_len=2.601`, `load_c8_sys_tps=94.99`, `load_c8_lat_p95=8.283s`, `load_c4_ttft_p50=2.338s`, `non_stream_median_tps=53.06`, `stream_instruct_tok_tps=40.81`, `stream_coder_tok_tps=54.45`, `VISION` PASS, `LONGCTX-NEEDLE` `6.04×`, `ANTI-LOOP dup=0.0%`). Hai mục fail đã xác minh nguyên nhân:
  1. `STABILITY-SSE-PREFIX-CACHE`: `ntok=3000` (`3,348` tok) `< 2 × 2,128 = 4,256`. Probe end-to-end `:8090` với `ntok=4500` (`4,980` tok) trả **`R2 cached=2128`**, `rc_len=2235`, `content_len=51`, `tok_tps=56.35` → **PASS**.
  2. `TOOL-SELECT-LEGAL`: chạy lặp `3` lượt fresh không cache Redis qua `:8090` → **`3/3` PASS** (`10.77s`, `8.80s`, `15.27s`, đều gọi `search_legal_docs` với đủ args) → lỗi 1 lần là nhiễu sampling `T=0.4`.
- **Outside Check Ca B (`80c75f05-acd4-4bfe-8cbf-0aa506521b20`, `--no-tools`):** **`106s` (`< 110s`!)** (giảm `-42.5s` vs baseline `148.53s` và `-32.3s` vs FA2 MTP `138.3s`); `APPROVE_WITH_CONDITIONS` (`Risk: 2`, `3` blocking + `1` advisory), `13,221` in / `5,135` out / `4,390` reasoning, `dup_ratio=0.0000` (`31/31`), `0` `auto_compact`.
- **Outside Check Ca A — Lần 1 (`4bd5bcfe-3fc8-43da-8433-d28576330d32`, `--max-turns 4`):** `178s` (`T1 58s`, `T2 110s`), `cached=59,584 / 124,197` (`48.0%`), `0` compact, `dup=0.0%` (`5/5`), nhưng `INVALID_VERDICT` do thiếu dòng đóng `---` cuối YAML frontmatter.
- **Outside Check Ca A — Lần 2 xác nhận (`9897d0ff-c4b4-4eae-9c84-5ebbd3453d1a`, `--max-turns 4`):** **`149s` (`2m29s`, `< 150s`!)** (`T1` 4 lượt tool **`41s`**, `T2` synthesis **`98s`**; giảm `-41.8s` vs baseline `190.8s` và `-123.5s` / `-45.3%` vs FA2 MTP `272.55s`); **`cachedReadTokens=68,096 / 106,835` (`63.7%`, T1 `71.3%`)**, `0` compact, **`dup_ratio=0.0000` trên cả 5/5 block reasoning** (`46/46` ở T2), **valid verdict `REVISE_PLAN | Risk: 2 | Blocking: 0 | Advisory: 4`** dẫn chứng đúng dòng mã nguồn (`_peer_profiles.py:63-90`, `_peer_telemetry.py:28,69,90,210`, `telemetry.py:32,42`, `_peer_refusal_guard.py:550,670`).

---

## 4. Đặc Tả PR Atomic Pha 2 (`dgx-spark-toolkit`, `6` Tệp Sửa, `0` Tệp Mới, `0` LOC Hub)

1. `docker-compose.yml` (`#L550-L583`): xóa biến chết `- ATTENTION_BACKEND=flashinfer`; thêm `--attention-backend ${LOCAL_PRIMARY_ATTN_BACKEND:-FLASHINFER}` và `--kv-cache-dtype ${LOCAL_PRIMARY_KV_CACHE_DTYPE:-fp8}` ngay sau `--compilation-config`.
2. `.env.example` (`#L77-L86`): thêm `LOCAL_PRIMARY_ATTN_BACKEND=FLASHINFER`, `LOCAL_PRIMARY_KV_CACHE_DTYPE=fp8` kèm ghi chú rollback bắt buộc **đặt rõ cả 2 biến** (`FLASH_ATTN` / `auto`; xóa dòng sẽ rơi về default `FLASHINFER` / `fp8` trong compose, giữ nguyên digest).
3. `.md/scripts/qwen_eval_suite.py`:
   - `_run_sse_prefix_cache_check()` (`#L1081-L1123`): nâng `3000 → 4500` tok và ngưỡng `prompt_r2 >= 2400 → >= 4300`.
   - Thêm `_run_longctx_decode_tps_check()` + nối vào `run_vision_and_longctx_checks()` (`quick=6000/min 4500`, `standard=45000/min 40000`, `stress=52000/min 48000` để `utf8_bytes // 3 < 102,000` dưới guardrail `LOCAL_DIRECT_MAX_INPUT_TOKENS`; gọi nguyên chữ ký `_stream_once(..., "rag-core", prompt, max_tokens=256, bypass_cache=True)`).
4. `.md/scripts/qwen_eval_history.py`:
   - Thêm `MetricSpec("longctx_48k_tok_tps", "Long-Ctx 48K Decode TPS", "tok/s", "higher_better", 0.15, 0.0, True)`.
   - `extract_metrics(..., *, spec_decode_delta=None, profile="standard")` (`build_history_record` truyền `profile`): tách nhánh `LONGCTX-DECODE-TPS` (chỉ ghi khi `profile == "standard"`, `item.get("passed") is True`, `error is None`, `40000 <= prompt_tokens <= 60000`, `completion_tokens >= 64`, `tok_tps > 0`; luôn `continue` để không làm nhiễu `non_stream_median_tps`).
5. `tests/test_gateway_fallback_tiering.py` (`#L2293-L2328`): assert không còn `ATTENTION_BACKEND=flashinfer`, và `argv` chứa `--attention-backend FLASHINFER` cùng `--kv-cache-dtype fp8`.
6. `tests/test_qwen_eval_suite.py`: cập nhật mock SSE prefix cache lên `4980`/`2128` (+ check fail khi `prompt_tokens=3348 < 4300`); thêm `test_longctx_decode_tps_check_and_history_gate()`.

### Kế Hoạch Rollback An Toàn
Đặt rõ cả 2 biến `LOCAL_PRIMARY_ATTN_BACKEND=FLASH_ATTN` và `LOCAL_PRIMARY_KV_CACHE_DTYPE=auto` (không chỉ xóa dòng, giữ nguyên image digest `@sha256:ffb2d59b...`), rồi `docker compose up -d --wait --force-recreate vllm-36b`.

---

## 5. Đối Soát Pre-Impl Peer Plan Audit (`grok-4.7`)

### Pass 1 (`9a677a3b-5b4e-4b2d-b35e-bfa1de119f3e`, `REVISE_PLAN`, `Risk: 3`, `2` blk + `2` adv, `\$0.5783`)
| ID | Mức | Disposition | Bằng chứng & Điều chỉnh |
| :--- | :--- | :--- | :--- |
| `COND-STRESS-INPUT-CAP` | `blocking` | `[ADOPT_AS_IS]` | Đo thực tế `build_needle_haystack_prompt(64000)` = `358,330` UTF-8 bytes (`bytes//3 = 119,443 > 102,000`). Giảm `stress` xuống `52000` (`min_prompt=48000`, `~97K` `bytes//3`, dư `~5K` margin). |
| `COND-PIN-SECOND-FAIL` | `blocking` | `[ADOPT_AS_IS]` | Mục fail thứ 2 trong `30/32` là `TOOL-SELECT-LEGAL` (`local-coder`), đã chạy lặp `3/3` fresh uncached PASS (`10.77s`, `8.80s`, `15.27s`); giữ nguyên gate `pin_baseline` fail-closed `33/33` (không dùng `allow_failed`). |
| `COND-ROLLBACK-DEFAULTS` | `advisory` | `[ADOPT_AS_IS]` | Ghi chú `.env.example` nêu rõ phải đặt tường minh cả 2 biến `FLASH_ATTN` và `auto` (xóa dòng sẽ rơi về default `FLASHINFER` / `fp8`). |
| `COND-EXTRACT-PROFILE` | `advisory` | `[ADOPT_AS_IS]` | Truyền `profile` vào `extract_metrics()`, chỉ ghi `longctx_48k_tok_tps` khi `profile == "standard"`, `passed is True`, `error is None`, `40000 <= prompt_tokens <= 60000`, `completion_tokens >= 64`, `tok_tps > 0`. |

### Pass 2 (`signoff_diff`, `5e87c9c0-d94a-4284-a130-5fed21614883`, `\$0.2989`, `96.33s`)
- **Verdict:** **`APPROVE_PLAN`** (`Risk: 2`, **`0` blocking**, **`0` advisory**). Đóng sạch toàn bộ 4/4 điều kiện từ Pass 1.

---

## 6. Kết Quả Triển Khai, Post-Impl Review & Pin Baseline `33/33`

- **`dgx-spark-toolkit` PR [#440](https://github.com/vvChu/dgx-spark-toolkit/pull/440)** — squash-merged **`1415e77`** (`6` files, `+204 / -13`, `0` tệp mới, `0` LOC Hub).
- **Kiểm định cục bộ & CI:** `pytest` **`83 passed, 1 skipped`**, `node parity` **`3/3`**, `flake8` eval/test **`0`**, `verify-patch` **`3/3 PASS`**, `check_spoke_cleanliness` & `check_hub_import_depth` **`0`**, GitHub Actions CI **`6/6` PASS**.
- **Post-Impl Peer Review (`grok-4.7`, phiên gốc mới):**
  - `code_review` (`d1e45f93-485f-40bb-8df8-77960e35d14d`, `\$0.5232`, `APPROVE_WITH_CONDITIONS`, `Risk: 4`, `1` blk + `1` adv): bác bỏ `[REBUT_WITH_EVIDENCE]` `COND-HIST-48K-BAND` bằng đo thực tế `/tokenize` trên `:8004` (`budget=45000 → 50,472 tok`, `bytes/tok = 4.988`, `chars/tok = 3.741`, nằm gọn trong `[40000, 60000]`); tiếp thu `[ADOPT_AS_IS]` `COND-STRESS-UTF8-ASSERT` tại `341922f`.
  - `signoff_diff` (`59a4658c-7734-4390-b8ca-09d14b0326d3`, `\$0.1703`, `71.3s`) → **`FINAL_ACCEPT`** (`Risk: 2`, **`0` blocking**, **`0` advisory**).
  - `door-triage --wave-mode pre-live --since-ref origin/master --require-post-impl-review --enforce-tradeoff-card`: `tradeoff_card_valid == true`, `post_impl_review_evidence.valid == true` (`same_family: false`, `local_only_review: false`).
- **Rollout live từ `master @ 1415e77` (đã gỡ override tạm):** `0 healthy`, `nvidia-smi: None`, `Using FLASHINFER attention backend`, `kv_cache_dtype=torch.float8_e4m3fn`, `block_size=2128`, **`GPU KV cache size: 2,072,354 tok` / `15.81×` concurrency ở `131,072`** (`+77.0%` so với `8.93×`), CUDA graph pool `0.45 GiB`.
- **Pinned baseline `gateway:standard` (`tag=flashinfer-fp8-v1`, lượt 1 `32/33` flake `CODE-PYTHON-FAST` → lượt 2 `33/33` PASS `1.000`, `Trend: OK`, `354.87s`):**
  - `longctx_48k_tok_tps`: **`45.27 tok/s`** (`prompt=50,495 tok`, `comp=256`, `TTFT=14.972s`)
  - `STABILITY-SSE-PREFIX-CACHE`: **`r2_cached=2,128`**, `r2_rc=1,421c`, `r2_tok_tps=55.45`
  - `longctx_speedup`: `5.642×` (`14,896 = 7 × 2,128` tok); `ANTI-LOOP`: `dup_ratio=0.0000` (`8/8`); `TOOL-SELECT-LEGAL`: PASS (`12.24s`)
  - `mtp_acceptance_rate`: **`0.7921`** (`mean_len=2.584`); `non_stream_median_tps`: `52.45`
  - `load_c4_sys_tps`: **`51.57 tok/s`** (`+46.4%` vs `35.22`), `load_c4_ttft_p50`: **`0.35s`** (`-90.3%` vs `3.616s`), `load_c4_lat_p95`: **`7.462s`** (`-31.2%` vs `10.851s`)
  - `load_c8_sys_tps`: `94.3 tok/s`, `load_c8_lat_p95`: `8.235s`; `stream_instruct_tok_tps`: `43.34`, `stream_coder_tok_tps`: `55.19`
