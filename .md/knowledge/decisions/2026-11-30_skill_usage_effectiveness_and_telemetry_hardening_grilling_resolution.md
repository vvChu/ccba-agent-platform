# Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai: Khép Vòng Telemetry, Hiệu Chỉnh Bộ Đo Hiệu Quả Skill & Giảm Ma Sát Retrospective (`Q1`–`Q5`)

> **Ngày chốt:** `2026-11-30` · **Trạng thái:** `[COMPLETED — PR #952 (d76b464f), PR #953 (394c2b25), PR #955 (3c1ee05a), PR #956 (9d68c746) & Spoke PR #316-#317 MERGED]`
> **Thẩm định ngang hàng (Cross-Family Peer Audit):** `claude-opus-5-5-high [FALLBACK]` (`grok-4.7` đang quota cooldown) — 3 Pass: `539397c4-bab2-4eeb-bde2-d22f790fb2bb` (`REVISE_PLAN`, `7` blocking) $\to$ `1b21ef77-00a1-42a4-aaee-11399cf7542c` (`APPROVE_WITH_CONDITIONS`, `2` blocking) $\to$ `1d085283-37b3-4fcb-9cb3-afee88d4589d` (**`APPROVE_PLAN`**, `risk_score: 2`, **`blocking_conditions: 0`**, tiếp thu đủ `COND-01..16`, `COND-P2-01..06`, và 2 lưu ý TDD `COND-P3-01..02`).
> **Nguồn sơ cấp:** Đánh giá `613` transcripts (`247` hội thoại người dùng / `365` subagents / `1` phiên rỗng, `2026-10-07` $\to$ `2026-11-30`), `77` skills, `6` Spokes, và nền tảng Wave 0–2 tại [2026-11-26_self_telemetry_and_eval_overhaul_grilling_resolution.md](2026-11-26_self_telemetry_and_eval_overhaul_grilling_resolution.md).
> **Biên lai Reuse-First Gate (`ADR-0061`):** `compile_catalog.py --in transcript --out json --json` $\to$ `NO_MATCH` (`index_sha256: 29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49`); `compile_catalog.py --in markdown --out markdown --json` $\to$ `MATCH` (`ooxml_processor.v1`, không áp dụng cho thao tác upsert/append rule markdown trong [session_learnings.md](../session_learnings.md) $\to$ mở rộng trực tiếp [compact_session_learnings.py](../../../scripts/governance/compact_session_learnings.py)).

---

## 1. Bước 0 — Mục Tiêu Thực Chất & Cơ Chế Kiểm Chứng Độc Lập

- **Mục tiêu:** Khép kín hoàn toàn vòng đo lường – cải tiến cho `77` skills của CCBA Hub: nối dây ghi `.md/telemetry/skill_invocations.jsonl` định kỳ vào cron ban đêm, vá lỗ hổng báo giả `Online / Compliant` của `0-token` Spokes, hiệu chỉnh bộ đo phản ánh đúng cả implicit/subagent reads lẫn Terminal vs Router KPI, loại bỏ ma sát `edit_file` (`46/47` lỗi) trên `ccba-session-retrospective`, và lập lộ trình khóa Tier-1 eval cho Top-5 + dọn Spoke drift (`dgx-spark-toolkit`).
- **Kiểm chứng độc lập bên ngoài (*Outside Check*):**
  1. Replay `--sync-ledger` trên `613` transcripts thực tế: ghi idempotent vào `.md/telemetry/skill_invocations.jsonl` (`0` raw prompt, `0` raw path, tôn trọng `--quiet-minutes 360`), `ccba-code-review` đạt `0` dương tính giả `SIDE_EFFECT_VIOLATION`, `TOOL_FRICTION` tách khỏi `UNEXPECTED_TOOL_ERROR` (`Traceback` giữ nguyên là error thật), và phân tách đúng KPI Terminal vs Router.
  2. Chạy `cross_spoke_analytics.py scan` xác nhận `6` Spokes có summary `0-session/0-token` fallback sang HTML nếu có, ngược lại trả `NO_DATA` (`0` fake `Compliant`).
  3. Chạy thử `--upsert-rule` và `--append-entry --entry-target history|log` trên bản sao `tmp_path` của [session_learnings.md](../session_learnings.md), [session_learnings_history.md](../archive/session_learnings_history.md), và [log.md](../log.md) (exact `10,240` B, bảo toàn EOL, giữ `ccba-session-retrospective/SKILL.md <= 6,584` tokens).
  4. Chạy `verify-patch --preset ci` (`exit 0`) cùng toàn bộ test suites liên quan.

