# Quyết Định `/ccba-grilling` (`Q1`–`Q3`) — Chặn Triệt Để 3 Điểm Rò Chi Phí Peer Review Hậu PR `#1194`

> **Ngày chốt:** 2026-12-28  
> **Trạng thái:** `[IMPLEMENTED — feat/peer-cost-leak-guards, Pre-Impl 14899c34 → dc6a1f49 FINAL_ACCEPT 0 blk, 337/337 tests & 8/8 CI PASS]`  
> **Cổng bàn giao (`ADR-0067`):** `ONE_WAY_DOOR` (`1` Atomic PR trên worktree `/tmp/wt-peer-cost-leak-guards` từ `origin/main` @ `d32f8434` — chạm `door_policy.py` + `8` module nội bộ `ccba-harness`, giữ nguyên `peer.py` `648/650` LOC)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`ccba-platform find-seam --in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Bằng Chứng Thực Đo (`[đo thực tế]` + `[phân tích log]`)

Kiểm toán `11` phiên Peer Review sáng `2026-12-28` (`10:05 → 13:05+07`) sau PR `#1194` xác nhận 3 lỗ hổng mã nguồn làm rò ngược chi phí về `grok-4.7` (`~$3.40 / $5.58`):

1. **Điểm rò A (`$2.45` — Đụng độ session song song trong `peer-co-review` & Cấm cửa `signoff_diff` `$0` trên `door-triage`):**
   - [`_peer_co_review.py:283-331`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py): khi prompt có `resume_session_id` (`8b4c5805`), cả 2 worker chạy song song (`code_review` + `arch_audit`) nhận chung `resume_session_id` với `fork_session=False`, ghi đè chéo `6` turns vào `8b4c5805/usage.json` (`1.84M` input tok), đánh sập KV-cache `93.7% → 6.2% → 0.8%` và đọc trùng `turns[-1]` (`$0.6004 × 2 = $1.2008`).
   - [`_peer_models.py:296`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py) (`ProfileTelemetryItem`) chưa lưu `session_id`; [`door_policy.py:579,638`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) bỏ qua `CombinedTelemetry` khi index `by_sid` (và bác bỏ `CombinedTelemetry` khi `is_forked=True`), khiến **không thể dùng `signoff_diff` (`$0.00`) khép vòng `co-review`** và buộc Agent chạy thêm `1` lượt `code_review` lẻ (`05ae20a5`, `$0.464`) chỉ để lấy biên lai `door-triage`.
2. **Điểm rò B (Mất trắng Auto-Diff `24 KB` trên nhánh nhiều tệp):**
   - [`_peer_prompt_context.py:294-308`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py): trên nhánh Spoke `ccba-legal-knowledge` (`1,424` tệp thay đổi so với `origin/main`), riêng chuỗi `header = "[AUTO-INJECTED DIFF SUMMARY]\n..."` đã nặng **`100,000 B > 24,576 B`** $\to$ hàm trả rỗng `""` (`0 B` inline diff dù `target_files` chỉ có `7` tệp code), ép Grok đọc chay đủ `8` turns (`33` tool calls) + `Auto-Synthesis` Turn 2 (`240s–380s`/lượt).
3. **Điểm rò C (`$0.535` — Gọi nhầm `code_review` mới ở Pass 2+ thay vì `signoff_diff` `$0`):**
   - Tại `prompt_grok_review_okf_v25_spoke_wave2_v2.md` (`25c3bf7e`), thân prompt đã là bảng giải trình `[TRIAGE-GATE §20.3]` nhưng frontmatter đặt `profile: "code_review"` + `resume_session_id: "new"` thay vì `signoff_diff` (`$0.00`, như Pass 3 `90de776b` ngay sau đó).

---

## 2. Biên Bản Quyết Định (`Q1`–`Q3`)

