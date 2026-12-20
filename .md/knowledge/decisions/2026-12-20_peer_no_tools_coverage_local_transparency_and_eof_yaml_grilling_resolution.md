# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) — Peer `no_tools` Coverage Hardening, `local_only_review` Transparency, EOF YAML Recovery & Real-Model Wasted Cost

> **Ngày chốt:** `2026-12-20`  
> **Baseline:** `main @ 920000b0`  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/ccba_platform_cli.py find-seam --in markdown --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `count: 0`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` (thay đổi nội bộ `packages/ccba-harness`).  
> **Trạng thái:** `AWAITING_PROCEED` (Pre-Impl Plan Audit **`APPROVE`**, Risk `2`, `0` blocking, `2` advisory đã đối soát `file:line` — **chưa chỉnh sửa mã nguồn sản xuất**, chờ người dùng xác nhận `proceed`).  
> **Báo cáo Peer Audit (`ADR-0067`):** `audit_direct` (`qwen-local-primary`, `no_tools: true`, `session_id: af4619c9-c1ab-4483-9099-934f23c53614`, `100.4s`, `16,120` tok, `\$0.0000`, `degraded_reasoning: false`) — biên bản `.md/peer_exchange/grok_plan_peer_no_tools_local_eof_hardening.md`. *(Ghi chú minh bạch: lượt chạy chuỗi mặc định 4 tầng `task-193` trước đó fail-fast trên `grok-4.7` `402` [2s], `claude-opus-5-5-high` `503` [1s], và `gemini-4-carbon-high` `429` [21s]; khi triển khai xong vẫn bắt buộc qua Post-Impl `code_review` phiên mới trước khi merge PR.)*  
> **Sự cố nguồn:** Phiên `44b0d144-0bcc-491d-9a48-5693ee7edee4` (refactor Antigravity Bridge v2 & Team Plugin trên `dgx-spark-toolkit` — PR `#424`, `#426`, `#427`).

---

## 1. Dữ Kiện Thực Đo Từ Phiên `44b0d144-0bcc-491d-9a48-5693ee7edee4`

Đối soát `transcript_full.jsonl`, `14` thư mục phiên trong `~/.grok/sessions/`, `5` biên bản verdict và mã nguồn `ccba-harness`:

1. **Tổng quan thực thi:** `11` lượt gọi `ccba-peer:peer_dispatch` (`5` OK / `6` FAIL — `45.5%`), tổng `2,346s` (`39.1` phút) trong đó `1,758s` (`29.3` phút, `74.9%`) là thời gian chết do lỗi hạ tầng/format; `5/5` biên bản hợp lệ đều chạy trên Local Qwen 35B (`4` `qwen-local-primary`, `1` `local-coder`), `0%` Cloud cross-family, `0.0%` KV-cache (`$0.00`).
2. **Nhóm lỗi ngày `19/12` (`503 no eligible accounts`, `429 all_deployments_in_cooldown`, local turn-cap):** **Đã có bản vá** trong Hub tại PR `#1097` (`c8598b14`). Không làm lại.
3. **Bốn điểm mù & lỗi thực tế còn tồn tại:**
   - **Lỗ hổng `#2` (Ảo giác bao phủ `reviewed_files_sha256` khi `no_tools=True`):** Cả 3 Phase PR (`+2557/-961`, `+1275/-12`, `+1313/-119`) chạy `code_review` với `no_tools=True` và tự cắt bớt tệp sản xuất khỏi prompt (Phase 1 bỏ 5/10 tệp `src/`, Phase 2 bỏ `src/config.mjs`, Phase 3 v2 bỏ `src/cli.mjs`), nhưng `attach_post_review_sha256()` vẫn đóng dấu toàn bộ `git diff` vào `reviewed_files_sha256`.
   - **Lỗ hổng `#3` (Bất nhất minh bạch `allow_local` / `local-only`):** Phase 1–2 chủ động gọi `--model qwen-local` khiến `allow_local=True` và lọt qua `door-triage` (`valid: true`, `same_family: false`, không có nhãn báo local), trong khi Phase 3 gọi `gemini-4-hydrogen-xhigh` bị Gateway chuyển ngầm về `local-coder` lại bị chặn cứng `COND-UNEXPECTED-LOCAL-FALLBACK`.
   - **Lỗi `#4` (Parse YAML verdict thiếu dấu đóng `---` ở EOF — `3cd09ea3`):** Turn 2 Auto-Synthesis xuất YAML hợp lệ (`request_id`, `verdict`, `risk_score`, `conditions` [4 mục], `summary`) tới EOF nhưng quên `---` đóng $\rightarrow$ `_extract_all_frontmatter_blocks()` loại bỏ thành `INVALID_VERDICT`.
   - **Lỗi `#5` (Tính sai `wasted_cost_usd` — `4c0c441c` & `1e989806`):** `turn_completed.error.data.promptUsage` không có `primaryModelId` nhưng có `"modelUsage": {"local-coder": {"totalTokens": ...}}`; `_extract_wasted_usage()` tính giá theo tên `candidate` yêu cầu (`gemini-4-*`, báo `$0.0155–$0.0172`) thay vì `local-coder` (`$0.00`).

