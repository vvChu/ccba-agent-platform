# Release Feature — Quota-Lock CI Simulation, Walkthrough PR & Recovery Scripts

Tài liệu tham chiếu Level 3 cho `ccba-release-feature`, chứa chi tiết Cổng Dự phòng Quota-Lock 4 bước, quy trình xóa nhánh mồ côi remote, script tạo PR lưu trữ `walkthrough.md` và cơ chế khôi phục stash chống xung đột.

## 1. Cổng Dự Phòng Quota-Lock Fail-Closed (4 Cổng Bắt Buộc)

Chỉ được phép chuyển sang mô phỏng CI cục bộ trên bản sao sạch khi thỏa **đồng thời cả 4 cổng** (bất kỳ điều kiện nào sai hoặc không đọc được -> **DỪNG NGAY**):

1. **Cổng 1 — Chứng thực Quota-Lock qua API Trực tiếp (`statusCheckRollup` + `jobs` + `annotations`):**
   - Toàn bộ check fail trên PR phải là `CheckRun` có kết luận `FAILURE` (nếu có `StatusContext` hoặc job fail biên dịch, test hoặc lint -> **DỪNG**).
   - Trích xuất `<run_id>` và `<job_id>` từ `detailsUrl` (`actions/runs/<run_id>/job/<job_id>`, hoặc dự phòng `GET /repos/{owner}/{repo}/commits/<head_sha>/check-runs`), gọi `GET /repos/{owner}/{repo}/actions/runs/<run_id>/jobs` và `GET /repos/{owner}/{repo}/check-runs/<job_id>/annotations`.
   - Khẳng định mọi job fail đều có `steps == []` (`0` bước được chạy) và annotation mức `failure` chứa thông điệp khóa thanh toán/hạn mức (`account payments have failed` hoặc `spending limit needs to be increased`).
2. **Cổng 2 — Kiểm toán Ruleset & Branch Protection (Fail-Closed, Non-Truncated):**
   - Gọi REST trên `<default_branch>`: `GET /repos/{owner}/{repo}/branches/<default_branch>/protection`, `GET /repos/{owner}/{repo}/rulesets`, và `GET /repos/{owner}/{repo}/rules/branches/<default_branch>`. Nếu `HTTP 200`, xác nhận KHÔNG có `required_status_checks` đang `active`.
   - Nếu `HTTP 403`, truy vấn GraphQL (`gh api graphql`): `repository.rulesets(first: 20, includeParents: true)` (kèm `rules(first: 20)`) và `repository.branchProtectionRules(first: 20)`. Bắt buộc `HTTP 200`, không `errors`, không null, mọi `pageInfo.hasNextPage == false`, và không có `REQUIRED_STATUS_CHECKS` / `requiresStatusChecks`.
3. **Cổng 3 — Phê duyệt Tường minh của Người dùng** trước hoặc tại thời điểm xử lý PR.
4. **Cổng 4 — Mô phỏng CI trên Bản sao Sạch (`/tmp`):**
   - Clone nhánh PR ra `/tmp/ci-clean-...` và chạy `env -u CCBA_HUB_PATH -u HUB_PATH` trên container đúng kiến trúc gốc (`uname -m`) thuộc họ image trong workflow; job thiếu secret ghi `SKIPPED_NO_SECRETS`.
   - Khử toàn bộ token/password/certificate trước khi đăng lên PR qua `gh pr comment <PR> -F <tmp_report>` và xóa sạch `/tmp/ci-clean-*`.

## 2. Dọn Dẹp Nhánh Mồ Côi Remote Đã Merge (Bước 3.3b)

```bash
git fetch --prune
git ls-remote --heads origin "*[feature_keyword]*"
# CHỈ xóa nếu git log origin/<default_branch>..origin/[orphan_branch_name] --oneline trả về rỗng:
git log origin/<default_branch>..origin/[orphan_branch_name] --oneline
git push origin --delete [orphan_branch_name]
```

