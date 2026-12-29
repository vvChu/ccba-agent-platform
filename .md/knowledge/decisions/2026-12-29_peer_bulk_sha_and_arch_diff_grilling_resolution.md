# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Phân Tầng SHA-256 Bulk-Dirty, Định Tuyến Auto-Diff `arch_audit` Post-Impl & Chuẩn Hóa Họ Tag `peer-mcp`

- **Ngày chốt:** `2026-12-29`
- **Trạng thái:** `COMPLETED` (`PR #1201` @ `1e2fee9a` đã squash-merge; Pre-Impl `bb298944` $\to$ `b41f0ea2` `FINAL_ACCEPT`, Post-Impl `c2f4f0fd` $\to$ `2a89b1c5` `FINAL_ACCEPT` Risk `1` `0` blk / `0` adv, TRIHT `12/12` & Hub CI `8/8` PASS)
- **Phân loại cửa (`ADR-0067`):** `ONE_WAY_DOOR` (`> 3` tệp nguồn `ccba-harness` & chạm cổng xác thực bằng chứng hậu triển khai `_door_evidence.py`)
- **Biên lai Reuse-First (`ADR-0061`):** `ccba-platform find-seam --in peer_prompt --out peer_verdict --json` $\to$ `MATCH` (`seam_id: "peer_dispatch.v1"`, `index_sha256: "68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12"`)
- **Nguồn dữ liệu gốc:** Kiểm toán thực tế `6` phiên điều phối Peer Review sản xuất hậu [PR #1199](https://github.com/vvChu/ccba-agent-platform/pull/1199) (`b700f709`) trên Hub và `ccba-legal-knowledge` (`525c1af5`, `90ad187d`, `36b4e05e`, `1e01719e` + `02646ab6`, `04f38c67`, `fc6e5fe7`).

---

## 1. Bước 0 — Mục Tiêu Thực Chất & Cơ Chế Kiểm Chứng Độc Lập (`Outside Checks`)

1. **Mục tiêu cốt lõi:** Xử lý triệt để 3 điểm mù vận hành còn lại sau PR `#1199` mà không nới lỏng tính fail-closed của cổng `door-triage`, không tăng chi phí token suy luận, và không vi phạm trần LOC (`< 650` LOC cho 8 module peer tách nhỏ, `< 800` LOC cho các module còn lại):
   - Đóng dấu SHA-256 thực cho mã nguồn/test/tệp khai báo ngay cả trên nhánh Spoke có hàng nghìn tệp dữ liệu corpus dirty (`> 64` tệp).
   - Loại bỏ bất đối xứng ngữ cảnh và rubric của `arch_audit` khi chạy Post-Impl code review / `peer_co_review`.
   - Chống rơi rớt tag chẩn đoán mới trên tiến trình cha `peer-mcp` chạy dài hạn.
2. **Outside Checks độc lập:**
   - **OC-1 (Bulk-Dirty SHA-256 & TOCTOU):** Chạy `snapshot_reviewed_files_sha256` + `verify_verdict_file_freshness` trực tiếp trên trạng thái dirty thực tế `> 64` tệp (mô phỏng và đối chứng trên `ccba-legal-knowledge` `1,887` tệp dirty) — chứng minh `4/4` tệp code/test được đóng dấu SHA-256 đầy đủ, sửa trộm giữa phiên (TOCTOU) trên bất kỳ tệp Tier 1–3 hoặc tệp Tier 4 đã chụp đều bị chặn cứng (`valid == False`), trong khi phần dư dữ liệu phi sản xuất chưa sửa vẫn cho phép nghiệm thu qua `mtime` floor.
   - **OC-2 (Post-Impl `arch_audit` Auto-Diff & Rubric):** Chạy `peer-co-review --dry-run` và kiểm tra payload thực tế cho prompt `request_type: "review"` — chứng minh cả `code_review` lẫn `arch_audit` đều nhận `[AUTO-INJECTED GIT DIFF]` (`<= 24,576 B`, kẹp động `max_turns` `5 / 6 / 8`) và `CODE_REVIEW_SYSTEM_PROMPT`, trong khi `arch_audit` với `request_type: "plan"` vẫn giữ nguyên `build_plan_anchor_context` (`12,288 B`) và `AUDIT_BASE_SYSTEM_PROMPT`.
   - **OC-3 (`peer-mcp` Tag Family & Sanitizer):** Kiểm chứng `is_progress_line` và `sanitize_progress_log_line` bắt trọn `[PREFLIGHT-COST-GUARD]` cùng mọi tag chuẩn hóa `^\[(?:PEER|PREFLIGHT|WARN)-[A-Z0-9-]+\]` (trừ `[PEER-SUMMARY]`), đồng thời cắt sạch phần thông điệp tự do trước khi ghi `live_progress.log`.

---

## 2. Biên Bản Quyết Định Frontier (`Q1`–`Q3`)

### `Q1` — Phân Tầng Ưu Tiên SHA-256 (`<= 64` Tệp) Trên Kho Bulk-Dirty & Tách Leaf `_door_snapshot.py` (ĐÃ CHỐT)

- **Vấn đề thực chứng:** Trên `ccba-legal-knowledge` (`1,887` tệp dirty gồm `1,883` tệp corpus `legal_docs/**` + `.md/reports/**` và `4` tệp code/test), `snapshot_reviewed_files_sha256` tại [`packages/ccba-harness/src/ccba_harness/_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py) trả về `None` do `len(candidates) > 64`, làm cả `36b4e05e` lẫn `04f38c67` rơi về `reviewed_files_sha256: null` (chỉ kiểm tra `mtime`).
- **Quyết định thiết kế:**
  1. **Giữ nguyên 100% chế độ thường (`len(all_candidates) <= max_files`, mặc định `64`):** Không thêm khóa sentinel, giữ nguyên hành vi giao tập hợp trả về `{}` khi phát hiện sửa giữa phiên (TOCTOU) và fail-closed tuyệt đối trên mọi tệp dirty vắng mặt khỏi `reviewed_files_sha256`.
  2. **Phân tầng ưu tiên khi `len(all_candidates) > max_files` (chế độ Bulk-Dirty):**
     - **Tier 1:** Các đường dẫn khai báo tường minh trong `extra_rel_paths` (`target_files` + `source_documents`).
     - **Tier 2:** Mọi tệp sản xuất trong `dirty | diff_paths` (`not _is_non_production_review_path(rel)`).
     - **Tier 3:** Mọi tệp kiểm thử trong `dirty | diff_paths` (`_is_test_review_path(rel)`).
     - **Tier 4:** Các tệp tài liệu `.md` và tài nguyên nhị phân/ảnh phi sản xuất còn lại (`_is_bulk_doc_or_asset_path(rel)`).
     - Nếu riêng `len(Tier 1 | Tier 2 | Tier 3) > max_files`: fail-open an toàn về `None` (không bao giờ chụp thiếu mã nguồn/test/tệp khai báo mà tưởng là đủ).
     - Nếu `len(Tier 1 | Tier 2 | Tier 3) <= max_files`: chụp toàn bộ `Tier 1 | Tier 2 | Tier 3`, lấp đầy phần dư tới `max_files` theo thứ tự từ điển tất định từ `Tier 4`, và đóng dấu khóa sentinel nội bộ `BULK_OVERFLOW_SENTINEL_KEY = "::bulk_overflow::"` (`"1"`).
  3. **Bảo toàn chống TOCTOU trong chế độ Bulk-Dirty (`COND-Q1-NULL-POST`, `COND-Q1-CO-REVIEW-ABSENT`, `COND-Q1-YAML-SENTINEL`, `COND-Q1-FRESHNESS-SCOPE`):**
     - Trong `snapshot_reviewed_files_sha256`: giữ nguyên `.lower()` casefold khi tách `_is_test_review_path` và `_is_bulk_doc_or_asset_path` khỏi `_is_non_production_review_path` (vì `_peer_prompt_context.py` dùng predicate này để phân loại diff). Khi lấp phần dư từ `tier4_bulk`, nếu một tệp Tier 4 vượt `16 MiB` (`too_big`) hoặc lỗi đọc (`digest is None`), bỏ qua riêng tệp Tier 4 đó và tiếp tục lấp từ `tier4_bulk` thay vì hủy toàn bộ snapshot về `None`; đồng thời loại trừ khóa dự trữ `::bulk_overflow::` trong `_normalize_safe_rel_path`.
     - Trong `attach_post_review_sha256`: một khi `pre_sha is not None`, **cấm tuyệt đối** trả `verdict.reviewed_files_sha256` về `None` khi `post_sha is None` (ví dụ `must_cover` phình quá `64` giữa phiên, tệp `must_cover` phình quá `16 MiB`, hoặc `git status` lỗi giữa phiên). Nếu `post_sha is None`, gắn `TOCTOU_MODIFIED_SENTINEL = "__TOCTOU_MODIFIED__"` cho mọi khóa tệp thật trong `pre_sha` và **bỏ** `BULK_OVERFLOW_SENTINEL_KEY` để fail-closed trên toàn bộ kho. Chỉ bảo toàn `BULK_OVERFLOW_SENTINEL_KEY = "::bulk_overflow::"` (`"1"`) khi `BULK_OVERFLOW_SENTINEL_KEY in pre_sha and post_sha is not None`, đồng thời gắn `TOCTOU_MODIFIED_SENTINEL` cho mọi khóa tệp thật `k in pre_sha` có `post_sha.get(k) != pre_sha[k]`.
     - Trong `_intersect_reviewed_files_sha256` của [`packages/ccba-harness/src/ccba_harness/_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py): khi bất kỳ worker map nào chứa `BULK_OVERFLOW_SENTINEL_KEY`, duyệt trên **tập hợp hợp (union)** tất cả khóa tệp thật giữa mọi worker — chỉ giữ SHA khi khóa có mặt ở **tất cả** worker với cùng giá trị khác `TOCTOU_MODIFIED_SENTINEL`, ngược lại (thiếu ở 1 worker hoặc lệch SHA) bắt buộc ghi `TOCTOU_MODIFIED_SENTINEL`.
     - Bắt buộc kiểm thử round-trip YAML có trích dẫn cho `"::bulk_overflow::"` và `"__TOCTOU_MODIFIED__"` qua cả `render_verdict_header -> parse_verdict_from_md` lẫn `render_consensus_report_markdown -> parse_verdict_from_md`.
     - Trong `_apply_no_tools_coverage_guard`: bỏ qua khóa sentinel `::bulk_overflow::` khi tính `omitted_prod` và bảo toàn cả `::bulk_overflow::` lẫn mọi mục `TOCTOU_MODIFIED_SENTINEL` trên bản đồ đã lọc.
     - Trong `verify_verdict_file_freshness`: chỉ cho phép fallback sang `ts_epoch >= d_mtimes[rel]` đối với tệp vắng mặt khỏi `reviewed` khi đồng thời thỏa `reviewed.get("::bulk_overflow::") == "1"` **và** `_is_bulk_doc_or_asset_path(rel)`; mọi tệp code và test vắng mặt khỏi `reviewed` vẫn fail-closed tuyệt đối (OC-1 truyền tường minh danh sách tệp thay đổi/tệp mới vào `resolve_changed_files_freshness` khớp `cli/commands/architecture.py`).

### `Q2` — Định Tuyến Động `24 KB` Auto-Diff & `CODE_REVIEW_SYSTEM_PROMPT` Cho `arch_audit` Ở Pha Post-Impl (ĐÃ CHỐT)

- **Vấn đề thực chứng:** Trong phiên `peer_co_review` trên Hub (`request_type: "review"`), `code_review` (`1e01719e`) nhận `24 KB` auto-diff (`22` tool calls, `18,735` reasoning tok), trong khi `arch_audit` (`02646ab6`) bị đẩy vào `build_plan_anchor_context` và giữ `AUDIT_BASE_SYSTEM_PROMPT` (`27` tool calls, `29,394` reasoning tok `+57%`). Đồng thời log `usage.json` chứng minh `turn2_synthesis` chỉ tốn `~$0.10` (`85%–95%` KV-cache hit), nên tăng `max_turns` (`8 -> 12`) là phản tác dụng.
- **Quyết định thiết kế (`COND-Q2-SYSPROMPT-WIRE`, `COND-Q2-AUDIT-BUCKET`):**
  1. **Giữ nguyên** `max_turns` mặc định (`8` cho `code_review`/`arch_audit`, `9` cho `audit_plan`), giữ tĩnh `PROFILE_SPECS["arch_audit"]["system_prompt"] = AUDIT_BASE_SYSTEM_PROMPT` cho pha Pre-Impl, và giữ nguyên `"audit"` trong tập `("review", "verify", "audit", "implement")` của `_fallback_phase_prompt_from_envelope` đồng bộ với `_is_code_phase_target`.
  2. **Nâng cấp động `system_prompt` theo pha trên cả nhánh có tools lẫn `no_tools`:** Tại [`packages/ccba-harness/src/ccba_harness/_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py), mở rộng `_resolve_lineage_prompt_for_profile` để trả `(False, _resolve_phase_system_prompt(..., fallback_on_missing_lineage=True))` cho `arch_audit` (giữ `is_signoff = False`), và trong `_resolve_profile_tool_policy` gán `base_sys = lineage_prompt if (lineage_prompt and sys_prompt == AUDIT_BASE_SYSTEM_PROMPT) else sys_prompt` rồi trả về `(tools, disallowed, deny, base_sys)` ở nhánh có tools (thay vì chặn dưới `if is_signoff:`) cũng như dùng `base_sys` cho nhánh `no_tools`.
  3. **Định tuyến `24 KB` Auto-Diff cho Post-Impl `arch_audit`:** Tại [`packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py), **xóa câu lệnh `del prompt_path` ở đầu `enrich_prompt_with_workspace_context`** (tránh `UnboundLocalError` bị nuốt bởi `except Exception:`), bổ sung `_uses_code_review_diff_context` kiểm tra `eff_profile == "code_review"` hoặc (`eff_profile == "arch_audit"` kèm `opts.get("system_prompt") == CODE_REVIEW_SYSTEM_PROMPT`, hoặc fallback parse envelope khi `opts` không truyền `system_prompt`) để gọi `build_code_review_diff_context` (`24,576 B`).

### `Q3` — Chuẩn Hóa Regex Họ Tag `[PEER-*] / [PREFLIGHT-*] / [WARN-*]` & Bảo Toàn Ngân Sách LOC (ĐÃ CHỐT)

- **Vấn đề thực chứng:** `_PROGRESS_LINE_PREFIXES` tại [`packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`646 / 650` LOC) liệt kê từng tag nên bỏ sót `[PREFLIGHT-COST-GUARD]`; `_door_evidence.py` đang ở `793 / 800` LOC.
- **Quyết định thiết kế (`COND-Q3-COST-GUARD-SID`):**
  1. Thay danh sách liệt kê thủ công bằng `_PROGRESS_TAG_RE = re.compile(r"^\[(?:PEER|PREFLIGHT|WARN)-[A-Z0-9-]+\]")` trong `is_progress_line` (loại trừ tường minh `[PEER-SUMMARY]`), giữ biến tương thích `_PROGRESS_LINE_PREFIXES = ("[PEER-", "[PREFLIGHT-", "[WARN-")` và chuẩn hóa mọi dòng `[PREFLIGHT-COST-GUARD]` trong `sanitize_progress_log_line` về chuỗi tĩnh `"[PREFLIGHT-COST-GUARD] heavy follow-up blocked"` để không ghi `prior_sid` ra `live_progress.log` / `notifications/progress`, kéo `_peer_failover_signals.py` xuống `~632 / 650` LOC.
  2. Tách cụm chụp & phân tầng SHA-256 sang leaf module [`packages/ccba-harness/src/ccba_harness/_door_snapshot.py`](../../../packages/ccba-harness/src/ccba_harness/_door_snapshot.py) và re-export nguyên vẹn tại `_door_evidence.py`, đưa cả hai module xuống sâu dưới trần `< 800` LOC và mọi hàm `<= 50` LOC.

---

## 3. Đối Soát Điều Kiện Pre-Impl Peer Plan Audit (`§20.3` Triage)

### Pass 1 (`grok-4.7-build`, Session `bb298944-edd7-4943-b3cb-5ffffa8ba4d1`, `REVISE_PLAN`, Risk `4`, `4B / 3A`)

| ID | Mức độ | Đối chiếu `file:line` & Quyết định |
| :--- | :--- | :--- |
| `COND-Q1-NULL-POST` | Blocking | **`[ADOPT_AS_IS]`** — Đối chiếu `_door_evidence.py:279-287`, `_door_evidence.py:538-559`, `_door_evidence.py:589-591`: nếu `post_sha` trả `None` sau một `pre_sha` hợp lệ (do `must_cover` vượt `64` hoặc lỗi hash giữa phiên), để `verdict.reviewed_files_sha256 = None` sẽ mở lại nhánh `mtime`. Đã sửa thiết kế: (1) tệp `tier4_bulk` quá `16 MiB` hoặc `OSError` chỉ bị bỏ qua khi lấp slot thay vì hủy cả snapshot; (2) trong `attach_post_review_sha256`, khi `pre_sha is not None` mà `post_sha is None`, gắn `TOCTOU_MODIFIED_SENTINEL` cho mọi khóa thật trong `pre_sha` và bỏ `::bulk_overflow::` để fail-closed toàn diện (và chỉ giữ `::bulk_overflow::` khi `::bulk_overflow:: in pre_sha and post_sha is not None`). |
| `COND-Q1-CO-REVIEW-ABSENT` | Blocking | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_co_review.py:58-70`: phép giao hiện tại làm rơi khóa chỉ xuất hiện ở 1 worker. Đã sửa thiết kế: khi bất kỳ worker map nào chứa `::bulk_overflow::`, duyệt trên tập `union` tất cả khóa tệp thật giữa các worker; khóa thiếu ở bất kỳ worker nào hoặc lệch SHA đều bị ghi `TOCTOU_MODIFIED_SENTINEL`. |
| `COND-Q1-YAML-SENTINEL` | Blocking | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_frontmatter.py:415-423` và `_peer_co_review.py:282-297`: thực nghiệm xác nhận `yaml.dump` tự bọc nháy đơn `'::bulk_overflow::': '1'`. Đã bổ sung chặn khóa `"::bulk_overflow::"` trong `_normalize_safe_rel_path` (`_door_evidence.py:21-41`) và bắt buộc unit test round-trip qua cả `render_verdict_header -> parse_verdict_from_md` lẫn `render_consensus_report_markdown -> parse_verdict_from_md`. |
| `COND-Q2-SYSPROMPT-WIRE` | Blocking | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_watchdog.py:529-544`, `_peer_watchdog.py:623` và `_peer_prompt_context.py:588-595`: (1) `_resolve_profile_tool_policy` hiện chỉ gán `sys_prompt = lineage_prompt` dưới `if is_signoff:`, nên nhánh có tools của `arch_audit` phải trả trực tiếp `base_sys`; (2) `_peer_prompt_context.py:588` đang có `del prompt_path` ngay đầu `try:`, bắt buộc xóa `del prompt_path` để không gây `UnboundLocalError` bị `except Exception:` nuốt mất. |
| `COND-Q2-AUDIT-BUCKET` | Advisory | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_watchdog.py:457` và `_peer_session_discovery.py:188-192`: giữ nguyên `"audit"` trong `_fallback_phase_prompt_from_envelope` kèm `_has_plan_phase_token` để đồng bộ với `_is_code_phase_target`. |
| `COND-Q3-COST-GUARD-SID` | Advisory | **`[ADOPT_AS_IS]`** — Đối chiếu `_peer_failover_signals.py:617-632` và `_peer_dedup.py:542-547`: chuẩn hóa mọi dòng `[PREFLIGHT-COST-GUARD]` trong `sanitize_progress_log_line` về chuỗi tĩnh `"[PREFLIGHT-COST-GUARD] heavy follow-up blocked"` để tuyệt đối không lưu `prior_sid` vào `live_progress.log` hay `notifications/progress`. |
| `COND-Q1-FRESHNESS-SCOPE` | Advisory | **`[ADOPT_AS_IS]`** — Đối chiếu `cli/commands/architecture.py:173` và `_door_evidence.py:310-324`: truyền tường minh tệp code/test/overflow vào `resolve_changed_files_freshness` trong OC-1, và bảo toàn `.lower()` casefold trong cả 3 helper phân loại đường dẫn. |

### Pass 2 (`signoff_diff`, `copilot-gpt-4-1 [FALLBACK]`, Session `b41f0ea2-6e35-4ca1-9a26-9f24fed94c9c`, `FINAL_ACCEPT`, Risk `2`, `0B / 5A`)

| ID | Mức độ | Đối chiếu `file:line` & Quyết định |
| :--- | :--- | :--- |
| `PASS2-COND-Q1-NULL-POST` | Advisory | **`[ADOPT_AS_IS]`** — Ghi nhận xác nhận đóng kín nhánh `post_sha is None` và bỏ qua riêng tệp `tier4_bulk` quá cỡ/lỗi đọc tại `_door_evidence.py:279-287, 538-559`. |
| `PASS2-COND-Q1-CO-REVIEW-ABSENT` | Advisory | **`[ADOPT_AS_IS]`** — Ghi nhận xác nhận phép hợp (`union`) gắn `TOCTOU_MODIFIED_SENTINEL` cho khóa thiếu/lệch SHA khi có `::bulk_overflow::` tại `_peer_co_review.py:58-70`. |
| `PASS2-COND-Q1-YAML-SENTINEL` | Advisory | **`[ADOPT_AS_IS]`** — Ghi nhận xác nhận khóa dự trữ `::bulk_overflow::` bị chặn tại `_door_evidence.py:21-41` và có test round-trip YAML bắt buộc tại `_peer_frontmatter.py:415-423` & `_peer_co_review.py:282-297`. |
| `PASS2-COND-Q2-SYSPROMPT-WIRE` | Advisory | **`[ADOPT_AS_IS]`** — Ghi nhận xác nhận trả `base_sys` trên nhánh có tools tại `_peer_watchdog.py:529-544` và xóa `del prompt_path` tại `_peer_prompt_context.py:588`. |
| `COND-NON-REASONING-FALLBACK` | Advisory | **`[ADOPT_AS_IS]`** — Nhãn minh bạch tự động của harness (`_peer_telemetry.py`) xác nhận Pass 2 chạy delta signoff `$0.00` trên `copilot-gpt-4-1` do phiên cha `bb298944` vượt ngưỡng `56K` tokens (`61,961` input tokens). |

---

## 4. Lộ Trình Bàn Giao (`Impact-Based Handoff Gate — ADR-0067`)

1. Pre-Impl Peer Plan Audit đã đạt **`FINAL_ACCEPT` (`blocking_conditions == 0`)** qua 2 Pass (`bb298944` $\to$ `b41f0ea2`).
2. Post-Impl Code Review Pass 1 (`grok-4.7-build`, `c2f4f0fd-bb8f-4edb-afc5-e9e3654ab3cd`, `APPROVE_WITH_CONDITIONS`, Risk `3`, `1B / 1A`):
   - `COND-NO-TOOLS-TIER4-PROD` (`blocking: true`) — **`[ADOPT_AS_IS]`** (`_door_snapshot.py:251-256`): bỏ qua các khóa `_is_bulk_doc_or_asset_path(k)` khỏi `omitted_prod` trong `_apply_no_tools_coverage_guard` để tệp corpus `.json`/`.csv` lấp slot Tier 4 không gây chặn giả `COND-PARTIAL-NO-TOOLS-REVIEW` khi `no_tools=True`, giữ nguyên `_is_non_production_review_path` cho `_peer_prompt_context.py`.
   - `COND-MIXED-EMPTY-TESTS` (`blocking: false`) — **`[ADOPT_AS_IS]`** (`test_door_policy.py`): bổ sung 3 ca kiểm thử (`no_tools` trên corpus `.json`/`.csv`, `co-review` hỗn hợp 1 bên có/không có `::bulk_overflow::`, và `attach_post_review_sha256` khi `pre_sha == {}`).
3. Post-Impl Code Review Pass 2 (`signoff_diff`, `grok-4.7-build [FALLBACK]`, `2a89b1c5-d874-4652-b28b-0a66d7d3ecd7`): **`FINAL_ACCEPT`**, Risk `1`, **`0` blocking / `0` advisory**, `door-triage --enforce-tradeoff-card --require-post-impl-review` (`valid: true`).
4. Phát hành hoàn tất: [PR #1201](https://github.com/vvChu/ccba-agent-platform/pull/1201) đã squash-merge vào `origin/main` @ `1e2fee9a` (TRIHT `12/12` `100% Hermetic`, Hub CI `8/8` PASS, Base-Ancestor `2777d007` PASS, đã dọn worktree và nhánh local/remote).
