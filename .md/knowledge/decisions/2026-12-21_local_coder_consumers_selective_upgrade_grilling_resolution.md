# Quyết Định `/ccba-grilling` (`Q1`–`Q3`) — Nâng Cấp Chọn Lọc Consumer Tầng Trên Hậu `128K + MTP k=2 + FLASHINFER + FP8`

> **Ngày chốt:** 2026-12-21  
> **Trạng thái:** `[COMPLETED — dgx-spark-toolkit PR #442 @ 848638fa + PR #443 @ 7895354 (mirror v2.0.1) + Hub PR #1112 @ 93bb3129]`  
> **Cổng bàn giao:** Tách `2` micro-PR độc lập theo `ADR-0067` (`PR-A` trên `dgx-spark-toolkit` `PRIVATE` là `ONE_WAY_DOOR`, bắt buộc Post-Impl `code_review` + `Tradeoff Card`; `PR-B` trên Hub `ccba-agent-platform`).  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`  
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Tóm Tắt Double-Pass Adversarial Review (Vòng 1 + Vòng 2)

| Hạng mục | Phân loại | Bằng chứng thực đo & Phản biện Vòng 2 | Giá trị | Độ phức tạp | Rủi ro | KISS |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **`antigravity-bridge`** (`config.json`, `config.example.json`, `profiles/{spark-litellm,ibst-trial}.json`) | **Nâng cấp ngay (PR-A)** | `96000`/`67000` → `128000`/`88000`: `88K + 13K = 101K <= 102K`, `operatingHeadroom = 28,112 >= 16,384`, `maxTokens = 88K + 40K = 128,000` khớp `1:1` với `contextWindow`. Giữ `plugin.json` `v2.0.0`, xác minh `pack:team` cục bộ, hoãn `publish:team`. | Cao | Thấp | Thấp | Đạt |
| **`custom_callbacks.py` (`LOCAL_MAX_INPUT_TOKENS`)** | **Nâng cấp theo lựa chọn User Q1 (PR-A)** | `24000 → 40000` để cứu request fallback `72–120 KB` từ `ccba-ai`/`rag-service`/`open-webui`/IDE khi `:8045` sập (`56×` concurrency @ `2.26M` KV tokens, `84,272` output headroom, `~11–12s` cold prefill; ghi nhận `19,512` dòng log `ai-gateway` có `0` hit `24000`). Đánh đổi: hàng đợi cold prefill dài hơn khi outage diện rộng. | Trung bình | Thấp | Trung bình | Chọn thay thế |
| **`DEFAULT_LOCAL_RESUME_MAX_TOKENS`** (`_peer_refusal_guard.py:25`) | **Nâng cấp ngay (PR-B)** | `[đo thực tế]` (`turns[-1]` exact): `18,000` chặn `84/113` (`74.3%`) phiên local (cả Ca B `18,356` & Ca A `30,875`), làm mất KV-cache `63.7%–97.5%`. Nâng lên `56_000` mở `102/113` (`90.3%`, `100%` hậu PR #438/#440), vẫn chặn `228/276` (`82.6%`) phiên cloud, đệm `22.2K` dưới `auto_compact 78.2K` (bọc `22/23` delta local `max=+22,241`). `0` LOC tăng thêm (`693/800`). | Rất cao | Rất thấp | Rất thấp | Đạt |
| **Drift tài liệu** (`CLIENT_INTEGRATION_GUIDE.md`, `PEER_HANDSHAKE.md`, `execution_coordination_guardrails.md`, `session_learnings.md`) | **Đồng bộ doc (PR-A/PR-B)** | Thay `98,304 → 131,072`, `T=0.6 →` tách `local-coder` (`T=0.4`, `top_p=0.90`, `pp=0.8`, `bud=4608`) vs `qwen-local-primary` (`T=0.6`, `bud=8192`), `fallback 40,000`; `18000 → 56000` kèm ghi chú `--max-turns 4` khi test tường minh `--model local-coder`. | Trung bình | Rất thấp | Rất thấp | Đạt |
| **`TARGET_FILES_MAX_BYTES = 160_000`**, **`PROMPT_MAX_BYTES = 40_960`**, **`FAILOVER_MAX_TURNS = 4`** (`is_fallback=False`) | **Giữ nguyên (KISS)** | Ca A `target_files=134,315 B <= 160 KB` (nới sẽ chạm `auto_compact`); chỉ `3/304` (`1.0%`) prompt `> 40 KB`; `is_fallback=False` là escape hatch có test khóa tại `test_peer_review_hardening.py:943`. | Thấp | Thấp | Trung bình | Giữ |
| **`local-instruct max_tokens: 4096`**, **`rag-service`**, **`ccba-ai`**, **`mdconverter`** | **Loại bỏ (`0` nút thắt)** | `rag-service` chạy `max_tokens=8192` / `APPENDIX_EXPANSION_MAX_CHARS=6500`; `ccba-ai` không hardcode trần context; `mdconverter` `65536` là output OCR Gemini và buffer hash `64KB`. | `0` | — | — | Loại |

---

## 2. Biên Bản Quyết Định `/ccba-grilling` (`Q1`–`Q3`)

| Câu hỏi | Lựa chọn đã chốt | Ghi chú |
| :--- | :--- | :--- |
| **Q1 — Phạm vi 2 micro-PR** | **Phương án thay thế** | Chốt `PR-A` (`antigravity-bridge` + `LOCAL_MAX_INPUT_TOKENS: 24000 → 40000` + `CLIENT_INTEGRATION_GUIDE.md`) và `PR-B` (`DEFAULT_LOCAL_RESUME_MAX_TOKENS` + doc drift); cắt bỏ `rag-service`, `ccba-ai`, `mdconverter`, `local-instruct`, `3/4` hằng số peer guard. |
| **Q2 — Ngưỡng `antigravity-bridge` & mirror** | **Phương án đề xuất (`Đồng ý`)** | `contextWindow: 128000`, `maxInputTokens: 88000` trên cả 4 tệp cấu hình; giữ `plugin.json` `version: "2.0.0"`, chạy `pack:team` + `agy plugin validate --strict` cục bộ, hoãn `publish:team` sang đợt phát hành riêng. |
| **Q3 — Ngưỡng `DEFAULT_LOCAL_RESUME_MAX_TOKENS`** | **Phương án đề xuất (`Đồng ý`)** | `56_000` (ưu tiên đệm `22.2K` chống `auto_compact` hơn `64_000` chỉ còn `14.2K < p75 delta +14,589`; `6/7` phiên trong `(56K, 64K]` là di sản cũ tháng `10/2026`). |

---

## 3. Đặc Tả Triển Khai, Rollback & Outside Check

### 3.1. PR-A (`dgx-spark-toolkit`, `ONE_WAY_DOOR` `PRIVATE`, micro-PR)
1. `services/antigravity-bridge/`: nâng `local-coder` lên `contextWindow: 128000`, `maxInputTokens: 88000` tại `config.json:47-48`, `config.example.json:47-48`, `profiles/spark-litellm.json:21-22`, `profiles/ibst-trial.json:21-22`. Cập nhật `test/cloudcode.test.mjs:142-144` (`107000 → 128000`) và `test/phase3-plugin.test.mjs:371` (`67000 → 88000`). Giữ `plugin.json` `v2.0.0`.
2. `scripts/_chatops_agy_bridge.py:59-72` *(tiếp thu `CHATOPS-CATALOG-96000`)*: đồng bộ `contextWindow: 128000` + `maxInputTokens: 88000` cho entry `local-coder` trong `AGY_BRIDGE_CATALOG` (tránh `toggle_agy_bridge_model` dòng `134` ghi đè hồi quy vào `config.json`).
3. `services/ai-gateway/custom_callbacks.py:164`: đổi `LOCAL_MAX_INPUT_TOKENS = 40000`. Cập nhật `tests/test_gateway_fallback_tiering.py` (`L917-L950`, `L1349-L1391`, `L1870-L1881`: `24000 → 40000`, `75000 → 123000` bytes; thêm boundary check đặt trên message `content` / responses `input` không kèm `tools` wrapper: `120,000 B` = `40,000` PASS fallback, `120,003 B` = `40,001` FAIL `400`).
4. Doc drift: `services/ai-gateway/CLIENT_INTEGRATION_GUIDE.md:41-42`, `docs/ARCHITECTURE.md:107`, và `.md/knowledge/session_learnings.md:25,79` (`RULE-1.41`, `RULE-5.20` — tiếp thu `SPOKE-DOC-24K-98304`).
5. **Rollout & Rollback:** `npm run reload` trên live bridge `:24181` + `docker compose up -d --wait --force-recreate ai-gateway`. Rollback: `git revert` commit (hoặc khôi phục `96000`/`67000` + reload và `24000` + recreate `ai-gateway`).
6. **Outside Checks & Cổng Merge:** `pytest tests/test_gateway_fallback_tiering.py tests/test_doc_ssot_parity.py -q`, `node --test services/antigravity-bridge/test/*.test.mjs`, `npm run pack:team`, `agy plugin validate ... --strict`, probe live `countTokens` `:24181` & health `:8090`, Post-Impl `code_review` (phiên gốc mới `resume_session_id: "new"`), `ccba-harness door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --enforce-tradeoff-card`, GitHub CI `6/6`.

### 3.2. PR-B (`ccba-agent-platform` Hub, micro-PR)
1. `packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py:25`: đổi `DEFAULT_LOCAL_RESUME_MAX_TOKENS = 56_000` (`0` LOC tăng thêm, giữ `693/800`).
2. `packages/ccba-harness/tests/test_peer_failover.py:1963-1991`: cập nhật comment và thêm boundary tests (`30_875` Ca A & `56_000` giữ `local-coder`; `56_001` lọc `local-coder`).
3. Doc drift: `.md/peer_exchange/PEER_HANDSHAKE.md:67`, `docs/rules/execution_coordination_guardrails.md:141` (`18000 → 56000`, nêu rõ `auto_compact 78.2K` / direct `102K` và lưu ý `--max-turns 4` khi test tường minh `--model local-coder`), và `.md/knowledge/session_learnings.md:47` (`RULE-4.20`: `resume<=18k → resume<=56k`, giữ `<= 10KB`).
4. **Rollout & Rollback:** Rollback qua `git revert` (hoặc runtime env `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS=18000`).
5. **Outside Checks:** `python -m ccba_harness verify-patch --preset ci`, `pytest packages/ccba-harness/tests/test_peer_failover.py -q`, `ccba-harness peer-dispatch --dry-run --profile signoff_diff --resume 9897d0ff`.

---

## 4. Pre-Impl Peer Plan Audit (`grok-4.7-build`)

- **Session ID:** `58bbbb83-1ef0-410a-ba0d-c2d0a875b611` (`audit_plan`, `\$0.5313`, `247.4s`, `degraded_reasoning: false`, auto-synthesis turn 2).
- **Verdict:** **`APPROVE_WITH_CONDITIONS`** | `risk_score: 2` | **`0` blocking** | `4` advisory.

### Đối Soát 3-Way Triage (`[TRIAGE-GATE §20.3]`)

| ID | Mức | Disposition | Bằng chứng mã nguồn & Hành động |
| :--- | :--- | :--- | :--- |
| `CHATOPS-CATALOG-96000` | `advisory` | `[ADOPT_AS_IS]` | `dgx-spark-toolkit/scripts/_chatops_agy_bridge.py:59-72,134`: `toggle_agy_bridge_model()` chạy `models.append(dict(_CATALOG_BY_ID[target]))` ghi thẳng vào `config.json`. Đã đưa đồng bộ `contextWindow: 128000`, `maxInputTokens: 88000` vào mục `3.1` của PR-A (fixture `tests/chatops/test_antigravity_and_bridge.py:703` giữ nguyên). |
| `SPOKE-DOC-24K-98304` | `advisory` | `[ADOPT_AS_IS]` | `dgx-spark-toolkit/docs/ARCHITECTURE.md:107` còn `96k / 98304` (`0.75`) và Spoke `.md/knowledge/session_learnings.md:25,79` (`RULE-1.41`, `RULE-5.20`) còn `fb24K` / `LOCAL_MAX_INPUT=24000`. Đã đưa vào mục `3.1` của PR-A. |
| `FALLBACK-40K-KV` | `advisory` | `[ADOPT_ADAPTED]` | Xác nhận `custom_callbacks.py:1363-1369` cho headroom `84,272` tại `40,000` (`local-coder` `16384`, `local-instruct` `4096` không bị kẹp). Ghi nhận `docker-compose.yml:571` (`--max-num-seqs 64 × 40K = 2.56M > 2.26M`) giới hạn ở `~56` request `40K` đồng thời — chấp nhận vận hành, không đụng `docker-compose.yml`. Áp dụng ghi chú boundary test trên `content`/`input` không kèm `tools` wrapper (`custom_callbacks.py:274-298,1419`). |
| `PRB-AVG-AND-DIRECT` | `advisory` | `[ADOPT_AS_IS]` | `_peer_failover.py:470-482` tính trung bình lượt cuối nên `56,000 + max delta 22,241 = 78,241` chạm sát `78.2K`. Giữ nguyên điều phối `local-coder` đi đường direct (`102K`, không qua fallback hop `40K`) và ghi rõ trong `PEER_HANDSHAKE.md:67` & `execution_coordination_guardrails.md:141`. |

> **Trạng thái cổng:** `0` blocking — đã hoàn tất triển khai, CI xanh, merge và rollout live (xem Mục `5` bên dưới).

---

## 5. Kết Quả Triển Khai, Rollout Live & Đóng Vòng Advisory Follow-Up

| PR / Release | Repo & SHA | Kiểm định & CI | Post-Impl Review (`grok-4.7-build`) | Rollout / Release Live |
| :--- | :--- | :--- | :--- | :--- |
| **PR #442** | `vvChu/dgx-spark-toolkit` @ `848638fa` | `pytest` `133 passed`, `pack:team` `29` files (`findings: []`), **`6/6` CI PASS** | `58eb2592` (`APPROVE_WITH_CONDITIONS`, `0` blk, `2` adv); `door-triage` `valid: true` | `ai-gateway` recreated (`Status=healthy`, **`40000 102000 131072`**); `antigravity-bridge` `SIGHUP` hot-reload (`models=12`). |
| **PR #1112** | `vvChu/ccba-agent-platform` @ `93bb3129` | `pytest` `59 passed`, `verify-patch --preset ci` `7/7`, **`8/8` CI PASS** | `50b6aa46` (`APPROVE_WITH_CONDITIONS`, `0` blk, `2` adv) | Live dry-run `peer-dispatch --dry-run --profile signoff_diff --resume 9897d0ff`: giữ **`local-coder`** trong `Fallback Chain`. |
| **PR #443** *(Follow-Up)* | `vvChu/dgx-spark-toolkit` @ `7895354` | `pytest` `133 passed` (kèm parity `AGY_BRIDGE_CATALOG == config.json`), `node` `15/15`, **`6/6` CI PASS** | `91a2f683` (`APPROVE_WITH_CONDITIONS`, `0` blk, `3` adv); `door-triage` `valid: true` | Đồng bộ `local-coder` (`5` cờ) + `claude-sonnet-5-5` (`high`) + `copy.deepcopy()`, `README.md:72,103,168`, bump `v2.0.1`. |
| **Mirror `v2.0.1`** | `vvChu/antigravity-model-bridge` @ `583d976` | `publish:team` (`validated: true`, `29` files, `329,449 B`) | — | Tag `v2.0.1` (`sha256: d74b8cbcf49fd90a0418ecdeac95e76550a43ee3eaf91423490f0e35156b4d4b`), kèm `SHA256SUMS.txt`. |

- **PR-F2 (Hub closeout):** sửa `2` docstring `"18K → 56K"` (`test_peer_failover.py:1922`, `test_peer_dispatch_cli.py:736`) và đóng trạng thái biên bản tại `index.md` / `log.md`.
- **Ghi chú advisory nhỏ không chặn từ `91a2f683` (tùy chọn về sau):** `COND-CATALOG-ONEWAY` (7 model mở rộng trong `config.json` ngoài 5 mục ChatOps), `COND-DEEPCOPY-REGRESSION` (test mutate nested `effortSampling` rồi re-enable `local-coder`), và `COND-README-CONTAINER-NAME` (`dgx-vllm-qwen36b-35b` vs `qwen36b`).
