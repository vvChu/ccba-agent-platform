# Biên Bản Phỏng Vấn Grilling (`F1`–`F6`) — Hardening Cơ Chế Peer Review (`ccba-harness`)

> **Ngày chốt:** `2026-12-13`  
> **Baseline:** `main @ 251d9db6` (`PR #1079`)  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/ccba_platform_cli.py find-seam --in markdown --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` (tính năng lõi thuộc nội bộ `packages/ccba-harness`).  
> **Trạng thái:** `IMPLEMENTED & VERIFIED — Ready for PR (feat/peer-review-hardening-f1-f6, Post-Impl blocking == 0)`  
> **Báo cáo Peer Plan Audit & Post-Impl Review (`grok-4.7-build`):**
> - **Pass 1 (`audit_plan`):** `64a30bae-da3f-4462-9017-ca2822f2477a` · Verdict: **`REVISE_PLAN`**, Risk: **`4`**, Blocking: **`6`** (`COND-F1-LOC-HEADROOM`, `COND-F2-OVERWRITE-CONTRACT`, `COND-F3-COOLDOWN-ORDER`, `COND-F4-NORMALIZE-BEFORE-ERROR`, `COND-F5-SIZE-GUARD-SCOPE`, `COND-F6-CLEAR-AND-SCHEMA`), Advisory: **`2`** (`COND-F6-PARITY-TEST`, `COND-F5-TOKEN-HEURISTIC`) · `718.33s`, `\$0.9869`
> - **Pass 2 (`signoff_diff`, `--fork-session`):** `3068296b-c760-4b60-9659-1f1243ee3313` · Verdict: **`REVISE_PLAN`**, Risk: **`3`**, Blocking: **`2`** (`COND-F1-IMPORT-CYCLE`, `COND-F2-ALLOW-COMPLEMENT`), Advisory: **`0`** · `389.70s`, `\$0.5153`
> - **Pass 3 (`signoff_diff`, `--fork-session`):** `eff09476-3f92-4d56-9568-df88fc6f12cd` · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk: **`2`**, Blocking: **`0`**, Advisory: **`1`** (`COND-F1-SNIPPET-CONST` — `[ADOPT_AS_IS]`) · `215.47s`, `\$0.5085`
> - **Post-Impl (`code_review`, `resume_session_id: "new"`):** `48161a24-144d-4da2-ba21-cf9e8df0c8af` · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk: **`2`**, Blocking: **`0`**, Advisory: **`3`** (`COND-F2-DECISION-TABLE`, `COND-F2-FINALIZE-RACE`, `COND-F5-GUARD-LOG`) · `475.73s`, `\$0.6294` (`same_family: false`, output `.md/peer_exchange/grok_review_peer_review_hardening_post_impl.md`)

---

## 1. Dữ Kiện Thực Tế & Phân Tích Nguyên Nhân Gốc

Theo dấu vết thực thi phiên `da9906b6-0da9-468c-9879-a945d93d5308` trên Spoke `IDOP-CCBA-WAY` (`9` lượt `peer_dispatch` hoàn tất + `2` lỗi khởi chạy/fail chuỗi; tổng `3,786,828` tokens, `~$6.1125`), 5 điểm nghẽn cụ thể đã xuất hiện và gây tổn thất trực tiếp:

1. **Ghi đè biên bản cha khi nối tiếp phiên (`task-879` đè `task-706`):** `signoff_diff` ghi trùng `output_file` với biên bản `arch_audit` gốc (`49f71709`), làm gãy chuỗi `_verify_forked_lineage` trong [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L656-L690). Hậu quả là `door-triage --require-post-impl-review` báo `POST_IMPL_REVIEW_MISSING`, buộc chạy lại 1 lượt `arch_audit` mới (`task-925`, `354,745` tokens, `\$0.7970`, `2m04s`).
2. **Cross-provider fork `grok-*` $\to$ `claude-*` (`task-216`):** Khi `grok-4.7` hết quota 24h ở Pass 2 `signoff_diff`, harness đẩy `--fork-session` (`133,073` input tokens, `0` cached) sang `claude-opus-5-5-high` và dính `stop_reason: "refusal"` sau `8s` (`\$0.6654` wasted), đồng thời kích hoạt `[PEER-REFUSAL-COOLDOWN]` toàn cục `1800s` khiến PR `#299` kế tiếp (`resume="new"`) phải rơi xuống `same-family` (`gemini-4-hydrogen-xhigh`).
3. **Thông báo lỗi preflight gây hiểu nhầm (`task-452`):** Prompt viết `to_agent: "grok-4.7"` khiến Pydantic `ValidationError` bị nuốt trong [`parse_envelope_from_md`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L254-L272), còn [`_load_validated_envelope`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L256-L278) báo chung là `lacks valid YAML frontmatter (--- ... ---)`.
4. **Local size guard bỏ sót kích thước `target_files` (`task-676`):** Prompt chỉ `~6 KB` (`<= 40 KB`) nhưng đính kèm `18` `target_files`, làm ngữ cảnh nạp vào `local-coder` vọt lên `91,307 > 80,000` tokens và fail `400 Bad Request` (`18s`, `50,164` tokens wasted).
5. **Thiếu CLI quản lý cooldown & hiển thị `same_family` trong `door-triage`:** Khi nâng cấp gói `SuperGrok Lite`, người vận hành phải sửa tay `~/.grok/.ccba_quota_cooldown.json`; đồng thời `post_impl_review_evidence` trong `door-triage` chưa xuất thông tin `primary_model` / `same_family`.

