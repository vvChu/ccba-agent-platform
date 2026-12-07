# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) — Gia Cố Toàn Diện Phối Hợp Antigravity ↔ Grok (Dedup, `MODEL_REFUSAL` Fail-Fast & Plan Rubric)

> **Ngày chốt:** `2026-12-08`  
> **Baseline:** `main @ 57f94db7` (sau `PR #1030` trên Hub)  
> **Biên lai ADR-0061:** `.venv/bin/ccba-platform find-seam --in prompt,markdown --out verdict,markdown --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` $\rightarrow$ mở rộng trực tiếp `ccba_harness.peer` (`peer_dispatch.v1`), `0` thay đổi `peer.__all__`  
> **Trạng thái:** `COMPLETED (PR #1031, main @ f677bf59)`  
> **Báo cáo Peer Audit (`claude-opus-5-5-high [FALLBACK]` — `grok-4.7` live canary chạm `429 subscription:free-usage-exhausted`, `646,278/600,000` tokens):**
> - **Pre-Impl Plan Pass 1 (`audit_plan`):** `72b2c050-4862-4ff2-9e18-62781cd4733e` (`` `.md/peer_exchange/grok_review_peer_dedup_refusal_rubric_plan.md` ``) · Verdict: **`REVISE_PLAN`**, Risk Score: **`3`**, Blocking: **`2`** (`C1`, `C2`), Advisory: **`6`** (`C3`–`C8`) · `349,768` tokens, `151.32s`, `\$0.9030`
> - **Pre-Impl Plan Pass 2 (`signoff_diff`, `--fork-session`):** `6c9df717-57d6-46c7-8485-d629f647af31` (`` `.md/peer_exchange/grok_review_peer_dedup_refusal_rubric_plan_signoff.md` ``) · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk Score: **`2`**, Blocking: **`0`**, Advisory: **`6`** (`S1`–`S6`) · `178,659` tokens, `93.16s`, `\$0.6424`
> - **Post-Impl Code Pass 1 (`code_review`, phiên mới):** `406b38bf-4122-4b85-8bed-afc47bb527e9` (`` `.md/peer_exchange/grok_review_peer_dedup_refusal_rubric_impl.md` ``) · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk Score: **`2`**, Blocking: **`0`**, Advisory: **`5`** (`A1`–`A5`) · `275,419` tokens, `104.15s`, `\$0.6339`

---

## 1. Bước 0 — Tiền Khởi Động (`in-your-own-words`, `sharpen`, Outside Check)

