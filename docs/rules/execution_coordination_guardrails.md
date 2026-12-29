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
5. **Đóng Issue khi hoàn tất:** Sau khi squash-merge PR vào `main`, ghi comment nghiệm thu kèm PR/Commit SHA bằng quoted heredoc `<<'EOF'` vào tệp tạm rồi đăng qua `-F` (`gh issue comment <id> -F .md/scratch/close_<id>.md`, cấm `--body "..."`) và đóng issue (`gh issue close <id> --reason "completed"`).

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
- AI PR Reviewers (**CodeRabbit Free** qua `.coderabbit.yaml` trên repo `PUBLIC`, hoặc **Grok `code_review`** trên Spoke `PRIVATE`/local) chạy chế độ **Read-Only Advisory** — cấm tự `"APPROVE"` hay auto-merge; 10 invariants SSOT nằm tại [`.github/bugbot-rules.md`](../../.github/bugbot-rules.md).
- **Cổng Lai Post-Impl Peer Audit (`v2.7`):** Sóng Micro-PR đã có `audit_plan` merge nhanh theo CI, nhưng bắt buộc 1 lượt Post-Impl `code_review` (`resume_session_id: "new"`; hoặc `peer-co-review` cho `AUTHZ_SECURITY`/`SCHEMA_MIGRATION`/`CROSS_SPOKE_CONTRACT` > 200 LOC) gom `wave_base..HEAD` trước `--apply`/live. PR đơn `ONE_WAY_DOOR` trên Spoke `PRIVATE` bắt buộc 1 lượt Post-Impl `code_review` trước merge/rollout; miễn trừ `TWO_WAY_DOOR`, `PAVED_ROAD` `PUBLIC` và `PAVED_ROAD` đơn ($\le 200$ LOC) `PRIVATE` (`pre-live` bắt buộc cho `ONE_WAY_DOOR` mọi repo và `PAVED_ROAD` `PRIVATE`). Verify cục bộ **sau** khi `code_review` hoàn tất qua `ccba-harness door-triage <changed_files...> --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref <wave_base>` (đối chiếu `reviewed_files_sha256` + freshness trên đĩa để chặn biên bản cũ/TOCTOU; không đưa vào CI vì `.md/peer_exchange/*.md` bị `.gitignore`; remote dùng `Peer-Reviewed-By: grok session=<id>`).
- `audit_pr_comments.py` nhận cả `coderabbitai[bot]` & `copilot` (kiểm `Actionable comments posted: [1-9]\d*` trước marker tóm tắt; loại trừ `skip review by coderabbit.ai` `< 10★` không có `walkthrough_start` khỏi `prc_cnt`), trả `NO_AI_REVIEW` + `[WARN]` (`exit 0`; `--require-review` $\to$ `exit 3`). PR `fix:` gắn `Escaped-From-PR: #<id>`, `Prior-Reviewed-By: <grok|coderabbit|copilot|grok+coderabbit|none>` và $\ge 1$ regression test/guard (`Incident-to-Eval`).

---

## 20. Level-2 Peer Agent Delegation Protocol (Grok ↔ Antigravity Cost, Turn & Liveness Guardrails - ADR-0063..0065)

