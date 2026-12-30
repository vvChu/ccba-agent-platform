---
title: "Grilling Resolution — Cô Lập Runtime `ccba-peer` MCP Qua Detached Sparse Worktree"
date: "2026-12-30"
status: "AWAITING_PROCEED"
pre_impl_audit: "local-coder 11c6a693 (1B/4A) -> signoff_diff e9422ce6 (FINAL_ACCEPT, Risk 2, 0 blocking)"
branch: "feat/peer-mcp-runtime-isolation"
base_commit: "b9d263fc"
door_classification: "ONE_WAY_DOOR"
adr_0061_seam: "peer_dispatch.v1"
adr_0061_index_sha256: "68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12"
---

# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Cô Lập Runtime `ccba-peer` MCP Qua Detached Sparse Worktree

## 1. Bối Cảnh & Mục Tiêu

- **Vấn đề gốc (`[đo thực tế]`):**
  - Cấu hình MCP trên host chạy `<hub>/.venv/bin/ccba-harness peer-mcp`, còn `packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py` (`_build_subprocess_env`, dòng 195–206) đặt `_PACKAGE_SRC_DIR` (trỏ vào working tree chính `/home/vvc/ccba/ccba-agent-platform/packages/ccba-harness/src` qua editable `.pth`) lên đầu `PYTHONPATH` trước khi spawn `[sys.executable, "-m", "ccba_harness", subcmd, *argv]`.
  - Khi một phiên song song checkout nhánh tính năng cũ/dirty trên working tree chính (ví dụ `feat/okf-v25-unified-pipeline-hardening` ở `71b4c576` với `46` tệp dirty), **toàn bộ** lời gọi `ccba-peer` MCP trên cả Hub lẫn mọi Spoke bị kéo lùi về mã nguồn `ccba_harness` cũ, không nhận các bản vá mới đã merge vào `origin/main` (như Wave 3 `PR #1203` @ `d9725342`).
  - Bắt các nhánh tính năng tự `git rebase main` chỉ để cập nhật MCP là giải pháp phần ngọn và rủi ro (fail trên dirty tree, viết lại lịch sử, vẫn tụt bản khi checkout nhánh cũ).
- **Mục tiêu:** Cắt đứt hoàn toàn sự phụ thuộc của runtime `ccba-peer` MCP vào nhánh đang checkout tại working tree chính, để mọi phiên làm việc luôn tự động hưởng mã `ccba_harness` mới nhất trên `origin/main` mà không nhân bản `.venv` và không khóa nhánh `main`.
- **Sự thật kỹ thuật đã kiểm chứng (`[đo thực tế]`):**
  - `packages/ccba-harness/src/ccba_harness/` có **0 import** từ các internal `ccba_*` package khác, nên `sparse-checkout` riêng `packages/ccba-harness` là đủ 100%.
  - `scripts/validation/check_release_cleanliness.py` không chặn linked `git worktree` nằm ngoài repo.
  - Thư mục XDG `${XDG_STATE_HOME:-~/.local/state}/ccba-peer` đã tồn tại sẵn với quyền `0700` (lưu `live_progress.log`).

## 2. Các Quyết Định Thiết Kế Đã Chốt (`Q1`–`Q3`)

### Q1 — Kiến Trúc Cô Lập Runtime (Detached Sparse Worktree + Shared `.venv`)
- Tạo một **detached `git worktree`** bền vững bám `origin/main` (`git worktree add --detach --no-checkout <runtime_dir> origin/main` kết hợp `git sparse-checkout set packages/ccba-harness`), dùng chung `.venv/bin/python` hiện có của Hub (`0 MB` trùng dependencies, không khóa ref nhánh `main`).
- Tách module leaf thuần stdlib [`packages/ccba-harness/src/ccba_harness/_peer_runtime.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_runtime.py) (đảm bảo `peer_mcp.py` giữ `< 660 / 800` LOC và mọi hàm `<= 50` LOC) để xử lý:
  - Chuẩn hóa đường dẫn runtime mặc định (`${XDG_STATE_HOME:-~/.local/state}/ccba-peer/runtime`), nhận override qua `CCBA_PEER_RUNTIME_DIR` / `CCBA_PEER_RUNTIME_SRC` / `CCBA_PEER_RUNTIME_MODE`.
  - Xác thực thư mục `src` hợp lệ (`<src>/ccba_harness/__init__.py` tồn tại, không chứa ký tự điều khiển/NUL).
  - Trong [`packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py) (`_build_subprocess_env`), ưu tiên đưa `resolve_peer_runtime_src()` lên đầu `PYTHONPATH` trước `_PACKAGE_SRC_DIR`.

