---
name: ccba-create-pr
description: Kiểm tra chất lượng code (Shift-Left), Main Branch Guard, đẩy code và mở GitHub Pull Request kèm rào chắn Dual-Gate CI & Copilot Review
applies_to:
- Phần mềm
- Thẩm tra thiết kế
- Thiết kế
- Kiểm định
bundle: _core
scope: universal
posture: seam-exempt
tier: kernel
disable-model-invocation: true
command: /ccba-create-pr
user-invocable: true
metadata:
  version: "1.3.8"
  author: "CCBA Hub"
gpi:
  s: 3.0
  k: 3.0
  a: 1.0
  p: 1.0
triggers:
- create pr
- create-pr
- tạo pr
- mở pr
- ccba-create-pr
- pull request
---

# Kỹ năng: Tạo Pull Request Chuẩn CCBA Platform (CCBA Pull Request Flow)

Quy trình kiểm định chất lượng tại chỗ (Shift-Left Gate), bảo vệ nhánh chính (`<default_branch>`), đẩy mã nguồn, mở GitHub Pull Request và đồng hành Dual-Gate CI & AI Reviewers. *(Lệnh: `/ccba-create-pr`)*

---

## 🛡️ Bước 0: Main Branch Guard
1. Kiểm tra `git branch --show-current` và `git symbolic-ref --short refs/remotes/origin/HEAD` (xác định `<default_branch>`).
2. Nếu ở `<default_branch>` và có commit chưa push (`git log origin/<default_branch>..<default_branch> --oneline`) $\rightarrow$ **Retroactive Branch Creation** (`git branch <tên> && git reset --hard origin/<default_branch> && git checkout <tên>`) sau khi người dùng duyệt.
3. Nếu ở `<default_branch>` không có commit mới $\rightarrow$ dừng và nhắc dùng `/ccba-new-feature`.
- **Tiêu chí hoàn thành:** Toàn bộ commit nằm trên đúng nhánh tính năng, `<default_branch>` được bảo vệ.

---

## 🧪 Bước 1: Kiểm định Chất lượng Local Shift-Left Gate (`ADR-0058` / `ADR-0061`)
1. Xác nhận `git status --short` sạch (commit/stash nếu còn thay đổi dở dang).
2. Chạy kiểm chuẩn cục bộ:
   - **Hub:**
     ```bash
     python -m ccba_harness verify-patch --preset skill
     python -m ccba_harness verify-patch --preset code
     python -m pytest scripts/tests/ -q                   # nếu sửa scripts/
     python scripts/governance/sanitize_review_diff.py --base origin/<default_branch> --head HEAD --check
     ```
   - **Legal Spokes:** `python scripts/validate_legal_spoke.py`
   - **Software / Enterprise Spokes:** `python .agents/skills/verify-<spoke>/harness/runner.py` (nếu có) hoặc `python -m pytest tests/ -q && python scripts/_guardrails/check_spoke_cleanliness.py`.
   - **Reuse-First & Quarantine (`ADR-0061`):** Xác nhận diff tuân thủ Seam (`ccba-platform find-seam`, `index_sha256`) và không để lọt `# ccba:quarantine` thiếu issue hoặc quá hạn. Nếu diff chạm tệp được bảo vệ bởi verifier Profile-B, quét `rglob("verify-ccba-*/SKILL.md")` (gồm `packages/ccba-harness/.agents/skills/`) để re-anchor LF `covered_sha256` (giữ nguyên Base-Ancestor `sync_commit`).
   - **Nhánh chính bận (`RULE-4.21`):** Kiểm định và mở PR trên `git worktree` cô lập từ `origin/<default_branch>`.
- **Tiêu chí hoàn thành:** Mọi kiểm chuẩn cục bộ (`verify-patch`, scoped pytest, `sanitize_review_diff.py --check`, rà `# ccba:quarantine`) trả Exit Code `0`.

---

