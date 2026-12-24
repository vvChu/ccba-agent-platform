# Quyết Định `/ccba-grilling` (`Q1`–`Q4`) — Tối Ưu Chi Phí & Giảm Auto-Synthesis Peer Review Qua Auto-Diff (`24 KB`) & Auto-Anchor Excerpts (`12 KB`)

> **Ngày chốt:** 2026-12-24  
> **Trạng thái:** `[COMPLETED — PR #1149 @ 7700d393 (Pre-Impl 34d8a2ae & Post-Impl fb6abb47 FINAL_ACCEPT, 0 blocking)]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`1` Atomic Micro-PR `feat/peer-auto-diff-and-anchor-context` trên `packages/ccba-harness/src/ccba_harness/`: thêm module nội bộ `_peer_prompt_context.py`, cập nhật mỏng `_peer_profiles.py`, `_peer_watchdog.py`, `_peer_failover_signals.py`, `_peer_dedup.py`, `peer.py`, `cli/commands/peer.py` + unit & `hypothesis` PBT tests)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in text --out text`): `NO_MATCH` — Tái sử dụng các Seam sẵn có (`ccba_maskara.redact_secrets_and_pii`, `_door_evidence._normalize_safe_rel_path` / `resolve_git_base_ref` / `_is_non_production_review_path`, `_parameter_cleanliness._run_git_ro`), không tạo Public Seam trùng lặp (`__init__.py` giữ nguyên `32` exports).

---

## 1. Bối Cảnh & Khai Phá Lịch Sử Thực Đo (`[đo thực tế]`)

Phân tích dữ liệu gốc từ **`209` phiên `grok-*`** trong `~/.grok/sessions/*/usage.json` + `events.jsonl` + `chat_history.jsonl`, **`21` phiên `code_review` có full trajectory (`2.85 MB` `tool_result`)**, **`62` phiên `audit_plan`**, và **`42` PR code gần nhất trên `main`**:

