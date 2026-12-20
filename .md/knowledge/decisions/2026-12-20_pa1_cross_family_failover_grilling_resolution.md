# Quyết Định `/ccba-grilling` (`Q1`–`Q4`) — PA1 Cross-Family Failover Qua LiteLLM `:8090` & Grok CLI

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — PR #1101 @ 50892fe1 (8/8 CI PASS, Post-Impl APPROVE, 2/2 Live Smoke Tests PASS)]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`5` tệp nguồn `ccba-harness` + `6` tệp unit tests + cấu hình host `~/.grok/config.toml` / `~/.hermes/.env`; **0** sửa `dgx-spark-toolkit` / `ai-gateway`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in peer_prompt --out peer_verdict`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Bằng Chứng Thực Đo (`[đo thực tế]`)

Sau đợt hardening Peer Review trước đó (`PR #1097` @ `c8598b14`, `PR #1098` @ `4abcd12b`, `PR #1099` @ `920000b0`), cùng đợt hậu kiểm từ phiên `225bd036` (Hub `PR #1100` @ `36833cb3` và `dgx-spark-toolkit` `PR #428` @ `1ac178e` + `PR #429` @ `d800a4a`), phiên nghiên cứu Double-Pass Adversarial Review kiểm chứng trực tiếp Hermes CLI (`v1.0.7`), Antigravity CLI (`agy_cli v1.6.1`), `hermes-sandbox:latest`, và LiteLLM `:8090` (`ai-gateway`):

1. **Hermes CLI (PA2) không mang lại credential cross-family độc lập sống và vi phạm 3 bất biến `ADR-0064`/`ADR-0067`:**
   - `OPENAI_API_KEY` trong `~/.hermes/.env` trùng 100% SHA-256 (`07cffd0bd76f`) với `LITELLM_API_KEY` → gọi `hermes chat --safe-mode --provider openai-api -m gpt-4o-mini` trả **`HTTP 401`** sau `6.83s`.
   - `hermes auth status copilot` → `logged out` (`"copilot": []` trong `~/.hermes/auth.json`).
   - Kết nối mới `google-ai-ultra` (`chu.vuvan@gmail.com`, còn `98.8%` quota tháng, `re-sign in ~6d`) chỉ phục vụ 6 model họ Gemini (`same_family: true`), và theo plugin `~/.hermes/plugins/google/README.md:38` chạy dưới **Gemini API Unpaid Services Terms** → cấm tuyệt đối gửi mã/dữ liệu Spoke `PRIVATE`.
   - Chế độ headless `--format stream-json` / `--safe-mode` từ chối cứng `--worktree` và `--run-budget` (`rc=2`); `-t file` lộ đủ `write_file`/`patch`/`read_file`/`search_files`; `stream-json` thiếu `reasoning_tokens` (gây `COND-DEGRADED-REASONING` oan); thiếu `--fork-session` (gây `ambiguous_sids` trong `door-triage`).
   - `hermes-sandbox:latest` (PA3, `268MB`) cài Python `3.11.15`, thiếu `pytest`/`ruff`/`mypy`, lệch Python `.venv` host (`3.12.3`).
2. **Antigravity CLI (`agy_cli`) & Standalone Agent không phù hợp nhúng lõi `ccba-harness`:**
   - Wrapper `~/.local/bin/agy` ép `GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:8045` và tự gọi `antigravity-tools switch --target agy` khi `EXIT_CODE != 0`.
   - `agy_cli` có `Claude Opus/Sonnet 5.5` sống (`100%` quota) nhưng nạp 60 tools (`permission_mode: always-proceed`), đốt `20,336–31,969` input tokens cho prompt rỗng, trả `thinking_tokens: 0`, thiếu `--max-turns` và `--fork-session`.
   - Standalone Python Agent vi phạm `ADR-0061` (tái phát minh bánh xe).
