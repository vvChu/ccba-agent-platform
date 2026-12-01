# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) & Kế Hoạch Follow-up Hardening Cơ Chế Phối Hợp Antigravity ↔ Grok

> **Ngày chốt:** `2026-12-01`  
> **Baseline:** `main @ 03531109` (`PR #959` + `PR #966`)  
> **Phiên tham chiếu thực đo:** `7fda3ade-9915-45ca-beac-40b6aea13b3b` (session `c93341da`, `IDOP-CCBA-WAY`) & `8e037202-db7a-456b-ba2f-856ed1213abe` (sessions `c8c823c7` $\to$ `cfc5d424`)  
> **Biên lai ADR-0061:** `compile_catalog.py --in dict --out json --json` $\to$ `status: NO_MATCH`, `index_sha256: 29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49`  
> **Trạng thái:** `IMPLEMENTED & VERIFIED — Ready for PR (142/142 test_peer*.py, 7/7 verify-patch --preset ci, arch_audit b0699605 APPROVE)`  
> **Báo cáo Peer Audit:** Plan Pass 1 (`99254f25`, `claude-opus-5-5-high [FALLBACK]`, `.md/peer_exchange/grok_peer_followup_hardening_plan.md`) · Post-Impl `arch_audit` (`b0699605`, `claude-opus-5-5-high [FALLBACK]`, `.md/peer_exchange/grok_peer_followup_hardening_impl_review.md`)

---

## 1. Bối Cảnh Thực Đo & Động Lực

Qua kiểm toán thực chiến hậu `PR #959` (`3b7b167f`) và `PR #966` (`03531109`) trên Spoke `IDOP-CCBA-WAY`, cơ chế phối hợp đạt chuẩn vận hành ổn định (`141/141` `test_peer*.py`, Session-Sticky hoạt động đúng, Prose↔YAML `blocking: false` cắt thừa Pass 2, KV-cache Auto-Synthesis đạt `96.5%`), nhưng lộ rõ **3 lỗ hổng thực thi**:

1. **Bỏ sót `retry_state(type="retrying")` khi bị ngắt giữa chừng (`#1`):** Tại phiên `c93341da` (`updates.jsonl:L147`), `grok-4.7` dính `429 Too Many Requests` (`attempt=1/15`) khi vào Auto-Synthesis Turn 2 và đứng chờ backoff `~129s` (và tương tự ở phiên `acd4b305:L2-L9` với chuỗi `retry_state: retrying`). Hiện [_signals_from_turn_events](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L262-L300) trước khi vá chỉ bắt `retry_state(type="exhausted")`; nếu watchdog/timeout cắt ngang khi đang `retrying` mà `stderr` không có `429`, harness phân loại nhầm thành `TIMEOUT`/`PROCESS_ERROR` và không ghi cooldown.
2. **Hiển thị sai model đang chạy trong `status.json` (`#2`):** Trong lúc `task-211` đang chạy `grok-4.7` (`in_progress`), `status.json` lại ghi `"name": "Peer Auditor & Gatekeeper (claude-opus-5-5-high)"` vì [update_status_json](../../../packages/ccba-harness/src/ccba_harness/peer.py#L290-L335) luôn đọc model từ `latest_verdict` cũ thay vì ứng viên đang thực thi.
3. **Thiếu cảnh báo `[WARN-SIGNOFF-MISSING-TRIAGE]` ở `--dry-run` (`#3`):** [_check_signoff_triage_tags](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L629-L654) chỉ chạy trong `prepare_invoke_context()`, chưa được gọi trong [_print_dispatch_dry_run](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L201-L245).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q4 = 4/4 Đồng ý`) & Tiếp Thu Peer Audit

### `Q1` — Phạm Vi Atomic Micro-PR (`Đồng ý`)
- Đóng gói trọn bộ **3 cải tiến Hub (`#1`, `#2`, `#3`)** vào **1 Atomic Micro-PR duy nhất** (`7` files, `+251 / -27` ban đầu cộng tinh chỉnh `C-01`/`C-04`), không tách module mới, không sửa `peer.__all__` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L63-L81)), giữ toàn bộ module $\le 800$ LOC và mọi hàm $\le 50$ LOC (`RULE-2.20`).
- **Giữ ngoài phạm vi PR:** (a) commit `.md/peer_exchange/PEER_HANDSHAKE.md` trên Spoke `IDOP-CCBA-WAY`, (b) thêm cờ `--version` cho `ccba-harness` CLI, (c) tái cấu trúc tách file lớn `_peer_failover.py`/`peer.py` (mở follow-up issue tách module trước PR kế tiếp theo khuyến nghị `C-03` của `arch_audit`), (d) sidecar `.active_dispatch.json` cho watcher độc lập (`C-02` plan).

### `Q2` — Ngữ Nghĩa `retry_state(type="retrying")` & Chống Cooldown Giả (`#1`, `Đồng ý` + `C-01`)
- Ghi nhận `retrying_idx` inline trong `_signals_from_turn_events` ([_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L262-L300), `39` LOC $\le 50$ LOC — không cần tách hàm phụ, giữ `_peer_failover.py` ở `797/800` LOC); bổ sung `retry_state(type="retrying")` làm **tầng ưu tiên thứ 3** (sau `turn_completed` và `retry_state(type="exhausted")`, trước `legacy_evts`).
- **Rào chắn chặt cuối lượt (`C-01` Plan + `C-01` Code Review):** chỉ kích hoạt khi `retrying_idx >= 0 and retrying_idx == len(events) - 1` — tức sự kiện `retry_state(type="retrying")` cuối cùng là sự kiện cuối của lát cắt lượt hiện tại (loại bỏ rủi ro bất kỳ event tiến triển hoặc subtype `retry_state` khác như `recovered`/`cleared` xuất hiện phía sau làm kích cooldown giả).
- Chỉ gán `is_quota=True` khi `reason` khớp `_is_quota_update` (`_QUOTA_PATTERNS`), tái sử dụng `_resolve_cooldown_ttl` (`1800s` burst RPM / `7200s` subscription exhaustion). Bảo toàn toàn bộ test precedence hiện có tại [test_peer_failover.py](../../../packages/ccba-harness/tests/test_peer_failover.py#L605-L710) và [test_peer_failover.py](../../../packages/ccba-harness/tests/test_peer_failover.py#L927-L986).

### `Q3` — Truyền `active_model` Vào `status.json` Khi `in_progress` (`#2`, `Đồng ý` + `C-04`)
- Thêm tham số tùy chọn keyword-only `*, active_model: str | None = None` bảo toàn 100% tương thích ngược và schema JSON trên 4 điểm nối:
  - `_format_peer_auditor_name(latest_verdict, *, active_model: str | None = None)` ([_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L718-L726)): ưu tiên `active_model` (nếu khác rỗng/`"unknown"`) trước `latest_verdict.get("model")`.
  - `update_status_json(..., *, active_model: str | None = None)` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L290-L335)): chỉ truyền `active_model=active_model if pending_grok else None` vào `_format_peer_auditor_name`.
  - `run_sync_cycle(..., *, active_model: str | None = None)` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L381-L420)): chuyển tiếp `active_model` vào `update_status_json`.
  - `sync_peer_exchange_dirs(..., *, active_model: str | None = None)` ([_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L380-L400)): phân nhánh tường minh `if active_model is None` / `else` (vượt `mypy` và bảo vệ mock cũ).