---

## 2. Các Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q4`)

### `Q1` — Phạm Vi & Ranh Giới Repo
- **Trong Hub repo (`ccba-agent-platform`, 1 PR nguyên tử):** Xử lý gọn `4` hạng mục mã nguồn trong `packages/ccba-harness` (`#2`, `#3`, `#4`, `#5`) kèm cập nhật quy chuẩn tài liệu `.md/peer_exchange/PEER_HANDSHAKE.md`, `docs/rules/execution_coordination_guardrails.md` (`<= 24,576` bytes), và đồng bộ `covered_sha256` trong `packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md`.
- **Ngoài phạm vi PR này (tách riêng ops/Spoke):** Khôi phục balance/account cloud (`grok-4.7` / `:8045`) và tinh chỉnh trần `max_tokens: 16384` / thinking budget của `qwen-local-primary` trong `dgx-spark-toolkit/services/ai-gateway/litellm_config.yaml`.

### `Q2` — `reviewed_files_sha256` Trung Thực & Cổng Fail-Closed `COND-PARTIAL-NO-TOOLS-REVIEW` (`#2`)
- Truyền thêm `"no_tools": not bool(opts.get("tools"))` trong `build_verdict_ctx()` tại [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L544-L553).
- Trong [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py) (`428/800` LOC):
  - Thêm `_is_non_production_review_path(rel: str) -> bool`: trả `True` cho `.md`, thư mục `test/`/`tests/`, tệp test (`test_*`, `*_test.*`, `*.test.*`, `*.spec.*`), và tài sản nhị phân/hình ảnh (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.svg`, `.ico`, `.pdf`, `.woff`, `.woff2`).
  - Thêm `_strip_frontmatter_body(prompt_content: str) -> str`: tái sử dụng `FRONTMATTER_PATTERN.match()` (đã biên dịch, $O(N)$) tại [`_peer_frontmatter.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L16) để loại bỏ khối YAML front-matter mở đầu (`---...---`) sao cho chỉ liệt kê đường dẫn trong `target_files:` không thể lách kiểm tra sự hiện diện trong thân prompt.
  - Thêm `_apply_no_tools_coverage_guard(verdict, pre_sha, intersected, prompt_content, eff_profile)`: chỉ áp dụng cho phiên Post-Impl gốc (`eff_profile != "signoff_diff"`, `verdict_ctx.get("no_tools")` là `True`, và `pre_sha` là dict không rỗng; **miễn trừ `signoff_diff`** vì Pass 2 chỉ gửi delta).
    1. Lọc `verdict.reviewed_files_sha256` chỉ giữ lại các khóa `rel` (POSIX) thực sự xuất hiện trong phần thân prompt sau khi tách front-matter **và chuẩn hóa dấu gạch chéo ngược Windows (`\\` $\rightarrow$ `/`)** (bổ sung unit test `src\\foo.py` khớp `src/foo.py`).
    2. Tính `omitted_prod = [k for k in sorted(pre_sha) if k not in covered and not _is_non_production_review_path(k)]`.
    3. Nếu `omitted_prod` không rỗng: gắn `PeerCondition(id="COND-PARTIAL-NO-TOOLS-REVIEW", description=..., blocking=True, source_profile="coverage", source_profiles=["coverage"])` (liệt kê tối đa `10` đường dẫn bị sót + tổng số) nếu chưa tồn tại, và hạ `verdict.verdict` xuống `"APPROVE_WITH_CONDITIONS"` khi đang thuộc `_PASS_VERDICTS`.
  - Gọi helper này từ `attach_post_review_sha256()` tại [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py#L310-L341).

### `Q3` — Minh Bạch Cấu Trúc `local_only_review`, Nhãn `[LOCAL]` & `[WARN-LOCAL-ONLY-REVIEW]` (`#3`)
- **Giữ nguyên** `COND-UNEXPECTED-LOCAL-FALLBACK (blocking: true)` chỉ cho tình huống Gateway đẩy ngầm khi `allow_local=False`. Không bơm condition giả vào `verdict.conditions` cho lượt local hợp lệ (bảo toàn hợp đồng tại [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L2186-L2214)).
- Trong [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py): thêm `is_local_only_review(verdict: Any) -> bool` hỗ trợ cả `PeerVerdictTelemetry` (`is_local_model(primary_model)`) lẫn `CombinedTelemetry` (`bool(profile_breakdown)` và `all(is_local_model(item.model) for item in profile_breakdown.values())`).
- Trong [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L705-L750) (`794/800` $\rightarrow$ `<= 797/800` LOC): import `is_local_only_review` bên trong `_evaluate_verdict_candidate()` và trả thêm `"local_only_review": is_local_only_review(verdict)`.
- Trong [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L606-L614) (`614/650` $\rightarrow$ `<= 618/650` LOC): `format_summary_model_suffix()` gắn thêm `" [LOCAL]"` khi `actual_model != "unknown" and is_local_model(actual_model)`.
- Trong [`cli/commands/architecture.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py#L216-L243) (`327/800` LOC): trong `_print_door_triage_output()`, khi `evidence.get("valid") is True` và `evidence.get("local_only_review") is True` và `err_code != "POST_IMPL_REVIEW_MISSING"`, ghi `[WARN-LOCAL-ONLY-REVIEW] Post-Impl evidence '<matched_file>' (model=<primary_model>) ran on local-only model; Taste-Holder review advised.\n` ra `sys.stderr` (tuyệt đối không ghi `stdout` để giữ `--json` hợp lệ).

### `Q4` — Phục Hồi YAML EOF (`#4`), Tính Đúng Chi Phí Lãng Phí (`#5`), Ngân Sách LOC & Kiểm Định
- **`#4` Unclosed YAML Verdict Recovery ([`_peer_frontmatter.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L128-L178), `406/650` $\rightarrow$ `<= 430/650` LOC):** Thêm `_extract_unclosed_eof_verdict_block(content: str)` được gọi trong `_extract_all_frontmatter_blocks()` **chỉ khi `not blocks` và `content.startswith("---")`**. Xử lý **cả hai** ca thực tế: (a) thiếu `---` đóng tới EOF (`3cd09ea3`) và (b) thiếu `---` đóng trước Markdown heading đầu tiên (`3965922c`, dùng regex đã biên dịch neo đầu dòng `r"\r?\n(?=#{1,6}[ \t]+\S)"` không nhóm bắt để tránh khớp `#` trong danh sách/comment YAML thụt lề). Từ chối nếu tồn tại dòng đóng `---`; parse YAML bằng `safe_load_frontmatter_yaml()` + `_unwrap_nested_verdict_dict()`; chỉ chấp nhận khi `isinstance(data, dict) and "verdict" in data and "request_id" in data` (chặn prompt envelope hoặc fragment YAML bị cắt dở).
- **`#5` Real-Model Wasted Cost & Missing-`turn_completed` Retry Gap ([`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L224-L244), `645/650` $\rightarrow$ giữ `< 650` LOC):**
  - Đặt helper `resolve_wasted_usage_model(usage, candidate)` trong [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py) (hoặc `_peer_refusal_guard.py`, dư rộng ngân sách LOC) và gọi từ `_extract_wasted_usage()` để giữ `_peer_failover_signals.py` dưới trần `< 650` LOC. Thứ tự xác định model tính giá: `usage.get("primaryModelId")` $\rightarrow$ khóa có `totalTokens` cao nhất trong `usage.get("modelUsage")` (tie-break tất định `(-_safe_int(v.get("totalTokens")), str(k))`) $\rightarrow$ `candidate or "unknown"`.
  - Bịt kẽ hở `95693f49` trong `_signals_from_turn_events()` ([`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L327-L332)): khi `turn_completed` vắng mặt (watchdog ngắt sớm do kẹt quota retry), vẫn chấp nhận `events[retrying_idx]` nếu toàn bộ events sau đó (`events[retrying_idx + 1 :]`) chỉ gồm `tool_call_update` hoặc `retry_state` không phải `recovered`/`cleared` (khớp luật sẵn có của `_signals_from_turn_completed()`).
- **Ngân sách LOC toàn bộ module chạm tới (`RULE-2.20` & `test_peer_failover.py:1851-1872`):**

| Module | Hiện tại | Trần | Dự kiến |
| :--- | ---: | ---: | ---: |
| `_door_evidence.py` | `428` | `800` | `~500` |
| `door_policy.py` | `794` | `800` | `<= 797` |
| `_peer_telemetry.py` | `791` | `800` | `791` (`0` thêm) |
| `_peer_frontmatter.py` | `406` | `650` | `<= 425` |
| `_peer_failover.py` | `614` | `650` | `<= 618` |
| `_peer_failover_signals.py` | `645` | `650` | `<= 649` |
| `peer.py` | `633` | `650` | `633` (`0` thêm) |
| `cli/commands/architecture.py` | `327` | `800` | `~336` |

- **Docs Hygiene:** Cập nhật `.md/peer_exchange/PEER_HANDSHAKE.md` và [`docs/rules/execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md) (giữ `<= 24,576` bytes; hiện tại `23,196` bytes) ghi rõ `COND-PARTIAL-NO-TOOLS-REVIEW`, `local_only_review` / `[LOCAL]` / `[WARN-LOCAL-ONLY-REVIEW]`, trailer PR `Peer-Reviewed-By: grok session=<id>`, và ưu tiên chuỗi failover 4 tầng mặc định trước khi override `--model`/`force`. Đồng bộ `covered_sha256` tại `packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md`.
- **Kế hoạch Kiểm định (`ADR-0058` / `ADR-0067`):**
  1. Unit tests bao phủ `#2` (bỏ sót prod file chặn, bỏ sót `.md`/test qua, dán đủ prod file qua, chỉ ghi `target_files:` bị chặn, `signoff_diff` miễn trừ), `#3` (`local_only_review` single + `CombinedTelemetry`, `[LOCAL]`, `[WARN-LOCAL-ONLY-REVIEW]` ra `stderr` giữ nguyên JSON `stdout`, giữ `test_peer_failover.py:2203`), `#4` (unclosed EOF verdict parse được, prompt envelope & YAML cắt dở bị từ chối), `#5` (`modelUsage: {"local-coder": ...}` $\rightarrow$ `$0.00`).
  2. `verify-patch --preset ci` (`7/7` gates) + `pytest` (`test_peer*.py`, `test_door_policy.py`, `test_cli_contract_parity.py`) + `test_peer_module_split_loc_budget_and_public_exports`.
  3. **Outside Check 1:** Replay `updates.jsonl` thực tế của `3cd09ea3`, `3965922c`, `4c0c441c`, `1e989806`, `95693f49` qua `parse_verdict_from_md()` và `_extract_updates_failure_signals()`.
  4. **Outside Check 2:** E2E trên git repo tạm chạy `ccba-harness door-triage --require-post-impl-review --json` xác minh partial `no_tools=True` bị chặn bởi `COND-PARTIAL-NO-TOOLS-REVIEW`, full `no_tools=True` đạt, và local-only review gắn `local_only_review: true` + cảnh báo `stderr`.
  5. Post-Impl `code_review` (`resume_session_id: "new"`) + `door-triage --require-post-impl-review` trước khi merge PR.

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (`[TRIAGE-GATE §20.3]`)

- **Phiên `audit_direct` (`qwen-local-primary`, `no_tools: true`):** `af4619c9-c1ab-4483-9099-934f23c53614` $\rightarrow$ **`APPROVE`** (`Risk: 2`, `0` blocking, `2` advisory, `100.4s`, `16,120` tok, `\$0.0000`).

| Điều kiện / Ghi chú | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Hành động chốt |
| :--- | :---: | :---: | :--- |
| `COND-REGEX-ANCHORING` | `blocking: false` | **`[ADOPT_AS_IS]`** | Đối chiếu [`_peer_frontmatter.py:16-20`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L16-L20): dùng regex biên dịch neo `\r?\n` đầu dòng `r"\r?\n(?=#{1,6}[ \t]+\S)"` (không bắt nhóm, yêu cầu dấu cách/tab ngang + ký tự khác rỗng) nên không khớp `#` trong comment YAML thụt lề hay list item, và giữ an toàn CRLF/LF. |
| `COND-TOOLS-TRUTHY` | `blocking: false` | **`[REBUT_WITH_EVIDENCE]`** | Đối chiếu [`_peer_watchdog.py:529-552`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L529-L552) & [`_peer_failover_signals.py:544-553`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L544-L553): `opts.get("tools")` có kiểu `list[str] | None` (không phải `int`); biểu thức `not bool(opts.get("tools"))` đồng thời trả `True` an toàn cho cả `None`, `[]`, `False` lẫn `0`. Không cần thêm branch thừa. |
| Note: `_strip_frontmatter_body` regex O(N²) | advisory | **`[ADOPT_AS_IS]`** | Tái sử dụng `FRONTMATTER_PATTERN.match()` đã biên dịch sẵn tại [`_peer_frontmatter.py:16`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L16) ($O(N)$ tuyến tính, không thêm regex mới). |
| Note: cap `retry_state` depth in `_signals_from_turn_events` | advisory | **`[REBUT_WITH_EVIDENCE]`** | Đối chiếu [`_peer_failover_signals.py:300-337`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L300-L337): duyệt `events[retrying_idx + 1 :]` là một vòng lặp `all(...)` tuyến tính trên tail bị giới hạn `128 KB`, không đệ quy hay vòng lặp vô hạn. |