3. **LiteLLM `:8090` đã có sẵn nguồn Cross-Family sống & tuyến APIKEY.FAN:**
   - **GitHub Copilot (`free_limited_copilot`)** trên volume `dgx-spark-toolkit_litellm_copilot_tokens`: còn **`170 / 200` chat credits** (`85.2%`, reset `2027-01-01`), chi phí `$0.00`. Đo qua `:8090/v1/chat/completions`: `copilot-gpt-4-1` (`1.92s`, `1.18s` khi kèm `reasoning_effort="high"` nhờ `drop_params: true`), `copilot-gpt-4o` (`0.98s`), `copilot-gpt-4o-mini` (`0.55s`), đều đã có `fallbacks: []` fail-fast.
   - **APIKEY.FAN (`apikeyfun-claude-opus-5-5`):** đã cấu hình sẵn (`APIKEY_FUN_KEY_SET=yes`, `APIKEY_FUN_FALLBACK_ENABLED=true`, `litellm_config.yaml:148-151`, fallback `["local-coder"]` tại `#L618`), hiện upstream trả `INSUFFICIENT_BALANCE`.
   - **Phát hiện từ `custom_callbacks.py:872-873` & `PR #428`/`PR #429` (`d800a4a` đang chạy trên `ai-gateway`):** `_resolve_breaker_failover()` tự miễn các model bắt đầu bằng `apikeyfun-` (`_is_apikeyfun_model`). Hơn nữa, `ParameterNormalizer.normalize_request()` (`custom_callbacks.py:589-600`, `#L1288-L1303`) đã hỗ trợ header **`X-No-Local-Fallback: true`** (và `X-No-Fallback: true`) với lọc pre-router cloud-only: giữ hop cloud-to-cloud cho model mixed (`gemini-4-carbon-high`, `claude-opus-5-5-high`) và đặt `disable_fallbacks = True` cho model local-only fallback (`apikeyfun-claude-opus-5-5`, `gemini-4-hydrogen-high`) — **0 hop vào `local-coder`, 0 cooldown**, trong khi gọi thẳng `qwen-local-primary` / `local-coder` vẫn `200 OK` (`#L592`). `PR #428` cũng đã bật `thinking_token_budget: 8192` + dynamic clamp cho Qwen 3.6.
4. **Ngân sách LOC thực tế tại `ccba-harness` hậu `PR #1100` (cưỡng chế `< 650` LOC bởi [test_peer_failover.py](../../../packages/ccba-harness/tests/test_peer_failover.py) & `< 800` LOC bởi [_module_size_budget.py](../../../packages/ccba-harness/src/ccba_harness/_module_size_budget.py)):**
   - `peer.py`: `633/650` (dư 16L, `0` dòng chạm)
   - `_peer_failover_signals.py`: `648/650` (dư **1L** sau `PR #1100`!)
   - `_peer_telemetry.py`: `791/800` (dư 8L)
   - `door_policy.py`: `795/800` (dư 4L, `0` dòng chạm)
   - `_peer_refusal_guard.py`: `684/800` (dư 115L)
   - `_peer_profiles.py`: `422/800` (dư 377L)
   - `telemetry.py`: `765/800` (dư 34L)

---