---

## 2. Nhật Ký Quyết Định Thiết Kế (Decision Log — 5/5 Frontiers Đã Chốt)

| Frontier | Chủ đề | Quyết định Đã Chốt (`Đồng ý`) |
| :---: | :--- | :--- |
| **Q1** | Phạm vi & phân lô (2 Waves) | Chốt kiến trúc cả `5` hạng mục, triển khai theo **2 Đợt**: **Đợt 1 (2 Atomic Micro-PRs trên Hub ngay sau `proceed`)** gồm **PR 1 (`#1` + `#2`)** và **PR 2 (`#3`)**; **Đợt 2 (PR nối tiếp)** gồm **PR 3 (`#4`)** và **PR 4 + Spoke PR (`#5`)**. |
| **Q2** | Đợt 1 / PR 1 (`#1` + `#2`) | Nối `--sync-ledger` vào `audit_skill_effectiveness.py` & chạy ở cuối Phase 2 của `run_nightly_tuner.sh` ghi về canonical Hub root `$PROJECT_ROOT`; vá `_fleet_scanner.py` không gán `Online/Compliant` cho summary `0-session/0-token` (fallback HTML rồi mới `NO_DATA`); dọn `70` file `velocity_state.json` `v1`; hiệu chỉnh `_turn_stream.py` + `audit_skill_effectiveness.py` (implicit & subagent reads, KPI Terminal vs Router, miễn trừ scratch report cho `ccba-code-review`, strip header & tách `TOOL_FRICTION`). |
| **Q3** | Đợt 1 / PR 2 (`#3`) | Mở rộng `compact_session_learnings.py` thêm `--upsert-rule` và `--append-entry --entry-target history\|log` (byte-exact `10,240` B, atomic, giữ EOL); tách cú pháp CLI sang `references/knowledge_mutation_cli.md` để `ccba-session-retrospective/SKILL.md` giữ nguyên trần `<= 6,584` tokens. |
| **Q4** | Đợt 2 / PR 3 (`#4`) | Áp cặp đôi `test_<skill>_contracts.py` (Zero-LLM) + Tier-1 `eval_<skill>.json` (`N=12` `TIER_B`, `4` holdout) cho Top-5 (`ccba-release-feature`, `ccba-session-retrospective`, `ccba-update-spoke`, mở rộng `eval_grilling.json` `5 -> 12`); giữ `3` skill `UNCONFIGURED` fail-closed trừ khi lọt Top-10 30d; bổ sung `ccba-book-compiler` & `ccba-legal-ingest` vào Level-3 `references/` của `ccba-ask`. |
| **Q5** | Đợt 2 / PR 4 + Spoke PR (`#5`) | Giữ `ccba-init-spoke` & `ccba-chrome-debug`; thu hẹp `bundle`/`scope` (`ccba-pptx` `_core -> _consulting`, `ccba-platform` & `ccba-promote-sandbox` `scope: hub`/soft-deprecate, rà `ccba-docs-manager` sau gỡ ref `coordinator.py`) giảm `~9,100` tokens trên Software Spokes không vỡ test; mở PR riêng trực tiếp trên `dgx-spark-toolkit` dọn `34` skill thừa và chạy `sync_spoke.py --apply`. |

---

## 3. Ma Trận Tiếp Thu Phản Biện Peer Audit (`COND-01..16`, `COND-P2-01..06`, `COND-P3-01..02`)

