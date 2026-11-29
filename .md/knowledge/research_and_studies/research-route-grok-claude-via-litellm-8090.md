# Báo cáo Nghiên cứu: Đánh Giá Phương Án 3 — Định Tuyến Grok CLI (`claude-opus-*` & `:8045` Models) Qua LiteLLM AI Gateway (`:8090`)

> **Ngày nghiên cứu:** `2026-11-29` · **Phương thức:** `/ccba-research` Chế độ Phản Biện Kép (*Dual-Agent Adversarial*: `Solution Explorer / Proponent` × `Risk & Boundary Challenger`, mỗi nhánh tối đa 5 lượt đọc nguồn sơ cấp, bổ sung đọc trực tiếp phần cuối `litellm_config.yaml:801-863` và `custom_callbacks.py:801-921`).  
> **Bài toán khởi nguồn:** Phân tích các lỗi `HTTP 404 GET /` (`0ms`) trên Antigravity Tools Proxy (`:8045`) phát sinh bởi cơ chế `xai_grok_sampler::prewarm` của Grok CLI `v1.0.92`, và thẩm định xem có nên triển khai **Phương án 3** (chuyển toàn bộ model Claude và các entry `:8045` trong `~/.grok/config.toml` sang đi qua LiteLLM AI Gateway `:8090`) hay không.

---

## 1. Tóm tắt Thực thi (Executive Summary)

**Kết luận cuối cùng (Verdict): KHÔNG TRIỂN KHAI (`NO-GO / REJECT`) Phương án 3 trên kiến trúc hiện tại.**

Mặc dù về mặt lý thuyết LiteLLM AI Gateway (`:8090`) đã có độ phủ `100%` (`11/11`) danh mục model Claude trong `litellm_config.yaml` và đáp ứng chính sách Single-Gateway 3 tầng (`AGENTS.md`), cuộc phản biện đối kháng trên mã nguồn thực tế và `proxy_logs.db` chứng minh rằng **đánh đổi giữa giá trị và rủi ro của Phương án 3 là hoàn toàn bất cân xứng**:
- **Giá trị thu được rất thấp:** Chỉ loại bỏ `10` dòng log `404 GET /` (`0ms`, `0` token, `0` tác động chức năng) phát sinh bởi `sampler_prewarm` của Grok CLI `v1.0.92` `[phân tích log]`, và gom billing/virtual-key cho phiên Grok CLI.
- **Rủi ro kiến trúc cực cao (4 lỗ hổng chặn cứng):**
  1. **Phá vỡ tính độc lập kiểm định `ADR-0063..0067` (Silent Downgrade không thể tắt):** `litellm_config.yaml:712-725` ép `100%` Class A Claude models fallback âm thầm sang `local-coder` (Qwen 3.6 35B cục bộ) khi gặp 1 lỗi đơn lẻ (`allowed_fails: 1`, khóa `180s`) hoặc khi Redis circuit breaker bật, trong khi `custom_callbacks.py:446-454` **xóa sạch mọi override `fallbacks` từ client**. Dù LiteLLM có gắn header `x-litellm-model-id` (`litellm_config.yaml:845`), Grok CLI không xuất header này ra `updates.jsonl`, làm mù cơ chế 4-tier failover và quota cooldown (`1800s`) của [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py).
  2. **Bẫy giao thức `/v1/responses` vs `/v1/chat/completions`:** Nếu đi theo chuẩn Gateway `chat_completions`, Claude có nguy cơ tái phát lỗi HTTP `400` (`Invalid signature in thinking block`, xung đột `thinking` + `tool_choice` đã ghi nhận `37` lần trên `proxy_logs.db` `[phân tích log]`) và làm lệch cấu trúc `reasoning.summary` mà `_peer_failover.py:338-385` đang đọc. Nếu ép giữ `api_backend = "responses"` qua `:8090`, đường này **chưa từng chạy 1 request Claude nào trong thực tế (`0` mẫu `[phân tích log]`)**, không thuộc Client Contract (`CLIENT_INTEGRATION_GUIDE.md:12`), và **vô hiệu hóa hoàn toàn rào chắn `LOCAL_MAX_INPUT_TOKENS = 24000`** vì `custom_callbacks.py:751` chỉ đọc `messages` chứ không đọc `input`.
  3. **Nguy cơ cache phản hồi cũ (Stale Verdict) & SPOF tự khóa:** `litellm_config.yaml:846-852` bật Redis response cache toàn cục (`ttl: 3600s`), tiềm ẩn rủi ro trả lại verdict cũ khi lặp lại prompt audit sau khi sửa file trên đĩa; đồng thời tạo deadlock vận hành (không dùng được Grok CLI Claude để debug khi chính container `ai-gateway :8090` sự cố).
  4. **Nguy cơ bị ghi đè cấu hình (Config Clobber):** Bằng chứng tại `~/.grok/config.toml:12-32` cho thấy Antigravity Tools Proxy đã thực hiện *in-place merge* chèn đè `base_url = "http://127.0.0.1:8045/v1"` lên cả block `claude-opus-4-6` và `claude-sonnet-4-6` vốn có `model_provider = "ai-gateway"`. Sửa thủ công về `:8090` rất dễ bị ghi đè ngược khi đồng bộ proxy.

