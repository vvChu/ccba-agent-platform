# Quyết Định `/ccba-grilling` (`Q1`–`Q4`) — Phân Tầng Chi Phí Peer Review & Thẩm Định Các Biến Thể Grok (`4.5`/`4.6`/`4.7`)

> **Ngày chốt:** 2026-12-27  
> **Trạng thái:** `[IMPLEMENTED — feat/peer-cost-tiering-profiles, Post-Impl grok-4.7-build a5084dc0 APPROVE_WITH_CONDITIONS Risk 2, 0 blk, 8/8 CI PASS]`  
> **Cổng bàn giao (`ADR-0067`):** `Fast-Path` (`PAVED_ROAD` — `2` tệp nguồn `ccba-harness`: `_peer_profiles.py` & `telemetry.py`, `~25` LOC logic, không đổi Public Seam / Schema / AuthZ) + `1` dòng cấu hình host ngoài git (`~/.grok/config.toml`) + cập nhật unit tests & SOP docs  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`ccba-platform find-seam --in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Dữ Kiện Thực Đo (`[đo thực tế]` + `[phân tích log]`)

Kiểm toán trực tiếp toàn bộ `1,036` bản ghi `usage.json` (`costUsdTicks` exact) trong `~/.grok/sessions/*/*/`, metadata `~/.grok/models_cache.json` (`grok v1.0.116`), `.md/peer_exchange/` (`371` biên bản) và mã nguồn [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py), [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py):

1. **Đối chiếu 4 biến thể Grok trên kênh `grok.com` (`grok models`):**
   - `grok-4.7` và `grok-4.7-build` là **cùng 1 model và cùng 1 giá `1.000×`**: **`$2.00` uncached input / `$0.50` cached input / `$6.00` output (gồm reasoning) per 1M tokens** (`n=64` phiên exact T12/2026, `MAE=$0.0000`). Trước `29/11/2026`, xAI áp mức ưu đãi `0.340×`; sang tháng 12 hết ưu đãi về `1.000×` nên chi phí/lượt tăng ~`2.9×`.
   - `grok-4.7-build-fast` (`Grok 4.7 Fast`): **đắt gấp đôi chính xác `2.000×`** (`$4.00 / $1.00 / $12.00` — xác nhận cả `models_cache.json` `"Fast variant. 2x the price."` lẫn 2 phiên T12: `$2.8159` & `$1.2255`).
   - `grok-4.6` (`grok-4.6-build`): **đồng giá `1.000×` với `grok-4.7`** (2 phiên T9–10 cùng `0.340×` như `grok-4.7-build` cùng kỳ), cũ hơn 1 đời nhưng không rẻ hơn.
   - `grok-4.5`: chỉ rẻ hơn cached read (`$0.30` vs `$0.50`, uncached `$2.00` & output `$6.00` giữ nguyên) → chỉ giảm tối đa `12.7%` (`~$3.37`/tháng trên bill T12) nhưng mất `reasoning_effort: xhigh` và lùi 2 thế hệ.
   - Dòng xAI rẻ thật sự (`grok-fast`/`grok-mini`/`grok-code-fast`) **không nằm trên `grok.com` session auth** mà phải mở API key riêng trên `console.x.ai`.
2. **Giải phẫu chi phí `grok-4.7` & chất lượng bắt lỗi theo profile (Tháng 12/2026, tổng exact `$26.62`):**
   - `code_review` (`n=23`, `$11.66`, `43.8%` bill): `BlkRate = 47.8%` (`avg 0.83` blk), `Out$ = $4.07` (`34.9%`), `avg 26.4K` reasoning tokens, `high`.
   - `signoff_diff` (`n=27`, `$7.66`, `28.8%` bill; toàn lịch sử `34.9%` = `$22.52`): **`83.2%` là INPUT** (`$4.09` uncached + `$2.29` cached), chỉ **`16.8%` (`$1.29`)** là output/reasoning; `BlkRate` chỉ `10.7%` (`3/28`).
   - `audit_plan` (`n=13`, `$7.13`, `26.8%` bill): `BlkRate = 92.3%` (`avg 4.62` blk), `Out$ = $2.05` (`28.8%`), `avg 22.5K` reasoning tokens, `xhigh`.
   - `local-coder` (`$0.00`, `n=13`): `audit_plan` `BlkRate = 44.4%`, `code_review` `0.0%` (`0/4`) — chưa đủ thay `grok-4.7` ở cổng nặng, nhưng phù hợp làm Tier 1 cho `audit_direct` và phiên nhỏ `signoff_diff`.
   - `copilot-gpt-4-1` (`$0.00`, `12–26s`, non-reasoning): `signoff_diff` `3/3` sạch trong `12.5s`, nhưng rubber-stamp `code_review` (`0/3`) → không dùng làm Tier 1 cổng nặng.
3. **Ràng buộc kỹ thuật trong `ccba-harness`:**
   - [`_peer_failover.py:517-549`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`apply_session_sticky_affinity`): sẽ tự động kéo `grok-4.7` ngược lên vị trí số 1 khi `--resume` nếu `grok-4.7` còn nằm trong `signoff_diff.fallback_models`.
   - Ngưỡng `56K` resume của `local-coder`: `90.7%` phiên `grok-4.7` T12 (`185/204`, trung vị `89.4K`, p75 `101.3K`) vượt `56K` → chuỗi `local-coder → copilot-gpt-4-1` trên `signoff_diff` tự bỏ qua `local-coder` trong `0ms` cho phiên lớn (chạy `copilot-gpt-4-1` `$0.00`, `128K` ctx) và tự dùng `local-coder` (`$0.00`, có reasoning) cho `9.3%` phiên nhỏ.
   - Guard `COND-DEGRADED-REASONING` ([`_peer_telemetry.py:67`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py)): chỉ kích hoạt khi `expected_effort in ("high", "xhigh")` → hạ `xhigh → high` bảo toàn `100%` guard mà không chạm `_peer_telemetry.py` (`789/800` LOC).
   - Mốc giá `2×` ở `>= 200K` context: tháng 12 có **`0/494` turns** chạm mốc `200K` (`max avg ctx/call = 153,414`) → không cần thêm code guard, chỉ cần hạ `context_window = 256000` (auto-compact tại `~204.8K`) trong `~/.grok/config.toml`.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q4`)

