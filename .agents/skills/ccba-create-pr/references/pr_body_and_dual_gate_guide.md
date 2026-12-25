# Khuôn Mẫu PR Body & Hướng Dẫn Dual-Gate CI (`ccba-create-pr` — L3)

Tài liệu tham chiếu Level 3 cho [SKILL.md](../SKILL.md).

## 1. Khuôn Mẫu PR Body Chuẩn (Show-Me Visual & Merge Danger)
Kiểm tra tồn tại [`.github/pull_request_template.md`](../../../../.github/pull_request_template.md) trước khi đọc (chữ thường trên Linux); nếu Spoke chưa có, dùng trực tiếp khuôn mẫu 3 phần sau kèm từ vựng từ `CONTEXT.md`:

```markdown
## Summary

<chọn góc nhìn trực quan nhỏ nhất: pseudocode, call tree, file tree, sơ đồ Mermaid, hoặc diff tập trung>

## Evidence

- **Before:** <test lỗi / output CLI cũ / ảnh chụp trước sửa>
- **After:** <test xanh / output CLI mới / ảnh chụp sau sửa>

## Merge Danger

**Door:** <One-way hoặc Two-way>
**Blast Radius:** <Localized | Package-wide | Monorepo-wide | Spoke-affecting>
```

Kèm danh sách commit: `git log origin/<default_branch>..HEAD --pretty=format:"- %s"`.

## 2. Fallback Thủ Công Khi Thiếu `gh`
Trích URL từ `git remote get-url origin`:
`https://github.com/<owner>/<repo>/compare/<default_branch>...<current_branch>` và in mẫu title + body để người dùng mở trên trình duyệt.

## 3. Dual-Gate CI, Zero-Polling Policy & Self-Healing (`Bước 4`)
- **Zero-Polling Policy (`RULE-4.8`):**
  - Nếu `gh pr checks <PR_NUMBER>` báo `no checks reported` ngay sau khi tạo PR, gọi **duy nhất** `schedule` (`DurationSeconds: 240`, không kèm tool khác trong cùng lượt).
  - Khi check đã đăng ký, chạy nền `gh pr checks <PR_NUMBER> --watch` (`WaitMsBeforeAsync: 500`) rồi **End Turn** để hệ thống đánh thức qua *Reactive Wakeup*.
  - Nếu dùng `schedule`, backoff `240s -> 60s`. **Cấm** vòng lặp `manage_task(status)`.
- **AI Code Reviewers (Copilot / Cursor Bugbot):**
  - Hub: `python scripts/validation/audit_pr_comments.py --pr <PR_NUMBER>`
  - Spoke: `python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validation/audit_pr_comments.py" --pr <PR_NUMBER>`
  - Không merge khi `reviewRequests` còn bot reviewer. Đối chiếu 10 Invariants tại [`.github/bugbot-rules.md`](../../../../.github/bugbot-rules.md) (Hub) hoặc `.agents/rules/bugbot-rules.md` (Spoke).
- **Self-Healing Loop:**
  - CI fail: `gh run view <RUN_ID> --log-failed` $\rightarrow$ vá $\rightarrow$ commit & push.
  - Bot comment: sửa code và giải trình vào `.md/knowledge/reports/walkthrough.md` kèm `review_id` (`PRR_...` hoặc inline comment `id` theo `RULE-4.10`; cấm `.md/walkthrough.md`).