| ID | Vòng | Mức | Quyết định | Thiết kế đã khóa chính xác theo `file:line` |
| :--- | :---: | :---: | :---: | :--- |
| `COND-01` | P1 | Blocking | `[ADOPT_AS_IS]` | Re-export `collect_turns_from_dir`, `record_skill_invocations`, `collect_subagent_skill_reads` qua `miner.py:__all__` (giữ `0` symbol mới trong `ccba_harness.__all__`); `audit_skill_effectiveness.py` chỉ import từ `ccba_harness.evals.miner` (`check_dependency_contracts.py:5,409`). |
| `COND-02` + `COND-P2-01` | P1+P2 | Blocking | `[ADOPT_AS_IS]` | Đặt `min_quiet_minutes: float = 0.0` tại cấp hàm `collect_turns_from_dir()` (`_turn_stream.py:402`) để `load_invocation_events(transcript_dir=...)` và tests (`test_audit_skill_effectiveness.py:213-235`) đọc ngay file mới; chỉ áp `360.0` (qua `--quiet-minutes`) trong nhánh CLI `--sync-ledger` (`_run_sync_ledger()`), skip file có `mtime > now - quiet_s` và báo `active_skipped`. |
| `COND-03` | P1 | Blocking | `[ADOPT_AS_IS]` | Trong `_turn_stream.py:_record_error_step` (`L299-313`), strip header `Created At: ... Completed At: ... Encountered error in step execution:` trước khi cắt `[:240]`. Chỉ phân loại `TOOL_FRICTION` khi `step.status == "ERROR"` **VÀ** `_TRACEBACK_MARKER not in content` **VÀ** khớp pattern neo (`^file does not exist\b`, `target content not found`, `could not successfully apply any edits`, `cannot kill task .*\(status: done\)`, `invalid line range:`). Mọi `Traceback` giữ nguyên `UNEXPECTED_TOOL_ERROR`. |
| `COND-04` | P1 | Blocking | `[ADOPT_AS_IS]` | Trong `_fleet_scanner.py:399-431,501-524`, nhận diện summary `total_sessions == 0 and total_tokens == 0` là placeholder rỗng (không đặt `parse_failed = True`) để `scan_spoke_telemetry()` tiếp tục thử `swarm_telemetry_dashboard.html` (`L509-513`); chỉ khi HTML cũng vắng mặt mới trả `is_online=False, budget_status="NO_DATA"` (`L516-523`). |
| `COND-05` + `COND-P2-03` + `COND-P3-02` | P1+P2+P3 | Blocking | `[ADOPT_AS_IS]` | Đổi argparse `--max-size-kb` sang `default=None` (`compact_session_learnings.py:476-481`), chỉ phân giải `None` ở `main`/`_dispatch_mutation_modes()` (`10.0` cho upsert/append, `15.0` giữ nguyên cho `--check`/`--compact`/`--stats`, giữ nguyên signature `float` của `run_check`/`run_compact`). Upsert kiểm exact UTF-8 byte `<= int(round(max_size_kb * 1024))` (`10,240` B), fail-closed báo rõ byte dư. |
| `COND-06` + `COND-P2-02` + `COND-P2-04` + `COND-P3-01` | P1+P2+P3 | Blocking | `[ADOPT_AS_IS]` | Ngữ nghĩa upsert: **(a)** regex neo đuôi `rf"(?m)^-\s+\*\*{re.escape(rule_id)}(?![0-9.])\b"`; **(b)** thay cả sub-bullets thụt lề (`L163-170`); **(c)** `_is_rule_deprecated()` thêm marker `[OLD ` (khớp dòng 6 `*[OLD M23-38] RULE-1.2[ADR...*`) và **giữ nguyên** token `(?![.\-\/][\w\d])` bảo vệ `test_compact_session_learnings.py:246-266` (`COND-P3-01`); **(d)** dòng đầu `--text-file` phải bắt đầu `- **{rule_id}` (`(?![0-9.])`); **(e)** chèn rule mới sau bullet `- **RULE-{domain}.` cuối cùng của Miền đích (hoặc trước `---` / `## ` kế tiếp / EOF — khớp live `session_learnings.md` không có `---` và Miền 6 ở EOF dòng 62); **(f)** `open(..., encoding="utf-8", newline="")` + `tempfile` + `os.replace()`. |
| `COND-07` + `COND-P2-06` | P1+P2 | Blocking | `[ADOPT_AS_IS]` | Tham số hóa `TRANSCRIPT_DIR="${CCBA_TRANSCRIPT_DIR:-$HOME/.gemini/antigravity/brain}"` trong `run_nightly_tuner.sh`, log đủ `transcript_dir`, `files_scanned`, `active_skipped`, `new_events_written` + cảnh báo `[WARN]` ra stderr nếu thiếu thư mục hoặc `files_scanned == 0`. |
| `COND-08` | P1 | Non-block | `[ADOPT_AS_IS]` | Chạy `--sync-ledger` ở cuối Phase 2 trong `run_nightly_tuner.sh` (trước dòng `358`), tách khỏi `verify-patch --preset skill` (`set -euo pipefail`). |
| `COND-09` | P1 | Non-block | `[ADOPT_AS_IS]` | Tách `_run_sync_ledger()` return sớm trong `audit_skill_effectiveness.py`, giữ `main() <= 40` LOC. |
| `COND-10` | P1 | Non-block | `[ADOPT_AS_IS]` | Tách `_dispatch_mutation_modes()` giữ `compact_session_learnings.main() <= 40` LOC; đổi cờ thành `--entry-target` (`history`\|`log`). |
| `COND-11` | P1 | Non-block | `[ADOPT_AS_IS]` | Nâng ledger `schema_version: 2` (`implicit_skill_reads`, `tool_friction_count`, `has_tool_friction`, giữ `has_error` cho lỗi thật, đọc ngược `v1`). Tách `_turn_probes.py` nếu `_turn_stream.py` chạm `~750` LOC (`<= 800` LOC). |
| `COND-12` | P1 | Non-block | `[ADOPT_AS_IS]` | `is_scratch_target` chỉ nhận `.system_generated/scratch/` (bỏ `scratch/` trần); allowlist `{"standards_report.md", "spec_report.md", "edge_cases_scout.md"}` + test âm. |
| `COND-13` | P1 | Non-block | `[ADOPT_AS_IS]` | Lọc `implicit_skill_reads` theo tập skill `catalog.yaml`, hỗ trợ `{"read_file", "view_file", "view_file_outline"}`, post-pass trừ skill bị sửa trong cùng conv, tách helper `_record_planner_step <= 50` LOC. |
| `COND-14` | P1 | Non-block | `[ADOPT_ADAPTED]` | Tạo cấu hình khai báo `scripts/governance/skill_effectiveness_config.yaml` cho nhóm Terminal vs Router (vì `catalog.yaml` có `category: null` và `tier: kernel` trên 4/7 terminal skills). |
| `COND-15` + `COND-P2-05` | P1+P2 | Non-block | `[ADOPT_AS_IS]` | Tách cú pháp CLI chi tiết sang `.agents/skills/ccba-session-retrospective/references/knowledge_mutation_cli.md` (tuân thủ `RULE-4.2` cấm slash command và `RULE-2.4` độ sâu `../../../../`), giữ `SKILL.md <= 6,584` tokens. |
| `COND-16` | P1 | Non-block | `[ADOPT_AS_IS]` | `--append-entry --entry-target log` neo dòng `^## \[\d{4}-\d{2}-\d{2}\]`, từ chối thiếu heading `## `, chống trùng exact heading, test `tmp_path` đủ `history`/`log`/duplicate/CRLF. |

