---
name: ccba-teamwork
description: Điều phối đa tác nhân dài hạn (Teamwork Multi-Agent Framework) theo 4 giai đoạn và 3 vai trò tối giản (Orchestrator, Workers, Auditor), cưỡng chế Workers Read-Only Sandbox và kiểm toán phân vùng tệp hậu hợp nhất.
keywords:
- teamwork
- ccba-teamwork
- điều phối nhóm
- multi-agent
- team sheet
- parallel milestones
- seam ownership
tier: orchestrator
is-orchestrated: true
user-invocable: true
command: /ccba-teamwork
disable-model-invocation: true
bundle: _core
scope: universal
posture: seam-exempt
seam_ids:
  - harness_verify.v1
metadata:
  version: "1.3.0"
  author: "CCBA Hub"
triggers:
- teamwork
- ccba-teamwork
- điều phối nhóm
- multi-agent
- team sheet
- parallel execution
---
# 👥 Kỹ năng: ccba-teamwork (Điều Phối Đa Tác Nhân Dài Hạn)

Điều phối tác vụ quy mô lớn theo **Teamwork Multi-Agent Framework** (ADR-0053): 3 vai trò tối giản, loại bỏ merge conflict, bảo vệ context budget và tách bạch trách nhiệm con người với AI subagents.

## 🏛️ Mô Hình 3 Vai Trò Tối Giản (KISS Hierarchy)

1. **🎯 Orchestrator (Nhạc Trưởng — Duy nhất Orchestrator có quyền ghi):** Phỏng vấn mục tiêu, lập `team_sheet.md`, chia batch ($\le 3$ workers/batch), và hợp nhất patch nguyên tử qua `scripts/governance/apply_worker_patch.py` (**Single-Writer Protocol — ADR-0053**).
2. **⚙️ Workers (Read-Only Sandbox + Scratch Output):** Chỉ đọc file trong `Exclusive File Scope`, **cấm sửa cây mã nguồn chính & cấm gọi Git**, xuất patch Search-Replace vào `.system_generated/scratch/teamwork/{project}/worker_{N}/patch_{seam}.txt`.
3. **🔍 Success Auditor (Kiểm Định Độc Lập):** Chạy scoped tests, Maskara, và Post-Merge Diff Audit (`git diff --name-only`).

## 📋 Tiêu Chí Hoàn Thành

1. Hoàn tất phỏng vấn hoặc **Spec-Ready Intake** (`[skip-interview]` + tệp plan/spec trên đĩa), tạo `.agents/teams/[project]_team_sheet.md` đủ 2 lớp (**Accountability Mapping** 11 Ghế CCBA Charter 2026 + **Worker Assignments**).
2. Mọi Worker tuân thủ Worker Cap ($\le 3$), Exclusive Seam Ownership và Read-Only Sandbox.
3. Single-Writer hợp nhất không xung đột, **Success Auditor Gate** (`verify-patch`, Maskara, diff audit, `compile_catalog.py`) đều Exit Code `0` (**ADR-0058**).

---

## 🛠️ Quy Trình Thực Hiện 4 Giai Đoạn

### Giai Đoạn 1: Phỏng Vấn, Reuse-First (`ADR-0061`) & Peer Plan Audit
- Chốt mục tiêu, Non-Goals, Seams, phân quyền 11 Ghế CCBA (`TRUONG_PHONG_*`, `CHU_TRI_*`, `KY_SU_THUC_THI`, `CO_VAN_PHAP_LY_QA`, `IDOP_LEAD`, `GIAM_DOC`), hoặc kích hoạt `[skip-interview]` nếu đã có spec đọc được (ghi `Interview Mode: spec-ready (source: <path>)`).
- **Reuse-First Gate (`ADR-0061`):** Trước khi phân rã Seams, chạy `ccba-platform find-seam --in <t> --out <t> --json`, ghi `index_sha256` vào `team_sheet.md`; cấm `# ccba:quarantine` thiếu issue và time-box.
- **Peer Architecture Audit (`ADR-0067`):** Với chiến dịch lớn, gửi `.md/peer_exchange/prompt_grok_plan_<project>.md` qua MCP `ccba-peer` (`peer_dispatch`, `profile: "arch_audit"`) hoặc `ccba-harness peer-dispatch --profile arch_audit`.
- **Tiêu chí hoàn thành:** Rõ mục tiêu, Non-Goals, receipt `find-seam` (`index_sha256`) và phân quyền phê duyệt.

