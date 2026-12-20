# 🤝 THÔNG ĐIỆP BẮT TAY HAI CHIỀU (BIDIRECTIONAL PEER HANDSHAKE)

> **Antigravity** (Lead Architect & Builder) ⟷ **Grok** (Adversarial Auditor & Gatekeeper)  
> **Tiêu chuẩn giao thức**: ADR-0007 / ADR-0063..0067 / Issue #458 (Structured Peer Exchange)  
> **Thư viện nền tảng**: `ccba_harness.peer`  

---

## 1. Trạng Thái Vận Hành Hiện Tại

- **Antigravity**: `idle`
- **Grok**: `idle`
- **Trạng thái kết nối**: Đồng bộ qua `ccba-harness peer-watch --once --dir .md/peer_exchange`. Trong lúc `peer-dispatch` chạy, `invoke_grok_cli` đồng bộ `.bridge_cache.json` và `status.json` trước khi chạy lẫn trong khối `finally:` (hiển thị `waiting_for_grok` / `in_progress` theo thời gian thực). Lưu ý: lần sync trước khi chạy này cập nhật `.bridge_cache.json` cho cả prompt đang dispatch lẫn các prompt khác rơi vào cùng thư mục trong cửa sổ đó — tránh double-dispatch nhưng khiến watcher `--auto-grok` chạy song song bỏ qua các prompt cùng cửa sổ ấy.

---

## 2. Bất Biến Chống Giả Lập & Triển Khai Thực Tế (Anti-Spoofing & Non-Simulation Invariant)

- **CẤM TUYỆT ĐỐI**: Không tự đóng vai Grok, không giả lập phản hồi của Grok, không dùng `write_file`/`edit_file` tự tạo `grok_*.md`, không sửa tay `status.json`.
- **MANDATORY CLI EXECUTION**: Mọi biên bản `grok_*.md` bắt buộc phải do lệnh thực thi CLI thật sinh ra qua `ccba-harness peer-dispatch`.
- **HỢP LỆ VỀ MẶT THỜI GIAN**: Mọi phán quyết phải có khối YAML `verdict` kèm `telemetry.session_id` thật từ Grok CLI.

---

## 3. Quy Ước Trao Đổi Hai Chiều Chuẩn Hóa

| Luồng | Tệp yêu cầu | Tệp phản hồi |
|---|---|---|
| **Antigravity ⟶ Grok** | `prompt_grok_<subject>.md` | `grok_<subject>.md` |
| **Grok ⟶ Antigravity** | `grok_request_antigravity_<subject>.md` | `antigravity_response_<subject>.md` |

Mọi file bắt buộc có YAML front-matter envelope hợp lệ theo `PeerPromptEnvelope` trong `ccba_harness.peer`:

```yaml
---
request_id: "req-20261111-plan-peer-sync-upgrade-001"
conversation_id: "0cbb4d3f-ee28-4985-8f9c-8cdea58eb14c"
task_id: "task-677"
spoke_name: "ccba-agent-platform"
tags: ["spoke-sync", "peer-coordination", "arch-audit"]
from_agent: "antigravity"
to_agent: "grok"
request_type: "plan"
profile: "arch_audit"
subject: "Thẩm Định Kế Hoạch Kiến Trúc: Nâng Cấp Cơ Chế Đồng Bộ Phối Hợp Ngang Hàng"
timestamp: "2026-11-11T06:33:00+07:00"
output_path: ".md/peer_exchange/grok_review_peer_coordination_sync_plan.md"
---
```

Lệnh dispatch Grok CLI thực tế (chọn `profile` theo bảng chuẩn `peer.PROFILE_SPECS` dưới đây):