### Q2 — Cơ Chế Đồng Bộ 2 Lớp (Safe-When-Idle + Cross-Process Lock + Release Trigger) & Phạm Vi
- **Lớp 1 — Tự động đồng bộ local trong `peer_mcp.py` (0-network, safe-when-idle & cross-process safe):**
  - Theo dõi bộ đếm `_active_dispatches` (bảo vệ bằng `threading.Lock`) quanh toàn bộ vòng đời subprocess trong `_execute_tool` / `_run_cli_subprocess`.
  - **Khóa liên tiến trình (`COND-01`):**
    1. Tái sử dụng `ccba_harness._mutex.FileMutexLock` trên tệp anh em `<runtime_dir.parent>/<runtime_dir.name>.sync.lock` (tuyệt đối không đặt bên trong git worktree để tránh bẩn `git status` hoặc cản `git worktree add`) bọc quanh mọi thao tác mutate git (`worktree prune` / `worktree add` / `sparse-checkout` / `checkout --detach`).
    2. Trên POSIX (`fcntl.flock`), mỗi active subprocess giữ `LOCK_SH` trên tệp anh em `<runtime_dir.parent>/<runtime_dir.name>.active.lock` suốt vòng đời (kernel tự nhả kể cả khi `SIGKILL`), còn `maybe_auto_sync_runtime()` thử `LOCK_EX | LOCK_NB` — nếu nhận `BlockingIOError` (tức tiến trình `peer-mcp` khác đang có subprocess chạy) thì bỏ qua sync an toàn giống `_ACTIVE_DISPATCHES > 0`; trên Windows bảo vệ bằng `FileMutexLock` + `_ACTIVE_DISPATCHES == 0`.
  - Ngay trước khi spawn subprocess mới, nếu runtime worktree đã tồn tại và rảnh cả in-process lẫn cross-process, so sánh SHA local của `origin/main` với `HEAD` của runtime worktree (`git rev-parse`, 0-network, `~3ms`). Nếu khác SHA $\rightarrow$ chạy `git -C <runtime_dir> checkout --detach --force <target_sha>` dưới lock rồi mới spawn subprocess.
