---
name: ccba-vllm-manager
description: Quản trị mô hình vLLM trên DGX Spark Blackwell GB10, tối ưu hóa AOT Inductor cache, MTP, FlashInfer FP8 KV-cache và phân tách reasoning/tool parsers.
applies_to:
- Phần mềm
- Tác vụ Admin
bundle: _software
scope: universal
posture: seam-exempt
tier: kernel
command: /ccba-vllm-manager
metadata:
  version: "1.2.0"
  author: "CCBA Hub"
gpi:
  s: 3.0
  k: 2.0
  a: 3.0
  p: 1.0
triggers:
- vllm
- qwen
- reasoning parser
- inductor cache
- dgx spark
- local llm
---

# vLLM Manager

Kỹ năng vận hành **vLLM 0.26.0** trên máy trạm NVIDIA DGX Spark (128GB LPDDR5x unified memory, Grace Blackwell GB10 `sm_121`).

| Model vật lý | Functional Alias | Port | Container | VRAM / Pool | Đặc tính kỹ thuật |
|---|---|---|---|---|---|
| Qwen3.6-35B-A3B-FP8 | `rag-core` / `local-coder` | `8004` (`qwen-local-primary`) | `qwen36b` | `0.55` pool GB10 (`limits: 78G`) | MoE + MTP `k=2` + `FLASHINFER + fp8` KV (`block_size=2128`, `15.81×` @ `128K`) + Dual Parser (`qwen3`/`qwen3_coder`) + `131,072` ctx |
| Qwen3.6-35B (Instruct) | `local-instruct` | `8090` (Gateway) | Via `qwen36b` | — | `enable_thinking: false`, `max_tokens: 4096` |
| Qwen3.5-9B-AWQ-4bit | `rag-light` | `8000` (Internal) | `qwen3-9b` (`vllm-light`) | ~10GB | On-demand fallback (`http://vllm-4b:8000/v1`), mặc định TẮT chống OOM |

> [!TIP]
> **Quy tắc Routing (`RULE-1.13`):** LUÔN dùng functional aliases (`local-instruct`, `rag-core`, `local-coder`), không nhúng tên model vật lý hay IP hạ tầng trực tiếp vào mã nguồn.

---

## 1. Hạ Tầng, Image Digest & AOT Inductor Cache

Dòng hybrid Mamba/SSM + MoE dùng `torch.compile` / Inductor graph (biên dịch lần đầu mất ~35–45s). BẮT BUỘC mount `${VLLM_CACHE_DIR:-~/.cache/vllm}`, dùng `ipc: host`, đặt trần `limits.memory: 78G`, và **pin image theo `@sha256:<digest>`** (cấm dùng `:latest`):

```yaml
# Trích đoạn docker-compose.yml dịch vụ vllm-36b
services:
  vllm-36b:
    image: ${VLLM_IMAGE:-vllm/vllm-openai@sha256:<digest>}  # Cấm tag :latest
    container_name: qwen36b
    ipc: host
    deploy:
      resources:
        limits:
          memory: 78G
        reservations:
          devices:
            - driver: nvidia
              device_ids: ['0']
              capabilities: [gpu]
    environment:
      - PORT=8000
      - GPU_MEMORY_UTIL=${LOCAL_PRIMARY_GPU_UTIL:-0.55}
      - MAX_MODEL_LEN=${LOCAL_PRIMARY_MAX_MODEL_LEN:-131072}
      - VLLM_USE_FLASHINFER_MOE_FP4=0   # Chống Xid 154 trên GB10
      - VLLM_TEST_FORCE_FP8_MARLIN=1
    volumes:
      - ${LOCAL_PRIMARY_LLM_DIR}:/models/model
      - ${HF_CACHE_DIR:-~/.cache/huggingface}:/root/.cache/huggingface
      - ${VLLM_CACHE_DIR:-~/.cache/vllm}:/root/.cache/vllm
```

---

## 2. Cờ CLI `vLLM 0.26.0`, Rào Chắn Kỹ Thuật & Dual Parser

