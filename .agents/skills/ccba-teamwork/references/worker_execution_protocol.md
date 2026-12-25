# Giao Thức Thực Thi Worker, Canary & Kiểm Định (`ccba-teamwork` — L3)

Tài liệu tham chiếu Level 3 cho [SKILL.md](../SKILL.md).

## 1. First-Unit Canary (`COND-03`) & Prompt Worker Chuẩn
- Với chiến dịch nhiều đơn vị đồng dạng dùng chung mẫu kickoff, chạy thử **1 đơn vị thật (Canary Unit)** đi trọn vòng `Kickoff -> Worker -> Single-Writer Patch -> Success Auditor -> verify-patch exit 0` và xác thực `canary_verdict` (`head_sha` + `kickoff_sha256`) theo Mục 10 [`docs/rules/execution_coordination_guardrails.md`](../../../../docs/rules/execution_coordination_guardrails.md#10-teamwork-orchestration-protocol-quy-chuẩn-điều-phối-đa-tác-nhân-dài-hạn).
- Prompt Worker bắt buộc có:
  1. `Exclusive File Scope` + đường dẫn nguồn gốc (**Original-Source-First**).
  2. **Routing Note** ($\le 30$ tokens theo `\S+`) tách khỏi **Quoted User Constraint** (tối đa `3` đoạn, mỗi đoạn $\le 500$ ký tự, tổng $\le 1200$ ký tự).
  3. **No Pre-mutation:** chỉ xuất patch Search-Replace vào `.system_generated/scratch/teamwork/{project}/worker_{N}/patch_{seam}.txt`:
     ```text
     FILE: <relative_path>
     <<<<<<< SEARCH
     <old_code>
     =======
     <new_code>
     >>>>>>> REPLACE
     ```
  4. Tiêu chí nghiệm thu cụ thể.

## 2. Phong Bì 5 Khóa & Trạng Thái Worker (`PATCHED | DROPPED | HANDBACK | INCOMPLETE`)
- 5 khóa chuẩn: `status`, `checked_files`, `out_of_scope_files`, `patch_path`, `reason` ($\le 300$ ký tự).
- `DROPPED`: file trong scope không còn lỗi; không sinh patch rỗng.
- `HANDBACK`: cần sửa file ngoài `Exclusive File Scope`; không tự vượt rào.
- `INCOMPLETE`: chạm timeout `10` phút; lưu log scratch, thu hẹp prompt hoặc leo thang `/boost`.

## 3. Ranh Giới Model Tiering & Carve-Out `ADR-0035`
- **Patch Workers:** bắt buộc dùng `invoke_subagent`, giữ `Model="inherit"`, cấm sửa cây mã nguồn chính & cấm gọi Git; chỉ ghi duy nhất `.system_generated/scratch/teamwork/{project}/worker_{N}/patch_{seam}.txt`.
- **Single-Writer Merge:**
  ```powershell
  python scripts/governance/apply_worker_patch.py --patch-dir .system_generated/scratch/teamwork/{project}/ --check-conflicts --apply --verify -c "python -m pytest [target_tests] -q" "python -m ruff check [target_paths]"
  ```
  (Không trỏ `--patch-dir` sang `.md/scratch/` vì engine quét đệ quy mọi `*.diff|*.patch|*.txt|*.json`.)
- **Khảo sát đọc tiền thực thi (`> 3` tệp qua `run_workflow`):** truyền tường minh `type_name="research"`, `workspace="inherit"`, đúng 3 công cụ đọc (`view_file`, `grep_search`, `read_resource`), `depth limit = 1`, `parallel <= 3` kèm `finish`, được phép `model="flash"`; cấm `workspace="branch"` thay Single-Writer.

## 4. Stateful Success Auditor Re-Verify
- `Success Auditor` giữ `Model="inherit"` & `workspace="inherit"`, chỉ đọc & chạy test cô lập theo `ADR-0035` (cấm tự áp dụng patch / sửa code / gọi Git đột biến).
- Khi xác minh lại sau vòng sửa lỗi 1, được phép tái sử dụng phiên hiện có qua `send_message` tối đa **1 lượt tái kiểm ngữ nghĩa**.
