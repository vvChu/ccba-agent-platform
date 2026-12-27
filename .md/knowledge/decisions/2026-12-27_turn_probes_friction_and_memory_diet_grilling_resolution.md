# Quyết Định `/ccba-grilling` (`Q1`–`Q3`) — Tinh Chỉnh `_turn_probes.py` & Giải Nén In-Place `session_learnings.md`

> **Ngày chốt:** 2026-12-27  
> **Trạng thái:** `[COMPLETED — PR #1191 @ 1f31b664]`  
> **Cổng bàn giao:** `PAVED_ROAD` Fast-Path (`1` tệp nguồn `~5` LOC + `1` tệp test + `2` tệp KB; `<= 3` tệp, `<= 200` LOC, không đổi Public Seam hay Schema v2 `skill_invocations.jsonl`)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in jsonl --out json`): `NO_MATCH` — chỉ mở rộng `_TOOL_FRICTION_PATTERNS` trong `_turn_probes.py` hiện có và giải nén bộ nhớ tại chỗ, không tạo Seam mới.

---

## 1. Bối Cảnh Thực Đo (`[đo thực tế]` `2026-12-23 17:00 → 2026-12-27 17:18`)

1. **Áp lực bộ nhớ làm việc:** [session_learnings.md](../session_learnings.md) đã đạt **`10,210 / 10,240 B`** (`9.97 KB`, `66` dòng, `49` luật `RULE-X.Y`, chỉ còn **`30 B`** headroom) sau `7` đợt retrospective liên tiếp (`#1139`–`#1189`). Riêng `10` dòng nặng nhất chiếm `3,719 B`. [session_learnings_history.md](../archive/session_learnings_history.md) mới `159 KB` (`< 200 KB`, chưa cần `--rotate-history`).
2. **Nhiễu phân loại trong `probe_violations` (`17/215` turns = `7.9%`):**
   - `10` turns `TOOL_FRICTION` (`13` `file does not exist` + `8` `target content not found`).
   - `6` turns `UNEXPECTED_TOOL_ERROR`, trong đó `4` turns (`conv=333f2eb6`) là pre-tool security hook chặn hợp lệ (`tool call denied by pre-tool hook: ...`), `1` turn (`conv=59590d31`) là lỗi chồng edit (`no edits were applied ... edit 2's Target is inside edit 1's Target`), chỉ `1` turn (`conv=333f2eb6 t=1`) là lỗi runtime thật (`HTTP 429 RESOURCE_EXHAUSTED`).
   - `2` turns `ROUTING_CONTRACT_DRIFT` (`conv=c6033576`) là báo cáo audit README nhắc tên lệnh cũ.
   - `0` turns `SIDE_EFFECT_VIOLATION`.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q3`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Phạm vi & Cổng PR)** | Đóng gói **1 Micro-PR `PAVED_ROAD`** gồm: (1) tinh chỉnh `_turn_probes.py` + `test_turn_stream_and_probes.py`; (2) giải nén in-place `session_learnings.md` + snapshot vào `archive/session_learnings_history.md`. Giữ `docs/rules/execution_coordination_guardrails.md` (`23,620 / 24,576 B`) và `ROUTING_CONTRACT_DRIFT` ngoài phạm vi PR | Tránh đẩy PR sang `ONE_WAY_DOOR` (`HUB_CONSTITUTION`), giữ KISS |
| **Q2 (Phân loại `_turn_probes.py`)** | **Phương án A (giữ nguyên Schema v2):** Thêm 2 regex vào `_TOOL_FRICTION_PATTERNS` tại [\_turn\_probes.py](../../../packages/ccba-harness/src/ccba_harness/evals/_turn_probes.py#L73-L81): `r"^no edits were applied\b"` và `r"^tool call denied by pre-tool hook:"` | Chỉ sửa `1` tệp nguồn + `1` tệp test (`~15` LOC); không phá Schema v2 `skill_invocations.jsonl` hay [audit\_skill\_effectiveness.py](../../../scripts/governance/audit_skill_effectiveness.py#L213-L229); `has_error` chỉ phản ánh lỗi runtime thật (`HTTP 429`, `Traceback`) còn `has_tool_friction` vẫn lưu đủ dấu vết |
| **Q3 (Nén `session_learnings.md` & Handoff)** | Lưu chi tiết từ `10` dòng nặng nhất sang `1` mục snapshot mới trong [session\_learnings\_history.md](../archive/session_learnings_history.md), nén in-place `session_learnings.md` từ `10,210 B` xuống **`<= 8,200 B`** (không chạy `--compact`). Đi **Fast-Path `PAVED_ROAD`** (bỏ qua Pre-Impl Peer `audit_plan`), dừng chờ `proceed` | Khôi phục `>= 2,000 B` headroom, bảo toàn `49/49` mã `RULE-X.Y`, `14/14` `REQUIRED_INVARIANTS`, và `TRACEABILITY_MATRIX.md` in sync |

---

## 3. Kế Hoạch Triển Khai (Chờ `proceed`)

1. **Tạo worktree cô lập từ `origin/main`:** nhánh `refactor/turn-probes-friction-and-memory-diet` tại `.worktrees/pr-probes-diet`.
2. **Tinh chỉnh [\_turn\_probes.py](../../../packages/ccba-harness/src/ccba_harness/evals/_turn_probes.py#L73-L81) & test:**
   - Thêm `r"^no edits were applied\b"` và `r"^tool call denied by pre-tool hook:"` vào `_TOOL_FRICTION_PATTERNS`.
   - Bổ sung unit tests trong [test\_turn\_stream\_and\_probes.py](../../../packages/ccba-harness/tests/test_turn_stream_and_probes.py) khẳng định:
     - `no edits were applied ... Target is inside edit 1's Target` → `TOOL_FRICTION` (`has_error=False`, `has_tool_friction=True`).
     - `tool call denied by pre-tool hook: Direct CLI reading/copying of .env is blocked` → `TOOL_FRICTION` (`has_error=False`, `has_tool_friction=True`).
     - `HTTP 429 RESOURCE_EXHAUSTED` và `Traceback (most recent call last)` vẫn giữ nguyên `UNEXPECTED_TOOL_ERROR` (`has_error=True`).