---

## 2. Các Quyết Định Đã Chốt Qua `/ccba-grilling` & Hiệu Chỉnh Sau Audit (`F1`–`F6`)

### `F1` — Phạm Vi & Ràng Buộc Ngân Sách LOC (`RULE-2.20` + `COND-F1-LOC-HEADROOM`, `COND-F1-IMPORT-CYCLE`)
- Triển khai trọn bộ **5 hạng mục (`#1`–`#5`)** trong một đợt thống nhất.
- [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) hiện `647` LOC trong khi [`test_peer_module_split_loc_budget_and_public_exports`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1851-L1868) khóa cứng `< 650` LOC cho `_peer_failover.py`, `_peer_frontmatter.py` (`356` LOC), và `peer.py`. Do đó:
  - Rút hẳn `DEFAULT_LOCAL_PROMPT_MAX_BYTES`, `DEFAULT_LOCAL_RESUME_MAX_TOKENS`, `_LOCAL_MODEL_PREFIXES`, `is_local_model`, `_apply_local_size_guard` (`:550-578`), và `_emit_cooldown_logs` (`:581-608`) từ `_peer_failover.py` sang [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`354` LOC, không thuộc danh sách trần 650) rồi re-export lại trong `_peer_failover.py` (`from ._peer_refusal_guard import ... as ...`), hạ `_peer_failover.py` xuống `< 600` LOC.
  - Vì `_peer_failover.py:17-26` đã import `_peer_refusal_guard` ở cấp module, các hàm chuyển sang `_peer_refusal_guard.py` chỉ **lazy-import bên trong thân hàm** các hàm session/cooldown từ `._peer_failover` (`estimate_parent_session_context_tokens`, `load_active_cooldowns`, `is_cooldown_ignored`) — triệt tiêu hoàn toàn vòng lặp import (`COND-F1-IMPORT-CYCLE`), đồng thời import `DEFAULT_STDERR_SNIPPET_MAX_CHARS` từ `_peer_failover_signals.py:15` (không import `_peer_refusal_guard`) và giữ nguyên re-export trên `_peer_failover.py` cho `test_peer_failover.py:846` (`COND-F1-SNIPPET-CONST`).
  - Bổ sung tham số tùy chọn `target_files: Sequence[str] | None = None` cho `_apply_local_size_guard` và `filter_candidates_for_dispatch`, nối tại `prepare_invoke_context` (`_peer_failover.py:353-364`) qua `_select_dispatch_candidates` với `target_files=envelope.target_files` và `cwd=workspace_root`.
  - Đặt toàn bộ thân logic mới của `F2`, `F3`, `F5`, và helper lưu trữ `F6` vào `_peer_refusal_guard.py`; `_peer_failover.py` chỉ gọi qua `1` dòng tại mỗi điểm neo.
  - Tách subcommand `peer-cooldown` sang tệp mới `cli/commands/peer_cooldown.py`, giữ [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`793 / 800` LOC) nguyên vẹn.
  - Giữ bổ sung của [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L734-L741) (`786 / 800` LOC) nằm gọn trong dict trả về của `_evaluate_verdict_candidate`.