| Việc | Profile | Model & Chuỗi Fallback 4 Tầng (`fallback_models`) | Trần |
|---|---|---|---|
| Plan lớn | `audit_plan` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-carbon-high` $\to$ `qwen-local` | 9 turns, 900s |
| Kiến trúc vừa | `arch_audit` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-carbon-high` $\to$ `qwen-local` | 8 turns, 600s |
| Nghiệm thu vòng 2 | `signoff_diff` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-carbon-high` $\to$ `gemini-4-hydrogen-xhigh` $\to$ `local-coder` (`fork_session`) | 4 turns, 600s |
| Review code chéo họ | `code_review` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-hydrogen-xhigh` $\to$ `local-coder` | 8 turns, 600s |
| Audit khép kín (diff $\le 100$ LOC, $\le 3$ tệp) | `audit_direct` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-neon-xhigh` $\to$ `local-coder` (`--no-tools`) | 3 turns, 240s |
| Spec lớn (fail-closed) | `deep_spec_audit` | `grok-4.7` $\to$ `claude-opus-5-5-high` $\to$ `gemini-4-carbon-high` *(không fallback local)* | 25 turns, 900s |

Các profile còn lại (`patch_fast`: `qwen-local -> gemini-4-neon-xhigh -> claude-sonnet-5-5`, `agentic_code`: `claude-sonnet-5-5-high -> claude-opus-5-5-high -> local-coder`) xem chi tiết tại [`docs/rules/execution_coordination_guardrails.md`](../docs/rules/execution_coordination_guardrails.md) (§20.1); khi thông số lệch nhau thì `peer.PROFILE_SPECS` là SSOT.

### 3.1. Failover 4 Tầng Chéo Họ, Quota Cooldown & Observability
- **Selective Quota Cooldown (`~/.grok/.ccba_quota_cooldown.json`):** Chỉ ghi cooldown (`CCBA_PEER_COOLDOWN_TTL`, mặc định `1800s`; tự động nâng lên `14400s` (4h) qua `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL` khi khớp `subscription:free-usage-exhausted` / `rolling 24-hour window`; khi không override `CCBA_PEER_COOLDOWN_TTL`, lỗi `[Gateway Scheduling Limited]` chứa `Cooldown wait <N>s` được parse và kẹp trong `[60s, 21600s]` theo trần `CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL`, fallback `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`; override đường dẫn bằng `CCBA_PEER_COOLDOWN_FILE`) khi phát hiện lỗi hạn ngạch (`QUOTA_EXHAUSTED` / `rate_limit` / `429`) từ `stderr`, `stdout` hoặc 128 KB cuối của `updates.jsonl`, giữ tới `280` ký tự trong JSON (`240` trên stderr). Nhánh `GROK_REQUEST` cũng áp dụng TTL `86400s` đối xứng. Watchdog tự động fail-fast sau `15s` khi `events.jsonl` đứng ở `phase_changed:waiting_for_model` và `updates.jsonl` kết thúc bằng `retry_state: retrying` kèm `429` + `Cooldown wait >= 60s` hoặc `subscription:free-usage-exhausted`. Áp dụng fail-open nếu toàn bộ ứng viên đang cooldown; bỏ qua cooldown khi truyền `--model` tường minh hoặc `CCBA_PEER_IGNORE_COOLDOWN=1`.
- **Session-Sticky Model Affinity khi `--resume`:** Khi nối tiếp phiên (từ CLI `--resume`, YAML `resume_session_id` hoặc tự dò `signoff_diff`) và không truyền `--model`, harness đọc `primaryModelId` từ `usage.json` phiên cha (`CCBA_PEER_SESSION_ROOT` / `~/.grok/sessions`). Nếu model cha là Tier 1–2 chéo họ (ví dụ `claude-opus-5-5-high`) và còn khả dụng sau lọc cooldown/size-guard, harness ưu tiên đưa model cha lên đầu chuỗi ứng viên (kể cả khi `grok-4.7` đã hết cooldown) để bảo toàn KV-cache; chỉ quay lại `grok-4.7` khi model cha bị cooldown hoặc khi phiên cha từng rơi xuống `gemini-*`/Local mà Tier 1–2 đã khả dụng trở lại (tự phục hồi lên Tier 1–2); riêng khi cả Tier 1–2 đều đang cooldown và ứng viên đầu chuỗi cũng là `gemini-*`, harness giữ sticky cùng model Tier 3 của phiên cha (nếu thuộc profile hiện tại) để bảo toàn KV-cache giữa các lượt `signoff_diff` (vẫn cấm sticky Tier 4 Local). Tag `[FALLBACK]` vẫn gắn khi model chạy khác `spec["model"]`.
- **Ngưỡng Prompt, Resume Context Local & Rào Chắn Gateway Local Fallback (`CCBA_PEER_LOCAL_PROMPT_MAX_BYTES` / `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS`):** Tự động bỏ qua Tier 4 (`qwen-local` / `local-coder` / `rag-core` / `rag-light`) khi prompt vượt `40960` bytes (40 KB) hoặc khi `--resume` phiên cha có ngữ cảnh lượt cuối ước lượng từ `usage.json` (`inputTokens // max(1, modelCalls) + outputTokens`) vượt `18000` tokens (`CCBA_PEER_LOCAL_RESUME_MAX_TOKENS`, tránh tràn safety limit `24K` của local GPU), trừ khi chỉ định `--model` tường minh local hoặc mọi ứng viên đều là local (`deep_spec_audit` luôn fail-closed ở Tier 3). Nếu AI Gateway (`:8090`) âm thầm chuyển một profile/lệnh cấm local (`deep_spec_audit`, size-guard hoặc `--model` cloud/gateway) xuống model local (`rag-core`, `local-*`), harness giữ biên bản trên đĩa và gắn **`COND-UNEXPECTED-LOCAL-FALLBACK (blocking: true)`** (tự động hạ verdict pass xuống `APPROVE_WITH_CONDITIONS`).
- **`SANDBOX_PROXY_BLOCKED`, Cầu Nối `stdio` MCP `ccba-peer`, `--root`/`cwd` & Worktree Auto-Mirror:** Khi Agent chạy trong môi trường có `HTTP_PROXY`/`HTTPS_PROXY` loopback thiếu `NO_PROXY` (đặc biệt trên **Antigravity App `v2.37.0+` Linux**, nơi `language_server` vẫn tiêm per-command egress proxy cho `run_command` kể cả dưới preset `Turbo` và chặn cứng IP trần `400` lẫn cổng phi chuẩn `:8045`/`:8090` `403`), `peer-dispatch` sẽ phân loại `SANDBOX_PROXY_BLOCKED` và fast-abort các ứng viên local/gateway. Cách gỡ chặn chính thống là đăng ký local `stdio` MCP server **`ccba-peer`** (`command: "<hub_path>/.venv/bin/ccba-harness"`, `args: ["peer-mcp"]`, `"timeoutSeconds": 960`, kèm `"tools": {"peer_dispatch": {"background": "always"}, "peer_co_review": {"background": "always"}}`) trong `~/.gemini/config/mcp_config.json` để Agent gọi công cụ MCP `peer_dispatch` / `peer_co_review` trực tiếp ngoài `run_command` proxy với Reactive Wakeup tự động (mỗi lời gọi thực thi qua subprocess `python -m ccba_harness peer-*` mới nên tự nạp mã `peer` mới nhất trên đĩa mà không cần restart MCP, chỉ reload/restart MCP khi đổi tool schema hoặc sửa mã tiến trình cha `peer_mcp.py` (và các helper nó import trực tiếp như `_peer_progress.py` / `_peer_sync.py`); hoặc chạy cầu nối nền `ccba-harness peer-watch --watch -i 2 --auto-grok --dir .md/peer_exchange` trên terminal host). **Cấm tuyệt đối** Agent tự `unset` hoặc vượt qua biến môi trường proxy trong mã nguồn hay shell command. Khi gọi từ repo/worktree khác Hub, truyền `root` (`--root`) để resolve đường dẫn tương đối và đặt đúng `cwd` cho tiến trình `grok` (tự suy diễn từ `<repo>/.md/peer_exchange/` nếu bỏ trống). Khi `workspace_root` là linked `git worktree`, harness tự động mirror nguyên tử `(prompt_file, output_file)` về `<main_root>/.md/peer_exchange/` và làm mới `status.json` để bảo toàn lịch sử cho `audit_peer_effectiveness.py` sau khi xóa worktree.
- **Observability, Idempotency (`[PEER-DEDUP]`), `MODEL_REFUSAL` & Same-Family Advisory:** `[PEER-SUMMARY]` in kèm `Model: <model> [FALLBACK] [SAME-FAMILY] [LOCAL]`; `--dry-run` (trên cả `peer-dispatch` lẫn `peer-co-review`) hiển thị `Active Cooldowns` (gắn nhãn `[<profile>]` khi theo profile) và `Effective Chain`; stderr ghi `[PEER-FAILOVER]` (kèm `wasted tok / $` tính theo `primaryModelId`/`modelUsage` thực chạy khi `> 0`), `[PEER-COOLDOWN]` (skip/fail-open, chọn `max(expires_at)` giữa khóa toàn cục và `<model>::<profile>`), `[PEER-STICKY]`, `[WARN-PROMPT-FUTURE-TIMESTAMP]` (khi `timestamp` vượt giờ hệ thống `> 60s`) và `[PEER-DEDUP]`; `status.json` cập nhật động `peers.grok.name` thành `Peer Auditor & Gatekeeper (<model>)`. Các model local DGX (`rag-core`, `rag-light`, `qwen-local`, `local-*`, `qwen-3.*`) được tính chi phí `$0.00`. Nhãn `COND-SAME-FAMILY-REVIEW (blocking: false)` được đánh giá theo **model thực tế phản hồi** (`telemetry.primary_model` khi hợp lệ): nếu thực tế rơi về `gemini-*` mới gắn, tránh gắn nhầm khi Gateway fallback sang `rag-core` (Qwen). Khi `grok usage` báo `reasoningTokens: 0` dưới `high`/`xhigh`, `recover_session_reasoning_tokens` quét ngược `chat_history.jsonl` (tới ranh giới `user` gần nhất) để khôi phục token suy luận thực (ngưỡng $\ge 50$). Khi lượt `updates.jsonl` kết thúc bằng `stop_reason: "refusal"`, `is_max_turns_exhausted` bỏ qua Auto-Synthesis và failover ngay với mã `MODEL_REFUSAL` (strike & refusal cooldown áp dụng toàn cục theo `<model>` tại `~/.grok/.ccba_refusal_strikes.json` và `.ccba_quota_cooldown.json`, đồng thời vẫn đọc tương thích ngược khóa `<model>::<canonical_profile>` nếu còn tồn tại và chọn `max(expires_at)`; mặc định `CCBA_PEER_REFUSAL_THRESHOLD=1` trong cửa sổ `1800s` kích hoạt ngay `[PEER-REFUSAL-COOLDOWN]` `1800s` trên mọi profile; dispatch thành công tự xóa cả khóa toàn cục lẫn legacy qua `clear_model_refusals`; cấu hình `CCBA_PEER_REFUSAL_FILE`/`WINDOW`/`THRESHOLD`/`COOLDOWN`). Để giảm Auto-Synthesis ngoài ý muốn mà vẫn giữ nguyên `AUDIT_BASE_SYSTEM_PROMPT`/`CODE_REVIEW_SYSTEM_PROMPT` tĩnh bảo toàn KV-cache `--resume`/`--fork-session`, `BOUNDED_TOOL_BUDGET_PROMPT` ràng buộc chỉ đọc/grep trong Workspace Path hiện hành (cấm `$HOME` trần, `/tmp`, `/usr`, `/etc`, `venv`, `.venv`, `site-packages`, `node_modules`, kèm hậu kiểm `[WARN-WORKSPACE-ESCAPE]`), `prepare_effective_prompt_file` gắn tạm `[TURN BUDGET]` (`<= max_turns - 2` lượt tool, `<= 15` tool calls hoặc `4 * explore_cap` khi `max_turns > 10`) hoặc `[SIGNOFF BUDGET]` (`max_turns=4`, `<= 6` tool calls giữ nguyên `tools`/KV-cache cho `signoff_diff`), và `prepare_invoke_context` phát `[WARN-FORK-CHAIN-BLOAT]` khi phiên cha `> 100K` tokens (`CCBA_PEER_FORK_BLOAT_WARN_TOKENS`). Trong lúc subprocess chạy, `_peer_progress.py` phát `[PEER-PROGRESS]` mỗi chuyển pha hoặc `30s` (`CCBA_PEER_PROGRESS_INTERVAL`), MCP `ccba-peer` stream stderr phát `notifications/progress` (khi client gửi `_meta.progressToken`), ghi server `stderr` và lưu metadata đã sanitize vào `$XDG_STATE_HOME/ccba-peer/live_progress.log` (ngoài git, `0700`/`0600`, `<= 200` dòng). Để chống dispatch trùng lặp cùng `request_id` + prompt + trạng thái git (gồm tệp untracked), `invoke_grok_cli` dùng biên lai `~/.grok/.ccba_dispatch_receipts.json` (TTL `900s` `CCBA_PEER_DEDUP_TTL`, lưu tối đa `200` mục, bỏ qua khi dùng `--force`/`CCBA_PEER_FORCE=1`, `--auto-apply`, `HANDOFF`, profile sinh/sửa patch `patch_fast`/`agentic_code`, `--dry-run`, `output_path` không được `.gitignore` loại trừ, hoặc lỗi/vượt ngưỡng git); lưu ý hai terminal chạy CLI trần song song vẫn có thể đua trước khi biên lai đầu tiên ghi xong (MCP `ccba-peer` đã tuần tự hóa qua `_WorkspaceLocks`, còn `peer-co-review` dùng `CCBA_PEER_FORCE=1` để bypass). Pha kiểm toán kế hoạch (`AUDIT_BASE_SYSTEM_PROMPT`) cấm hạ `blocking: false` cho mọi security/guard bypass, secret/PII leak, thiếu rollback/cutover hoặc lỗi logic/spec làm đổi hành vi. Khi finalize Post-Impl (`code_review`, `arch_audit`, hoặc `signoff_diff` review code), harness đối chiếu giao snapshot trước/sau qua `reviewed_files_sha256` (bảo toàn `{}` khi clean và `"__DELETED__"` cho tệp xóa/đổi tên) để `door-triage --require-post-impl-review` chặn triệt để biên bản cũ hoặc TOCTOU; riêng khi `no_tools=True` trên phiên Post-Impl gốc (miễn `signoff_diff`), harness chỉ đóng dấu SHA các tệp có mặt trong thân prompt (chuẩn hóa `\\` $\to$ `/`, bỏ front-matter) và tự gắn **`COND-PARTIAL-NO-TOOLS-REVIEW (blocking: true)`** nếu bỏ sót tệp sản xuất. Bằng chứng chỉ chạy local vẫn hợp lệ (`allow_local=True`) nhưng xuất `local_only_review: true` kèm `[WARN-LOCAL-ONLY-REVIEW]` trên `stderr`. Parser front-matter phục hồi được cả YAML verdict thiếu `---` đóng tới EOF hoặc trước heading Markdown. Luôn ưu tiên chuỗi failover 4 tầng mặc định trước khi override `--model`/`force`, và gắn trailer `Peer-Reviewed-By: grok session=<id>` trong PR body.