**Khuyến nghị hành động:** Giữ **Phương án 1** (bỏ qua `404 GET /` vô hại, giữ Claude trên `:8045` native `/v1/responses`), hoặc áp dụng **Phương án 2 có phạm vi hẹp** (chỉ xử lý xung đột alias `[model."gemini-3.8-flash-high"]` trong `~/.grok/config.toml` để loại `6/10` lỗi nhánh `--resume`). Chỉ xem xét lại Phương án 3 khi thỏa mãn đủ `5` điều kiện tiên quyết ở Mục 3.

---

## 2. Kết quả Nghiên cứu Chi tiết (Key Findings)

### 2.1 Tổng quan & Xu hướng (Thực chứng `proxy_logs.db` & Parity trên `:8090`)

#### A. Bảng đối chiếu thực nghiệm trên `proxy_logs.db` `[phân tích log]`
| Tuyến / Giao thức | Client thực tế | Model nhóm đại diện | Số request OK | Tỷ lệ Prompt Cache | Lỗi ghi nhận đáng chú ý |
| :--- | :--- | :--- |---:|---:| :--- |
| `Grok CLI -> :8045 /v1/responses` *(Hiện trạng)* | `grok-shell/1.0.92` & `1.0.70` | `claude-opus-4-6` (`19`), `claude-sonnet-4-6` (`15`), `claude-opus-5-5-high` (`3`) | `37` | `43.7%` (Opus 4.6) · `71.4%` (Sonnet 4.6) | `10` lần `404 GET /` (`0ms` prewarm vô hại); `0` lỗi HTTP `400` |
| `LiteLLM :8090 -> :8045 /v1/chat/completions` | `AsyncOpenAI/Python` | `claude-sonnet-4-6` (`222`), `claude-sonnet-5-5-medium` (`192`), `claude-opus-*` (`10`) | `424+` | `67.4%` (Sonnet 4.6) · `78.8%` (Sonnet 5.5) | `37` lần HTTP `400` (`Invalid signature in thinking block`, xung đột `thinking` + `tool_choice`) |
| `LiteLLM :8090 -> :8045 /v1/responses` | `litellm/1.106.0` | Chỉ có Gemini (`gemini-3.8-flash-high` `24`, `gemini-3.5-flash-lite` `11`, ...) | `37` *(Gemini)* · **`0` *(Claude)*** | `79.7% – 80.5%` (Gemini) | `10` lần `503` (cạn quota upstream `:8045`, không phải lỗi LiteLLM) |