## 3. Quy Trình Tạo PR Lưu Trữ `walkthrough.md` (Bước 3.5)

Hook `pre-push` cấm push thẳng lên `<default_branch>` (`main`/`master`). Chỉ stage các đường dẫn được git track trên repo hiện tại (Hub hoặc Spoke):

```bash
python -c '
import pathlib, subprocess
remote = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True)
is_hub = "ccba-agent-platform" in remote.lower()
candidates = ["walkthrough.md", ".md/knowledge/reports/walkthrough.md", ".agents/proposals"]
tracked = [
    p for p in candidates
    if pathlib.Path(p).exists()
    and subprocess.run(["git", "ls-files", "--error-unmatch", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
]
print(f"is_hub={is_hub} tracked={tracked}")
'
```

Khi `is_hub=True` hoặc `len(tracked) > 0`:
- Nếu `<default_branch>` sạch (`ahead == 0`): tạo nhánh `docs/walkthrough-pr-[PR_NUMBER]` từ `<default_branch>`. Nếu thư mục gốc bận phiên song song (`RULE-4.21`): `git fetch --prune origin <default_branch>:<default_branch> && git worktree add -b docs/walkthrough-pr-[PR_NUMBER] <walkthrough_wt> origin/<default_branch>`.
- Lưu ý: `.md/knowledge/reports/walkthrough.md` dẫn về gốc bằng `../../../` (`RULE-2.4`) và không chứa `file:///` (`RULE-3.5`). Nếu có PR đồng đẳng cập nhật cùng file -> rebase lên `origin/<default_branch>` giữ nguyên mục PR đồng đẳng ở đầu, rồi đẩy bằng `git push --force-with-lease`.
- Kiểm định & mở PR:

```bash
git add -- <tracked_paths>
git commit -m "docs(walkthrough): record release feature PR #[PR_NUMBER] completion and review matrix"
git push -u origin docs/walkthrough-pr-[PR_NUMBER]
python -m ccba_harness door-triage <tracked_paths> --pr-body-file /tmp/pr_walkthrough_body.md --enforce-tradeoff-card
gh pr create --head docs/walkthrough-pr-[PR_NUMBER] --base <default_branch> --assignee "@me" --title "docs(walkthrough): record release feature PR #[PR_NUMBER] completion" -F /tmp/pr_walkthrough_body.md
gh pr checks --watch
```

Nếu dùng worktree cô lập, tách HEAD (`git -C <walkthrough_wt> checkout --detach && git worktree remove <walkthrough_wt> && git worktree prune`) rồi mới chạy `gh pr merge [WALKTHROUGH_PR_NUMBER] --squash && git push origin --delete docs/walkthrough-pr-[PR_NUMBER]` (hoặc REST fallback `gh api repos/{owner}/{repo}/pulls/<WALKTHROUGH_PR_NUMBER>/merge -X PUT -f merge_method=squash -f sha=<head_sha>` khi gặp lỗi GraphQL `projectCards` hoặc `HTTP 504`, và bỏ `--delete` nếu repo bật `delete_branch_on_merge: true`). Nếu `gh pr create` hoặc `gh pr checks` gặp lỗi GraphQL `504`, thực hiện theo **Mục 5** bên dưới.

## 4. Khôi Phục Tác Vụ Song Song Đã Stash (Bước 3.6)

```bash
git stash list --grep="wip: concurrent work before release PR #[PR_NUMBER]"
git stash pop stash@{N}
# Nếu xung đột merge khi pop lên <default_branch>, lập tức làm sạch working tree và giữ bản stash:
git reset --merge && git clean -df
```

## 5. Dự Phòng REST API Khi GraphQL Gặp `HTTP 504` Hoặc Lỗi `projectCards`