- **Lớp 2 — Chủ động tại CLI & `/ccba-release-feature`:**
  - Thêm flag `--sync-runtime` (cùng `--runtime-dir`, `--hub-root`, `--ref`) vào `ccba-harness peer-mcp` (`run_peer_mcp_cli`):
    - **Chính sách resolve `--ref` fail-closed (`COND-02`):** Nếu truyền `--ref` tường minh khác `origin/main`, chỉ resolve đúng `<ref>^{commit}`. Với mặc định `origin/main`, chỉ fallback sang `main^{commit}` khi repo **không có remote `origin`** (ví dụ repo test local); nếu remote `origin` tồn tại mà thiếu `origin/main` thì fail-closed với thông báo rõ ràng. Output JSON ghi rõ `resolved_ref` và `sha`.
    - **Bảo vệ thư mục tồn tại & stale worktree (`COND-03`):** Nếu `<runtime_dir>` tồn tại nhưng không phải linked git worktree hợp lệ (không có tệp `.git` kiểu `gitdir:` hoặc `rev-parse --is-inside-work-tree` lỗi), từ chối ghi đè và báo lỗi tường minh gợi ý người dùng kiểm tra/di chuyển (`mv`/`rm -rf`) hoặc truyền `--runtime-dir` khác. Nếu `<runtime_dir>` không tồn tại, chạy `git -C <hub_root> worktree prune` trước `git worktree add` để dọn metadata mồ côi.
  - Bổ sung 1 bước ngắn trong [`.agents/skills/ccba-release-feature/SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md) (Bước 3.1 khi phát hành tại Hub): chạy `ccba-harness peer-mcp --sync-runtime` sau `git fetch --prune origin`.
- **Phạm vi:** Chỉ áp dụng cho `ccba-peer` (`sparse-checkout` riêng `packages/ccba-harness`), không thay đổi `ccba-legal-rag`.

### Q3 — Vị Trí XDG, Chuẩn Đa Máy (Fail-Open) & Cơ Chế Bypass Khi Dev
- **Đường dẫn mặc định không hardcode (`RULE-1.13`):** `${XDG_STATE_HOME:-~/.local/state}/ccba-peer/runtime` (Linux/macOS; Windows dùng `%LOCALAPPDATA%\ccba-peer\runtime` nếu `XDG_STATE_HOME` trống), override qua `CCBA_PEER_RUNTIME_DIR`.
- **Tự kích hoạt & Fail-Open đa máy:** Nếu `<runtime_dir>/packages/ccba-harness/src/ccba_harness/__init__.py` tồn tại thì `peer_mcp.py` tự ưu tiên dùng; nếu chưa từng chạy `--sync-runtime` hoặc thư mục bị xóa/hỏng thì fallback an toàn về `_PACKAGE_SRC_DIR` (`0` breaking change trên máy khác).
- **Cơ chế Bypass cho developer `ccba-harness`:**
  - `CCBA_PEER_RUNTIME_MODE=workspace`: bỏ qua runtime worktree và chạy thẳng `_PACKAGE_SRC_DIR` của workspace hiện tại (và bỏ qua auto-sync).
  - `CCBA_PEER_RUNTIME_SRC=<dir>`: ép dùng chính xác thư mục `src` chỉ định (bỏ qua auto-sync).
- **Triển khai host cục bộ sau khi merge:** Chạy `ccba-harness peer-mcp --sync-runtime` trên máy host và (tùy chọn) thêm `PYTHONPATH` vào `~/.gemini/config/mcp_config.json` của host để tiến trình cha `peer_mcp.py` cũng đọc từ runtime worktree sau lần reload MCP duy nhất.

## 3. Kế Hoạch Kiểm Chứng & Outside Checks

1. **Unit & Integration Tests (`packages/ccba-harness/tests/test_peer_mcp.py`):**
   - `resolve_peer_runtime_src`: ưu tiên `CCBA_PEER_RUNTIME_MODE=workspace`, `CCBA_PEER_RUNTIME_SRC`, `CCBA_PEER_RUNTIME_DIR`, XDG default, và fail-open về `_PACKAGE_SRC_DIR`.
   - `sync_peer_runtime`: tạo thật 1 bare remote + local repo + detached sparse worktree trong `tmp_path`, xác nhận chỉ checkout `packages/ccba-harness`, không khóa nhánh `main`, cập nhật đúng khi `origin/main` tiến lên commit mới, và trả về lỗi rõ ràng khi repo không hợp lệ.
   - Concurrency / Idle Guard: xác nhận khi `active_count > 0`, auto-sync bị bỏ qua (không bao giờ chạy `git checkout` giữa chừng); khi `active_count == 0`, auto-sync cập nhật trước khi spawn subprocess kế tiếp.
   - CLI contract parity (`test_cli_contract_parity.py`), `verify-patch --preset ci` (`8/8`), `validate_skills.py --enforce-gpi`, `wiki_health_linter.py`, `validate_docs.py --changed`.
2. **Live Outside Check (`OC-1`):**
   - Khi working tree chính `/home/vvc/ccba/ccba-agent-platform` đang đứng ở nhánh cũ `feat/okf-v25-unified-pipeline-hardening` (`71b4c576`, `DEFAULT_LOCAL_RESUME_MAX_TOKENS == 56000`, `46` tệp dirty), chạy `--sync-runtime` vào 1 thư mục thử nghiệm rồi chạy `peer_mcp._run_cli_subprocess` kiểm tra trực tiếp `DEFAULT_LOCAL_RESUME_MAX_TOKENS == 64000` và `"--no-memory"` từ `origin/main`, đồng thời xác nhận `git status --porcelain` tại working tree chính giữ nguyên 100%.
