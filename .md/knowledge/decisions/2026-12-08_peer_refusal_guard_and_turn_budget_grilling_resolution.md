# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Consecutive `MODEL_REFUSAL` Guard & Ephemeral Turn-Budget Trailer

> **Ngày chốt:** `2026-12-08`  
> **Baseline:** `main @ f2d30198` (sau `PR #1035`)  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/governance/compile_catalog.py --in markdown --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` $\rightarrow$ tách leaf module [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) giữ trần `< 650` LOC trên `_peer_failover.py` & `peer.py`.  
> **Trạng thái:** `IN_PR` (cập nhật commit + PR sau post-impl `code_review`)  
> **Báo cáo Peer Plan Audit (`gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]`):**
> - **Pass 1 (`audit_plan`):** `e08a9080-5b28-4831-aca8-31ce7dbdf156` · Verdict: **`REVISE_PLAN`**, Risk: **`3`**, Blocking: **`3`** (`COND-01`..`COND-03`), Advisory: **`2`** (`COND-04`..`COND-05`) · `379.72s`, `\$0.4418`
> - **Pass 2 (`signoff_diff`, `--fork-session`):** `48d66fae-733a-4577-bf8a-8b15646f12c8` · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk: **`2`**, Blocking: **`1`** (`COND-P2-01`), Advisory: **`2`** (`COND-P2-02`, `COND-SAME-FAMILY-REVIEW`) · `144.23s`, `\$0.2211`
> - **Pass 3 (`signoff_diff`, `--fork-session`):** `0da727f4-0a3a-4240-b7a3-975228e4ffb1` · Verdict: **`APPROVE_PLAN`**, Risk: **`1`**, Blocking: **`0`** · `20.06s`, `\$0.0574`
> - **Post-Impl `code_review` (`gemini-4-hydrogen-xhigh [FALLBACK] [SAME-FAMILY]`):** `b01c628c-0256-428c-8c41-33934ee67a59` · Verdict: **`APPROVE`**, Risk: **`1`**, Blocking: **`0`**, Advisory: `COND-SAME-FAMILY-REVIEW` · `100.12s`, `\$0.4198` (`897/897` harness+guardrails pytest, `7/7` `verify-patch --preset ci`, `8/8` `peer-gate`)

---

## 1. Dữ Kiện Thực Tế & Phân Tích Nguyên Nhân Gốc

- **Part A (`claude-opus-5-5-high` `MODEL_REFUSAL` spikes trên `:8045`):** Theo `~/.antigravity_tools/proxy_logs.db` và `~/.grok/sessions/`, từ `2026-12-06 14:44 ICT`, tỷ lệ `refusal` trên `claude-opus-5-5-high` tăng từ `1.8%` (`1/57`) lên `50.0%` (`15/30`: HTTP `200` `/v1/responses` chỉ có `thinking`, `0 content`, `0 tool_calls`), kèm `7/17` `429 Gateway Scheduling Limited` ngày `2026-12-08`. PR #1031 chỉ failover mà không cooldown khiến mỗi lượt retry tốn `10–30s`.
- **Part B (Tỷ lệ Auto-Synthesis cao trên các profile bị giới hạn `max_turns`):** Khảo sát 91 phiên hoàn tất từ 01/12 cho thấy `claude-opus-5-5-high` `20.0%` Auto-Synthesis (`+109%` input), `gemini-4-carbon-high` `41.7%` (`+63%`), `gemini-4-hydrogen-xhigh` `44.4%`, `grok-4.7` `84.6%` (`+62%`), vì prompt không hiển thị `max_turns` thực tế còn `BOUNDED_TOOL_BUDGET_PROMPT` lại quảng cáo cơ chế 2-pha `Explore-Then-Synthesize`.

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3`)

- **`Q1` (Consecutive `MODEL_REFUSAL` Guard):** Strike 1 chỉ failover không ghi cooldown (bảo toàn PR #1031); $\ge 2$ strike liên tiếp trong `30m` (`1800s`, lưu tại `~/.grok/.ccba_refusal_strikes.json`) kích hoạt cooldown ngắn `15m` (`900s`) qua `record_quota_cooldown(..., ttl_override=900.0)` rồi xóa strike; dispatch thành công tự xóa strike via `clear_model_refusals(cand)`.
- **`Q2` (Ephemeral Turn-Budget Trailer):** Giữ nguyên `max_turns` của `PROFILE_SPECS` (`audit_plan=9`, `code_review`/`arch_audit`/`signoff_diff=8`, `deep_spec_audit=25`) và giữ `peer.py:541` Auto-Synthesis như lưới an toàn dự phòng (gỡ hứa hẹn `Explore-Then-Synthesize` khỏi `BOUNDED_TOOL_BUDGET_PROMPT`). Giữ nguyên `AUDIT_BASE_SYSTEM_PROMPT`/`CODE_REVIEW_SYSTEM_PROMPT` tĩnh để bảo toàn KV-cache prefix và chèn `[TURN BUDGET]` qua user-turn trailer tạm (`prepare_effective_prompt_file` trong [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) gọi tại [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L468-L506)).
- **`Q3` (Cô lập module & Non-Scope):** Tách logic refusal strike sang [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`_peer_failover.py` `< 650` LOC); không sửa `door_policy.py` hay `~/.grok/config.toml`.

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (§20.3)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Hành động |
|---|---|---|---|---|
| `COND-01` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Chuyển `[TURN BUDGET]` sang user-turn trailer tạm (`_peer_profiles.inject_turn_budget_guidance` + `_peer_watchdog.prepare_effective_prompt_file` + `peer.py:_execute_candidate_once`) giữ system prompts tĩnh (`_peer_profiles.py:160-183`). |
| `COND-02` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Kiểm tra `CCBA_PEER_COOLDOWN_TTL <= 0` đầu `record_quota_cooldown` (`_peer_failover.py:143-164`), semantics `<= 0` disabled cho env refusal, nhả `strikes_lock` trước khi gọi `record_quota_cooldown`. |
| `COND-03` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Rút `_env_float` & `atomic_write_json` sang `_peer_refusal_guard.py`, giữ `_peer_failover.py` `< 650` LOC (`test_peer_failover.py:1795-1810`). |
| `COND-04` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | Derive sibling `.ccba_refusal_strikes.json` khi có `CCBA_PEER_COOLDOWN_FILE`, prune stale/malformed entries, và set đủ 2 env vars trong unit test. |
| `COND-05` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | Scale `tool_cap = 25 if max_turns <= 10 else explore_cap * 4` (`deep_spec_audit` `max_turns=25` $\to$ `<= 92` calls). |
| `COND-P2-01` | Pass 2 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Sửa hợp đồng 4 nhánh `resolve_refusal_strikes_path()` đối xứng `_peer_failover.py:78-87`: trong `PYTEST_CURRENT_TEST` trả `None`, ngoài pytest trả `~/.grok/.ccba_refusal_strikes.json`. |
| `COND-P2-02` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | Giữ fail-open `try/except` trong `_peer_refusal_guard.py` (`atomic_write_json` giữ nguyên exception transparency) và kiểm tra `eff_ttl <= 0` trong `record_quota_cooldown`. |
