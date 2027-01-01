---
name: ccba-release-feature

description: Merge PR, cleanup branch, auto-close local issues và cập nhật walkthrough
applies_to:
- Phần mềm
bundle: _core
scope: universal
posture: seam-exempt
tier: orchestrator
is-orchestrated: true
user-invocable: true
disable-model-invocation: true
command: /ccba-release-feature
metadata:
  version: "1.3.17"
  author: "CCBA Hub"
triggers:
- release
- merge PR
- phát hành
---
# Workflow: Release Feature

Tích hợp mã nguồn (merge PR), đối soát review, đóng issue và dọn dẹp môi trường theo **Giao thức TRIHT**.

---

## Bước 0: Kiểm Soát Buồng Kín (Hermetic Pre-release Gate — TRIHT)

1. **Cổng 0.1 — Cleanliness Lock:**
   ```bash
   python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validation/check_release_cleanliness.py" --phase pre --repo-root .
   ```
   Nếu dirty vì tác vụ song song: `git stash push -u -m "wip: concurrent work before release PR #[PR_NUMBER]"`.
   *Cô lập `git worktree` (`RULE-4.21`):* Khi gốc đứng khác `<default_branch>` hoặc `ahead > 0`, dùng `git worktree` cô lập từ `origin/<default_branch>`, tháo worktree trước khi merge (gỡ symlink `.venv` cũ nếu cần — xem Mục 6 L3).
2. **Cổng 0.2 — Slow Integration Tests:**
   - **Hub:** `python scripts/eval/run_isolated_tests.py --all --stress` (trong worktree: dùng `<main-repo>/.venv/bin/python`).
   - **Legal Spokes:** `python scripts/validate_legal_spoke.py`.
   - **Software/Governance Spokes:** chạy `python .agents/skills/verify-<spoke>/harness/runner.py` hoặc `python -m pytest tests/ -q` (thêm `--dist=loadfile` nếu CI dùng `pytest-xdist`) kèm `python scripts/_guardrails/check_spoke_cleanliness.py`.
3. **Cổng 0.3 — Post-Test Teardown:**
   ```bash
   python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validation/check_release_cleanliness.py" --phase post --repo-root .
   ```
**Tiêu chí hoàn thành:** Cả 3 cổng `0.1`, `0.2`, `0.3` đều thoát mã `0`.

---

## Bước 1: Đối Soát & Merge PR (`ADR-0061` / `ADR-0067`)

1. **Triage, `TradeoffCard` & Quarantine Check:**
   ```bash
   git branch --show-current && gh pr view --json number,title,state,headRefName,body
   python -m ccba_harness door-triage <changed_files> --pr-body-file <body_file> --enforce-tradeoff-card
   # Khi ONE_WAY_DOOR hoặc pre-live (Plan != Post-Impl: bắt buộc Post-Impl ccba-peer blocking == 0):
   python -m ccba_harness door-triage <changed_files> --pr-body-file <body_file> --enforce-tradeoff-card --require-post-impl-review
   ```
   Xác nhận diff tuân thủ Seam (`ccba-platform find-seam`, `index_sha256`) và không để lọt `# ccba:quarantine` thiếu issue hoặc quá hạn (`ADR-0061`). Khi `gh pr view`/`edit` lỗi GraphQL `504`/`projectCards`, dùng REST ở Mục 5 `references/release_scripts_and_recovery.md`.