| Mã | Chủ đề Frontier | Quyết định đã chốt | Ràng buộc bảo toàn |
| :---: | :--- | :--- | :--- |
| **`Q1`** | **Phạm vi ứng viên Grok & Kênh thanh toán** | Loại `grok-4.7-build-fast` (`2×`), `grok-4.6` (`1×`), `grok-4.5` (chỉ `-12.7%` cache, mất `xhigh`, lùi 2 đời) khỏi phương án tiết kiệm; giữ kênh hiện có (`grok-4.7` + các model sẵn có trên Gateway/DGX), **không mở API trả phí ngoài (`console.x.ai`)**. | Bảo toàn tính độc lập phản biện chéo họ của `ADR-0063..0067` và không tăng bề mặt quản lý billing/secret. |
| **`Q2`** | **Phân tầng `signoff_diff` & `audit_direct` sang `$0`** | **(a)** `signoff_diff`: chuyển Tier 1 sang `local-coder` với chuỗi `local-coder → copilot-gpt-4-1 → claude-opus-5-5-high → apikeyfun-claude-opus-5-5 → gemini-4-carbon-high → gemini-4-hydrogen-xhigh`, **gỡ `grok-4.7` khỏi chuỗi mặc định** (vẫn hỗ trợ gọi tường minh `--model grok-4.7`). **(b)** `audit_direct`: chuyển Tier 1 sang `local-coder` với chuỗi `local-coder → copilot-gpt-4-1 → gemini-4-neon-xhigh → claude-opus-5-5-high → apikeyfun-claude-opus-5-5`. | Chặn `apply_session_sticky_affinity` kéo ngược `signoff_diff` về `grok-4.7`; vẫn giữ `grok-4.7` ở Pass 1 (`audit_plan`, `code_review`, `arch_audit`, `deep_spec_audit`); tiết kiệm trực tiếp `~29–35%` tổng chi Grok `[phân tích log]`. |
| **`Q3`** | **Mức `reasoning_effort` trên 4 cổng nặng** | Hạ **`audit_plan`** và **`arch_audit`** từ `xhigh → high`; giữ nguyên **`code_review`** ở **`high`** và **`deep_spec_audit`** ở **`xhigh`**. | Bảo toàn `100%` rào chắn `COND-DEGRADED-REASONING` (`_peer_telemetry.py` giữ nguyên `789/800` LOC); đúng mức `"Recommended"` của `grok-4.7` trong `models_cache.json`. |
| **`Q4`** | **Đóng gói Fast-Path, Rate Card & Outside Check 2 nhịp** | **(1)** Gom `Q2` + `Q3` + đồng bộ bảng giá `grok` trong [`telemetry.py:34`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py) (`grok-4.7-build-fast`: `(4.00, 1.00, 12.00)`, `grok`: `(2.00, 0.50, 6.00)`) vào **1 Fast-Path PR** (`2` tệp nguồn `ccba-harness`, `~25` LOC, kèm unit tests & [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md)). **(2)** Hạ `[model.grok-4.7]` `context_window = 500000 → 256000` trong `~/.grok/config.toml`. **(3)** Chạy Outside Check 2 nhịp (nhịp 1 ngay trên `$0`, nhịp 2 trên `grok-4.7` sau khi nạp balance). | Tuân thủ `RULE-2.20` (mọi module `< 800` LOC, `peer.py` bất biến `< 650` LOC); không đụng Public Seam hay `PeerVerdictTelemetry` schema. |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Chờ Xác Nhận `proceed`)