### `F2` — Guard Chống Ghi Đè Biên Bản Cha (`#1` + `COND-F2-OVERWRITE-CONTRACT`, `COND-F2-ALLOW-COMPLEMENT`)
- Helper `check_parent_verdict_overwrite(target_out, *, request_id, resume_session_id)` đặt trong `_peer_refusal_guard.py`:
  - Đánh giá trên `target_out` đã resolve (`resolve_path_against_root` nếu có `-o`, ngược lại `prompt_path.parent / Path(envelope.output_path).name`), sử dụng giá trị `eff_resume = opts.get("resume_session_id")` sau `_resolve_grok_profile_options`.
  - Đọc an toàn `existing_sid = str(getattr(verdict.telemetry, "session_id", "") or "").strip()` (tránh lỗi `AttributeError` khi `telemetry` là `None` hoặc `CombinedTelemetry`), chuẩn hóa `eff_resume = str(resume_session_id or "").strip()`, đặt `has_real_resume = bool(eff_resume and eff_resume.lower() != "new")` và `has_real_existing_sid = bool(existing_sid and existing_sid.lower() != "none")`.
  - **Hợp đồng bù Boolean chặt chẽ (`allow == not block`, giữ nguyên tương thích stale-output `session_id=None`):**
    - Đặt `parent_hit = has_real_resume and existing_sid == eff_resume` và `diff_real_sid = has_real_existing_sid and verdict.request_id != request_id`.
    - **Cho phép ghi đè (`True`)** khi và chỉ khi: `target_out` chưa tồn tại, **HOẶC** `parse_verdict_from_md` trả `None`, **HOẶC** (`not parent_hit` **VÀ** `not diff_real_sid`) — nhờ đó các file verdict mồ côi không có `session_id` thực (như stale output trong `test_watchdog_ignores_stale_pre_existing_output_file`) vẫn ghi đè được khi chạy yêu cầu mới.
    - **Chặn `[PREFLIGHT-OVERWRITE-PARENT]` (`False`)** (trả `None` từ `prepare_invoke_context` trước khi áp `force` trong `execute_grok_invoke` — **không tự động đổi tên file**) khi và chỉ khi: `target_out` tồn tại **VÀ** parse được verdict hợp lệ **VÀ** (`parent_hit` **HOẶC** `diff_real_sid`). Mọi verdict có `session_id` thực không thể bị ghi đè bởi `request_id` khác (kể cả khi `resume` rỗng/`"new"`).
  - Trong [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L364-L397), tách/dùng chung công thức `final_out` (`:364-368`) và gọi `check_parent_verdict_overwrite(final_out, request_id=envelope.request_id, resume_session_id=envelope.resume_session_id)` cả trước khi khởi chạy workers (`orchestrate_peer_co_review` sau `:397`, trả `None` nếu bị chặn) lẫn ngay trước `atomic_write_text` tại `:369`.

### `F3` — Guard Cross-Provider Fork `non-Claude → claude-*` (`#2` + `COND-F3-COOLDOWN-ORDER`)
- Chạy `filter_cross_provider_claude_fork` trong `_select_dispatch_candidates` (`_peer_failover.py:281-314`) **TRƯỚC** `_apply_local_size_guard`, `_emit_cooldown_logs`, và `filter_candidates_for_dispatch`.
- Chỉ kích hoạt khi `not explicit_model`, `eff_resume` khác rỗng và khác `"new"`, **VÀ** `resolve_parent_session_model` trả về chuỗi `parent_model` khác rỗng không bắt đầu bằng `"claude-"` (case-insensitive).
- Khi thỏa điều kiện, loại bỏ các ứng viên `claude-*` (nếu còn ít nhất `1` ứng viên khác) và ghi `[PEER-CROSS-PROVIDER-FORK]`. Khi mọi ứng viên non-Claude còn lại đều đang cooldown, fail-open của `filter_candidates_for_dispatch` chỉ hoạt động trên tập non-Claude đó và **tuyệt đối không đưa `claude-*` quay lại**.
- Nếu `parent_model` là `None`/unresolved, `explicit_model=True`, hoặc `resume="new"`, giữ nguyên chuỗi ứng viên để bảo toàn sticky `claude-*` và Tier 2. Giữ nguyên 100% global refusal guard `RULE-4.20`.