---

## 4. Kế Hoạch Triển Khai 2 Đợt (Wave 1 Sẵn Sàng Sau `proceed`)

### Đợt 1 — 2 Atomic Micro-PRs trên Hub (Triển khai ngay khi có `proceed`)

1. **PR 1 — Wave 1A (`#1` + `#2`: Nối dây Telemetry, Vá Ghost `NO_DATA` & Hiệu chỉnh Bộ đo):**
   - [`packages/ccba-harness/src/ccba_harness/evals/_turn_stream.py`](../../../packages/ccba-harness/src/ccba_harness/evals/_turn_stream.py) (tách `_turn_probes.py` nếu gần `750` LOC) & [`miner.py`](../../../packages/ccba-harness/src/ccba_harness/evals/miner.py): re-export qua `miner.__all__`; thêm `min_quiet_minutes=0.0` (CLI áp `360.0`), `implicit_skill_reads` lọc catalog + post-pass, `collect_subagent_skill_reads()`, miễn trừ `.system_generated/scratch/` allowlist cho `ccba-code-review`, strip timestamp header + tách `TOOL_FRICTION` khỏi `Traceback`/`UNEXPECTED_TOOL_ERROR`, nâng event `schema_version: 2`.
   - [`packages/ccba-harness/src/ccba_harness/_fleet_scanner.py`](../../../packages/ccba-harness/src/ccba_harness/_fleet_scanner.py): cho summary `0-session/0-token` fallback sang HTML trước khi trả `NO_DATA` (`is_online=False`).
   - [`scripts/governance/audit_skill_effectiveness.py`](../../../scripts/governance/audit_skill_effectiveness.py) & `scripts/governance/skill_effectiveness_config.yaml` *(mới)*: đọc archetype từ YAML, thêm `--sync-ledger` + `--quiet-minutes` + `_run_sync_ledger()` return sớm, tách KPI Terminal (`clean_exit_rate`, `same_skill_retry_rate`, `median_tool_calls`) vs Router.
   - [`scripts/cron/run_nightly_tuner.sh`](../../../scripts/cron/run_nightly_tuner.sh): gọi `--sync-ledger` ở cuối Phase 2 (trước `L358`), dùng `CCBA_TRANSCRIPT_DIR` và ghi vào `"$PROJECT_ROOT/.md/telemetry/skill_invocations.jsonl"`. Dọn cục bộ `70` tệp `velocity_state.json` `v1` gitignored.
   - Tests: mở rộng `test_turn_stream_and_probes.py`, `test_audit_skill_effectiveness.py`, `test_cross_spoke_analytics.py`.