1. **Tỷ lệ chạm `max_turns_reached` (kích Turn 2 Auto-Synthesis) phân hóa cực mạnh theo profile:**
   - `code_review`: **`18/18` (`100.0%`)** chạm `max_turns=8` (trung bình `\$0.5073` lịch sử; `\$0.4610` sau `2026-12-21`). **`0/111`** prompt Pass 1 đính kèm `diff`, trong khi `code_review` cấm `Bash`.
   - `audit_plan`: **`42/62` (`67.7%`)** chạm `max_turns=9` (`\$0.350` nhóm nổ vs **`\$0.231`** nhóm tự xong `<= 9` turns — chênh `+51.5%`).
   - `signoff_diff`: chỉ **`6/95` (`6.3%`)** (`\$0.2135`) nhờ có sẵn Delta Diff + framing đóng khung `[SIGNOFF BUDGET]`.
   - `audit_direct` (`--no-tools`): **`0/3` (`0.0%`)** (`\$0.0816`), nhưng không thuộc `_POST_IMPL_PROFILES = {"code_review", "arch_audit"}` tại [door_policy.py](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L111) và chịu rào chắn `COND-PARTIAL-NO-TOOLS-REVIEW` tại [_door_evidence.py](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py#L356-L399).
2. **Bóc tách chi phí thật (`costUsdTicks` trên `13` phiên Pass-1 Auto-Synth sau `2026-12-21`):**
   - **Turn 1 (`8–9` calls gọi tool):** chiếm **`75.4%`** (`\$4.6686`, TB `\$0.34–\$0.38`/phiên).
   - **Turn 2 (`1` call Auto-Synthesis):** chiếm **`24.6%`** (`\$1.5215`, TB `\$0.117`/phiên; `11/13` phiên đạt `88–97%` KV-cache nhờ `_build_synthesis_opts` giữ nguyên `system_prompt`).
3. **Bóc tách `2.85 MB` `tool_result` của `21` phiên `code_review` (TB `135.9 KB`/phiên):**
   - **`50.0%` (`68.0 KB`/phiên):** `read_file` đọc nguyên tệp trên **chính các tệp nằm trong PR diff**.
   - **`32.9%` (`44.7 KB`/phiên):** `grep` outputs (`8.9%` lệnh trả `> 8 KB`, đỉnh `40 KB`).
   - **`15.3%` (`20.8 KB`/phiên):** `read_file` trên caller/contract ngoài diff.
   - **`14.4%` (`19.5 KB`/phiên):** đọc trùng cùng một tệp (`dup_read`) do `Anti-duplicate-read` tại [_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L220-L231) hiện chỉ bật khi `is_local=True`.
4. **Phân phối kích thước `git diff -U3` trên `42` PR code lịch sử (loại `uv.lock` & `.md/peer_exchange/*`):**
   - **Full Diff:** `P25 = 15.4 KB`, `P50 = 39.3 KB`, `P75 = 92.6 KB` → trần `16 KB` chỉ phủ `26.2%` PR (`<= 24 KB` phủ `35.7%`).
   - **Prod-Only Diff (trừ `tests/*`, `*.md`):** `P25 = 2.8 KB`, **`P50 = 13.4 KB`**, `P75 = 53.3 KB` → trần **`24 KB`** phủ trọn mã sản xuất cho **`61.9%` PR** và vẫn giữ tổng prompt `< 40,960 B` (`DEFAULT_LOCAL_PROMPT_MAX_BYTES`).
5. **Nguyên nhân `audit_plan` nổ `max_turns=9` (`62` phiên):**
   - Nhóm nổ (`n=42`) thực tế đã có sẵn **`9.5` điểm neo `file:line`** trên `6.0` tệp nhưng chỉ chứa **`71 B` code thực tế** (so với `3.6` anchors / `317 B` ở nhóm tự xong `<= 9` turns), buộc Grok tự mở từng điểm neo trước khi phản biện.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q4`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc Kỹ thuật |
| :--- | :--- | :--- |
| **Q1 (Cơ chế cốt lõi)** | Tự động hóa cơ học trong `ccba-harness` (Auto-Diff cho `code_review`, Auto-Anchor Excerpts cho `audit_plan`/`arch_audit`), không phụ thuộc agent dán tay hay prose đơn thuần | Lời nhắc `[TURN BUDGET]` đã có nhưng bị vi phạm `18/18` (`100%`) trên `code_review`; `0/111` prompt lịch sử có diff |
| **Q2 (`code_review` Auto-Diff & 3 bậc `max_turns`)** | Giữ profile `code_review`, nhúng `git diff --stat` + unified diff từ **`merge-base(base_ref, HEAD)` tới working tree** lọc qua Maskara trong trần **`24 KB`** (ưu tiên **Production Diff** trước, **Test/Doc Diff** sau; gồm tệp untracked mới). Điều tiết 3 bậc `suggested_max_turns`: (**Bậc 1**) `0` tệp bị lược/giữ kín → `5`; (**Bậc 2**) `0` tệp Prod bị lược/giữ kín nhưng lược Non-Prod → `6`; (**Bậc 3**) có tệp Prod bị lược/binary/secret → `None` (giữ `cur_turns` hiện hành). Bật `Anti-duplicate-read` toàn cục & framing *"Diff-First Verification"* | Cắt `50%` payload `read_file` tệp trong diff + `14.4%` `dup_read` + `2–3` vòng gọi cuối đắt nhất ở Turn 1; chống reverse hunks khi nhánh chậm hơn `origin/main` (`COND-DIFF-MERGE-BASE`) |
| **Q3 (`audit_plan` Auto-Anchor & Module Placement)** | Khi `profile in {"audit_plan", "arch_audit"}` phiên mới và thân prompt chứa `< 2,048 B` code fences, tự quét anchor `path/file.ext:10[-20]`, `:L10[-L20]`, `#L10[-L20]` hợp lệ trong `workspace_root`, trích cửa sổ code (`±10` dòng hoặc `L1..L2`, kẹp `<= 40` dòng/cửa sổ, gộp dải chồng lấp, tổng trần **`<= 12 KB`**, lọc Maskara). Mọi cửa sổ bị cắt do trần `40` dòng hoặc trần `12 KB` đều tính vào `omitted_anchors`; chỉ khi `>= 3` anchors hợp lệ và `omitted_anchors == 0` mới trả `suggested_max_turns = 7` cho `audit_plan` (ngược lại `None`). Đặt trọn trong `_peer_prompt_context.py` | `_peer_watchdog.py` đã `642/650` LOC & `peer.py` `635/650` LOC (`RULE-2.20`); không hạ `max_turns` khi anchor bị cắt cụt (`COND-ANCHOR-AND-TUPLE`) |
| **Q4 (An toàn, Đóng gói & Bàn giao)** | Đóng gói **1 Atomic Micro-PR** (`feat/peer-auto-diff-and-anchor-context`): tôn trọng `--max-turns` / `envelope.max_turns` tường minh (`explicit_max_turns`), kiểm tra cứng **`len(final_rendered.encode("utf-8")) <= 40,960 B` SAU cả Maskara và `[TURN BUDGET]` trailer** khi `is_local=True` (`COND-LOCAL-40960`), đưa `CCBA_PEER_AUTO_CONTEXT` vào `build_dispatch_dedup_key` & hiển thị đúng `Max Turns` hậu enrichment trên `--dry-run` (`COND-ROLLBACK-DRYRUN-DEDUP`) | Khả năng rollback tức thì không dính cache dedup cũ; tương thích `100%` với chữ ký spy hiện có |

---

## 3. Thiết Kế Chi Tiết (Đã Chốt Sau Peer Plan Audit Pass 1–3: `FINAL_ACCEPT`)

1. **Module mới `packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py` (`~200` LOC, mọi hàm `<= 50` LOC):**
   - **Hợp đồng trả về đồng nhất (`COND-ANCHOR-AND-TUPLE`):** Mọi nhánh (cả bypass, lỗi git/IO/Maskara lẫn thành công) của `enrich_prompt_with_workspace_context(raw_prompt, prompt_path, opts, *, is_local=False)` đều trả về đúng **3-tuple** `(rendered_body: str, suggested_max_turns: int | None, inline_context_mode: str | None)`. Nhánh bypass/no-op luôn trả `(raw_prompt, None, None)` và **không bao giờ ném ngoại lệ ra ngoài** (`try ... except Exception: return (raw_prompt, None, None)`).
   - **Kill-switch & điều kiện kích hoạt:** Bypass trả `(raw_prompt, None, None)` khi:
     - `is_auto_context_enabled()` là `False` (`CCBA_PEER_AUTO_CONTEXT.strip().lower() in {"0", "false", "no", "off"}`), hoặc
     - `opts.get("is_synthesis_turn")` / `not bool(opts.get("tools"))` / `str(opts.get("resume_session_id") or "").strip().lower() not in {"", "new"}`, hoặc
     - Không import được `ccba_maskara.redact_secrets_and_pii` hoặc lời gọi `redact_secrets_and_pii(...)` ném ngoại lệ (**fail-closed**).
   - **Chống lộ tệp nhạy cảm & chống mớm `read_file` (`COND-SECRET-READ-NUDGE`):**
     - Dùng `_normalize_safe_rel_path(ws_root, raw)` ([_door_evidence.py](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py#L20-L40)) chống path-traversal/symlink escape.
     - Định nghĩa hàm `_is_secret_denied_path(rel: str) -> bool` kiểm tra **case-folded** (`name = PurePosixPath(rel).name.lower()`, `parts_lower`) khớp chính xác danh sách nhạy cảm: `.env`, `.env.*`, `*.env`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `id_rsa`, `id_rsa.*`, `id_ed25519`, `id_ed25519.*`, `credentials.json`, `.netrc`, `.npmrc`, `.pypirc` (không dùng wildcard thô `*secret*` để tránh loại nhầm module mã nguồn như `_secret_scanner.py` — nội dung chuỗi bí mật trong mã nguồn sẽ do `redact_secrets_and_pii` che).
     - Mọi tệp khớp `_is_secret_denied_path`: (a) **cấm** nhúng nội dung vào prompt, (b) **cấm tuyệt đối** xuất hiện trong danh sách `[OMITTED FROM INLINE DIFF — use read_file if needed]` để không mớm reviewer gọi `read_file` vào tệp bí mật, và (c) nếu là đường dẫn không thuộc `_is_non_production_review_path(rel)` thì tăng `withheld_prod_count += 1` → ép rơi về **Bậc 3 (`suggested_max_turns = None`)**.
   - **Nhánh `code_review` (`build_code_review_diff_context` — `COND-DIFF-MERGE-BASE`, `COND-DIFF-SPLIT-EDGES`):**
     - Bỏ qua nếu thân prompt (sau `_strip_frontmatter_body`) đã có ```` ```diff ```` hoặc `\ndiff --git `, hoặc `ws_root is None`, hoặc `not _is_git_work_tree(ws_root)`.
     - Xác minh `HEAD` hợp lệ (`_run_git_ro(ws_root, ("--no-optional-locks", "rev-parse", "--verify", "--quiet", "HEAD^{commit}"))` khác `None`; unborn `HEAD` → no-op). Lấy `target_ref = resolve_git_base_ref(ws_root)` (`None` → no-op), rồi tính **`mb_raw = _run_git_ro(ws_root, ("--no-optional-locks", "merge-base", target_ref, "HEAD"))`** (`mb = (mb_raw or "").strip()`; **không fallback về `"HEAD"`** — nếu `mb_raw is None` hoặc `not mb`, trả ngay `(raw_prompt, None, None)` no-op để cây bẩn thiếu lịch sử không bao giờ chỉ nhúng unstaged edits rồi hạ `max_turns` xuống `5` theo `COND-MERGE-BASE-NONE`). Nếu bất kỳ lệnh `_run_git_ro` chính nào trả `None` (timeout `5.0s` / lỗi git) → no-op `(raw_prompt, None, None)`.
     - Gọi `git diff --no-ext-diff --no-color -U3 <mb> -- . ":(exclude).md/peer_exchange" ":(exclude)uv.lock" ":(exclude)*.lock" ":(exclude)*package-lock.json" ":(exclude)*pnpm-lock.yaml"` để loại lockfiles ngay từ tầng `git` trước khi buffer vào bộ nhớ (`COND-DIFF-SPLIT-EDGES`). Cộng thêm hunk tổng hợp cho tệp text untracked mới (`git ls-files --others --exclude-standard -z`, bỏ qua lockfiles / `.md/peer_exchange` / `_is_secret_denied_path` / binary `\x00` / `> 1 MiB`; nếu tổng untracked hợp lệ `> 32` tệp thì phần dư tính vào `omitted_prod`/`omitted_non_prod`).
     - Bộ tách patch theo `^diff --git ` xử lý đầy đủ đường dẫn đặt trong ngoặc kép C-style (`"a/..." "b/..."` với `ast.literal_eval` an toàn / unescape), `rename from` / `rename to`, xóa tệp (`+++ /dev/null`), và phát hiện `Binary files ... differ` / `GIT binary patch` (bỏ qua nội dung binary, nếu thuộc Production thì tăng `withheld_prod_count` để giữ `suggested_max_turns = None`).
     - Ghép bảng tóm tắt thay đổi (đã loại đường dẫn secret) + Production patches trước + Non-Production patches sau trong `budget_bytes = 24_576` (hoặc ngân sách co giãn cho `is_local`), redact toàn khối qua `redact_secrets_and_pii(..., dialect="bracket_suffix")`. Chỉ in các đường dẫn **non-secret** bị lược vì tràn ngân sách trong `[OMITTED FROM INLINE DIFF — use read_file if needed]`.
     - Tính `suggested_max_turns` (`COND-PBT-NONE-VS-8`):
       - **Bậc 1 (`diff_complete`):** `withheld_prod_count == 0` và `omitted_prod == []` và `omitted_non_prod == []` → `5`.
       - **Bậc 2 (`diff_prod_complete`):** `withheld_prod_count == 0` và `omitted_prod == []` nhưng `len(omitted_non_prod) >= 1` → `6`.
       - **Bậc 3 (`diff_partial`):** `withheld_prod_count > 0` hoặc `len(omitted_prod) >= 1` → `None` (caller giữ nguyên `cur_turns`).
   - **Nhánh `audit_plan` / `arch_audit` (`build_plan_anchor_context` — `COND-ANCHOR-AND-TUPLE`):**
     - Bỏ qua nếu tổng fenced code blocks trong thân prompt `>= 2,048 B`.
     - Quét regex `r"([\w./-]+\.(?:py|md|yml|yaml|toml|json|sh|ts|tsx|js))(?:#L|:L?)(\d+)(?:-L?(\d+))?"` (hỗ trợ cả `:10-20`, `:L10-L20`, `#L10-L20`), kiểm tra `_normalize_safe_rel_path` & `not _is_secret_denied_path(rel)`.
     - Gộp các cửa sổ chồng lấp trên cùng tệp (`±10` dòng quanh neo đơn). Nếu một cửa sổ sau gộp dài `> 40` dòng phải cắt xuống `40` dòng, **hoặc** không còn vừa ngân sách `12,288 B`, đều tăng `omitted_anchors += 1`. Redact khối kết quả qua Maskara.
     - Nếu `effective_profile == "audit_plan"`, `valid_anchor_count >= 3`, và `omitted_anchors == 0` → `suggested_max_turns = 7` (`inline_context_mode = "anchors_complete"`); ngược lại `suggested_max_turns = None` (`inline_context_mode = "anchors_partial"`).
2. **Khóa Cứng Trần `40,960 B` Hậu Render Cho Local + Tích Hợp Dedup & Dry-Run (`COND-LOCAL-40960`, `COND-ROLLBACK-DRYRUN-DEDUP`):**
   - **Ghi nhận cờ `explicit_max_turns` (`COND-EXPLICIT-SETTER`):**
     - Trong `_resolve_grok_profile_options` ([_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L603-L642)), gán `"explicit_max_turns": (max_turns is not None or (envelope is not None and envelope.max_turns is not None))` vào `opts`.
     - Trong `prepare_effective_prompt_file` ([_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L266-L296)), chỉ áp dụng `opts["max_turns"] = min(cur_turns, suggested_turns)` khi `suggested_turns is not None and not bool(opts.get("explicit_max_turns"))`.
   - **Hậu kiểm `40,960 B` trong `prepare_effective_prompt_file` ([_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L266-L296)):**
     - Giữ nguyên chữ ký `prepare_effective_prompt_file(prompt_path: Path, opts: dict[str, Any], *, is_local: bool = False) -> tuple[Path, Path | None]` và giữ nguyên hợp đồng unlink + re-raise `OSError` khi ghi file tạm thất bại trực tiếp ([test_peer.py](../../../packages/ccba-harness/tests/test_peer.py#L2484-L2513)).
     - Sau khi chạy `enrich_prompt_with_workspace_context` (với ước lượng trần ban đầu) **VÀ** `inject_turn_budget_guidance(...)`, đo trực tiếp `len(rendered.encode("utf-8"))`. Nếu `is_local=True` và vượt `DEFAULT_LOCAL_PROMPT_MAX_BYTES (40,960 B)`: thử gọi lại enrichment với ngân sách giảm trừ chính xác phần dôi (`excess_bytes + 256`), và nếu vẫn `> 40,960 B` thì **rơi an toàn về bản chưa nhúng context (`inject_turn_budget_guidance(raw, orig_max_turns, ...)`) đồng thời khôi phục `opts["max_turns"] = orig_max_turns`**. Bảo đảm tuyệt đối không bao giờ làm phình prompt vượt `40,960 B` trên local model!
   - **Bọc an toàn `try / except / finally` trong `_execute_candidate_once` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L460-L486), `COND-PREPARE-EXCEPT`):**
     - Tạo bản sao `eff_opts = {**apply_local_failover_turn_cap(opts, candidate, is_fallback=is_fallback), "workspace_root": cwd}`, khởi tạo `tmp_prompt: Path | None = None` trước `try:`, gọi `prepare_effective_prompt_file` bên trong `try:`, bắt **`except Exception as exc:`** (ghi chẩn đoán vào `diag_out` và `return False` để `run_candidates_with_failover` tại [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L558) chuyển sang ứng viên kế tiếp thay vì gãy chuỗi failover), và luôn dọn `if tmp_prompt is not None: tmp_prompt.unlink(missing_ok=True)` trong `finally:`.
   - **`_INTERNAL_OPT_KEYS` ([_peer_failover_signals.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L525-L536)):** thêm `"explicit_max_turns", "workspace_root", "inline_context_mode"` trên cùng dòng (`647/650` LOC giữ nguyên).
   - **Dedup Identity ([_peer_dedup.py](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py#L120-L145)):** thêm tham số tùy chọn cuối `auto_context_enabled: bool | None = None` vào `build_dispatch_dedup_key` (mặc định đọc `is_auto_context_enabled()` từ `CCBA_PEER_AUTO_CONTEXT`). Tương thích ngược `100%` với mọi lời gọi 10 tham số vị trí (gồm PBT Theorem 9 tại `test_peer_failover_properties.py:178`), đồng thời khi bật `CCBA_PEER_AUTO_CONTEXT=0` sẽ đổi ngay SHA-256 dedup key, ngăn tái sử dụng biên lai cũ!
   - **Dry-Run Parity ([cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L252-L286)):** trong `_print_dispatch_dry_run`, tính `preview_opts` trên bản sao options của `model` đầu chuỗi hữu hiệu (gọi helper preview không ghi file tạm ra đĩa) để `[DRY-RUN] Max Turns:` và `--max-turns` phản ánh chính xác con số hậu enrichment (`5 / 6 / 7 / 8 / 9`).
   - **Global `Anti-duplicate-read` ([_peer_profiles.py](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L218-L256)):** bật dòng `Anti-duplicate-read` cho mọi model, thêm dòng `"Diff-First / Excerpt-First Verification"` khi `inline_context_mode` khác `None`, và cập nhật [test_peer_review_hardening.py](../../../packages/ccba-harness/tests/test_peer_review_hardening.py#L1146).

---

## 4. Kế Hoạch Kiểm Chứng & Outside Check

1. **Unit & Property-Based Tests (`packages/ccba-harness/tests/test_peer_prompt_context.py`, `pytest.mark.fast < 2s`):**
   - PBT phân tầng `24 KB`: ưu tiên Prod trước Non-Prod; kiểm tra Bậc 1 (`5`), Bậc 2 (`6`), và Bậc 3 (`suggested_max_turns is None` — caller giữ nguyên `cur_turns`, kể cả `explicit_max_turns` hay cap `4` của local/copilot theo `COND-PBT-NONE-VS-8`).
   - Test `merge-base` vs nhánh chậm hơn `origin/main` (không sinh reverse hunks), unborn `HEAD`, non-git `tmp_path`, `_run_git_ro -> None`, rename/quoted paths/binary files (`COND-DIFF-MERGE-BASE`, `COND-DIFF-SPLIT-EDGES`).
   - Test `_is_secret_denied_path` case-folded (`.ENV`, `id_ed25519`, `cert.p12` bị loại khỏi cả diff lẫn danh sách `[OMITTED...]` và ép Bậc 3 `None`, trong khi `secret_scanner.py` vẫn được giữ và redact nội dung qua Maskara; lỗi Maskara → fail-closed skip theo `COND-SECRET-READ-NUDGE`).
   - PBT hậu kiểm cứng `len(final_bytes) <= 40,960` trên `is_local=True` kể cả khi Maskara mở rộng chuỗi `[REDACTED:...]` (`COND-LOCAL-40960`).
   - Test Auto-Anchor `12 KB`: cả 3 dạng `:10`, `:L10`, `#L10`, cửa sổ `> 40` dòng bị clamp tăng `omitted_anchors` giữ `max_turns = 9` (`COND-ANCHOR-AND-TUPLE`).
   - Test `CCBA_PEER_AUTO_CONTEXT=0` làm đổi `build_dispatch_dedup_key` và `--dry-run` in đúng `Max Turns: 5/6/7` (`COND-ROLLBACK-DRYRUN-DEDUP`).
2. **Cổng tất định:** `pytest packages/ccba-harness/tests/test_peer*.py -q` & `CCBA_AI_MOCK=1 python -m ccba_harness verify-patch --preset ci` (`8/8` PASS).

---

## 5. Kết Quả Pre-Impl Peer Plan Audit (`ccba-peer`)

### Pass 1 (`audit_plan`, `session_id: 94ea482c-db4a-431e-bee7-90026d002426`, `grok-4.7-build`, `\$0.6035`) — `REVISE_PLAN` (`5` blocking, `2` advisory)

| ID | Triage (`§20.3`) | Đối chứng `file:line` & Cập nhật Thiết kế |
| :--- | :--- | :--- |
| `COND-DIFF-MERGE-BASE` *(blocking)* | `[ADOPT_AS_IS]` | `_door_evidence.py:564-580`, `_parameter_cleanliness.py:557-571`, `peer.py:460-486` → Đổi sang `git merge-base <target_ref> HEAD` rồi diff tới working tree; no-op khi `cwd=None`/unborn `HEAD`/`_run_git_ro=None`; đưa `prepare_effective_prompt_file` vào trong `try:` của `_execute_candidate_once` và bắt mọi ngoại lệ không làm gãy failover |
| `COND-SECRET-READ-NUDGE` *(blocking)* | `[ADOPT_AS_IS]` | `_peer_profiles.py:390-392` → Đổi sang case-folded exact/suffix `_is_secret_denied_path` (`.env*`, `*.env`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `id_rsa*`, `id_ed25519*`, ...), cấm liệt kê đường dẫn secret trong `[OMITTED...]`, tính secret Prod vào `withheld_prod_count` giữ `max_turns=8`, và bắt lỗi `redact_secrets_and_pii` fail-closed |
| `COND-LOCAL-40960` *(blocking)* | `[ADOPT_AS_IS]` | `_peer_refusal_guard.py:24`, `_peer_watchdog.py:266-295` → Hậu kiểm `len(rendered.encode("utf-8")) <= 40,960` **sau** cả Maskara redaction và `[TURN BUDGET]` trailer; nếu vượt thì co ngân sách hoặc fallback về bản chưa nhúng context + khôi phục `orig_max_turns` |
| `COND-ANCHOR-AND-TUPLE` *(blocking)* | `[ADOPT_AS_IS]` | Mở rộng regex khớp cả `:10`, `:L10`, `#L10`; cửa sổ bị kẹp `40` dòng hoặc tràn `12,288 B` đều tăng `omitted_anchors` giữ `audit_plan` ở `9`; thống nhất mọi nhánh trả về 3-tuple `(raw_prompt, None, None)` |
| `COND-ROLLBACK-DRYRUN-DEDUP` *(blocking)* | `[ADOPT_AS_IS]` | `_peer_dedup.py:120-145`, `cli/commands/peer.py:252-286` → Đưa `is_auto_context_enabled()` vào `build_dispatch_dedup_key` (tham số tùy chọn cuối, giữ tương thích PBT Theorem 9) và hiển thị `Max Turns` hậu enrichment trong `_print_dispatch_dry_run` |
| `COND-DIFF-SPLIT-EDGES` *(advisory)* | `[ADOPT_AS_IS]` | Loại `.md/peer_exchange`, `uv.lock`, `*.lock`, `*package-lock.json`, `*pnpm-lock.yaml` ngay trong git pathspec `:(exclude)...`; hỗ trợ quoted paths, rename, delete, và binary diff lines |
| `COND-PBT-NONE-VS-8` *(advisory)* | `[ADOPT_AS_IS]` | Thống nhất Bậc 3 trả `suggested_max_turns = None` để caller giữ nguyên `cur_turns` (gồm cả `--max-turns` tường minh và cap `4` của local/copilot) |

### Pass 2 (`signoff_diff`, `session_id: 3fcde7de-eb4b-4c1b-91ff-38043959ddb2`, `grok-4.7-build`, `\$0.3372`) — `REVISE_PLAN` (`2` blocking, `1` advisory; đóng `5/7` điều kiện Pass 1)

| ID | Triage (`§20.3`) | Đối chứng `file:line` & Cập nhật Thiết kế |
| :--- | :--- | :--- |
| `COND-PREPARE-EXCEPT` *(blocking)* | `[ADOPT_AS_IS]` | `peer.py:460-486`, `_peer_failover.py:558`, `test_peer.py:2484-2513` → Giữ hợp đồng unlink + re-raise `OSError` trực tiếp trên `prepare_effective_prompt_file` cho `test_peer.py:2484`, đồng thời bổ sung `except Exception as exc:` trong `_execute_candidate_once` ghi `diag_out` và trả `False` (kèm `finally:` unlink `tmp_prompt`) để không bao giờ làm nổ `run_candidates_with_failover` |
| `COND-MERGE-BASE-NONE` *(blocking)* | `[ADOPT_AS_IS]` | Xóa bỏ hoàn toàn fallback `"HEAD"` khi `git merge-base <target_ref> HEAD` trả `None` hoặc rỗng — Mode A trả ngay `(raw_prompt, None, None)` no-op |
| `COND-EXPLICIT-SETTER` *(advisory)* | `[ADOPT_AS_IS]` | Ghi tường minh nơi đặt cờ `"explicit_max_turns"` tại `_resolve_grok_profile_options` (`_peer_watchdog.py:603-642`) và điều kiện hạ `min(cur_turns, suggested_turns)` trong `prepare_effective_prompt_file` |

### Pass 3 (`signoff_diff`, `session_id: 34d8a2ae-381d-4a81-9fca-ad1f59d86606`, `grok-4.7-build`, `\$0.2549`, `82.2s`, `87.6%` KV-cache) — `FINAL_ACCEPT` (`0` blocking, `0` advisory, `risk_score: 2`)

- Đóng trọn vẹn `3/3` điều kiện còn lại (`COND-PREPARE-EXCEPT`, `COND-MERGE-BASE-NONE`, `COND-EXPLICIT-SETTER`), tích lũy **`10/10` điều kiện đã giải quyết (`0` blocking, `0` advisory)**. Kế hoạch sẵn sàng chuyển sang pha thực thi Atomic Micro-PR ngay khi người dùng xác nhận `proceed`.
