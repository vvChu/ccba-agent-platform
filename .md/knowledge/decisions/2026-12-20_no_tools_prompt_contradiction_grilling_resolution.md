# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — Khử Mâu Thuẫn System Prompt `--no-tools` & Quy Ước Anchor Prompt

> **Ngày chốt:** 2026-12-20  
> **Trạng thái:** `[COMPLETED — PR #1106 @ 28120c1d (TRIHT 12/12 PASS, 8/8 CI PASS, Live Outside Check Ca B 165ac31b PASS)]`  
> **Cổng bàn giao:** `Fast-Path` (`2` tệp nguồn `ccba-harness`: `_peer_profiles.py`, `_peer_watchdog.py`, ước lượng `~15` LOC diff `<= 200` LOC, giữ `_peer_watchdog.py` ở `641/650` LOC) + unit tests + `1` câu quy ước trong `.md/peer_exchange/PEER_HANDSHAKE.md`  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in peer_prompt --out peer_verdict --json`): `MATCH` → `peer_dispatch.v1` (`ccba_harness:run_peer_dispatch_cli,run_peer_mcp_cli`)

---

## 1. Bối Cảnh & Dữ Kiện Thực Đo (`[đo thực tế]`)

1. **Mâu thuẫn system prompt ở Ca B (`1d7835b2`, `--profile audit_plan --no-tools --model local-coder`):**
   - Sau YAML frontmatter `---`, `local-coder` sinh thêm đoạn văn `"I will inspect the target files..."` kèm mảng JSON 5 tệp dù `no_tools=True`.
   - Kiểm tra trực tiếp `1d7835b2/system_prompt.txt` và [_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`#L541-L542`): `_resolve_profile_tool_policy()` khi `no_tools=True` trả nguyên `sys_prompt` gốc của profile chứa `BOUNDED_TOOL_BUDGET_PROMPT` (*"You have read-only tools (read_file, grep, list_dir)... Batch multiple parallel read_file/grep calls..."*), mâu thuẫn trực tiếp với `--disallowed-tools` / `--deny *`.
2. **Khe hở bỏ sót `Verbatim Evidence Lock` trên nhánh `tools=None`:**
   - Tại `prepare_effective_prompt_file()` (`_peer_watchdog.py:274`), điều kiện `if bool(opts.get("tools"))` bỏ qua hoàn toàn `inject_turn_budget_guidance()` khi `tools=None`. Do đó các lượt `--no-tools` và `audit_direct` trên `local-coder` chưa nhận được `Verbatim Evidence Lock` từ PR #1103.
3. **Điểm 2 (Ca A `8be45bd4`, đoán logic `is_same_family_model` ở `_peer_failover.py:70`):**
   - Cả `door_policy.py` và `_peer_failover.py` đều không nằm trong `target_files` của prompt Ca A. Không thêm post-verdict hay preflight regex scanner vì `_peer_telemetry.py` sát trần (`786/800` LOC) và kiểm tra ngữ nghĩa bằng regex dễ báo giả trên tệp ngoài workspace (ví dụ `custom_callbacks.py`).
4. **Ngân sách LOC hiện tại:**
   - `_peer_watchdog.py`: `640/650` LOC (chỉ dư 9 dòng — cần giữ gọn tuyệt đối).
   - `_peer_profiles.py`: `499/800` LOC (dư 300 dòng).

---

## 2. Biên Bản Quyết Định (`Q1`–`Q2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (`adapt_system_prompt_for_no_tools` & bảo toàn KV-cache `--resume`)** | Tạo hằng `NO_TOOLS_SYSTEM_NOTICE` (gồm lệnh cấm preamble/liệt kê file JSON dự kiến đọc + câu **`Verbatim Evidence Lock`**) và helper `adapt_system_prompt_for_no_tools(sys_prompt: str \| None) -> str \| None` tại [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py). Hàm thay thế chính xác khối `BOUNDED_TOOL_BUDGET_PROMPT` bằng `NO_TOOLS_SYSTEM_NOTICE`, giữ nguyên phase rubric đặc thù của từng profile (`APPROVE_PLAN`, `CODE_REVIEW`). Dùng chung `NO_TOOLS_SYSTEM_NOTICE` trong `PROFILE_SPECS["audit_direct"]["system_prompt"]`. Tại [_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`#L541-L542`), chỉ gọi helper khi **`not eff_resume`** để bảo toàn KV-cache prefix cho `--resume <sid> --no-tools`. | Sửa tận gốc mâu thuẫn system prompt, lấp khe hở `Verbatim Evidence Lock` cho cả `--no-tools` và `audit_direct`, giữ `_peer_watchdog.py` ở `641/650` LOC và bảo toàn 100% KV-cache khi `--resume`. |
| **Q2 (Điểm 2 — Quy ước anchor/`target_files`)** | Không viết preflight hay post-verdict regex scanner mới trong Python; chỉ bổ sung **1 câu quy ước ngắn** trong `.md/peer_exchange/PEER_HANDSHAKE.md` yêu cầu mọi tệp/hàm xuất hiện trong *Câu hỏi Kiểm toán Trọng tâm* phải có `file:line` anchor hoặc nằm trong `target_files` (đặc biệt khi fallback `local-coder` với `max_turns=4`). | Tuân thủ KISS, tránh false positive và giữ gọn micro-PR Fast-Path trong `2` tệp nguồn (`~15` LOC) + tests. |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Sẵn Sàng Khi Có `proceed`)