- Thêm callback tùy chọn `on_candidate_start: Any = None` vào `run_candidates_with_failover` ([_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L654-L672)), bọc lời gọi callback trong `try ... except Exception: pass` (`C-04`) để lỗi quan sát không bao giờ chặn dispatch.
- Trong `invoke_grok_cli` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L751-L793)), bỏ lời gọi `sync_peer_exchange_dirs` dư trước khối `try:` (`C-04`) vì `on_candidate_start` đồng bộ ngay trước từng ứng viên; giữ `finally:` gọi lại `sync_peer_exchange_dirs` với `active_model=None` trả tên về `latest_verdict.model`. Giữ nguyên `grok_live_summary.md`.

### `Q4` — `--dry-run` Parity, Zero Doc Churn & Cổng `ONE_WAY_DOOR` (`#3`, `Đồng ý`)
- Tính sẵn `eff_prof = str(active_profile or "").strip() or None` trong `_print_dispatch_dry_run` ([cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L201-L245)), rồi gọi `_check_signoff_triage_tags(prompt_path, content or "", eff_prof, opts.get("resume_session_id"))`: in `[WARN-SIGNOFF-MISSING-TRIAGE]` ra `stderr`, giữ `stdout` `[DRY-RUN]` sạch và exit code `0`.
- Không sửa `.md/peer_exchange/PEER_HANDSHAKE.md` hay [execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md).

---

## 3. Tóm Tắt Peer Audits (`Plan Pass 1` + `Post-Impl arch_audit`, Đều `0` Blocking)