| Mã | Chủ đề Frontier | Quyết định đã chốt | Ràng buộc bảo toàn |
| :---: | :--- | :--- | :--- |
| **`Q1`** | **Phạm vi & Đóng gói** | Gom xử lý trọn gói **3 điểm rò (A + B + C)** vào **1 Atomic PR** trên worktree độc lập từ `origin/main`. | Giữ `peer.py` bất biến (`648/650`), `_peer_models.py < 650`, `door_policy.py < 800`, `_peer_telemetry.py < 800`, `cli/commands/peer.py < 800` (`RULE-2.20`). |
| **`Q2`** | **Điểm rò A (`co-review` & `door-triage`)** | **(1)** Bật `fork_session=True` trong `_run_co_review_workers` khi `envelope.resume_session_id` hợp lệ ngoài `_OPT_OUT_RESUME_TOKENS`. **(2)** Lưu `ProfileTelemetryItem.session_id` + in `Session IDs` ở CLI `peer-co-review`. **(3)** Index `CombinedTelemetry` thỏa quorum `_POST_IMPL_PROFILES` vào `by_sid` để `1` lượt `signoff_diff` (`$0.00`) khép vòng lineage hợp lệ trên `door-triage`, giữ fail-closed tuyệt đối khi thiếu/trùng/ambiguous `session_id`. | Bảo toàn `100%` `test_door_policy.py:347` (legacy root `co-review`) và `test_door_policy.py:771-798` (từ chối forked `CombinedTelemetry` thiếu/trùng `session_id`); chặn Plan$\to$Code phase leak. |
| **`Q3`** | **Điểm rò B (Auto-Diff) & C (Preflight Guard)** | **(B)** Kẹp `[AUTO-INJECTED DIFF SUMMARY]` theo `min(budget_bytes, 2048, max(256, budget_bytes // 6))` kèm `... (+N more files)` và ưu tiên `target_files` ngay trong `_pack_tiered_diff_block` nội bộ từng nhóm `prod`/`non_prod`. **(C)** Bật `[PREFLIGHT-COST-GUARD]` fail-fast (có `--force` / `CCBA_PEER_FORCE=1` override) tại `_peer_dedup.py:451` khi gọi cổng nặng với `raw_resume` trống/`"new"` trên prompt vòng 2+ đồng pha có thẻ ngoặc vuông `[ADOPT_AS_IS]`/`[ADOPT_ADAPTED]`/`[REBUT_WITH_EVIDENCE]`. | Bảo toàn `100%` Hypothesis PBT `test_pbt_tiered_diff_budget_prioritizes_prod` (`test_peer_prompt_context.py:345`); `0` false-positive giữa Plan và Code phase. |

---

## 3. Nhật Ký Đối Soát Pre-Impl Peer Plan Audit (`§20.3`)

- **Pass 1 (`audit_plan`, `14899c34-722f-46ee-a9d2-f0c10bc02bae`, `grok-4.7-build`, `$0.6057`):** `REVISE_PLAN`, Risk `4`, `4` Blocking / `2` Advisory:
  - `COND-DOOR-QUORUM-FORK` *(blocking)* $\to$ `[ADOPT_AS_IS]`: bắt buộc mọi thành viên `_POST_IMPL_PROFILES` đều có `item.session_id` hợp lệ, phân biệt đôi một và không nằm trong `ambiguous_sids` khi `is_forked=True`; chỉ index breakdown đủ quorum vào `by_sid`; giữ fallback `"co-review:code_review+arch_audit"` duy nhất cho root legacy `not is_forked` (`test_door_policy.py:347,771`).
  - `COND-DISCOVER-PHASE` *(blocking)* $\to$ `[ADOPT_AS_IS]`: tại `_peer_telemetry.py:532-546` (`_is_prior_plan_session`), kiểm tra `p_req == "plan"` trước `p_prof in _CODE_AUDIT_PROFILES`, và tại `:489-504` chỉ cho `CombinedTelemetry` tham gia auto-discover khi `not _is_prior_plan_session(...)`.
  - `COND-DIFF-HEADER` *(blocking)* $\to$ `[ADOPT_AS_IS]`: kẹp `min(budget_bytes, 2048, max(256, budget_bytes // 6))` giữ trả rỗng cho `budget_bytes` quá nhỏ, và sort `(0 if p in target_set else 1, p)` trực tiếp bên trong `_pack_tiered_diff_block` (`_peer_prompt_context.py:288-320`).
  - `COND-PREFLIGHT-FP` *(blocking)* $\to$ `[ADOPT_AS_IS]`: kiểm tra trên `raw_resume` trước auto-discovery tại `_peer_dedup.py:451`, chỉ khớp thẻ có ngoặc vuông + hậu tố vòng số chặt + khớp stem Tier-1 đồng pha (`prior_is_plan == target_is_plan`).
  - `COND-ANCHOR-DRIFT` & `COND-FORK-PARALLEL` *(advisory)* $\to$ `[ADOPT_AS_IS]`: hiệu chỉnh chính xác điểm neo `_peer_co_review.py:116,283` & `_peer_dedup.py:451`; chỉ bật `fork_session=True` khi `raw_resume` hợp lệ ngoài `_OPT_OUT_RESUME_TOKENS`, giữ `cli/commands/peer.py < 800` LOC.