### `F4` — Chuẩn Hóa `to_agent`/`from_agent` & Chi Tiết `ValidationError` (`#3` + `COND-F4-NORMALIZE-BEFORE-ERROR`)
- Trong [`_normalize_envelope_frontmatter`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L217-L251), chuẩn hóa case-insensitive cho `from_agent`/`to_agent` (tiền tố `grok` / `claude` / `gemini`, `qwen-local`, `local-coder`, `peer`, `auditor` $\to$ `"grok"`; `antigravity`, `agy` $\to$ `"antigravity"`) **trước** khi gọi `PeerPromptEnvelope.model_validate`.
- Tương tự, `explain_envelope_error(md_content, prompt_path)` phải chuẩn hóa qua `_normalize_envelope_frontmatter` trước rồi mới chạy `model_validate` trên dict đã chuẩn hóa để báo đúng tên trường/thông điệp `ValidationError` tại `[PREFLIGHT-ENVELOPE-ERROR]` (đồng thời giữ `parse_envelope_from_md` trả `None` như hợp đồng cũ).

### `F5` — Local Size Guard Tính Thêm `target_files` (`#4` + `COND-F5-SIZE-GUARD-SCOPE`, `COND-F5-TOKEN-HEURISTIC`)
- Thêm **predicate thứ 3 độc lập** dùng ngưỡng byte heuristic `CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES` (mặc định `160_000` bytes; `<= 0` để tắt), song song với `over_prompt` (`40_960` `CCBA_PEER_LOCAL_PROMPT_MAX_BYTES`) và `over_resume` (`18_000`) — **không** cộng vào `prompt_bytes`.
- Khi `workspace_root is None`, bỏ qua `stat` (không fallback sang `Path.cwd()`). Chỉ đọc `st_size` của file tồn tại có `resolve().relative_to(root_resolved)` (chặn `..` và symlink trỏ ra ngoài workspace).
- Khi vượt ngưỡng (với `explicit_model=False`), loại bỏ `is_local_model` nếu còn ít nhất `1` ứng viên non-local (theo pattern `or list(candidates)`) và ghi `[PEER-LOCAL-GUARD]`. Ghi nhận đây là ngưỡng byte heuristic có thể tinh chỉnh, không phải phép đo token tuyệt đối.