#### B. Độ phủ danh mục model (`~/.grok/config.toml` vs `litellm_config.yaml`) `[đo thực tế]`
- Trong `~/.grok/config.toml`, hiện có `6` model đi qua `[model_providers.ai-gateway]` (`:8090`, `chat_completions`) và `28` model trỏ trực tiếp `:8045` (`responses`): `11` Claude, `15` Gemini, `2` GPT-OSS.
- Đối soát `litellm_config.yaml:81-385`:
  - **Claude: `11/11` khớp tên (`100%`)** — dùng chung mẫu `*proxy-base` (`timeout: 210s`, `cooldown_time: 180s`, `drop_params: true`, `num_retries: 0`) hoặc `*proxy-reasoning-base` (`timeout: 300s`).
  - **GPT-OSS: `2/2` khớp tên (`100%`)** (`litellm_config.yaml:376-384`).
  - **Gemini: `13/15` khớp tên** — thiếu `2` `model_name` nguyên văn trong `litellm_config.yaml` là `gemini-3.8-flash-tiered` (chỉ có `gemini-3.8-flash` ở `:251-254`) và `gemini-3.1-pro` (chỉ có `-high` và `-low` ở `:175-183`). Migrate hàng loạt `28` block sẽ gây lỗi `model-not-found` ngay lập tức trên `2` slug này.
  - **Lưu ý đối chiếu chéo về `claude-opus-4-6`:** `litellm_config.yaml:121-124` ánh xạ `claude-opus-4-6 -> openai/claude-opus-4-6-thinking`. Đối chiếu với `gui_config.json:45` (`"claude-opus-4-6*": "claude-opus-4-6-thinking"`) và ảnh Traffic Logs (`Req: claude-opus-4-6 / Real: claude-opus-4-6-thinking`), việc ánh xạ này **đã diễn ra sẵn ở tầng `:8045`**, nên không phải sai khác mới do LiteLLM tạo ra (khác với nhận định ban đầu của Challenger). Tuy nhiên, các remap khác của LiteLLM như `claude-sonnet-4-6-thinking -> claude-sonnet-4-6` (`:106-109`) và `claude-haiku-4* -> gemini-3.8-flash-*` (`:81-89`) vẫn là sai khác thực sự cần lưu ý.

---

### 2.2 Quy chuẩn Tốt nhất (Best Practices — Góc nhìn Proponent)

Nếu xét thuần túy theo chuẩn quản trị AI Gateway của CCBA (`AGENTS.md:15-18`, `CLIENT_INTEGRATION_GUIDE.md:12-39`):
- **Single-Gateway Topology (`:8090`):** Mọi ứng dụng chuẩn nên gom về một cửa `:8090` để áp dụng Virtual Key allowlist, giới hạn ngân sách `30d`, SpendLogs trên PostgreSQL (`litellm_config.yaml:841-842, 856`), và giới hạn cooldown `180s` chống khóa nhiều ngày từ header `Retry-After` của upstream (`litellm_config.yaml:8`).
- **Bảo vệ Prompt Cache khi bình thường & chống đầu độc cache khi failover:** `custom_callbacks.py:427-434, 769, 786` chỉ gắn `cache: {"no-store": True}` khi `fallback_depth >= 1` hoặc circuit breaker mở; luồng bình thường vẫn giữ prompt cache upstream đạt `67.4% – 80.5%` `[phân tích log]`.
- **Giảm lặp secret cục bộ:** Gom `28` bản sao inline `api_key` của `:8045` trong `~/.grok/config.toml` về `1` Virtual Key duy nhất ở `[model_providers.ai-gateway]`.
- **Kiến trúc đúng nếu muốn hợp nhất trong tương lai:** Không dùng chung route fallback ứng dụng (Class A $\to$ `local-coder`), mà phải tách nhóm alias **fail-fast (`fallbacks: []`)** riêng cho peer-audit agents, tương tự cách `litellm_config.yaml:750, 822, 831-834` đang làm cho image/embedding.

---

### 2.3 Bẫy Thường Gặp & Rủi Ro (Adversarial Risks & Common Pitfalls — Challenger + Kiểm chứng phần cuối)