Khi `gh pr view`, `gh pr create`, `gh pr edit`, `gh pr checks`, hoặc `gh pr merge` thất bại do lỗi GraphQL `Projects (classic) is being deprecated` / `projectCards` hoặc `HTTP 504`/`502`/`503` trong khi REST API vẫn hoạt động, chuyển sang các lệnh `gh api` dưới đây (tự giải quyết `<owner>/<repo>` từ `git remote get-url origin`, không gọi `gh repo view`).

### 5.1. Phát hiện PR hiện tại theo nhánh

URL-encode ký tự đặc biệt (như dấu `/` trong tên nhánh) khi truyền `head=<owner>:<branch>`:

```bash
python -c "import subprocess, urllib.parse; b = subprocess.check_output(['git', 'branch', '--show-current'], text=True).strip(); print(urllib.parse.quote(f'<owner>:{b}', safe=':'))"
gh api --paginate "repos/<owner>/<repo>/pulls?state=open&head=<encoded_head>" --jq '.[0] | {number, title, state, head_sha: .head.sha}'
```

### 5.2. Tạo PR qua REST kèm kiểm tra Idempotency trước khi `POST`

Tuân thủ **Remote Mutation Idempotency Gate**: luôn truy vấn `GET` trước để tránh tạo PR trùng lặp nếu lệnh `gh pr create` trước đó đã tạo PR trên server nhưng bị timeout khi nhận phản hồi:

```bash
# 1. Truy vấn trước trên remote; nếu đã có PR_NUMBER -> tái sử dụng, KHÔNG gọi POST:
gh api --paginate "repos/<owner>/<repo>/pulls?state=open&head=<encoded_head>" --jq '.[0].number // empty'

# 2. Chỉ tạo PR khi bước (1) trả về rỗng:
gh api "repos/<owner>/<repo>/pulls" -X POST \
  -f title="<pr_title>" \
  -f head="<branch>" \
  -f base="<default_branch>" \
  -F body=@/tmp/pr_body.md \
  --jq '.number'
gh api "repos/<owner>/<repo>/issues/<PR_NUMBER>/assignees" -X POST -f "assignees[]=<owner_or_login>"
```

### 5.3. Kiểm tra trạng thái CI Checks qua REST (Fail-Closed)

Truy vấn cả Check Runs (GitHub Actions) lẫn Commit Statuses (nếu có) tại `<head_sha>` (lấy qua `git rev-parse HEAD`). Chỉ coi là xanh khi mọi check đã `completed` và không có `conclusion`/`state` lỗi:

```bash
git rev-parse HEAD
gh api --paginate "repos/<owner>/<repo>/commits/<head_sha>/check-runs" \
  --jq '{total_count, incomplete: [.check_runs[] | select(.status != "completed") | .name], failed: [.check_runs[] | select(.status == "completed" and (.conclusion | IN("success","neutral","skipped") | not)) | {name, conclusion}]}'
gh api "repos/<owner>/<repo>/commits/<head_sha>/status" \
  --jq '{state, statuses: [.statuses[] | {context, state}]}'
```

### 5.4. Merge PR qua REST (`RULE-2.21` compliant)

- Áp dụng thống nhất `-f merge_method=squash` (kể cả khi PR chạm `verify-ccba-*/SKILL.md` vì `sync_commit` đã neo tổ tiên `origin/<default_branch>` và khóa nội dung bằng `covered_sha256` LF).
- **Bảo toàn trailer `Escaped-From-PR` khi squash-merge:** Nếu PR thuộc nhóm `fix:`/`revert:` có khai báo `Escaped-From-PR: #<id>` (`!= none`) trong PR body, bắt buộc truyền thêm `-f commit_message` chứa `Escaped-From-PR: #<id>` và `Prior-Reviewed-By: <reviewer>` (hoặc `--body` khi dùng `gh pr merge --squash` trên nhánh nhiều commit) để `audit_peer_effectiveness.py` đọc trực tiếp được từ `git log`.
- Sau merge/pull hậu kiểm `git merge-base --is-ancestor -- <sync_commit>^{commit} HEAD` mã `0`.