- **Diễn đạt lại mục tiêu:** Xử lý triệt để các lỗ hổng vận hành thực tế lộ ra sau đợt nâng cấp Antigravity ⟷ Grok (`PR #1006`, `PR #1019`, `grok 1.0.104`, Antigravity `hub-2.38.0`): (1) ngăn dispatch trùng lặp cùng prompt bất biến (`1d1ec344` $\to$ `3c2912e5` cách `36s`), (2) cắt bỏ lượt Auto-Synthesis vô ích khi model trả `stop_reason: "refusal"` (`550a2352`, `5f1593e6`), (3) đóng kẽ hở `blocking: false` trong `AUDIT_BASE_SYSTEM_PROMPT` cho lỗi bảo mật/mâu thuẫn ở pha Plan, và (4) đóng trạng thái `COMPLETED` cho biên bản `PR #1019`.
- **Dữ kiện thực tế đã xác minh:**
  - [`.gitignore`](../../../.gitignore#L161-L167) chỉ ignore `.bridge_cache.json`, `*.lock`, `status.json`, `*.md` trong `.md/peer_exchange/`; đặt biên lai tại `~/.grok/.ccba_dispatch_receipts.json` (theo mẫu `~/.grok/.ccba_quota_cooldown.json` tại [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L78-L87)) giúp tránh untracked noise xuyên suốt Spokes.
  - Hai phiên thật `550a2352` và `5f1593e6` (`claude-opus-5-5-high`) kết thúc với `turn_completed.stop_reason == "refusal"` trong `updates.jsonl` nhưng `events.jsonl` ghi `outcome: "completed"`, khiến [`is_max_turns_exhausted`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L234-L267) chạy thêm 1 lượt Auto-Synthesis trước khi failover.
  - [`CODE_REVIEW_SYSTEM_PROMPT`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L169-L178) đã hoạt động đúng trên `11fb0c24` / `bcce8ce2` / `25f22616`; kẽ hở nằm ở [`AUDIT_BASE_SYSTEM_PROMPT`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L160-L167).
- **Outside Check (`exit 0` sau triển khai):**
  1. Replay trực tiếp `is_max_turns_exhausted` và `classify_dispatch_failure` trên 2 thư mục phiên thực `550a2352` & `5f1593e6` $\rightarrow$ `False` và `MODEL_REFUSAL` (`0` Auto-Synthesis, `0` cooldown).
  2. `verify-patch --preset ci`, `--preset doc`, toàn bộ `test_peer*.py`, `test_peer_dedup_and_refusal.py`, `test_agent_execution_guardrails.py` đạt `exit 0`.
  3. Post-Impl `code_review` qua MCP `ccba-peer` (`resume_session_id: "new"`) đạt `0` blocking.

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q4` — User xác nhận `"đồng ý"` `4/4`)

- **`Q1` — Cross-Process Duplicate-Dispatch Idempotency Guard (`[PEER-DEDUP]` + `--force`):** Lưu biên lai tại `~/.grok/.ccba_dispatch_receipts.json` (`CCBA_PEER_RECEIPTS_FILE` override, tắt dưới `PYTEST_CURRENT_TEST`), TTL mặc định `900.0s` (`CCBA_PEER_DEDUP_TTL`), cap `200` mục pruned theo TTL + FIFO, khóa theo `(target_out.resolve(), request_id, prompt_sha256, profile, resume_session_id, model, tier, no_tools, worktree, workspace_state_digest)` băm git `HEAD` + `status` + `diff` + nội dung tệp untracked qua `_run_git_ro --no-optional-locks` (fail-safe trả `None` bỏ qua dedup khi lỗi git). Thêm `--force` (`cli/commands/peer.py`, `peer_mcp.py`) và `CCBA_PEER_FORCE=1`; tự động bypass cho `--auto-apply`, `HANDOFF`, `patch_fast`, `--dry-run`. MCP `ccba-peer` đã tuần tự hóa qua `_WorkspaceLocks`, còn CLI song song hai terminal được ghi nhận là giới hạn thiết kế theo KISS (`C8`).
- **`Q2` — Fail-Fast trên `stop_reason == "refusal"` (`MODEL_REFUSAL`):** Bổ sung `stop_reason: str = ""` vào `UpdatesFailureSignals`, `is_refusal_stop(..., session_root=root)` chặn Auto-Synthesis tại `is_max_turns_exhausted`, và phân loại `MODEL_REFUSAL` tại `classify_dispatch_failure` để failover ngay **không** ghi quota cooldown.
- **`Q3` — Siết `AUDIT_BASE_SYSTEM_PROMPT`:** Cấm hạ `blocking: false` cho security/AuthZ/guard bypass, secret/PII leak, thiếu rollback/cutover, hoặc lỗi logic/spec làm đổi hành vi; chỉ cho phép `blocking: false` đối với lỗi cơ học phi-bảo-mật, phi-hành-vi `1–3` dòng ở mọi lớp. *Đánh đổi (`S6`):* tăng tỷ lệ Pass 2 `signoff_diff` khi kế hoạch có lỗi logic nhỏ, đổi lại chặn lọt lỗi sớm trước khi code.
- **`Q4` — Đóng gói 1 Atomic Micro-PR trên Hub & Kết quả Live Canary:** Đóng `COMPLETED` cho biên bản `PR #1019`, giữ `14400s` cooldown (`test_agent_execution_guardrails.py`), chưa sync Spokes ngay vì toàn bộ logic nạp từ Hub `.venv`.

---

## 3. Bảng Thẩm Định Ngược Phán Quyết Peer (§20.3 — Pass 1 & Pass 2)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Đối chứng `file:line` & Hành động |
|---|---|---|---|---|
| `C1` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L17-L162), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L274-L280): Thêm `DEFAULT_DEDUP_TTL_SECONDS = 900.0` và `_resolve_workspace_state_digest` vào dedup key. |
| `C2` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | [`_peer_auto_apply.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/_peer_auto_apply.py#L218-L232), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L345): Truyền `force=bool(args.force or args.auto_apply)` và loại trừ `HANDOFF` / `patch_fast`. |
| `C3` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L273-L288), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L150-L163): Bọc `record_dispatch_receipt` trong `try/except` phát `[WARN]` ra `stderr`. |
| `C4` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py#L479-L486): Đọc `session_id` an toàn với `getattr`, render `session=none` khi vắng. |
| `C5` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L241-L265): Truyền `session_root=root` xuống `is_refusal_stop`. |
| `C6` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L291-L292): Gán `stop_reason=sr` tại dòng `:291` và bổ sung 4 unit tests biên. |
| `C7` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L160-L170), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L1060-L1062): Giữ đúng tiền tố kiểm thử và tách rõ quy tắc hành vi vs cơ học. |
| `C8` | Pass 1 | `blocking: false` | **`[ADOPT_ADAPTED]`** | [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L228-L281): MCP tuần tự hóa qua `_WorkspaceLocks`; ghi rõ giới hạn CLI song song và giữ `CCBA_PEER_FORCE=1` cho `peer-co-review`. |
| `S1` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L54-L74): Băm thêm nội dung các tệp untracked không ignored (`ls-files --others --exclude-standard -z`). |
| `S2` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_parameter_cleanliness.py`](../../../packages/ccba-harness/src/ccba_harness/_parameter_cleanliness.py#L557-L571): Truyền `--no-optional-locks` tránh tranh chấp `.git/index.lock`. |
| `S3` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L77-L108): Trả `""` khi ngoài repo git; trả `None` (bỏ qua dedup) khi gặp bất kỳ lỗi git nào. |
| `S4` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L232-L320): Kiểm tra `force`/`env`/`pytest`/`TTL`/`patch_fast` trước khi gọi git; tính `dedup_key` 1 lần trước dispatch. |
| `S5` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_parameter_cleanliness.py`](../../../packages/ccba-harness/src/ccba_harness/_parameter_cleanliness.py#L557-L571): Tái sử dụng trực tiếp `_run_git_ro`. |
| `S6` | Pass 2 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L166-L169): Chuẩn hóa phạm vi miễn trừ cơ học phi-hành-vi cho mọi lớp lỗi và ghi nhận trade-off. |
| `A1` | Code Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L22,L277): Bổ sung `_DEDUP_EXEMPT_PROFILES = frozenset({"patch_fast", "agentic_code"})` miễn trừ profile sửa mã. |
| `A2` | Code Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L140-L150,L220-L234): Dùng chung `_safe_recorded_at` khi prune/sort, tự loại bỏ bản ghi lỗi thay vì raise `ValueError`. |
| `A3` | Code Pass 1 | `blocking: false` | **`[ADOPT_ADAPTED]`** | [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L274), [PEER_HANDSHAKE.md](../../peer_exchange/PEER_HANDSHAKE.md): Ghi rõ `CCBA_PEER_FORCE=1` dùng để ép chạy lại `peer-co-review` (tránh phình `_CO_REVIEW_SPECS`). |
| `A4` | Code Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L156): Ghi chú rõ `output_path` không gitignore sẽ tự fail-safe bỏ qua reuse. |
| `A5` | Code Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L20-L21,L58-L78): Thêm trần `_MAX_UNTRACKED_FILES = 256` và `_MAX_UNTRACKED_TOTAL_BYTES = 16 MiB` (trả `None` khi vượt ngưỡng). |