3. **Giải nén in-place [session\_learnings.md](../session_learnings.md):**
   - Ghi snapshot chi tiết các mục được nén vào [session\_learnings\_history.md](../archive/session_learnings_history.md) qua `compact_session_learnings.py --append-entry --entry-target history`.
   - Nén tại chỗ `session_learnings.md` từ `10,210 B` xuống `<= 8,200 B`, bảo toàn `49/49` mã `RULE-X.Y`, `14/14` `REQUIRED_INVARIANTS`, và các token ADR (`ADR-0040`, v.v.).
4. **Kiểm chứng độc lập (*Outside Check*) & Khóa Cứng `ADR-0058`:**
   - Re-run `stream_user_turns` + `detect_behavioral_probes` trên `9` `transcript.jsonl` thật của 4 ngày qua (`333f2eb6`, `59590d31`, v.v.): xác minh `UNEXPECTED_TOOL_ERROR` giảm từ `6` → `1` (chỉ còn `HTTP 429` ở `333f2eb6 t=1`), `4` ca `.env` hook + `1` ca chồng edit chuyển sang `TOOL_FRICTION`.
   - Assert `find_dropped_rules(pre, post) == []`, `verify_invariants(post) == []`, `size_bytes <= 8200`, `compact_session_learnings.py --check` exit `0`.
   - `pytest packages/ccba-harness/tests/test_turn_stream_and_probes.py tests/governance/test_rule_invariants.py -v`.
   - `CCBA_AI_MOCK=1 python -m ccba_harness verify-patch --preset ci` (`8/8` PASS gồm `sync_hub_adr_matrix.py --check` & `--strict-quarantine`).
   - `sanitize_review_diff.py --base origin/main --head HEAD --check` & `door-triage` (`PAVED_ROAD`).

---

## 4. Kết Quả Nghiệm Thu (`[COMPLETED]`)

| PR | Nhánh / Merge SHA | Kết quả thực đo | GitHub Actions CI |
| :--- | :--- | :--- | :--- |
| **`PR #1191`** | `refactor/turn-probes-friction-and-memory-diet` → **`1f31b664`** | `_turn_probes.py` thêm `no edits were applied` & `tool call denied by pre-tool hook:` → `TOOL_FRICTION` (giữ Schema v2); outside check `9` `transcript.jsonl` thật: `UNEXPECTED_TOOL_ERROR` **`6 → 1`** (chỉ còn `HTTP 429` ở `333f2eb6 t=1`); `session_learnings.md` nén in-place **`10,210 B → 7,488 B`** (`-2,722 B`, `0` luật rơi, `14/14` invariants); `verify-patch --preset ci` **`8/8 PASS`**; `door-triage` nâng lên `ONE_WAY_DOOR` do `cumulative_streak: 3` (`tradeoff_card_valid: true`) | **`8/8 SUCCESS`** (`CodeRabbit: SKIPPED`) |
