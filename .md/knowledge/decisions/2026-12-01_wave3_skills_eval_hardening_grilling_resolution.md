# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) & Kế Hoạch Wave 3 — Skills & Eval Hardening (`PR-1`..`PR-3`)

> **Ngày chốt:** `2026-12-01`  
> **Baseline:** `main @ d73456c4` → **Merged:** `main @ 942ff769` ([`#961`](https://github.com/vvChu/ccba-agent-platform/pull/961) squash `f7ffc6a3`, [`#962`](https://github.com/vvChu/ccba-agent-platform/pull/962) merge `bb982342`, [`#963`](https://github.com/vvChu/ccba-agent-platform/pull/963) squash `942ff769`)  
> **Biên lai ADR-0061:** `compile_catalog.py --in eval_items --out eval_report --json` → `status: MATCH`, `seam_id: harness_eval.v1`, `import_path: ccba_harness:EvalRunner`, `index_sha256: 29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49`  
> **Trạng thái:** `COMPLETED — PR #961, #962, #963 MERGED (TRIHT 12/12 PASS, 8/8 CI PASS)`  
> **Báo cáo Peer Audit:** Pass 1 (`2abfdc64-47ef-4872-92d7-52cbdcecea27`, `.md/peer_exchange/grok_wave3_skills_eval_hardening_plan.md`) · Pass 2 (`f209f878-7f9e-46cd-918c-d8f6f7cbb98f`, `.md/peer_exchange/grok_wave3_skills_eval_hardening_plan_signoff.md`)

---

## 1. Bối Cảnh Thực Đo & Phạm Vi Wave 3 P0

Qua đánh giá toàn diện hệ thống `77` skills Hub–Spoke (`3,326` telemetry events / `238` conversations, `3,472` turns live, `27` datasets `eval_*.json`, kiểm toán đĩa `6/6` Registered Spokes):
- **3 lỗi sống P0 cần xử lý trước theo chuỗi Atomic Micro-PRs (`<= 200` LOC/PR):**
  1. **Eval Engine (`PR-1`):** [runner.py](../../../packages/ccba-harness/src/ccba_harness/evals/runner.py#L727-L731) ép `[AutoItemScorer()]` sang `_run_auto_tune_pipeline()` làm `GitRatchetOptimizer` ([tuner.py](../../../packages/ccba-harness/src/ccba_harness/evals/tuner.py#L123)) bỏ qua `get_default_domain_scorers(skill)`; đồng thời `AutoItemScorer.score()` ([runner.py](../../../packages/ccba-harness/src/ccba_harness/evals/runner.py#L302-L321)) return sớm vào `ExactMatchScorer` cho `14/27` dataset có `golden_answer: dict`, biến `metadata.assertions` (`22` items ở `eval_legal_intel.json` & `eval_pccc_audit.json`) thành dead code và để lọt `5/5` item `dict_only` trong `eval_platform_tooling.json` qua `LengthBoundsScorer(min_length=1)`.
  2. **Đường dẫn Spoke & `file_does_not_exist` (`PR-2`):** [ccba-new-feature/SKILL.md](../../../.agents/skills/ccba-new-feature/SKILL.md#L195) & [ccba-create-pr/SKILL.md](../../../.agents/skills/ccba-create-pr/SKILL.md#L198) trỏ cứng `.github/bugbot-rules.md` (gãy trên `6/6` Spokes); [ccba-implement/SKILL.md](../../../.agents/skills/ccba-implement/SKILL.md#L34-L78), [platform-loader/SKILL.md](../../../.agents/skills/platform-loader/SKILL.md#L45) và [ccba-grilling/SKILL.md](../../../.agents/skills/ccba-grilling/SKILL.md#L69) thiếu đường dẫn Spoke (`scripts/_guardrails/*`, `packages/seam-contracts.yaml`) hoặc guardrail `find`/`ls` trước `read_file`.
  3. **Fleet Telemetry & Economy API (`PR-3`):** [cross_spoke_analytics.py](../../../scripts/governance/cross_spoke_analytics.py#L21-L36) thiếu `HUB_ROOT` trong `sys.path` khiến [_fleet_scanner.py](../../../packages/ccba-harness/src/ccba_harness/_fleet_scanner.py#L548-L561) nuốt ngoại lệ trả `0` Spokes; [economy.py](../../../packages/ccba-harness/src/ccba_harness/economy.py#L298-L305) fallback `rglob("SKILL.md")` không lọc thư mục phụ khiến `scan_all_skills_economy(Path("."))` quét tràn `577` skills (`7.5x`).
- **Ngưỡng `ADR-0067 ONE_WAY_DOOR`:** `packages/ccba-harness/` ghi nhận `7` PRs trong `72h` (`#933, #937, #939, #941, #946, #952, #959` ≥ `K=3`), do đó `PR-1` và `PR-3` bắt buộc kèm `Tradeoff Card`, `walkthrough.md`, và Peer Plan Audit.

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q4`) & Peer Audit

### `Q1` — Hợp Đồng `run_eval_pipeline()` & `AutoItemScorer` (`PR-1`, `Đồng ý` + `C1` Option b)
- **Tách rạch ròi đường thường vs `auto_tune` tại [runner.py](../../../packages/ccba-harness/src/ccba_harness/evals/runner.py#L727-L731):**
  - Chuẩn hóa `explicit_scorers = scorers if scorers else None` (cả `None` và `[]` dùng bộ mặc định theo `C5`).
  - Khi `auto_tune=True`: truyền `explicit_scorers` vào `_run_auto_tune_pipeline()` → `GitRatchetOptimizer(..., scorers=explicit_scorers)` để [tuner.py](../../../packages/ccba-harness/src/ccba_harness/evals/tuner.py#L123) tự kích hoạt `get_default_domain_scorers(config.skill_name)`. Cập nhật [test_tuner.py](../../../packages/ccba-harness/tests/test_tuner.py#L741-L781) (`test_run_eval_cli_auto_tune_flag`) và [test_cli.py](../../../packages/ccba-harness/tests/test_cli.py#L107-L127) (`test_eval_cli_auto_tune_flag_recording` cô lập `--root tmp_path` + `--dry-run-git` theo `S1`).
  - Khi `auto_tune=False`: giữ `active_scorers = explicit_scorers or [AutoItemScorer()]`, bảo đảm `ccba-harness eval --skill <X>` ([evals.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/evals.py#L620-L631)) chạy trọn vẹn `AutoItemScorer` (Hard Gate `metadata.assertions` + `rubric`).
- **Cơ chế `AutoItemScorer.score()` ([runner.py](../../../packages/ccba-harness/src/ccba_harness/evals/runner.py#L302-L321)):**
  1. **Hard Deterministic Gate (`metadata.assertions`):** Chạy toàn bộ assertions trước và đếm `evaluated_count`. Nếu có assertion thất bại (`score == 0.0` hoặc `is_critical_fail`) → trả `res` ngay. Nếu `assertions` không rỗng nhưng `evaluated_count == 0` (chỉ toàn loại chưa hỗ trợ) → fail-closed `score = 0.0` (`"UNSUPPORTED_ASSERTIONS: no supported assertion types evaluated"`, `C3`).
  2. **Primary Scorer:** Chỉ dùng `ExactMatchScorer` khi `isinstance(item.golden_answer, str)`; nếu có `item.rubric`, lấy/cache `LLMRubricScorer` theo chuỗi `rubric` trong `self._rubric_cache` (`C6`); nếu `isinstance(item.golden_answer, dict)` mà không có `rubric` và `evaluated_count == 0` → fail-closed `score = 0.0` (`"UNSCORED_DICT_GOLDEN: dict golden_answer requires rubric or assertions"`, `C4`); nếu `evaluated_count > 0` và đã pass hết → trả `score = 1.0`; chỉ fallback `LengthBoundsScorer(min_length=1)` khi cả 3 nguồn trống.
  3. **Zero seam churn:** Không đổi `ccba_harness.__all__`.

### `Q2` — Vá Dual-Path Trong `SKILL.md` & Frozen Hunk `0`-Headroom (`PR-2`, `Đồng ý`)
- Giữ nguyên [coordinator.py](../../../scripts/spoke/sync/coordinator.py#L925-L927) để bảo toàn `are_dirs_identical(src, dest)` idempotency.
- Sửa trực tiếp bằng ghi chú Dual-Path gọn nhẹ trong `5` tệp `SKILL.md`:
  - [ccba-new-feature/SKILL.md](../../../.agents/skills/ccba-new-feature/SKILL.md#L195) (`5,810 / 5,846` tok): Dual-Path `.github/bugbot-rules.md` (Hub) | `.agents/rules/bugbot-rules.md` (Spoke); L214/217/218 bổ sung `scripts/_guardrails/*` trên Spoke và Hub-only cho `run_harness_evals.py`; tỉa nhẹ để giữ `<= 5,846`.
  - [ccba-create-pr/SKILL.md](../../../.agents/skills/ccba-create-pr/SKILL.md#L198) (`4,331 / 4,394` tok): cùng Dual-Path `.github/bugbot-rules.md` | `.agents/rules/bugbot-rules.md`.
  - [ccba-implement/SKILL.md](../../../.agents/skills/ccba-implement/SKILL.md#L34) (`2,805 / 4,000` tok): L34 Dual-Path `scripts/safe_pytest.py` | `scripts/_guardrails/safe_pytest.py`; L45 thêm liệt kê thư mục/glob trước khi đọc `TICK-*.md` / `prompt_*.md`; L46 ghi rõ `.agents/skills/platform-loader/catalog.yaml`; L78 ghi rõ `scripts/update_arch_stats.py` chỉ chạy ở Hub.
  - [platform-loader/SKILL.md](../../../.agents/skills/platform-loader/SKILL.md#L45) (`2,341 / 3,500` tok): L45 ghi rõ `packages/seam-contracts.yaml`.
  - [ccba-grilling/SKILL.md](../../../.agents/skills/ccba-grilling/SKILL.md#L69) (`4,199 / 4,199` tok, **`0` headroom**): Frozen Hunk thay L69 và L112 bổ sung xác nhận đường dẫn qua `find`/`ls` trước `read_file` song song, giảm `-34` LF tokens xuống `4,165` tokens.
- Trước khi sửa, đối soát literal assertions trong [test_skill_governance.py](../../../packages/ccba-harness/tests/test_skill_governance.py) và `verify-ccba-{grilling,implement,create-pr}`; sau khi sửa, tái neo `--merge` theo `RULE-2.21` (`C10`).

### `Q3` — Vá `cross_spoke_analytics` / `_fleet_scanner` & `scan_all_skills_economy()` (`PR-3`, `Đồng ý`)
- [cross_spoke_analytics.py](../../../scripts/governance/cross_spoke_analytics.py#L21-L36): chèn `str(HUB_ROOT)` vào `sys.path`.
- [_fleet_scanner.py](../../../packages/ccba-harness/src/ccba_harness/_fleet_scanner.py#L548-L561): giữ `except Exception` quanh `from scripts.spoke.decrypt_spoke_registry` (`C7`); ở nhánh fallback, neo Hub root từ `hub_root` / `resolve_workspace_and_hub_roots(root).hub_root` / `Path(__file__).resolve().parents[4]` (`C8`), nạp sạch bằng cách chèn tạm Hub root hoặc dọn `sync`/`sync.*` trong `sys.modules` ở khối `finally:` (`S3`). Log chỉ ghi `type(exc).__name__` (không PII/path): `debug` nếu thiếu file fallback (trên Spoke), `warning` nếu file có mà nạp lỗi (`C8`). Giữ [decrypt_spoke_registry.py](../../../scripts/spoke/decrypt_spoke_registry.py) nguyên vị trí.
- [economy.py](../../../packages/ccba-harness/src/ccba_harness/economy.py#L298-L305): nếu `(root / ".agents" / "skills").is_dir()`, tự neo về đó; trong `rglob("SKILL.md")` fallback, lọc segment loại trừ trên `p.relative_to(root).parts` (`C9`), kèm `tmp_path` unit tests cho cả 3 nhánh.

### `Q4` — Chính Sách Đa IDE [ADR-0034](../../../docs/adr/0034-cross-agent-parity-bridge.md) (Backlog P1, `Đồng ý`)
- Giữ `ADR-0034` là **Non-Destructive Root Pointer Parity**: chỉ tạo root `AGENTS.md` và `CLAUDE.md` (`@AGENTS.md`) khi chưa tồn tại, tuyệt đối không ghi đè file tùy biến và không mirror `.claude/skills/` hay `.cursor/`. Tách thành Micro-PR P1 riêng sau `PR-1..PR-3`.

---

## 3. Tóm Tắt Peer Plan Audit (`2` Vòng, `0` Blocking) & Bảng Triage `C1`–`C11`, `S1`–`S4`

| Vòng | Session / Model | Verdict / Risk / Blocking | Kết quả |
| :--- | :--- | :--- | :--- |
| **Pass 1 (`audit_plan`)** | `2abfdc64` (`claude-opus-5-5-high [FALLBACK]`) | `REVISE_PLAN` · Risk `3` · `2` Blocking | Nêu `C1`–`C11` (`C1`, `C2` blocking). |
| **Pass 2 (`signoff_diff`)** | `f209f878` (`claude-opus-5-5-high [FALLBACK]`) | **`APPROVE_PLAN`** · Risk `3` · **`0` Blocking** | Đóng `C1`–`C11` (`C2` rút lại sau đối chứng); ghi nhận `4` lưu ý không chặn `S1`–`S4` (`S1` bắt buộc trong `PR-1`). |

- **Triage đầy đủ:** `C1` `[ADOPT_ADAPTED]` (Option b), `C2` `[REBUT_WITH_EVIDENCE]` (`22` items có `metadata.assertions` tại [eval_legal_intel.json](../../../.agents/skills/ccba-eval-gate/test_cases/eval_legal_intel.json#L17) và [eval_pccc_audit.json](../../../.agents/skills/ccba-eval-gate/test_cases/eval_pccc_audit.json#L17)), `C3`–`C6` `[ADOPT_AS_IS]`, `C7` `[ADOPT_ADAPTED]` (+`S3`), `C8`–`C11` `[ADOPT_AS_IS]`, `S1`–`S4` `[ADOPT_AS_IS]`.

---

## 4. Tradeoff Cards (`PR-1` & `PR-3`) & Cổng Kiểm Định Thực Thi

### Tradeoff Card — `PR-1` (`ONE_WAY_DOOR`, `K=7 >= 3`)
- **Core Invariant:** `run_eval_pipeline(skill=...)` tách 2 đường (`C1` Option b): `auto_tune=True` truyền `explicit_scorers = scorers if scorers else None` cho `GitRatchetOptimizer` (`tuner.py:123` → `get_default_domain_scorers`); `auto_tune=False` mặc định `[AutoItemScorer()]`. `AutoItemScorer.score()` thực thi `metadata.assertions` làm Hard Gate (`evaluated_count > 0`, fail-closed `UNSUPPORTED_ASSERTIONS` nếu `0`), định tuyến `ExactMatchScorer` chỉ cho `str`, `LLMRubricScorer` (cache theo `rubric`) cho `item.rubric`, và fail-closed `UNSCORED_DICT_GOLDEN` cho `dict` thiếu cả `rubric` lẫn `assertions` (`S2`: khi chạy `verify-patch --preset eval --target <skill>` offline, `eval_platform_tooling.json` chuyển từ pass giả sang fail-closed có chủ đích; `eval_legal_intel.json` & `eval_ccba_ask.json` nhận `0.0` offline do không có gateway). Không đổi `ccba_harness.__all__`.
- **Invalidation Condition:** Nếu có dataset chuỗi cần chấm mềm, hoặc bổ sung assertion ngoài `regex|length|schema` (`runner.py:276-300`), hoặc hợp nhất `AutoItemScorer` vào `auto_tune`, cần cập nhật `_score_assertion` và `run_eval_pipeline`.
- **Git Hunk Reference:** `packages/ccba-harness/src/ccba_harness/evals/runner.py#L302-L321`, `#L619-L652`, `#L725-L736`.

### Tradeoff Card — `PR-3` (`ONE_WAY_DOOR`, `K=7 >= 3`)
- **Core Invariant:** `scan_all_skills_economy(root)` tự neo `root/.agents/skills` khi có và lọc thư mục phụ trên `p.relative_to(root).parts`; `_load_registered_spokes(root)` neo Hub root an toàn, không để rò `sync` vào `sys.modules`, và log `type(exc).__name__` (không PII/path). Không đổi `ccba_harness.__all__`.
- **Invalidation Condition:** Nếu tách `scripts/spoke/decrypt_spoke_registry.py` khỏi repo Hub thành package riêng, cần di trú logic giải mã vào module nội bộ của `ccba_harness`.
- **Git Hunk Reference:** `packages/ccba-harness/src/ccba_harness/economy.py#L298-L308`, `_fleet_scanner.py#L548-L561`, `scripts/governance/cross_spoke_analytics.py#L21-L36`.

### Outside Checks & Backlog Sau Wave 3 P0
1. **PR-1 (`eval_legal_intel.json`, `eval_ccba_ask.json`, `eval_platform_tooling.json`):** Hard Gate chặn output sai regex không qua `ExactMatchScorer`; `eval_ccba_ask` dùng `LLMRubricScorer` cached (`ai_client` mock + `CCBA_EVAL_CACHE_DB=":memory:"`); `eval_platform_tooling` fail-closed `UNSCORED_DICT_GOLDEN`; `test_tuner.py` + `test_cli.py:107-127` (`S1`) + test `scorers=None|[]` (`S4`) pass `100%`.
2. **PR-2:** `token_economy.py check-ratchet` (`ccba-grilling <= 4,165` tok), `validate_skills.py --enforce-gpi`, và tái neo `verify-ccba-{grilling,implement,create-pr}` (`--merge`).
3. **PR-3:** Test `tmp_path` 3 nhánh `scan_all_skills_economy` pass CI; biên lai thủ công trong `walkthrough.md` xác nhận `python3 scripts/governance/cross_spoke_analytics.py scan --json` (không `PYTHONPATH`) trả `total_spokes: 6` và `scan_all_skills_economy(Path("."))` trả `77` skills (`C11`).
4. **Backlog P1–P2 tách riêng sau `PR-1..PR-3`:** `SkillVersionStore` retention/dedup (`1,085` tệp), `ADR-0034` Non-Destructive Root Pointer Parity, `--prune-out-of-bundle` + cân bằng MI `<= 10` + `ADR-0066 COND-02` + gỡ alias `ccba-review-proposal`, `11` skills lệch `posture`/`seam_ids`, và rút gọn `eval_runner.py` thành Thin Adapter.