### Lớp 1 — Hub (`ccba-agent-platform`, worktree sạch `feat/peer-cost-tiering-profiles` từ `origin/main`)
1. **[`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`526/800` LOC):**
   - `audit_plan` (`#L345`): `"reasoning_effort": "xhigh"` → `"high"`.
   - `arch_audit` (`#L423`): `"reasoning_effort": "xhigh"` → `"high"`.
   - `audit_direct` (`#L427-L444`): `"model": "local-coder"`, `"fallback_model": "copilot-gpt-4-1"`, `"fallback_models": ["copilot-gpt-4-1", "gemini-4-neon-xhigh", "claude-opus-5-5-high", "apikeyfun-claude-opus-5-5"]`.
   - `signoff_diff` (`#L475-L495`): `"model": "local-coder"`, `"fallback_model": "copilot-gpt-4-1"`, `"fallback_models": ["copilot-gpt-4-1", "claude-opus-5-5-high", "apikeyfun-claude-opus-5-5", "gemini-4-carbon-high", "gemini-4-hydrogen-xhigh"]`.
2. **[`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py) (`#L34`):**
   - Bổ sung `(("grok-4.7-build-fast",), (4.00, 1.00, 12.00))` trước `(("grok",), (2.00, 0.50, 6.00))` để khớp chính xác `100%` đơn giá thực đo tháng 12 (`MAE=$0.0000`).
3. **Unit Tests & Tài liệu SOP:**
   - Cập nhật assertions tại [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py), [`test_peer_profiles_routing.py`](../../../packages/ccba-harness/tests/test_peer_profiles_routing.py), và [`test_telemetry.py`](../../../packages/ccba-harness/tests/test_telemetry.py) (thêm test xác nhận `signoff_diff` không bị sticky-promote ngược lên `grok-4.7` khi resume phiên cha `grok-4.7-build`, vẫn nhận `--model grok-4.7` tường minh, và rate card `grok` / `grok-4.7-build-fast`).
   - Đồng bộ bảng `PROFILE_SPECS` tại [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md) và [`docs/rules/execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md) (giữ `<= 24 KB`, `RULE-1.25`).

### Lớp 2 — Cấu hình Host Ngoài Git (`~/.grok/config.toml`)
- Cập nhật `[model.grok-4.7]` `context_window = 500000` → `256000` (auto-compact tại `~204.8K`, sát bậc giá `2×` ở `200K`).

---

## 4. Kế Hoạch Kiểm Chứng & Outside Check 2 Nhịp

1. **Cổng tất định CI:**
   - `.venv/bin/python -m pytest packages/ccba-harness/tests/test_peer*.py packages/ccba-harness/tests/test_telemetry.py -q`
   - `.venv/bin/python -m ccba_harness verify-patch --preset ci`
   - `.venv/bin/python -m ccba_harness door-triage --repo-visibility private --json ...`
2. **Outside Check Nhịp 1 (ngay khi triển khai, `$0.00`):**
   - Chạy `--dry-run` đối chiếu `Effective Chain` cho `signoff_diff` (cả phiên cha `<= 56K` → `local-coder` lẫn phiên cha `> 56K` → bỏ qua `local-coder` sang `copilot-gpt-4-1`, và xác nhận `grok-4.7` không bị sticky kéo ngược).
   - Replay thực chiến `1` prompt `signoff_diff` và `1` prompt `audit_direct` lịch sử trên `local-coder` / `copilot-gpt-4-1` xác nhận `cost_usd = $0.00`, `0` lỗi cấu trúc YAML, và đối chiếu chất lượng verdict.
3. **Outside Check Nhịp 2 (sau khi nạp lại Grok Build balance):**
   - A/B replay `2–3` prompt `audit_plan` lịch sử so sánh `xhigh` (baseline đã lưu) vs `high` (mới) về `costUsdTicks`, `blocking recall`, `duration_seconds`.
   - Chạy `scripts/governance/audit_peer_effectiveness.py --roots .` sau `15–20` lượt vận hành thực tế để đo tổng tiết kiệm cộng hưởng cùng PR `#1149`/`#1188` (Auto-Context).

---

## 5. Kết Quả Triển Khai & Đối Soát Post-Impl `code_review` (`§20.3`)

- **Kiểm định cục bộ:** `346/346` unit tests PASS; `verify-patch --preset ci` `8/8` PASS; `execution_coordination_guardrails.md` `<= 24,576 B` (`RULE-1.25`); `~/.grok/config.toml` `[model."grok-4.7"]` `context_window = 256000` (`0o600`).
- **Outside Check Nhịp 1 (`--dry-run` trên phiên `grok-4.7-build` thật tháng 12):**
  - `<= 56K` (`9530418a`) $\to$ `Model: local-coder` (không sticky-promote `grok-4.7`).
  - `> 56K` (`c1419fa2`, `70,391` tok) $\to$ `Size-Guard Dropped: local-coder` $\to$ `Model: copilot-gpt-4-1`.
  - `audit_direct` (phiên mới) $\to$ `Model: local-coder` (`Max Turns: 3`).
- **Post-Impl `code_review` (`a5084dc0-9f50-4b16-b7fb-160930924fd8`, `grok-4.7-build`, `\$0.3166`, `16,354` reasoning tok, `229.62s`):** **`APPROVE_WITH_CONDITIONS`**, Risk `2`, **`0` blocking**, `3` advisory — đối soát `§20.3`:
  - `DOC-FAILOVER-PREAMBLE` (`docs/rules/execution_coordination_guardrails.md:141`) $\to$ `[ADOPT_AS_IS]`: cập nhật câu mở đầu §20.1 phân tách cổng nặng (`grok-4.7`) và cổng nhẹ (`local-coder -> copilot-gpt-4-1`).
  - `DOC-AUDIT-DIRECT-TIMEOUT` (`docs/rules/execution_coordination_guardrails.md:153`) $\to$ `[ADOPT_AS_IS]`: đồng bộ `audit_direct 120s` $\to$ `240s` khớp `_peer_profiles.py:453` và `:147`.
  - `DOC-DECISION-STATUS` (biên bản này + `index.md`/`log.md`) $\to$ `[ADOPT_AS_IS]`: cập nhật trạng thái từ `[AWAITING_PROCEED]` sang `[IMPLEMENTED]`.