| Vòng | Session / Model | Verdict / Risk / Blocking | Triage & Tiếp Thu |
| :--- | :--- | :--- | :--- |
| **Plan Pass 1 (`audit_plan`)** | `99254f25` (`claude-opus-5-5-high [FALLBACK]`) | **`APPROVE_PLAN`** · Risk `2` · **`0` Blocking** | `157.26s`, `$0.902`; `5/5` `[ADOPT_AS_IS]` (`C-01..C-05`). |
| **Post-Impl (`arch_audit`)** | `b0699605` (`claude-opus-5-5-high [FALLBACK]`) | **`APPROVE`** · Risk `2` · **`0` Blocking** | `100.15s`, `$0.8464`; tiếp thu `C-01` (`retrying_idx == len(events) - 1`), `C-02` (cập nhật hunk refs), `C-04` (thêm fixture lặp `retrying`, `recovered` & failover 2 ứng viên), `C-05` (ghi chú `.sync.lock` `10s`), ghi nhận `C-03` (mở issue tách module cho đợt sau). |

---

## 4. Tradeoff Card (`ADR-0067` — `ONE_WAY_DOOR`)

- **Lý do phân loại `ONE_WAY_DOOR`:** `packages/ccba-harness/` đã có `> 3` PR trong cửa sổ `72h` (`PR #933`..`#966`), kích hoạt ngưỡng tích lũy $K \ge 3$ theo [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md).
- **Core Invariant:** Bảo toàn 100% chữ ký `peer.__all__` và hành vi gọi không đối số của `sync_peer_exchange_dirs` / `run_sync_cycle` / `update_status_json` / `run_candidates_with_failover`; chỉ kích `retry_state(type="retrying")` khi nó là phần tử cuối cùng của lát cắt lượt hiện tại (`retrying_idx == len(events) - 1`).
- **Invalidation Condition & Giới hạn đã biết (`C-02` plan, `C-05` review):**
  1. Nếu Grok CLI phát một event nền vô hại (`sessionUpdate != "retry_state"` hoặc subtype `retry_state` khác) sau `retrying` cuối cùng trong lúc vẫn đang backoff `429`, nhánh tầng 3 hạ cấp an toàn về nhánh timeout/process error hiện hành mà không gây cooldown giả.
  2. Nếu chạy `ccba-harness peer-bridge --watch` ở process riêng song song với `peer-dispatch` thủ công: (i) chu kỳ poll của watcher (không mang `active_model`) sẽ ghi lại `latest_verdict.model` cho đến lần chuyển ứng viên kế tiếp; (ii) `on_candidate_start` gọi `run_sync_cycle` dùng `.sync.lock` timeout tối đa `10s` cho mỗi ứng viên nếu watcher đang giữ khóa (lỗi bị nuốt an toàn không chặn dispatch). Ngoài ra `peer-co-review` ([_peer_co_review.py](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L366)) giữ nguyên hành vi cũ, và khi `prompt_path.parent != target_out.parent`, `active_model` được ghi cho cả hai thư mục nếu đều có `pending_grok`.
- **Git Hunk Reference (đối chiếu sau chỉnh sửa cuối):**
  - `_signals_from_turn_events` tại [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L262-L300) (inline, không tách `_stuck_retry_event`)
  - `sync_peer_exchange_dirs` tại [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L380-L400) & `run_candidates_with_failover` tại [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L654-L672) (`on_candidate_start: Any = None`)
  - `update_status_json`, `run_sync_cycle`, `invoke_grok_cli` tại [peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L290-L420) & [peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L751-L793)
  - `_format_peer_auditor_name` tại [_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L718-L726)
  - `_print_dispatch_dry_run` tại [cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L201-L245)

---

## 5. Kết Quả Kiểm Định Sau Chỉnh Sửa Cuối (`Ready for PR`)

| Tệp đã sửa | LOC thực tế (`wc -l`) | Trần cứng (`RULE-2.20`) |
| :--- |---:|---:|
| [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) | `797` | `800` |
| [_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) | `771` | `800` |
| [peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py) | `795` | `800` |
| [cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) | `756` | `800` |

1. `.venv/bin/python -m pytest packages/ccba-harness/tests/test_peer*.py -q` $\to$ **`142 passed in 2.74s`**.
2. `.venv/bin/python -m ccba_harness verify-patch --preset ci` $\to$ **`7/7 ALL PASSED` (`19.76s`)** (`ruff check`, `ruff format --check`, `mypy packages/*/src --follow-imports=silent`, `pytest`, `validate_skills.py --enforce-gpi`, `compile_catalog.py --check`, `sync_hub_adr_matrix.py --check`).
3. **Outside Check 1 (Replay `c93341da:L147`):** `QUOTA_EXHAUSTED` (`API error (status 429 Too Many Requests)...`).
4. **Outside Check 2 (`--profile signoff_diff --dry-run`):** `exit 0`, `[WARN-SIGNOFF-MISSING-TRIAGE]` trên `stderr`, `stdout` `[DRY-RUN]` sạch.
5. **Follow-up cần nhớ cho PR kế tiếp (`C-03`):** Mở issue tách `_peer_failover.py` (`797/800`) và `peer.py` (`795/800`) trước khi bổ sung thêm tính năng mới vào peer harness.
