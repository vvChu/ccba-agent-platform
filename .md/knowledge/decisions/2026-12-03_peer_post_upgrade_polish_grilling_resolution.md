# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Chuẩn Hóa `gemini-4-neon-xhigh`, Local Gateway Fallback Guardrails & `peer-co-review --dry-run`

> **Ngày chốt:** `2026-12-03`  
> **Baseline:** `main @ e5e3142d` (sau `PR #971`–`#989` trên Hub)  
> **Biên lai ADR-0061:** `.venv/bin/ccba-platform find-seam --in peer_prompt --out peer_verdict --json` $\rightarrow$ khớp `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`), `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"`  
> **Trạng thái:** `IMPLEMENTED & VERIFIED — PR OPENED (fix/peer-neon-local-fallback-guardrail)`  
> **Báo cáo Peer Audit:**
> - **Pre-Impl Plan Audit (`audit_plan`):** Pass 1 (`88f63da8-4801-496d-b288-0278be006c7a`, `` `.md/peer_exchange/grok_peer_post_upgrade_polish_plan.md` ``) · Model: `gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]` · Verdict: **`APPROVE_PLAN`**, Risk Score: **`2`**, Blocking Conditions: **`0`** (`$0.4817`, `424.36s`, `6` model calls)
> - **Post-Impl Code Review (`code_review`, phiên mới):** `1ef7aa40-29a6-4afd-bc15-4cb79905a38c` (`` `.md/peer_exchange/grok_peer_neon_local_fallback_impl_review.md` ``) · Model: `gemini-4-hydrogen-xhigh [FALLBACK] [SAME-FAMILY]` · Verdict: **`APPROVE`**, Risk Score: **`1`**, Blocking Conditions: **`0`** (`$0.5272`, `127.2s`, `8` model calls)

---

## 1. Bước 0 — Tiền Khởi Động (`in-your-own-words`, `sharpen`, Outside Check)

