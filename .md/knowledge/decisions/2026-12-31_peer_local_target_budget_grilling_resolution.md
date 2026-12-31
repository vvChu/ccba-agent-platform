---
title: "Grilling Resolution — Hiệu Chỉnh `[PEER-LOCAL-GUARD]` `target_files` Budget & Khép Kín Parity `--dry-run`"
date: "2026-12-31"
status: "AWAITING_PROCEED"
pre_impl_audit: "local-coder e9ef3014 (APPROVE_WITH_CONDITIONS, Risk 2, 0 blocking / 4 advisory)"
branch: "fix/peer-local-target-budget"
base_commit: "4cb1bdb7"
door_classification: "ONE_WAY_DOOR"
adr_0061_seam: "peer_dispatch.v1"
adr_0061_index_sha256: "68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12"
---

# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q2`) — Hiệu Chỉnh `[PEER-LOCAL-GUARD]` `target_files` Budget & Khép Kín Parity `--dry-run`

## 1. Bối Cảnh & Bằng Chứng Thực Nghiệm (`[đo thực tế]` / `[phân tích log]`)

- **Phát hiện từ kiểm toán vận hành `21.5h` hậu `PR #1203` & `PR #1205` (`6` verdicts / `10` Grok sessions):**
  - Khi 5 paid cloud models tạm thời `402`/`403` phía nhà cung cấp, `local-coder` (`qwen36b` trên DGX Spark, `128K vLLM / 92K Grok`, `$0.00`) là reasoning model duy nhất khả dụng, nhưng **`5/6` verdicts (`83.3%`)** bị `[PEER-LOCAL-GUARD] Skipping local models: target_files ... B > 160000 B` loại mất `local-coder` và rơi sang `copilot-gpt-4-1` (non-reasoning).
  - Thực tế cả `5` ca chỉ tiêu thụ `41.5K–80.4K` tổng input tokens (`~18.3K–25.9K/call`), nằm gọn trong cửa sổ của `local-coder`. Đối chứng trên `49` phiên `local-coder` sau nâng cấp `128K/92K` (`2026-12-20..31`), toàn bộ Top 10 phiên nặng nhất (`49.8K–64.4K` max turn input, `P90 = 56.8K`) đều **`0` compaction**.
  - **3 nguyên nhân gốc gây loại oan `local-coder`:**
    1. **Cộng nhầm append-only LLM-Wiki vào `target_files` (`3ce73583` — `PR #1207`):** Code + docs thực chỉ `94,991 B` (`< 160 KB`), nhưng `.md/knowledge/log.md` (`374,197 B`) và `.md/knowledge/index.md` (`81,361 B`) đội tổng lên `571,230 B`.
    2. **Áp full-file `target_files` cho `signoff_diff` (`92d44b75`, `324,848 B`):** Dù `signoff_diff` chỉ kiểm chứng delta `COND-XX` (`max_turns=4`, `<= 6` tool calls) và đã được khóa cứng bởi `prompt_bytes <= 40,960 B` + `parent_ctx <= 64,000 tokens`.
    3. **Ngưỡng di sản `DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES = 160_000` (từ thời `32K/48K`):** Loại oan `93d1dd51` (`213.2 KB`, thực dùng `54.9K` tok), `10958d2d` (`232.9 KB`, thực dùng `58.8K` tok), và `dcfdcab5` (`330.4 KB`, riêng `validate_legal_spoke.py` `218.5 KB`, thực dùng `51.8K` tok nhờ `24 KB` auto-diff + `grep`/`read_file(offset, limit)`).
  - **Phát hiện thêm lỗi lệch parity `--dry-run`:** Tại [`packages/ccba-harness/src/ccba_harness/cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`_resolve_dry_run_chain_and_lines`, dòng 160–205), cả `peer-dispatch --dry-run` (dòng 271) lẫn `peer-co-review --dry-run` (dòng 507) đều chưa truyền `target_files` (và `profile`) vào `_apply_local_size_guard`, làm `--dry-run` báo giữ `local-coder` nhưng runtime lại loại.

## 2. Quyết Định Thiết Kế Đã Chốt (`Q1`–`Q2`)

### Q1 — Công Thức & Ngưỡng `target_files` Trong `[PEER-LOCAL-GUARD]`
1. **Tách danh sách loại trừ append-only LLM-Wiki riêng cho `compute_target_files_bytes()`** tại [`packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py):
   - Thêm helper `is_excluded_target_budget_path(rel_posix: str) -> bool` bao hàm `is_excluded_peer_artifact_path(rel_posix)` cộng với các đường dẫn append-only / catalog / lịch sử dài của LLM-Wiki: `.md/knowledge/log.md`, `.md/knowledge/index.md`, `.md/knowledge/reports/walkthrough.md`, và `.md/knowledge/archive/*`.
   - **Không** sửa `is_excluded_peer_artifact_path()` (vốn dùng chung với `_is_excluded_diff_path` ở `_peer_prompt_context.py:93`) để bảo toàn `24 KB` auto-diff cho các PR thuần tài liệu.