| # | Rủi ro / Bẫy kiến trúc | Bằng chứng mã nguồn / log | Mức độ |
| :-: | :--- | :--- | :---: |
| **R1** | **Silent Downgrade Claude $\to$ Qwen 35B local, phá vỡ ADR-0063..0067** | `litellm_config.yaml:712-725` ép mọi Class A Claude fallback sang `["local-coder"]`; `custom_callbacks.py:315-330, 746-774` short-circuit thẳng sang `local-coder` khi Redis breaker bật; `custom_callbacks.py:446-454` xóa mọi `fallbacks` override từ client. Dù `add_response_headers: true` (`:845`) trả `x-litellm-model-id`, Grok CLI không đẩy header này vào `updates.jsonl` $\to$ [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`:282-295`) nhận HTTP `200`, tưởng Claude thành công, bỏ qua toàn bộ 4-tier cloud peer dự phòng và chấp nhận verdict do Qwen 35B sinh ra. | **Nghiêm trọng (Blocker)** |
| **R2** | **Đụng độ ngưỡng 40 KB vs 24K tokens làm hỏng phân loại `QUOTA_EXHAUSTED`** | `_peer_failover.py:15, 308-315` chặn gửi prompt `> 40 KB` sang local model. Khi prompt audit lớn gọi `claude-opus-5-5-high` qua `:8090` bị `429` và LiteLLM tự fallback sang `local-coder`: trên `chat_completions`, `custom_callbacks.py:756-765` ném `400 BadRequestError("exceeds local GPU safety limit 24000 tokens")` $\to$ chuỗi lỗi này **không khớp `_QUOTA_PATTERNS`** (`_peer_failover.py:19-25`), bị gán nhầm `PROCESS_ERROR` thay vì `QUOTA_EXHAUSTED` nên **không ghi cooldown `1800s`** (`:16, 211-212`). | **Cao** |
| **R3** | **Bypass rào chắn OOM `24000` tokens trên `/v1/responses` & rò rỉ `generationConfig`** | Nếu dùng `api_backend = "responses"` qua `:8090`, payload nằm ở trường `input` chứ không phải `messages`, trong khi `custom_callbacks.py:112-148, 751` chỉ đọc `kwargs.get("messages") or []` $\to$ `est_tokens ≈ 0`, **vô hiệu hóa rào chắn 24K tokens**, đẩy thẳng prompt lớn tới 1M context xuống vLLM 35B gây OOM/timeout (`600s`). Ngoài ra `_normalize_gemini_thinking` (`:594-639`) không ràng buộc `"gemini" in model` khi payload có `thinking_budget`/`thinking_level`, có thể tiêm `generationConfig` và xóa `temperature=1.0` của Claude Extended Thinking. | **Cao** |
| **R4** | **Tái phát lỗi HTTP `400` trên `/v1/chat/completions` & lệch `reasoning.summary`** | `proxy_logs.db` đã ghi nhận `37` lỗi HTTP `400` trên `/v1/chat/completions` cho Claude (`Invalid signature in thinking block`, `Thinking may not be enabled when tool_choice forces tool use`, `tool_choice: type "tool" and "any" are not supported`) `[phân tích log]`. Chuyển Grok CLI sang `chat_completions` còn có nguy cơ thay đổi cấu trúc `type == "reasoning"` / `summary[].text` mà `recover_session_reasoning_tokens()` (`_peer_failover.py:338-385`) dựa vào. | **Cao** |
| **R5** | **Khuếch đại khóa dịch vụ (Over-Lockout) & Cascade Timeout `900s`** | `litellm_config.yaml:8, 652` đặt `allowed_fails: 1` + `cooldown_time: 180` $\to$ chỉ `1` lỗi `429/5xx` thoáng qua trên `:8045` (vốn tự xoay account pool trong `< 1s`) sẽ khóa deployment trên LiteLLM `180s`, đẩy toàn bộ traffic 3 phút sau xuống `local-coder`. Chuỗi timeout `300s (proxy) + 600s (local-coder) = 900s` (`:12, 425, 656`) vượt timeout subprocess của `ccba-harness`. | **Trung bình – Cao** |
| **R6** | **Redis Exact-Match Cache (`ttl: 3600s`) tiềm ẩn verdict cũ** | `litellm_config.yaml:846-852` bật `cache: true` qua `litellm-redis` (`ttl: 3600`, `namespace: "v20261126_gemini4_neon"`). Trong quy trình audit lặp (chạy lại cùng prompt sau khi sửa code hoặc re-dispatch), nếu Grok CLI không gửi header `no-cache`, phản hồi cũ từ Redis có thể che mất thay đổi mới trên workspace `[đánh giá từ config — chưa kiểm thử thực tế với Grok CLI]`. | **Trung bình** |
| **R7** | **Antigravity Tools Proxy ghi đè ngược `~/.grok/config.toml`** | `~/.grok/config.toml:12-32` còn nguyên dấu vết in-place merge (`model_provider = "ai-gateway"` bị chèn đè `base_url = "http://127.0.0.1:8045/v1"` + `api_backend = "responses"` ở dòng dưới) cùng `27` block sinh tự động (`:55-287`). Mọi sửa tay về `:8090` dễ bị mất khi đồng bộ lại proxy. | **Trung bình** |