2. **CI Checks (`Zero-Polling Policy`):** Pending $\rightarrow$ `gh pr checks --watch` + End Turn. REST fallback & 4 cổng Quota-Lock xem `references/release_scripts_and_recovery.md`.
3. **Review Gate:** Kiểm tra `reviewRequests`/`reviews` xong rồi chạy `python "${CCBA_HUB_PATH:-../ccba-agent-platform}/scripts/validation/audit_pr_comments.py"`. Giải trình vào `.md/knowledge/reports/walkthrough.md` kèm `review_id` (`RULE-4.10`).
4. **Chiến lược Merge (`RULE-2.21`):**
   - Nhờ `Base-Ancestor` (`verify-ccba-*/SKILL.md` neo `sync_commit` + `covered_sha256` LF), dùng `gh pr merge --squash --delete-branch` an toàn cho toàn bộ PR; hậu kiểm `git merge-base --is-ancestor -- <sync_commit>^{commit} HEAD`.
   - *Ngoại lệ `git worktree` cô lập (`RULE-4.21`):* chạy `gh pr merge [PR_NUMBER] --squash` (không kèm `--delete-branch`), tháo worktree sau merge và **chỉ** xóa nhánh khi merge thoát mã `0` (`gh pr merge [PR_NUMBER] --squash && git branch -D <branch> && git push origin --delete <branch>` nếu `delete_branch_on_merge=false`; cấm chạy xóa nhánh rời khi merge fail để tránh GitHub auto-close PR). REST fallback: `merge_method=squash` (Mục 5.4 L3; với PR `fix:`/`revert:` có `Escaped-From-PR: #<id>` trong PR body, bắt buộc truyền kèm `commit_message` chứa `Escaped-From-PR` và `Prior-Reviewed-By` để không bị rơi trailer khi squash-merge).
**Tiêu chí hoàn thành:** CI xanh, `audit_pr_comments.py` sạch, PR đã merge.

---

## Bước 2: Cập Nhật Walkthrough
Lấy `git log origin/<default_branch>..HEAD --oneline`, ghi tóm tắt thay đổi và bằng chứng vào `walkthrough.md` / `.md/knowledge/reports/walkthrough.md`.
**Tiêu chí hoàn thành:** `walkthrough.md` đã cập nhật.

---

## Bước 3: Đồng Bộ, Đóng Issue & Dọn Dẹp
1. Kiểm tra `git status --porcelain`, thu hồi `pytest` mồ côi:
   ```bash
   python -c "from scripts.eval.process_safety import ensure_single_instance; ensure_single_instance('pytest')"
   ```
   *(Spoke: gọi `scripts/eval/process_safety.py` qua `$CCBA_HUB_PATH` — xem Mục 7 L3.)* Đồng bộ `<default_branch>` (`git pull` nếu sạch, hoặc `git fetch --prune origin <default_branch>:<default_branch>`), `git branch -D [feature_branch_name] && git fetch --prune`. Nếu phát hành tại Hub, chạy thêm `ccba-harness peer-mcp --sync-runtime` để đồng bộ detached runtime worktree cho MCP `ccba-peer` lên `origin/main`.
2. Dọn nhánh remote đã merge 100% và chạy `sync_spoke.py --spoke [spoke_path] --sync-item ccba-release-feature --apply` (nếu tại Hub).
3. Đóng `.md/knowledge/issues/issue-XXX.md` (`status: closed`), cập nhật `.agents/proposals/`, và chạy `python scripts/governance/compile_catalog.py`.
4. Tạo PR `docs/walkthrough-pr-[PR_NUMBER]` (nếu tracked) kèm `door-triage --enforce-tradeoff-card` + `validate_docs.py`, khôi phục stash (`references/release_scripts_and_recovery.md`).
**Tiêu chí hoàn thành:** `<default_branch>` đồng bộ, branch dọn sạch, issue đóng, stash khôi phục an toàn.

---

## Bước 4: Thông Báo Hoàn Tất
Báo cáo rõ 4 trạng thái: đã merge, đã dọn branch, đã đóng issue, đã lưu trữ `walkthrough.md`.
**Tiêu chí hoàn thành:** Thông báo đủ 4 trạng thái.

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| [`references/release_scripts_and_recovery.md`](references/release_scripts_and_recovery.md) | 4 cổng Quota-Lock, dọn nhánh remote, PR `walkthrough.md`, khôi phục stash, REST fallback (`504`/`projectCards`) & Spoke helper |