1. Tạo worktree cô lập `feat/no-tools-system-prompt-fix` từ `origin/main`.
2. **[_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`499` → `~515` LOC, trần `< 800`):**
   - Bổ sung hằng `NO_TOOLS_SYSTEM_NOTICE` chứa đầy đủ:
     - `"All tools (including local read_file, grep, list_dir, and bash) are disabled"`
     - `"do NOT output a preamble"` và cấm sinh danh sách JSON tệp cần inspect
     - Câu `Verbatim Evidence Lock` đồng nhất với `SYNTHESIS_FALLBACK_PROMPT` (`cite ONLY exact symbol names, module paths, numeric constants/rates, and code expressions observed verbatim in the prompt; mark anything unread as 'unverified'`).
   - Bổ sung helper `adapt_system_prompt_for_no_tools(sys_prompt: str | None) -> str | None`: nếu `sys_prompt` chứa `BOUNDED_TOOL_BUDGET_PROMPT`, thay thế chính xác khối đó bằng `NO_TOOLS_SYSTEM_NOTICE`; ngược lại trả nguyên văn.
   - Dùng `NO_TOOLS_SYSTEM_NOTICE` thay phần đuôi tương ứng trong `PROFILE_SPECS["audit_direct"]["system_prompt"]` (`#L423-L425`).
3. **[_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`640` → `641` LOC, bắt buộc `< 650`):**
   - Import `adapt_system_prompt_for_no_tools` từ `._peer_profiles`.
   - Tại `_resolve_profile_tool_policy()` (`#L541-L542`):
     ```python
     if no_tools:
         eff_sys = sys_prompt if eff_resume else adapt_system_prompt_for_no_tools(sys_prompt)
         return None, list(NO_TOOLS_DISALLOW_LIST), ["*"], eff_sys
     ```
4. **`.md/peer_exchange/PEER_HANDSHAKE.md`:**
   - Thêm 1 câu quy ước yêu cầu mọi tệp/hàm xuất hiện trong *Câu hỏi Kiểm toán Trọng tâm* phải có `file:line` anchor hoặc nằm trong `target_files`.
5. **Unit tests (`packages/ccba-harness/tests/test_peer_review_hardening.py`):**
   - `audit_plan` / `code_review` với `no_tools=True, eff_resume=None`: bỏ `BOUNDED_TOOL_BUDGET_PROMPT`, chứa `NO_TOOLS_SYSTEM_NOTICE` + `Verbatim Evidence Lock`, giữ nguyên phase rubric (`APPROVE_PLAN` / `CODE_REVIEW`).
   - `no_tools=True, eff_resume="sid-parent"`: giữ nguyên `sys_prompt` gốc (bảo toàn KV-cache).
   - `PROFILE_SPECS["audit_direct"]["system_prompt"]`: chứa `NO_TOOLS_SYSTEM_NOTICE` + `Verbatim Evidence Lock`, không chứa `BOUNDED_TOOL_BUDGET_PROMPT`.

---

## 4. Tiêu Chí Kiểm Chứng & Outside Check (Bắt buộc khi chạy `proceed`)

1. `wc -l packages/ccba-harness/src/ccba_harness/_peer_watchdog.py` — xác nhận `< 650` (`<= 642` LOC).
2. `pytest` (7 tệp peer & door) — 100% PASS.
3. `python -m ccba_harness verify-patch --preset ci` — `7/7` PASS.
4. `door-triage --logic-loc 15 packages/ccba-harness/src/ccba_harness/_peer_profiles.py packages/ccba-harness/src/ccba_harness/_peer_watchdog.py` — `PAVED_ROAD`.
5. **Outside Check (Live Replay Ca B không overlay thủ công):** Chạy lại `prompt_grok_peer_p1_failfast_local_qwen_plan.md` với `--profile audit_plan --no-tools --model local-coder`, kiểm chứng:
   - `system_prompt.txt` không còn `"You have read-only tools"` và có `NO_TOOLS_SYSTEM_NOTICE` + `Verbatim Evidence Lock`;
   - Body hậu YAML `---` không còn `"I will inspect the target files..."` hay mảng JSON liệt kê tệp;
   - Giữ nguyên `APPROVE_WITH_CONDITIONS`, `blk >= 1`, `~30s`.

---

## 5. Kết Quả Nghiệm Thu & Đóng Vòng (`[đo thực tế]`)

- **Pull Request:** [#1106](https://github.com/vvChu/ccba-agent-platform/pull/1106) (`28120c1d`, `--squash` từ `85ce74a3`, `4` files, `+81 / -6`, `ONE_WAY_DOOR` do `Streak: 3`, kèm `Tradeoff Card` ADR-0067).
- **CI & TRIHT:** `pytest` (`215 passed`), `verify-patch --preset ci` (`7/7 PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 `12/12` targets `PASS` (`root-tests`: `688 passed`), Cổng 0.3 `PASS`, GitHub Actions `8/8 PASS`.
- **Live Outside Check Ca B (`165ac31b`, `--profile audit_plan --no-tools --model local-coder`, không overlay thủ công):**

| Chỉ số | Trước PR #1106 (`1d7835b2`) | Sau PR #1106 (`165ac31b`) |
|---|---|---|
| `"You have read-only tools"` trong `system_prompt.txt` | `1` (mâu thuẫn) | **`0`** |
| `NO_TOOLS_SYSTEM_NOTICE` + `Verbatim Evidence Lock` | `0` | **`1` + `1`** |
| Body hậu YAML `---` | `"I will inspect..."` + JSON 5 file | **4 mục structured findings đầy đủ + Final Synthesis (`0` rác JSON)** |
| `reasoning_tokens` / `output_tokens` | `202` / `1,109` | **`3,903` (`19.3×`) / `5,830`** |
| Verdict / Recall | `APPROVE_WITH_CONDITIONS`, `blk=1`, `31.2s` | **`APPROVE_WITH_CONDITIONS`, `blk=1` (`COND-1` `tool_call_update`), `136.4s`** |