---

### 2.4 Bảo mật, Hiệu năng & Ma trận Quyết định (Giá trị × Độ phức tạp × Rủi ro × KISS)

- **Bảo mật (Maskara & Allowlist):**
  - Hiện trạng (`:8045` trực tiếp) lặp inline proxy key `28` lần trong file cục bộ `~/.grok/config.toml` (nằm ngoài repo git, quyền file cục bộ). Chuyển qua `:8090` giảm lặp key nhưng phát sinh rủi ro **Virtual Key allowlist drift** (`CLIENT_INTEGRATION_GUIDE.md:27`) nếu key trong `[model_providers.ai-gateway]` chưa cấp quyền đủ `28` model.
- **Hiệu năng & SPOF:**
  - Đường `:8045` trực tiếp là `1` hop loopback SSE native `/v1/responses`, tiếp tục hoạt động ngay cả khi Docker `ai-gateway` hoặc `litellm-redis` khởi động lại.
  - Đường `:8090` thêm `2` SPOF (`ai-gateway` + `litellm-redis`, socket timeout `1s` mỗi `5s` ở `custom_callbacks.py:239-240, 272`), thêm hop Docker bridge + re-serialization SSE + 2 callback hooks trên mỗi lượt tool-call (1 phiên Grok audit có `10–30+` lượt), và **gây deadlock tự phụ thuộc** khi cần dùng Grok CLI Claude để xử lý sự cố chính `ai-gateway`.

#### Ma trận So sánh 4 Phương án
| Phương án | Phân loại thay đổi | Giá trị | Độ phức tạp | Rủi ro | Điểm KISS | Khuyến nghị |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Phương án 1: Giữ nguyên hiện trạng, bỏ qua `404 GET /`** | Không đổi code/config *(đã tồn tại)* | Trung bình (giữ nguyên độ ổn định & 0 chi phí) | Rất thấp | Bằng 0 | **Rất cao** | **Khuyến nghị #1** |
| **Phương án 2: Chỉ xử lý xung đột alias `gemini-3.8-flash-high` trong `~/.grok/config.toml`** | Cần thay đổi config hiện có (1 block) | Khá (xóa `6/10` lỗi nhánh `--resume`, tránh nhảy sai backend `chat_completions <-> responses`) | Thấp | Thấp *(nếu tắt auto-sync proxy hoặc kiểm tra định kỳ)* | **Cao** | **Khuyến nghị #2 (nếu muốn giảm nhiễu `--resume`)** |
| **Phương án 3A/3B: Route Claude qua `:8090` ngay bây giờ** | Cần thay đổi config hiện có (`~/.grok/config.toml`) | Thấp (chỉ xóa `4/10` log `0ms` còn lại + gom SpendLogs) | Trung bình | **Rất cao** (R1–R7: silent downgrade Qwen 35B, lỗi 400/OOM, deadlock SPOF) | **Thấp** | **NO-GO / REJECT** |
| **Phương án 3-Hardened (Tương lai): Route qua `:8090` sau khi thỏa 5 điều kiện tiên quyết** | Cần thay đổi code hiện có (`custom_callbacks.py`, `litellm_config.yaml`, `config.toml`) | Khá (thống nhất Single-Gateway + bảo toàn ADR-0063..0067) | **Cao** | Trung bình (vẫn còn SPOF tự phụ thuộc) | Thấp | Chỉ xem xét nếu cần bắt buộc audit spend/budget cho Grok CLI |