2. **PR 2 — Wave 1B (`#3`: Giảm Ma sát `edit_file` trong `ccba-session-retrospective`):**
   - [`scripts/governance/compact_session_learnings.py`](../../../scripts/governance/compact_session_learnings.py): thêm `_dispatch_mutation_modes()`, `--max-size-kb` sentinel `None`, `--upsert-rule` (byte-exact `10,240` B, regex neo đuôi, sub-bullets, `[OLD `/deprecated guard, neo insertion cuối bullet Miền/trước `---`/`## `/EOF, `newline=""` atomic), `--append-entry --entry-target history|log`.
   - [`.agents/skills/ccba-session-retrospective/SKILL.md`](../../../.agents/skills/ccba-session-retrospective/SKILL.md) (`v1.7.4 -> v1.7.5`, `<= 6,584` tokens) & `references/knowledge_mutation_cli.md` *(mới, tuân thủ `RULE-4.2` & `RULE-2.4`)* + chạy `compile_catalog.py`, `compile_skills_docs.py --write`, `validate_skills.py --enforce-gpi`.
   - Tests: mở rộng [`tests/governance/test_compact_session_learnings.py`](../../../tests/governance/test_compact_session_learnings.py) (`upsert`, prefix `RULE-1.1` vs `1.10`, deprecated `[OLD M23-38]`, overflow `10,240` B, `history`, `log`, duplicate heading, CRLF).

### Đợt 2 — Lộ trình nối tiếp sau Đợt 1 (`PR 3` + `PR 4` + Spoke PR)
3. **PR 3 (`#4`):** Contract tests + Tier-1 `eval_*.json` (`N=12` `TIER_B`) cho Top-5; giữ `3` `UNCONFIGURED` fail-closed; thêm `ccba-book-compiler` & `ccba-legal-ingest` vào Level-3 router ref của `ccba-ask`.
4. **PR 4 + Spoke PR (`#5`):** Giữ `ccba-init-spoke` & `ccba-chrome-debug`, thu hẹp `bundle`/`scope` cho `4` skill ngủ đông còn lại để cắt `~9,100` tokens trên Software Spokes; mở PR riêng trực tiếp trên `dgx-spark-toolkit` dọn `34` skill thừa và đồng bộ lại qua `sync_spoke.py --apply`.