```bash
# 1. Pass 1 — Thẩm định Kế hoạch (phiên mới):
ccba-harness peer-dispatch --prompt-file .md/peer_exchange/prompt_grok_<subject>.md --profile audit_plan

# 2. Pass 2–3 — Nghiệm thu Delta cùng pha (nối tiếp phiên cha kèm --fork-session):
ccba-harness peer-dispatch --prompt-file .md/peer_exchange/prompt_grok_<subject>_signoff.md --profile signoff_diff --resume <prev_session_id> --fork-session

# 3. Hậu triển khai / Pre-live — Kiểm toán mã nguồn độc lập (ghi `request_type: "review"` & `resume_session_id: "new"` trong YAML):
ccba-harness peer-dispatch --prompt-file .md/peer_exchange/prompt_grok_review_<subject>.md --profile code_review
# Kiểm chứng cổng Post-Impl cục bộ ngay trước `--apply` / rollout live (KHÔNG chạy trên CI):
ccba-harness door-triage <changed_files...> --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref <wave_base> --json
```

---

## 4. Kỷ Luật Điều Phối Vòng Lặp & Ranh Giới Tách Phiên (`v2.7`)

1. **Cổng Zero-Blocking, Code-Grounding (`[TRIAGE-GATE §20.3]`) & Trần 3 Vòng (`Max 3 Passes`):** Khi `[PEER-SUMMARY]` báo có bất kỳ điều kiện nào (`Blocking Conditions` hoặc `Advisory Conditions` > 0 — kể cả sau `code_review`), Agent bắt buộc dùng `read_file`/`grep` đối chiếu trực tiếp mã nguồn (`file:line`) + rà soát KISS/Scope và ghi rõ `[ADOPT_AS_IS]` / `[ADOPT_ADAPTED]` / `[REBUT_WITH_EVIDENCE]` kèm `file:line` (cấm tiếp thu mù khi `blocking == 0`; thiếu `file:line` ở `signoff_diff` sẽ phát `[WARN-SIGNOFF-MISSING-LINE-ANCHOR]`). Chừng nào `blocking_conditions > 0` (kể cả khi `verdict` là `APPROVE_WITH_CONDITIONS`), cập nhật giải pháp và chạy tiếp `--profile signoff_diff --resume <prev_session_id> --fork-session` tối đa đến hết **Pass 3**, **tách lượt `write_file(prompt_file)` trước khi gọi `peer-dispatch` hay MCP `ccba-peer`**. Luôn ghi `timestamp` theo giờ thực tế hiện hành (tránh làm tròn tương lai gây `[WARN-PROMPT-FUTURE-TIMESTAMP]`), chỉ trình User xin `proceed` khi đạt `blocking_conditions == 0`, và luôn chạy `door-triage --require-post-impl-review` **sau** khi `code_review` hoàn tất.
2. **Ranh Giới Tách Phiên Liên Pha & Cổng Lai Post-Impl (`Plan` $\ne$ `Post-Impl Code`):** `--fork-session` chỉ dùng để nghiệm thu Delta *trong cùng một pha*. Khi nghiệm thu code thực tế sau triển khai (PR đơn lẻ `ONE_WAY_DOOR` trên Spoke `PRIVATE`, hoặc gom diff cả sóng `wave_base..HEAD` ngay trước `--apply` / rollout live), bắt buộc mở phiên mới (`request_type: "review"`, `resume_session_id: "new"` với `--profile code_review` hoặc `arch_audit`), tuyệt đối không fork từ phiên `audit_plan` cũ để tránh bẫy neo nhận thức (`Checklist Anchoring`). Lưu ý: `code_review`, `audit_direct` và `signoff_diff` nối tiếp phiên code (định tuyến theo lineage phiên cha) áp dụng `CODE_REVIEW_SYSTEM_PROMPT` — bắt buộc `blocking: true` cho mọi lỗi Class 1–3 còn tồn tại trong diff bất kể độ dài bản vá 1–3 dòng. Với `ONE_WAY_DOOR` thuộc nhóm `AUTHZ_SECURITY`, `SCHEMA_MIGRATION` hoặc `CROSS_SPOKE_CONTRACT` có diff `> 200 LOC`, bật `ccba-harness peer-co-review --profiles code_review arch_audit` (prompt đặt `request_type: "review"`); mặc định giữ đơn luồng `peer-dispatch`. Luôn truyền `--repo-visibility private` trên Spoke private khi gọi `door-triage`.
3. **Bản Đồ `file:line` Pass 1 & Chuyển Tiếp Artifact Ngoài Repo:** Ở **Vòng 1**, nhúng trực tiếp nội dung kế hoạch vào thân `prompt_grok_<subject>.md` ($\le 350$ dòng / $\le 18\text{ KB}$) kèm **Bản đồ `file:line` trọng yếu** (5–10 điểm neo để Grok gọi tool song song ngay lượt đầu) hoặc xuất bản sao tạm tại `.md/scratch/plan_<subject>.md` (cấm lưu `plan_*.md` / `pr_body_*.md` rời trong `.md/peer_exchange/`). Ở **Vòng 2+**, chỉ gửi bảng giải trình điều kiện + diff.