---

## 3. Khuyến nghị Triển khai (Implementation Recommendations)

1. **Quyết định ngay (Immediate Action — Phương án 1, Không thay đổi cấu hình):**
   - **Không triển khai Phương án 3.** Giữ nguyên các model `claude-opus-4-6`, `claude-opus-5-5-high`, `claude-sonnet-4-6` trong `~/.grok/config.toml` trỏ trực tiếp `http://127.0.0.1:8045/v1` (`api_backend = "responses"`).
   - Chấp nhận `GET / -> 404 (0ms)` là tín hiệu prewarm bình thường của Grok CLI `v1.0.92` trên Traffic Logs của `:8045`.
2. **Tùy chọn vệ sinh nhẹ (Optional — Phương án 2, Cần thay đổi config cục bộ):**
   - Nếu muốn loại bỏ `6/10` lỗi `404 GET /` nhánh `--resume` (và tránh Grok CLI nạp nhầm `api_backend = "responses"` trong `170ms` đầu khi resume `gemini-38-flash`), chỉ cần xóa hoặc chuyển block `[model."gemini-3.8-flash-high"]` (`~/.grok/config.toml:190-197`) sang `model_provider = "ai-gateway"` (xóa inline `base_url`/`api_backend`/`api_key`) và lưu ý kiểm tra lại sau mỗi lần chạy đồng bộ Grok trong Antigravity Tools Proxy.
3. **5 Điều kiện Tiên quyết Bắt buộc (Hard Gate) nếu muốn mở lại Phương án 3 trong tương lai:**
   - *(1) Tách route fail-fast cho Peer Agents:* Tạo nhóm model/alias `fallbacks: []` trong `litellm_config.yaml` (miễn trừ khỏi `CLASS_A_MODELS -> local-coder` trong `custom_callbacks.py` và đặt `cache: {"no-store": true}` mặc định) để bảo toàn tuyệt đối 4-tier failover và tính độc lập kiểm định của `ADR-0063..0067`.
   - *(2) Sửa `custom_callbacks.py` cho Responses API & Claude Thinking:* Hỗ trợ đếm token cho trường `input` (tránh bypass `LOCAL_MAX_INPUT_TOKENS = 24000`) và khóa cứng `_normalize_gemini_thinking` chỉ chạy khi `"gemini" in model_lower`.
   - *(3) Kiểm thử thực nghiệm Golden Suite cho `/v1/responses` trên `:8090`:* Chạy thử end-to-end `claude-opus-5-5-high`, `claude-opus-4-6`, `claude-sonnet-4-6` qua `:8090/v1/responses` để xác nhận streaming SSE, multi-turn `thinking_signature`, `tool_choice`, `reasoning.summary` (`_peer_failover.py:364-370`) và prompt cache hit rate.
   - *(4) Bổ sung model thiếu & đồng bộ allowlist:* Bổ sung hoặc map tường minh `gemini-3.8-flash-tiered` và `gemini-3.1-pro` (hoặc loại bỏ khỏi `~/.grok/config.toml`), đồng thời xác minh Virtual Key trong `[model_providers.ai-gateway]` có quyền truy cập đầy đủ.
   - *(5) Chặn ghi đè từ Antigravity Tools Proxy:* Tắt hoặc cấu hình không cho cơ chế sync của proxy ghi đè `~/.grok/config.toml`, đồng thời giữ lại `1` profile/alias khẩn cấp trỏ thẳng `:8045` (break-glass) để tránh deadlock khi container `ai-gateway` sự cố.

---

## 4. Tài liệu Tham chiếu & Citations (References & Citations)