### Cấu hình khởi động chuẩn (`qwen36b`)
```bash
python3 -m vllm.entrypoints.openai.api_server \
  --model /models/model \
  --served-model-name ${LOCAL_PRIMARY_SERVED_NAME:-qwen-local-primary} \
  --host 0.0.0.0 \
  --port 8000 \
  --limit-mm-per-prompt '{"image": 1}' \
  --gpu-memory-utilization ${LOCAL_PRIMARY_GPU_UTIL:-0.55} \
  --max-model-len ${LOCAL_PRIMARY_MAX_MODEL_LEN:-131072} \
  --max-num-batched-tokens 16384 \
  --max-num-seqs 64 \
  --enable-prefix-caching \
  --enable-prompt-tokens-details \
  --enable-chunked-prefill \
  --speculative-config '{"method": "mtp", "num_speculative_tokens": ${LOCAL_PRIMARY_MTP_TOKENS:-2}}' \
  --compilation-config '{"max_cudagraph_capture_size": 128}' \
  --attention-backend ${LOCAL_PRIMARY_ATTN_BACKEND:-FLASHINFER} \
  --kv-cache-dtype ${LOCAL_PRIMARY_KV_CACHE_DTYPE:-fp8} \
  --enable-auto-tool-choice \
  --reasoning-parser qwen3 \
  --tool-call-parser qwen3_coder \
  --trust-remote-code
```

### 3 Rào chắn bắt buộc đã kiểm chứng trên `vLLM 0.26.0` + GB10 (`sm_121`)
1. **Biến env chết:** `ATTENTION_BACKEND` và `VLLM_ATTENTION_BACKEND` **không tồn tại** trong `vllm/envs.py` của `vLLM 0.26.0`. Bắt buộc truyền qua CLI `--attention-backend` và `--kv-cache-dtype`.
2. **Cấm `TRITON_ATTN` dưới MTP `k=2`:** Khi `max_seqlen_q > 1` (`k=2` ⇒ `query_len=3`), `triton_unified_attention.py` tắt 3D split-KV và tụt về `4/48 SMs` ở context dài. Dùng `FLASHINFER + fp8` (`page_size=16`, packed-GQA AOT, độ dốc `+0.051 ms/1K`).
3. **Ngưỡng Prefix Caching:** Trên hybrid Mamba/SSM, `FLASHINFER + fp8` tạo `block_size=2128` ⇒ prompt cần **`>= 4,256` tokens (`2` blocks)** mới kích hoạt hit `cached_tokens` (đọc qua `--enable-prompt-tokens-details`).

### Chống Double-Parser tại LiteLLM Gateway
- Khi vLLM đã bật `--tool-call-parser qwen3_coder`, **CẤM** cấu hình thêm `tool_call_parser: openai` trong `litellm_config.yaml` cho cùng endpoint để tránh bóc tách kép làm hỏng JSON schema tham số.

---

## 3. Functional Aliases & Chống Lặp / Thinking Starvation (`RULE-5.8`)

| Functional Alias | Mục đích | `chat_template_kwargs` | Tham số điều khiển (`litellm_config.yaml`) | Timeout |
|---|---|---|---|---|
| `rag-core` | Xương sống RAG, fast fallback | `enable_thinking: false` | Kế thừa `*local-vllm-nonthinking-base` | `900s` |
| `local-instruct` | Trích xuất JSON, tóm tắt nhanh | `enable_thinking: false` | `max_tokens: 4096`, `temperature: 0.7`, `top_p: 0.8`, `presence_penalty: 1.5`, `top_k: 20` | `900s` |
| `local-coder` | Coding, tool calling, peer review | `enable_thinking: true` | `temperature: 0.4`, `top_p: 0.90`, `presence_penalty: 0.8`, `repetition_penalty: 1.0`, `top_k: 20`, `thinking_token_budget: 4608`, `max_tokens: 16384` (cấu hình `C2 + bud=4608` dập lặp `<think>`) | `600s` |

- **Thinking Token Starvation Defense (`RULE-5.8`):** Tác vụ JSON/HyDE (`max_tokens <= 512`) BẮT BUỘC dùng `local-instruct` / `rag-core` hoặc gửi `"chat_template_kwargs": {"enable_thinking": false}` — không trông cậy vào system prompt.

---

## 4. Kiểm Tra Sức Khỏe & Prometheus Metrics Sống (`vLLM 0.26.0`)

Luôn đặt `NO_PROXY=127.0.0.1,localhost` trước mọi lệnh `curl` cục bộ (`RULE-5.12`) để tránh proxy trả `400`/`403`:

```bash
# 1. Trạng thái container & GPU recovery action (kỳ vọng: None)
docker ps -a --filter "name=qwen" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
nvidia-smi --query-gpu=gpu_recovery_action --format=csv,noheader

# 2. Readiness trực tiếp vLLM (:8004) và qua AI Gateway (:8090)
NO_PROXY=127.0.0.1,localhost curl -sf http://localhost:8004/v1/models | jq
NO_PROXY=127.0.0.1,localhost curl -sf http://localhost:8090/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY" | jq

# 3. Lọc các Prometheus metrics sống trên vLLM 0.26.0 (tương thích đa nền tảng)
NO_PROXY=127.0.0.1,localhost curl -sf http://localhost:8004/metrics \
  | python3 -c 'import re,sys; pat=re.compile(r"^vllm:(num_requests_running|kv_cache_usage_perc|prefix_cache_hits_total|prefix_cache_queries_total|spec_decode_num_accepted_tokens_total|spec_decode_num_draft_tokens_total)"); sys.stdout.writelines(l for l in sys.stdin if pat.match(l))'

# 4. Bật model dự phòng rag-light (chỉ khi đủ RAM trống)
docker compose --profile vllm-light up -d vllm-4b
```

| Metric Prometheus (`vLLM 0.26.0`) | Ý nghĩa / Ngưỡng theo dõi |
|---|---|
| `vllm:num_requests_running` | Số request đang chạy đồng thời trong batch |
| `vllm:kv_cache_usage_perc` | Tỷ lệ KV-cache (`0.0–1.0`); cảnh báo khi `> 0.95` |
| `vllm:prefix_cache_hits_total` / `vllm:prefix_cache_queries_total` | Tỷ lệ token hit prefix cache |
| `vllm:spec_decode_num_accepted_tokens_total` / `vllm:spec_decode_num_draft_tokens_total` | Tỷ lệ chấp nhận MTP (`mtp_acceptance_rate`, mục tiêu khỏe `~0.75–0.85`) |

---

## 5. Xử Lý Sự Cố & Rollback Nóng (GB10)

- **Sự cố 1 — OOM / VRAM phân mảnh:** Kiểm tra `nvidia-smi` và `vllm:kv_cache_usage_perc`; chạy `docker restart qwen36b` hoặc hạ `LOCAL_PRIMARY_GPU_UTIL` (không vượt `0.55` khi `rag-service` đang chạy chung).
- **Sự cố 2 — Thinking Token Starvation (JSON rỗng):** `finish_reason: "length"`, `content: null/""` ⇒ chuyển sang `local-instruct` hoặc truyền `"chat_template_kwargs": {"enable_thinking": false}`.
- **Sự cố 3 — `Xid 154` / GPU Reset trên Blackwell GB10:** Kiểm `nvidia-smi --query-gpu=gpu_recovery_action --format=csv,noheader`. Giữ cứng `VLLM_USE_FLASHINFER_MOE_FP4=0`, `ipc: host`, `limits.memory: 78G`, và `--compilation-config '{"max_cudagraph_capture_size": 128}'`.
- **Sự cố 4 — Rollback nóng `FLASHINFER + fp8`:** Nếu xuất hiện sai lệch chất lượng context dài hoặc lỗi backend, đặt 2 biến env mà không cần sửa code:
  ```bash
  LOCAL_PRIMARY_ATTN_BACKEND=FLASH_ATTN LOCAL_PRIMARY_KV_CACHE_DTYPE=auto docker compose up -d vllm-36b
  ```

---

## 6. Tiêu Chí Hoàn Thành (Done Means — Layer 06 Checks)

- [ ] Image `vllm-36b` pin `@sha256:<digest>` (không `:latest`), mount `${VLLM_CACHE_DIR:-~/.cache/vllm}` cho AOT Inductor cache, tách bạch `--reasoning-parser qwen3` và `--tool-call-parser qwen3_coder`, không double-parser tại LiteLLM (`RULE-5.9`).
- [ ] Tác vụ structured output / JSON (`max_tokens <= 512`) định tuyến qua `local-instruct` / `rag-core` hoặc tắt thinking (`enable_thinking: false`, `RULE-5.8`).
- [ ] Health check với `NO_PROXY=127.0.0.1,localhost` trả HTTP `200` tại `:8004/v1/models` và `:8090/v1/models`; `vllm:kv_cache_usage_perc <= 0.95`; ghi nhận `vllm:spec_decode_num_accepted_tokens_total` / `vllm:spec_decode_num_draft_tokens_total`; `nvidia-smi --query-gpu=gpu_recovery_action` trả `None`.
- [ ] Kiểm chứng bằng `python -m ccba_harness verify-patch` thoát mã `0` (`ADR-0058`).