2. **Miễn kiểm tra `target_files` khi `profile == "signoff_diff"`:**
   - Thêm tham số tùy chọn `profile: str | None = None` vào `_exceeds_local_safety_limits(...)` và `_apply_local_size_guard(...)`.
   - Khi `str(profile or "").strip().lower() == "signoff_diff"`, bỏ qua tính/chặn `target_files` (`target_bytes = 0`, `over_targets = False`), giữ nguyên 100% hai chốt chặn `prompt_bytes <= 40,960 B` và `parent_ctx <= 64,000 tokens`.
3. **Nâng `DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES` từ `160_000` lên `384_000` (`384 KB`, giữ nguyên biến ghi đè `CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES`):**
   - Tương xứng với cửa sổ `128K vLLM / 92K Grok` + `24 KB` auto-diff + `max_turns=4`, mở khóa `local-coder` cho toàn bộ 5 ca vận hành thực tế (`95 KB`, `213 KB`, `233 KB`, `325 KB`, `330 KB`) mà vẫn chặn các mega-batch code `> 384 KB`.

### Q2 — Khép Kín Parity `--dry-run` ↔ Runtime & Đồng Bộ Tài Liệu
1. **Runtime (`_peer_failover.py`, giữ `< 650` LOC):** Truyền `profile=profile` vào cả 2 lời gọi `_apply_local_size_guard` tại `_select_dispatch_candidates` và `filter_candidates_for_dispatch`.
2. **Dry-Run (`cli/commands/peer.py`, giữ `< 800` LOC):** Thêm tham số `target_files: Sequence[str] | None = None` vào `_resolve_dry_run_chain_and_lines(...)`, truyền `target_files=target_files` và `profile=profile` vào `_pf._apply_local_size_guard(...)`, và nối `envelope.target_files` (cùng `peer_dir=prompt_path.parent` cho `co-review`) ở cả `peer-dispatch --dry-run` lẫn `peer-co-review --dry-run`.
3. **Tài liệu:** Cập nhật [`.md/peer_exchange/PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) ghi rõ trần `CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES = 384000`, danh sách loại trừ wiki append-only trong `compute_target_files_bytes`, và miễn `target_files` cho `signoff_diff`.

## 3. Kế Hoạch Kiểm Chứng & Outside Checks

1. **Unit Tests (`test_peer_failover.py` & `test_peer_dispatch_cli.py`):**
   - `compute_target_files_bytes` loại trừ `.md/knowledge/{log.md,index.md,reports/walkthrough.md,archive/*}` nhưng `is_excluded_peer_artifact_path` vẫn trả `False` (bảo toàn auto-diff).
   - `_apply_local_size_guard` giữ `local-coder` tới `384,000 B`, loại ở `384,001 B`, và miễn `target_files > 384,000 B` khi `profile="signoff_diff"` (vẫn loại nếu `parent_ctx > 64,000` hoặc `prompt_bytes > 40,960`).
   - `peer-dispatch --dry-run` và `peer-co-review --dry-run` khớp 100% runtime khi `target_files > 384,000 B` (drop `local-coder`) vs `signoff_diff` (giữ `local-coder`).
2. **Live Outside Check (`OC-1`):**
   - Chạy trực tiếp `_apply_local_size_guard` và `--dry-run` trên các prompt thực tế của Hub & `ccba-legal-knowledge` (`prompt_grok_review_guardrails_diet_escaped_pr.md`, `prompt_grok_review_okf_v25_table_formula_remediation.md`, `prompt_grok_review_spoke_okf_v25_subgates.md`, cộng mô phỏng `signoff_diff` `325 KB`) xác nhận `100%` giữ `local-coder` đồng nhất giữa runtime và `--dry-run`.