## 2. Biên Bản Quyết Định (`Q1`–`Q4`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Chiến lược PA1 Dual-Ready)** | Giữ **Grok CLI + LiteLLM `:8090`** làm động cơ Peer Review duy nhất của `ccba-harness`; **loại bỏ** PA2 (`_peer_hermes.py`), PA3 (`hermes-sandbox`), `agy_cli` adapter, và standalone agent. Bổ sung **Dual-Ready Cross-Family** trên `:8090`: Paid Cross-Family Reasoning ở **Tier 2B** + `copilot-gpt-4-1` (`$0`) ở **Tier 2C** ngay trước `gemini-4-*` (`same_family`). | Bảo toàn 100% Read-Only 3 lớp, `--fork-session`, watchdog, `door-triage`, FinOps telemetry và giữ tối thiểu LOC thay đổi. |
| **Q2 (Tier 2B Fail-Fast Qua `X-No-Local-Fallback`)** | **Điều chỉnh hậu `PR #428`/`#429` (`d800a4a`):** bỏ tạo alias mới `apikeyfun-peer-claude-opus`, dùng thẳng **`apikeyfun-claude-opus-5-5`** đã có sẵn trên `:8090` (`litellm_config.yaml:148`, miễn `_resolve_breaker_failover` nhờ tiền tố `apikeyfun-`, giữ nguyên rate card Opus `(5.00, 0.50, 25.00)` và họ `claude`) kết hợp **`extra_headers = { "X-No-Local-Fallback" = "true" }`** trong `~/.grok/config.toml` (trên `[model_providers.ai-gateway]`, hoặc gắn lên 4 `[model.*]` cloud nếu smoke test cho thấy Grok CLI chỉ đọc cấp `[model.*]`). `peer-openai-reasoning` chỉ thêm vào `PROFILE_SPECS` sau khi có `OPENAI_API_KEY` trả phí thật. Giữ nguyên `_QUOTA_PATTERNS` (regex `insufficient.*(?:credit|quota|balance)` tại `#L33` đã khớp sẵn `INSUFFICIENT_BALANCE`), chỉ thêm unit test khóa hồi quy; mở rộng `filter_cross_provider_claude_fork` kiểm tra `"claude-" in m.strip().lower()`. | Chặn rơi ngầm sang `local-coder` cho **cả APIKEY.FAN lẫn 3 model `gemini-4-*`** mà không cần sửa `litellm_config.yaml`, không tạo PR `dgx-spark-toolkit` và không restart `ai-gateway`. Có thể khóa server-side sau bằng LiteLLM virtual key metadata `no_local_fallback: true` (`0` code). |
| **Q3 (Tier 2C `copilot-gpt-4-1` Non-Reasoning)** | Chỉ đặt `copilot-gpt-4-1` ở Tier 2C cho **4 profile**: `audit_plan`, `code_review`, `audit_direct`, `signoff_diff` (không đưa vào `arch_audit`, `deep_spec_audit`, `agentic_code`, `patch_fast`). Khi automatic fallback sang `copilot-*` với tools enabled, kẹp `max_turns <= 4` (`CCBA_PEER_COPILOT_FAILOVER_MAX_TURNS`, log `[PEER-COPILOT-GUARD]`). Giữ nguyên `COND-DEGRADED-REASONING` (`blocking: True`) cho **mọi reasoning model**; riêng danh sách tường minh non-reasoning (`copilot-gpt-4-1`, `copilot-gpt-4o`, `copilot-gpt-4o-mini`, `gpt-4.1`, `gpt-4o`, `gpt-4o-mini`) miễn `degraded_reasoning`, bỏ qua `recover_session_reasoning_tokens`, và gắn cờ minh bạch **`COND-NON-REASONING-FALLBACK` (`blocking: False`)** + rate card `$0.00`. | Bảo vệ quota `170/200` credits/tháng của `free_limited_copilot`, không làm gãy `door-triage` cho non-reasoning fallback và không nới lỏng guardrail reasoning. |
| **Q4 (Phạm vi Triển khai)** | Triển khai trọn gói **Lớp 1** (`5` tệp nguồn `ccba-harness` + `6` tệp unit tests + đồng bộ `.md/peer_exchange/PEER_HANDSHAKE.md`) + **Lớp 2** (`~/.grok/config.toml` kèm `extra_headers` `X-No-Local-Fallback: "true"`, dọn `OPENAI_API_KEY` trùng `LITELLM_API_KEY` trong `~/.hermes/.env`; **0** sửa `dgx-spark-toolkit` / `ai-gateway`). Giữ **Stage 0 Public Pre-Flight** (Hermes `google-ai-ultra` `gemini-helium`) ngoài code (`0` LOC). | Cắt bỏ hoàn toàn 1 PR hạ tầng và restart container; đủ thông tuyến kiểm chứng smoke test thật qua `:8090` ngay sau khi triển khai. |