| Nguồn sơ cấp | Vị trí / Dòng cụ thể | Nội dung đã kiểm chứng |
| :--- | :--- | :--- |
| LiteLLM Gateway Config | `/home/vvc/Codebase/dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml` (`L1-16, L81-385, L421-438, L650-656, L707-736, L815-863`) | Anchors `*proxy-base`/`*proxy-reasoning-base`, độ phủ model Claude/Gemini/GPT-OSS, `allowed_fails: 1`, `cooldown_time: 180`, Class A fallback $\to$ `local-coder`, `add_response_headers: true`, Redis `cache: true` (`ttl: 3600`). |
| LiteLLM Custom Callbacks | `/home/vvc/Codebase/dgx-spark-toolkit/services/ai-gateway/custom_callbacks.py` (`L62-148, L222-330, L410-454, L503-640, L746-816`) | `CLASS_A_MODELS`, `LOCAL_MAX_INPUT_TOKENS = 24000`, `messages`-only token estimator, Redis breaker `watchdog:healer:breaker:proxy_8045_frozen`, `_strip_client_overrides`, `_normalize_gemini_thinking`. |
| Gateway Client Contract & Policy | `/home/vvc/Codebase/dgx-spark-toolkit/services/ai-gateway/CLIENT_INTEGRATION_GUIDE.md` (`L12, L20-39`) & `AGENTS.md` (`L15-18`) | Hợp đồng REST `/chat/completions`, `/embeddings`, `/models` (không cam kết `/v1/responses`), 3-tier topology, Virtual Key allowlist & `30d` budget. |
| Grok CLI Config & Logs | `~/.grok/config.toml` (`L12-53, L55-316`) & `~/.grok/logs/unified.jsonl` | Đối chiếu `6` model `:8090` vs `28` model `:8045`, dấu vết in-place merge ở `L12-32`, xung đột alias `gemini-38-flash` vs `gemini-3.8-flash-high`, timeline `PID 248984/250616/255881/266008`. |
| Antigravity Proxy DB & Config | `~/.antigravity_tools/proxy_logs.db` & `~/.antigravity_tools/gui_config.json` (`L19-51`) | Đo đạc `3,417` requests, `29` lỗi `404` (`10` `GET /` + `19` Oct 20), `37` lỗi `400` Claude trên `chat/completions`, `0` request Claude trên LiteLLM `/v1/responses`, `custom_mapping` `claude-opus-4-6* -> claude-opus-4-6-thinking`. |
| Peer Failover Seam (`ccba-harness`) | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`L15-25, L60, L132-157, L196-213, L282-385`) | `_QUOTA_PATTERNS`, giới hạn `40_960` bytes cho local model, `classify_dispatch_failure`, `run_candidates_with_failover`, `recover_session_reasoning_tokens`. |

---

## 5. Câu hỏi chưa làm rõ (Unresolved Questions)

1. **Hành vi thực tế của `POST /v1/responses` cho `openai/claude-*` trên `litellm/1.106.0`:** Chưa có bất kỳ mẫu thực nghiệm nào trong `proxy_logs.db` (`0` requests `[phân tích log]`). Chưa xác nhận được LiteLLM có giữ nguyên SSE event stream, `thinking_signature`, và `reasoning.summary` của Antigravity Proxy `:8045` hay chuyển đổi nội bộ khi `drop_params: true` bật.
2. **Phạm vi Virtual Key của `[model_providers.ai-gateway]`:** Chưa truy vấn bảng Virtual Key trong PostgreSQL của `ai-gateway` để xác nhận key hiện dùng trong `~/.grok/config.toml:315` có allowlist cho toàn bộ nhóm `claude-opus-5-5-*` và `claude-opus-4-6` hay không.
3. **Tác nhân cụ thể thực hiện in-place merge vào `~/.grok/config.toml:12-32`:** Đã xác nhận dấu vết tự động sinh `27` block và chèn đè `2` block Claude ở thời điểm `2026-11-26 22:08`, nhưng chưa kiểm tra xem tác vụ đồng bộ này là chạy thủ công từ UI/CLI của Antigravity Tools Manager hay tự động chạy theo lịch/khởi động lại dịch vụ.
4. **Tương tác giữa Redis Cache (`litellm_config.yaml:846-852`) và streaming `/v1/responses`:** Chưa đo thực tế liệu LiteLLM `v1.106.0` có cache phản hồi streaming `/v1/responses` hoặc `chat/completions` cho Grok CLI khi lặp lại prompt y hệt trong cùng cửa sổ `3600s` hay không.

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