- **Pass 2 (`signoff_diff --fork-session`, `dc6a1f49-1f51-42e4-af95-944e2184f2a6`, `copilot-gpt-4-1 [FALLBACK]`, `$0.00`, `24.46s`):** **`FINAL_ACCEPT`**, Risk `1`, **`0` Blocking** (`6/6` điều kiện Pass 1 nghiệm thu `[ADOPT_AS_IS]`, kèm `COND-NON-REASONING-FALLBACK` `[ADOPT_AS_IS]` — sẽ chạy Post-Impl `code_review` phiên mới sau triển khai).

---

## 4. Kế Hoạch Triển Khai & Outside Checks (Sẵn Sàng Khi Có `proceed`)

1. **Triển khai mã nguồn trên `/tmp/wt-peer-cost-leak-guards` (`feat/peer-cost-leak-guards`):**
   - [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py) (`:296-308`): thêm `session_id: str | None = None` vào `ProfileTelemetryItem`.
   - [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py) (`:116-127, :283-313, :440-455`) & [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`:534`): ghi `session_id` vào `ProfileTelemetryItem`, bật `fork_session=True` có điều kiện cho worker song song, thêm helper `format_co_review_session_ids(report)`.
   - [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py), [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) (`:568-745`, rút xuống `< 785/800` LOC), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`:489-546`) & đồng bộ `covered_sha256` tại [`packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md).
   - [`_peer_prompt_context.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py) (`:288-396`): `_render_diff_summary_header` có trần cứng + ưu tiên `target_set` trong `_collect_diff_entries` & `_pack_tiered_diff_block`.
   - [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py) (`:450-550`): `check_pass2_heavy_profile_leak` (giữ `_peer_refusal_guard.py` bất biến `717/800` LOC).
   - Mở rộng unit tests & PBT (`test_peer_co_review.py`, `test_door_policy.py`, `test_peer_prompt_context.py`, `test_peer_dedup_and_refusal.py`).
2. **Kết Quả Outside Checks & Cổng CI (`[đo thực tế]`):**
   - **Outside Check 1 (`ccba-legal-knowledge HEAD~1..HEAD`, `1,424` tệp thay đổi, `7` `target_files`):** `mode=diff_partial`, `injected_bytes=24,558 B <= 24,576 B` (trước sửa: `0 B`), có đủ `[AUTO-INJECTED DIFF SUMMARY]`, `- scripts/spoke_cli.py`, `- scripts/validate_legal_spoke.py` và khối inline ````diff`.
   - **Outside Check 2 (`prompt_grok_review_okf_v25_spoke_wave2.md` vs `_v2.md` thật):** Pass 1 cho phép (`True`); Pass 2 heavy leak bị chặn tức thì (`False`) với `[PREFLIGHT-COST-GUARD]` chỉ đúng `--profile signoff_diff --resume 27d7bec9-dc4e-4608-ac73-22a95dcafb5d --fork-session ($0.00)`.
   - **CI & Governance:** `337/337` unit/PBT/harness tests PASS (`10.66s`), `verify-patch --preset ci` `8/8` PASS (`26.5s`), mọi module dưới trần `< 650`/`< 800` LOC.
