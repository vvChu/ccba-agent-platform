# Quyết Định `/ccba-grilling` (`Q1`–`Q2`) — CommonMark Code-Span Stripper (`LinkAuditor`) & Đồng Bộ Ruff CI (`verify-patch --preset ci`)

> **Ngày chốt:** 2026-12-14  
> **Trạng thái:** `[IMPLEMENTED & VERIFIED — Ready for PR]`  
> **Cổng bàn giao:** Fast-Path (`2` tệp mã nguồn, `~27` LOC logic, `PAVED_ROAD`, không đổi Public Seam — `ADR-0067`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Nâng cấp trực tiếp trong `LinkAuditor` ([link_auditor.py](../../../scripts/governance/link_auditor.py)) và `verify-patch` ([verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py)) theo tinh thần KISS.

---

## 1. Bối cảnh & Bằng chứng thực đo (`[đo thực tế]`)

Rà soát 2 đề xuất kiểm định tất định từ bài học PR `#1088` (`M106`):

- **`LinkAuditor.extract_internal_links` ([link_auditor.py](../../../scripts/governance/link_auditor.py#L91-L111)):** Dòng `#L105` hiện dùng `re.sub` bắt từng cặp backtick đơn nên gặp inline code dùng double-backtick bọc quanh backtick đơn trên cùng dòng sẽ ăn vào khoảng trắng hai bên và làm đảo chẵn lẻ toàn bộ backtick phía sau, khiến ví dụ `[...](...)` bị nhận nhầm là broken link. Chạy thử bộ quét tuyến tính chuẩn CommonMark trên toàn Hub (`docs/`, `.agents/skills/`, `.md/knowledge/`) cho **`0` khác biệt hồi quy**.
- **Phạm vi Ruff giữa `verify-patch --preset ci` và CI GitHub Actions:** [verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L443-L444) hiện chỉ chạy `ruff check` và `ruff format --check` trên `packages/ scripts/governance/ tests/governance/`, trong khi [run_harness_evals.py](../../../scripts/eval/run_harness_evals.py#L279-L299) chạy trên toàn bộ `packages` và `scripts` (khiến lỗi `I001` ở `scripts/tests/` lọt qua local trước khi push). Đo thực tế trên Hub cho thấy chạy `ruff check` và `ruff format --check` trên `packages/ scripts/ tests/` (`955` files) đạt **`0` lỗi trong `0.02s`**.
- **Neo toàn vẹn `verify-ccba-harness` ([verify-ccba-harness/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L20-L33)):** Bắt buộc đồng bộ `covered_sha256` cho `verifier.py` (`#L27`) và giữ nguyên `sync_commit` (`2777d007f360bceae30ba68201079135843c4a99`).

---

## 2. Các Quyết Định Đã Chốt (`Q1`–`Q2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1** | Thay `re.sub` ở `LinkAuditor.extract_internal_links` bằng hàm quét tuyến tính chuẩn CommonMark `strip_inline_code_spans` (`~22` LOC, $O(N)$), không sửa `wiki_health_linter.py` | Khi gặp chuỗi $N$ dấu backtick mở, tìm đúng chuỗi $N$ dấu backtick đóng kế tiếp để loại bỏ span; nếu không có chuỗi đóng cùng độ dài $N$, giữ nguyên văn bản gốc (0 rủi ro ReDoS, 0 hồi quy trên Hub) |
| **Q2** | Mở rộng `ruff check` & `ruff format --check` trong `_resolve_ci_preset_commands` ([verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L443-L444)) sang `packages/ scripts/ tests/` và đồng bộ `covered_sha256` của `verifier.py`; chốt bàn giao theo **Fast-Path** | Bao phủ 100% phạm vi CI của `run_harness_evals.py` (`955` files trong `0.02s`), đồng bộ 1 dòng SHA-256 ở `verify-ccba-harness/SKILL.md` giữ `sync_commit` `2777d007`, không cần `audit_plan` (`2` file nguồn, `~27` LOC) |

---

## 3. Kế Hoạch Thực Thi & Kiểm Chứng (Trên `git worktree` cô lập sau `proceed`)

1. **`scripts/governance/link_auditor.py` & `scripts/tests/test_validate_docs.py`:**
   - Thêm hàm `strip_inline_code_spans` (`~22` LOC, `<= 50` LOC) và thay thế dòng `#L105` trong `extract_internal_links`.
   - Thêm unit tests kiểm chứng double-backtick bọc backtick đơn đứng trước sample markdown link, triple-backtick inline span, và backtick mở không đóng vẫn bắt được link thật phía sau.
2. **`packages/ccba-harness/src/ccba_harness/verifier.py`, `test_verify_patch.py` & `verify-ccba-harness/SKILL.md`:**
   - Cập nhật `_resolve_ci_preset_commands` (`#L443-L444`) thành `packages/ scripts/ tests/` cho cả `ruff check` và `ruff format --check`.
   - Cập nhật assertion trong [test_verify_patch.py](../../../packages/ccba-harness/tests/test_verify_patch.py#L318-L321) xác nhận `packages/ scripts/ tests/` có mặt trong `resolve_preset_commands("ci")`.
   - Cập nhật duy nhất `covered_sha256` của `verifier.py` trong [verify-ccba-harness/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L27) (giữ `sync_commit` `2777d007f360bceae30ba68201079135843c4a99`).
3. **Kiểm chứng bắt buộc sau chỉnh sửa cuối:**
   - Scoped `pytest`: `scripts/tests/test_validate_docs.py`, `packages/ccba-harness/tests/test_verify_patch.py`
   - `packages/ccba-harness/.agents/skills/verify-ccba-harness/harness/run_verify_harness.py`
   - `python -m ccba_harness verify-patch --preset ci`
   - `door-triage` (`PAVED_ROAD`) và `sanitize_review_diff.py --base origin/main --head HEAD --check`.
