# CCBA Execution Coordination Guardrails & Multi-Agent Protocol

> **Tài liệu Tham chiếu Quy chuẩn Điều phối Đa Tác nhân & Remote (Layer 2 — SSOT)**  
> Áp dụng cho các tác vụ phối hợp đa máy, khóa claim, PR pipeline, reasoning escalation và giao thức ủy quyền ngang hàng trên CCBA Platform.  
> Đối với quy chuẩn thực thi cục bộ, kiểm thử và quản trị tiến trình nền, xem [`docs/rules/execution_runtime_guardrails.md`](execution_runtime_guardrails.md).

## 🧭 Bảng Điều Hướng Nhanh (Coordination Navigation Index)

| Nhóm Quy Chuẩn (Category) | Các Mục Quy Chuẩn (Sections) |
| :--- | :--- |
| **I. Tác Nhân & Điều Phối** | [9. Boost Deep Reasoning Protocol](#9-boost-deep-reasoning-protocol--escalation-gate) · [10. Teamwork Orchestration Protocol](#10-teamwork-orchestration-protocol-quy-chuẩn-điều-phối-đa-tác-nhân-dài-hạn) |
| **II. GitHub & Khóa Claim Đa Máy** | [12. Safe GitHub CLI Input & Query](#12-safe-github-cli-input--query-parameterization-guardrails-quy-chuẩn-nhập-liệu--truy-vấn-an-toàn-cho-github-cli) · [13. Multi-Client Issue & PR Coordination](#13-multi-client-issue--pull-request-coordination-protocol-quy-chuẩn-điều-phối-issue-và-pr-đa-máy--khóa-nhận-việc) |
| **III. Hợp Đồng Seam, PR & Giao Thức Peer** | [18. Pre-Flight Seam Inventory (ADR-0061)](#18-pre-flight-seam-inventory--fast-path-policy-chính-sách-tiền-thẩm-định-kế-hoạch--miễn-trừ-nhanh) · [19. Atomic Micro-PR Pipeline & AI Review](#19-atomic-micro-pr-pipeline--read-only-advisory-ai-review-guardrail-quy-chuẩn-pr-nguyên-tử--rào-chắn-ai-review-chỉ-đọc) · [20. Level-2 Peer Agent Delegation](#20-level-2-peer-agent-delegation-protocol-grok--antigravity-cost-turn--liveness-guardrails---adr-00630065) |
| **IV. Thực Thi Cục Bộ & Runtime** | Xem tài liệu bổ trợ: [`execution_runtime_guardrails.md`](execution_runtime_guardrails.md) (Mục 1–8, 11, 14, 15, 16, 17) |

---

## 9. Boost Deep Reasoning Protocol & Escalation Gate
- Kích hoạt **Boost Deep Reasoning** (`/boost`) khi gặp: (1) Concurrency & Race Conditions; (2) Polyglot Monorepo Deep Refactoring đa package; (3) Thẩm định Pháp lý & Xung đột Quy chuẩn đa ngành (Luật Xây dựng `135/2025/QH15`, NĐ `217/2026/NĐ-CP`, Luật PCCC `55/2024/QH15`, NĐ `105/2025/NĐ-CP`, QCVN 06, TCVN 3890); hoặc (4) Chạm ngưỡng TDD Retry Cap (Mục 3 `execution_runtime_guardrails.md`).
- **Mẫu Deep Problem Brief:**
  ```markdown
  ### 🔬 Deep Problem Brief
  - **Vấn đề cốt lõi (Failure Manifest):** [Mô tả ngắn gọn lỗi kỹ thuật/test fail]
  - **Các giả thuyết đã kiểm chứng & Thất bại (Tested Hypotheses):** [2-3 cách sửa đã thử và lý do fail]
  - **Vùng ảnh hưởng (Seams Involved):** [Danh sách files / classes / functions liên quan]
  - **Logs / Error Trace:** [Trích đoạn log lỗi then chốt]
  - **Khuyến nghị hành động:** [Đề xuất kích hoạt `/boost` kèm brief này]
  ```
- **Rào chắn An Toàn Đa Tác Nhân (Two-Layer Sub-Agent Guardrail — ADR-0035):**
  1. **Depth Limit = 1:** Cấm subagent tự khởi tạo thêm subagent con.
  2. **Tool Scoping:** Subagents chỉ có quyền đọc (`view_file`, `grep_search`) và chạy test cô lập; cấm sửa file hoặc chạy lệnh Git đột biến.
  3. **Max Workers = 3:** Tối đa 3 subagents chạy song song trong một phiên điều tra.

---

## 10. Teamwork Orchestration Protocol (Quy Chuẩn Điều Phối Đa Tác Nhân Dài Hạn)
- Khi triển khai dự án lớn đa seams (ADR-0053), áp dụng mô hình **3 Vai Trò Tối Giản**:
  1. **Orchestrator (Nhạc Trưởng):** Lập `team_sheet.md`, điều phối workers, tổng hợp kết quả, và là **tác nhân duy nhất có quyền ghi codebase / commit Git** (Single-Writer Invariant).
  2. **Workers (Tác Nhân Thực Thi):** Tối đa **3 workers/batch** chạy song song (tuân thủ ADR-0035, thời hạn tối đa **10 phút/worker**), xuất kết quả nháp vào `.system_generated/scratch/worker_{N}/`.
  3. **Success Auditor (Kiểm Định Nghiệm Thu):** Chạy kiểm thử cô lập, quét Maskara, và đối chiếu `git diff --name-only` với phạm vi khai báo trong `team_sheet.md` (chống Seam Boundary Leakage).
- **Cơ chế Khôi phục & Phân định Ranh giới:**
  - Nếu worker quá hạn hoặc suy thoái ngữ cảnh, Orchestrator đánh dấu milestone là `"INCOMPLETE"` và khởi động lại với phạm vi thu hẹp hoặc kích hoạt `/boost` (Escalation UP cho bế tắc sâu đơn lẻ) trước khi tiếp tục `/ccba-teamwork` (Coordination OUT cho đa luồng công việc).
- **Thử Nghiệm Đơn Vị Đầu Tiên & Phán Quyết Gắn SHA (First-Unit Canary & SHA-Bound Verdict — Pstack v0.15.36 & COND-03):**
  - Khi chiến dịch gồm nhiều đơn vị công việc đồng dạng (cùng kickoff template, chỉ khác `unit_id`), trước khi fan-out hàng loạt, Orchestrator bắt buộc chạy **1 đơn vị thật (Canary Unit)** trên cây làm việc hiện tại đi trọn vòng local: `Kickoff -> Worker -> Single-Writer Patch -> Success Auditor -> verify-patch exit 0`.
  - Ghi nhận biên lai `canary_verdict` gồm `{head_sha, unit_id, kickoff_sha256, verify_command, exit_code: 0}`. Chỉ được phép fan-out các batches còn lại khi commit hiện tại (`git rev-parse HEAD`) còn bằng `head_sha` và mã băm của kickoff template còn bằng `kickoff_sha256` (nếu commit đầu nhánh hoặc template thay đổi, bắt buộc chạy lại Canary). Quá trình Canary và Fan-out luôn giữ nguyên 1 Single-Writer mỗi batch, tuân thủ Claim Lock, Remote Mutation Idempotency và `--force-with-lease`.

---

## 12. Safe GitHub CLI Input & Query Parameterization Guardrails (Quy Chuẩn Nhập Liệu & Truy Vấn An Toàn cho GitHub CLI)

### 12.1. Safe File-Based Input Invariant for Mutations (`-F` / `--body-file`)
- Khi gọi `gh issue comment`, `gh issue create`, `gh pr create`, `gh pr comment` có nội dung nhiều dòng hoặc Markdown:
  - **Nghiêm cấm:** Truyền chuỗi trực tiếp qua `--body "..."` (dễ lỗi shell expansion/backticks).
  - **Bắt buộc:** Ghi vào tệp tạm (hoặc truyền qua `--body-file - << 'EOF'` với single-quoted heredoc) rồi gọi `-F` / `--body-file`:
    ```bash
    gh issue comment <issue_id> -F .md/scratch/comment_<issue_id>.md
    gh pr create --title "..." -F .md/scratch/pr_body.md
    ```

### 12.2. Safe JSON Parameterization & REST Mutations (`RULE-5.11`)
- **GraphQL Deprecation Invariant (`RULE-5.11`):** Tuyệt đối không gọi `gh issue view <id>` hoặc `gh pr view <id>` thiếu cờ `--json`, và không dùng `gh pr edit` / `gh issue edit` khi GitHub GraphQL trả lỗi `Projects (classic) is being deprecated` / `projectCards` (dùng `gh api user --jq .login` lấy `<login>` trước cho `assignees`):
  ```bash
  gh issue view <id> --json number,title,state,assignees,labels,body,comments
  gh pr view <id> --json number,title,state,headRefName,baseRefName,mergeable,reviewRequests
  gh api "repos/<owner>/<repo>/pulls/<id>" -X PATCH -F body=@<body_file>
  gh api "repos/<owner>/<repo>/issues/<id>/labels" -X POST -f 'labels[]=in-progress'
  gh api "repos/<owner>/<repo>/issues/<id>/labels/<url-encoded-label>" -X DELETE
  gh api "repos/<owner>/<repo>/issues/<id>/assignees" -X POST -f "assignees[]=<login>"
  gh api "repos/<owner>/<repo>/issues/<id>/assignees" -X DELETE -f "assignees[]=<login>"
  ```

---

## 13. Multi-Client Issue & Pull Request Coordination Protocol (Quy Chuẩn Điều Phối Issue và PR Đa Máy & Khóa Nhận Việc)

### A. Khóa Nhận Việc Cho GitHub Issues (Issue Claim Locking — TTL 24h)
1. **Chuyển trạng thái & Gán nhãn:** Kiểm tra nhãn qua `gh issue view <id> --json labels`, sau đó gán `in-progress` và assignee theo REST (§12.2):
   ```bash
   gh api "repos/<owner>/<repo>/issues/<id>/labels" -X POST -f 'labels[]=in-progress'
   gh api "repos/<owner>/<repo>/issues/<id>/assignees" -X POST -f "assignees[]=<login>"
   ```
2. **Đăng Claim Notice máy-đọc-được (qua `-F`):**
   ```markdown
   <!-- CCBA_PEER_CLAIM_LOCK
   host: [linux-workstation / windows-pc / wsl]
   branch: feat/issue-[id]-[short-desc]
   claimed_at: [ISO-8601-UTC-Timestamp]
   ttl_hours: 24
   -->
   🤖 **Agent Claim & Coordination Notice**: Issue này đang được xử lý trên môi trường [OS]. Vui lòng không claim trùng lặp.
   ```
3. **Chống đua đồng thời (Post-Claim Verification):** Đọc lại `gh issue view <id> --json comments`; nếu có Claim Notice của peer khác đăng trước, bắt buộc nhượng bộ qua REST (`gh api "repos/<owner>/<repo>/issues/<id>/labels/in-progress" -X DELETE`).
4. **Takeover Stale Claims (> 24h không có commit mới):** Hỏi xác nhận người dùng khi chạy tương tác, hoặc tự động bỏ qua khi chạy ngầm (headless/daemon).
5. **Đóng Issue khi hoàn tất:** Sau khi squash-merge PR vào `main`, đăng comment nghiệm thu kèm PR/Commit SHA và đóng issue (`gh issue close <id> --reason "completed"`).

### B. Khóa Tranh Chấp Cho Pull Requests (PR Claim Locking & Lease Push — TTL 4h)
1. **Khóa PR & Đăng Notice (TTL = 4h):** Thực hiện gán assignee (dùng `<login>` từ `gh api user --jq .login`, không dùng `@me`) và nhãn `in-progress` qua REST theo §12.2, rồi đăng block `<!-- CCBA_PR_CLAIM_LOCK ... ttl_hours: 4 -->` qua `-F`. Khi dừng phiên sớm, đăng `<!-- CCBA_PR_CLAIM_RELEASE -->` và gỡ assignee qua REST `DELETE .../issues/<id>/assignees -f "assignees[]=<login>"`.
2. **Pre-Push Lease Invariant:** Nghiêm cấm dùng bare `git push --force` (`-f`). Bắt buộc dùng:
   ```bash
   git fetch origin
   git push --force-with-lease origin <branch-name>
   ```
3. **Zero-Red-Merge Invariant:** Nghiêm cấm dùng `--admin` hoặc `--auto`. Chỉ chạy `gh pr merge <id> --squash --delete-branch` sau khi 100% checks báo xanh và `reviewRequests` rỗng.

---

## 18. Pre-Flight Seam Inventory & Fast-Path Policy (Chính Sách Tiền Thẩm Định Kế Hoạch & Miễn Trừ Nhanh)

### 18.1. Tra Cứu Hợp Đồng Năng Lực Seam & Biên Lai Kiểm Toán (`ADR-0061`)
Trước khi đề xuất giải pháp kỹ thuật hoặc viết script/utility mới trong `implementation_plan.md`, Agent **BẮT BUỘC** tra cứu Seam Capability Contracts theo kiểu đầu vào/đầu ra:
```bash
ccba-platform find-seam --in <input_types> --out <output_types> [--hardware <hw>] --json
# Hoặc:
python scripts/governance/compile_catalog.py --in <input_types> --out <output_types> --json
```
- **Audit Receipt Invariant (`index_sha256`):** Bắt buộc dán biên lai JSON (có trường `index_sha256`) vào `implementation_plan.md`.
- **Cấm ngụy biện bằng Keyword Search:** Tra cứu theo từ khóa vị trí (`--query "<kw>"`) chỉ trả về `"KEYWORD_HINT"` và **không được coi là biên lai hợp đồng**. Nếu nền tảng đã có Seam khớp $\rightarrow$ bắt buộc tái sử dụng (`from ccba_<pkg> import <Seam>`). Mọi ngoại lệ thư viện thứ ba phải qua `# ccba:quarantine seam_id=... reason=... until=YYYY-MM-DD issue=...`.

### 18.2. Ngưỡng Kích Hoạt Bắt Buộc & Fast-Path Miễn Trừ
- **Bắt buộc có Audit Receipt** đối với: (1) File I/O & chuyển đổi tài liệu; (2) Security & Secrets (`ccba-maskara`); (3) Networking, Crawl & Cloud Sync; (4) Tạo tệp `.py` mới trong `scripts/` hoặc `packages/`; (5) Thẩm định pháp lý & QC thiết kế.
- **Miễn trừ Fast-Path** (không cần dán biên lai CLI) đối với: (1) Bugfix cục bộ trong 1 hàm/1 file hiện hữu không thêm dependency; (2) Cập nhật test fixtures/eval cases; (3) Sửa tài liệu Markdown thuần túy.

---

## 19. Atomic Micro-PR Pipeline & Read-Only Advisory AI Review Guardrail (Quy Chuẩn PR Nguyên Tử & Rào Chắn AI Review Chỉ Đọc)

### 19.1. Giới Hạn Kích Thước PR Nguyên Tử & Phân Loại Cửa Một Chiều (`ADR-0067`)
- Mọi Pull Request mã nguồn logic nghiệp vụ phải khống chế trong ngân sách **$\le 200$ LOC diff** (không tính tests và `.md`) và tác động tối đa **1 Public Deep Seam** mỗi PR.
- Các PR chạm vào 7 danh mục Cửa Một Chiều (`door_policy.py`) hoặc vượt chuỗi tích lũy $K \ge 3$ PRs `"PAVED_ROAD"` trong 72h trên cùng `packages/<pkg>` bắt buộc đính kèm **Tradeoff Card** (`Core Invariant`, `Invalidation Condition`, `Git Hunk Reference` $\le 30$ dòng) được kiểm định tự động qua `ccba-harness door-triage` (`backpressure.py`).

### 19.2. Rào Chắn AI Review Chỉ Đọc & Mô Hình Lai `$0/tháng` (`.github/bugbot-rules.md` SSOT)
- Các AI PR Reviewers (CodeRabbit trên repo `PUBLIC` qua `.coderabbit.yaml`, hoặc Grok `code_review` cho Spoke `PRIVATE`/local) vận hành ở chế độ **Read-Only Advisory** — cấm tự gửi `"APPROVE"` hay auto-merge; 10 invariants SSOT nằm tại [`.github/bugbot-rules.md`](../../.github/bugbot-rules.md).
- **Cổng Lai Post-Impl Peer Audit (`v2.7`):** Sóng nhiều Micro-PR đã có Pre-Impl `audit_plan` được merge nhanh theo CI, nhưng bắt buộc chạy **1 lượt Post-Impl `code_review`** (`resume_session_id: "new"`; hoặc `peer-co-review` khi chạm `AUTHZ_SECURITY`/`SCHEMA_MIGRATION`/`CROSS_SPOKE_CONTRACT` > 200 LOC) gom diff cả sóng (`wave_base..HEAD`) trước `--apply`/rollout live. PR đơn lẻ `ONE_WAY_DOOR` trên Spoke `PRIVATE` (không nằm trong sóng đã duyệt) bắt buộc 1 lượt Post-Impl `code_review` trước merge/rollout. `TWO_WAY_DOOR` (kể cả `pre-live`), `PAVED_ROAD` trên repo `PUBLIC`, và `PAVED_ROAD` đơn lẻ ($\le 200$ LOC) trên Spoke `PRIVATE` được miễn trừ (`pre-live` bắt buộc cho `ONE_WAY_DOOR` mọi repo và `PAVED_ROAD` trên Spoke `PRIVATE`). Kiểm chứng cục bộ trước `--apply` qua `ccba-harness door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref <wave_base>` (không đưa vào CI vì `.md/peer_exchange/*.md` bị `.gitignore`; trên remote dùng trailer `Peer-Reviewed-By: grok session=<id>`).
- Kiểm toán hậu-PR qua `audit_pr_comments.py` nhận cả `coderabbitai[bot]` & `copilot` (kiểm `Actionable comments posted: [1-9]\d*` trước marker tóm tắt; loại trừ comment `skip review by coderabbit.ai` trên repo `< 10★` không có `walkthrough_start` khỏi `prc_cnt`), trả `NO_AI_REVIEW` + `[WARN]` (`exit 0` mặc định; `--require-review` $\to$ `exit 3`). Mọi PR `fix:` vá lỗi từ PR tiền nhiệm bắt buộc gắn trailer `Escaped-From-PR: #<id>` và `Prior-Reviewed-By: <grok|coderabbit|copilot|grok+coderabbit|none>` kèm $\ge 1$ regression test/static guard cho `verify-patch` (`Incident-to-Eval`).

---

## 20. Level-2 Peer Agent Delegation Protocol (Grok ↔ Antigravity Cost, Turn & Liveness Guardrails - ADR-0063..0065)

### 20.1. Ma Trận 8 Execution Profiles & Chuỗi Failover 4 Tầng (`peer.PROFILE_SPECS`)
Trong Antigravity IDE ưu tiên gọi qua MCP `ccba-peer` (`peer_dispatch` / `peer_co_review`, tách lượt `write_file` trước khi gọi, truyền `root` khi ở worktree/Spoke để tránh `SANDBOX_PROXY_BLOCKED` từ proxy `run_command`); mọi đường (MCP `ccba-peer`, fallback CLI `ccba-harness peer-dispatch` trên host/CI, hoặc `invoke_grok_cli`, cấm gọi `grok` trần) bắt buộc kết thúc tại `invoke_grok_cli` với `--verbatim --disable-web-search` và cô lập env (`GROK_BACKEND_SEARCH=0`, `GROK_CLAUDE_MCPS_ENABLED=0`, `GROK_CURSOR_MCPS_ENABLED=0`). Chuỗi fallback chéo họ chuẩn: `grok-4.7` $\to$ Anthropic (`claude-opus-5-5-high`) $\to$ Gemini (`gemini-4-carbon-high` / `gemini-4-hydrogen-xhigh` / `gemini-4-neon-xhigh`) $\to$ Local (`qwen-local` / `local-coder`, bỏ qua khi prompt $> 40\text{ KB}$ qua `CCBA_PEER_LOCAL_PROMPT_MAX_BYTES=40960` hoặc resume $> 18\text{K}$ qua `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS=18000`):
1. **`deep_spec_audit`:** $\le 25$t, `xhigh`, `json`, `900s`, chỉ đọc (`grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-carbon-high`, fail-closed không fallback local).
2. **`audit_plan`:** $\le 9$t, `xhigh`, `900s`, chỉ đọc (`... -> qwen-local`).
3. **`signoff_diff`:** $\le 8$t, `high`, `json`, `fork_session=True`, `600s`, chỉ đọc (`grok-4.7 -> claude-opus-5-5-high -> gemini-4-carbon-high -> gemini-4-hydrogen-xhigh -> local-coder`).
4. **`arch_audit`:** $\le 8$t, `xhigh`, `600s`, chỉ đọc (`... -> qwen-local`).
5. **`code_review`:** $\le 8$t, `high`, `600s`, chỉ đọc (`grok-4.7 -> claude-opus-5-5-high -> gemini-4-hydrogen-xhigh -> local-coder`); cả `peer-co-review` dùng chung chuỗi đầy đủ này.
6. **`audit_direct`:** $\le 3$t, `high`, `120s`, `--deny "*"` (`grok-4.7 -> claude-opus-5-5-high -> gemini-4-neon-xhigh -> local-coder`), cho diff $\le 100$ LOC & $\le 3$ tệp.
7. **`agentic_code` *(tùy chọn)*:** $\le 8$t, `high`, `600s`, `claude-sonnet-5-5-high -> claude-opus-5-5-high -> local-coder`.
8. **`patch_fast` *(tùy chọn)*:** `1` turn, `120s`, `--deny "*"`, `qwen-local -> gemini-4-neon-xhigh -> claude-sonnet-5-5`.

### 20.2. Liveness-Aware Watchdog, Cooldown Hạn Ngạch & Telemetry Suy Luận (`RULE-4.19`)
- **Liveness-Aware Watchdog (`inspect_session_liveness`):** Giám sát `~/.grok/sessions/**/<session_id>/events.jsonl` (khử byte `\x00` và bỏ qua dòng JSON dở dang khi quét ngược):
  - *Fail-Fast:* Ngắt ngay khi gặp `turn_ended:error`, `turn_ended:cancelled`, kẹt tại `mcp_init_completed:` quá `90.0s`, hoặc kẹt tại `phase_changed:waiting_for_model` $\ge 15.0\text{s}$ khi `updates.jsonl` kết thúc bằng `retry_state: retrying` kèm `429` + `Cooldown wait >= 60s` / `subscription:free-usage-exhausted`. Khi `updates.jsonl` kết thúc bằng `stop_reason: "refusal"`, `is_max_turns_exhausted` bỏ qua Auto-Synthesis và failover ngay với mã `MODEL_REFUSAL` (strike `1` chỉ failover; từ strike thứ `2` trong cửa sổ `1800s` qua `_peer_refusal_guard.py` / `~/.grok/.ccba_refusal_strikes.json`, tự ghi cooldown ngắn `900s` `[PEER-REFUSAL-COOLDOWN]` và reset strike; thành công sẽ xóa strike; override qua `CCBA_PEER_REFUSAL_FILE`, `CCBA_PEER_REFUSAL_WINDOW`, `CCBA_PEER_REFUSAL_THRESHOLD`, `CCBA_PEER_REFUSAL_COOLDOWN`).
  - *Turn-Ended Drain, Grace Window & Ephemeral `[TURN BUDGET]` Trailer:* Đọc `temp_out` trước khi thu hồi process group (`_terminate_proc_tree`) khi treo sau `turn_ended:*` quá `5.0s`; cấp 1 lần gia hạn `+45.0s` khi đang streaming (`age_s < 5.0s`); cứu hộ phán quyết qua `_recover_verdict_from_chat_history`. Các profile có tools dùng `prepare_effective_prompt_file` gắn tạm trailer `[TURN BUDGET]` vào user prompt (hiển thị trần `max_turns - 2` lượt tool & `<= 25` tool calls, hoặc `4 * (max_turns - 2)` với `max_turns > 10`) mà không sửa system prompt tĩnh (bảo toàn KV-cache `--resume`/`--fork-session`); `Explore-Then-Synthesize` (`max_turns=2`, `is_synthesis_turn=True`, `SYNTHESIS_FALLBACK_PROMPT`) chỉ còn là lưới an toàn dự phòng không quảng cáo trong `BOUNDED_TOOL_BUDGET_PROMPT`. Prompt Pass 1 bắt buộc kèm **Bản đồ `file:line` trọng yếu** (5–10 điểm neo) và chỉ dẫn gọi tool song song theo batch.
- **Chính sách Bật/Tắt Công Cụ Đọc Đĩa (`Bounded Tool Budget` vs. `--no-tools`):** Mặc định **BẬT Read-Only Tools** (`read_file`, `grep`, `list_dir` kèm `BOUNDED_TOOL_BUDGET_PROMPT`) cho cả 5 profiles kiểm toán (`deep_spec_audit`, `audit_plan`, `arch_audit`, `code_review`, `signoff_diff`); dùng `--no-tools` (`audit_direct` `120s` / `patch_fast`) cho kế hoạch/micro-diff khép kín. Pha kiểm toán kế hoạch giữ `AUDIT_BASE_SYSTEM_PROMPT` (cấm hạ `blocking: false` cho security/guard bypass, secret/PII leak, thiếu rollback hoặc lỗi logic/spec làm đổi hành vi; chỉ cho phép `blocking: false` với lỗi cơ học phi-hành-vi `1–3` dòng), còn `code_review`, `audit_direct` và `signoff_diff` nối tiếp phiên code theo lineage dùng `CODE_REVIEW_SYSTEM_PROMPT` (bắt buộc `blocking: true` cho mọi lỗi Class 1–3 còn trong diff, không miễn trừ bản vá 1–3 dòng).
- **Chống Duplicate Dispatch (`[PEER-DEDUP]`):** `invoke_grok_cli` lưu biên lai tại `~/.grok/.ccba_dispatch_receipts.json` (TTL `900s` `CCBA_PEER_DEDUP_TTL`, khóa theo `target_out` + `request_id` + `prompt_sha256` + git state gồm tệp untracked; bỏ qua khi truyền `--force`/`CCBA_PEER_FORCE=1`, `--auto-apply`, `HANDOFF`, `patch_fast`/`agentic_code`, `output_path` chưa được `.gitignore` loại trừ, hoặc lỗi/vượt ngưỡng git; MCP `ccba-peer` tuần tự hóa qua `_WorkspaceLocks`, `peer-co-review` dùng `CCBA_PEER_FORCE=1`, còn CLI song song hai terminal có thể đua trước khi biên lai đầu hoàn tất).
- **Multi-Turn Telemetry & Degraded-Reasoning Gate:** Khi `--resume` thông thường (`synthesize_turns=1`), `extract_grok_session_telemetry` lấy `turns[-1]`; khi Auto-Synthesis (`synthesize_turns=2`), cộng dồn `turns[-2:]` (hoặc phiên cha khi fork) và neo `primary_model`/`degraded_reasoning` theo lượt cuối. Nhánh `estimated` khấu trừ `cachedReadTokens` khỏi `inputTokens`. Nếu `high`/`xhigh` trả về `reasoningTokens == 0`, `recover_session_reasoning_tokens` quét ngược `chat_history.jsonl` tới ranh giới `user` gần nhất khôi phục khối `type="reasoning"` (ngưỡng $\ge 50$ tokens); chỉ khi vẫn $= 0$ mới chèn `COND-DEGRADED-REASONING` (`blocking=True`, hạ `"APPROVE"` $\to$ `"APPROVE_WITH_CONDITIONS"`).
- **Selective Quota Cooldown & Same-Family / Local Fallback Guardrails:** Lỗi hạn ngạch (`QUOTA_EXHAUSTED` từ `stderr`/`stdout`/128 KB cuối `updates.jsonl`) ghi cooldown `1800s` (`14400s` / 4h mặc định qua `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL` với `subscription:free-usage-exhausted`, hoặc `[60s, 21600s]` qua `CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL` với `Cooldown wait <N>s`) tại `~/.grok/.ccba_quota_cooldown.json` (`CCBA_PEER_COOLDOWN_TTL`, `CCBA_PEER_COOLDOWN_FILE`, `CCBA_PEER_IGNORE_COOLDOWN=1`, fail-open khi hết ứng viên, bỏ qua nếu có `--model`). Nhánh `GROK_REQUEST` cũng áp dụng TTL `86400s` đối xứng. Lưu ý: mọi thay đổi `AUDIT_BASE_SYSTEM_PROMPT` khi nâng cấp `ccba-harness` sẽ làm reset KV-cache prefix đối với các phiên `--resume` vắt ngang đợt nâng cấp. Log `[PEER-FAILOVER]`/`[PEER-COOLDOWN]` (`240`c) & `status.json` động. `rag-core`/`rag-light`/`qwen-3.*`/`local-*` tính `$0.00`; fallback `gemini-*` (theo `telemetry.primary_model` thực tế) gắn `COND-SAME-FAMILY-REVIEW (blocking=False)` + `[FALLBACK] [SAME-FAMILY]`; nếu Gateway đẩy profile cấm local xuống local GPU, gắn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking=True)`. `--tier`: `local`/`gateway`/`cloud`.
- **Hội Thoại Liên Tục Theo Chủ Đề & Rào Chắn Delta-Only Ở Vòng Nối Tiếp (`_resolve_effective_resume_session`):**
  - *Phân định ranh giới hội thoại & Ngắt phiên liên pha (`Plan` $\ne$ `Code`):* Thảo luận kiến trúc (`request_type: "discuss"`) dùng 1 `session_id` xuyên suốt. Rà soát tài liệu từ vòng 2 (`v2`, `r2`, `signoff`, `reverify`...) nối tiếp vào `session_id` vòng 1 cùng pha. Tuy nhiên, khi chuyển sang kiểm toán mã nguồn hậu triển khai (`profile` thuộc nhóm code như `arch_audit`, `code_review`...), bắt buộc mở phiên mới (`resume_session_id: "new"`), cấm fork/resume từ phiên `audit_plan` cũ.
  - *Tự động dò tìm 3 tầng (`_auto_discover_resume_session_id`):* Khi thiếu `resume_session_id`, `ccba-harness` kế thừa `session_id` gần nhất theo: (1) Khớp gốc định danh (khử `-v2`, `-r2`, `-pass2`, `-reverify`, `-signoff`, `-supplemental`); (2) Khớp `source_documents`/`target_files` (Jaccard $\ge 0.5$); (3) Khớp mạch `discuss` đang mở (trừ `resume_session_id: "new"`). Cả Tier-1 và Tier-2 tự động chặn kế thừa xuyên pha từ phiên Plan sang profile kiểm toán mã nguồn (`_is_code_phase_target` thắng `request_type`).
  - *Hợp đồng Delta-Only (`[WARN-RESUMED-PAYLOAD-BLOAT]`):* Ở lượt nối tiếp (`Turn >= 2`), cấm nhồi lại toàn văn tài liệu (`> 400` dòng hoặc `> 20 KB`); chỉ gửi bảng giải trình điều kiện (`conditions` vòng trước) kèm phần chênh lệch (`git diff`). Ở vòng 1, kế hoạch ngoài repo nhúng vào thân `prompt_grok_*.md` hoặc đặt tạm tại `.md/scratch/` (cấm để `plan_*.md` / `pr_body_*.md` trong `.md/peer_exchange/`).
  - *Cấm Redirect Stdout & Đồng Bộ Đa Bề Mặt:* Cấm dùng `> output.md` khi gọi `ccba-harness peer-dispatch`; bắt buộc khai báo `output_path` trong frontmatter hoặc dùng `-o <file>`. Trước vòng `signoff` tài liệu đa chương/Master, phải đối soát số liệu tổng hợp (`wc -l`, bảng Master) khớp 100% tệp thành phần.

### 20.3. Cổng Thẩm Định Ngược Phán Quyết Peer (Post-Verdict Code-Grounding, KISS Check & 3-Way Triage Gate)
- **Kiểm định mã nguồn & ranh giới `blocking: true`:** Grok chỉ gắn `blocking: true` cho **4 nhóm lỗi thật** (logic/hợp đồng — gồm thiếu bước rollback/cutover an toàn, bảo mật/PII/AuthZ, gãy CI/OS, giả định sai mã nguồn/mâu thuẫn bất biến); góp ý làm đẹp/ngoài phạm vi gắn `blocking: false`. Sau khi nhận `verdict` có **bất kỳ `conditions` nào** (kể cả khi `blocking_conditions == 0` với `[TRIAGE-GATE §20.3]`), Agent **bắt buộc** đối chiếu từng `COND-XX` bằng `read_file`/`grep` với AST, test suite, linter và **KISS & Scope Check** (cấm tiếp thu mù quáng từ `[PEER-SUMMARY]`). Prompt `signoff_diff` thiếu dẫn chứng dòng (`file:line` / `#L<line>`) sẽ phát `[WARN-SIGNOFF-MISSING-LINE-ANCHOR]`.
- **Chuẩn báo cáo Bảng Thẩm Định 3 Trạng Thái cho User:** Phân loại từng `COND-XX` vào 1 trong 3 trạng thái kèm `file:line` bắt buộc (thiếu `file:line` coi như chưa thẩm định và chặn lập Plan):
  1. **`[ADOPT_AS_IS]`:** Mục tiêu và cơ chế chính xác, trích dẫn `file:line` tương thích 100% codebase & ADR.
  2. **`[ADOPT_ADAPTED]`:** Trích dẫn điều kiện gốc cạnh ràng buộc `file:line` của linter/guardrail nội bộ và phương án hiệu chỉnh.
  3. **`[REBUT_WITH_EVIDENCE]`:** Giả định lệch mã nguồn hoặc gợi ý ngoài phạm vi/vi phạm KISS/ADR — trích dẫn `file:line` phản biện thẳng thắn tại vòng `signoff_diff`.
- **Chốt chặn Zero-Blocking & Trần Hội Tụ 3 Vòng (`Max 3 Passes`):** Chừng nào `blocking_conditions > 0` (kể cả khi `verdict` là `APPROVE_WITH_CONDITIONS`), sau khi cập nhật theo bảng thẩm định §20.3, Agent **bắt buộc** chạy vòng `--profile signoff_diff --resume <session_id> --fork-session` tối đa đến hết **Pass 3**. Chỉ trình User xin `proceed` khi `blocking_conditions == 0` hoặc sau **Pass 3** (leo thang Taste-Holder kèm đối chứng `file:line`).

- **Ngưỡng `peer-co-review` & Đo lường A/B:** Mặc định dùng đơn luồng `peer-dispatch`; chỉ bật `ccba-harness peer-co-review --profiles code_review arch_audit` cho hậu-code của `AUTHZ_SECURITY`, `SCHEMA_MIGRATION` hoặc `CROSS_SPOKE_CONTRACT` với diff `> 200 LOC`. Đo `Pre/Post-v2.6` & *Escaped Defects* 14 ngày qua `scripts/governance/audit_peer_effectiveness.py`.

### 20.4. Phong Bì Truy Vết Lineage & Bất Biến Pydantic "extra=forbid" (Grok COND-09 & ADR-0067)
- **Bảo Vệ Chuỗi Parse & KV-Cache (`extra="forbid"` Invariant):** CẤM TUYỆT ĐỐI cấu hình `extra="ignore"` trên `PeerPromptEnvelope`. Do `parse_envelope_from_md` gọi `model_validate(raw)` trước, `extra="ignore"` sẽ nuốt mất alias `session_id` $\to$ `resume_session_id` ở các prompt Stage 3, làm gãy ngữ cảnh nối tiếp phiên trên Grok CLI.
- **4 Trường Lineage Metadata Chuẩn Hóa:**
  * `conversation_id`: ID phiên Antigravity (`conversation://<id>`) để truy vết 2 chiều.
  * `task_id`: Task ID chạy ngầm (`task-677`) để tra cứu log.
  * `spoke_name`: Tên định danh Spoke (bắt buộc chuẩn hóa slug, loại bỏ ký tự ổ đĩa tuyệt đối theo quy tắc Machine-State Decoupling).
  * `tags`: Danh sách nhãn phân loại nghiệp vụ (tối đa 8 tags, mỗi tag $\le 40$ ký tự).
- **Bất Biến Đồng Bộ Giao Thức (Scaffold Sync Invariants):**
  * *Schema 4 trường:* Trả về đúng `{type: "protocol", name, status, path}`.
  * *CRLF Invariance:* Chuẩn hóa `\r\n` $\to$ `\n` trước khi so sánh tránh cập nhật giả trên Windows.
  * *Tên tệp sao lưu:* Cấm chứa dấu `:` trong timestamp sao lưu dưới `.md/backups/peer_exchange/`.
  * *Runtime Health:* Thăm dò `ccba-harness` chỉ cảnh báo stderr, exit code giữ 0, bỏ qua non-Python Spokes.