- **Diễn giải lại bằng lời của Agent (`in-your-own-words`):** Xử lý dứt điểm 3 điểm lệch phát hiện khi kiểm tra luồng tương tác **Antigravity ⟷ Grok** hậu nâng cấp (`PR #971`–`#983`): (`1`) thay thế model `gemini-38-flash` (đã bị Google ngừng cung cấp) bằng `gemini-4-neon-xhigh` trong `ccba-harness` và chuẩn hóa nhận diện `rag-core` (Qwen 3.6 35B local, `$0.00`) + đánh giá `same_family_fallback` / `COND-UNEXPECTED-LOCAL-FALLBACK` theo **model thực thi thực tế** (`telemetry.primary_model`); (`2`) hiển thị `Active Cooldowns` và `Effective Chain` trên `peer-co-review --dry-run`; (`3`) đồng bộ tài liệu `signoff_diff` và bảng profile trong `execution_coordination_guardrails.md` & `` `PEER_HANDSHAKE.md` ``.
- **Dữ kiện thực tế đã xác minh (`facts`):**
  - Trong phiên `53b38401` (`PR #988`, `audit_direct`), Grok CLI gửi `gemini-3.8-flash-high` sang AI Gateway `:8090`, nhưng LiteLLM kích hoạt fallback nội bộ `{"gemini-3.8-flash-high": ["rag-core"]}`, trả về `primaryModelId: "rag-core"` (Qwen 3.6 35B local trên DGX Spark).
  - Do [`telemetry.py#L30-L37`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L30-L37) và [`_peer_failover.py#L44-L58`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L44-L58) chưa nhận diện `rag-core` là local GPU, phiên `53b38401` bị tính nhầm `$0.0281` và gắn nhầm `COND-SAME-FAMILY-REVIEW` dù được review bởi Qwen 35B (khác họ Gemini).
  - [`_print_co_review_dry_run`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L471-L502) hiện chỉ in `spec["model"]` thay vì chuỗi lọc qua `_resolve_dry_run_chain_and_lines`.
  - [`execution_coordination_guardrails.md#L143`](../../../docs/rules/execution_coordination_guardrails.md#L143) liệt kê thiếu `gemini-4-carbon-high` trong chuỗi `signoff_diff` so với SSOT [`_peer_watchdog.py#L314-L322`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L314-L322).
- **Outside Check (`exit 0` & replay thực nghiệm):**
  1. Replay payload `usage.json` phiên `53b38401` (`primaryModelId: "rag-core"`): xác nhận `cost_usd == 0.0`, `is_local_model("rag-core") is True`, không gắn `COND-SAME-FAMILY-REVIEW` khi `allow_local=True`, và gắn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking=True)` khi `allow_local=False`.
  2. Gọi live `ccba-peer:peer_co_review` (`dry_run=true`) đối chiếu `~/.grok/.ccba_quota_cooldown.json`: hiển thị đúng model đầu chuỗi hiệu lực, `Active Cooldowns`, và `Effective Chain` theo từng profile.
  3. `.venv/bin/python -m pytest packages/ccba-harness/tests/ -k "peer or telemetry"`, `.venv/bin/python -m ccba_harness verify-patch --preset code --target packages/ccba-harness`, `.venv/bin/python scripts/governance/wiki_health_linter.py`, và `.venv/bin/python scripts/validate_docs.py . --changed` đều đạt `exit 0`.

### `ADR-0067` Tradeoff Card (`ONE_WAY_DOOR`: `PEER_FAILOVER` & Hub Guardrails)
- **Core Invariant:** Đánh giá chi phí (`$0.00` cho local GPU), nhãn `same_family_fallback`, và chốt chặn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking: true)` luôn căn cứ theo **model thực tế phản hồi** (`telemetry.primary_model` khi khác `"unknown"`, ngược lại dùng `candidate_model`), đồng thời mọi runtime profile trong `ccba-harness` bỏ model đã ngừng `gemini-38-flash` sang `gemini-4-neon-xhigh`.
- **Invalidation Condition:** Nếu AI Gateway (`dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml`) gỡ bỏ rule fallback `-> rag-core` hoặc Google khôi phục `gemini-3.8-flash*`, có thể cập nhật lại `PROFILE_SPECS` / `_LOCAL_MODEL_PREFIXES` mà không thay đổi schema `PeerVerdictBlock` hay hợp đồng CLI.
- **Git Hunk Reference:** [`_peer_watchdog.py#L73-L77`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L73-L77), [`_peer_watchdog.py#L217-L222`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L217-L222), [`peer.py#L327-L349`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L327-L349).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3` — User xác nhận `"đồng ý"` `3/3`)

### `Q1` — Cô Lập Phạm Vi Tại `ccba-agent-platform` & Chuẩn Hóa Nhận Diện Theo Model Thực Thi (`Đồng ý`)
- Không sửa cấu hình fallback của AI Gateway `:8090` bên `dgx-spark-toolkit` để bảo toàn lưới cứu hộ cho các dịch vụ RAG/OCR khác.
- Mở rộng danh mục local DGX trong [`telemetry.py#L30-L37`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L30-L37) (`# ccba:allow-raw-model` trên `_MODEL_FAMILY_RATE_CARDS` bổ sung `"rag-core"`, `"rag-light"`, `"qwen-3."`, `"qwen3."`, `"tier-local"` với giá `(0.0, 0.0, 0.0)`, và `"argon"` vào nhóm `("carbon", "hydrogen", "neon", "argon")`) và [`_peer_failover.py#L44-L53`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L44-L53) (`_LOCAL_MODEL_PREFIXES`).
- Tính `effective_is_fb` và `same_family_fallback` sau khi có `telemetry.primary_model` tại [`peer.py#L327-L349`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L327-L349) thông qua helper `resolve_verdict_model_flags(...)` đặt tại [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) nhằm giữ hàm dưới trần `50` dòng (`RULE-2.20`) và `peer.py < 650` LOC.