### Quy Ước Vận Hành Ngoài Code: Stage 0 Public Pre-Flight (`0` LOC)
- Chỉ áp dụng cho repo **`repo_visibility: public`** (như Hub `ccba-agent-platform`) do `google-ai-ultra` chạy dưới `Unpaid Services Terms`; **cấm tuyệt đối** dùng cho Spoke `PRIVATE`.
- Lệnh khuyến nghị: `hermes chat --safe-mode --provider google-ai-ultra -m gemini-helium --reasoning xhigh -t "" --oneshot -Q --source tool --query-file <path>`.
- Kết quả Stage 0 chỉ dùng nén context / bắt lỗi sơ bộ, **không** thay thế Peer Review Cross-Family trong `ccba-harness`.

---

## 3. Kế Hoạch Triển Khai Chi Tiết

### Lớp 1 — Repo Hub (`ccba-agent-platform`)

1. **[_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`422` → `~465` LOC, trần `< 800`):**
   - Bổ sung `_NON_REASONING_MODEL_PREFIXES`, `is_non_reasoning_model(model: str) -> bool`, `is_copilot_model(model: str) -> bool`.
   - Chuyển `GUARDRAIL_DEFS` (từ `_GUARDRAIL_DEFS` tại `_peer_telemetry.py:68-84`) sang `_peer_profiles.py` và thêm `COND-NON-REASONING-FALLBACK` (`blocking: False`, `source_profile="failover"`).
   - Cập nhật `fallback_models` trong `PROFILE_SPECS`:
     - `audit_plan`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "copilot-gpt-4-1", "gemini-4-carbon-high", "qwen-local"]`
     - `code_review`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "copilot-gpt-4-1", "gemini-4-hydrogen-xhigh", "local-coder"]`
     - `audit_direct`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "copilot-gpt-4-1", "gemini-4-neon-xhigh", "local-coder"]`
     - `signoff_diff`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "copilot-gpt-4-1", "gemini-4-carbon-high", "gemini-4-hydrogen-xhigh", "local-coder"]`
     - `arch_audit`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "gemini-4-carbon-high", "qwen-local"]` *(không thêm Copilot)*
     - `deep_spec_audit`: `["claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "gemini-4-carbon-high"]` *(không thêm Copilot, không thêm Local)*
     - Giữ nguyên `agentic_code` và `patch_fast`.
2. **[_peer_failover_signals.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`648` → `~645` LOC, trần `< 650`):**
   - **Bỏ sửa `_QUOTA_PATTERNS` (`#L28-L35`):** regex `insufficient.*(?:credit|quota|balance)` (`re.IGNORECASE`) đã khớp sẵn `INSUFFICIENT_BALANCE` và `insufficient_balance`; chỉ giữ unit test khóa hồi quy.
   - Đưa `from ._door_evidence import is_unrecovered_retry_gap, resolve_wasted_usage_model` lên khối import đầu tệp (đã kiểm chứng [_door_evidence.py](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py) `#L1-L15` không import `_peer_failover_signals` ở top-level → `0` circular import) để giải phóng headroom trước khi thêm `"[PEER-COPILOT-GUARD]"` vào `_PROGRESS_LINE_PREFIXES` (`#L590-L603`).
3. **[_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`791` → `~775` LOC, trần `< 800`):**
   - Import `GUARDRAIL_DEFS` & `is_non_reasoning_model` từ `._peer_profiles` (xóa định nghĩa cục bộ `_GUARDRAIL_DEFS` tại `#L68-L84` để giảm LOC).
   - Cập nhật `_is_degraded_reasoning(expected_effort, reasoning_tokens, primary_model="")` trả `False` nếu `is_non_reasoning_model(primary_model)`.
   - Tại `_build_telemetry_from_usage_json` (`#L218-L241`): bỏ qua `recover_session_reasoning_tokens` khi `is_non_reasoning_model(primary_model)` và truyền `primary_model` vào `_is_degraded_reasoning`.
   - Tại `_enforce_single_verdict_guardrails` (`#L87-L121`): thêm nhánh `("COND-NON-REASONING-FALLBACK", is_non_reasoning_model(actual_pm))` (lấy `actual_pm = getattr(telemetry, "primary_model", "") or ""`, `blocking: False`).
4. **[_peer_refusal_guard.py](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`684` → `~702` LOC, trần `< 800`):**
   - Tại `filter_cross_provider_claude_fork` (`#L549-L553`): đổi kiểm tra `startswith("claude-")` sang `"claude-" in m.strip().lower()` để bao phủ `apikeyfun-claude-opus-5-5`.
   - Mở rộng `apply_local_failover_turn_cap` (`#L656-L684`) — giữ nguyên tên hàm/chữ ký tương thích ngược cho `peer.py:461` (`0` dòng thêm vào `peer.py` `633/650` LOC!) và `test_peer_review_hardening.py`: thêm nhánh `is_copilot_model(candidate)` dùng `CCBA_PEER_COPILOT_FAILOVER_MAX_TURNS` (default `4`), log `[PEER-COPILOT-GUARD]` qua `stderr` + `append_live_progress_line`.
5. **[telemetry.py](../../../packages/ccba-harness/src/ccba_harness/telemetry.py) (`765` → `~767` LOC, trần `< 800`):**
   - Trong `_MODEL_FAMILY_RATE_CARDS` (`#L30-L42`): thêm `(("copilot-",), (0.0, 0.0, 0.0))` ngay sau local GPU và `(("o3", "o4", "gpt-5"), (2.00, 0.50, 8.00))` cho tham chiếu OpenAI reasoning khi kích hoạt sau.
6. **Unit tests & Tài liệu giao thức:**
   - Cập nhật đồng bộ assertions `fallback_models` / `Effective Chain` tại **4 tệp test**:
     - [test_peer.py](../../../packages/ccba-harness/tests/test_peer.py) (`#L1039-L1052`, `#L1073-L1077`, `#L1269-L1274`)
     - [test_peer_failover.py](../../../packages/ccba-harness/tests/test_peer_failover.py) (`#L19`, `#L289`, `#L1792`, `#L2321`, `#L2331-L2332`)
     - [test_peer_co_review.py](../../../packages/ccba-harness/tests/test_peer_co_review.py) (`#L594-L595`)
     - [test_peer_dispatch_cli.py](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py) (`#L564`, `#L628`, `#L701`, `#L777`)
   - Bổ sung unit tests mới: hồi quy `INSUFFICIENT_BALANCE` → `QUOTA_EXHAUSTED` cooldown; `filter_cross_provider_claude_fork` lọc `apikeyfun-claude-opus-5-5`; `apply_local_failover_turn_cap` kẹp `copilot-gpt-4-1` `max_turns <= 4`; `COND-NON-REASONING-FALLBACK` (`blocking: False`) + miễn `COND-DEGRADED-REASONING` cho `copilot-gpt-4-1` (giữ nguyên `blocking: True` cho reasoning models); rate card `copilot-gpt-4-1` == `$0.00` và `apikeyfun-claude-opus-5-5` == `(5.0, 0.5, 25.0)`.
   - Đồng bộ bảng chuỗi failover tại `.md/peer_exchange/PEER_HANDSHAKE.md`.

### Lớp 2 — Cấu Hình Host (ngoài repo Hub, chỉ làm sau `proceed`; **0** sửa `dgx-spark-toolkit`)

1. **`~/.grok/config.toml`:**
   - Thêm `extra_headers = { "X-No-Local-Fallback" = "true" }` vào `[model_providers.ai-gateway]` (nếu smoke test cho thấy Grok CLI không kế thừa từ provider xuống model thì gắn trực tiếp lên 4 block `[model.*]` cloud: `apikeyfun-claude-opus-5-5`, `gemini-4-carbon-high`, `gemini-4-hydrogen-xhigh`, `gemini-4-neon-xhigh`).
   - Khai báo `[model.apikeyfun-claude-opus-5-5]` (`model = "apikeyfun-claude-opus-5-5"`, `model_provider = "ai-gateway"`, `context_window = 200000`) và `[model.copilot-gpt-4-1]` (`model = "copilot-gpt-4-1"`, `model_provider = "ai-gateway"`, `context_window = 128000`).
   - *(Ghi chú server-side tùy chọn về sau: nếu cần cưỡng chế cho cả máy Spoke chưa đặt header, thêm `no_local_fallback: true` vào metadata LiteLLM virtual key tương ứng — `0` code.)*
2. **`~/.hermes/.env`:**
   - Gỡ bỏ dòng `OPENAI_API_KEY` bị trùng `LITELLM_API_KEY` (tránh lỗi `401` giả khi gọi `hermes --provider openai-api`).
3. **Không cần thay đổi `dgx-spark-toolkit` / `ai-gateway`:** `litellm_config.yaml` đã có sẵn `apikeyfun-claude-opus-5-5` và `copilot-gpt-4-*`, còn `PR #428` + `PR #429` (`d800a4a`) đang chạy live trên `ai-gateway`.

### Kiểm Chứng Bắt Buộc Sau Khi Triển Khai (Trước Merge)
- `.venv/bin/pytest packages/ccba-harness/tests/test_peer.py packages/ccba-harness/tests/test_peer_failover.py packages/ccba-harness/tests/test_peer_telemetry.py packages/ccba-harness/tests/test_peer_review_hardening.py packages/ccba-harness/tests/test_peer_co_review.py packages/ccba-harness/tests/test_peer_dispatch_cli.py`
- `.venv/bin/python -m ccba_harness verify-patch --preset ci`
- Smoke test live qua `:8090` + `ccba-harness peer-dispatch --dry-run`:
  - Xác nhận Grok CLI thực sự gửi `extra_headers` `X-No-Local-Fallback: true` cho `apikeyfun-claude-opus-5-5` và `gemini-4-*` (fail-fast không rơi ngầm sang `local-coder`, `local-coder` không bị cooldown).
  - Chạy `audit_direct` thực tế với `--model copilot-gpt-4-1` **trên working tree sạch (sau commit nhánh feature) hoặc nhúng đủ danh sách tệp sản xuất bị sửa vào prompt body** để tuân thủ `no_tools` coverage guard của `PR #1100` (`_door_evidence.py:356-399`, tránh `COND-PARTIAL-NO-TOOLS-REVIEW (blocking: true)`).
  - Xác nhận `same_family: false`, `COND-NON-REASONING-FALLBACK` (`blocking: False`), `cost_usd: 0.0`, `is_local_only_review() == False`, và `resolve_wasted_usage_model()` tính `$0.00` cho `copilot-gpt-4-1`.
- Post-Impl `code_review` (`resume_session_id: "new"`) qua `ccba-peer` tới `blocking == 0` + `ccba-harness door-triage --require-post-impl-review`.

---

## 4. Kết Quả Peer Plan Audit (`ccba-peer`)

### Pass 1 (`audit_plan`, `session_id: 50ecd4bb-e035-4f69-b1b3-0a20eb5f403a`, `qwen-local-primary [FALLBACK] [LOCAL]`, `$0.00`, `310.58s`, `reasoning_tokens: 560`) — `APPROVE_PLAN` (`0` blocking, `0` advisory, `risk_score: 2`)

- **Chuỗi failover thực tế khi gửi (`task-197` → `task-205`):**
  - `task-197` bị `[PEER-LOCAL-GUARD]` bỏ qua `qwen-local` do `target_files` gộp 3 file test (`366,110 B > 160,000 B`); sau khi thu gọn `target_files` về 5 file nguồn (`129,970 B`), `task-205` chạy thông.
  - `grok-4.7` (skipped, `402 Payment Required`), `claude-opus-5-5-high` (skipped, `503 no eligible accounts`), `gemini-4-carbon-high` (failed `QUOTA_EXHAUSTED` `429 all_deployments_in_cooldown`), `qwen-local` (`max_turns 9->4`, Turn 2 Auto-Synthesis hoàn tất).
  - *Ghi chú minh bạch:* Phiên Plan Audit này chạy trên `qwen-local-primary` (`[LOCAL]`) do cả 3 tầng cloud hiện cạn/cooldown; Post-Impl `code_review` sau khi triển khai PA1 sẽ kiểm chứng trực tiếp tuyến Cross-Family mới (`copilot-gpt-4-1` / `apikeyfun-peer-claude-opus`).

- **Đối soát `§20.3` đối với nội dung lập luận trong biên bản (`grok_pa1_cross_family_failover_plan.md`):**

| Mục trong biên bản | Nhận định của Auditor | Triage (`§20.3`) | Bằng chứng `file:line` thực tế |
| :--- | :--- | :--- | :--- |
| `Q1` (`resolve_verdict_model_flags`) | Nói hàm nằm trong `door_policy.py` | `[REBUT_WITH_EVIDENCE]` | Hàm nằm ở `_peer_failover_signals.py:556-584` (re-export tại `_peer_telemetry.py:15-17`); `door_policy.py:733` chỉ import `is_same_family_model`. Không đổi kế hoạch. |
| `Q1` / `Risk` (`is_local_model`) | Nói `copilot-gpt-4-1` khớp `_LOCAL_MODEL_PREFIXES` nên `is_local_model() == True` | `[REBUT_WITH_EVIDENCE]` | `_peer_refusal_guard.py:27-29` chỉ gồm `qwen-local, local-, rag-core, rag-light, qwen-3., qwen3., tier-local` → `is_local_model("copilot-gpt-4-1") == False`. Giữ đúng kế hoạch: thêm `is_copilot_model()` + nhánh riêng trong `apply_local_failover_turn_cap()`. |
| `Q4` (Rate card Opus) | Nói qua `_resolve_model_family()` → `"op"` → `($0.375/$0.15/$1.50)` | `[REBUT_WITH_EVIDENCE]` | `telemetry.py:45-55` dùng `any(tok in m_lower for tok in tokens)` theo thứ tự tuple; rate card `opus` tại `telemetry.py:40` là `(5.00, 0.50, 25.00)`. Giữ đúng kế hoạch. |
| `Q2` / `Q5` / `Checklist #3` | `apikeyfun-peer-claude-opus` miễn breaker; `_GUARDRAIL_DEFS` không có external caller | `[ADOPT_AS_IS]` | `custom_callbacks.py:639-645, 666-667` (tại baseline trước `PR #429`; hậu `PR #429` chuyển về `#L872-L873`, miễn theo tiền tố `apikeyfun-`); `grep` xác nhận `_GUARDRAIL_DEFS` chỉ dùng ở `_peer_telemetry.py:68, 105`. |

---

## 5. Lịch Sử Điều Chỉnh Hậu Phiên `225bd036` (`PR #1100` & `PR #428`/`#429`)

Trạng thái hiện tại: **`[COMPLETED — PR #1101 @ 50892fe1]`**. Bốn điều chỉnh đã được tích hợp sau khi đối soát Hub `main @ 36833cb3` (`PR #1100`) và `dgx-spark-toolkit` `master @ d800a4a` (`PR #428`, `PR #429`):

1. **Dùng thẳng `apikeyfun-claude-opus-5-5` + `X-No-Local-Fallback: "true"` (`~/.grok/config.toml`):** Cắt bỏ tạo alias `apikeyfun-peer-claude-opus`, bỏ sửa `litellm_config.yaml` / PR `dgx-spark-toolkit` / restart `ai-gateway`, đồng thời chặn silent local fallback cho cả APIKEY.FAN lẫn 3 model `gemini-4-*`.
2. **Bảo toàn trần `< 650` LOC của [_peer_failover_signals.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`648/650` → `~645/650`):** Bỏ sửa `_QUOTA_PATTERNS` (regex `#L33` đã khớp sẵn `INSUFFICIENT_BALANCE`, chỉ giữ test hồi quy) và đưa `from ._door_evidence import is_unrecovered_retry_gap, resolve_wasted_usage_model` lên đầu tệp trước khi thêm `"[PEER-COPILOT-GUARD]"`.
3. **Bổ sung 3 tệp test assertions `Effective Chain` / `fallback_models`:** Ngoài `test_peer.py`, cập nhật đồng bộ `test_peer_failover.py`, `test_peer_co_review.py`, `test_peer_dispatch_cli.py` và đưa cả `6` tệp vào lệnh `pytest` kiểm chứng.
4. **Ràng buộc `no_tools` coverage guard của `PR #1100` khi smoke-test:** Chạy `audit_direct --model copilot-gpt-4-1` trên working tree sạch hoặc nhúng đủ tệp sản xuất bị sửa vào prompt body; xác nhận thêm `is_local_only_review() == False`, `resolve_wasted_usage_model()` tính `$0.00`, và Grok CLI gửi `extra_headers` `X-No-Local-Fallback: true` thực tế.

---

## 6. Kết Quả Triển Khai & Nghiệm Thu Live (`PR #1101` @ `50892fe1`)

- **Merge & CI:** Squash-merged `PR #1101` lúc `2026-12-20T08:33:49Z` (`50892fe1e5c799b8135d4247a665ee9ca70db784`); **`8/8` CI checks PASS** (`Python 3.10/3.11/3.12`, `Deterministic Parity`, `Lint Markdown`, `Documentation Check`, `Security & Privacy Scan`, `PR Danger Triage & Verifier Gate` kèm `## Tradeoff Card (ADR-0067)` hợp lệ).
- **Kiểm định cục bộ:** `pytest` (7 tệp peer/door) **`200 passed in 3.66s`**; `verify-patch --preset ci` **`7/7 PASS`** (`21.8s`); `validate_docs.py --changed` exit `0`; `test_wiki_health_linter.py` **`9 passed`**; ngân sách LOC đạt chuẩn (`_peer_failover_signals.py: 647/650`, `peer.py: 633/650`, `door_policy.py: 795/800`, `_peer_telemetry.py: 786/800`, `telemetry.py: 767/800`, `_peer_refusal_guard.py: 693/800`, `_peer_profiles.py: 485/800`).
- **Post-Impl `code_review` (`ADR-0067`):** `ccaca665-8252-4562-bbfe-b9f1a92b1edf` (`local-coder [FALLBACK] [LOCAL]`) $\to$ **`APPROVE`**, Risk `2`, `0` blocking, `0` advisory; đã đối soát `§20.3` phản biện 1 nhận định prose nhỏ (`m == p` không thừa vì các nhánh còn lại kiểm tra hậu tố `-` / `.`). Log `ai-gateway` cùng lượt xác nhận `gemini-4-hydrogen-xhigh` lỗi `503`/`429` (`08:19:49`–`08:19:55` UTC) với **`0` hop sang `local-coder`**; gọi thẳng `local-coder` ngay sau đó (`08:20:07` UTC) trả **`200 OK`**.
- **Cấu hình host đã áp dụng (`0` sửa `dgx-spark-toolkit` / `ai-gateway`):**
  - `~/.grok/config.toml`: thêm `extra_headers = { "X-No-Local-Fallback" = "true" }` tại `[model_providers.ai-gateway]`, thêm `[model.apikeyfun-claude-opus-5-5]` và `[model.copilot-gpt-4-1]`.
  - `~/.hermes/.env`: gỡ dòng `OPENAI_API_KEY` trùng SHA-256 (`07cffd0bd76f`) với `LITELLM_API_KEY`.
- **2 Live Smoke Tests trên `main @ 50892fe1`:**
  1. `copilot-gpt-4-1` (`audit_direct`, `force: true`, session `3af93e51`): **`APPROVE`**, Risk `1`, `6.15s` (`4s` model turn), `cost_usd: 0.0`, `reasoning_tokens: 0`, `degraded_reasoning: False`, `conditions: {'COND-NON-REASONING-FALLBACK': False}`, `is_local_only_review: False`.
  2. `apikeyfun-claude-opus-5-5` (`audit_direct`, `force: true`, session `40957930`): fail-fast **`2s`** (`QUOTA_EXHAUSTED`, `403 INSUFFICIENT_BALANCE`), log `ai-gateway` xác nhận **`0` hop sang `local-coder`**, `local-coder` không bị cooldown.