```bash
gh api "repos/<owner>/<repo>/pulls/<PR_NUMBER>/merge" -X PUT \
  -f merge_method=squash \
  -f sha="<head_sha>"
# Khi PR fix:/revert: có Escaped-From-PR: #<id> (!= none) trong PR body:
# gh api "repos/<owner>/<repo>/pulls/<PR_NUMBER>/merge" -X PUT \
#   -f merge_method=squash -f sha="<head_sha>" \
#   -f commit_message=$'Escaped-From-PR: #<id>\nPrior-Reviewed-By: <reviewer>'
# Chỉ xóa nhánh remote nếu repo chưa bật delete_branch_on_merge=true:
# gh api "repos/<owner>/<repo>" --jq '.delete_branch_on_merge'
```

### 5.5. Cập nhật PR body, label và assignee qua REST (thay `gh pr edit`)

REST `issues/<PR_NUMBER>/assignees` yêu cầu login GitHub thực (không chấp nhận `@me`; tra login trước bằng `gh api user --jq .login`):

```bash
# Viết tệp tạm bằng single-quoted heredoc để tránh bash mở rộng backticks/`$0`, rồi PATCH:
# cat <<'EOF' > /tmp/pr_body.md
gh api "repos/<owner>/<repo>/pulls/<PR_NUMBER>" -X PATCH -F body=@/tmp/pr_body.md
# Gán / gỡ nhãn (URL-encode tên nhãn khi DELETE):
gh api "repos/<owner>/<repo>/issues/<PR_NUMBER>/labels" -X POST -f 'labels[]=in-progress'
gh api "repos/<owner>/<repo>/issues/<PR_NUMBER>/labels/<url-encoded-label>" -X DELETE
# Gán / gỡ assignee (thay <owner_or_login> bằng kết quả gh api user --jq .login):
gh api "repos/<owner>/<repo>/issues/<PR_NUMBER>/assignees" -X POST -f "assignees[]=<owner_or_login>"
gh api "repos/<owner>/<repo>/issues/<PR_NUMBER>/assignees" -X DELETE -f "assignees[]=<owner_or_login>"
```

## 6. Cô Lập `check_spoke_cleanliness.py` Khi Repo Có Cache UAT (`chrome_cdp_profile/`)

Nếu thư mục gốc Spoke chứa cache trình duyệt/UAT gitignored (ví dụ `tools/output/state/uat/chrome_cdp_profile/`) làm `[Module Size Budget]` báo giả, chạy kiểm tra trên detached `git worktree` cô lập rồi tháo ngay để không làm mất phiên UAT của người dùng:

```bash
git worktree add --detach /tmp/wt-clean-check HEAD
python scripts/_guardrails/check_spoke_cleanliness.py --path /tmp/wt-clean-check
git worktree remove /tmp/wt-clean-check && git worktree prune
```

## 7. Helper `process_safety` Cho Spoke & Lưu Ý Symlink `.venv`

- **Symlink `.venv` trên Spoke cũ:** Nếu `.gitignore` còn `.venv/` (có `/` cuối), gỡ symlink `.venv` trên linked worktree trước `--phase pre` và dùng `<main-repo>/.venv/bin/python` ở Cổng 0.2.
- **Thu hồi `pytest` mồ côi trên Spoke (không giả định `scripts/eval/*` tồn tại cục bộ):**
  ```bash
  python -c "import os, pathlib, sys; hub = pathlib.Path(os.environ.get('CCBA_HUB_PATH', '../ccba-agent-platform')).resolve(); (hub / 'scripts/eval/process_safety.py').is_file() and (sys.path.extend([str(hub), str(hub / 'packages/ccba-harness/src')]) or __import__('scripts.eval.process_safety', fromlist=['ensure_single_instance']).ensure_single_instance('pytest'))"
  ```