### `Q2` — Thay `gemini-38-flash` Bằng `gemini-4-neon-xhigh` & Tách Đợt Dọn Dẹp `ccba-ai` (`Đồng ý`)
- Thay toàn bộ 3 vị trí runtime dùng `"gemini-38-flash"` trong [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`TIER_DEFAULT_MODELS["gateway"]` tại L75, `patch_fast` tại L219–L220, `audit_direct` tại L278) sang `"gemini-4-neon-xhigh"`, đồng bộ các test liên quan trong [`test_peer.py#L712-L715`](../../../packages/ccba-harness/tests/test_peer.py#L712-L715) & [`test_peer.py#L1070-L1090`](../../../packages/ccba-harness/tests/test_peer.py#L1070-L1090).
- Tách việc dọn dẹp `gemini-3.8-flash*` trên `packages/ccba-ai` (chịu khóa `covered_sha256` của `verify-ccba-ai`) và `dgx-spark-toolkit` sang đợt/PR độc lập theo `ADR-0067`.

### `Q3` — Rào Chắn `COND-UNEXPECTED-LOCAL-FALLBACK`, `peer-co-review --dry-run` & Đồng Bộ Tài Liệu (`Đồng ý`)
- **Fail-Closed Local Guardrail:** Xác định `allow_local = any(is_local_model(m) for m in cands)` tại `_run_failover_with_mirror` và truyền `allow_local`, `primary_model`, `explicit_model` qua bản sao `opts` (`_build_synthesis_opts` tự giữ nguyên cho Auto-Synthesis, lọc bỏ ở `cmd_kw` trong `_execute_candidate_once` để bảo toàn chữ ký `_dispatch_grok_candidate`). Khi `(not allow_local) and is_local_model(actual_model)` (như `deep_spec_audit`, prompt `> 40 KB` / resume `> 18K` tokens, hoặc chỉ định tường minh `-m gemini-4-neon-xhigh` nhưng Gateway tự đẩy xuống `rag-core`), giữ biên bản trên đĩa và gắn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking: true)` tại [`_peer_telemetry.py#L65-L105`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L65-L105).
- **`peer-co-review --dry-run`:** Nâng cấp [`_print_co_review_dry_run`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L471-L502) dùng `PROFILE_SPECS.get(p, DEFAULT_GROK_SPEC)` và tái sử dụng `_resolve_dry_run_chain_and_lines` theo từng profile (với `eff_resume` lấy tường minh từ `envelope.resume_session_id`), in model đầu chuỗi hiệu lực + `Active Cooldowns` / `Size-Guard Dropped` (khử trùng lặp) + `Effective Chain (<profile>)`.
- **Doc Sync:** Cập nhật `` `.md/peer_exchange/PEER_HANDSHAKE.md` `` và [`docs/rules/execution_coordination_guardrails.md#L139-L162`](../../../docs/rules/execution_coordination_guardrails.md#L139-L162) (thêm `gemini-4-carbon-high` cho `signoff_diff`, thay `gemini-38-flash` $\to$ `gemini-4-neon-xhigh`, ghi ngắn gọn `COND-UNEXPECTED-LOCAL-FALLBACK` & `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS=18000`).

---

## 3. Kế Hoạch Triển Khai Atomic Micro-PR (`ADR-0067`)

| Hạng Mục / PR | Phạm Vi Tệp | Thay Đổi Chính | Cổng Kiểm Định |
|---|---|---|---|
| **PR-1 (`fix/peer-neon-local-fallback-guardrail`)** | `packages/ccba-harness/src/ccba_harness/{_peer_watchdog.py,telemetry.py,_peer_failover.py,_peer_telemetry.py,peer.py,cli/commands/peer.py}`, `packages/ccba-harness/tests/{test_peer.py,test_peer_failover.py,test_peer_telemetry.py,test_peer_co_review.py,test_telemetry.py}`, `docs/rules/execution_coordination_guardrails.md`, `` `.md/peer_exchange/PEER_HANDSHAKE.md` `` | Thay `gemini-38-flash` $\to$ `gemini-4-neon-xhigh`; mở rộng local GPU prefixes (`rag-core`, `qwen-3.`, ...); đánh giá `same_family_fallback` & `COND-UNEXPECTED-LOCAL-FALLBACK (blocking=True)` theo `actual_model` qua `opts`; hiển thị cooldown & effective chain trên `peer-co-review --dry-run`; giữ mọi peer split module `< 650` LOC, mọi module `<= 800` LOC, mọi hàm `<= 50` LOC. | `pytest packages/ccba-harness/tests/ -k "peer or telemetry"`, `verify-patch --preset code --target packages/ccba-harness`, `validate_docs.py . --changed`, `door-triage --enforce-tradeoff-card`, live `peer_co_review --dry-run`. |
| **Wave-2 (Tách riêng theo `ADR-0067`)** | `packages/ccba-ai/**`, `packages/ccba-harness/.agents/skills/verify-ccba-ai/**`, `dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml` | Dọn dẹp `gemini-3.8-flash*` còn lại ngoài `ccba-harness` và cập nhật `covered_sha256` của `verify-ccba-ai`. | Triển khai ở phiên/issue độc lập sau khi PR-1 hợp nhất. |

---

## 4. Nhật Ký Peer Plan Audit (Pre-Impl Gate — `ADR-0067`)

- **Pass 1 (`audit_plan`):** `session_id: 88f63da8-4801-496d-b288-0278be006c7a` · Model: `gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]` · Verdict: **`APPROVE_PLAN`** · Risk Score: **`2`** · Blocking Conditions: **`0`** · Chi phí ước lượng: `$0.4817` (`424.36s`, `6` model calls).
- **Đối soát & Tiếp thu điều kiện (`100%` `[ADOPT_AS_IS]`):**

| ID | Nội dung trọng yếu | Trạng thái Triage | Neo `file:line` đã xác minh |
|---|---|---|---|
| **`COND-01`** | Tính `allow_local = any(is_local_model(m) for m in cands)` (bỏ `explicit_model or ...` để vẫn bắt silent reroute khi truyền `-m gemini-4-neon-xhigh`) và truyền `allow_local`, `primary_model`, `explicit_model` qua `opts` lọc ở `cmd_kw` để giữ nguyên chữ ký `_dispatch_grok_candidate` & hỗ trợ Auto-Synthesis | `[ADOPT_AS_IS]` (`blocking: false`) | [`_peer_failover.py#L278-L296`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L278-L296), [`_peer_watchdog.py#L553-L562`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L553-L562), [`peer.py#L459-L461`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L459-L461) |
| **`COND-02`** | Thêm `# ccba:allow-raw-model` trên `_MODEL_FAMILY_RATE_CARDS` (`telemetry.py:30`) khi thêm `"qwen-3."`, gom nhánh `_enforce_single_verdict_guardrails` (`41` LOC) thành vòng lặp tuple dưới trần `<= 50` LOC, và giữ `_peer_failover.py < 650` LOC | `[ADOPT_AS_IS]` (`blocking: false`) | [`_parameter_cleanliness.py#L38-L41`](../../../packages/ccba-harness/src/ccba_harness/_parameter_cleanliness.py#L38-L41), [`telemetry.py#L30-L37`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L30-L37), [`_peer_telemetry.py#L65-L105`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L65-L105), [`peer_gate.py#L279`](../../../packages/ccba-harness/src/ccba_harness/peer_gate.py#L279) |
| **`COND-03`** | Dùng `PROFILE_SPECS.get(p, DEFAULT_GROK_SPEC)` trong `_print_co_review_dry_run` và chỉ lấy `eff_resume` từ `envelope.resume_session_id` tường minh để khớp runtime `TemporaryDirectory` của `orchestrate_peer_co_review` | `[ADOPT_AS_IS]` (`blocking: false`) | [`cli/commands/peer.py#L486-L502`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L486-L502), [`_peer_watchdog.py#L716`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L716), [`_peer_co_review.py#L309-L317`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L309-L317) |
| **`COND-04`** | Khống chế mọi dải dòng `Git Hunk Reference` trong Tradeoff Card của PR `<= 30` dòng (`#L73-L77`, `#L217-L222`, `#L327-L349`) để vượt qua `backpressure._validate_git_hunk` | `[ADOPT_AS_IS]` (`blocking: false`) | [`backpressure.py#L99-L121`](../../../packages/ccba-harness/src/ccba_harness/backpressure.py#L99-L121) |
| **`COND-SAME-FAMILY-REVIEW`** | Ghi nhận phiên thẩm định kế hoạch chạy trên Gemini fallback cùng họ | `INFO` (`blocking: false`) | — |

---
*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*

*Nội dung này được tạo bởi AI Agent và cần được xem xét bởi chuyên gia pháp lý và kỹ thuật trước khi áp dụng.*