### 20.1. Ma Trận 8 Execution Profiles & Chuỗi Failover 4 Tầng (`peer.PROFILE_SPECS`)
Antigravity IDE ưu tiên MCP `ccba-peer` (`peer_dispatch` / `peer_co_review`, tách lượt `write_file`, truyền `root` khi ở worktree/Spoke để tránh proxy `run_command`), fallback CLI `ccba-harness peer-dispatch` (cấm gọi `grok` trần); mọi đường kết thúc tại `invoke_grok_cli` (`--verbatim --disable-web-search`, `GROK_BACKEND_SEARCH=0`, `GROK_CLAUDE_MCPS_ENABLED=0`, `GROK_CURSOR_MCPS_ENABLED=0`). Chuỗi failover cổng nặng: `grok-4.7` $\to$ Anthropic (`claude-opus-5-5-high`) $\to$ Gemini $\to$ Local (`local-coder`, bỏ qua khi prompt $> 40\text{ KB}$ / `CCBA_PEER_LOCAL_PROMPT_MAX_BYTES=40960` hoặc resume $> 56\text{K}$ / `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS=56000`); riêng cổng nhẹ (`signoff_diff`, `audit_direct`) bắt đầu từ `local-coder` $\to$ `copilot-gpt-4-1` $\to$ cloud:
1. **`deep_spec_audit`:** $\le 25$t, `xhigh`, `json`, `900s`, RO (`grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `apikeyfun-claude-opus-5-5` $\to$ `gemini-4-carbon-high`, không local).
2. **`audit_plan`:** $\le 9$t, `high`, `900s`, RO (`grok-4.7 -> ... -> local-coder -> copilot-gpt-4-1`).
3. **`signoff_diff`:** $\le 4$t, `high`, `json`, `fork_session=True`, `600s`, RO (`local-coder -> copilot-gpt-4-1 -> claude-opus-5-5-high -> apikeyfun-claude-opus-5-5 -> gemini-4-carbon-high -> gemini-4-hydrogen-xhigh -> grok-4.7`; `grok-4.7` chốt cuối, chặn `copilot-*` khi cha `REJECT*`/`risk>=5`/`blk>=5`).
4. **`arch_audit`:** $\le 8$t, `high`, `600s`, RO (`grok-4.7 -> ... -> local-coder`).
5. **`code_review`:** $\le 8$t, `high`, `600s`, RO (`grok-4.7 -> ... -> local-coder -> copilot-gpt-4-1`; cả `peer-co-review`).
6. **`audit_direct`:** $\le 3$t, `high`, `240s`, `--deny "*"` (`local-coder -> copilot-gpt-4-1 -> gemini-4-neon-xhigh -> claude-opus-5-5-high -> apikeyfun-claude-opus-5-5`), diff $\le 100$ LOC & $\le 3$ tệp.
7. **`agentic_code` *(tùy chọn)*:** $\le 8$t, `high`, `600s`, `claude-sonnet-5-5-high -> claude-opus-5-5-high -> local-coder`.
8. **`patch_fast` *(tùy chọn)*:** `1`t, `120s`, `--deny "*"`, `qwen-local -> gemini-4-neon-xhigh -> claude-sonnet-5-5`.

### 20.2. Liveness-Aware Watchdog, Cooldown Hạn Ngạch & Telemetry Suy Luận (`RULE-4.19`)
- **Liveness Watchdog (`inspect_session_liveness` + cached `events_path`, `events.jsonl` khử `\x00`):** Fail-Fast khi `turn_ended:error`/`cancelled`, kẹt `mcp_init_completed:` $> 90.0\text{s}$, hoặc `phase_changed:waiting_for_model` $\ge 15.0\text{s}$ kèm `429` (`Cooldown wait >= 60s` / `subscription:free-usage-exhausted`). `stop_reason: "refusal"` $\to$ `MODEL_REFUSAL` bỏ qua Auto-Synthesis và failover ngay (strike/cooldown toàn cục theo `<model>`, Strike-1 `1/1800s` qua `_peer_refusal_guard.py` ghi `1800s` `[PEER-REFUSAL-COOLDOWN]` trên mọi profile, vẫn đọc/xóa tương thích ngược khóa cũ `<model>::<profile>`; thành công xóa cả hai). Drain `temp_out` sau `turn_ended:*` (`5.0s`), gia hạn `+45.0s` khi streaming, cứu phán quyết qua `_recover_verdict_from_chat_history`; phát 3 kênh live progress (`[PEER-PROGRESS]`, MCP `notifications/progress`, XDG `live_progress.log`) và `peer_sigterm_guard` lan truyền `SIGTERM` tới nhóm `grok` con (`start_new_session=True`, grace `0.5s` $\to$ `SIGKILL`, `exit 143`, cắt failover/sync). `prepare_effective_prompt_file` gắn `[TURN BUDGET]` (`<= max_turns - 2` lượt, `<= 15` calls hoặc `4 * (max_turns - 2)` khi `max_turns > 10`) hoặc `[SIGNOFF BUDGET]` (`<= 6` calls, giữ RO tools/KV-cache; cảnh báo `[WARN-FORK-CHAIN-BLOAT]` khi cha `> 100K` tokens), buộc thao tác trong Workspace Path (`[WARN-WORKSPACE-ESCAPE]`), giữ tĩnh system prompt; `Explore-Then-Synthesize` (`max_turns=2`, `SYNTHESIS_FALLBACK_PROMPT`) chỉ là lưới dự phòng. Pass 1 kèm Bản đồ `file:line` (5–10 neo) và tool song song; prompt dùng giờ thực (vượt `> 60s` phát `[WARN-PROMPT-FUTURE-TIMESTAMP]`).
- **Tool & Prompt Policy:** Bật Read-Only Tools (`BOUNDED_TOOL_BUDGET_PROMPT`) cho 5 profiles kiểm toán; `--no-tools` (`audit_direct` `240s` / `patch_fast`) cho micro-diff. Plan Audit giữ `AUDIT_BASE_SYSTEM_PROMPT` (cấm hạ `blocking: false` cho security/guard bypass, secret/PII leak, thiếu rollback, lỗi logic/spec; chỉ `1–3` dòng phi-hành-vi); `code_review`, `audit_direct` và `signoff_diff` nối phiên code dùng `CODE_REVIEW_SYSTEM_PROMPT` (ép `blocking: true` mọi lỗi Class 1–3).
- **Dedup & Telemetry:** `invoke_grok_cli` chống trùng `[PEER-DEDUP]` tại `~/.grok/.ccba_dispatch_receipts.json` (TTL `900s`; bỏ qua với `--force`/`CCBA_PEER_FORCE=1`, `--auto-apply`, `HANDOFF`, `patch_fast`/`agentic_code`, output chưa `.gitignore`; MCP tuần tự qua `_WorkspaceLocks`). `extract_grok_session_telemetry` lấy `turns[-1]` (hoặc `turns[-2:]` khi `synthesize_turns=2`), khấu trừ `cachedReadTokens`; khi `high`/`xhigh` có `reasoningTokens == 0`, `recover_session_reasoning_tokens` quét `chat_history.jsonl` ($\ge 50$ tokens) trước khi gắn `COND-DEGRADED-REASONING` (`blocking=True`).
- **Cooldown & Fallback Guardrails:** `QUOTA_EXHAUSTED` ghi `~/.grok/.ccba_quota_cooldown.json` (`1800s`; `14400s` cho `subscription:free-usage-exhausted`; `[60s, 21600s]` cho `Cooldown wait <N>s`; `GROK_REQUEST` TTL `86400s`; fail-open khi hết ứng viên; ưu tiên chuỗi 4 tầng mặc định trước `--model`/`force`). Sửa `AUDIT_BASE_SYSTEM_PROMPT` sẽ reset KV-cache `--resume`. Local (`rag-core`/`qwen-local`/`local-*`) tính `$0.00` (kể cả `wasted_cost_usd` qua `primaryModelId`/`modelUsage`), gắn `[LOCAL]` & `local_only_review: true` (`[WARN-LOCAL-ONLY-REVIEW]` stderr trên `door-triage`); `gemini-*` gắn `COND-SAME-FAMILY-REVIEW (blocking=False)`; Gateway đẩy profile cấm local xuống local gắn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking=True)`; `no_tools=True` Post-Impl gốc (miễn `signoff_diff`) thiếu tệp prod trong thân prompt gắn `COND-PARTIAL-NO-TOOLS-REVIEW (blocking=True)`. Xem [`.md/peer_exchange/PEER_HANDSHAKE.md`](../../.md/peer_exchange/PEER_HANDSHAKE.md) (§3.1).
- **Ranh Giới Phiên & Delta-Only (`_resolve_effective_resume_session`):** `discuss` giữ 1 `session_id`; vòng 2+ cùng pha nối phiên cha; chuyển pha bắt buộc phiên mới (`resume_session_id: "new"`). `_auto_discover_resume_session_id` dò 3 tầng (stem, `source_documents`/`target_files` Jaccard $\ge 0.5$, `discuss`), cách ly đối xứng `Plan` $\leftrightarrow$ `Code`, phủ quyết Vòng 1 (`-001`) và cấm sticky `copilot-*`. Turn $\ge 2$ cấm gửi lại toàn văn (`> 400` dòng / `> 20 KB`, `[WARN-RESUMED-PAYLOAD-BLOAT]`), chỉ gửi giải trình `conditions` + diff; cấm lưu `plan_*.md`/`pr_body_*.md` trong `.md/peer_exchange/`, cấm `> output.md` (dùng `output_path` / `-o`).

### 20.3. Cổng Thẩm Định Ngược Phán Quyết Peer (Post-Verdict Code-Grounding, KISS Check & 3-Way Triage Gate)
- Grok chỉ gắn `blocking: true` cho **4 nhóm lỗi thật** (logic/hợp đồng gồm thiếu rollback, bảo mật/PII/AuthZ, gãy CI/OS, giả định sai mã nguồn/mâu thuẫn bất biến). Khi có bất kỳ `conditions` nào (`[TRIAGE-GATE §20.3]`, kể cả advisory sau `code_review`), Agent bắt buộc `read_file`/`grep` đối chiếu `file:line` + KISS/Scope check và báo cáo 3 nhãn: **`[ADOPT_AS_IS]`**, **`[ADOPT_ADAPTED]`**, **`[REBUT_WITH_EVIDENCE]`** kèm `file:line` (thiếu `file:line` ở `signoff_diff` phát `[WARN-SIGNOFF-MISSING-LINE-ANCHOR]`).
- **Zero-Blocking & `Max 3 Passes`:** Khi `blocking_conditions > 0`, sửa theo triage và chạy `--profile signoff_diff --resume <session_id> --fork-session` tối đa hết **Pass 3** trước khi xin `proceed`. Chỉ bật `ccba-harness peer-co-review --profiles code_review arch_audit` cho hậu-code `AUTHZ_SECURITY`/`SCHEMA_MIGRATION`/`CROSS_SPOKE_CONTRACT` diff `> 200 LOC`; đo A/B & *Escaped Defects* qua `scripts/governance/audit_peer_effectiveness.py`.

### 20.4. Phong Bì Truy Vết Lineage & Bất Biến Pydantic "extra=forbid" (Grok COND-09 & ADR-0067)
- **Bảo Vệ Parse (`extra="forbid"`):** Cấm đặt `extra="ignore"` trên `PeerPromptEnvelope` để bảo toàn alias `session_id` $\to$ `resume_session_id` ở Stage 3.
- **4 Trường Lineage:** `conversation_id`, `task_id`, `spoke_name` (slug không path tuyệt đối), `tags` ($\le 8$ tags, $\le 40$ ký tự/tag).
- **4 Bất Biến Scaffold Sync:** Schema `{type: "protocol", name, status, path}`; chuẩn hóa CRLF $\to$ LF; cấm `:` trong timestamp backup `.md/backups/peer_exchange/`; thăm dò `ccba-harness` chỉ cảnh báo stderr, exit `0`, bỏ qua non-Python Spokes.