## 📤 Bước 2: Đẩy Mã Nguồn (`Push & Set Upstream`)
1. Nếu `origin` dùng `https://` và diff chạm `.github/workflows/`, kiểm tra `gh auth status` có scope `workflow` (`RULE-5.11`); thiếu $\rightarrow$ dừng và hướng dẫn `gh auth refresh -h github.com -s workflow`.
2. Đẩy nhánh: `git push -u origin <current_branch>`.
- **Tiêu chí hoàn thành:** Đã kiểm tra scope `workflow` (nếu áp dụng) và `git push` thoát mã `0`.

---

## 🚀 Bước 3: Khởi Tạo Pull Request & Cổng `ADR-0067`
1. Đọc khuôn mẫu **Show-Me Visual & Merge Danger `v1.3.0 #1120`** (đầy đủ `## Summary`, `## Evidence` với `- **Before:**` / `- **After:**`, và `## Merge Danger` với `**Door:**` / `**Blast Radius:**`) cùng fallback thủ công tại [`references/pr_body_and_dual_gate_guide.md`](references/pr_body_and_dual_gate_guide.md); ghi ra tệp tạm `<body_file>` (gắn `Closes #<id>` nếu có issue).
2. **Tiền kiểm `One-Way Door`, `TradeoffCard` & Post-Impl Peer Gate (`ADR-0067`):**
   ```bash
   python -m ccba_harness door-triage <changed_files> --pr-body-file <body_file> --enforce-tradeoff-card
   # Khi ONE_WAY_DOOR hoặc --wave-mode pre-live:
   python -m ccba_harness door-triage <changed_files> --pr-body-file <body_file> --enforce-tradeoff-card --require-post-impl-review
   ```
   Bắt buộc có bằng chứng Post-Impl `ccba-peer` (`code_review` / `arch_audit`, `blocking == 0`; nguyên tắc **`Plan != Post-Impl`**).
3. Chống trùng và mở PR qua REST (`RULE-4.21`, `RULE-5.11`):
   ```bash
   gh pr list --head <current_branch> --json number,url
   gh pr create --title "<Title>" -F <body_file> --base <default_branch> --head <current_branch> --assignee "@me"
   gh api repos/<owner>/<repo>/pulls/<PR_NUMBER> -X PATCH -F body=@<body_file>
   gh api repos/<owner>/<repo>/issues/<PR_NUMBER>/labels -f 'labels[]=in-progress' --silent
   ```
- **Tiêu chí hoàn thành:** `door-triage` đạt Exit Code `0`, không trùng PR, Pull Request được mở kèm link & mã số PR.

---

## 🔄 Bước 4: Đồng Hành Dual-Gate CI & Copilot Review
- Nạp đầy đủ `Zero-Polling Policy (RULE-4.8)` và `Self-Healing Loop` tại [`references/pr_body_and_dual_gate_guide.md`](references/pr_body_and_dual_gate_guide.md).
- Tóm tắt: dùng `gh pr checks <PR_NUMBER> --watch` (nền + End Turn) hoặc `schedule` backoff `240s -> 60s` (**cấm** polling `manage_task`); chạy `python scripts/validation/audit_pr_comments.py --pr <PR_NUMBER>` exit `0`; đối chiếu [`.github/bugbot-rules.md`](../../../.github/bugbot-rules.md) và giải trình bot comment vào `.md/knowledge/reports/walkthrough.md` kèm `review_id` (`RULE-4.10`).
- **Tiêu chí hoàn thành:** 100% CI xanh và `audit_pr_comments.py` thoát mã `0`.

---

## 🏁 Bước 5: Bàn Giao `/ccba-release-feature`
Cung cấp link PR và hướng dẫn người dùng gọi `/ccba-release-feature` để squash merge và đóng issue.
- **Tiêu chí hoàn thành:** Báo cáo nghiệm thu hoàn tất bàn giao.

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| [`references/pr_body_and_dual_gate_guide.md`](references/pr_body_and_dual_gate_guide.md) | Khuôn mẫu PR Body 3 phần, fallback thủ công, `Zero-Polling Policy` & `Self-Healing Loop` |