### Giai Đoạn 2: Khởi Tạo Team Sheet
- Đọc [`resources/team_sheet_template.md`](resources/team_sheet_template.md), tạo `.agents/teams/[project_slug]_team_sheet.md`.
- Thực hiện File-path Pre-Check cho từng Worker, chia batches nếu $> 3$ workers.
- **Tiêu chí hoàn thành:** Tệp `team_sheet.md` hoàn chỉnh với danh sách file độc quyền từng Worker.

### Giai Đoạn 3: Thực Thi Song Song Độc Quyền
- Nạp đầy đủ chi tiết `First-Unit Canary (COND-03)`, `Routing Note / Quoted User Constraint`, phong bì 5 khóa (`PATCHED | DROPPED | HANDBACK | INCOMPLETE`), carve-out `ADR-0035`/`run_workflow` và `Stateful Auditor Re-Verify` tại [`references/worker_execution_protocol.md`](references/worker_execution_protocol.md).
- Dispatch Workers qua `invoke_subagent` (`Model="inherit"`, tối đa 3/batch), hợp nhất nguyên tử bằng `apply_worker_patch.py --check-conflicts --apply --verify` (từ chối Line Collision, rollback nếu Semantic Conflict).
- **Tiêu chí hoàn thành:** Toàn bộ workers kết thúc hợp lệ và Orchestrator hợp nhất patch không xung đột.

### Giai Đoạn 4: Cổng Kiểm Định Nghiệm Thu (`ADR-0058` / `ADR-0067`)
1. `python -m ccba_harness verify-patch --preset code`
2. `python scripts/governance/check_spoke_leakage.py`
3. `git diff --name-only HEAD~1` (đối chiếu file scope trong `team_sheet.md`)
4. `python scripts/governance/compile_catalog.py`
5. **Post-Impl Gate (`ADR-0067`):** Với `ONE_WAY_DOOR` / `pre-live`, bắt buộc chạy `ccba-harness door-triage --require-post-impl-review` kèm `TradeoffCard` và phiên mới Post-Impl `ccba-peer` (`code_review` / `arch_audit`, `blocking == 0`; nguyên tắc **`Plan != Post-Impl`**), đối soát 3 nhãn `[ADOPT_AS_IS]` / `[ADOPT_ADAPTED]` / `[REBUT_WITH_EVIDENCE]`.
6. Cập nhật `team_sheet.md` sang `COMPLETED`.
- **Tiêu chí hoàn thành:** 4 cổng kiểm định và cổng `ADR-0067` (nếu `ONE_WAY_DOOR`/`pre-live`) thoát mã `0`.

## ⚠️ Rào Chắn An Toàn Bắt Buộc
1. **Cấm Subagent Ghi Cây Mã Chính:** Chỉ Orchestrator ghi đĩa; Workers xuất scratch.
2. **Worker Cap $\le 3$:** Chia batch nếu vượt quá.
3. **Phân Biệt `/boost` vs `/ccba-teamwork`:** `/boost` cho bài toán sâu đơn lẻ; `/ccba-teamwork` cho điều phối đa luồng độc lập.

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| [`resources/team_sheet_template.md`](resources/team_sheet_template.md) | Khuôn mẫu `.agents/teams/[project]_team_sheet.md` (2 lớp Accountability + Worker Assignments) |
| [`references/worker_execution_protocol.md`](references/worker_execution_protocol.md) | Canary `COND-03`, Routing Note, phong bì 5 khóa, carve-out `ADR-0035`/`run_workflow`, và Stateful Auditor Re-Verify |