### `F6` — CLI `ccba-harness peer-cooldown` & Cờ Advisory `same_family` Trong `door-triage` (`#5` + `COND-F6-CLEAR-AND-SCHEMA`, `COND-F6-PARITY-TEST`)
- Đăng ký subcommand `peer-cooldown` trong [`cli/core.py`](../../../packages/ccba-harness/src/ccba_harness/cli/core.py#L62-L96), triển khai ở `cli/commands/peer_cooldown.py` và bổ sung `["peer-cooldown", "--help"]` vào `ALL_SUBCOMMAND_INVOCATIONS` tại [`test_cli_contract_parity.py`](../../../packages/ccba-harness/tests/test_cli_contract_parity.py#L26-L44).
- Mọi thao tác đọc/xóa trong `peer-cooldown` bắt buộc đi qua `resolve_cooldown_path()` và `resolve_refusal_strikes_path()` dưới khóa `{path.name}.lock` (`FileMutexLock`), tôn trọng `CCBA_PEER_COOLDOWN_FILE`, `CCBA_PEER_REFUSAL_FILE` và cô lập pytest (`None`): `--clear <MODEL>` xóa key `<MODEL>` (và key legacy `<MODEL>::*`) ở cả 2 file; `--clear-all` ghi `{}` nguyên tử.
- Trong [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L734-L741), đọc `primary_model = getattr(verdict.telemetry, "primary_model", None)` an toàn, tính `same_family = any(c.id == "COND-SAME-FAMILY-REVIEW" for c in verdict.conditions) or bool(primary_model and is_same_family_model(primary_model))` (thiếu telemetry $\to$ `False`), trả thêm `"primary_model"` và `"same_family"` vào `post_impl_review_evidence` mà không làm thay đổi `valid` (`enrich_door_triage_dict` tại [`cli/_envelope.py`](../../../packages/ccba-harness/src/ccba_harness/cli/_envelope.py#L128-L135) chỉ đọc `valid` và `reason`).

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (§20.3)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Hành động chốt |
| :--- | :---: | :---: | :---: | :--- |
| `COND-F1-LOC-HEADROOM` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Chuyển `_apply_local_size_guard` (`_peer_failover.py:550-578`) + `_emit_cooldown_logs` (`:581-608`) & thân F2/F3/F5/F6 sang `_peer_refusal_guard.py`, giữ `_peer_failover.py < 650` theo `test_peer_failover.py:1851-1868`; `door_policy.py:734-741` giữ `<= 800`. |
| `COND-F2-OVERWRITE-CONTRACT` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Hợp nhất 1 luật không mâu thuẫn trên resolved `target_out` + post-resolution `eff_resume`, dùng `getattr` cho `session_id`, chặn mọi `request_id` khác khi có `session_id != none` (kể cả `resume` rỗng/`"new"`), và gọi thêm trong `_peer_co_review.py:369,397`. |
| `COND-F3-COOLDOWN-ORDER` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Chạy `filter_cross_provider_claude_fork` trong `_select_dispatch_candidates` (`_peer_failover.py:281-314`) **trước** `filter_candidates_for_dispatch` (`:634-636`); chỉ lọc khi `parent_model` (`:419-434`) khác rỗng và không có prefix `claude-`; fail-open không đưa `claude-*` quay lại. |
| `COND-F4-NORMALIZE-BEFORE-ERROR` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Chuẩn hóa alias trong `_normalize_envelope_frontmatter` (`_peer_frontmatter.py:217-251`) trước `model_validate`; reporter lỗi validate trên dict đã chuẩn hóa; giữ `parse_envelope_from_md` (`:254-272`) trả `None`. |
| `COND-F5-SIZE-GUARD-SCOPE` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | Tách riêng predicate `CCBA_PEER_LOCAL_TARGET_FILES_MAX_BYTES` (`160_000`, `<= 0` tắt) khỏi `prompt_bytes` (`_peer_failover.py:550-578`); bỏ qua `stat` nếu `workspace_root is None`; kiểm `resolve().relative_to(root_resolved)`. |
| `COND-F6-CLEAR-AND-SCHEMA` | Pass 1 | `blocking: true` | **`[ADOPT_AS_IS]`** | `peer-cooldown` dùng `resolve_cooldown_path()` (`_peer_failover.py:79-88`) & `resolve_refusal_strikes_path()` (`_peer_refusal_guard.py`) dưới `{name}.lock`; `door_policy.py:734-741` dùng `getattr` đọc `primary_model` và tính `same_family` (`False` nếu thiếu telemetry). |
| `COND-F6-PARITY-TEST` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | Đăng ký `peer-cooldown` trong `cli/core.py:62-96` và thêm vào `ALL_SUBCOMMAND_INVOCATIONS` (`test_cli_contract_parity.py:26-44`); xác nhận `cli/_envelope.py:128-135` chỉ đọc `valid`/`reason`. |
| `COND-F5-TOKEN-HEURISTIC` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | Ghi rõ `160_000` bytes là ngân sách byte heuristic có thể cấu hình qua env thay cho phép đo token. |
| `COND-F1-IMPORT-CYCLE` | Pass 2 | `blocking: true` | **`[ADOPT_AS_IS]`** | Chuyển `is_local_model` + 2 hằng số + `_apply_local_size_guard`/`_emit_cooldown_logs` sang `_peer_refusal_guard.py`, re-export ở `_peer_failover.py`, và lazy-import nội hàm các hàm session/cooldown từ `._peer_failover` để tránh circular import (`_peer_failover.py:17-26`); nối `target_files=envelope.target_files, cwd=workspace_root` từ `prepare_invoke_context:353-364`. |
| `COND-F2-ALLOW-COMPLEMENT` | Pass 2 | `blocking: true` | **`[ADOPT_ADAPTED]`** | Chốt phần bù boolean tại `_peer_refusal_guard.py:516-524`: cho ghi khi file thiếu / verdict `None` / (`not parent_hit and not diff_real_sid`) với `diff_real_sid = has_real_existing_sid and verdict.request_id != request_id` (giữ tương thích file stale không có `session_id`); chặn mọi `request_id` khác khi `existing_sid` là ID thật (`!= none`); gọi helper trên `final_out` (`_peer_co_review.py:419-422`) trước workers và trước `atomic_write_text` (`:383-386`). |
| `COND-F1-SNIPPET-CONST` | Pass 3 | `blocking: false` | **`[ADOPT_AS_IS]`** | Import `DEFAULT_STDERR_SNIPPET_MAX_CHARS` từ `_peer_failover_signals.py:15` vào `_peer_refusal_guard.py` cho `_emit_cooldown_logs` (không có import cycle) và giữ re-export trên `_peer_failover.py` cho `test_peer_failover.py:846`. |
| `COND-F2-DECISION-TABLE` | Post-Impl | `blocking: false` | **`[ADOPT_AS_IS]`** | Đồng bộ lại hàng `COND-F2-ALLOW-COMPLEMENT` trong bảng này khớp với `has_real_existing_sid` & `diff_real_sid` ở mục 2 và `_peer_refusal_guard.py:516-524`. |
| `COND-F2-FINALIZE-RACE` | Post-Impl | `blocking: false` | **`[ADOPT_ADAPTED]`** | Đã xác nhận `_peer_co_review.py:381-389,418-422,441-449`: pre-worker guard trả `None`, còn `_finalize_co_review_report` trả `None` khiến `orchestrate_peer_co_review` trả `report` in-memory dù bỏ qua ghi file (và check+write chưa gộp chung `FileMutexLock`). Giữ nguyên `.py` đã hash trong đợt `APPROVE_WITH_CONDITIONS`, ghi nhận làm mục hardening nhỏ tiếp theo nếu chạy đa luồng đồng thời ghi chung một `output_file`. |
| `COND-F5-GUARD-LOG` | Post-Impl | `blocking: false` | **`[ADOPT_ADAPTED]`** | Đã xác nhận `_peer_refusal_guard.py:454-463`: predicate `over_targets` vẫn loại bỏ local model chính xác khi `over_base` cũng đúng, chỉ log `[PEER-LOCAL-GUARD]` riêng cho `target_files` mới kiểm `over_targets and not over_base`. Ghi nhận bổ sung dòng log kép vào backlog nhỏ để không làm lệch `reviewed_files_sha256`. |

---

## 4. Cổng Kiểm Định & Hợp Nhất Bắt Buộc (`ADR-0058` / `ADR-0067`)

1. **Plan Audit Gate (`PASSED`):** Đã hoàn tất 3 vòng Peer Plan Audit (`64a30bae` $\to$ `3068296b` $\to$ `eff09476`, `APPROVE_WITH_CONDITIONS`, `0` blocking, `Risk: 2`) tại `.md/peer_exchange/grok_peer_review_hardening_plan_signoff_p3.md`.
2. **Implementation Verification Gate (`PASSED`):**
   - `verify-patch --preset ci`: **7/7 PASS** (`ruff check`, `ruff format --check`, `mypy`, governance+dogfood pytest, `validate_skills --enforce-gpi`, `compile_catalog --check`, `sync_hub_adr_matrix --check`).
   - Targeted `pytest` (`test_peer*.py`, `test_door_policy.py`, `test_cli_contract_parity.py`): **294 passed**.
   - `wiki_health_linter.py --root .`: **100% PASS**.
   - Post-Impl `code_review` (`48161a24`, `.md/peer_exchange/grok_review_peer_review_hardening_post_impl.md`): **`APPROVE_WITH_CONDITIONS`**, `0` blocking, `Risk: 2`, `\$0.6294`.
   - `door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review`: `post_impl_review_evidence.valid == true` (`primary_model: "grok-4.7-build"`, `same_family: false`, `door_type: "ONE_WAY_DOOR"`, sẵn sàng xin Taste-Holder approval để push & mở PR).
