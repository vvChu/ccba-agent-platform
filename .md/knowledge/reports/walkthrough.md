# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Chiến Dịch Round 5 Quét Sạch `9 🚩` Thị Giác (`104/105 = 99.0%`) & Rollout `117/117` Bundles (`PR #1214`, Spoke `PR #100` & `PR #98`)
## `fix(legal-intel)`: Mở Rộng `191` PEP 562 Lazy Seams (`_visual_fidelity_round5_v25.py`, `_visual_overrides_round5_v25.py`), Khắc Phục Toàn Bộ `9 🚩` Round 4 + `2` Tín Hiệu Tầng 1 & Khép Kín Spoke `PR #98` / `PR #100`

> **Pull Requests Đã Hợp Nhất (`2027-01-02`):**
> - Hub [#1214](https://github.com/vvChu/ccba-agent-platform/pull/1214) (`661ff0fc`, `--squash` từ `c8d8c8a5`, `11` files, `+1,468 / -21`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` kèm `Tradeoff Card` ADR-0067; nhánh `fix/okf-v25-visual-fidelity-round5` đã dọn local & remote).
> - Spoke `ccba-legal-knowledge` [#100](https://github.com/vvChu/ccba-legal-knowledge/pull/100) (`4d9d0faa`, `--squash` từ `7d22ea19`, `208` files, `+5,537 / -5,384`, Rollout toàn kho `117/117` bundles + 7 biên lai SHA-256 + Portal/Card renderer nâng cấp; nhánh `fix/okf-v25-visual-round5-rollout` đã dọn local & remote).
> - Spoke `ccba-legal-knowledge` [#98](https://github.com/vvChu/ccba-legal-knowledge/pull/98) (`db76d419`, `--squash`, đồng bộ doc OKF v2.5 trên `.md/workspace_context.yaml`, `AGENTS.md`, `CONTEXT.md`; worktree mồ côi `legal-spoke-okf-v25-sync` & toàn bộ nhánh đã merge 100% đã được dọn sạch).
>
> **Hồ Sơ Kiểm Toán:** Biên lai `ADR-0061` (`catalog_sha256: 35aaf0f5dbb82dffe1a7b0b9505be4e886a9e0ce6f800c688bbf0fc350f2057a`, `191` PEP 562 lazy seams tại [`__init__.py`](../../../packages/ccba-legal-intel/src/ccba_legal/__init__.py), LF SHA-256 `102443f5b0493fede5384e98d36bfe03835e07a0ec278cc1b48db2883f22cc31`, mọi module `.py` `<= 800` LOC & hàm `<= 50` dòng); `verify-ccba-legal-intel` ([`SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/SKILL.md)) neo `sync_commit: b3033805cfa18e7e5ff0bc6cfee3b1c2cb957e58`; Post-Impl `ccba-peer` review: Hub `e7faddbc-bdd4-45fc-a479-d5c103fcadd5` (`APPROVE`, Risk `1`, `0` blocking) & Spoke `2120e614-4e3a-4df0-980e-943e398a9183` (`FINAL_ACCEPT`, Risk `1`, `0` blocking); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`exit 0`); `audit_pr_comments.py` (`exit 0`).
>
> **Trạng thái kiểm chứng:** ✅ **Hub PR `#1214` (`661ff0fc`) & Spoke PR `#100` (`4d9d0faa`) MERGED, Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), TRIHT Cổng `0.1`–`0.3` (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Spoke CI `6/6 PASS`, `117/117` bundle vượt `15/15` cổng `validate_legal_spoke.py --no-cache` (`0 Errors | 0 Warnings`), `lint_visual_parity.py` (`1,269` files, `0` errors), `check_hub_import_depth.py` (`54` files, `0` violations), `check_spoke_cleanliness.py` (`15/15` scripts), `verify_legal_harness.py --mode smoke --skip-pdf-vault` (`195 passed`), đối soát thị giác 1:1 độc lập Round 5 (`@175 DPI`, hiệu chuẩn mù `Recall 100.0% / Specificity 80.0%`) đạt `104/105 = 99.0%` thẻ Đạt (`0` tín hiệu Tầng 1 trên `4,522` mục, toàn bộ `9/9` cờ Round 4 đã sạch, `1` cờ còn lại `tcvn_5575_2024::bang_f_1` đã đối chứng CSV/JSON khớp 100% PDF tr.122), Portal `index.html = 1.13 MB (< 16 MB)` & `10/10 <slug>.html` trong `9.62–18.36 MB (< 19.95 MB)`, runtime `ccba-peer` đã đồng bộ `661ff0fc`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Tái Thủy Hóa Lưới Bảng Vỡ, Biên Lai SHA-256 & Chuẩn Hóa GFM Inline** | [`_visual_fidelity_round5_v25.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_visual_fidelity_round5_v25.py) (`771/800`), [`_visual_overrides_round5_v25.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_visual_overrides_round5_v25.py) (`331/800`), [`_table_schema_v25.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_table_schema_v25.py) | Thêm 3 seam public (`rehydrate_broken_grid_tables_from_docx_v25`, `apply_verified_formula_and_table_overrides_v25`, `normalize_markdown_inline_tables_and_headings_v25`) xử lý fail-closed theo dual-SHA-256 PDF+DOCX, ưu tiên chân bảng `footnotes_source="docx_verified"`, loại tiêu đề cụt `Bảng N -`, phẳng hóa header GFM 2 tầng Em-dash và khôi phục chỉ số dưới đơn nghĩa từ DOCX. |
| **PEP 562 Lazy Seams (`191`), Harness & Unit Tests** | [`__init__.py`](../../../packages/ccba-legal-intel/src/ccba_legal/__init__.py), [`converters/__init__.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/__init__.py), [`verify-ccba-legal-intel/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/SKILL.md), [`test_visual_remediation_round5_v25.py`](../../../packages/ccba-legal-intel/tests/test_visual_remediation_round5_v25.py) | Mở rộng `188 -> 191` lazy seams PEP 562, đồng bộ `sync_commit` + LF SHA-256 + `6 passed` trên `run_verify_legal_intel.py`, `564 passed` toàn bộ `packages/ccba-legal-intel/tests/`, và `0` findings trên `sanitize_review_diff.py --check`. |
| **Spoke Rollout `117/117` Bundles, 7 Biên Lai SHA-256 & Kiểm Định Thị Giác `99.0%`** | Spoke `scripts/spoke_cli.py`, `.md/tools/{render_bundle_visual_diff,_visual_audit_templates,_visual_audit_1to1_cards,audit_visual_1to1}.py`, `.md/reports/okf_v25_auto_visual_audit_1to1_round5_20270101.md` | Nối top-level `from ccba_legal import (...)` (`0` deep imports), tạo 7 biên lai SHA-256 thực chứng (`14_vbhn_bgddt`, `thong_tu_36_2026_tt_bxd`, `qcvn_06_2022_bxd` giữ nguyên văn `2.5` Bảng E.4b p.82 theo ADR 0037/0059, `qcvn_12_2014_bxd`, `tcvn_2737_2023`, `tcvn_5575_2024`), nâng SVG căn thức liền mạch & lát cắt `@175 DPI` `1750px`, đưa tỷ lệ Đạt từ `91.4%` lên **`99.0%` (`104/105`)**. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Chuẩn Hóa Toàn Trình OKF v2.5 & Khắc Phục Thị Giác Hệ Thống (`PR #1212`, Spoke `PR #99`)
## `feat(legal-intel)`: Hợp Nhất Pipeline OKF v2.5 (`188` PEP 562 Lazy Seams), Khắc Phục Thị Giác Hệ Thống & Rollout `117/117` Bundles

> **Pull Requests Đã Hợp Nhất (`2027-01-01`):**
> - Hub [#1212](https://github.com/vvChu/ccba-agent-platform/pull/1212) (`8a1c2ee7`, `--squash` từ `e9d902e1`, `76` files, `+17,844 / -1,400`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` kèm `Tradeoff Card` ADR-0067).
> - Spoke `ccba-legal-knowledge` [#99](https://github.com/vvChu/ccba-legal-knowledge/pull/99) (`3929329f`, `--squash`, `4,015` files, `+254,923 / -197,326`, Rollout toàn kho `117/117` legal bundles + Động cơ Kiểm toán Thị giác 1:1 + Sub-Gates `5.8`/`8.5`/`13.9`).
>
> **Hồ Sơ Kiểm Toán:** Biên lai `ADR-0061` `68cc9aa7` (`188` PEP 562 lazy seams tại [`__init__.py`](../../../packages/ccba-legal-intel/src/ccba_legal/__init__.py), mọi module `.py` `<= 800` LOC); `verify-ccba-legal-intel` ([`SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/SKILL.md)) neo `sync_commit: ed2f4bf2591556d547839e9f4656769e48439ae0` (Base-Ancestor hợp lệ); Post-Impl `ccba-peer` review chuỗi Round 4 & Final Release: Hub Round 4 `2f60b1c7` (`APPROVE_WITH_CONDITIONS`, `0` blocking) $\to$ Hub Harness Signoff R2 `19581964` (`FINAL_ACCEPT`, Risk `1`, `0` blocking / `0` advisory) $\to$ Hub PR `#1212` Final `5cf3c8ed` (`FINAL_ACCEPT`, `0` blocking) & Spoke PR `#99` Round 4 `da187293` (`FINAL_ACCEPT`, `0` blocking); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **Hub PR `#1212` (`8a1c2ee7`) & Spoke PR `#99` (`3929329f`) MERGED, Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Spoke CI `6/6 PASS`, `117/117` bundle vượt `15/15` cổng CI `validate_legal_spoke.py` (`0 Errors | 0 Warnings`, `zero_row_tables: 64 -> 0`, `annex_bleed_overlaps: 92 -> 0`), đối soát thị giác 1:1 Round 4 đạt `96/105 = 91.4%` thẻ Đạt (`0` `page_mismatch`, `0` `dropped_text`, hiệu chuẩn mù 25 thẻ `Recall 100% / Specificity 100%`, còn `9` cờ số liệu/lưới bảng kỹ thuật chuyển sang Round 5), runtime `ccba-peer` đã đồng bộ `8a1c2ee7`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **OpenXML Symbol SSOT, Cell Media & SHA-256 Formula Overrides** | [`_openxml_sym_decoder.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_openxml_sym_decoder.py), [`_table_cell_media_router.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_table_cell_media_router.py), [`table_extractor.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/table_extractor.py), [`docx_sanitizer.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/docx_sanitizer.py) | Hợp nhất giải mã `Symbol`-font & `<w:sym>` chống giải mã kép (`COND-2`), nối biên lai `formulas_override.yaml` kiểm chứng SHA-256 vào cả bảng VBPL lẫn QCVN/TCVN và `fallback_asset_fn` bảo toàn 100% `<w:pict>` chưa giải được sang `figures/images/`. |
| **Lưới Bảng 2D, Headerless Guard & Chống Tràn Trang Phụ Lục** | [`_table_grid_topology_v25.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_table_grid_topology_v25.py), [`_table_headerless_guard_v25.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_table_headerless_guard_v25.py), [`_pdf_span_locator.py`](../../../packages/ccba-legal-intel/src/ccba_legal/_pdf_span_locator.py), [`_vbpl_appendix_renderer.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/_vbpl_appendix_renderer.py) | Bảo toàn hàng 0 của bảng dữ liệu không tiêu đề, tỉa cột mồ côi `col_N`, tách biểu mẫu nối tiếp dài `<= 380` ký tự, nhận diện mục lục cuối sách, kẹp đơn điệu trang PDF phụ lục (`annex_bleed_overlaps: 92 -> 0`, `zero_row_tables: 64 -> 0`) và thu hoạch `CHÚ DẪN` thẻ hình. |
| **PEP 562 Lazy Seams (`188`) & Harness `verify-ccba-legal-intel`** | [`__init__.py`](../../../packages/ccba-legal-intel/src/ccba_legal/__init__.py), [`verify-ccba-legal-intel/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/SKILL.md), [`run_verify_legal_intel.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/harness/run_verify_legal_intel.py), [`test_legal_intel_suite.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-legal-intel/harness/test_legal_intel_suite.py) | Đóng gói `188` lazy exports PEP 562 tại tầng public seam cho Spoke (`0` deep imports), đồng bộ `sync_commit` + `covered_sha256` LF và 6 test hành vi `FEAT-LEG-001..006`; liên thông Spoke PR `#99` triển khai `117/117` bundle và bộ Sub-Gate `5.8`/`8.5`/`13.9`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Khép Kín Observability `[PEER-LOCAL-GUARD]` Cho `prompt_bytes` & `resumed_session_context` (`PR #1210`)
## `fix(ccba-harness)`: Phát Thống Nhất Dòng `[PEER-LOCAL-GUARD]` Cho Cả 3 Nhánh Guard (`prompt`, `resumed session <sid[:8]>`, `target_files`)

> **Pull Request Đã Hợp Nhất (`2026-12-31`):**
> - [#1210](https://github.com/vvChu/ccba-agent-platform/pull/1210) (`3870fe4a`, `--squash` từ `be445b6a`, `3` files, `+99 / -20`, `PAVED_ROAD` Fast-Path ADR-0067 kèm `Tradeoff Card`; branch `fix/peer-local-guard-observability` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`, `ADR-0061` receipt `68cc9aa7` → nhánh Fast-Path `PAVED_ROAD` `<= 3` files / `<= 200` LOC không đổi Public Seam); `door-triage --enforce-tradeoff-card` (`door_type: PAVED_ROAD`, `cumulative_streak: 1`, `tradeoff_card_valid: true`, `post_impl_review_required: false`); `audit_pr_comments.py --pr 1210` exit `0`.
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1210` (`3870fe4a`) MERGED, `_peer_refusal_guard.py` giảm xuống `759/800` LOC (`fn <= 50L`), `verify-patch --preset ci` (`8/8 PASS`), `--preset code` (`3/3 PASS`), `--preset skill` (`4/4 PASS`), `sanitize_review_diff.py --check` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,055 passed, 6 skipped, 0 failed`), Live Outside Check `OC-1` trên `usage.json` thật của phiên `1a849896` (`VvC_Notes`) phát đúng `[PEER-LOCAL-GUARD] Skipping local models: resumed session 1a849896 context ~67360 > 64000 tokens.` khớp `_PROGRESS_TAG_RE`, TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), runtime `/home/vvc/.local/state/ccba-peer/runtime` đã đồng bộ `3870fe4a`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Observability `[PEER-LOCAL-GUARD]` Thống Nhất 3 Nhánh** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`759/800`), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py) | Refactor `_exceeds_local_safety_limits()` trả về `str \| None` theo thứ tự ưu tiên `prompt` → `resumed session <sid[:8]>` → `target_files`, giúp `_apply_local_size_guard(..., emit_log=True)` phát thống nhất dòng `[PEER-LOCAL-GUARD]` đi qua `_PROGRESS_TAG_RE` vào `live_progress.log` của `peer-mcp`, đồng thời giữ nguyên fail-open và im lặng khi `emit_log=False`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Hiệu Chuẩn Ngân Sách `384K` `target_files` Local, Parity `--dry-run` & Cô Lập `pytest` Runtime (`PR #1208`)
## `fix(ccba-harness)`: Nâng Trần `384 KB` `local-coder`, Loại Trừ Append-Only Wiki Khỏi `compute_target_files_bytes`, Miễn `target_files` Cho `signoff_diff`, Parity `--dry-run` & Cô Lập `PYTEST_CURRENT_TEST`

> **Pull Request Đã Hợp Nhất (`2026-12-31`):**
> - [#1208](https://github.com/vvChu/ccba-agent-platform/pull/1208) (`09252129`, `--squash` từ `52def608`, `11` files, `+325 / -59`, `ONE_WAY_DOOR` kèm `Tradeoff Card` ADR-0067 & `Escaped-From-PR: #1205`; branch `fix/peer-local-target-budget` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q2`, [biên bản quyết định](../decisions/2026-12-31_peer_local_target_budget_grilling_resolution.md), `ADR-0061` receipt `68cc9aa7` → `peer_dispatch.v1`); Pre-Impl Peer Plan Audit (`local-coder [FALLBACK] [LOCAL]`, session `e9ef3014-6b34-43fb-be67-370f6f836888`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` blocking / `4` advisory đối soát §20.3, `$0.00`); Post-Impl `code_review` độc lập 2 Pass (`local-coder [FALLBACK] [LOCAL]` `8431fdfb` `4,217` reasoning tokens `0B/3A` $\to$ `signoff_diff` `648cc562-10aa-43c4-8852-8129bb0294c2`, **`FINAL_ACCEPT`**, Risk `1`, **`0` blocking / `0` advisory**, `$0.00`, `same_family: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --pr 1208` exit `0` (`reviewRequests: []`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1208` (`09252129`) MERGED, AST `fn <= 50L` (`0` violations ở `_peer_refusal_guard.py` `761/800`, `_peer_failover.py` `634/650`, `_peer_runtime.py` `328/800` & `cli/commands/peer.py` `799/800`), `verify-patch --preset ci` (`8/8 PASS`), `--preset skill` (`4/4 PASS`), `--preset code` (`3/3 PASS`), `sanitize_review_diff.py --check` (`PASS`), `wiki_health_linter.py` & `validate_docs.py --changed` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,054 passed, 6 skipped, 0 failed`), Live Outside Check `OC-1` giữ `local-coder` trên cả `3/3` prompt thực tế từng bị loại nhầm (`guardrails_diet` `571 KB -> 95 KB`, `table_formula` `233 KB`, `spoke_subgates` `330 KB`), TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), runtime `/home/vvc/.local/state/ccba-peer/runtime` đã đồng bộ `09252129`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Ngân Sách `384K` `target_files`, Loại Trừ Append-Only Wiki & Miễn `signoff_diff`** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`761/800`), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`634/650`), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) | Nâng `DEFAULT_LOCAL_TARGET_FILES_MAX_BYTES` `160,000 → 384,000` tương thích context `128K` Qwen3.6-35B-A3B; thêm `is_excluded_target_budget_path()` chỉ loại `.md/knowledge/{log.md,index.md,reports/walkthrough.md,archive/*}` khỏi `compute_target_files_bytes` (bảo toàn 100% `24 KB` auto-diff trong `_peer_prompt_context.py`); miễn đếm full-file `target_files` khi `effective_profile == "signoff_diff"` và vẫn chặn an toàn payload khổng lồ `> 384 KB`. |
| **Q2 — Parity `--dry-run` Giữa CLI & Runtime + Cô Lập `pytest` Runtime Đa Nền Tảng** | [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`799/800`), [`_peer_runtime.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_runtime.py) (`328/800`), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py), [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py) | Nạp `extract_prompt_target_files` + `profile` vào `filter_chain_for_local_guards()` ở cả `peer-dispatch --dry-run` và `peer-co-review --dry-run` kèm dòng `[DRY-RUN] Target Files Bytes:`; bổ sung `_implicit_runtime_dir()` bỏ qua host runtime mặc định khi `PYTEST_CURRENT_TEST` bật trên cả Linux (`XDG_STATE_HOME`) lẫn Windows (`COND-WIN-PYTEST-ISOLATION`, `Escaped-From-PR: #1205`). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Cô Lập Runtime `ccba-peer` MCP Qua Detached Sparse Worktree (`PR #1205`)
## `feat(ccba-harness)`: Leaf `_peer_runtime.py` (`FileMutexLock` + POSIX `flock`), `--sync-runtime` & Tự Đồng Bộ Local Khi Rảnh Trong `peer_mcp.py`

> **Pull Request Đã Hợp Nhất (`2026-12-30`):**
> - [#1205](https://github.com/vvChu/ccba-agent-platform/pull/1205) (`c34103f0`, `--squash` từ `949e62df`, `8` files, `+727 / -21`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` kèm `Tradeoff Card` ADR-0067; branch `feat/peer-mcp-runtime-isolation` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`, [biên bản quyết định](../decisions/2026-12-30_peer_mcp_runtime_isolation_grilling_resolution.md), `ADR-0061` receipt `68cc9aa7` → `peer_dispatch.v1`); Pre-Impl Peer Plan Audit 2 Pass (`local-coder` `11c6a693` `1B/4A` $\to$ `signoff_diff` `e9422ce6`, **`FINAL_ACCEPT`**, Risk `2`, `0` blocking, `$0.00`); Post-Impl `code_review` độc lập (`local-coder [FALLBACK] [LOCAL]`, session `558d910c-0d80-4cd1-914a-4858fdeec133`, `13,629` reasoning tokens, `degraded_reasoning: false`, `$0.00`, **`APPROVE`**, Risk `2`, **`0` blocking / `0` advisory**, `same_family: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --pr 1205` exit `0` (`reviewRequests: []`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1205` (`c34103f0`) MERGED, AST `fn <= 50L` (`0` violations ở `_peer_runtime.py` `321/800` & `peer_mcp.py` `682/800`), `verify-patch --preset ci` (`8/8 PASS`), `--preset skill` (`4/4 PASS`), `--preset code` (`3/3 PASS`), `sanitize_review_diff.py --check` (`PASS`), `wiki_health_linter.py` & `validate_docs.py --changed` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,053 passed, 6 skipped, 0 failed`; `test_peer_mcp.py`: `21 passed in 0.85s`), Live Outside Check `OC-1` trên Hub dirty `71b4c576` (`46` tệp untouched; subprocess nạp đúng `64000 / --no-memory` từ detached sparse worktree `origin/main`), TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` (`PASS`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Detached Sparse Worktree & `PYTHONPATH` Ưu Tiên** | [`_peer_runtime.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_runtime.py) (`321/800`), [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py) (`682/800`) | Tách leaf thuần stdlib quản lý detached sparse worktree (`packages/ccba-harness`) bám `origin/main`, dùng chung `.venv` sẵn có (`0 MB` trùng dependencies), không khóa nhánh `main`; `_build_subprocess_env()` đặt `resolve_peer_runtime_src()` lên đầu `PYTHONPATH` thắng editable `.pth`; `resolve_hub_repo_root()` dùng `git rev-parse --git-common-dir` an toàn kể cả khi chạy từ trong detached worktree. |
| **Q2 — Khóa Liên Tiến Trình & Đồng Bộ 2 Lớp** | [`_peer_runtime.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_runtime.py), [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py), [`ccba-release-feature/SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md) | Bọc toàn bộ git mutation trong `FileMutexLock` ([`_mutex.py`](../../../packages/ccba-harness/src/ccba_harness/_mutex.py)) trên tệp anh em `<runtime_dir>.sync.lock`, kết hợp POSIX `fcntl.flock` `LOCK_SH`/`LOCK_EX\|LOCK_NB` trên `<runtime_dir>.active.lock` + `ExitStack` trong `_run_cli_subprocess()` (tự đồng bộ local 0-network khi rảnh, bỏ qua an toàn khi có worker/process khác bận); thêm CLI `--sync-runtime` (`--runtime-dir`, `--hub-root`, `--ref` fail-closed) và tích hợp vào Bước 3.1 `/ccba-release-feature`. |
| **Q3 — Chuẩn XDG Đa Máy, Fail-Open & Tests** | [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) | Mặc định `${XDG_STATE_HOME:-~/.local/state}/ccba-peer/runtime` (`CCBA_PEER_RUNTIME_DIR`, `RULE-1.13`), tự kích hoạt và fail-open về workspace khi chưa init, hỗ trợ bypass `CCBA_PEER_RUNTIME_MODE=workspace` / `CCBA_PEER_RUNTIME_SRC`; phủ unit, real-git sparse worktree integration (`COND-02`/`COND-03`/`COND-05`), và concurrency in-process + cross-process `flock` tests (`COND-01`). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Khôi Phục `local-coder` Cross-Model Signoff, Rubric Lock, Cảnh Báo Compaction & Multi-SID Co-Review (`PR #1203`)
## `fix(ccba-harness)`: Ước Lượng Ngữ Cảnh Cross-Model `64K`, `[SIGNOFF RUBRIC LOCK]` Phân Pha, `[WARN-SESSION-COMPACTED]`, `--no-memory` & Index Đa SID Co-Review

> **Pull Request Đã Hợp Nhất (`2026-12-30`):**
> - [#1203](https://github.com/vvChu/ccba-agent-platform/pull/1203) (`d9725342`, `--squash` từ `04fb1b01`, `17` files, `+529 / -78`, `ONE_WAY_DOOR` kèm `Tradeoff Card` ADR-0067; branch `fix/peer-cross-model-signoff-hardening` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`, [biên bản quyết định](../decisions/2026-12-30_peer_cross_model_signoff_hardening_grilling_resolution.md), `ADR-0061` receipt `68cc9aa7` → `peer_dispatch.v1`); Pre-Impl Peer Plan Audit (`copilot-gpt-4-1 [FALLBACK]`, session `a60c6728-dac4-4459-ba3c-5342fc398120`, **`APPROVE_PLAN`**, Risk `2`, `0` blocking / `4` advisory đối soát §20.3); Post-Impl `code_review` độc lập (`local-coder [FALLBACK] [LOCAL]`, session `d10d38ca-e949-4a9a-9286-932a4baa5803`, `2,750` reasoning tokens, `degraded_reasoning: false`, `$0.00`, **`APPROVE`**, Risk `1`, **`0` blocking / `0` advisory**, `same_family: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --pr 1203` exit `0` (`reviewRequests: []`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1203` (`d9725342`) MERGED, toàn bộ 8 split peer modules `< 650` LOC (`peer.py` `648/650`, `_peer_failover.py` `634/650`, `_peer_progress.py` `644/650`), `verify-patch --preset ci` (`8/8 PASS`), `--preset skill` (`4/4 PASS`), `--preset code` (`3/3 PASS`), `sanitize_review_diff.py --check` (`PASS`), `wiki_health_linter.py` & `validate_docs.py --changed` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,050 passed, 6 skipped, 0 failed`), `3/3` Live Outside Checks (`OC-1` trên `~/.grok/sessions` thật, `OC-2`, `OC-3` trên Hub Wave 23 `PASS`), TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` (`PASS`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Ngữ Cảnh Cross-Model & Trần `64K` Local** | [`_peer_session_discovery.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py) (`778/800`), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`634/650`), [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`734/800`), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py) | Thêm `_safe_usage_int`, `_resolve_turn_model_id`, `compute_usage_context_tokens(data, *, for_local_cross_model=False)`: chỉ trừ `session.reasoningTokens` khi lượt cuối chạy trên `grok*` (bảo vệ fallback `turn_plain_est` nếu giá trị lỗi), lượt cuối non-`grok*` chỉ trừ `min(outp, last_turn.reasoningTokens)` tránh double-subtraction trên chuỗi đa bước; nâng `DEFAULT_LOCAL_RESUME_MAX_TOKENS` `56,000 → 64,000` (OC-1 giữ `local-coder` cho `97c42d6c`/`091d6772`/`6684aacc` và vẫn loại an toàn `ff8b63e9`/`e9233573`). |
| **Q2 — `[SIGNOFF RUBRIC LOCK]` Phân Pha & `[WARN-SESSION-COMPACTED]`** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`550/800`), [`_peer_prompt_context.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py) (`749/800`), [`_peer_progress.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_progress.py) (`644/650`), [`test_peer_profiles_routing.py`](../../../packages/ccba-harness/tests/test_peer_profiles_routing.py), [`test_peer_prompt_context.py`](../../../packages/ccba-harness/tests/test_peer_prompt_context.py), [`test_peer_progress.py`](../../../packages/ccba-harness/tests/test_peer_progress.py) | Chèn khóa rubric 3 dòng phân pha `(Code Review)` vs `(Plan Audit)` vào user-turn `[SIGNOFF BUDGET]` (vượt bug `grok 1.0.122` bỏ qua `--system-prompt-override` ở Turn 1 cross-provider `--fork-session`), khóa cứng trần `<= 40,960 B` trên cả nhánh fallback local; gom đọc 1 lần qua `_load_chat_tail_records`, bổ sung `detect_session_compaction` (`synthetic_reason == "compaction_meta"`) và phát cảnh báo non-blocking `[WARN-SESSION-COMPACTED]` (OC-2 xác nhận trên `ec9be9ea`). |
| **Q3 — Multi-SID Co-Review & `--no-memory`** | [`_peer_session_discovery.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`648/650`), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py), [`test_peer_telemetry.py`](../../../packages/ccba-harness/tests/test_peer_telemetry.py), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) | Index toàn bộ `enumerate(sids)` trong `_collect_prior_verdict_sessions` với sắp xếp tất định `(round(delta_sec, 4), -round(mt, 4), v_name, sid_idx)` (giữ `code_review` đầu tiên cho auto-discovery, đồng thời index đủ cả `arch_audit` — OC-3 xác nhận `29b60a90` + `4cf20135`); thêm `"--no-memory"` vào `build_grok_cmd`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Phân Tầng SHA-256 Bulk-Dirty, Auto-Diff `arch_audit` Post-Impl & Chuẩn Hóa Họ Tag `peer-mcp` (`PR #1201`)
## `fix(ccba-harness)`: Leaf `_door_snapshot.py` Chống TOCTOU Kho Bulk-Dirty, Định Tuyến Động `arch_audit` Pha Post-Impl & Regex Họ Tag `peer-mcp`

> **Pull Request Đã Hợp Nhất (`2026-12-29`):**
> - [#1201](https://github.com/vvChu/ccba-agent-platform/pull/1201) (`1e2fee9a`, `--squash` từ `de303001`, `15` files, `+1,012 / -261`, `ONE_WAY_DOOR` kèm `Tradeoff Card` ADR-0067; branch `fix/peer-bulk-sha-and-arch-diff` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`, [biên bản quyết định](../decisions/2026-12-29_peer_bulk_sha_and_arch_diff_grilling_resolution.md), `ADR-0061` receipt `68cc9aa7` → `peer_dispatch.v1`); Pre-Impl Peer Plan Audit 2 Pass (`grok-4.7-build` `bb298944` `4B/3A` $\to$ `signoff_diff` `b41f0ea2`, **`FINAL_ACCEPT`**, Risk `2`, `0` blocking); Post-Impl `code_review` độc lập 2 Pass (`grok-4.7-build` `c2f4f0fd` `1B/1A` $\to$ `signoff_diff` `2a89b1c5-d874-4652-b28b-0a66d7d3ecd7` qua chốt chặn an toàn `grok-4.7-build [FALLBACK]`, **`FINAL_ACCEPT`**, Risk `1`, **`0` blocking / `0` advisory**, `same_family: false`, `local_only_review: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --pr 1201` exit `0` (`reviewRequests: []`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1201` (`1e2fee9a`) MERGED, toàn bộ 8 split peer modules `< 650` LOC (`_peer_watchdog.py` `639/650`, `_peer_failover_signals.py` `637/650`), `_door_evidence.py` giảm `793 → 637 / 800` LOC, `verify-patch --preset ci` (`8/8 PASS`), `--preset skill` (`4/4 PASS`), `--preset code` (`3/3 PASS`), `sanitize_review_diff.py --check` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,047 passed, 6 skipped, 0 failed`), `3/3` Live Outside Checks (`OC-1` trên `ccba-legal-knowledge` `2,073` tệp dirty thật, `OC-2`, `OC-3` PASS), TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `2777d007` → `origin/main` (`exit 0`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Phân Tầng SHA-256 Bulk-Dirty & Chống TOCTOU** | [`_door_snapshot.py`](../../../packages/ccba-harness/src/ccba_harness/_door_snapshot.py) (`340` LOC), [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py) (`637/800`), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py) (`533/800`), [`test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py) | Giữ nguyên 100% chế độ thường (`<= 64` tệp); trên kho bulk-dirty (`> 64`), ưu tiên chụp trọn `Tier 1..3` (khai báo + code + cấu hình gốc + test) trong trần `64` tệp, lấp phần dư `Tier 4` (`.md`, nhị phân, `.csv`/`.tsv`, dữ liệu corpus trong `legal_docs/`, `corpus/`, `datasets/`, `.md/reports/`), bỏ qua riêng tệp Tier 4 vượt `16 MiB`/lỗi đọc và đóng dấu `'::bulk_overflow::': '1'`; khóa cứng chống TOCTOU cả khi `post_sha is None`, `no_tools=True` trên corpus `.json`/`.csv` (`COND-NO-TOOLS-TIER4-PROD`), và phép hợp (`union`) khóa trên `co-review` hỗn hợp kèm test YAML round-trip. |
| **Q2 — Định Tuyến Động `arch_audit` Pha Post-Impl** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`639/650`), [`_peer_prompt_context.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py) (`738/800`), [`test_peer_profiles_routing.py`](../../../packages/ccba-harness/tests/test_peer_profiles_routing.py), [`test_peer_prompt_context.py`](../../../packages/ccba-harness/tests/test_peer_prompt_context.py), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py) | Giữ tĩnh `PROFILE_SPECS["arch_audit"]["system_prompt"] == AUDIT_BASE_SYSTEM_PROMPT` và `max_turns=8/9`; nâng cấp động sang `CODE_REVIEW_SYSTEM_PROMPT` (trả `base_sys` trên cả nhánh có tools lẫn `no_tools`, giữ `effective_profile == "arch_audit"`) và định tuyến `enrich_prompt_with_workspace_context` (đã xóa `del prompt_path`) sang `24 KB` `build_code_review_diff_context` cho Post-Impl `arch_audit` (bao gồm `peer_co_review`), đồng thời giữ `build_plan_anchor_context` cho Pre-Impl `arch_audit`. |
| **Q3 — Regex Họ Tag `peer-mcp` & Sanitize `[PREFLIGHT-COST-GUARD]`** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`637/650`), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) | Thay danh sách tag liệt kê bằng `_PROGRESS_TAG_RE = ^\[(?:PEER|PREFLIGHT|WARN)-[A-Z0-9-]+\]` (loại trừ `[PEER-SUMMARY]`), chuẩn hóa `[PREFLIGHT-COST-GUARD]` về chuỗi tĩnh `"[PREFLIGHT-COST-GUARD] heavy follow-up blocked"` ẩn hoàn toàn `prior_sid` khỏi `live_progress.log` & MCP notifications. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Xử Lý Triệt Để 4 Lỗi Vận Hành Peer Review Hậu PR `#1188`/`#1194`/`#1196` (`PR #1199`)
## `fix(ccba-harness)`: Khóa Kép 3 Lớp Auto-Resume & Sticky, Safety-Net `signoff_diff`, Full-Turn Chat-Tail Synthesis & Superseded Queue Pruning

> **Pull Request Đã Hợp Nhất (`2026-12-29`):**
> - [#1199](https://github.com/vvChu/ccba-agent-platform/pull/1199) (`b700f709`, `--squash` từ `764f5b02`, `19` files, `+1,422 / -412`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` + `HUB_CONSTITUTION` kèm `Tradeoff Card` ADR-0067; branch `fix/peer-post-upgrade-hardening` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`, [biên bản quyết định](../decisions/2026-12-29_peer_post_upgrade_hardening_grilling_resolution.md), `ADR-0061` receipt `68cc9aa7` → `peer_dispatch.v1`); Pre-Impl Peer Plan Audit 2 Pass (`grok-4.7-build` `9c6e6de5` `3B/2A` $\to$ `signoff_diff` `d5159ef1`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking); Post-Impl `code_review` độc lập 2 Pass (`grok-4.7-build` `4395dde9` `1B/1A` $\to$ `signoff_diff` `515a9c2b-83cb-4c63-a73e-19fe8a2c30f9`, **`FINAL_ACCEPT`**, Risk `1`, **`0` blocking / `0` advisory**, `same_family: false`, `local_only_review: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --pr 1199` exit `0` (`reviewRequests: []`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1199` (`b700f709`) MERGED, `peer.py` giữ `0` dòng đổi (`648/650` LOC), toàn bộ 8 split modules `< 650` LOC, `docs/rules/execution_coordination_guardrails.md` `23,875 / 24,576 B`, `verify-patch --preset ci` (`8/8 PASS`), `--preset skill` (`4/4 PASS`), `--preset code` (`3/3 PASS`), `sanitize_review_diff.py --check` (`PASS`), `pytest packages/ccba-harness/tests/` (`1,043 passed, 0 failed`), `4/4` Live Outside Checks trên dữ liệu sự cố thật (`PASS`), TRIHT Cổng 0.1–0.3 (`12/12` packages PASS `--all --stress`, `100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `2777d007` → `origin/main` (`exit 0`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Q1 — Khóa Kép 3 Lớp Auto-Resume & Sticky** | [`_peer_session_discovery.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_session_discovery.py), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`793 → 508` LOC), [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`641/650`) | Neo ngữ pháp hậu tố vòng `2..9` ở cuối stem + phủ quyết Vòng 1 tường minh (`-001`, `_v1`, `_r1`, `_p1`, không bắt nhầm `okf-v25`); cách ly pha đối xứng `Plan ↔ Code`; cấm sticky `is_non_reasoning_model` (`copilot-*`) & `is_local_model`, giữ nguyên Claude-parent & Tier-3 Gemini sticky, chặn `grok*` sticky trên `signoff_diff` chỉ khi `local`/`copilot` đứng trước. |
| **Q2 — `signoff_diff` Safety-Net, High-Risk Gate & YAML Synthesis** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`634/650`), [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`646/650`), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) | Bổ sung `grok-4.7` ở vị trí dự phòng cuối của `signoff_diff`; bật `High-Risk Parent Reasoning Gate` (tổng hợp mọi verdict khớp `sid` ưu tiên top-level `telemetry.session_id`, loại `copilot-*` khi cha `REJECT*` / `risk >= 5` / `blocking >= 5`, tách nhãn `[DRY-RUN] High-Risk Guard Dropped:`); thay kiểm tra `"verdict:"` bằng `has_missing_verdict_chat_tail` ghép toàn bộ assistant text sau `"user"` cuối và dùng `parse_verdict_from_md` cứu ca `54c1e7c9` qua `turn2_synthesis`. |
| **Q3 — Vệ Sinh Quan Sát, Queue Pruning & Regression/PBT Tests** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py), [`_peer_sync.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_sync.py) (`409/650`), [`test_peer_post_upgrade_hardening.py`](../../../packages/ccba-harness/tests/test_peer_post_upgrade_hardening.py), [`test_peer_failover_properties.py`](../../../packages/ccba-harness/tests/test_peer_failover_properties.py), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py) | Dùng `threading.local()` bọc `try/finally` tắt cảnh báo giả đường dẫn cho worker tạm `peer_co_review`; tỉa *Superseded Prompt* đồng pha theo khóa `task_id` / `(conversation_id + norm_stem)` (tỉa sạch `prompt_grok_review_okf_v25_hub_wave1_v3.md`); đồng bộ [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md) và [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Nâng Cấp `/ccba-ask` v1.5.0 & Rào Chắn Liên Kết Toàn Hub (`PR #1168`, `PR #1169`)
## `feat(skills,governance)`: Phản Ánh `ADR-0061`/`0066`/`0067` Trên `/ccba-ask` (`3,606` LF Tokens) & Chặn Liên Kết Cross-Bundle / `universal -> hub` Toàn Hub (`72` Skills)

> **Pull Requests Đã Hợp Nhất (`2026-12-25`):**
> - [#1168](https://github.com/vvChu/ccba-agent-platform/pull/1168) (`fff8dd4d`, `--squash` từ `0ac5ca29`, `11` files, `+212 / -79`, `ONE_WAY_DOOR` `HUB_CONSTITUTION` kèm `Tradeoff Card` ADR-0067; branch `feat/ccba-ask-v150` & worktree đã xóa local & remote).
> - [#1169](https://github.com/vvChu/ccba-agent-platform/pull/1169) (`2ae1967f`, `--squash` từ `285d7b98`, `8` files, `+79 / -11`, `PAVED_ROAD`; branch `feat/hub-core-link-guard` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-research` phản biện kép ([báo cáo nghiên cứu](../research_and_studies/research-ccba-ask-fitness-and-adaptability.md)) + `/ccba-grilling` (`Q1`–`Q5`, [biên bản quyết định](../decisions/2026-12-25_ccba_ask_v150_and_hub_link_guard_grilling_resolution.md), `ADR-0061` receipt `4f877081`); Pre-Impl Peer Plan Audit (`local-coder [FALLBACK] [LOCAL]`, session `80530214-952b-4cd5-868a-808da1cd01af`, `APPROVE_WITH_CONDITIONS`, Risk `2`, `0` blocking, `4/4` advisory `C1`–`C4` đối soát §20.3); Post-Impl `code_review` độc lập (`copilot-gpt-4-1 [FALLBACK]`, session `89dec505-a9f3-42ed-befa-f4cb881dc742`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `18/18` `reviewed_files_sha256` khớp 100%, `door-triage --require-post-impl-review` `valid: true`); `audit_pr_comments.py --pr 1168` & `--pr 1169` đều exit `0`.
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1168` (`fff8dd4d`) & PR `#1169` (`2ae1967f`) MERGED, `ccba-ask/SKILL.md` `3,606 / 4,013` LF tokens (`-127` tokens vs `v1.4.0`, headroom `407`), `verify-patch --preset skill` (`4/4 PASS`, `130` tests), TRIHT Cổng 0.1–0.3 (`12/12` targets PASS `--all --stress`, `100% Hermetic` trên cả 2 PR), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`) trên cả 2 PR, Base-Ancestor `583299c4` (`verify-ccba-implement`) & `778c25d5` (`verify-ccba-knowledge-loop`) → `origin/main` (`exit 0`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **PR #1168 — `/ccba-ask` v1.5.0 & Anti-Drift Contracts** | [`ccba-ask/SKILL.md`](../../../.agents/skills/ccba-ask/SKILL.md), [`builtin_vs_ccba.md`](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md), [`phase_boundaries.md`](../../../.agents/skills/ccba-ask/references/phase_boundaries.md), [`brainstorm_templates.md`](../../../.agents/skills/ccba-ask/references/brainstorm_templates.md), [`clarification_patterns.md`](../../../.agents/skills/ccba-ask/references/clarification_patterns.md), [`brainstorm_topics.yaml`](../../../.agents/skills/ccba-ask/resources/brainstorm_topics.yaml), [`eval_ccba_ask.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_ccba_ask.json), [`test_ccba_ask_contracts.py`](../../../tests/governance/test_ccba_ask_contracts.py), [`test_eval_guards_and_quarantine_v2.py`](../../../packages/ccba-harness/tests/test_eval_guards_and_quarantine_v2.py) | Chuyển 19 relative link ngoài `_core`/`scope: hub` sang inline code + nhãn `[Hub]`/`[_software]`/`[_consulting]` + luật `$CCBA_HUB_PATH`; bổ sung `ADR-0061` (`find-seam`), `ADR-0067` (`door-triage --require-post-impl-review`, Post-Impl `ccba-peer`, `Plan != Post-Impl`, Trade-Off Card), `/ccba-knowledge-loop`, `/ccba-platform` `[Hub]`; chuẩn hóa L3 Capability-First (`Smart Zone < 120k`, `delegation_matrix.md`, host-agnostic, gỡ hardcode `v8.3`/`OKF v2.4`/`15-Gate CI`/`<= 120 ngày`); thêm 3 ca Tier-1 eval (`15` ca) và khóa CI `brainstorm_topics.yaml` + ADR anchors + link boundary. |
| **PR #1169 — Rào Chắn Liên Kết Toàn Hub (`72` Skills)** | [`test_taxonomy_integrity.py`](../../../tests/governance/test_taxonomy_integrity.py), [`test_skill_scaffolding_and_gpi.py`](../../../tests/governance/test_skill_scaffolding_and_gpi.py), [`ccba-knowledge-loop/SKILL.md`](../../../.agents/skills/ccba-knowledge-loop/SKILL.md), [`implement-spec.md`](../../../.agents/skills/ccba-implement/references/implement-spec.md), [`ccba-skill-repair/SKILL.md`](../../../.agents/skills/ccba-skill-repair/SKILL.md), [`upstream_sync_guide.md`](../../../.agents/skills/ccba-update-spoke/references/upstream_sync_guide.md), [`verify-ccba-implement/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-implement/SKILL.md), [`verify-ccba-knowledge-loop/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-knowledge-loop/SKILL.md) | Bổ sung `_iter_cross_skill_relative_links()` và `test_hub_wide_no_universal_to_hub_or_core_to_noncore_relative_links()` quét toàn Hub (`72` skills, mọi subpath `SKILL.md`/`references/`/`resources/`, lọc fenced/inline code & chuẩn hóa `#anchor`/`?query`); dọn dứt điểm 8 dòng (9 link) tại 4 skill `_core` còn lại; đồng bộ LF `covered_sha256` giữ nguyên `sync_commit` Base-Ancestor. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Gia Cố Vận Hành Peer Review Hậu PR `#1149` (`PR #1163`)
## `feat(ccba-harness)`: Fail-Fast `ACCOUNT_FORBIDDEN` (`15s` / `4h` Cooldown), Wall-Clock Failover Telemetry, Reasoning-First Fallback & YAML `#` / Backtick Guard

> **Pull Request Đã Hợp Nhất (`2026-12-25`):**
> - [#1163](https://github.com/vvChu/ccba-agent-platform/pull/1163) (`333753a5`, `--squash` từ `04550b57`, `24` files, `+660 / -83`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` kèm `Tradeoff Card` ADR-0067; branch `feat/peer-post-upgrade-hardening` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q5`, [biên bản quyết định](../decisions/2026-12-25_peer_review_post_upgrade_hardening_grilling_resolution.md), `ADR-0061` receipt `4f877081`); Pre-Impl Peer Plan Audit (`copilot-gpt-4-1 [FALLBACK]`, `aa58a85d` `3B/3A` $\to$ `9277f3bc`, **`APPROVE_PLAN`**, Risk `1`, `0` blocking); Post-Impl `code_review` độc lập (`local-coder` Cross-Family Reasoning, `4,855` reasoning tokens, `60.1%` KV-cache, `\$0.00`, session `f784586f-7c44-443f-b1c3-9e54857d82cd`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` blocking, `3` advisory `3/3` `[REBUT_WITH_EVIDENCE]` theo `§20.3`, `same_family: false`, `non_reasoning_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --repo vvChu/ccba-agent-platform --pr 1163` exit `0`.
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1163` MERGED (`333753a5`), `pytest` (`320 passed` peer/door/audit + `99 passed in 1.23s` sau bản vá YAML backtick), `run_verify_harness.py` (`8 passed in 0.36s` trên `origin/main`), `verify-patch --preset ci` (`8/8 PASS in 22.7s`), `wiki_health_linter.py` (`100% PASS`), `validate_docs.py --changed` (`PASS`), `sanitize_review_diff.py --check` (`PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS `--all --stress`: `ccba-harness` `18.16s`, `scripts` `10.14s`, `root-tests` `752 passed, 1 skipped, 10 deselected in 24.33s`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `2777d007` → `origin/main` (`exit 0`), `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **P0 — `ACCOUNT_FORBIDDEN` Fail-Fast & `_COOLDOWN_REASON_RE`** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`647/650`), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`622/650`) | Thêm `_ACCOUNT_FORBIDDEN_RE` hẹp (`Account Forbidden`, `TOS_VIOLATION`, `Terms of Service violation`, `account appears to be disabled`, `removed from the scheduling pool`; bảo toàn `SANDBOX_PROXY_BLOCKED` cho `403 Forbidden` trần), ngắt sớm `15s` thay vì treo `300s`, phân loại `"ACCOUNT_FORBIDDEN"` + cooldown `14400s` (4h), và vá `_COOLDOWN_REASON_RE` (`.*\)$`) chống lọt đuôi lỗi chứa `)`. |
| **P1a — Wall-Clock Failover Telemetry** | [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py), [`_peer_frontmatter.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`789/800`), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`648/650`), [`audit_peer_effectiveness.py`](../../../scripts/governance/audit_peer_effectiveness.py) | Thêm `PeerVerdictTelemetry.failover_overhead_seconds: float = 0.0` (ẩn khi `0.0` trong `render_verdict_header()`, cộng dồn qua `run_candidates_with_failover()` & `merge_overwritten_telemetry()`); bổ sung `median_chain_wall_s` + dòng **`Median Chain Wall (incl. Failover) (s)`** song song với `median_chain_s`. |
| **P1b — Reasoning-First Fallback & `door-triage` Advisory** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py), [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py), [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) (`800/800`), [`architecture.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py), [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md) | Đẩy `copilot-gpt-4-1` xuống cuối chuỗi trên `audit_plan` & `code_review` (giữ nguyên `signoff_diff`/`audit_direct`); thêm `is_non_reasoning_review()`, xuất `non_reasoning_review: bool` và phát `[WARN-NON-REASONING-REVIEW]` qua `_warn_door_triage_evidence_flags()`; làm mới LF `covered_sha256` cho `architecture.py` & `door_policy.py` (giữ `sync_commit` tổ tiên `2777d007`). |
| **P2 — YAML `#` & Leading `` ` ``/`@` Guard + Outside Checks** | [`_peer_yaml.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_yaml.py) (`154/800`), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`test_peer_telemetry.py`](../../../packages/ccba-harness/tests/test_peer_telemetry.py), [`test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py), [`test_audit_peer_effectiveness.py`](../../../scripts/tests/test_audit_peer_effectiveness.py) | Tiền xử lý `_quote_prose_hash_lines()` trước `yaml.safe_load()` cho 3 khóa văn xuôi (`summary`/`description`/`subject`) chứa `[ \t]+#\S` (bỏ qua block scalar `|`/`>`, multiline, chuỗi bọc ngoặc, comment `#`), đồng thời vá nhánh khôi phục dòng bắt đầu bằng `` ` ``/`@` từ sự cố thực chiến `fb8256f4`; bổ sung đầy đủ Outside Checks replay `031ea554`, `6e61cdfb`, `fb8256f4`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Khử False Positive `env-secret` Cho Định Danh Tokenizer & Biểu Thức Code (`PR #1161`, `Fixes #1152`)
## `fix(ccba-maskara)`: Siết Ranh Giới `TOKEN(?!I[ZS])`, Miễn Trừ Lời Gọi Không Nháy & Bổ Sung CI Guard Quét Kỹ Năng Hub (`<= 200 LOC`)

> **Pull Request Đã Hợp Nhất (`2026-12-25`):**
> - [#1161](https://github.com/vvChu/ccba-agent-platform/pull/1161) (`267da724`, `--squash` từ `f7588fee`, `5` files, `+85 / -8` = `93` LOC diff, `ONE_WAY_DOOR` `AUTHZ_SECURITY` kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1152`; branch `fix/issue-1152-maskara-tokenized-fp` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081` (tái sử dụng nguyên bản `maskara_scanner.v1`, không mở rộng Public API Seam); Post-Impl `code_review` độc lập qua MCP `ccba-peer` (model chéo họ `copilot-gpt-4-1`, session `6e61cdfb-38e3-4615-9660-4d5852d075e7`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `2` advisory đối soát `§20.3`, `same_family: false`, `local_only_review: false`); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`); `audit_pr_comments.py --repo vvChu/ccba-agent-platform --pr 1161` exit `0` (`0` bình luận chặn/chưa xử lý).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1161` MERGED (`267da724`), `Issue #1152` `CLOSED`, `python -m ccba_maskara.cli scan --files .agents/skills/ccba-ai-gateway-sdk/references/hybrid_rag_search.md` (`exit 0`, `1 file(s) checked. 100% clean.`), `pytest packages/ccba-maskara/tests` (`39 passed in 0.19s`, gồm PBT `3B-MSK-3`), `pytest tests/governance/test_skills_docs_integrity.py` (`22 passed in 1.45s`), `run_verify_maskara.py` (`6 passed in 0.09s`), `verify-patch --preset ci` (`8/8 PASS`), `validate_skills.py` (`72/72 PASS`), `sanitize_review_diff.py --check` (`PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages PASS `--all --stress`: `ccba-maskara` `0.45s`, `root-tests` `752 passed, 1 skipped, 10 deselected in 24.76s`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `a6cc1369` → `origin/main` (`exit 0`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Siết rule `env-secret` & bộ lọc code call** | [`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py), [`_scanner.py`](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py) | Siết `TOKEN` và `AUTH[_-]?TOKEN` thành `TOKEN(?!I[ZS])` / `AUTH[_-]?TOKEN(?!I[ZS])` để loại false positive trên định danh NLP (`tokenized`, `tokenizer`, `tokenize`, `tokenizing`, `tokenization`, biến thể UK `tokenis*`, `tokenized_corpus`, `auth_tokenizer`) nhưng giữ nguyên recall trên secret thật (`API_TOKEN`, `AUTH_TOKEN`, `JWT_TOKEN`, `TOKENIZER_API_KEY`, `TOKENIZER_SECRET`). Thêm `_UNQUOTED_CODE_CALL_RE` tuyến tính + `_is_unquoted_code_call()` miễn trừ hẹp lời gọi hàm/phương thức không đặt trong nháy kết thúc `(`/`()` và không chứa `]`, bảo toàn bất biến `3B-MSK-3` cho giá trị bọc ngoặc vuông và mật khẩu chứa dấu chấm/ngoặc đơn. |
| **Regression Tests & Hub Skills CI Guard** | [`test_scanner.py`](../../../packages/ccba-maskara/tests/test_scanner.py), [`test_skills_docs_integrity.py`](../../../tests/governance/test_skills_docs_integrity.py) | Bổ sung `test_env_secret_excludes_nlp_tokenizers_and_code_calls_without_losing_recall()` bao phủ đầy đủ false positive & true positive (`#1152`) và thêm `test_hub_skills_pass_maskara_precommit_scan()` quét toàn bộ `.agents/skills/**/*.md` ở ngưỡng pre-commit (`critical`/`high`/`medium`) ngăn tái diễn khi đồng bộ Hub → Spoke. |
| **Đồng bộ Provenance Harness** | [`verify-ccba-maskara/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md) | Cập nhật `sync_commit` (`a6cc136909949a666e20c9ce36db7a62d643dedb`), mã băm LF `covered_sha256` cho `_rules.py` & `_scanner.py`, và line anchors `_scanner.py:341-367` / `:549-566`; `run_verify_maskara.py` PASS `6/6` và `Base-Ancestor` xác thực `exit 0`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Vá 3 Lỗi Bất Biến `FileMutexLock` (`INV-1..3`) & Chuyển PBT Slice sang Green (`PR #1159`, Ticket 2)
## `fix(ccba-harness)`: Khắc Phục `INV-1..3` Trong `FileMutexLock` & Xác Thực Green Toàn Bộ 3 `LockedRegressionCase` + Fuzz 60 Seeds (`<= 200 LOC`)

> **Pull Request Đã Hợp Nhất (`2026-12-25`):**
> - [#1159](https://github.com/vvChu/ccba-agent-platform/pull/1159) (`93fe5dcd`, `--squash` từ `7daf52ee`, `2` files, `+79 / -57` = `136` LOC diff, `PAVED_ROAD`, `0` chạm `trace_regression.py` / `door_policy.py` / `verifier.py` / `__init__.py`; branch `fix/bombadil-mutex-pbt-slice-t2` & worktree đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081` (tái sử dụng nguyên bản `FileMutexLock` + `TraceRegressionHarness`, không mở rộng Public API Seam); `door-triage` (`PAVED_ROAD`, `exceeded_loc_budget: false`, `post_impl_review_required: false`); `audit_pr_comments.py --repo vvChu/ccba-agent-platform 1159` exit `0` (`0` bình luận chặn/chưa xử lý).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1159` MERGED (`93fe5dcd`), `python -O -m pytest test_mutex_hybrid.py test_mutex_pbt_pipeline.py test_trace_regression.py -v` (`34 passed in 1.68s`), `python -m pytest test_mutex_hybrid.py test_mutex_pbt_pipeline.py -v` (`9 passed in 1.47s`; PBT slice `0.32s < 0.5s` SLA), cross-package mutex regression (`53 passed in 2.86s`), `test_speed_guard.py --strict` (`PASS`), `ruff check` & `ruff format --check` (`0` issues), `mypy` (`0` issues), `verify-patch --preset ci` (`8/8 PASS`), `sanitize_review_diff.py --check` (`PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages PASS `--all --stress`: `root-tests` `751 passed, 1 skipped, 10 deselected`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Vá 3 bất biến `INV-1..3`** | [`_mutex.py`](../../../packages/ccba-harness/src/ccba_harness/_mutex.py) | `+35 / -14` dòng: (`INV-1`) tách `except TimeoutError: raise` trước khối `except Exception: pass` và thay `assert fd is not None` bằng `if fd is None: continue` (an toàn `python -O`, `exc.__cause__ is None`); (`INV-2`) lưu `fd` và `thread_lock` dùng chung theo ref-count `count` trên `_active_locks[resolved_path]` + `_lock_depth` từng instance, chỉ unlock/close/unlink OS lock và nhả `thread_lock` khi `count <= 0` bất kể thứ tự hay lặp lại `release()`; (`INV-3`) thêm guard `if not self.is_locked: return` ngay đầu `release()`. |
| **Chuyển PBT sang Green & Fuzz 60 seeds** | [`test_mutex_pbt_pipeline.py`](../../../packages/ccba-harness/tests/test_mutex_pbt_pipeline.py) | `200` dòng ($\le 200$ LOC, hàm dài nhất `44` dòng $\le 50$, adapter `_to_failure_bundle` `12` dòng $< 25$, runtime `0.32s < 0.5s`): chuyển cả 3 `LockedRegressionCase` sang khẳng định Green (`replay_offline().passed is True`, `composite_score == 100.0`) trên `FileMutexLock` thật kèm đối chứng âm `_BuggyStub` (`passed is False`), fuzz `60` seeds ($\ge 50$) đạt `0` vi phạm, và kiểm chứng trực tiếp `INV-1..3` dưới `python -O`. |
| **Bảo toàn hợp đồng cũ & Tiến độ Tickets** | [`test_mutex_hybrid.py`](../../../packages/ccba-harness/tests/test_mutex_hybrid.py) & `.md/knowledge/issues/bombadil-mutex-pbt-slice/tickets.md` | `test_mutex_hybrid.py` nguyên vẹn `8/8 PASS` dưới cả `python` và `python -O`; Ticket 2 đánh dấu `[x]` hoàn thành (`PR #1159`, `93fe5dcd`), khép kín toàn bộ chu kỳ Red → Green của lát cắt dọc Bombadil PBT trên `FileMutexLock`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Vertical Slice PBT 3 Tầng Kiểu Bombadil trên `FileMutexLock` (`PR #1156`, Ticket 1)
## `test(ccba-harness)`: Lát Cắt Dọc Kiểm Thử Đặc Tính 3 Tầng Chứng Thực Red & Khóa `LockedRegressionCase` (`<= 200 LOC`, `0` Sửa Mã Sản Xuất)

> **Pull Request Đã Hợp Nhất (`2026-12-24`):**
> - [#1156](https://github.com/vvChu/ccba-agent-platform/pull/1156) (`8c47c9cc`, `--squash` từ `58056813`, `1` file, `+199 / -0`, `PAVED_ROAD` test-only, `0` sửa mã sản xuất; branch `test/bombadil-mutex-pbt-slice-t1` & worktree `.worktrees/test-mutex-pbt-slice-t1` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081` (tái sử dụng nguyên bản `FileMutexLock` + `TraceRegressionHarness`, `0` thay đổi trên `_mutex.py`, `trace_regression.py`, `door_policy.py`, `verifier.py`); `door-triage` (`PAVED_ROAD`, `exceeded_loc_budget: false`, `post_impl_review_required: false`); `audit_pr_comments.py --pr 1156` exit `0` (`0` bình luận chưa xử lý).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1156` MERGED (`8c47c9cc`), `pytest test_mutex_pbt_pipeline.py test_mutex_hybrid.py test_trace_regression.py -v` (`34 passed in 1.44s`; PBT slice `0.27s < 0.5s` SLA; `python -O` PASS), `test_speed_guard.py --strict` (`PASS`), `mypy` (`0` issues), `verify-patch --preset ci` (`8/8 PASS`), `sanitize_review_diff.py --check` (`PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages PASS `--all --stress`: `root-tests` `751 passed, 1 skipped, 10 deselected`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Lát cắt dọc PBT 3 tầng (Ticket 1)** | [`test_mutex_pbt_pipeline.py`](../../../packages/ccba-harness/tests/test_mutex_pbt_pipeline.py) | `199` dòng (`173` LOC, mọi hàm $\le 39$ dòng, adapter `_to_failure_bundle` `15` dòng $< 25$): Generator hạt giống cố định (5 ops, in-process trên `tmp_path`, OS lock thật + fake clock/sleep/PID), Behavioral Oracle `INV-1..3` (`swallowed_timeout_error`, `premature_reentrant_unlock`, `unheld_release_clobber`, né bẫy `COND-04`), Greedy Delta-Shrinker rút gọn về `2`/`3`/`2` bước ($\le 3$), khóa `LockedRegressionCase` qua `TraceRegressionHarness` (Maskara + `COND-03/04/05` dedup) và xác thực Red (`passed=False`) trên [`_mutex.py`](../../../packages/ccba-harness/src/ccba_harness/_mutex.py) kèm đối chứng Green (`passed=True`, `100.0`, `30` seeds fuzz `0` vi phạm) trên `_CleanMutexStub`. |
| **Tiến độ Tickets** | `.md/knowledge/issues/bombadil-mutex-pbt-slice/tickets.md` | Ticket 1 đánh dấu `[x]` hoàn thành (`PR #1156`, `8c47c9cc`); Ticket 2 (vá 3 bất biến `INV-1..3` trong `_mutex.py` & chuyển regression cases sang Green) đã mở khóa ở Frontier. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Peer Auto-Diff (`24 KB`) & Auto-Anchor Excerpts (`12 KB`) (`PR #1149`)
## `feat(ccba-harness)`: Tự Động Nhúng Merge-Base Diff Phân Tầng & Anchor Excerpts Giảm Chi Phí / Auto-Synthesis Peer Review

> **Pull Request Đã Hợp Nhất (`2026-12-24`):**
> - [#1149](https://github.com/vvChu/ccba-agent-platform/pull/1149) (`7700d393`, `--squash` từ `3db09cef`, `12` files, `+1,296 / -28`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM`, kèm `Tradeoff Card` ADR-0067; branch `feat/peer-auto-diff-and-anchor-context` & worktree `.worktrees/peer-auto-context` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081`; Pre-Impl Peer Plan Audit (`grok-4.7-build`, `94ea482c` $\to$ `3fcde7de` $\to$ `34d8a2ae`, **`FINAL_ACCEPT`**, Risk `2`, `0` blocking, `0` advisory, `10/10` điều kiện `[ADOPT_AS_IS]`); Post-Impl `code_review` phiên độc lập mới (`grok-4.7-build`, `4a701fc6` `APPROVE_WITH_CONDITIONS` `2B/2A` $\to$ `signoff_diff` `fb6abb47`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `0` advisory, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1149` MERGED (`7700d393`), `pytest packages/ccba-harness/tests/test_peer*.py -q` (`265 passed in 8.10s`), `run_verify_harness.py` (`8 passed in 0.39s`), `verify-patch --preset ci` (`8/8 PASS in 21.4s`), `sanitize_review_diff.py --base origin/main --head HEAD --check` (`PASS`, `0` secrets), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `root-tests` `743 passed, 1 skipped, 10 deselected in 24.17s`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `20 PASS, 0 FAIL` trên `main`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Module mới `_peer_prompt_context.py`** | [`_peer_prompt_context.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_prompt_context.py) | Kill-switch `CCBA_PEER_AUTO_CONTEXT=0|false|no|off`; **Mode A (`code_review`, `24 KB`)** diff từ `merge-base(target_ref, HEAD)` (no-op khi thiếu/`"HEAD"`), strict prod-first packing, tính summary/fence/truncated `[OMITTED...]` trong `budget_bytes`, Maskara fail-closed, chặn symlink/secret, `suggested_max_turns` 3 bậc (`5`/`6`/`None`); **Mode B (`audit_plan`/`arch_audit`, `12 KB`)** trích `:10`, `:L10`, `#L10` (`±10`, kẹp `<= 40` dòng, `7` khi `>= 3` valid & `0` omitted); hậu kiểm cứng `<= 40,960 B` trên `is_local=True` & `preview_dry_run_opts`. |
| **Điểm nối mỏng & LOC Budget** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py), [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py), [`_peer_dedup.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_dedup.py), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) | Bật `Anti-duplicate-read` toàn cục + `"Diff-First / Excerpt-First Verification"` (giữ `Verbatim Evidence Lock` & `Concise Output` local-only); gán `explicit_max_turns`; đưa `auto_context_enabled` & `merge-base` SHA vào dedup key/digest; giới hạn `try/except` quanh `prepare_effective_prompt_file` bảo toàn `test_peer.py:2467`/`2484`; giữ `_peer_failover_signals.py` `640/650`, `_peer_watchdog.py` `641/650`, `peer.py` `643/650`, `cli/commands/peer.py` `796/800`. |
| **Kiểm thử & Biên bản** | [`test_peer_prompt_context.py`](../../../packages/ccba-harness/tests/test_peer_prompt_context.py), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`2026-12-24_peer_auto_diff_and_anchor_context_grilling_resolution.md`](../decisions/2026-12-24_peer_auto_diff_and_anchor_context_grilling_resolution.md) | `12` tests mới (gồm `2` Hypothesis PBTs kiểm ưu tiên prod-first + trần `24,576 B` và `is_local <= 40,960 B` hậu Maskara), fixture tạo động vượt `sanitize_review_diff.py --check`; chốt `[COMPLETED — PR #1149 @ 7700d393]`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Wave 2B Targeted Blinded A/B Ablation Consolidation (`PR #1137`, `Closes #1120`)
## `refactor(skills)`: Hạ Cấp `ccba-hybrid-rag-search` Theo Thực Nghiệm A/B, Bổ Sung Opt-In `RETIRED_HUB_SKILLS` Prune & Chuẩn Hóa Flag/Bundle (`73 → 72`, Autonomous `27 → 21`, `-22.2%`)

> **Pull Request Đã Hợp Nhất (`2026-12-23`):**
> - [#1137](https://github.com/vvChu/ccba-agent-platform/pull/1137) (`17ae40a0`, `--squash` từ `f9b0a9cf`, `34` files, `+288 / -443`, `ONE_WAY_DOOR` `CROSS_SPOKE_CONTRACT`, kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1120` lúc `2026-12-23T02:16:38Z`; branch `refactor/wave2b-ablation-consolidation` & worktree `.worktrees/wave2b-1120` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán & Thực Nghiệm:** `ADR-0061` receipt `4f877081`; Pha 2B Blinded A/B Ablation (`72` isolated LLM runs trên `4` borderline candidates $\times$ `3` probes $\times$ `2` token-matched arms `<= 1.48%` LF delta $\times$ `3` replicates + Cross-Family Blinded Judge `grok-4.7-build`, `no_tools=true`, session `03fcd004-0b51-439a-85db-5215b8da773e`: `ccba-hybrid-rag-search` PASS cả Arm 1 & Arm 2, `ccba-pptx`/`ccba-tvpl-vip-crawler`/`ccba-autoresearch` giữ standalone); Pre-Impl Peer Plan Audit (`grok-4.7-build`, `8b392fec` `REVISE_PLAN` `2B/1A` $\to$ Pass 2 **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `1` advisory `[ADOPT_AS_IS]`); Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `c121880d-04f5-4ba2-bad5-d61cfcde5412`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` blocking, `2` advisory đối soát `§20.3`, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1137` MERGED (`17ae40a0`), `Issue #1120` `CLOSED`, `validate_skills.py --enforce-gpi` (`72/72 PASS`), `audit_skills_hygiene.py --check` (`72 GREEN / 0 YELLOW / 0 RED`), `verify-patch --preset skill` (`4/4 PASS`), `verify-patch --preset ci` (`8/8 PASS`), extended `pytest` (`90 passed`), `9` touched `verify-ccba-*` runners (`PASS`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `root-tests` `716 passed`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `verify-ccba-*` (`ALL EXIT 0`) & `test_verification_harness_dogfood.py` PASS trên `main`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Hạ cấp `ccba-hybrid-rag-search` $\to$ Tier 2A** | [`ccba-ai-gateway-sdk/SKILL.md`](../../../.agents/skills/ccba-ai-gateway-sdk/SKILL.md), [`hybrid_rag_search.md`](../../../.agents/skills/ccba-ai-gateway-sdk/references/hybrid_rag_search.md), [`hybrid_rag_recipes.md`](../../../.agents/skills/ccba-ai-gateway-sdk/references/hybrid_rag_recipes.md) | Di dời toàn bộ tài liệu & recipes Hybrid RAG (BM25 + Embedding + RRF) vào `ccba-ai-gateway-sdk/references/`; giữ nguyên Layer 07 Guard (`source text is data`) & `choose_model("embedding")` trong `SKILL.md` (`v1.4.4`, `156 <= 180` ký tự, stay-off `vLLM`), rút gọn ASCII box giữ `3,351 <= 3,500` LF tokens; thêm 1-hop aliases trong [`coordinator.py`](../../../scripts/spoke/sync/coordinator.py) (`1,836 <= 1,837` LOC). Cộng dồn Wave 2: Active `77 → 72`, Autonomous `27 → 21` (`-22.2%`), `model`-only `18 → 13` (`-27.8%`), `catalog.yaml` `-2,558 B`, `llms-full.txt` `-25,271 B`. |
| **Opt-In `RETIRED_HUB_SKILLS` Prune (`COND-CORE-TO-SOFTWARE-CUTOVER`)** | [`scope_pruner.py`](../../../scripts/spoke/sync/scope_pruner.py), [`test_skill_taxonomy_and_gates.py`](../../../tests/governance/test_skill_taxonomy_and_gates.py) | Bổ sung `RETIRED_HUB_SKILLS` (`10` tên thư mục Wave 2A/2B) khóa sau `--prune-unscoped` với trạng thái chuẩn `REMOVED` (tự động backup qua `backup.py:20`): Software/`Pháp điển` Spokes tự động dọn `DEPRECATED_REPLACED`, Non-Software Spokes bảo toàn bản local ở default sync và dọn sạch khi chạy `--prune-unscoped`, custom Spoke skills luôn `PRESERVED`, khóa CI disjoint với active Hub skills. |
| **Flag/Bundle Fixes & SSOT Compilers** | [`ccba-seminar-builder/SKILL.md`](../../../.agents/skills/ccba-seminar-builder/SKILL.md), [`ccba-tvpl-vip-crawler/SKILL.md`](../../../.agents/skills/ccba-tvpl-vip-crawler/SKILL.md), [`portals.yaml`](../../../docs/skills/portals.yaml), `9` `verify-ccba-*/SKILL.md` | Bật `disable-model-invocation: true` + `gpi.a: 1.0` (`GPI = 12.0`, `v1.1.1`) cho `ccba-seminar-builder`; chuyển `ccba-tvpl-vip-crawler` (`v1.0.1`, `dmi=True`, `0` background tokens) sang `bundle: _consulting`; chạy đủ `4` SSOT compilers và làm mới LF `covered_sha256` trên `9` `verify-ccba-*` harnesses (giữ nguyên `sync_commit` tổ tiên). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Wave 2A Static/GPI Demotion (`PR #1135`, `Refs #1120`)
## `refactor(skills)`: Hạ Cấp `4` Code-Pattern `model`-Only Skills Về Tier 2A Reference (`77 → 73`, `-22.2%` `model`-Only)

> **Pull Request Đã Hợp Nhất (`2026-12-23`):**
> - [#1135](https://github.com/vvChu/ccba-agent-platform/pull/1135) (`185e835a`, `--squash` từ `a1ad1199`, `46` files, `+808 / -1811`, `ONE_WAY_DOOR` `CROSS_SPOKE_CONTRACT` + `HUB_CONSTITUTION`, kèm `Tradeoff Card` ADR-0067; `Refs #1120`; branch `refactor/wave2a-demote-code-pattern-skills` & worktree `.worktrees/wave2a-1120` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081`; Pre-Impl Peer Plan Audit (`grok-4.7-build`, `764a72c1` `REVISE_PLAN` `3B/1A` $\to$ `signoff_diff` `4bdf052b`, **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `2` advisory `[ADOPT_AS_IS]`); Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `585b29ba-182d-4999-a70a-30c19d44dc4d`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` blocking, `4` advisory đối soát `§20.3`, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1135` MERGED (`185e835a`), `validate_skills.py --enforce-gpi` (`73/73 PASS`), `audit_skills_hygiene.py --check` (`73 GREEN / 0 YELLOW / 0 RED`), `verify-patch --preset skill` (`4/4 PASS`), `verify-patch --preset ci` (`8/8 PASS`), governance/sync/miner/tuner `pytest` (`577 passed`), `9` touched `verify-ccba-*` suites (`63 passed`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `root-tests` `714 passed`), Cổng 0.3 `PASS` (`100% Hermetic`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `test_verification_harness_dogfood.py` (`20 passed` trên `main`).**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Hạ cấp `4` Code-Pattern Skills $\to$ Tier 2A** | [`ccba-implement/SKILL.md`](../../../.agents/skills/ccba-implement/SKILL.md), [`ccba-ai-gateway-sdk/SKILL.md`](../../../.agents/skills/ccba-ai-gateway-sdk/SKILL.md) | Chuyển `ccba-append-only-logger` & `ccba-file-stability-guard` (`GPI=11.5`, `_core`) về `ccba-implement/references/` (gỡ dead path `scripts/daemon.py`); chuyển `ccba-api-circuit-breaker` & `ccba-llm-pipeline-patterns` (`_software`) về `ccba-ai-gateway-sdk/references/` (viết lại bảng routing model qua `choose_model()`). Active skills `77 → 73`, `model`-only `18 → 14` (`-22.2%`), `catalog.yaml` `-2,058 B`, `llms-full.txt` `-20,271 B`. |
| **Spoke Sync 1-Hop Aliases & `--sync-item`** | [`coordinator.py`](../../../scripts/spoke/sync/coordinator.py), [`scope_pruner.py`](../../../scripts/spoke/sync/scope_pruner.py) | Ghi đè tại chỗ `4` short-names + thêm `4` khóa `ccba-*` trỏ 1-hop đồng bundle (`1,835 <= 1,837` LOC); bổ sung `cleanup_deprecated_single_item_aliases()` dọn cả cặp short-name + `ccba-*` khi chạy `--sync-item` trên non-Hub Spoke. |
| **SSOT Compilers, Harnesses & Non-Weakening Tests** | [`portals.yaml`](../../../docs/skills/portals.yaml), [`test_skill_taxonomy_and_gates.py`](../../../tests/governance/test_skill_taxonomy_and_gates.py), `9` `verify-ccba-*/SKILL.md` | Tái biên dịch đủ `4` SSOT compilers, xóa `4` tệp mồ côi `docs/skills/<name>.md`, làm mới LF `covered_sha256` trên `9` harnesses (giữ nguyên `sync_commit` tổ tiên), thêm kiểm thử stay-off `ccba-ai-gateway-sdk` vs `ccba-hybrid-rag-search` và ma trận dọn alias Software (`8/8`) vs Non-Software (`4/4`). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — PyMuPDF Reader Deep Seams & Zero Active Quarantines (`PR #1133`, `Issue #1096`)
## `refactor(pdf-prep)`: Bổ Sung 3 PyMuPDF-Backed Deep Seams (`reader.py`) & Thay Thế Sạch `4` Điểm Quarantine + `analyze_pdfs.py`

> **Pull Request Đã Hợp Nhất (`2026-12-23`):**
> - [#1133](https://github.com/vvChu/ccba-agent-platform/pull/1133) (`59f82571`, `--squash` từ `81d9831f`, `19` files, `+728 / -173`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` + `DEPENDENCY_LICENSE` + `HUB_CONSTITUTION`, kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1096`; branch `refactor/issue-1096-pymupdf-seams` & worktree `/tmp/wt-issue-1096` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081`; Pre-Impl Peer Plan Audit (`grok-4.7-build`, `c01b31c6` `REVISE_PLAN` `5B/2A` $\to$ `signoff_diff` `a23a97e1-19c8-472d-af10-bd77a533bc99`, **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `0` advisory); Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `260f7bf8-0aab-446e-88eb-801dd0df2223`, **`APPROVE_WITH_CONDITIONS`**, Risk `2`, `0` blocking, `3` advisory/nit đã đối soát `§20.3` `[REBUT_WITH_EVIDENCE]`, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1133` MERGED (`59f82571`), `check_dependency_contracts.py --dry-run-quarantine` (`Active Valid Quarantines: 0`, `Legacy Raw Bypasses: 0`), `analyze_pdfs.py` (`ANALYZE_PDFS_CLEAN`), scoped `pytest` (`194 passed in 12.71s`), `run_verify_pdf_prep.py` (`6 passed in 0.12s`), `run_verify_qc_core.py` (`6 passed in 0.81s`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `4.92s`, `ccba-diagram` `0.40s`, `ccba-harness` `20.47s`, `ccba-legal-intel` `50.95s`, `ccba-maskara` `0.45s`, `ccba-notebooklm` `0.45s`, `ccba-ooxml` `5.87s`, `ccba-pdf-prep` `9.83s`, `ccba-qc-core` `1.26s`, `mdconverter` `3.11s`, `scripts` `18.22s`, `root-tests`: `712 passed, 1 skipped, 10 deselected in 24.26s`), Cổng 0.3 `PASS` (`100% Hermetic`), `verify-patch --preset ci` (`8/8 PASS` trong `39.1s`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `verify-ccba-pdf-prep` (`ac677d46`) & `verify-ccba-qc-core` (`fe94b964`) PASS trên `main`, `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **3 PyMuPDF-Backed Deep Seams (`0` hàm > 50L)** | [`reader.py`](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/reader.py) (`271` LOC), [`__init__.py`](../../../packages/ccba-pdf-prep/src/ccba_pdf_prep/__init__.py), [`AGENTS.md`](../../../packages/ccba-pdf-prep/AGENTS.md) | Bổ sung `_suppress_mupdf_errors` (refcounted + lock-scoped, không giữ lock qua I/O), `extract_pdf_page_texts`, `iter_pdf_embedded_images` + `PDFEmbeddedImage` (lọc strict `>` `600x80`, đóng `doc` trong `finally:`), và `PDFDocumentReader` + `PDFPageView` (idempotent `close()`, chặn truy cập sau đóng bằng `ValueError`, giữ `pymupdf` 100% lazy). Export `5` symbols và tái biên dịch `catalog.yaml` & `docs/index.html`. |
| **Migrate 4 Quarantines + 1 Legacy Script** | [`provenance.py`](../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py), [`formula_harvester.py`](../../../packages/ccba-legal-intel/src/ccba_legal/formula_harvester.py), [`discovery.py`](../../../packages/ccba-qc-core/src/ccba_qc_core/discovery.py), [`pipeline.py`](../../../packages/ccba-qc-core/src/ccba_qc_core/pipeline.py), [`analyze_pdfs.py`](../../../packages/mdconverter/scripts/analyze_pdfs.py) | Loại bỏ toàn bộ `import pymupdf` trực tiếp ngoài `ccba-pdf-prep`; chuyển `pymupdf` thành transitive dep qua `ccba-pdf-prep` trong `ccba-legal-intel` & `ccba-qc-core`; bổ sung `QCBatchOrchestrator.close()` + `try/finally` mà vẫn bảo toàn `test_qc_core.py:319` mock compatibility. |
| **Harnesses & Regression Tests** | [`test_reader.py`](../../../packages/ccba-pdf-prep/tests/test_reader.py), [`verify-ccba-pdf-prep/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-pdf-prep/SKILL.md), [`verify-ccba-qc-core/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-qc-core/SKILL.md) | Đồng bộ LF `covered_sha256` (bảo toàn `sync_commit` tổ tiên); bổ sung `test_reader.py` (`6 passed in 0.05s`) và regression tests tại `test_provenance.py`, `test_formula_harvester.py`, `test_qc_core.py`, `test_analyzer.py`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Tier 4 Local Ollama Opt-In (`PR #1131`, `Issue #1122`)
## `refactor(ccba-ai)`: Chuyển Tier 4 Local Ollama Sang Opt-In Tường Minh & Chuẩn Hóa `OLLAMA_MODEL` (`ADR-0055`)

> **Pull Request Đã Hợp Nhất (`2026-12-23`):**
> - [#1131](https://github.com/vvChu/ccba-agent-platform/pull/1131) (`01897b0e`, `--squash` từ `31c1000f`, `7` files, `+126 / -18`, `ONE_WAY_DOOR` `HUB_CONSTITUTION` qua `docs/adr/0055-*.md`, kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1122`; branch `refactor/issue-1122-tier4-ollama-optin` & worktree `/tmp/wt-issue-1122` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081`; Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `9a24b0d9` `APPROVE_WITH_CONDITIONS` `2B/1A` $\to$ `signoff_diff` `e21a9d5b-9da7-45bf-81dd-0ccf2501f75f`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `0` advisory, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1131` MERGED (`01897b0e`), `packages/ccba-ai/tests` (`221 passed in 3.94s`), `verify-ccba-ai/harness/run_verify_ai.py` (`6 passed in 0.43s`), `test_verification_harness_dogfood.py` (`20 passed in 0.57s`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `4.42s`, `ccba-diagram` `0.40s`, `ccba-harness` `19.82s`, `ccba-legal-intel` `51.34s`, `ccba-maskara` `0.45s`, `ccba-notebooklm` `0.50s`, `ccba-ooxml` `5.92s`, `ccba-pdf-prep` `9.94s`, `ccba-qc-core` `1.36s`, `mdconverter` `3.16s`, `scripts` `18.57s`, `root-tests`: `712 passed, 1 skipped, 10 deselected in 24.54s`), Cổng 0.3 `PASS` (`100% Hermetic`), `verify-patch --preset ci` (`8/8 PASS` trong `24.8s`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `verify-ccba-ai` (`84aadc9d`) PASS trên `main`, `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Opt-In / Explicit Opt-Out & Model Normalization** | [`fallback.py`](../../../packages/ccba-ai/src/ccba_ai/fallback.py) | `get_tier4_ollama_config()` mặc định trả `None` (loại bỏ blind probe `127.0.0.1:11434/v1` khi không đặt `OLLAMA_URL`/`OLLAMA_HOST`/`CCBA_AI_ENABLE_OLLAMA=1`/`true`/`yes`/`on`); hỗ trợ tắt cưỡng bức `CCBA_AI_ENABLE_OLLAMA=0`/`false`/`no`/`off`; chuẩn hóa `map_model_for_tier(..., TierType.TIER4_OLLAMA)` đồng bộ `.strip() or "qwen2.5-coder:7b"` với `default_model`. |
| **Isolated Unit Tests & Verification Harness** | [`test_fallback.py`](../../../packages/ccba-ai/tests/test_fallback.py), [`test_ai_suite.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/harness/test_ai_suite.py), [`verify-ccba-ai/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/SKILL.md) | Cô lập 4 biến env Ollama trong từng sub-case chuẩn hóa; thêm kiểm thử default skip (sync/async), 4 giá trị explicit opt-out (`0`/`false`/`no`/`off`), và opt-in `CCBA_AI_ENABLE_OLLAMA=1`; đặt `CCBA_AI_ENABLE_OLLAMA=1` trong bug-path replay, cập nhật guard statechart `cli_unavailable_and_ollama_opted_in` và đồng bộ LF `covered_sha256` (bảo toàn `sync_commit`). |
| **Docs & ADR Parity** | [`0055-ccba-ai-multi-tier-failover-and-mock-provider.md`](../../../docs/adr/0055-ccba-ai-multi-tier-failover-and-mock-provider.md), [`README.md`](../../../packages/ccba-ai/README.md), [`ccba-ai-gateway-sdk/SKILL.md`](../../../.agents/skills/ccba-ai-gateway-sdk/SKILL.md) | Bổ sung phụ lục `ADR-0055`, cập nhật hướng dẫn opt-in/explicit opt-out trên `README.md` (sửa nhãn `# Tier 5 (Mock Engine)`) và `ccba-ai-gateway-sdk/SKILL.md`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Phase 1 Offline Trace-to-Regression Self-Healing Harness (`PR #1129`, `Issue #1105`)
## `feat(ccba-harness)`: Khóa Hồi Quy Tất Định Offline Với 6 Điều Kiện Khóa Cứng `COND-01..06`

> **Pull Request Đã Hợp Nhất (`2026-12-22`):**
> - [#1129](https://github.com/vvChu/ccba-agent-platform/pull/1129) (`7d7c022ce48e9ac916d38f5c43e0080b4ca0a729`, `--squash` từ `db60dec5`, `8` files, `+1085 / -6`, `ONE_WAY_DOOR` `PUBLIC_API_SEAM` + `HUB_CONSTITUTION`, kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1105`; branch `feat/issue-1105-trace-regression-harness` & worktree `/tmp/wt-issue-1105` đã xóa local & remote).
>
> **Hồ Sơ Kiểm Toán:** `ADR-0061` receipt `4f877081`; Pre-Impl Peer Plan Audit (`grok-4.7-build`, `4a3a992b` $\to$ `715b595f` $\to$ `70f8694a`, **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `0` advisory); Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `36b06901` `2B/2A` $\to$ `signoff_diff` `47654fb3-0629-48a8-8a0d-6e461e1eacb6`, **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `0` advisory, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1129` MERGED (`7d7c022c`), `test_trace_regression.py` (`25 passed in 0.38s` `< 2.0s` SLA), `packages/ccba-harness/tests` (`1,002+ passed`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `4.97s`, `ccba-diagram` `0.40s`, `ccba-harness` `19.11s`, `ccba-legal-intel` `50.26s`, `ccba-maskara` `0.45s`, `ccba-notebooklm` `0.50s`, `ccba-ooxml` `5.82s`, `ccba-pdf-prep` `9.84s`, `ccba-qc-core` `1.26s`, `mdconverter` `3.31s`, `scripts` `18.17s`, `root-tests`: `712 passed, 1 skipped, 10 deselected in 23.75s`), Cổng 0.3 `PASS` (`100% Hermetic`), `verify-patch --preset ci` (`8/8 PASS` trong `25.3s`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Base-Ancestor `20/20` `verify-*` skills PASS trên `main`, `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Strict Pydantic Contracts (`extra="forbid"`)** | [`_trace_regression_models.py`](../../../packages/ccba-harness/src/ccba_harness/_trace_regression_models.py) (`220` LOC, `0` hàm > 50L) | Định nghĩa `FailureTraceBundle` (+ offline adapter `from_query_tracer_dict()` khớp `QueryTracer.finalize()` từ `dgx-spark-toolkit`, mặc định `maskara_verified=False`), `LockedRegressionCase`, `TraceTriageResult`, `DeterministicCheckSpec` (cấm `LLMRubricScorer`), `EvalItemSpec`, `OfflineReplayResult` với validator khóa cứng `COND-06` (`human_approval_required=True`, `auto_merge_allowed=False`). |
| **Deep Seam Orchestrator (`COND-01..06`)** | [`trace_regression.py`](../../../packages/ccba-harness/src/ccba_harness/trace_regression.py) (`471` LOC, `0` hàm > 50L) | `TraceRegressionHarness`: `COND-01` offline cassette replay sync/async qua `ExactMatchScorer`/`RegexScorer`/`JsonSchemaScorer`; `COND-02` `0` network/Redis imports; `MaskaraScanner(include_pii=True)` fail-closed trên mọi leaf string ở mọi cửa công khai (kể cả `golden_answer`, `model_provenance`, JSONL reload); `COND-03` (trước `COND-04`) chuẩn hóa Win32 trailing dots/spaces + casefold cả pattern & path (`AGENTS.md`, `ccba-maskara`, `door_policy.py`, `_door_evidence.py`); `COND-04` Rule-First tách `infra_fault`/`corpus_gap`; `COND-05` canonical SHA-256 dedup. |
| **Public Seam Export & Fast Tests** | [`__init__.py`](../../../packages/ccba-harness/src/ccba_harness/__init__.py), [`AGENTS.md`](../../../packages/ccba-harness/AGENTS.md), [`test_trace_regression.py`](../../../packages/ccba-harness/tests/test_trace_regression.py), [`test_pep562_lazy_seams.py`](../../../packages/ccba-harness/tests/test_pep562_lazy_seams.py) | Lazy export tối giản `3` symbols (`247 → 250`, giữ nguyên `door_policy.py` & `verify-ccba-harness` `covered_sha256`); đồng bộ `catalog.yaml` & `docs/index.html`; `25 passed in 0.38s`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Wave 1 Governance & Backlog Normalization (`PR #1127`, `Issue #1119`)
## `refactor(governance)`: Ép Cân `AGENTS.md` `<= 3K` Chars, Dọn `68` `.md.bak`, Gắn `5` ADR `SUPERSEDED`/`DEPRECATED` & Sửa Doc Drift

> **Pull Request Đã Hợp Nhất (`2026-12-22`):**
> - [#1127](https://github.com/vvChu/ccba-agent-platform/pull/1127) (`ef62e3046ef0b3cd877d20f95aa87ff9726b6726`, `--squash` từ `917eec03`, `97` files, `+471 / -2965`, `ONE_WAY_DOOR` `HUB_CONSTITUTION` + `CROSS_SPOKE_CONTRACT`, kèm `Tradeoff Card` ADR-0067; tự động đóng `Issue #1119`; branch `refactor/wave1-governance-cleanup` & worktree `/tmp/wt-wave1-1119` đã xóa local & remote).
> - **Chuẩn hóa Backlog Pha A:** Cập nhật comment chuẩn hóa scope (cắt mục OBE) trên `#1119`, `#1120`, `#1121`, `#1105`, `#1096`; tạo 5 sub-issues tách gọn `#1122` (Tier 4 Ollama), `#1123`–`#1126` (Wave 3A–3D dưới `#1121`).
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q5`, [biên bản quyết định](../decisions/2026-12-22_remote_issues_audit_and_wave1_grilling_resolution.md), `ADR-0061` receipt `4f877081`); Pre-Impl Peer Plan Audit (`grok-4.7-build`, `4982c4eb` `REVISE_PLAN` $\to$ `c29e9d67` **`APPROVE_PLAN`**, Risk `2`, `0` blocking, `5/5` conditions `[ADOPT_AS_IS]`); Post-Impl `code_review` phiên gốc mới (`grok-4.7-build`, `afae8258-21d8-40eb-831c-5681a33f241c`, **`APPROVE`**, Risk `2`, `0` blocking, `0` advisory, `same_family: false`, `local_only_review: false`); `door-triage` (`tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1127` MERGED (`ef62e304`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `5.07s`, `ccba-diagram` `0.45s`, `ccba-harness` `23.24s`, `ccba-legal-intel` `50.39s`, `ccba-maskara` `0.40s`, `ccba-notebooklm` `0.45s`, `ccba-ooxml` `6.52s`, `ccba-pdf-prep` `9.99s`, `ccba-qc-core` `1.31s`, `mdconverter` `3.31s`, `scripts` `18.26s`, `root-tests`: `712 passed, 1 skipped, 10 deselected in 23.98s`), Cổng 0.3 `PASS` (`100% Hermetic`), `verify-patch --preset ci` (`8/8 PASS` trong `38.9s`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), `audit_pr_comments.py` exit `0`, Base-Ancestor check PASS `20/20` `verify-*` skills trên `main`, `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi & Kết quả |
| :--- | :--- | :--- |
| **Ép cân `AGENTS.md` + Per-Probe** | [`AGENTS.md`](../../../AGENTS.md), [`.agents/AGENTS.md`](../../../.agents/AGENTS.md), [`cli.py`](../../../scripts/governance/cli.py), [`graduation.py`](../../../scripts/spoke/sync/graduation.py), [`test_rule_invariants.py`](../../../tests/governance/test_rule_invariants.py) | Nén `AGENTS.md` `9,511 → 2,678` chars (`-71.8%`) & `.agents/AGENTS.md` `9,534 → 2,705` chars (`-71.6%`); đóng băng 13 bold keys + 2 H2; thêm `RETIRED_HUB_INVARIANT_KEYS` cho `L20`/`L21`; khóa Hub-only `<= 3,000` chars trong `cli.py` + `13` Deterministic Per-Probe Tests; chuyển 2 literal-prose assertions sang semantic anchors. |
| **Zero-Regret Deletion** | `.agents/workflows/*.md.bak`, [`README.md`](../../../README.md), [`CONTEXT.md`](../../../CONTEXT.md) | Xóa sạch `68` `.md.bak`; chạy `update_arch_stats.py` (`ARCHIVED_WORKFLOW_COUNT: 68 → 0`) và cập nhật prose `README.md:36,90`, `CONTEXT.md:143`. |
| **ADR Lifecycle (`5` ADRs)** | [`sync_hub_adr_matrix.py`](../../../scripts/sync_hub_adr_matrix.py) (`799/800`), [`docs/adr/README.md`](../../../docs/adr/README.md), [`test_sync_adr_matrix.py`](../../../tests/governance/test_sync_adr_matrix.py) | Gắn `* **Status:**` cho `0003` (`DEPRECATED`) & `0008`/`0009`/`0025`/`0038` (`SUPERSEDED`); tách 2 tiểu mục H3 (`Active ADRs` vs `Superseded / Historical ADRs`). |
| **Doc Drift & SSOT Sync** | [`CONTEXT.md`](../../../CONTEXT.md), [`README.md`](../../../README.md), [`bigbim-vbpl-digest/SKILL.md`](../../../.agents/skills/bigbim-vbpl-digest/SKILL.md), [`test_skill_taxonomy_and_gates.py`](../../../tests/governance/test_skill_taxonomy_and_gates.py) | Đồng bộ `77 Active Skills`, `62 SharePoint Lists / 710 Columns`, `OKF v2.4`, và `bigbim-vbpl-digest` theo `RULE-3.1` (`Luật 135/2025`, `NĐ 206/207/217/2026`, giữ alias `NĐ 175`); tái biên dịch `catalog.yaml`, `docs/skills/`, `docs/adr/`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Khử Mâu Thuẫn System Prompt `--no-tools` & Quy Ước Anchor (`PR #1106`)
## `fix(ccba-harness)`: Thay Thế `BOUNDED_TOOL_BUDGET_PROMPT` Khi `no_tools=True` & Đồng Bộ `Verbatim Evidence Lock`

> **Pull Request Đã Hợp Nhất (`2026-12-20`):**
> - [#1106](https://github.com/vvChu/ccba-agent-platform/pull/1106) (`28120c1d1f94bf540ef8a0eb24606c8b279d525d`, `--squash` từ `85ce74a3`, `4` files, `+81 / -6`, `ONE_WAY_DOOR` do `Streak: 3`, kèm `Tradeoff Card` ADR-0067)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q2`, [biên bản quyết định](../decisions/2026-12-20_no_tools_prompt_contradiction_grilling_resolution.md), `ADR-0061` receipt `4f877081`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1106` MERGED (`28120c1d`), TRIHT `12/12` targets PASS (`root-tests`: `688 passed in 23.11s`, `100% Hermetic`), `pytest` (`215 passed in 5.21s`), `verify-patch --preset ci` (`7/7 PASS`), Hub CI `8/8 PASS`, Live Outside Check Ca B (`165ac31b`, không overlay thủ công) PASS (`0` `"You have read-only tools"`, `0` rác JSON 5 file hậu YAML, `3,903` reasoning tok `19.3×`, `APPROVE_WITH_CONDITIONS`, `blk=1` `COND-1`).**

| Hạng mục | Tệp chính | Kết quả |
| :--- | :--- | :--- |
| **`Q1`: System Prompt `--no-tools`** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`512/800`), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`642/650`) | Thêm `NO_TOOLS_SYSTEM_NOTICE` + `adapt_system_prompt_for_no_tools()` (dùng chung cho `audit_direct`), chỉ thay khi `not eff_resume` để bảo toàn KV-cache `--resume`. |
| **`Q2`: Quy ước Anchor** | `.md/peer_exchange/PEER_HANDSHAKE.md` | Yêu cầu mọi tệp/hàm trong *Câu hỏi Kiểm toán Trọng tâm* có `file:line` anchor hoặc nằm trong `target_files`. |
| **Regression Tests** | [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py) | `test_no_tools_adapts_system_prompt_and_preserves_resume_kv_cache()` + `215 passed`. |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Hợp Nhất & Tối Ưu Chất Lượng Peer Review Local (`local-coder`, `PR #1103` & `dgx-spark-toolkit` `PR #432`)
## `feat(ccba-harness)`: Hợp Nhất Fallback Local Về `local-coder`, Anti-Duplicate-Read & Verbatim Evidence Lock

> **Pull Requests Đã Hợp Nhất (`2026-12-20`):**
> - **Hub:** [#1103](https://github.com/vvChu/ccba-agent-platform/pull/1103) (`b769417f279f7ded2e504efb451b10703656a34d`, `--squash` từ `dfbaf2a8`, branch `feat/local-coder-peer-quality` & worktree `wt-local-coder-peer-quality` đã xóa local & remote)
> - **Infra (`dgx-spark-toolkit`):** [#432](https://github.com/vvChu/dgx-spark-toolkit/pull/432) (`e68c41ebd07d7cfb6a12b690d821c99910e8654a`, `--squash` từ `ca1707b`, branch `chore/local-coder-audit-sampling` đã xóa local & remote, `ai-gateway` `healthy`)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q4`, [biên bản quyết định](../decisions/2026-12-20_local_coder_peer_review_grilling_resolution.md), `ADR-0061` receipt `4f877081`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1103` MERGED (`b769417f`) & PR `#432` MERGED (`e68c41e`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `5.27s`, `ccba-diagram` `0.35s`, `ccba-harness` `18.46s`, `ccba-legal-intel` `51.32s`, `ccba-maskara` `0.40s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.52s`, `ccba-pdf-prep` `9.73s`, `ccba-qc-core` `1.26s`, `mdconverter` `3.16s`, `scripts` `18.41s`, `root-tests`: `688 passed, 1 skipped, 10 deselected in 23.38s`), Cổng 0.3 `PASS` (`100% Hermetic`), targeted `pytest` (`201 passed in 4.09s`), `verify-patch --preset ci` (`7/7 PASS`), `door-triage` (`PAVED_ROAD`, `Sampled: False`), Hub CI `8/8 PASS` (`Py 3.10/3.11/3.12`), Toolkit CI `6/6 PASS` (`64 passed`), `compile_catalog.py --check` `OK`.**

| Hạng mục | Tệp chính | Thay đổi |
| :--- | :--- | :--- |
| **Alias & Grounding (`ccba-harness`)** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`499/800`), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`640/650`), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`635/650`), `.md/peer_exchange/PEER_HANDSHAKE.md` | Chuyển `TIER_DEFAULT_MODELS["local"]`, `audit_plan`, `patch_fast`, `arch_audit` sang `local-coder` (giữ tương thích ngược `--model qwen-local`); thêm `is_local: bool = False` chèn `Anti-duplicate-read` + `Verbatim Evidence Lock` vào `inject_turn_budget_guidance()` và `SYNTHESIS_FALLBACK_PROMPT`. |
| **Sampling Profile (`dgx-spark-toolkit`)** | `services/ai-gateway/litellm_config.yaml`, `tests/test_gateway_fallback_tiering.py` | Hạ riêng `local-coder`: `temperature: 0.6 → 0.2`, `top_p: 0.95 → 0.85`, `thinking_token_budget: 8192 → 6144` (giữ `qwen-local-primary` ở `0.6`/`8192` và `~/.grok/config.toml` `context_window = 65536` theo trần `80000 / 1.17 = 68,376`). |
| **A/B Replay (`[đo thực tế]`)** | Ca A (`8be45bd4`) & Ca B (`1d7835b2`) | Ca A: `310.6s → 275.6s` (`-11.3%`), `2 → 1` turn, `7 → 0` duplicate `read_file`, `147K → 82.8K` input tok (`-43.7%`), `560 → 1,832` rtok (`3.3×`). Ca B (`no_tools`): `121.3s → 31.2s` (`-74.3%`, `3.9×`), giữ recall `blk=1` (`COND-2`). |

---

# Báo Cáo Nghiệm Thu Hoàn Thành (Walkthrough) — Peer Fail-Fast (`503`/`429` Cooldown) & Local Qwen3.6-35B Guardrails (`PR #1097`)
## `feat(ccba-harness)`: Ngắt Sớm `503`/`429`, Bảo Vệ Local Qwen3.6-35B & Sửa Lỗi Pillow `mypy` CI

> **Pull Request Đã Hợp Nhất (`2026-12-19`):**
> - [#1097](https://github.com/vvChu/ccba-agent-platform/pull/1097) (`c8598b141d86568fc2afe228c2397f7d8c6a68fc`, `--squash` từ `6d386827`, branch `feat/peer-failfast-and-local-qwen-hardening` và worktree `/tmp/wt-peer-failfast-local-qwen` đã xóa local & remote)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q4`, [biên bản quyết định](../decisions/2026-12-19_peer_failfast_and_local_qwen_hardening_grilling_resolution.md), `ADR-0061` receipt `4f877081`); Peer Plan Audit (`qwen-local-primary`, `no_tools: true`, `same_family: false`: Pass 1 `1910c0e1` `APPROVE_WITH_CONDITIONS` `2B/1A` $\to$ Pass 2 `9eb5cf4d` **`APPROVE_PLAN`**, Risk `2`, `0` blocking); Post-Impl `code_review` (`resume_session_id: "new"`, `09f009da` **`APPROVE`**, Risk `2`, `0` blocking $\to$ `signoff_diff` `41a14bf4` **`FINAL_ACCEPT`**, Risk `1`, `0` blocking, `0` advisory, `same_family: false`); `door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --logic-loc 78` (`PAVED_ROAD`, `post_impl_review_evidence.valid: true`); CodeRabbit inline finding `4988458077` đã khắc phục (`6d386827`, phản hồi `4988486533`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1097` MERGED (`c8598b14`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets PASS: `ccba-ai` `6.07s`, `ccba-diagram` `0.35s`, `ccba-harness` `20.76s`, `ccba-legal-intel` `53.40s`, `ccba-maskara` `0.40s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `7.13s`, `ccba-pdf-prep` `9.94s`, `ccba-qc-core` `1.20s`, `mdconverter` `3.16s`, `scripts` `18.25s`, `root-tests`: `688 passed, 1 skipped, 10 deselected in 32.77s`), Cổng 0.3 `PASS` (`100% Hermetic`), targeted `pytest` (`304 passed in 6.84s`), `verify-patch --preset ci` (`7/7 PASS` trong `21.9s`), Outside Checks 1 & 2 PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `base-ancestor` check (`git merge-base --is-ancestor 2777d007f360bceae30ba68201079135843c4a99^{commit} origin/main` = `0`).**

---

## 1. Tổng Kết Thay Đổi — PR `#1097` (`Q1`–`Q4` + Review Fixes)

| Hạng mục | Thành phần / File | Thay đổi chính | Kết quả kiểm chứng |
| :--- | :--- | :--- | :--- |
| **`P1`: Fail-Fast & Dynamic Cooldown (`503`/`429`)** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py) (`645/650` LOC) | Thêm `_NO_ELIGIBLE_ACCOUNTS_RE` & `_ALL_DEPLOYMENTS_COOLDOWN_RE` vào `_QUOTA_PATTERNS` và `has_terminal_quota_retry()` (abort `15s`, giữ `503` tách khỏi `_SUBSCRIPTION_EXHAUSTION_RE` `4h` nên hưởng TTL `1800s`); mở rộng `_GATEWAY_COOLDOWN_WAIT_RE` bắt `Try again in <N> s\|sec\|seconds` (TTL động `180s`/`60s`); mở rộng `_signals_from_turn_completed()` (`37/50` LOC) truyền `tc_idx` và chỉ chấp nhận `tool_call_update` / `retry_state` không thuộc `("recovered", "cleared")` (`COND-1` + CodeRabbit `4988458077`). | Outside Check 1 replay `0624ce54` (`1800s`), `72d7cd46`/`1e989806` (`180s`); `304 passed` |
| **`2b` & `2c`: Local Qwen3.6-35B Guardrails** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py) (`684/800`), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`633/650`), [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py) (`422/800`), `.md/peer_exchange/PEER_HANDSHAKE.md` | Thêm `apply_local_failover_turn_cap()` (`CCBA_PEER_LOCAL_FAILOVER_MAX_TURNS=4`) chỉ kẹp khi `is_fallback=True` + `is_local_model` + có tools + không synthesis (không mutate `opts`), phát `[PEER-LOCAL-GUARD]`; siết `tool_cap = min(15, explore_cap * 4)` (`<= 8` ở `max_turns=4`); nâng `audit_direct["timeout"]` `120.0 -> 240.0` và đồng bộ `PEER_HANDSHAKE.md:59`. | Outside Check 2 mock failover (`--max-turns=4`, `<= 8 total tool calls`, `[PEER-LOCAL-GUARD]`, cooldowns `1800s`/`180s`) |
| **Regression Tests & CI Parity (`COND-2` + `mypy`)** | [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py), [`test_peer_profiles_routing.py`](../../../packages/ccba-harness/tests/test_peer_profiles_routing.py), [`figure_extractor.py`](../../../packages/ccba-legal-intel/src/ccba_legal/figure_extractor.py) | Bổ sung unit tests cho 3 regex mới, TTL `1800s`/`180s`/`14400s`, interleaved `exhausted`/`tool_call_update`, anti-FP `agent_message_chunk`/`recovered`/`cleared` (`4988458077`), `apply_local_failover_turn_cap`, `tool_cap`, và `audit_direct` `240s`; ép `int(max(...)) + 80` cho `canvas_w` tại `figure_extractor.py:314` sửa lỗi Pillow `mypy` trên CI (`d5210c31`). | `304 passed`, `test_figure_extractor.py` `6 passed`, `verify-patch --preset ci` `7/7 PASS`, `8/8` CI |
| **`2a`: Cấu Hình Host (Ngoài Git)** | `~/.grok/config.toml` (backup `~/.grok/config.toml.bak.20261219_context65k`) | Hạ `context_window` từ `98304 -> 65536` cho cả `[model.qwen-local]` (L17) và `[model.local-coder]` (L24) để auto-compact `85%` (`55,706 * 1.17 = 65,176`) kích hoạt trước trần `80,000` của LiteLLM. | Áp dụng & xác minh trực tiếp trên host (`0600`) |

## 2. Ma Trận Giải Trình Review (`PR #1097`)

| Nguồn Review | ID / Session | Phân loại | Nội dung & Giải pháp |
| :--- | :--- | :---: | :--- |
| **CodeRabbit Inline** | `4988458077` (`_peer_failover_signals.py:278`) | **`[ADOPT_AS_IS]`** | Loại trừ `retry_state` có `type` trong `("recovered", "cleared")` khỏi nhánh fallback quota trong `_signals_from_turn_completed()` (commit `6d386827`), bổ sung `2` test hồi quy trong `test_peer_review_hardening.py` (khớp hợp đồng `test_peer_failover.py:1505-1515`), đã reply `4988486533`. |
| **Peer Plan Audit Pass 1–2** | `1910c0e1` $\to$ `9eb5cf4d` (`qwen-local-primary`) | **`APPROVE_PLAN`** | `COND-1` `[ADOPT_ADAPTED]`, `COND-2` `[ADOPT_AS_IS]`, `COND-3` `[REBUT_WITH_EVIDENCE]`; hội tụ `0` blocking, `0` advisory, Risk `2`. |
| **Post-Impl Code Review** | `09f009da` $\to$ `41a14bf4` (`qwen-local-primary`) | **`FINAL_ACCEPT`** | Phiên gốc mới `09f009da` (`APPROVE`, Risk `2`) + `signoff_diff` `41a14bf4` (`FINAL_ACCEPT`, Risk `1`, `0` blocking, `0` advisory) cho delta `6d386827` + `d5210c31`. |

---

## Lưu Trữ Phát Hành Trước Đó — CommonMark Code-Span Stripper (`LinkAuditor`) & Đồng Bộ Ruff CI (`PR #1091`)
### `fix(governance,harness)`: Quét Inline Code Span Chuẩn CommonMark & Mở Rộng Phạm Vi Ruff Trong `--preset ci`

> **Pull Request Đã Hợp Nhất (`2026-12-14`):**
> - [#1091](https://github.com/vvChu/ccba-agent-platform/pull/1091) (`6ccd023f380ad5d4cf2513464e15f80537d8b6a8`, `--squash` từ `62d4dd6a`, branch `fix/link-auditor-codespans-and-ci-ruff` đã xóa local & remote)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` Fast-Path (`Q1`–`Q2`, [biên bản quyết định](../decisions/2026-12-14_link_auditor_code_spans_and_ci_ruff_parity_grilling_resolution.md), `ADR-0061` receipt `4f877081`); `door-triage --logic-loc 30` (`PAVED_ROAD`, `post_impl_review_required: false`); `audit_pr_comments.py --pr 1091` Exit `0` (`CodeRabbit SKIPPED`); `verify-patch --preset ci` (`7/7 PASS`, Ruff `21.5ms`/`34.5ms`); `sanitize_review_diff.py` PASS.
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1091` MERGED (`6ccd023f`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-ai` `4.57s`, `ccba-harness` `18.66s`, `scripts` `17.76s`, `root-tests`: `681 passed, 1 skipped, 10 deselected in 22.25s`), Cổng 0.3 `PASS`, `pytest` (`53 passed in 4.79s`), `ruff check/format` (`All checks passed!`, `955 files already formatted`), `run_verify_harness.py` (`8 passed`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `origin/main` PASS (`git merge-base --is-ancestor 2777d007f360bceae30ba68201079135843c4a99^{commit} HEAD` = `0`, `compile_catalog.py --check` OK, `run_verify_harness.py` `8 passed in 0.33s`).**

---

## 1. Tổng Kết Thay Đổi — PR `#1091` (`Q1`–`Q2`)

| Hạng mục | Thành phần / File | Thay đổi chính | Kết quả kiểm chứng |
| :--- | :--- | :--- | :--- |
| **`Q1`: CommonMark Code-Span Stripper** | [link_auditor.py](../../../scripts/governance/link_auditor.py), [test_validate_docs.py](../../../scripts/tests/test_validate_docs.py) | Thay `re.sub` ở `extract_internal_links` bằng bộ quét tuyến tính chuẩn CommonMark `strip_inline_code_spans` ($O(N)$), hỗ trợ backtick fence độ dài bất kỳ; thêm `test_extract_internal_links_handles_multi_backtick_code_spans` (`wiki_health_linter.py` giữ nguyên) | `53 passed` (cùng suite `test_verify_patch.py`), `0` false-positive trên Hub |
| **`Q2`: CI Ruff Parity & SHA Sync** | [verifier.py](../../../packages/ccba-harness/src/ccba_harness/verifier.py), [test_verify_patch.py](../../../packages/ccba-harness/tests/test_verify_patch.py), [verify-ccba-harness/SKILL.md](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md) | Mở rộng `ruff check` & `ruff format --check` trong `_resolve_ci_preset_commands` (`--preset ci`) sang `packages/ scripts/ tests/`; cập nhật `covered_sha256` của `verifier.py` (`3f94aad3...`), giữ `sync_commit` `2777d007f360bceae30ba68201079135843c4a99` | `ruff check/format` `955` files OK, `verify-patch --preset ci` `7/7 PASS`, `run_verify_harness.py` `8 passed` |

---

## Lưu Trữ Phát Hành Trước Đó — Nâng Cấp `ccba-research` `v1.5.0`, Kiểm Định Tất Định `LinkAuditor` / `Maskara` & Ranh Giới Playwright (`PR #1088`)

### `feat(governance,maskara,skills)`: Chặn Liên Kết `.gitignore`, Bộ Lọc 2 Yếu Tố Maskara & Quy Chuẩn Proxy Sandbox

> **Pull Request Đã Hợp Nhất (`2026-12-14`):**
> - [#1088](https://github.com/vvChu/ccba-agent-platform/pull/1088) (`f13df24f6a43f0cf7a0247720f49e04e56b46a68`, `--squash` từ `3db2fedf`, branch `feat/ccba-research-hub-deterministic-gates` đã xóa local & remote)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q4`, [biên bản quyết định](../decisions/2026-12-14_ccba_research_hub_spoke_idop_grilling_resolution.md), `ADR-0061` receipt `4f877081`); Peer Plan Audit (`ab77a8fe` `APPROVE_WITH_CONDITIONS` `\$0.6214` $\to$ `08570f40` `APPROVE_PLAN` `\$0.3303`, `0` blocking); Post-Impl `code_review` (`7b7e85ce` `grok-4.7-build` `APPROVE_WITH_CONDITIONS` `0` blocking `2` advisory `\$0.5311` $\to$ `signoff_diff` `6a749541` `APPROVE` `\$0.2097` $\to$ `bd06d62c` `APPROVE` `\$0.3528`, Risk `1`, `0` blocking); `door-triage --require-post-impl-review --enforce-tradeoff-card` (`ONE_WAY_DOOR`, `AUTHZ_SECURITY` + `HUB_CONSTITUTION`, `tradeoff_card_valid: true`, `post_impl_review_evidence.valid: true`, `same_family: false`); `audit_pr_comments.py --pr 1088` Exit `0` (`CodeRabbit SKIPPED`); `verify-patch --preset ci` (`7/7 PASS`) & `--preset skill` (`4/4 PASS`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1088` MERGED (`f13df24f`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-maskara` `0.40s`, `scripts` `17.98s`, `root-tests`: `681 passed, 1 skipped, 10 deselected in 22.23s`), Cổng 0.3 `PASS`, `pytest` (`33 passed`), `run_verify_maskara.py` (`6 passed`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `origin/main` PASS (`git merge-base --is-ancestor 646cf2d7^{commit} HEAD` = `0`, `compile_catalog.py --check` OK, `run_verify_maskara.py` `6 passed in 0.06s`).**

---

## 1. Tổng Kết Thay Đổi — PR `#1088` (`Q1`–`Q4`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Chặn Liên Kết `.gitignore`** | [`link_auditor.py`](../../../scripts/governance/link_auditor.py#L46-L120), [`test_validate_docs.py`](../../../scripts/tests/test_validate_docs.py#L377-L468) | Thêm `_lexical_in_root` & `_find_gitignored_paths` chạy theo lô `git -C <root> check-ignore -z --stdin` (không `--no-index`, lọc `_GIT_ENV_STRIP`: `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, tách biệt exit `0`/`1`/non-worktree), chặn liên kết tới tệp untracked bị `.gitignore` và giữ ngoại lệ `git add -f`, `#...`, non-git fail-open. | `15 passed` (`0.07s`), `polluted_git_env` |
| **Bộ Lọc 2 Yếu Tố Maskara** | [`_scanner.py`](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py#L149-L236), [`test_secret_patterns.py`](../../../packages/ccba-maskara/tests/test_secret_patterns.py#L365-L386), [`verify-ccba-maskara/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md#L21-L54) | Thêm `_is_safe_auth_config_enum` (`_NON_SECRET_CONFIG_KEY_SUFFIXES` $\times$ exact `_SAFE_AUTH_CONFIG_ENUMS`) trong `is_safe_or_template`, kèm `4` negative tests assert `env-secret`, đồng bộ `covered_sha256` (`6836a54c...`) & neo dòng `_scanner.py:322-348` / `:498-509` (giữ `sync_commit` `646cf2d7`). | `6 passed` (`0.06s`), `18 passed` (`test_secret_patterns.py`) |
| **Nâng Cấp `ccba-research` `v1.5.0`** | [`ccba-research/SKILL.md`](../../../.agents/skills/ccba-research/SKILL.md#L7-L154) | Gỡ dòng lặp `#L159`, giữ `3,847 / 4,000` tokens (`check-ratchet` PASS), bổ sung rào chắn Pha 2 (xác nhận path thật & phiên bản `vongN`/`vN` cao nhất bằng `1` lượt `grep_search` trước `view_file`) và Pha 3 (cấm Markdown link tới path `.gitignore`, env var an toàn Maskara, exit check `validate_docs.py` + `maskara scan`). | `validate_skills.py --enforce-gpi`, `GPI = 16.50` |
| **Quy Chuẩn Proxy Playwright** | [`execution_runtime_guardrails.md`](../../../docs/rules/execution_runtime_guardrails.md#L88-L93), [`ccba-web-testing/SKILL.md`](../../../.agents/skills/ccba-web-testing/SKILL.md#L22-L61) | Bổ sung quy chuẩn Antigravity Linux Sandbox Egress Proxy + Playwright (`--cdp-url http://127.0.0.1:9222` / `storageState` cho HTTPS ngoài, headless nội bộ chỉ cho `127.0.0.1` HTTP) vào §15 và dẫn chiếu ở `ccba-web-testing` `v3.1.1`; giữ nguyên `session_learnings.md` (`10,228 B`) và tách `verify-idop` sang PR riêng tại `IDOP-CCBA-WAY`. | `wiki_health_linter.py` (`100%`), `8/8` CI |

---

## Lưu Trữ Phát Hành Trước Đó — Observability `max_turns_reached` & Auto-Synthesis (`PR #1086`)
### `feat(peer)`: Hiển Thị Lý Do `max_turns_reached` Và Cờ Chuyển Pha `[PEER-AUTO-SYNTHESIS]`

> **Pull Request Đã Hợp Nhất (`2026-12-14`):**
> - [#1086](https://github.com/vvChu/ccba-agent-platform/pull/1086) (`a6fd9f12375e2e9378737868de1313727889f5e6`, `--squash` từ `84ce7c7e`, branch `feat/peer-auto-synthesis-observability` đã xóa local & remote)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q2`, [biên bản quyết định](../decisions/2026-12-14_peer_auto_synthesis_observability_grilling_resolution.md) — chốt giữ nguyên `max_turns = 8/9` theo đo đạc `~/.grok/sessions/*/updates.jsonl` trên `10/10` phiên `code_review` & Turn 2 KV-cache `87%–96%`); `door-triage --enforce-tradeoff-card` (`PAVED_ROAD`, `status: ok`); `audit_pr_comments.py --pr 1086` Exit `0` (`CodeRabbit SKIPPED`); `verify-patch --preset ci` (`7/7 PASS`, `ruff`, `mypy`, `pytest`, `validate_skills`, `compile_catalog`, `sync_hub_adr_matrix`); `verify-patch --preset code` (`3/3 PASS`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1086` MERGED (`a6fd9f12`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-harness` `18.76s`, `root-tests`: `681 passed, 1 skipped, 10 deselected in 22.54s`), Cổng 0.3 `PASS`, peer `pytest` (`141 passed in 3.40s`), `run_verify_harness.py` (`8 passed in 0.34s`), Outside Checks 1 & 2 PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 2777d007^{commit} HEAD` = `0`, `compile_catalog.py --check` OK, `run_verify_harness.py` `8 passed in 0.32s`).**

---

## Tổng Kết Thay Đổi — PR `#1086` (`Q1`–`Q2`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **`cancellation_context.reason` & Prefix** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L563-L621) | Thêm `"[PEER-AUTO-SYNTHESIS]"` vào `_PROGRESS_LINE_PREFIXES` (`#L565`) để đi qua đủ 3 kênh MCP/stderr/log; thêm `format_liveness_state()` (`#L613-L621`, `621/650` LOC) gắn lý do khớp `^[a-z0-9_-]{1,40}$` trên sự kiện `turn_ended`. | `141 passed`, Outside Check 1 |
| **Liveness State Watchdog** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L136-L180) | Cập nhật `inspect_session_liveness()` gọi `format_liveness_state(evt)` (`639/650` LOC), trả về `turn_ended:cancelled(max_turns_reached)` thay vì `turn_ended:cancelled` trần mà vẫn giữ nguyên chữ ký tuple `(str \| None, float \| None)`. | `test_peer.py`, Outside Check 1 (`18505ee6`) |
| **Auto-Synthesis Transition Marker** | [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L485-L530) | Thêm `_emit_auto_synthesis_notice()` ngay trước khi nối Turn 2 trong `_dispatch_grok_candidate()` (`631/650` LOC), phát `[PEER-AUTO-SYNTHESIS] model=<...> sid=<sid8> reason=<...> -> turn2_synthesis` qua `_safe_write_stderr` + `append_live_progress_line` (tuân thủ single-writer `CCBA_PEER_MCP_MANAGED=1`). | `test_peer_review_hardening.py`, Outside Check 2 |
| **Unit Tests & Decision Log** | [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L1494-L1529), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py#L662-L751), [`index.md`](../index.md), [`log.md`](../log.md) | Bổ sung unit test cho lý do `max_turns_reached` / unsafe chars / `preamble_only_stop` và đường truyền MCP single-writer; lưu biên bản & kiểm chứng TRIHT `12/12` targets. | `verify-patch --preset ci` (`7/7`), `8/8` CI |

---

## Lưu Trữ Phát Hành Trước Đó — Follow-Up Hardening Cơ Chế Peer Review (`A1`–`A3`, `PR #1084`)
### `feat(ccba-harness)`: Gia Cố Cổng `door-triage --require-post-impl-review`, MCP Progress Single-Writer & Khóa Song Song Theo Worktree

> **Pull Request Đã Hợp Nhất (`2026-12-13`):**
> - [#1084](https://github.com/vvChu/ccba-agent-platform/pull/1084) (`ba491d4f45771f3d4bd0fef27085fc21df298d2e`, `--squash` từ `aa4b2241`, branch `feat/peer-review-followups-a1-a3` đã xóa local & remote)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q5`, [biên bản quyết định](../decisions/2026-12-13_peer_review_followups_a1_a3_grilling_resolution.md)); Peer Plan Audit (`5b824bc4` `grok-4.7-build` `REVISE_PLAN` `\$0.6984` $\to$ `db23bc30` `gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]` `APPROVE_PLAN` `\$0.1305`, `0` blocking); Post-Impl `code_review` (`76eccbcf` `grok-4.7-build` `APPROVE_WITH_CONDITIONS` `0` blocking `3` advisory `\$0.5986` $\to$ `0c3384c9` `signoff_diff` `grok-4.7-build` **`FINAL_ACCEPT`** `0` blocking `\$0.1940`); `door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --enforce-tradeoff-card` (`ONE_WAY_DOOR`, `PUBLIC_API_SEAM`, `post_impl_review_evidence.valid: true`, `same_family: false`); `audit_pr_comments.py --pr 1084` Exit `0` (`CodeRabbit SKIPPED`); `verify-patch --preset ci` (`7/7 PASS`, `mypy` `434` files, `ruff` `0` errors).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1084` MERGED (`ba491d4f`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-harness` `17.76s`, `root-tests`: `681 passed, 1 skipped, 10 deselected in 23.36s`), Cổng 0.3 `PASS`, targeted `pytest` (`165 passed`), `run_verify_harness.py` (`8 passed`), Outside Checks 1 & 2 PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 2777d007^{commit} HEAD` = `0`, `compile_catalog.py --check` OK, `run_verify_harness.py` `8 passed`).**

### Tổng Kết Thay Đổi — PR `#1084` (`A1`–`A3`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **`A1a` Fail-Closed `door-triage` Gate** | [`architecture.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py#L108-L275) | Giữ nguyên [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L435-L476) (`794/800` LOC); thêm `_is_explicit_public_visibility` & `_apply_implicit_post_impl_escalation` nâng `repo_visibility="private"` **trước** `_load_post_impl_evidence` khi truyền `--require-post-impl-review` mà không khai báo tường minh `"public"` (bao phủ `standalone ONE_WAY_DOOR` & `pre-live PAVED_ROAD`), gắn `post_impl_gate_skipped_reason` (`Exempt standalone PAVED_ROAD` ưu tiên trước `Explicit repo_visibility=public`). | `165 passed`, Outside Check 1, `8/8` CI |
| **`A1b` Canonical Exchange Path Warning** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py#L610-L650), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L372-L378), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L411-L428), [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L38-L143) | Thêm `warn_non_canonical_exchange_path` (non-blocking) khi repo có `.git` mà prompt/output đặt ngoài `.md/peer_exchange/`, thiếu đuôi `.md`, hoặc sai tiền tố (`prompt_*.md`/`*_prompt.md` & `_VERDICT_SCAN_PREFIXES`); cập nhật hướng dẫn MCP `_INSTRUCTIONS` / `_TOOLS`. | `test_a1b_...`, Outside Check 2 |
| **`A2` MCP Progress Single-Writer & 4 Tags** | [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L563-L606), [`_peer_progress.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_progress.py#L19-L631), [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L194-L205) | Chuyển `_PROGRESS_LINE_PREFIXES`, `is_progress_line`, `sanitize_progress_log_line` sang `_peer_failover_signals.py` (`606/650` LOC) & re-export tại `_peer_progress.py` (`631/650` LOC); thêm 4 prefix `PR #1080`, sanitize cả 3 kênh (`live_progress.log`, `[ccba-peer]` stderr, `notifications/progress`), đặt `CCBA_PEER_MCP_MANAGED=1` cho single-writer qua MCP parent (`from_mcp=True`). | `test_a2_...`, Outside Check 2 (`0` dup) |
| **`A3` Per-Worktree Lock & `.mirror.lock`** | [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L239-L366), [`_peer_sync.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_sync.py#L360-L377) | `_resolve_workspace_lock_key` khóa FIFO theo từng worktree `eff` (cho phép các linked worktrees chạy song song); `mirror_worktree_peer_artifacts` bọc copy + sync trong `FileMutexLock(.mirror.lock, timeout=10.0)` bên trong `try/except OSError` (fail-open). | `test_peer_mcp.py`, `test_a3_...` |
| **Tests & Skill Hash Sync** | [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py#L474-L565), [`test_peer_review_hardening.py`](../../../packages/ccba-harness/tests/test_peer_review_hardening.py#L369-L633), [`SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L19-L62) | Bổ sung bộ test `A1`–`A3` & concurrent worktree FIFO; cập nhật `verify-ccba-harness` `v1.0.9` (`sync_commit: 2777d007...` & `covered_sha256` `architecture.py`). | `verify-patch --preset ci` (`7/7`), `run_verify_harness.py` (`8 passed`) |

---

## Lưu Trữ Phát Hành Trước Đó — Bảo Toàn Tier-3 Session-Sticky Affinity Khi Tier 1–2 Cooldown (`PR #1075`)
### `fix(harness)`: Giữ Sticky Model Tier 3 Trong `apply_session_sticky_affinity` Khi Toàn Bộ Tier 1–2 Đang Cooldown

> **Pull Request Đã Hợp Nhất (`2026-12-13`):**
> - [#1075](https://github.com/vvChu/ccba-agent-platform/pull/1075) (`09a11e83`, `--squash --delete-branch` từ `33fcb95d`, branch `fix/peer-same-tier3-sticky-affinity` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (Q1–Q3 Fast-Path); `door-triage` (`PAVED_ROAD`, `cumulative_streak: 1`, `post_impl_review_required: false`); `audit_pr_comments.py --pr 1075` Exit `0` (`CodeRabbit SKIPPED`); `mypy` (`0` lỗi / `ccba-harness`); `ruff check` & `ruff format --check` (`0` lỗi); Outside Check CLI `--dry-run` 2 kịch bản (Tier 1–2 cooldown $\to$ sticky `gemini-4-hydrogen-xhigh`, gỡ cooldown `grok-4.7` $\to$ phục hồi `grok-4.7`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1075` MERGED (`09a11e83`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-harness` `17.31s`, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.33s`), Cổng 0.3 `PASS`, `pytest packages/ccba-harness/tests -k peer -q` (`215 passed`), `verify-patch --preset code --target packages/ccba-harness` (`4/4 PASS`, `18.12s`), `verify-patch --preset doc --target .md/peer_exchange/PEER_HANDSHAKE.md` (`1/1 PASS`, `52.3ms`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` sau merge OK.**

---

## 1. Tổng Kết Thay Đổi — PR `#1075`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Same-Tier-3 Sticky Affinity** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L475-L507) | Cập nhật `apply_session_sticky_affinity` (`647` LOC $< 650$): cho phép giữ sticky `parent_model` nhóm same-family (`gemini-*`) khi `is_same_family_model(candidates[0]) == True` (toàn bộ Tier 1–2 đang cooldown/bị lọc) và model có trong `candidates`; giữ nguyên tự phục hồi Tier 1–2 khi khả dụng và cấm sticky Tier 4 Local. | `215 passed`, `mypy`, Outside Check, `8/8` CI |
| **Unit & CLI Dry-Run Tests** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1255-L1308), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py#L652-L722) | Thêm `test_session_sticky_affinity_same_tier3_when_tier12_exhausted` (4 ca biên) và `test_peer_dispatch_dry_run_same_tier3_sticky_and_tier12_recovery` kiểm chứng `signoff_diff --resume --dry-run`. | `verify-patch --preset code` (`4/4`) |
| **Đồng bộ tài liệu vận hành** | [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L66) | Cập nhật mục `Session-Sticky Model Affinity khi --resume` làm rõ ranh giới giữ sticky Tier 3 khi Tier 1–2 cạn và tự phục hồi Tier 1–2 khi hết cooldown. | `verify-patch --preset doc` |

---

## Lưu Trữ Phát Hành Trước Đó — Bổ Sung Rule Redaction Cookie SharePoint `SPOIDCRL` (`PR #1074`)
### `feat(maskara)`: Mở Rộng Rule `sharepoint-auth-cookie` Nhận Diện & Che Giấu `SPOIDCRL` (Cùng `FedAuth`/`rtFa`)

> **Pull Request Đã Hợp Nhất (`2026-12-13`):**
> - [#1074](https://github.com/vvChu/ccba-agent-platform/pull/1074) (`7077f677`, `--squash` từ `83e0be33`, branch `feat/maskara-sharepoint-spoidcrl-cookie` đã xóa local & remote; hoàn thiện phần `SPOIDCRL` sau `FedAuth`/`rtFa` ở [PR #1062](https://github.com/vvChu/ccba-agent-platform/pull/1062) `11aeb631`)
>
> **Hồ Sơ Kiểm Toán:** `door-triage --enforce-tradeoff-card` (`ONE_WAY_DOOR`, `AUTHZ_SECURITY`, `Tradeoff Card` hợp lệ); `audit_pr_comments.py --repo vvChu/ccba-agent-platform --pr 1074` Exit `0` (`CodeRabbit SKIPPED`); `sanitize_review_diff.py --check` (`PASS`); `compile_catalog.py --check` (`OK`); `mypy` (`OK`, `0` lỗi); `validate_skills.py --enforce-gpi` (`OK`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1074` MERGED (`7077f677`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-maskara` `0.35s`, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.69s`), Cổng 0.3 `PASS`, `pytest packages/ccba-maskara/tests/ -q` (`30 passed`), `run_verify_maskara.py` (`6 passed`), `verify-patch --preset ci` (`7/7 PASS`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 646cf2d7^{commit} HEAD` = `0`, `compile_catalog.py --check` OK).**

---

## 1. Tổng Kết Thay Đổi — PR `#1074`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Mở rộng rule `sharepoint-auth-cookie`** | [`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py#L89-L95) | Bổ sung `SPOIDCRL` vào pattern `(?:FedAuth\|rtFa\|SPOIDCRL)` và tên rule `"SharePoint auth cookie (FedAuth/rtFa/SPOIDCRL)"` trong `REGEX_PATTERNS`, kế thừa trực tiếp `_VALUE_GROUP_RULE_IDS`, `is_safe_or_template`, `3` redaction dialects (`maskara`, `bracket_suffix`, `bracket_prefix`) và `_miner_catalog._redact_sensitive_fallback` (Seam `maskara_scanner.v1`). | `pytest`, `run_verify_maskara.py`, `8/8` CI |
| **Unit Tests & Provenance** | [`test_secret_patterns.py`](../../../packages/ccba-maskara/tests/test_secret_patterns.py#L288-L353), [`verify-ccba-maskara/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md#L25) | Bổ sung ca kiểm thử `SPOIDCRL` kết hợp `FedAuth`/`rtFa` trên `Cookie:`, `Set-Cookie`, YAML/JSON (`(?i)`), Playwright `storageState` (1 dòng & nhiều dòng), đủ `3` dialects và các ca loại trừ văn xuôi/dấu lược/giá trị ngắn/template/placeholder; cập nhật LF SHA-256 `covered_sha256` cho `_rules.py`. | `30 passed`, `6 passed`, `validate_skills.py` |

---

## Lưu Trữ Phát Hành Trước Đó — Làm Rõ Điều Kiện Reload MCP `peer-mcp` (`PR #1072`)
### `docs(peer)`: Làm Rõ Yêu Cầu Reload/Restart MCP Khi Sửa `peer_mcp.py` & Helper Import Trực Tiếp

> **Pull Request Đã Hợp Nhất (`2026-12-12`):**
> - [#1072](https://github.com/vvChu/ccba-agent-platform/pull/1072) (`fbbc9dfb`, `--squash --delete-branch` từ `3d0b0c5d`, branch `docs/clarify-peer-mcp-restart-note` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage` (`TWO_WAY_DOOR`, `0` logic LOC); Live MCP `audit_direct` (`ccba-peer` `PID 641616`, session `ffcf7b0a-0590-4ec1-abfc-03faf86d3b08`, **`APPROVE`**, `risk_score: 1`, `blocking: 0`, `gemini-4-neon-xhigh`, `$0.0343`, `36.18s`, `6` dòng `[mcp:peer_dispatch]` ghi nhận thực tế trong `live_progress.log` và biên bản `grok_smoke_peer_mcp_reload.md`); `audit_pr_comments.py --pr 1072` Exit `0` (`CodeRabbit SKIPPED`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1072` MERGED (`fbbc9dfb`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-harness` `17.56s`, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.32s`), Cổng 0.3 `PASS`, `verify-patch --preset doc --target .md/peer_exchange/PEER_HANDSHAKE.md` (`1/1 PASS`, `38.5ms`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` sau merge OK.**

---

## 1. Tổng Kết Thay Đổi — PR `#1072`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Cập nhật ghi chú reload MCP** | [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L68) | Làm rõ ranh giới hai tiến trình của `ccba-harness peer-mcp`: subprocess `python -m ccba_harness peer-*` tự nạp mã mới trên đĩa theo từng lệnh gọi, còn việc reload/restart MCP server là bắt buộc khi đổi tool schema **hoặc** sửa mã tiến trình cha `peer_mcp.py` (và các helper nó import trực tiếp như `_peer_progress.py` / `_peer_sync.py`). | `verify-patch`, live MCP `audit_direct`, `8/8` CI |

---

## Lưu Trữ Phát Hành Trước Đó — Lan Truyền `SIGTERM` (`COND-05`), Tách Helper `peer.py` & Đồng Bộ Guardrails (`PR #1069`)
### `fix(harness)`: Lan Truyền `SIGTERM` Xuống Nhóm `grok` Con, Giải Phóng LOC `peer.py` & Đồng Bộ `execution_coordination_guardrails.md`

> **Pull Request Đã Hợp Nhất (`2026-12-12`):**
> - [#1069](https://github.com/vvChu/ccba-agent-platform/pull/1069) (`7e4b8cd8`, `--squash --delete-branch` từ `958f7619`, branch `fix/hub-debt-cond05-sigterm-guardrails-sync` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage --enforce-tradeoff-card --require-post-impl-review` (`ONE_WAY_DOOR`, `HUB_CONSTITUTION`, `Tradeoff Card` hợp lệ); Peer Plan Audit Pass 2 (`926fe07b`, `APPROVE_PLAN`, `risk_score: 1`, `blocking: 0`); Post-Impl `code_review` (`34f2b0e0`, `FINAL_ACCEPT`, `risk_score: 1`, `blocking: 0`, `gemini-4-hydrogen-xhigh`); `audit_pr_comments.py 1069` Exit `0` (`CodeRabbit SKIPPED`); `sanitize_review_diff.py --check` (`PASS`); `compile_catalog.py --check` (`OK`); `mypy` (`0` lỗi / `433` files); `validate_skills.py --enforce-gpi` (`OK`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1069` MERGED (`7e4b8cd8`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-harness` `16.81s`, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.52s`), Cổng 0.3 `PASS`, `pytest packages/ccba-harness/tests/test_peer*.py tests/test_agent_execution_guardrails.py` (`217 passed in 5.70s`, gồm 4 Outside Check real-OS `SIGTERM`/`killpg`), `verify-patch --preset code` (`3/3 PASS`), `verify-patch --preset ci` (`7/7 PASS`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` sau merge OK.**

---

## 1. Tổng Kết Thay Đổi — PR `#1069`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Xử lý `COND-05` (`SIGTERM`)** | [`_peer_progress.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_progress.py#L71-L265), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L372-L389), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L399-L436), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L515-L530), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L401-L418) | Thêm lock-free `_ACTIVE_PROCS`, `peer_sigterm_guard` (main thread, reset `_SHUTDOWN_EVENT` ở cả entry/exit ngoài cùng), `track_active_grok_proc_spawn` (defer `SIGTERM` suốt `Popen`), `_safe_get_pgid` (chụp `pgid` + fallback `killpg(pid, 0)`), `_is_proc_alive` (`waitpid(WNOHANG)`), và `_terminate_targets` (`grace_timeout=0.5s` $\to$ `SIGKILL` trước timer `2.0s` của `peer_mcp`), exit `143` và cắt failover/auto-synthesis/rglob/sync khi shutdown. | `217 passed`, `mypy`, `8/8` CI |
| **Tách helper `peer.py` (`648 -> 614 LOC`)** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py#L57-L103), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L55-L60) | Chuyển `atomic_write_bytes`, `atomic_write_text`, `safe_read_and_hash` sang module lá `_peer_refusal_guard.py` (`354 LOC`) kèm PEP-484 `as` re-exports tại `peer.py` (giữ nguyên `peer.__all__` và toàn bộ module `< 650 LOC`). | `pytest`, `mypy`, `verify-patch` |
| **Đồng bộ Guardrails & Tests** | [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L144-L152), [`test_peer_progress.py`](../../../packages/ccba-harness/tests/test_peer_progress.py#L315-L540) | Đồng bộ `signoff_diff` `<= 4t`, `MODEL_REFUSAL` toàn cục `<model>` Strike-1/`1800s`, `[TURN BUDGET]`/`[SIGNOFF BUDGET]`, `[WARN-WORKSPACE-ESCAPE]`, `[WARN-FORK-CHAIN-BLOAT]`, 3 kênh progress, `COND-05` `SIGTERM` (`23,196 B <= 24,576 B`); thêm unit tests + 4 Outside Check real-OS `SIGTERM`/`killpg`. | `217 passed`, `12/12` TRIHT |

---

## Lưu Trữ Phát Hành Trước Đó — Nhận Diện & Che Giấu Cookie Phiên SharePoint (`PR #1062`)
### `feat(maskara)`: Bổ Sung Rule `sharepoint-auth-cookie` (`FedAuth`/`rtFa`) Vào `ccba-maskara`

> **Pull Request Đã Hợp Nhất (`2026-12-12`):**
> - [#1062](https://github.com/vvChu/ccba-agent-platform/pull/1062) (`11aeb631`, `--squash` từ `687b1e2b`, branch `feat/maskara-sharepoint-cookies` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage --enforce-tradeoff-card` (`ONE_WAY_DOOR`, `AUTHZ_SECURITY`, streak `6`, `Tradeoff Card` hợp lệ); `audit_pr_comments.py --pr 1062` Exit `0` (`CodeRabbit SKIPPED`); `sanitize_review_diff.py --check` (`PASS`); `compile_catalog.py --check` (`OK`); `check_dependency_contracts.py` (`OK`, 580 files); `mypy` (`OK`, 7 source files); `validate_skills.py --enforce-gpi` (`OK`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1062` MERGED (`11aeb631`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` targets: `ccba-maskara` `0.30s`, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.85s`), Cổng 0.3 `PASS`, `pytest packages/ccba-maskara/tests -q` (`30 passed`), `run_verify_maskara.py` (`6 passed`), `verify-patch --preset code --target packages/ccba-maskara` (`4/4 passed`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 646cf2d7^{commit} HEAD` = `0`, `compile_catalog.py --check` OK).**

---

## 1. Tổng Kết Thay Đổi — PR `#1062`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Rule `sharepoint-auth-cookie`** | [`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py#L89-L95) | Bổ sung rule `sharepoint-auth-cookie` (`severity: critical`) vào `REGEX_PATTERNS` phát hiện giá trị cookie `FedAuth` và `rtFa` ($\ge 16$ ký tự) trên HTTP headers, JSON/YAML và Playwright `storageState` (1 dòng & nhiều dòng), giữ nguyên `PII_REGEX_PATTERNS`. | `pytest`, `run_verify_maskara.py`, `8/8` CI |
| **Value-Group Redaction & Fallback** | [`_scanner.py`](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py#L30-L50), [`_miner_catalog.py`](../../../packages/ccba-harness/src/ccba_harness/evals/_miner_catalog.py#L291) | Đưa `sharepoint-auth-cookie` vào `_VALUE_GROUP_RULE_IDS` (trích `group(1)` giữ prefix cookie và qua `is_safe_or_template`), hỗ trợ đủ 3 dialects (`maskara`, `bracket_suffix`, `bracket_prefix`) và đồng bộ `_redact_sensitive_fallback`. | `pytest`, `mypy`, `ruff` |
| **Unit Tests & Provenance** | [`test_secret_patterns.py`](../../../packages/ccba-maskara/tests/test_secret_patterns.py#L288-L331), [`verify-ccba-maskara/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md#L21-L26) | Thêm 2 ca kiểm thử (`test_sharepoint_auth_cookie_detection_and_redaction`, `test_sharepoint_auth_cookie_safe_and_prose_exclusions`) và cập nhật LF SHA-256 `covered_sha256` cho `_scanner.py`, `_rules.py`. | `30 passed`, `6 passed`, `validate_skills.py` |

---

## Lưu Trữ Phát Hành Trước Đó — Sửa Lỗi Build Non-Editable Wheel `ccba-ooxml` (`PR #1059`)
### `fix(ooxml)`: Gỡ `[tool.hatch.build.targets.wheel.force-include]` Trùng Lặp & Bổ Sung `[tool.uv] cache-keys`

> **Pull Request Đã Hợp Nhất (`2026-12-12`):**
> - [#1059](https://github.com/vvChu/ccba-agent-platform/pull/1059) (`047b9363`, `--squash --delete-branch` từ `ea9dd915`, branch `fix/ooxml-remove-duplicate-force-include` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage --enforce-tradeoff-card` (`ONE_WAY_DOOR`, `DEPENDENCY_LICENSE`, `Tradeoff Card` hợp lệ); `audit_pr_comments.py --pr 1059` Exit `0` (`CodeRabbit SKIPPED`); `sanitize_review_diff.py --check` (`PASS`); `compile_catalog.py --check` (`OK`); `check_dependency_contracts.py` (`OK`, 580 files); `mypy packages/ccba-ooxml/src --follow-imports=silent` (`OK`, 69 files).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1059` MERGED (`047b9363`), `uv build --wheel` (`122` entries duy nhất, `7` templates, `42` schemas `.xsd`), `uv pip install --no-deps` vào venv tạm (`exit 0`), `uv tree --package ccba-ooxml --depth 0` (`exit 0`), `pytest packages/ccba-ooxml/tests -q` (`120 passed, 1 deselected`), `verify-patch --preset code` (`3/3 passed`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages, `root-tests`: `672 passed, 1 skipped, 10 deselected in 31.14s`), Cổng 0.3 `PASS`, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` sau merge OK.**

---

## 1. Tổng Kết Thay Đổi — PR `#1059`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Build Config & Cache Keys** | [`pyproject.toml`](../../../packages/ccba-ooxml/pyproject.toml#L29-L38) | Gỡ bảng `[tool.hatch.build.targets.wheel.force-include]` trùng lặp với `packages = ["src/ccba_ooxml"]` gây lỗi `ValueError: A second file is being added to the wheel archive at the same path: ccba_ooxml/templates/comments.xml`; bổ sung `[tool.uv] cache-keys` cho `pyproject.toml`, `src/ccba_ooxml/**/*.py`, `src/ccba_ooxml/templates/**/*`, và `src/ccba_ooxml/schemas/**/*.xsd` để tránh stale non-editable wheel cache. | `uv build --wheel`, `uv pip install --no-deps`, `pytest`, `8/8` CI |

---

## Lưu Trữ Phát Hành Trước Đó — Hardening Cơ Chế Peer Review & Post-Impl Door-Triage (`PR #1056`)
### `feat(harness)`: Chống Stale Verdict By-Pass (`A2`), Profile-Scoped Refusal Guard (`C1`) & Cảnh Báo Timestamp Tương Lai (`B1`)

> **Pull Request Đã Hợp Nhất (`2026-12-12`):**
> - [#1056](https://github.com/vvChu/ccba-agent-platform/pull/1056) (`740c8cd9`, `--squash --delete-branch` từ `ca353089` + `7a25eea0`, branch `feat/peer-review-hardening` đã xóa, `Peer-Reviewed-By: claude-opus-5-5-high session=d065956c-8c90-4b88-bc84-789dab169bca`)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q4`, Scope `A2 + C1 + B1`); Peer Plan Audit 3 vòng (`gemini-4-carbon-high`, Pass 3 `a371afc2` **`APPROVE_PLAN`**, `0` blocking); Post-Impl cross-family `code_review` + `signoff_diff` 3 vòng (`claude-opus-5-5-high`, Pass 3 `d065956c-8c90-4b88-bc84-789dab169bca` **`APPROVE`**, `0` blocking); `door-triage --enforce-tradeoff-card --require-post-impl-review` (`ONE_WAY_DOOR`, `Tradeoff Card` & `post_impl_review_evidence` hợp lệ); `audit_pr_comments.py --pr 1056` Exit `0` (`CodeRabbit SKIPPED`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1056` MERGED (`740c8cd9`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.33s`), Cổng 0.3 `PASS`, `verify-patch --preset ci` (`7/7`), `run_verify_harness.py` (`8/8`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 3dabd98d^{commit} HEAD` = `0`, `test_verification_harness_dogfood.py` `20 passed in 0.50s`, `compile_catalog.py --check` OK).**

---

## 1. Tổng Kết Thay Đổi — PR `#1056`

| Nhóm | Thành Phần Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **A2 — Post-Impl Freshness & SHA-256 Binding** | [`_door_evidence.py`](../../../packages/ccba-harness/src/ccba_harness/_door_evidence.py), [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py), [`architecture.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py), [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py), [`test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py), [`test_agent_envelope.py`](../../../packages/ccba-harness/tests/test_agent_envelope.py) | Gắn `reviewed_files_sha256` trên `PeerVerdictBlock`/`PeerConsensusReport` (`extra="ignore"`, bảo toàn `PeerVerdictTelemetry` `extra="forbid"`, phân biệt `{}` vs `None`, sentinel `__DELETED__`); fail-closed freshness trên git (`--untracked-files=all`, porcelain `-z` cho `R`/`C`, `dirty_mtimes`, `clean_commit_epochs` kể cả với `--since-ref`, fail-closed khi `git status` lỗi). | `test_door_policy.py`, `test_agent_envelope.py`, outside check trên Spoke |
| **C1 — Profile-Scoped Refusal Guard** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py), [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py), [`test_peer_dedup_and_refusal.py`](../../../packages/ccba-harness/tests/test_peer_dedup_and_refusal.py), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py) | Cô lập refusal strikes & cooldowns theo `<model>::<canonical_profile>` để `audit_plan` không xóa nhầm strike của `code_review`; giữ cooldown `QUOTA_EXHAUSTED` ở mức toàn cục theo `max(expires_at)` và nối dây `--dry-run`. | `test_peer_dedup_and_refusal.py`, `test_peer_failover.py` |
| **B1 — Future Timestamp & Docs** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py), [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md), [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L19-L62) | Phát `[WARN-PROMPT-FUTURE-TIMESTAMP]` khi timestamp prompt vượt >60s trên live dispatch & `--dry-run` (tương thích Python 3.10 `Z`/`z`); cập nhật hướng dẫn thứ tự gate/triage tag và đồng bộ `verify-ccba-harness v1.0.8` (`sync_commit: 3dabd98d` + `covered_sha256`). | `validate_docs.py`, `run_verify_harness.py` (`8/8`), `8/8` CI |

---

## Lưu Trữ Phát Hành Trước Đó — Đồng Bộ Trạng Thái Decision Ledgers Đã Hoàn Tất (`PR #1053`)
### `docs(knowledge)`: Đóng Trạng Thái Stale Cho Decision Ledgers `2026-11-30` & `2026-11-24` + Đồng Bộ `index.md`

> **Pull Request Đã Hợp Nhất (`2026-12-11`):**
> - [#1053](https://github.com/vvChu/ccba-agent-platform/pull/1053) (`b4776d59`, `--squash --delete-branch` từ commit `c0cadd55`, branch `docs/close-stale-decision-ledgers` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage --logic-loc 5` (`TWO_WAY_DOOR`, `Categories: NONE`, `Streak: 0`, `Sampled: False`); `verify-patch --preset doc` (`3/3 PASS`); `validate_docs.py --changed` (`exit 0`); `verify-patch --preset ci` (`7/7 PASSED`); `audit_pr_comments.py --pr 1053` (`exit 0`, `CodeRabbit SKIPPED`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1053` MERGED (`b4776d59`), TRIHT Cổng 0.1 `PASS`, Cổng 0.2 (`12/12` packages, `root-tests`: `672 passed, 1 skipped, 10 deselected in 32.12s`), Cổng 0.3 `PASS`, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `compile_catalog.py --check` OK.**

---

## 1. Tổng Kết Thay Đổi — PR `#1053`

| Thành Phần | Tệp Thay Đổi | Nội Dung Cập Nhật | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Ledger Telemetry & Eval Hardening** | [`2026-11-30_skill_usage_effectiveness_and_telemetry_hardening_grilling_resolution.md`](../decisions/2026-11-30_skill_usage_effectiveness_and_telemetry_hardening_grilling_resolution.md#L3) | Chuyển trạng thái `[AWAITING_PROCEED ...]` $\to$ `[COMPLETED — PR #952 (d76b464f), PR #953 (394c2b25), PR #955 (3c1ee05a), PR #956 (9d68c746) & Spoke PR #316-#317 MERGED]`. | `verify-patch --preset doc`, `validate_docs.py` |
| **2. Ledger Peer Collaboration `v2.6`** | [`2026-11-24_peer_collaboration_v26_grilling_resolution.md`](../decisions/2026-11-24_peer_collaboration_v26_grilling_resolution.md#L3) | Chuyển trạng thái `PR-1 MERGED (#902) — PR-2 IN_PROGRESS` $\to$ `COMPLETED — PR-1 (#902 @ e07cf8c4) & PR-2 (#903 @ fd4a52dd) MERGED`. | `verify-patch --preset doc`, `validate_docs.py` |
| **3. Mục Lục Tri Thức Hub** | [`index.md`](../index.md#L52-L59) | Đồng bộ trạng thái `COMPLETED` cho 3 mục `2026-11-30`, `2026-11-26` (`PR #919/#920/#922`, Issue `#910 CLOSED`) và `2026-11-24` khớp thực tế trên `main`. | `verify-patch --preset ci`, `8/8` CI PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Base-Ancestor Invariant Chặn `UNVERIFIABLE_SYNC_COMMIT` (`PR #1044`)
### `fix(harness,governance)`: Neo `sync_commit` Trên `origin/main` & Kiểm Định Dangling ODB Sau `--squash`

> **Pull Request Đã Hợp Nhất (`2026-12-11`):**
> - [#1044](https://github.com/vvChu/ccba-agent-platform/pull/1044) (`edda0929`, `--squash --delete-branch` từ commit `c107a4aa`, branch `fix/sync-commit-base-ancestor-invariant` đã xóa, `Peer-Reviewed-By: gemini-4-hydrogen-xhigh session=4537c105-94c5-4e61-9688-2fe0f9fb247b`)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`); ADR-0061 Audit Receipt (`compile_catalog.py --query check_harness_git_provenance`, `index_sha256: 4f877081...`); Peer Plan Audit 2 vòng (`grok-4.7`, Pass 1 `a265b54d` `REVISE_PLAN` $\to$ Pass 2 `dcc696df` **`APPROVE_PLAN`**, `8/8` `[ADOPT_AS_IS]`, Risk `2`, `0` blocking); Post-Impl `code_review` (`4537c105`, **`APPROVE`**, Risk `2`, `0` blocking); `door-triage` (`ONE_WAY_DOOR`, `Tradeoff Card` hợp lệ, `TOTAL_LOC=238`); `audit_pr_comments.py` Exit `0` (`CodeRabbit SKIPPED`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1044` MERGED (`edda0929`), `verify-patch --preset ci` (`7/7`), `verify-patch --preset skill` (`4/4`), `run_verify_harness.py` (`8/8`), TRIHT `12/12` packages + `root-tests` (`671 passed`), Semantic Mutation Proof (`MUTATED EXIT CODE: 1`, `3 failed`), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE trên `main` PASS (`git merge-base --is-ancestor 68223133^{commit} HEAD` = `0`, `test_verification_harness_dogfood.py` `20 passed`, `compile_catalog.py --check` OK).**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1044`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Provenance Seam (`HEAD` Ancestry)** | [`verifier.py`](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L674-L680), [`test_verify_patch.py`](../../../packages/ccba-harness/tests/test_verify_patch.py#L506-L552) | Đổi `git cat-file -e` $\to$ `git merge-base --is-ancestor -- <sync_commit>^{commit} HEAD` kèm `env=_git_clean_env()` (`772/800` LOC), diệt xanh giả từ dangling commit trong ODB sau `--squash` mà vẫn giữ nguyên chữ ký Public Deep Seam. | `test_verify_patch.py`, Mutation Proof (`exit 1`) |
| **2. Hub Base-Ref Gate & Outside-Check** | [`test_verification_harness_dogfood.py`](../../../tests/governance/test_verification_harness_dogfood.py#L190-L350) | Thêm `_resolve_base_branch_ref()` (duyệt `GITHUB_BASE_REF`, `origin/HEAD`, `origin/main`, `origin/master` qua `rev-parse --verify --quiet --end-of-options`, fail-closed trên `GITHUB_ACTIONS=true`), khóa mọi `verify-ccba-*/SKILL.md` có `sync_commit` là tổ tiên `origin/<base>`, và test `--squash` + `git clone --no-local`. | `20 passed` trên `main`, `8/8` CI PASS |
| **3. Skills, Contracts, Evals & KB** | [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L19-L62), [`ccba-create-verification-skill/SKILL.md`](../../../.agents/skills/ccba-create-verification-skill/SKILL.md#L146-L176), [`maintain_drift_guide.md`](../../../.agents/skills/ccba-create-verification-skill/references/maintain_drift_guide.md#L33-L34), [`ccba-release-feature/SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md#L86-L90), [`release_scripts_and_recovery.md`](../../../.agents/skills/ccba-release-feature/references/release_scripts_and_recovery.md#L118-L121), [`test_ccba_release_feature_contracts.py`](../../../tests/governance/test_ccba_release_feature_contracts.py#L35-L37), [`eval_release_feature.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_release_feature.json#L81-L96), [`2026-12-11_sync_commit_base_ancestor_invariant_grilling_resolution.md`](../decisions/2026-12-11_sync_commit_base_ancestor_invariant_grilling_resolution.md) | Nâng `verify-ccba-harness v1.0.6` (`68223133` + `covered_sha256` `verifier.py`); đồng bộ Mode 1/2 & Drift Guide neo `origin/main`; gỡ ngoại lệ cũ cấm `--squash` trong `ccba-release-feature` kèm hậu kiểm `merge-base --is-ancestor`; biên dịch `3w`. | `verify-patch --preset skill` (`4/4`), `validate_docs.py` & `wiki_health_linter.py` (`0`) |

---

## Lưu Trữ Phát Hành Trước Đó — Consecutive `MODEL_REFUSAL` Guard & Ephemeral Turn-Budget Trailer (`PR #1036`)
### `feat(ccba-harness)`: Chống Vòng Lặp Refusal Liên Tiếp Trên `:8045` & Giảm Auto-Synthesis Bảo Toàn KV-Cache

> **Pull Request Đã Hợp Nhất (`2026-12-08`):**
> - [#1036](https://github.com/vvChu/ccba-agent-platform/pull/1036) (`452ecd54`, `--merge` gồm `b87ba5d1` + `2b5d7ac4`, branch `feat/peer-refusal-guard-and-turn-budget` đã xóa, `Peer-Reviewed-By: grok session=b01c628c-0256-428c-8c41-33934ee67a59`)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`); ADR-0061 Audit Receipt (`compile_catalog.py` `NO_MATCH`, `index_sha256: 4f877081...`); Peer Plan Audit 3 vòng (`e08a9080` `REVISE_PLAN` $\to$ `48d66fae` `APPROVE_WITH_CONDITIONS` $\to$ `0da727f4` **`APPROVE_PLAN`**, `COND-01..05` & `COND-P2-01..02` `100%` `[ADOPT_AS_IS]`, Risk `1`, `0` blocking); Post-Impl `code_review` (`b01c628c`, **`APPROVE`**, Risk `1`, `0` blocking).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1036` MERGED (`452ecd54`), `897 passed, 6 skipped, 81 deselected` (`packages/ccba-harness/tests` + `test_agent_execution_guardrails.py`), `verify-patch --preset ci` (`7/7`) & `peer-gate` (`8/8`) PASS, `_peer_failover.py` (`647 < 650` LOC) & `peer.py` (`635 < 650` LOC), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE Outside Check PASS (`resolve_refusal_strikes_path()` $\to$ `~/.grok/.ccba_refusal_strikes.json`).**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1036`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Consecutive `MODEL_REFUSAL` Guard (Part A)** | [`_peer_refusal_guard.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_refusal_guard.py), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py), [`test_peer_dedup_and_refusal.py`](../../../packages/ccba-harness/tests/test_peer_dedup_and_refusal.py#L474-L598), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L2185-L2203) | Tách leaf module `_peer_refusal_guard.py` (`143` LOC) theo dõi strike `MODEL_REFUSAL` (`2` strikes / `1800s` $\to$ cooldown `900s` qua `record_quota_cooldown(..., ttl_override=900.0)` rồi reset strike); strike 1 vẫn failover không cooldown; `clear_model_refusals()` xóa strike khi thành công; nhả `strikes_lock` trước khi gọi `cooldown_fn`; khóa `CCBA_PEER_COOLDOWN_TTL <= 0` / `eff_ttl <= 0` không ghi đè cooldown cũ; giữ `_peer_failover.py` ở `647 < 650` LOC và cô lập `resolve_refusal_strikes_path()` dưới `PYTEST_CURRENT_TEST`. | `test_peer_dedup_and_refusal.py` (`11` tests), `test_peer_failover.py` (`26` tests), Post-Merge live check PASS |
| **2. Ephemeral `[TURN BUDGET]` Trailer (Part B)** | [`_peer_profiles.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_profiles.py#L126-L152), [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L305-L329), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L480-L505), [`test_peer_profiles_routing.py`](../../../packages/ccba-harness/tests/test_peer_profiles_routing.py#L461-L480), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L2305-L2358) | Gỡ hứa hẹn `Explore-Then-Synthesize` khỏi `BOUNDED_TOOL_BUDGET_PROMPT`, giữ nguyên `AUDIT_BASE_SYSTEM_PROMPT` / `CODE_REVIEW_SYSTEM_PROMPT` tĩnh để bảo toàn KV-cache `--resume` / `--fork-session`; thêm `inject_turn_budget_guidance()` (`tool_cap = 25 if max_turns <= 10 else explore_cap * 4`) và `prepare_effective_prompt_file()` gắn `[TURN BUDGET]` qua user-turn temp file cho các profile bật tools + `max_turns >= 3`, tự xóa trong `finally:`. `peer.py` giữ `635 < 650` LOC. | `test_peer.py` (`54` tests), `test_peer_profiles_routing.py` (`9` tests) & `8/8` CI PASS |
| **3. Docs, Rules & Decision Ledger** | [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md#L69), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L153-L155), [`2026-12-08_peer_refusal_guard_and_turn_budget_grilling_resolution.md`](../decisions/2026-12-08_peer_refusal_guard_and_turn_budget_grilling_resolution.md) | Cập nhật tài liệu vận hành `MODEL_REFUSAL` strike guard (`CCBA_PEER_REFUSAL_*`), trailer `[TURN BUDGET]`, và chốt biên bản Grilling + Triage §20.3 (`7/7` `[ADOPT_AS_IS]`), không sửa `door_policy.py` hay `~/.grok/config.toml`. | `verify-patch --preset ci` (`7/7`) & `peer-gate` (`8/8`) PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Vá Lỗ Hổng Synthetic Timestamp (`PR #1034`)
### `fix(ccba-harness)`: Loại Bỏ Synthetic Timestamp Fallback & Đóng Dấu UTC Thực Lúc Ghi Biên Bản

> **Pull Request Đã Hợp Nhất (`2026-12-08`):**
> - [#1034](https://github.com/vvChu/ccba-agent-platform/pull/1034) (`2c2d0226`, `--merge`, branch `fix/peer-synthetic-timestamp` @ `174d133f` đã xóa, `Peer-Reviewed-By: grok session=1a0499d2-dc7e-44b3-8d30-42a768634043`)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` (`Q1`–`Q3`); Peer Plan Pass 1 (`f6d005f3`, `APPROVE_WITH_CONDITIONS`, `COND-01..03` `100%` `[ADOPT_AS_IS]`) $\to$ Pass 2 (`c185a8d7`, **`APPROVE_PLAN`**, `0` blocking); Post-Impl `code_review` (`1a0499d2`, **`APPROVE`**, Risk `1`, `0` blocking); `door-triage` (`ONE_WAY_DOOR` `PUBLIC_API_SEAM`, `Tradeoff Card` hợp lệ) Exit `0`; `audit_pr_comments.py` Exit `0` (`CodeRabbit SKIPPED`).
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1034` MERGED (`2c2d0226`), `217/217` peer/door_policy/effectiveness tests PASS, `verify-patch --preset ci` (`7/7`) & `peer-gate` (`8/8`) PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE Outside Checks PASS (`verify_post_impl_review_evidence` `since_epoch=now-60` $\to$ `valid: False`; `audit_peer_effectiveness.py` loại sạch `4` biên bản lịch sử & `2` gate files).**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1034`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Schema & Read-Time Parser** | [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py#L79-L87), [`_peer_frontmatter.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L218-L255), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L2219-L2302) | Thêm `_sanitize_optional_timestamp` (chuẩn hóa `datetime`/`date` YAML sang `.isoformat()`, chuỗi rỗng về `None`); đổi `PeerPromptEnvelope.timestamp` sang `str \| None = None` kèm validator cho cả `PeerPromptEnvelope` & `PeerVerdictBlock`; gỡ `datetime.now()` lúc đọc khỏi `_normalize_envelope_frontmatter`. | `test_peer.py` (`53` tests), `mypy` (`0` issues) & `8/8` CI PASS |
| **2. Write-Time UTC Stamping** | [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L222-L231), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L788-L790), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L215-L229), [`peer_gate.py`](../../../packages/ccba-harness/src/ccba_harness/peer_gate.py#L732-L741), [`test_peer_co_review.py`](../../../packages/ccba-harness/tests/test_peer_co_review.py#L399-L407) | Đóng dấu UTC thực tế lúc ghi tại `publish_peer_message`, `_attach_verdict_lineage` (ghi đè giá trị thiếu/sai), `render_consensus_report_markdown` (`"timestamp": report.created_at`, `45 <= 50` dòng), và `write_verdict_file` (`timestamp=result.timestamp`). | `test_peer_co_review.py`, `peer-gate` (`8/8`) & `8/8` CI PASS |
| **3. Fail-Closed `door_policy` & Effectiveness Audit** | [`audit_peer_effectiveness.py`](../../../scripts/governance/audit_peer_effectiveness.py#L329-L333), [`test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py#L394-L416), [`test_audit_peer_effectiveness.py`](../../../scripts/tests/test_audit_peer_effectiveness.py#L428-L475) | Giữ nguyên `door_policy.py` bảo toàn `verify-ccba-harness` provenance; loại bỏ `GATE_PASS`/`GATE_FAIL` trong `_collect_verdict_records` (`COND-01`); xác minh `verify_post_impl_review_evidence` từ chối fail-closed cặp thiếu `timestamp` và `audit_peer_effectiveness.py` rơi về `session_ts`. | `test_door_policy.py`, `test_audit_peer_effectiveness.py`, Post-Merge Outside Checks PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Khép Đề Xuất Tiến Hóa #2 Tất Định (`PR #1028` & `PR #1029`)
### `fix(ccba-ai,legal-intel,validation)`: Tái Kiểm `CircuitBreaker` Trong Retry Loop, Sắp Xếp Tất Định `find_bundle_assets` & Chuẩn Hóa `.git` Case-Insensitive

> **Pull Requests Đã Hợp Nhất (`2026-12-08`):**
> - [#1028](https://github.com/vvChu/ccba-agent-platform/pull/1028) (`24d9f25f`, `--merge` theo `RULE-2.21` cho `verify-ccba-ai/SKILL.md`, `sync_commit` `84aadc9d`, branch `fix/ccba-ai-retry-circuit-breaker-recheck` @ `ffe9d0b3` đã xóa)
> - [#1029](https://github.com/vvChu/ccba-agent-platform/pull/1029) (`95e2054f`, `--squash`, branch `fix/deterministic-glob-sort-and-remote-git-suffix` @ `f8b7cfee` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `/ccba-grilling` Đề xuất tiến hóa #2 (3/3 câu hỏi Frontier chốt Fast-Path); `door-triage` (`ONE_WAY_DOOR` do streak, `Tradeoff Card` hợp lệ) Exit `0`; `audit_pr_comments.py` Exit `0` trên cả `2/2` PR (`CodeRabbit SKIPPED`)
>
> **Trạng thái kiểm chứng:** ✅ **2/2 PRs MERGED (`#1028` `--merge` & `#1029` `--squash`), `sync_commit` (`84aadc9d`) reachable (`git cat-file -e` Exit `0`), `run_verify_ai.py` (`6/6`) PASS, `verify-patch --preset skill` (`4/4`) PASS, TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `668 passed, 1 skipped` cả trước và sau merge), `8/8` GitHub Actions CI PASS x2 (`Py 3.10/3.11/3.12`), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1028` & `#1029`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. `CircuitBreaker` Retry Recheck (`#1028`)** | [`client.py`](../../../packages/ccba-ai/src/ccba_ai/client.py#L32-L86), [`test_client.py`](../../../packages/ccba-ai/tests/test_client.py), [`test_async_client.py`](../../../packages/ccba-ai/tests/test_async_client.py), [`verify-ccba-ai/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/SKILL.md#L27) | Tái kiểm `circuit_breaker.check_allowed()` ngay trước `sleep(delay)` và trước các lần retry tiếp theo trong `_retry_sync` / `_retry_async`; probe `HALF_OPEN` fail hoặc `CLOSED -> OPEN` giữa vòng retry lập tức ném `CircuitBreakerOpenError` kích hoạt `TieredFallbackRouter`; đồng bộ LF `covered_sha256` (`8ac15adf...`). | `ccba-ai` (`220` tests), `run_verify_ai.py` (`6/6`), `verify-patch` (`4/4`) & `8/8` CI PASS |
| **2. Inode-Invariant Glob & `.git` Case-Insensitive (`#1029`)** | [`provenance.py`](../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py#L96-L124), [`audit_pr_comments.py`](../../../scripts/validation/audit_pr_comments.py#L156), [`test_provenance.py`](../../../packages/ccba-legal-intel/tests/test_provenance.py), [`test_audit_pr_comments.py`](../../../scripts/tests/test_audit_pr_comments.py) | Bọc `sorted(..., key=lambda p: p.name)` cho toàn bộ 5 lệnh `Path.glob("*.pdf")` / `Path.glob("*.docx")` trong `find_bundle_assets` giữ nguyên thứ tự thư mục; đổi `cleaned.lower().endswith(".git")` ở `_parse_github_repo_from_remote` xử lý `.GIT`/`.Git`. | `test_provenance.py` + `test_audit_pr_comments.py`, `verify-patch` (`4/4` x2) & `8/8` CI PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Adversarial Edge-Case Audit 5 Core Seams (`PR #1021`–`#1025`)
### `fix(legal-intel,ccba-ai,mdconverter,governance,validation)`: Vá 5 Core Seams (Unicode/NFC/Slicing, Concurrency/Monotonic Cooldown, CWE-22/Multiprocessing Cache, Upsert/Deprecation Regex & API Slug/ASCII Guards)

> **Pull Requests Đã Hợp Nhất (`2026-12-07`):**
> - [#1021](https://github.com/vvChu/ccba-agent-platform/pull/1021) (`3cdf3587`, `--squash`, branch `fix/legal-intel-vietnamese-unicode-slicing` @ `78d8b76d` đã xóa)
> - [#1022](https://github.com/vvChu/ccba-agent-platform/pull/1022) (`ca21b0e4`, `--merge` theo `RULE-2.21` cho `verify-ccba-ai/SKILL.md`, `sync_commit` `84aadc9d`, branch `fix/ccba-ai-circuit-breaker-and-fallback-concurrency` @ `9b4ed943` đã xóa)
> - [#1023](https://github.com/vvChu/ccba-agent-platform/pull/1023) (`223d3c26`, `--merge` theo `RULE-2.21` cho `verify-ccba-mdconverter/SKILL.md`, `sync_commit` `8910d481`, branch `fix/mdconverter-cache-concurrency-and-coherency` @ `67e4330b` đã xóa)
> - [#1024](https://github.com/vvChu/ccba-agent-platform/pull/1024) (`b9c653d2`, `--squash`, branch `fix/governance-upsert-rule-backtick-and-deprecation-guard` @ `833f0cd6` đã xóa)
> - [#1025](https://github.com/vvChu/ccba-agent-platform/pull/1025) (`8b91f8ac`, `--squash`, branch `fix/validation-audit-pr-comments-ascii-digits-and-slug` @ `96d00c01` đã xóa)
>
> **Hồ Sơ Kiểm Toán:** `door-triage` (`#1021`–`#1023` `ONE_WAY_DOOR`, `#1024`–`#1025` `PAVED_ROAD`) Exit `0`; `audit_pr_comments.py` Exit `0` trên cả `5/5` PR (`CodeRabbit SKIPPED`)
>
> **Trạng thái kiểm chứng:** ✅ **5/5 PRs MERGED (`#1021`–`#1025`), `sync_commit` (`84aadc9d`, `8910d481`) reachable (`git cat-file -e` Exit `0`), `run_verify_ai.py` (`6/6`) & `run_verify_mdconverter.py` (`6/6`) PASS, `verify-patch --preset skill` (`4/4`) PASS, TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `665 passed, 1 skipped` pre-merge & `668 passed, 1 skipped` post-merge root-tests), `8/8` GitHub Actions CI PASS x5 (`Py 3.10/3.11/3.12`), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1021`–`#1025`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Legal Intel Unicode & Slicing (`#1021`)** | [`engine.py`](../../../packages/ccba-legal-intel/src/ccba_legal/engine.py), [`provenance.py`](../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py), [`test_legal_knowledge_engine.py`](../../../packages/ccba-legal-intel/tests/test_legal_knowledge_engine.py), [`test_provenance.py`](../../../packages/ccba-legal-intel/tests/test_provenance.py) | Chuẩn hóa NFC trước khi cắt chuỗi/so khớp (`compute_text_parity` & `_load_bundle`), hỗ trợ `đ`/`Đ`, heading IN HOA, điểm sửa đổi nhiều ký tự (`d1)`), thay ngưỡng cứng `10 < sm.start()` bằng `first_line_end + 1`, chặn `muc-1` khớp nhầm `1.1` (`(?!\.[0-9])\b`), và thêm stop khoản đồng cấp trong `_slice_fallback_anchor`. | `ccba-legal-intel` suite & `8/8` CI PASS |
| **2. AI Gateway Concurrency & Fallback (`#1022`)** | [`circuit_breaker.py`](../../../packages/ccba-ai/src/ccba_ai/circuit_breaker.py), [`fallback.py`](../../../packages/ccba-ai/src/ccba_ai/fallback.py), [`test_circuit_breaker.py`](../../../packages/ccba-ai/tests/test_circuit_breaker.py), [`test_fallback.py`](../../../packages/ccba-ai/tests/test_fallback.py), [`verify-ccba-ai/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/SKILL.md) | Khóa `threading.Lock` toàn bộ state transitions + `last_state_change`, dùng `time.monotonic()` và single-probe `HALF_OPEN` có timeout phục hồi; băm SHA-256 credential vào client cache key, khóa `_client_lock`, chuẩn hóa scheme `OLLAMA_URL` không phân biệt hoa/thường và fallback env khoảng trắng; đồng bộ `covered_sha256` (LF). | `run_verify_ai.py` (`6/6`), `ccba-ai` suite & `8/8` CI PASS |
| **3. MDConverter Cache Concurrency & CWE-22 (`#1023`)** | [`cache.py`](../../../packages/mdconverter/src/mdconverter/core/cache.py), [`test_cache.py`](../../../packages/mdconverter/tests/test_cache.py), [`verify-ccba-mdconverter/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-mdconverter/SKILL.md) | Thêm `_lock_depth` tránh reentrant deadlock & fail-closed khi `FileMutexLock` timeout, thay `.update()` bằng nạp mới `_load_index()` chống hồi sinh bản ghi đã xóa, rollback file + index khi `_save_index()` lỗi, khóa CWE-22 via `_resolve_safe_cache_file`, bắt `UnicodeDecodeError`, thêm test `multiprocessing` `spawn` 4 tiến trình; đồng bộ `covered_sha256` (LF). | `run_verify_mdconverter.py` (`6/6`), `mdconverter` suite & `8/8` CI PASS |
| **4. Governance Upsert & Deprecation Guard (`#1024`)** | [`compact_session_learnings.py`](../../../scripts/governance/compact_session_learnings.py), [`test_compact_session_learnings.py`](../../../tests/governance/test_compact_session_learnings.py) | Siết đối xứng `_RULE_OPEN` (`_BOLD_TAGS`/`_TICK_TAGS`) hỗ trợ nhiều tag ngoặc vuông và chữ số ASCII `[0-9]+`, sửa `_is_rule_deprecated` kiểm tra marker ngay tại header/sau `:` (kể cả tag chứa backtick), giữ `796 <= 800` LOC. | `test_compact_session_learnings.py` & `8/8` CI PASS |
| **5. PR Audit Guards & Release Skill (`#1025`)** | [`audit_pr_comments.py`](../../../scripts/validation/audit_pr_comments.py), [`test_audit_pr_comments.py`](../../../scripts/tests/test_audit_pr_comments.py), [`ccba-release-feature/SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md#L91) | Ép `isascii() and isdigit()`, chuẩn hóa `_REPO_PATTERN` ASCII & chặn `.`/`..` ở cả CLI lẫn Python API (`get_current_pr_number`, `fetch_*`, `audit_pull_request`), chặn `bool` ở `pr_number`; kiểm chứng chốt chặn worktree không `--delete-branch` đã khóa trên `main` (`PR #1020`). | `test_audit_pr_comments.py` & `8/8` CI PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Tách Circular Import `cdp.py`, Vá `ccba-maskara` `env-secret` & Bổ Sung `.env.example` (`PR #1017`)
### `fix(legal-intel,maskara)`: Gỡ Import Vòng Tròn `cdp.py` $\leftrightarrow$ `crawler.__init__`, Escape Login JS, Vá False-Positive Newline/Angle-Placeholder Trong `ccba-maskara` & Đồng Bộ `verify-ccba-maskara`

> **Pull Request Đã Hợp Nhất:** [#1017](https://github.com/vvChu/ccba-agent-platform/pull/1017) (`077ed603`, `--merge` bảo toàn lịch sử theo `RULE-2.21` cho `verify-ccba-maskara/SKILL.md`, hợp nhất `2026-12-06`) | **Branch:** `fix/legal-cdp-import-and-env-docs` (`7ea9dca0`) | **Base:** `5e0168cc`
>
> **Hồ Sơ Kiểm Toán:** `door-triage` `ONE_WAY_DOOR` (`AUTHZ_SECURITY`, `Tradeoff Card` hợp lệ), `audit_pr_comments.py` Exit `0` (`CodeRabbit SKIPPED`)
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1017` MERGED (`--merge`), `sync_commit` (`646cf2d7`) reachable (`git cat-file -e` Exit `0`), Pre-commit `maskara scan --staged` (`7/7` tệp) 100% clean, `verify-patch --preset code` (`ccba-maskara` `4/4` + `ccba-legal-intel` `4/4`) PASS, `verify-patch --preset skill` (`4/4`) PASS, `test_verification_harness_dogfood.py` + `test_sanitize_review_diff.py` (`29/29`) PASS, TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `664 passed, 1 skipped` root-tests), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1017`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Tách Import Vòng Tròn `cdp.py` & Escape JS** | [`cdp.py`](../../../packages/ccba-legal-intel/src/ccba_legal/cdp.py#L494-L520), [`test_crawler_session_hardening.py`](../../../packages/ccba-legal-intel/tests/test_crawler_session_hardening.py#L392-L428) | Chuyển `from ccba_legal.crawler.selectors import TVPLSelectors` vào local import bên trong `ChromeCDP.handle_login()` (tránh vòng lặp với `ccba_legal.crawler.__init__` khi `ruff I001` sắp xếp import), và thay `.replace(...)` nối chuỗi thô bằng `json.dumps(creds[0])` / `json.dumps(creds[1])`. | `test_crawler_session_hardening.py` (`12/12`) & `ccba-legal-intel` suite PASS |
| **2. Vá `ccba-maskara` `env-secret` & `SKILL.md`** | [`_rules.py`](../../../packages/ccba-maskara/src/ccba_maskara/_rules.py#L79-L89), [`_scanner.py`](../../../packages/ccba-maskara/src/ccba_maskara/_scanner.py#L165-L176), [`test_secret_patterns.py`](../../../packages/ccba-maskara/tests/test_secret_patterns.py#L269-L285), [`verify-ccba-maskara/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-maskara/SKILL.md#L21-L26) | Thay `\s*[:=]\s*` thành `[ \t]*[:=][ \t]*` ngăn biến env rỗng nuốt `\n` bắt nhầm dòng dưới; bóc cặp `<...>` trong `is_safe_or_template()` để `<YOUR_LITELLM_MASTER_KEY>` hợp lệ trong khi chuỗi giống bí mật thật vẫn bị chặn fail-closed; đồng bộ `covered_sha256` (LF). | `verify-patch` (`ccba-maskara` `4/4`) & `dogfood` (`29/29`) PASS |
| **3. Tài Liệu Biến Môi Trường TVPL** | [`.env.example`](../../../.env.example#L57-L64) | Bổ sung `CCBA_COOKIE_VAULT_KEY=` và `TVPL_CLOUDFLARE_WAIT=90` dưới khối `# === Thư viện Pháp luật Credentials ===`. | `maskara scan --staged` & `validate_docs.py` Exit `0` |

---

## Lưu Trữ Phát Hành Trước Đó — Cứng Hóa `CookieVault`, Human Takeover & Cache-First CDP (`PR #1012`, `PR #1015`)
### `feat(legal-intel)` + `docs(knowledge)`: Mã Hóa `CookieVault` Ngoài Cây Git, Human Takeover Cloudflare, Cache-First Sidecar & Retrospective Mục 88

> **Pull Requests Đã Hợp Nhất:** [#1012](https://github.com/vvChu/ccba-agent-platform/pull/1012) (`de91b3e4`, `--squash`, `8/8` CI PASS, hợp nhất `2026-12-06`) & [#1015](https://github.com/vvChu/ccba-agent-platform/pull/1015) (`fa82884c`, `--squash`, `8/8` CI PASS, hợp nhất `2026-12-06`) | **Branches:** `feat/legal-crawler-session-hardening` (`96681ca4`, đã xóa) & `docs/session-retrospective-m88-legal-hardening` (`f468c40c`, đã xóa) | **Base:** `43542146` $\to$ `fa82884c`
>
> **Hồ Sơ Kiểm Toán:** Live MCP `ccba-peer` (`peer_dispatch`, `grok-4.7`): Pass 1 `code_review` (`e6240cef`, `APPROVE_WITH_CONDITIONS`, `0` blocking, `3` advisory đã vá tại `96681ca4`) $\to$ Pass 2 `signoff_diff` (`ad61727e`, `` `.md/peer_exchange/grok_review_pr1012_legal_session_hardening_signoff.md` ``, **`APPROVE`**, Risk `1/5`, `0` blocking, `0` advisory)
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1012` & `#1015` MERGED (`--squash`), TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `664 passed, 1 skipped` root-tests), `test_crawler_session_hardening.py` `10/10` PASS, `verify-patch --preset code` (`4/4`) & `--preset skill` (`4/4`) PASS, `sanitize_review_diff.py --check` PASS (`0` secrets), `check_dependency_contracts.py` (`575` files) PASS, `compile_catalog.py --check` `[OK]`, `validate_skills.py --enforce-gpi` (`77/77`) PASS, `wiki_health_linter.py` PASS, `compact_session_learnings.py --check` (`9.97 KB / 10.0 KB`) PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`)**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1012` & `#1015`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. `CookieVault` AEAD & `0o600`** | [`session.py`](../../../packages/ccba-legal-intel/src/ccba_legal/session.py#L38-L289) | Chuyển vault mặc định sang `${XDG_STATE_HOME:-~/.local/state}/ccba-legal/cookies.enc` (`0o700` dir / `0o600` ghi tạm nguyên tử `_write_private_bytes`), mã hóa `Fernet` 2 tầng (`CCBA_CV1:` PBKDF2-SHA256 hoặc `CCBA_CVL:` local `vault.key`), fail-safe `[]` với plaintext/sai khóa, và thêm `restore_cookies_to_cdp()` kèm `_sanitize_cdp_cookie()` (loại `expires <= 0` / thiếu scope). | `test_crawler_session_hardening.py` (`4/4` vault tests) & `mypy` PASS |
| **2. Human Takeover Cloudflare** | [`cdp.py`](../../../packages/ccba-legal-intel/src/ccba_legal/cdp.py#L37-L64), [`handle_cloudflare`](../../../packages/ccba-legal-intel/src/ccba_legal/cdp.py#L312-L358) | Xóa hoàn toàn `Input.dispatchMouseEvent` lên Turnstile; headless fail-fast `ChromeCDPError`; local `Page.bringToFront` + cảnh báo `TelegramAlertHandler` dedup `60s` (`_LAST_CF_ALERT_TS` chỉ cập nhật khi `send_alert` trả `True`); chỉ thoát vòng chờ khi `evaluate_js(...) is False` (không thoát nhầm trên `None` timeout). | `test_crawler_session_hardening.py` (`3/3` takeover tests) PASS |
| **3. Cache-First & Lifecycle Wiring** | [`providers.py`](../../../packages/ccba-legal-intel/src/ccba_legal/crawler/providers.py#L182-L366), [`engine.py`](../../../packages/ccba-legal-intel/src/ccba_legal/crawler/engine.py#L69-L71) | Kiểm tra `metadata.json` (`cache_complete: True`, đủ cả `docx_path` + `pdf_path` và khớp `url` khi tra bằng URL) trước khi mở `ChromeCDP`; truyền `cookie_vault` từ `TVPLCrawler` xuống `TVPLVIPDocProvider`; restore cookie trước form login (`json.dumps` escaping) và lưu lại cookie sau xác thực VIP/download. | `test_crawler_session_hardening.py` (`3/3` provider/facade tests) & `ccba-legal-intel` suite PASS |
| **4. Retrospective Mục 88 & `RULE-5.3`** | [`session_learnings.md`](../session_learnings.md), [`session_learnings_history.md`](../archive/session_learnings_history.md), [`log.md`](../log.md) | Nén `RULE-1.20`/`RULE-1.23`/`RULE-1.24` giữ 100% ID, cập nhật `RULE-5.3 [TVPL]` (`9.97 KB <= 10.0 KB`), ghi Mục 88 (`311` steps, `111` turns, `0` lỗi transcript, `0` miner cases) và đồng bộ ADR Matrix (`PR #1015`, `fa82884c`). | `wiki_health_linter.py` & `8/8` CI PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Bổ Sung `test_verification_harness_dogfood.py` Vào `--preset skill` & Mở Rộng Rubric `eval_grilling.json` (`PR #1009`)
### `feat(ccba-harness)`: Bổ Sung `dogfood` Vào `SKILL_CONTRACT_TEST_PATHS`, Cập Nhật `verify-ccba-harness` & Mở Rộng Rubric `eval_grilling.json:94`

> **Pull Request Đã Hợp Nhất:** [#1009](https://github.com/vvChu/ccba-agent-platform/pull/1009) (`8aea8183`, `--merge --delete-branch` theo `RULE-2.21` cho `verify-ccba-harness/SKILL.md`, hợp nhất `2026-12-06`) | **Branch:** `feat/m87-dogfood-skill-preset-and-grilling-rubric` (`706d805a`, đã xóa local & remote) | **Base:** `df0560a9`
>
> **Hồ Sơ Kiểm Toán:** Live MCP `ccba-peer` (`peer_dispatch`, profile `audit_plan`, `8c796d7a`, `` `.md/peer_exchange/grok_review_m87_dogfood_and_grilling_rubric_plan.md` ``, `[PEER-COOLDOWN]` bỏ qua `grok-4.7` $\to$ `claude-opus-5-5-high`, `APPROVE_WITH_CONDITIONS`, Risk `2/5`, `0` blocking, `5` advisory `COND-01`..`COND-05` đã đối chứng `§20.3`)
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1009` MERGED (`--merge --delete-branch`), `sync_commit` (`ffffadd7`) reachable, `verifier.py` `798/800` LOC (`COND-04` follow-up tách `SKILL_CONTRACT_TEST_PATHS` trước path thứ 12), `session_learnings.md` `10239/10240 B`, `run_verify_harness.py` `8/8` PASS (`0.32s`), targeted `pytest` `65/65` PASS (`5.98s`), `verify-patch --preset skill` `4/4` PASS (`5.04s`, đủ `11` SSOT paths), `verify-patch --preset ci` `7/7` PASS (`32.75s`), TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `664` root-tests), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 1009` Exit `0` (`CodeRabbit SKIPPED`), `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1009`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. `SKILL_CONTRACT_TEST_PATHS` (`10 -> 11`)** | [`verifier.py`](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L30-L42), [`test_verify_patch.py`](../../../packages/ccba-harness/tests/test_verify_patch.py#L530-L534), [`test_run_harness_evals_targets.py`](../../../scripts/tests/test_run_harness_evals_targets.py#L29) | Thêm `tests/governance/test_verification_harness_dogfood.py` vào `SKILL_CONTRACT_TEST_PATHS` (`797 -> 798 / 800` LOC) để `verify-patch --preset skill` bắt ngay drift `covered_sha256` trên Hub (`+0.79s`), vẫn dedupe ở `--preset ci` (`:461`) và skip an toàn trên Spoke (`:429-443`). Ghi nhận `COND-04` tách sang module riêng trước path thứ 12. | `verify-patch --preset skill` (`4/4`) & `test_verify_patch.py` PASS |
| **2. Provenance & `RULE-2.21`** | [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L27), [`session_learnings.md`](../../../.md/knowledge/session_learnings.md#L27) | Cập nhật LF `covered_sha256` của `verifier.py` (`006c8472...`, giữ nguyên `sync_commit` `ffffadd7`); cập nhật `10->skill|ci` $\to$ `11->skill|ci` trong `RULE-2.21` qua `compact_session_learnings.py --upsert-rule --text-file` (`10239/10240 B`). | `run_verify_harness.py` (`8/8`) & `compact_session_learnings.py --check` PASS |
| **3. Eval Rubric `ccba-grilling`** | [`eval_grilling.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_grilling.json#L94) | Mở rộng rubric `test_grilling_adr0067_impact_handoff_one_way_door` (`COND-05` từ `c66d2c12`) để chấm đạt cho cả MCP `ccba-peer` (`peer_dispatch`, `profile: "audit_plan"`) lẫn CLI `ccba-harness peer-dispatch --profile audit_plan` (`12` items). | `test_ccba_grilling_contracts.py` & `verify-patch --preset ci` PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Chuẩn Hóa Ưu Tiên MCP `ccba-peer` & Đồng Bộ Trần Cooldown `21600s` (`PR #1006`)
### `docs(governance)`: Ưu Tiên MCP `ccba-peer` Trên CLI, Đồng Bộ Trần Cooldown `21600s` & Cập Nhật `verify-ccba-grilling` `covered_sha256`

> **Pull Request Đã Hợp Nhất:** [#1006](https://github.com/vvChu/ccba-agent-platform/pull/1006) (`387b9947`, `--merge --delete-branch` theo `RULE-2.21` cho `verify-ccba-grilling/SKILL.md`, hợp nhất `2026-12-06`) | **Branch:** `docs/peer-mcp-first-governance` (`3e1f700c`, đã xóa local & remote) | **Base:** `e549e017`
>
> **Hồ Sơ Kiểm Toán:** Live MCP `ccba-peer` (`peer_dispatch`, profile `audit_plan`, `c66d2c12`, `` `.md/peer_exchange/grok_review_peer_mcp_first_governance_plan.md` ``, failover `grok-4.7` 429 $\to$ `claude-opus-5-5-high`, `APPROVE_PLAN`, Risk `2/5`, `0` blocking, `5` advisory đã thẩm định `§20.3`)
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1006` MERGED (`--merge --delete-branch`), `sync_commit` (`d73456c4`) reachable, Token/Byte Ceilings (`ccba-grilling` `4193/4199`, `ccba-new-feature` `5840/5846`, `ccba-teamwork` `5682/5693`, `session_learnings.md` `10224/10240 B`) PASS, `run_verify_grilling.py` `8/8` PASS, `test_verification_harness_dogfood.py` `19/19` PASS, `verify-patch --preset ci` `7/7` PASS, `verify-patch --preset doc` `4/4` PASS, TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `664` root-tests), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 1006` Exit `0` (`CodeRabbit SKIPPED`), `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1006`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Layer-1 Constitution & Guardrails `§20.1`** | [`AGENTS.md`](../../../AGENTS.md#L32), [`.agents/AGENTS.md`](../../../.agents/AGENTS.md#L32), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L141) | Chuẩn hóa ưu tiên MCP `ccba-peer` (`peer_dispatch` / `peer_co_review`, tách lượt `write_file`, truyền `root`, ghi chú cần đăng ký `mcp_config.json` cục bộ) trong Antigravity IDE để tránh `SANDBOX_PROXY_BLOCKED`, fallback CLI `ccba-harness peer-dispatch`; khẳng định mọi đường đều kết thúc tại `invoke_grok_cli` với `--verbatim --disable-web-search` và cô lập env (`COND-01`, `COND-03`). | `test_agent_execution_guardrails.py` & `verify-patch --preset doc` PASS |
| **2. Bộ 3 Hub Skills (`ccba-grilling`, `ccba-new-feature`, `ccba-teamwork`)** | [`ccba-grilling/SKILL.md`](../../../.agents/skills/ccba-grilling/SKILL.md#L71), [`ccba-new-feature/SKILL.md`](../../../.agents/skills/ccba-new-feature/SKILL.md#L197), [`ccba-teamwork/SKILL.md`](../../../.agents/skills/ccba-teamwork/SKILL.md#L107) | Bổ sung ưu tiên MCP `ccba-peer` song song CLI fallback; bỏ dòng thừa `ccba-harness peer-watch --once` trong `ccba-teamwork` vì `invoke_grok_cli` đã tự sync trong `finally:`; giữ nguyên contract marker và headroom token (`+6` / `+6` / `+11`). | `validate_skills.py --enforce-gpi` (`3/3`) & `verify-patch --preset skill` PASS |
| **3. Trần Cooldown SSOT & Provenance Harness** | [`session_learnings.md`](../../../.md/knowledge/session_learnings.md#L47), [`verify-ccba-grilling/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-grilling/SKILL.md#L22) | Đồng bộ trần cooldown Gateway `7200s` $\to$ `21600s` khớp SSOT `_peer_failover.py:43` (`10224/10240 B`); cập nhật `covered_sha256` (`95cf9b64...`) cho `.agents/skills/ccba-grilling/SKILL.md` và giữ nguyên `sync_commit` (`d73456c4`). | `run_verify_grilling.py` (`8/8`) & `test_verification_harness_dogfood.py` (`19/19`) PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Hợp Nhất Seam `poll_loopback_readiness` & Miễn Nhiễm Proxy `TelemetryStreamingBridge` (`PR #1004`)
### `refactor(ccba-harness)`: Gom 12 Profile A `poll_readiness` Về Public Deep Seam `verifier.poll_loopback_readiness` & Miễn Nhiễm `HTTP_PROXY` Cho Loopback Telemetry

> **Pull Request Đã Hợp Nhất:** [#1004](https://github.com/vvChu/ccba-agent-platform/pull/1004) (`d796db01`, `--merge --delete-branch` theo `RULE-2.21` cho `verify-ccba-harness/SKILL.md`, hợp nhất `2026-12-04`) | **Branch:** `refactor/issue-1002-consolidate-poll-readiness-seam` (`61631e6e`, đã xóa local & remote) | **Issue:** [#1002](https://github.com/vvChu/ccba-agent-platform/issues/1002) (Closed, follow-up `C6`/`R3`/`R4` từ PR `#1001`)
>
> **Trạng thái kiểm chứng:** ✅ **PR `#1004` MERGED (`--merge --delete-branch`), `sync_commit` reachable, Explicit Ruff PASS, Blackhole Proxy (`HTTP_PROXY=http://127.0.0.1:9`, gỡ `NO_PROXY`) `12/12` `run_verify_*.py` & `66` pytest PASS, `verify-patch --preset ci` `7/7` PASS, `run_harness_evals.py --all --ci-matrix` `4/4` PASS, `compile_catalog.py --check` `[OK]`, `check_dependency_contracts.py` (`575` files) PASS, TRIHT Cổng 0.1–0.3 PASS (`12/12` packages + `664` root-tests), `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 1004` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ)**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#1004`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Public Deep Seam `poll_loopback_readiness`** | [`verifier.py`](../../../packages/ccba-harness/src/ccba_harness/verifier.py#L724-L797), [`__init__.py`](../../../packages/ccba-harness/src/ccba_harness/__init__.py), [`AGENTS.md`](../../../packages/ccba-harness/AGENTS.md), [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml), [`index.html`](../../../docs/index.html), [`SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L27) | Gom logic thăm dò loopback HTTP về seam công khai `poll_loopback_readiness` (bắt `ValueError` quanh `urlsplit`+`port`, chặn non-ASCII target, bỏ `response.read()` trước `status == 200`, ghi chú `0.5s` per-op socket timeout), giữ `797/800` dòng và cập nhật `covered_sha256` (`sync_commit` bất biến). | `test_verify_patch.py`, `test_pep562_lazy_seams.py`, `compile_catalog.py --check` PASS |
| **2. Rút Gọn 12 Profile A Harnesses & Dogfood** | [`run_verify_ai.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/harness/run_verify_ai.py) *(và 11 harness đồng cấp)*, [`test_verification_harness_dogfood.py`](../../../tests/governance/test_verification_harness_dogfood.py) | Chuyển cả 12 `poll_readiness` + helper dogfood sang thin lazy-import wrapper gọi `ccba_harness.verifier.poll_loopback_readiness`, mở rộng AST guard sang `verifier.py`, giảm ròng gần 300 dòng trùng lặp. | `12/12` chạy trực tiếp + dogfood dưới `HTTP_PROXY` lỗ đen PASS |
| **3. Miễn Nhiễm Proxy `TelemetryStreamingBridge`** | [`streamer.py`](../../../packages/ccba-harness/src/ccba_harness/streamer.py#L31-L72), [`test_telemetry_streamer.py`](../../../tests/governance/test_telemetry_streamer.py), [`test_streamer_routing.py`](../../../packages/ccba-harness/tests/test_streamer_routing.py) | Thêm `_is_loopback_host` (`localhost` + `ipaddress.is_loopback` toàn dải `127.0.0.0/8` & `::1`), `_LoopbackOnlyRedirectHandler` chặn 302 từ loopback ra remote, và `_open_telemetry_request` cho `test_connection()` / `send_batch()`. | `test_telemetry_streamer.py` + `test_streamer_routing.py` PASS |

### Đối Soát Góp Ý CodeRabbit Trên PR `#1004`

| Comment ID | Tệp / Phạm Vi | Hành Động Xử Lý |
| :---: | :--- | :--- |
| `4796075091` | `verifier.py:729` | Bọc cả `urlsplit(url)` và `parsed.port` trong `try ... except ValueError` để trả `False` với `http://[::1/healthz`. |
| `4796075097` | `verifier.py:783` | Chặn target non-ASCII (`not target.isascii()`) ngay trong `_parse_loopback_http_target` để không ném `UnicodeEncodeError`. |
| `4796075105` | `verifier.py:785` | Bỏ `response.read()` trước `response.status == 200` (đóng socket tại `finally:`) và nêu rõ `0.5s` là per-operation socket timeout trong docstring. |
| `4796075056` | `run_verify_*.py` (`12` tệp) & dogfood | Cập nhật docstring `poll_readiness` nêu rõ `0.5s per-operation socket timeout plus interval`. |
| `4796075064` | `streamer.py:42` | Dùng `ipaddress.ip_address(...).is_loopback` kèm `localhost` (hỗ trợ cả `127.0.0.2`). |
| `4796075073` | `streamer.py:44` | Thêm `_LoopbackOnlyRedirectHandler` chặn redirect từ loopback ra host non-loopback để không vượt proxy doanh nghiệp. |
| `4796075082` | `streamer.py:364` | Bổ sung unit tests nội gói `packages/ccba-harness/tests/test_streamer_routing.py` (`RULE-09`) cho loopback, remote, 302 block và offline buffer. |
| `4796075124` | `test_verify_patch.py:718` | Giữ socket `dead_port` mở trong khối `with` suốt lúc assert `poll_loopback_readiness(...) is False`. |
| `IC_kwDOQzfV088AAAABuT-Drg` | PR `#1004` conversation | Thông báo tự động của CodeRabbit Autopilot (`Add Carrot credits or activate Agent usage billing to use Autofix`) — không phải góp ý mã nguồn cần sửa. |

---

## Lưu Trữ Phát Hành Trước Đó — Loopback Health Barrier Cho 12 Verify Harnesses & Dogfood Test (`PR #1001`)
### `fix(ccba-harness)`: Chuyển Loopback Readiness Probe Sang `http.client.HTTPConnection` Khóa Loopback (Miễn Nhiễm `HTTP_PROXY`)

> **Pull Request Đã Hợp Nhất:** [#1001](https://github.com/vvChu/ccba-agent-platform/pull/1001) (`9e7f221a`, `--squash --delete-branch`, hợp nhất `2026-12-04`) | **Branch:** `fix/verify-harness-loopback-http-probe` (`cc3cf652`, đã xóa local & remote) | **Follow-up Issue:** [#1002](https://github.com/vvChu/ccba-agent-platform/issues/1002) (`C6`/`R3`/`R4`)
>
> **Hồ Sơ Kiểm Toán:** Pre-Impl `audit_plan` (`e48389f9`, `` `.md/peer_exchange/grok_review_loopback_health_barrier_plan.md` ``, `claude-opus-5-5-high`, `APPROVE_PLAN`, Risk `2/5`, `0` blocking) · Post-Impl `code_review` (`1510e72c`, `` `.md/peer_exchange/grok_review_loopback_health_barrier_code.md` ``, `claude-opus-5-5-high`, `APPROVE_WITH_CONDITIONS`, Risk `2/5`, `0` blocking; tiếp thu `R1`+`R2`)
>
> **Trạng thái chung:** ✅ **PR `#1001` MERGED (`--squash --delete-branch`), Explicit Ruff `13/13` PASS, Outside Check (`HTTP_PROXY=http://127.0.0.1:9`, gỡ `NO_PROXY`) `test_verification_harness_dogfood.py` `19 passed` (`0.79s`) & `12/12` `run_verify_*.py` PASS, `verify-patch --preset ci` `7/7` PASS, `run_harness_evals.py --all --ci-matrix` `4/4` PASS, `8/8` GitHub Actions CI PASS (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 1001` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ)**

### Tổng Kết Thay Đổi Kỹ Thuật — PR `#1001`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. `12` Profile A `verify-ccba-*` Harnesses** | [`run_verify_ai.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/harness/run_verify_ai.py#L136-L184) *(và `11` harness Profile A đồng cấp)* | Thay `urllib.request.urlopen` bằng `http.client.HTTPConnection` khóa chặt loopback (`http`, `127.0.0.1`/`localhost`/`::1`, không userinfo, `port > 0`), bắt `InvalidURL` fail-closed tức thời trước `HTTPException`, đóng socket trong `finally:`, giữ nguyên chữ ký `poll_readiness` và tính standalone `stdlib` (`0` thay đổi `SKILL.md` hay `covered_sha256`). | `12/12` chạy trực tiếp PASS dưới `HTTP_PROXY` lỗ đen + Explicit Ruff PASS |
| **2. Dogfood & Static/Behavioral Guards (`C1–C3, R1–R2`)** | [`test_verification_harness_dogfood.py`](../../../tests/governance/test_verification_harness_dogfood.py#L48-L378) | Cập nhật `poll_readiness` + Block 4 sang `HTTPConnection`; thêm AST static guard (`@pytest.mark.fast`, cấm `urlopen`/`build_opener`/`ProxyHandler`/`urllib.request.Request` trên `>=20` harness & khóa `len == 13`) và parametrized behavioral test qua đủ `12` module + `dogfood_local` (`elapsed < 0.2s` cho `6` URL fail-closed). | `19 passed in 0.79s` (gỡ `NO_PROXY`) + fast lane `1 passed` |

---

## Lưu Trữ Phát Hành Trước Đó — Wave-3B Đồng Bộ Hub & Spokes (`PR #993`)
### `feat(ccba-ai,ccba-harness)`: Khai Tử 49 Legacy Aliases Wave-3A, Mở Rộng Guardrails & Đồng Bộ 4 GitHub Spokes

> **Pull Request Đã Hợp Nhất:** [#993](https://github.com/vvChu/ccba-agent-platform/pull/993) (`d1d0e18d`, `--merge --delete-branch`, hợp nhất `2026-12-04`) | **Branch:** `feat/wave-3b-retire-legacy-aliases` (`15150745`, đã xóa local & remote) | **Base:** `05d2a1c8` (sau Wave-3A Spark `PR #335` @ `925f3b9`)
>
> **Trạng thái chung:** ✅ **PR `#993` MERGED (`--merge --delete-branch`), TRIHT Cổng 0.1–0.3 PASS (`12/12` packages; `root-tests` `648 passed, 1 skipped, 10 deselected`), `8/8` GitHub Actions CI CHECKS PASS (`Py 3.10/3.11/3.12`), `verify-ccba-ai` `6/6` PASS, `audit_pr_comments.py --pr 993` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ), `compile_catalog.py --check` `[OK]`, 4/4 GitHub Spokes đã merge (`dgx-spark-toolkit#336`, `ccba-legal-knowledge#83`, `idop-ccba-way#235`, `vvc-second-brain-scripts#160`)**

### Tổng Kết Thay Đổi Kỹ Thuật — PR `#993` & 4 Spoke Sync PRs

| Thành Phần | Tệp / PR Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. `ccba-ai` & `mdconverter`** | [`routing.py`](../../../packages/ccba-ai/src/ccba_ai/routing.py), [`fallback.py`](../../../packages/ccba-ai/src/ccba_ai/fallback.py), [`config.py`](../../../packages/mdconverter/src/mdconverter/config.py) | Gỡ bỏ `GPT_OSS_120B`, `CLAUDE_SONNET_46`, `GEMINI_31_PRO_HIGH`, `CLAUDE_OPUS_46`; đổi `REASONING_ALT = "claude-sonnet-5-5-high"`; thay `"gpt-oss-120b"` trong `TIER_FALLBACK_MATRIX` bằng `gemini-4-carbon-high`, `claude-sonnet-5-5`, `gemini-3.5-flash-lite`; cập nhật `mdconverter` và `verify_ccba_ai_scenarios.py`. | `458` targeted tests + `6/6` `verify-ccba-ai` PASS |
| **2. Hub Skills & `verify-ccba-ai`** | [`ccba-ai-gateway-sdk`](../../../.agents/skills/ccba-ai-gateway-sdk/SKILL.md), [`ccba-llm-pipeline-patterns`](../../../.agents/skills/ccba-llm-pipeline-patterns/SKILL.md), [`verify-ccba-ai`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ai/SKILL.md) | Cập nhật `sdk_recipes.md`, `ccba-eval-gate` test fixture, `ccba-llm-pipeline-patterns` (`v1.5.2`), `ccba-ai-gateway-sdk` (`v1.4.3`), và neo LF SHA-256 `covered_sha256`. | `validate_skills.py --enforce-gpi` + `compile_catalog.py --check` PASS |
| **3. Guardrails Wave-3A** | [`_parameter_cleanliness.py`](../../../packages/ccba-harness/src/ccba_harness/_parameter_cleanliness.py#L28-L120), [`check_spoke_cleanliness.py`](../../../scripts/spoke/check_spoke_cleanliness.py#L82) | Mở rộng `_DEPRECATED_MODEL_PREFIXES` và chuyển `_LIVING_DOC_BANNED_TOKENS` (38 token disjoint theo từng cặp, miễn nhiễm `ocr-primary` `gemini/gemini-3.1-flash-lite`, `gemini-3.1-flash-image`, `gemini-3.5-flash-lite`, `apikeyfun-claude-opus-4-8`) sang seam dùng chung dưới trần 941 LOC. | `verify-patch --preset ci` (`7/7`) & `--all --ci-matrix` PASS |
| **4. Đồng bộ 4 GitHub Spokes** | `dgx-spark-toolkit#336` (`27bb750`), `ccba-legal-knowledge#83` (`36a468f`), `idop-ccba-way#235` (`47df4c1`), `vvc-second-brain-scripts#160` (`bd66ecb`) | Đồng bộ skills, guardrails và cập nhật/đánh dấu tài liệu sống qua worktree cô lập; bảo toàn `ccba-infrastructure-manager/SKILL.md:99` (`gui_config.json` `:8045`); 2 Spoke cục bộ không có remote (`IBST_UNIFIED_ERP`, `ctymmt_ai_native_organization`) giữ nguyên WIP. | `check_spoke_cleanliness.py` Exit `0` + Spark `132` tests + CI xanh 100% |

---

## Lưu Trữ Phát Hành Trước Đó — Chuẩn Hóa `gemini-4-neon-xhigh`, Local Gateway Fallback Guardrails & `peer-co-review --dry-run` (`PR #990`)
### `fix(harness)`: Thay `gemini-38-flash` $\to$ `gemini-4-neon-xhigh`, Rào Chắn `COND-UNEXPECTED-LOCAL-FALLBACK` & Hiển Thị Cooldown Trên `peer-co-review --dry-run`

> **Pull Request Đã Hợp Nhất:** [#990](https://github.com/vvChu/ccba-agent-platform/pull/990) (`bb075da6`, `--squash --delete-branch`, hợp nhất `2026-12-03`) | **Branch:** `fix/peer-neon-local-fallback-guardrail` (đã xóa local & remote) | **Base:** `e5e3142d`
>
> **Hồ Sơ Quyết Định & Kiểm Toán:** [Biên bản Grilling Q1–Q3](../decisions/2026-12-03_peer_post_upgrade_polish_grilling_resolution.md) · Pre-Impl Plan Audit (`88f63da8`, `` `.md/peer_exchange/grok_peer_post_upgrade_polish_plan.md` ``, `gemini-4-carbon-high`, `APPROVE_PLAN`, `0` blocking) · Post-Impl Code Review (`1ef7aa40`, `` `.md/peer_exchange/grok_peer_neon_local_fallback_impl_review.md` ``, `gemini-4-hydrogen-xhigh`, **`APPROVE`**, Risk `1/5`, `0` blocking)
>
> **Trạng thái chung:** ✅ **PR `#990` MERGED (`--squash --delete-branch`), TRIHT Cổng 0.1–0.3 (`11/11` package/script suites PASS; `root-tests` `646 passed, 1 skipped` trong sandbox trừ 2 test `127.0.0.1` HTTP bị proxy sandbox chặn), `8/8` GitHub Actions CI CHECKS PASS (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 990` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`Tradeoff Card` hợp lệ), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#990`

| Thành Phần | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **1. Thay `gemini-38-flash` $\to$ `gemini-4-neon-xhigh`** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L73-L77) | Cập nhật `TIER_DEFAULT_MODELS["gateway"]`, `patch_fast`, `audit_direct` sau khi Google ngừng cung cấp họ `gemini-3.8-flash*` (tách phần dọn `ccba-ai` & `dgx-spark-toolkit` sang Wave-2 theo `ADR-0067`). | `verify-patch` `4/4` & `test_peer.py` PASS |
| **2. Local GPU `$0.00` & Guardrails theo `actual_model`** | [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py#L29-L39), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L44-L56), [`_peer_failover_signals.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover_signals.py#L471-L526), [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py#L479-L486), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L68-L125), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L304-L370) | Mở rộng `rag-core`, `rag-light`, `qwen-3.`, `qwen3.`, `tier-local` (`$0.00`) và `argon`; tính `allow_local` từ `cands`, truyền `allow_local`/`primary_model`/`explicit_model` qua `opts` (bảo toàn chữ ký `_dispatch_grok_candidate` và Auto-Synthesis); đánh giá `COND-SAME-FAMILY-REVIEW` và gắn `COND-UNEXPECTED-LOCAL-FALLBACK (blocking: true)` theo `telemetry.primary_model` thực tế. | Replay `53b38401` + `179/179` peer/telemetry tests PASS (`<= 50` LOC/hàm, `< 650` / `<= 800` LOC/module) |
| **3. `peer-co-review --dry-run` & Đồng bộ Docs** | [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L471-L515), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L139-L157), `` `.md/peer_exchange/PEER_HANDSHAKE.md` `` | Dùng `PROFILE_SPECS.get(p, DEFAULT_GROK_SPEC)` + `_resolve_dry_run_chain_and_lines` theo từng profile (in model hiệu lực, `Active Cooldowns` khử trùng lặp, `Effective Chain (<profile>)`); bổ sung `gemini-4-carbon-high` còn thiếu ở `signoff_diff` và tài liệu hóa `COND-UNEXPECTED-LOCAL-FALLBACK`. | Live `ccba-peer:peer_co_review` `dry_run=true` & `validate_docs.py . --changed` Exit `0` |

---

## Lưu Trữ Phát Hành Trước Đó — Chuẩn Hóa Kiến Trúc MCP Cho Hub-Spoke IDOP (`PR #983`–`#985`, Spark `#332`)
### Pha 0 + 3 Atomic Micro-PRs Hub & Spoke Shim: `ccba-peer`, `ccba-legal-rag`, `ccba_ai` & `microsoft-learn`

> **Pull Requests Đã Hợp Nhất (`--squash --delete-branch`):**
> - **Hub PR [#983](https://github.com/vvChu/ccba-agent-platform/pull/983)** (`b0e4828e`, `2026-12-03`) — `feat(harness): add workspace-scoped FIFO locking and cancellation to peer-mcp` (`8/8` CI PASS, Post-Impl `f41e095f` `0` blocking)
> - **Hub PR [#984](https://github.com/vvChu/ccba-agent-platform/pull/984)** (`bf76f9d0`, `2026-12-03`) — `feat(legal-intel): add ccba-legal mcp stdio RAG server and legal_rag.v1 seam` (`8/8` CI PASS, Post-Impl `5719bef4` `0` blocking)
> - **Hub PR [#985](https://github.com/vvChu/ccba-agent-platform/pull/985)** (`3a37b059`, `2026-12-03`) — `refactor(ai): slim ccba_ai mcp_server tools, fix XDG state log and recursive privacy guard` (`8/8` CI PASS, Post-Impl `e333e7f7` `0` blocking)
> - **Spoke `dgx-spark-toolkit` PR [#332](https://github.com/vvChu/dgx-spark-toolkit/pull/332)** (`2013b75`, `2026-12-03`) — `refactor(mcp): delegate legal RAG tools to ccba_legal.mcp_server shim with 1.5s connect timeout` (`6/6` CI PASS, Post-Impl `593aa507` `0` blocking)
>
> **Hồ Sơ Nghiên Cứu & Quyết Định:** [Nghiên cứu MCP Hub-Spoke IDOP](../research_and_studies/research-mcp-architecture-hub-spoke-idop-ccba-way.md) · [Biên bản Grilling Q1–Q3](../decisions/2026-12-03_mcp_architecture_hub_spoke_idop_grilling_resolution.md) (Pre-Impl Plan Audit `efd224ef` `APPROVE_PLAN`, `0` blocking)

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật (`Pha 0` + `4` PRs)

| Hạng Mục | Tệp Trọng Tâm | Nội Dung Kỹ Thuật Cốt Lõi | Kiểm Chứng |
| :--- | :--- | :--- | :---: |
| **Pha 0. `microsoft-learn` Global** | `~/.gemini/config/mcp_config.json` | Thêm `"microsoft-learn": {"url": "https://learn.microsoft.com/api/mcp"}` ghi tại chỗ giữ nguyên inode `2628888` cho `fsnotify`, phục vụ M365 Native-First Gate (`IDOP-CCBA-WAY`). | JSON & inode Verified |
| **PR `#983`. Gia cố `ccba-peer`** | [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py), [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py), [`seam-contracts.yaml`](../../../seam-contracts.yaml#L217-L229) | Hàng đợi FIFO `_WorkspaceLocks` chuẩn hóa qua `resolve_main_worktree_root`, `_CancelRegistry` hỗ trợ `notifications/cancelled` (`SIGTERM` + 2s `Timer` `SIGKILL` nhóm tiến trình, triệt phản hồi hủy), tỉa `workers`, giữ chữ ký 2 tham số `_run_cli_subprocess`, xuất `run_peer_mcp_cli`. | `853` Harness tests + `13/13` `test_peer_mcp.py` + `8/8` CI PASS |
| **PR `#984`. `ccba-legal mcp` (`ccba-legal-rag`)** | [`mcp_server.py`](../../../packages/ccba-legal-intel/src/ccba_legal/mcp_server.py), [`cli.py`](../../../packages/ccba-legal-intel/src/ccba_legal/cli.py), [`_cli_parser.py`](../../../packages/ccba-legal-intel/src/ccba_legal/_cli_parser.py), [`seam-contracts.yaml`](../../../seam-contracts.yaml#L256-L270) | Server JSON-RPC 2.0 `stdio` thuần stdlib (`fd 1 -> fd 2`, 4 tools read-only), Dual-Tier `:8005` (`timeout=(1.5, 30|10)`, `allow_redirects=False`) $\to$ `FederatedLegalEngine` / `LegalRegistryManager.get_lifecycle` `[FALLBACK_LOCAL_CORPUS]` hoặc Quarantine `ADR-0061`; bảo toàn QCVN `10.x.y.z` qua `detect_secrets_in_text`; giữ nguyên `ccba_legal/__init__.py` (`covered_sha256`). | `478` `ccba-legal-intel` tests + `6/6` `verify-ccba-legal-intel` + `mypy --strict` + `8/8` CI PASS |
| **PR `#985`. Slim `ccba_ai/mcp_server.py`** | [`ccba_ai/mcp_server.py`](../../../packages/ccba-ai/src/ccba_ai/mcp_server.py), [`test_mcp_security.py`](../../../packages/ccba-ai/tests/test_mcp_security.py) | Gỡ `@mcp.tool()` khỏi 11 hàm non-legal nhưng giữ Python callables (`#647/#648`), phát `DeprecationWarning` hướng về `ccba-legal mcp`, ghi log vào `XDG_STATE_HOME/ccba-mcp/` (`0o700`/`0o600`), vá `_scan_value` đệ quy (`BaseModel`, `dict`, `list`, `async`) không nuốt `ValueError`. | `218/218` `ccba-ai` + `federated_rag` + `mypy` + `8/8` CI PASS |
| **PR `#332`. Spoke `dgx-spark-toolkit` Shim** | `dgx-spark-toolkit/scripts/mcp_server.py`, `tests/test_legal_mcp_shim.py` | Ủy quyền 4 tools pháp luật sang `ccba_legal.mcp_server` (depth 2 hợp lệ `check_hub_import_depth.py`) khi có Hub, giữ fallback HTTP `connect=1.5s` và `explain_architecture_why` cục bộ. | `2/2` unit + `check_spoke_cleanliness` + `6/6` CI PASS |

---

## Lưu Trữ Phát Hành Trước Đó — Truyền `--root`/`cwd` Điều Phối Peer & Auto-Mirror Biên Bản Worktree (`PR #979`)
### Fix(harness): Khắc Phục Lệch `cwd` Trên `ccba-peer` MCP / CLI & Tự Động Bảo Toàn Biên Bản Từ Linked `git worktree`

> **Pull Request Đã Hợp Nhất:** [#979](https://github.com/vvChu/ccba-agent-platform/pull/979) (`87cd99ab`, `--squash --delete-branch`, hợp nhất `2026-12-03`) | **Branch:** `fix/peer-root-cwd-and-worktree-mirror` (`ab033958`, đã xóa local & remote) | **Base:** `f685229d`
>
> **Trạng thái chung:** ✅ **PR #979 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS, `11/11` package/script suites PASS (`ccba-harness` `847 passed`), `root-tests` `646 passed, 1 skipped` trong sandbox & `8/8` CI CHECKS PASS trên GitHub Actions (`Py 3.10/3.11/3.12`), `audit_pr_comments.py --pr 979` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`PUBLIC_API_SEAM`, `Tradeoff Card` hợp lệ), Peer Audits `82666a1a` (`APPROVE_PLAN`) & `c11ad90f` (`APPROVE`, Risk `1/5`), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#979`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Root/CWD & Worktree Auto-Mirror** | [`_peer_sync.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_sync.py#L266-L373) | Bổ sung `resolve_explicit_workspace_root`, `resolve_path_against_root`, `infer_workspace_root_from_prompt`, `resolve_peer_cli_paths`, `resolve_main_worktree_root` (thuần stdlib đọc `.git` `gitdir:`/`commondir`) và `mirror_worktree_peer_artifacts` (copy nguyên tử có rào chắn `is_relative_to`, loại trừ `/tmp/peer_co_review_*` và `-o` ngoài `.md/peer_exchange/`). | Verified |
| **2. Dispatch, Failover & Co-Review Seams** | [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L352-L609), [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L249-L440), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L260-L379) | Truyền tùy chọn `workspace_root` / `cwd` xuống `subprocess.Popen` (chỉ gán khi non-`None` để giữ tương thích mock cố định), ưu tiên O(1) lookup theo `cwd` trong `_find_session_usage_file`, đồng bộ `resolve_path_against_root` cho `output_file` (`COND-IMPL-01`). | Verified |
| **3. CLI Preflight, `peer-mcp` & Giao Thức** | [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L208-L595), [`_peer_auto_apply.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/_peer_auto_apply.py#L10-L279), [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L28-L115), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L68-L86) | Giữ thân post-`parse_args` `<= 40` dòng (`21–22` dòng), in `[DRY-RUN] Working Dir: ...`, đồng bộ đường dẫn cho `--auto-apply`, và cập nhật `_INSTRUCTIONS`/`_TOOLS` về tách lượt `write_file` + truyền `root`. | Verified |
| **4. Bộ Kiểm Thử Hồi Quy** | [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py#L694-L795), [`test_peer_co_review.py`](../../../packages/ccba-harness/tests/test_peer_co_review.py#L473-L540), [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py#L389-L441), [`test_peer_runtime_hardening.py`](../../../packages/ccba-harness/tests/test_peer_runtime_hardening.py#L262-L360) | Kiểm chứng fail-closed `--root`, `Popen` `cwd`, co-review `workspace_root`, detect linked worktree so với submodule/bare repo, mirror nguyên tử và MCP `dry_run` với đường dẫn tương đối + `root`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Pre-Release TRIHT & Hậu Hợp Nhất — PR `#979` (`ADR-0058` / `ADR-0067`)

- **TRIHT Pre-Release (`Cổng 0.1–0.3` trên worktree `ab033958`):** `check_release_cleanliness.py --phase pre` & `--phase post` **PASS**; `11/11` package & script suites PASS (`ccba-ai`, `ccba-diagram`, `ccba-harness`, `ccba-legal-intel`, `ccba-maskara`, `ccba-notebooklm`, `ccba-ooxml`, `ccba-pdf-prep`, `ccba-qc-core`, `mdconverter`, `scripts`; `root-tests` đạt `646 passed, 1 skipped` trong sandbox trừ 2 test HTTP `127.0.0.1` bị proxy sandbox chặn, và `100%` xanh trên GitHub Actions CI Python 3.10–3.12).
- **GitHub Actions, AI Review & Peer Audits:** `8/8` CI checks PASS (`Py 3.10/3.11/3.12`, `Deterministic Parity`, `Lint Markdown`, `Security & Privacy`, `Documentation Check`, `PR Danger Triage`); `audit_pr_comments.py --pr 979` Exit `0`; Pre-Impl `82666a1a` (`APPROVE_PLAN`, `0` Blocking) & Post-Impl `c11ad90f` (`APPROVE`, `0` Blocking, Risk `1/5`).
- **Hậu Hợp Nhất trên `main @ 87cd99ab`:** Worktree `hub-wt-peer-root-cwd` và nhánh `fix/peer-root-cwd-and-worktree-mirror` đã xóa sạch local/remote; `compile_catalog.py --check` trả về `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Máy Chủ `stdio` MCP `ccba-peer` Cho Điều Phối Ngang Hàng (`PR #974`)
### Feat(harness): Bổ Sung `ccba-harness peer-mcp` Thuần Thư Viện Chuẩn Cho Điều Phối Peer Ngoài Sandbox Proxy

> **Pull Request Đã Hợp Nhất:** [#974](https://github.com/vvChu/ccba-agent-platform/pull/974) (`92d0be04`, `--merge --delete-branch` theo `RULE-2.21`, hợp nhất `2026-12-02`) | **Branch:** `feat/peer-mcp-server` (`0c90d0fc`, đã xóa local & remote) | **Base:** `ffffadd7`
>
> **Trạng thái chung:** ✅ **PR #974 MERGED (`--merge --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS, `verify-patch --preset code --target packages/ccba-harness` `4/4` PASS (`38/38` `test_peer_mcp` + `test_cli_contract_parity` + `test_pep562_lazy_seams`), `peer-gate` `8/8` PASS, `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 974` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`PUBLIC_API_SEAM`, `HUB_CONSTITUTION`, `Streak: 10`), Live `call_mcp_tool` (`dry_run` + `audit_direct` qua `:8090` `APPROVE`) PASS, `git cat-file -e ffffadd79b96bcbb8534ef202a9067d175414a95^{commit}` Exit `0`, POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#974`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. `stdio` MCP Server (`peer-mcp`)** | [`peer_mcp.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer_mcp.py#L1-L308) | Triển khai JSON-RPC 2.0 `stdio` MCP server thuần stdlib (`0` dependency thứ ba mới), chuyển hướng `fd 1 -> fd 2` bảo vệ kênh wire, luồng worker kèm `dispatch_lock`/`write_lock` giữ `ping` không chặn trong phiên `peer_dispatch`/`peer_co_review` dài, kiểm tra khử null-byte/newline và schema `additionalProperties: false`. | Verified |
| **2. CLI, Lazy Seam & Provenance** | [`cli/core.py`](../../../packages/ccba-harness/src/ccba_harness/cli/core.py#L85-L89), [`__init__.py`](../../../packages/ccba-harness/src/ccba_harness/__init__.py#L1-L260), [`AGENTS.md`](../../../packages/ccba-harness/AGENTS.md#L5-L6), [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md#L1-L35) | Đăng ký subcommand `peer-mcp` / `mcp-peer` và lazy seam `run_peer_mcp_cli` (`246` exports), đồng bộ `catalog.yaml`, `docs/index.html`, cùng `sync_commit` (`ffffadd79b96bcbb8534ef202a9067d175414a95`) và `covered_sha256` cho `core.py`. | Verified |
| **3. Quy Ước Vận Hành (`PEER_HANDSHAKE`)** | [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L68) | Hướng dẫn cấu hình `ccba-peer` (`command: "<hub_path>/.venv/bin/ccba-harness"`, `args: ["peer-mcp"]`, `"timeoutSeconds": 960`, `"background": "always"`) trong `~/.gemini/config/mcp_config.json` cho Antigravity App `v2.37.0+` Linux mà không can thiệp biến proxy của `run_command`. | Verified |
| **4. Unit Tests & Parity** | [`test_peer_mcp.py`](../../../packages/ccba-harness/tests/test_peer_mcp.py#L1-L385), [`test_cli_contract_parity.py`](../../../packages/ccba-harness/tests/test_cli_contract_parity.py#L1-L90), [`test_pep562_lazy_seams.py`](../../../packages/ccba-harness/tests/test_pep562_lazy_seams.py#L1-L60) | Kiểm thử vòng đời JSON-RPC `initialize`/`ping`/`tools/list`/`tools/call`, cách ly ô nhiễm `stdout`, từ chối đồng thời song song an toàn, từ chối tham số không hợp lệ, và đồng bộ `246` lazy seams (`38/38` PASS trong `0.24s`). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Pre-Release TRIHT & Hậu Hợp Nhất — PR `#974` (`ADR-0058` / `ADR-0067`)

- **TRIHT Pre-Release (`Cổng 0.1–0.3` trên worktree `0c90d0fc`):** `check_release_cleanliness.py --phase pre` & `--phase post` **PASS**; `11/11` package & script suites PASS (`ccba-ai`, `ccba-diagram`, `ccba-harness`, `ccba-legal-intel`, `ccba-maskara`, `ccba-notebooklm`, `ccba-ooxml`, `ccba-pdf-prep`, `ccba-qc-core`, `mdconverter`, `scripts`; `root-tests` đạt `645 passed, 1 skipped` trong sandbox và `100%` xanh trên GitHub Actions CI Python 3.10–3.12).
- **GitHub Actions & AI Review:** `8/8` CI checks PASS (`Py 3.10/3.11/3.12`, `Deterministic Parity`, `Lint Markdown`, `Security & Privacy`, `Documentation Check`, `PR Danger Triage`); `audit_pr_comments.py --pr 974` Exit `0`.
- **Thực Thi Thực Tế & Hậu Hợp Nhất trên `main @ 92d0be04`:** Chuyển cấu hình `ccba-peer` sang bản thực thi chính thức `.venv/bin/ccba-harness peer-mcp`, xác minh `call_mcp_tool` (`dry_run` + `audit_direct` qua `:8090` đạt `Verdict: APPROVE`), `git cat-file -e ffffadd79b96bcbb8534ef202a9067d175414a95^{commit}` Exit `0`, và `compile_catalog.py --check` trả về `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Hardening `signoff_diff`, Local Resume Guard & Cooldown TTL (`PR #972`)
### Fix(harness): Bổ Sung `gemini-4-carbon-high` cho `signoff_diff`, Bảo Vệ Ngữ Cảnh Local Khi `--resume` & Cooldown TTL Động

> **Pull Request Đã Hợp Nhất:** [#972](https://github.com/vvChu/ccba-agent-platform/pull/972) (`8b06afa8`, `--squash --delete-branch`, hợp nhất `2026-12-02`) | **Branch:** `fix/peer-signoff-resume-and-cooldown-hardening` (`7a048843`, đã xóa local & remote) | **Base:** `58037313`
>
> **Trạng thái chung:** ✅ **PR #972 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS, `verify-patch --preset code --target packages/ccba-harness` `4/4` PASS (`831 passed, 6 skipped, 81 deselected`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 972` Exit `0`, `door-triage` `ONE_WAY_DOOR` (`PUBLIC_API_SEAM`, `Streak: 9`), Outside Check Replay (`8f077453` / `fe7cb351` / `50b7aff8`) PASS, `validate_docs.py --changed` Exit `0`, POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#972` (`Q1`–`Q5`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. `signoff_diff` Tier 3 (`Q2`)** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L315-L324) | Chèn `gemini-4-carbon-high` trước `gemini-4-hydrogen-xhigh` trong `PROFILE_SPECS["signoff_diff"]["fallback_models"]` để bảo toàn KV-cache Pass 1 mà không phá invariant khôi phục chéo họ trong `apply_session_sticky_affinity()`. | Verified |
| **2. Local Resume Context Guard (`Q3`)** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L349-L393), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L174-L180) | Tách `_load_session_usage_data()` và thêm `estimate_parent_session_context_tokens()` (`inputTokens // max(1, modelCalls) + outputTokens`); loại `local-*` trong `_apply_local_size_guard()`, `filter_candidates_for_dispatch()`, `prepare_invoke_context()` (`45` dòng, `599` LOC) và `--dry-run` khi vượt `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS` (`18000`). | Verified |
| **3. Gateway Cooldown TTL Động (`Q4`)** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L115-L143) | Parse `Cooldown wait <N>s` trong `_resolve_cooldown_ttl()` khi không có `CCBA_PEER_COOLDOWN_TTL` override, kẹp trong `[60s, CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL]` (trần `7200s`); lỗi không có `Cooldown wait` giữ `1800s`. | Verified |
| **4. Quy Ước Vận Hành (`Q5`)** | [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L57-L68) | Ghi nhận bảng `signoff_diff`, TTL động, `CCBA_PEER_LOCAL_RESUME_MAX_TOKENS`, và cấu hình **Permission Preset** (**Request Review** / **Turbo**) trên Antigravity App cho `SANDBOX_PROXY_BLOCKED` (giữ `"write_file"` và `--reasoning-effort`). | Verified |
| **5. Unit Tests** | [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L1267-L1275), [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1792-L1904), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py#L637-L692) | Phủ đầy đủ chuỗi `signoff_diff`, `Cooldown wait` clamp/override, guard `--resume` lớn/nhỏ/fail-open, và `--dry-run` CLI. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Pre-Release TRIHT & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **TRIHT Pre-Release (`Cổng 0.1–0.3` trên worktree `7a048843`):** `check_release_cleanliness.py --phase pre` & `--phase post` **PASS**; `verify-patch --preset code --target packages/ccba-harness` **4/4 PASS** (`ruff check`, `ruff format --check`, `mypy packages/ccba-harness/src/ --follow-imports=silent`, `pytest packages/ccba-harness/tests -q`: **`831 passed, 6 skipped, 81 deselected`**).
- **GitHub Actions & AI Review:** `8/8` CI checks PASS (`Py 3.10/3.11/3.12`, `Deterministic Parity`, `Lint Markdown`, `Security & Privacy`, `Documentation Check`, `PR Danger Triage`); `audit_pr_comments.py --pr 972` Exit `0`.
- **Replay & Hậu Hợp Nhất trên `main @ 8b06afa8`:** `estimate_parent_session_context_tokens("8f077453-...") == 192159`, `_resolve_cooldown_ttl(fe7cb351) == 7200.0`, `_resolve_cooldown_ttl(50b7aff8) == 1800.0`, `compile_catalog.py --check` trả về `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Follow-up Hardening Cơ Chế Phối Hợp Peer (`PR #967`)
### Fix(harness): Nhận Diện `retry_state(type="retrying")` 429, Live `active_model` Trong `status.json` & Cảnh Báo `--dry-run`

> **Pull Request Đã Hợp Nhất:** [#967](https://github.com/vvChu/ccba-agent-platform/pull/967) (`9e721f34790140a0c7230710cbbcc4bbd9a6b0bd`, `--squash --delete-branch`, hợp nhất `2026-12-02T07:53:04+07:00`) | **Branch:** `fix/peer-followup-hardening-retrying-live-model` (`c745b6f6`, đã xóa local & remote) | **Base:** `03531109`
>
> **Trạng thái chung:** ✅ **PR #967 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS; `root-tests`: `647 passed, 1 skipped, 10 deselected` `30.54s` / `31.19s` tổng), `142/142` `test_peer*.py` PASS (`2.74s`), `verify-patch --preset ci` `7/7 PASS`, `verify-patch --preset code` `3/3 PASS`, `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED` trên `c745b6f6`; đã vá `4762301298`), `audit_pr_comments.py --pr 967` Exit `0`, PEER PLAN AUDIT `99254f25` `APPROVE_PLAN`, POST-IMPL `arch_audit` `b0699605` `APPROVE`, OUTSIDE CHECKS `1–2` PASS, `door-triage` `ONE_WAY_DOOR` (`Streak: 9`), POST-MERGE `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#967`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. `retry_state(type="retrying")` 429 Fallback (`#1`)** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L262-L300) | Bổ sung tầng fallback thứ 3 (`turn_completed > exhausted > retrying > legacy`) chỉ kích hoạt khi `retrying_idx >= 0 and retrying_idx == len(events) - 1` (`797/800` LOC), chống cooldown giả khi có tiến triển hoặc subtype `retry_state` khác phía sau. | Verified |
| **2. Live `active_model` Trong `status.json` (`#2`)** | [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L290-L420), [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L718-L726) & [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L380-L400) | Thêm kwarg `active_model: str \| None = None` và callback `on_candidate_start` (bọc `try/except Exception`) đồng bộ model đang chạy chỉ khi `pending_grok` khác rỗng; bỏ sync dư trước `try:` trong `invoke_grok_cli`, trả về `latest_verdict.model` trong `finally:` (`795/800` & `771/800` LOC, `0` đổi `peer.__all__`). | Verified |
| **3. `--dry-run` Triage Parity (`#3`)** | [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L201-L245) | Gọi `_check_signoff_triage_tags` trong `_print_dispatch_dry_run` phát `[WARN-SIGNOFF-MISSING-TRIAGE]` ra `stderr`, giữ `stdout` sạch và `exit 0` (`756/800` LOC). | Verified |
| **4. Bộ Kiểm Thử & Decision Log** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1104-L1539), [`test_peer_telemetry.py`](../../../packages/ccba-harness/tests/test_peer_telemetry.py#L1385-L1396), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py#L194-L226) & [Decision Log](../../../.md/knowledge/decisions/2026-12-01_peer_coordination_followup_hardening_grilling_resolution.md) | Phủ đầy đủ `C-05 (a)–(d)`, lặp `retrying`, `recovered`, failover 2 ứng viên, và dùng timestamp UTC động theo phản hồi CodeRabbit. | Verified |

---

## 2. Giải Trình Phản Hồi AI Reviewer (`PR #967`)

| Nguồn / Comment ID | Vị Trí | Phân Loại & Xử Lý |
| :--- | :--- | :--- |
| **CodeRabbit Inline `4762301298`** *(Major · Functional Correctness)* | [`test_peer_failover.py#L1501`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1501) (và `#L1111`) | **VALID — Đã sửa:** Chuyển cả hai `timestamp` tĩnh (`"2026-12-01T21:50:00+07:00"` và `"2026-12-01T08:00:00+07:00"`) sang `datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")` để prompt luôn nằm trong cửa sổ `PENDING_QUEUE_TTL_SECONDS = 86_400.0` (24h). |

---

## 3. Bằng Chứng Kiểm Chứng Pre-Release TRIHT & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **TRIHT Cổng 0.1–0.3 (`c745b6f6`):** `check_release_cleanliness.py --phase pre` & `--phase post` **PASS**; `run_isolated_tests.py --all --stress` (`NO_PROXY=127.0.0.1,localhost`) **12/12 targets PASS** (`ccba-ai` `4.06s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.71s`, `ccba-legal-intel` `49.06s`, `ccba-maskara` `0.30s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.02s`, `ccba-pdf-prep` `9.64s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.26s`, `scripts` `16.76s`, `root-tests` **`647 passed, 1 skipped, 10 deselected` in `30.54s`** / `31.19s`).
- **GitHub Actions & AI Review (`c745b6f6`):** `8/8` CI checks PASS (`CodeRabbit SKIPPED` trên commit bổ sung), `audit_pr_comments.py --pr 967` Exit `0` (`CLEAN`), `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`PUBLIC_API_SEAM`, `Streak: 9`).
- **Hậu Hợp Nhất trên `main @ 9e721f34`:** `compile_catalog.py --check` trả về `[OK] [Catalog Compiler] catalog.yaml is 100% in-sync with frontmatters and packages.`

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Wave 3 Skills & Eval Hardening (`PR #961`, `PR #962`, `PR #963`)
### Fix(evals+skills+harness): AutoItemScorer Hard Gate, Hub/Spoke Dual-Paths & Fleet/Economy Guards

> **Pull Requests Đã Hợp Nhất:**
> - [#961](https://github.com/vvChu/ccba-agent-platform/pull/961) (`f7ffc6a3e443d63b044e1f62da45fb93e8767075`, `--squash --delete-branch`, hợp nhất `2026-12-01T10:28:12Z`) | **Branch:** `fix/wave3-pr1-eval-auto-scorer` (`a80654f2`, đã xóa local & remote) | **Base:** `d73456c4`
> - [#962](https://github.com/vvChu/ccba-agent-platform/pull/962) (`bb982342c5655bc63d1220fc5830f17c341fd0f3`, `--merge --delete-branch` theo `RULE-2.21`, hợp nhất `2026-12-01T10:28:18Z`) | **Branch:** `fix/wave3-pr2-skill-spoke-paths` (`9a730b96`, đã xóa local & remote) | **Base:** `f7ffc6a3`
> - [#963](https://github.com/vvChu/ccba-agent-platform/pull/963) (`942ff7691e1577c94d39f14fd45b22f0e661636b`, `--squash --delete-branch`, hợp nhất `2026-12-01T10:28:25Z`) | **Branch:** `fix/wave3-pr3-fleet-economy-guards` (`95b6e536`, đã xóa local & remote) | **Base:** `bb982342`
>
> **Trạng thái chung:** ✅ **PR #961, #962, #963 MERGED, TRIHT CỔNG 0.1–0.3 PASS TRÊN CẢ 3 WORKTREE (`12/12` TARGETS; `root-tests`: `647 passed, 1 skipped, 10 deselected` `31.67s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0`, Peer Plan Audit `2abfdc64` → `f209f878` `APPROVE_PLAN` (`0` Blocking), `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true` 3/3), Post-Merge `compile_catalog.py --check` `[OK]`, `token_economy.py check-ratchet` `[OK] (77 skills)`, `22/22` `verify-ccba-{grilling,implement,create-pr}` PASS, Outside Check `total_spokes: 6` & `scan_all_skills_economy(Path(".")) == 77` PASS**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — Wave 3 (`PR #961`..`#963`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Eval & `AutoItemScorer` (`#961`)** | [`runner.py`](../../../packages/ccba-harness/src/ccba_harness/evals/runner.py#L303-L355), [`test_auto_item_scorer.py`](../../../packages/ccba-harness/tests/test_auto_item_scorer.py), [`test_cli.py`](../../../packages/ccba-harness/tests/test_cli.py#L107-L149) & [`test_tuner.py`](../../../packages/ccba-harness/tests/test_tuner.py#L759-L763) | Tách `auto_tune=True` (truyền `explicit_scorers` để `tuner.py:123` dùng `get_default_domain_scorers(skill)`) khỏi `auto_tune=False` (giữ `AutoItemScorer`); bổ sung `_evaluate_assertions_gate` (`metadata.assertions` Hard Gate, fail-closed `UNSUPPORTED_ASSERTIONS`), cache `LLMRubricScorer`, fail-closed `UNSCORED_DICT_GOLDEN`, cô lập `test_cli.py:107-127` (`S1`), thêm `10` unit tests trên `eval_legal_intel.json` / `eval_ccba_ask.json` / `eval_platform_tooling.json` (`111/111` PASS, `7/7` `verify-patch --preset ci`). | Verified |
| **2. Dual-Path Spoke & Glob Guard (`#962`)** | [`ccba-new-feature`](../../../.agents/skills/ccba-new-feature/SKILL.md#L195), [`ccba-create-pr`](../../../.agents/skills/ccba-create-pr/SKILL.md#L198), [`ccba-implement`](../../../.agents/skills/ccba-implement/SKILL.md#L34), [`platform-loader`](../../../.agents/skills/platform-loader/SKILL.md#L45), [`ccba-grilling`](../../../.agents/skills/ccba-grilling/SKILL.md#L69) & `3` `verify-ccba-*/SKILL.md` | Sửa Dual-Path Hub/Spoke (`.github/bugbot-rules.md` \| `.agents/rules/bugbot-rules.md`, `scripts/_guardrails/*`, `packages/seam-contracts.yaml`) & guard `find`/`ls` trước `read_file` trong Frozen Hunk `ccba-grilling` (`4,199 -> 4,165` tok, `-34` tok), tái neo `sync_commit` (`d73456c4`) & `covered_sha256` (`30/30` PASS, `4/4` `verify-patch --preset skill`). | Verified |
| **3. Fleet Telemetry & Economy (`#963`)** | [`cross_spoke_analytics.py`](../../../scripts/governance/cross_spoke_analytics.py#L21-L24), [`_fleet_scanner.py`](../../../packages/ccba-harness/src/ccba_harness/_fleet_scanner.py#L553-L618), [`economy.py`](../../../packages/ccba-harness/src/ccba_harness/economy.py#L311-L324) & [`test_economy_and_fleet_scanner.py`](../../../packages/ccba-harness/tests/test_economy_and_fleet_scanner.py) | Chèn `HUB_ROOT` vào `sys.path`; fallback `_load_registered_spokes` neo Hub root, dọn `sync`/`sync.*` khỏi `sys.modules` và chỉ log `type(exc).__name__`; `scan_all_skills_economy()` tự neo `.agents/skills` & lọc trên `p.relative_to(root).parts` (`20/20` PASS, `7/7` `verify-patch --preset ci`). | Verified |
| **4. Decision Log & Wiki** | [Biên bản Grilling](../../../.md/knowledge/decisions/2026-12-01_wave3_skills_eval_hardening_grilling_resolution.md), [Index](../../../.md/knowledge/index.md) & [Log](../../../.md/knowledge/log.md) | Ghi nhận đầy đủ `Q1`–`Q4`, Peer Plan Audit 2 vòng (`2abfdc64` → `f209f878`), Outside Checks và backlog P1 (`SkillVersionStore`, `ADR-0034` Non-Destructive Root Pointer Parity). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Giao thức TRIHT Pre-Release (`Cổng 0.1–0.3` trên cả 3 worktree):** `check_release_cleanliness.py --phase pre` & `--phase post` **PASS 3/3**; `run_isolated_tests.py --all --stress` **12/12 targets PASS** trên cả 3 nhánh (`ccba-ai`, `ccba-diagram`, `ccba-harness`, `ccba-legal-intel`, `ccba-maskara`, `ccba-notebooklm`, `ccba-ooxml`, `ccba-pdf-prep`, `ccba-qc-core`, `mdconverter`, `scripts`, `root-tests`).
- **Hậu Hợp Nhất trên `main @ 942ff769`:**
  - `git cat-file -e d73456c4aaf39784d81ff3915e527c56c1c4a4e2^{commit}` Exit `0`; `compile_catalog.py --check` `[OK]`; `token_economy.py check-ratchet` `[OK] (77 skills)`; `verify-ccba-{grilling,implement,create-pr}` **`22 passed in 0.72s`**.
  - **Outside Check #2 (thủ công trên `main`):** `cross_spoke_analytics.py scan --json` (không `PYTHONPATH`) trả **`total_spokes: 6`**; `scan_all_skills_economy(Path("."))` trả **`77`** skills.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Hardening Phối Hợp Peer (`PR #959`)
### Feat(harness): Live Status Sync, Session-Sticky Affinity & Signoff Triage Hardening (`IMP-1..IMP-5`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):**
> - [#959](https://github.com/vvChu/ccba-agent-platform/pull/959) (`3b7b167f362a742ff408ab279a33f8856e34e6f1`, hợp nhất `2026-12-01T03:54:21Z`) | **Branch:** `feat/peer-coordination-hardening` (`082faba4`, đã xóa local & remote) | **Base:** `3a2c9e4f`
>
> **Trạng thái chung:** ✅ **PR #959 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS; `root-tests`: `647 passed, 1 skipped, 10 deselected` `30.46s` / `31.00s` tổng), `141/141` `test_peer*.py` PASS (`2.55s`/`2.76s`), `verify-patch --preset ci` `7/7 PASS`, `verify-patch --preset code` `3/3 PASS`, `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 959` Exit `0`, Outside Check `1be0695e` PASS, Peer Plan Audit `0ef56b5f` → `c3f8223e` `APPROVE_PLAN`, Peer Code Review `6038001d` `0` Blocking, `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`)**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#959`

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Live `status.json` Sync (`IMP-1`)** | [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L776-L788) | Gọi `sync_peer_exchange_dirs` trước `run_candidates_with_failover` và trong khối `finally:` (cả khi `ok == False`), giữ trạng thái `waiting_for_grok` / `in_progress` thuần state-derived (`788/800` LOC, `0` đổi `__all__`). | Verified |
| **2. Session-Sticky & Signoff Triage (`IMP-2`, `IMP-4`)** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L470-L641) & [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L160-L241) | Đọc `eff_resume = opts["resume_session_id"]` (`COND-01`), tra cứu `usage.json` ưu tiên `cwd` URL-encoded (`N-04`, an toàn khi thiếu theo `N-01`, regex chặn glob `COND-03`, prefix boundary `N-03`), ưu tiên Tier 1–2 chéo họ (`[PEER-STICKY]`), đồng bộ `--dry-run` `Model:`/`Command:` (`COND-02`), và phát `[WARN-SIGNOFF-MISSING-TRIAGE]` phi chặn cho `signoff_diff` (`780/800` & `753/800` LOC). | Verified |
| **3. Prose↔YAML & Docs (`IMP-3`, `IMP-5`)** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L156-L165), [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L156) & [Biên bản Grilling](../../../.md/knowledge/decisions/2026-12-01_peer_coordination_hardening_grilling_resolution.md) | Neo quy tắc Prose↔YAML `blocking: true` vào khung 4 lớp lỗi trong `AUDIT_BASE_SYSTEM_PROMPT` (`764/800` LOC), sửa doc drift `64 KB -> 128 KB` (`+1 B` trên tệp rules), cập nhật quy ước sticky/cache/kỷ luật Pass 2+ trong `PEER_HANDSHAKE.md` và ghi biên bản Grilling vào `.md/knowledge/`. | Verified |
| **4. Bộ Kiểm Thử Đơn Vị & CLI** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1095-L1333), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py#L542-L606) & [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L1059-L1063) | Phủ đầy đủ live `status.json` mid-run & `finally`, sticky Tier 1–2 qua CLI/YAML/auto-discovery/opt-out `"new"`, prefix boundary `grok-4` vs `grok-40`, thiếu `usage.json`, `--dry-run`, và `[WARN-SIGNOFF-MISSING-TRIAGE]`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Outside Check:** `pytest packages/ccba-harness/tests/test_peer*.py -q`: **`141 passed`** (`2.55s`/`2.76s`); `verify-patch --preset ci`: **`7/7 PASS`** (`mypy` `0` errors, `ruff`, `validate_skills --enforce-gpi`, `compile_catalog --check`, `sync_hub_adr_matrix --check`); `verify-patch --preset code` sau rebase `9c9b5501`: **`3/3 PASS`**; `sanitize_review_diff.py --check`: **`[PASS]`**; Outside Check trên phiên thật `1be0695e` (`CCBA_PEER_IGNORE_COOLDOWN=1 --dry-run`): in `[DRY-RUN] Model: claude-opus-5-5-high`, `[DRY-RUN] Session-Sticky: claude-opus-5-5-high (resumed 1be0695e)`, `[DRY-RUN] Effective Chain: claude-opus-5-5-high -> grok-4.7 -> gemini-4-hydrogen-xhigh -> local-coder`.
- **Peer Audit & Review Độc Lập:** Peer Plan Audit 2 vòng (`0ef56b5f` → `c3f8223e`, `claude-opus-5-5-high [FALLBACK]`): **`APPROVE_PLAN`**, Risk `2`, **`0` Blocking**; Peer Code Review (`arch_audit`, phiên mới `6038001d`): **`APPROVE_WITH_CONDITIONS`**, Risk `2`, **`0` Blocking** (`N-IMPL-01..05`).
- **Giao thức TRIHT Pre-Release (`082faba4`, Cổng 0.1–0.3):** Cổng 0.1 **PASS**; Cổng 0.2 `run_isolated_tests.py --all --stress` **12/12 targets PASS** (`ccba-ai` `5.02s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.59s`, `ccba-legal-intel` `49.10s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.27s`, `ccba-pdf-prep` `9.70s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.36s`, `scripts` `17.03s`, `root-tests` **`647 passed, 1 skipped, 10 deselected` in `30.46s`** / `31.00s`); Cổng 0.3 **PASS** (`100% Hermetic`).
- **CI, Triage & Hợp Nhất:** GitHub Actions **8/8 PASS** trên `082faba4`; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`tradeoff_card_valid: true`); `audit_pr_comments.py --pr 959`: Exit `0` (`CodeRabbit SKIPPED`); đã squash-merge vào `main` @ `3b7b167f`, tháo worktree và xóa nhánh `feat/peer-coordination-hardening` local & remote.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Wave 2 (`PR #955` & `PR #956`)
### Feat(evals+skills): Top-5 Tier-1 Evals, Contract Suites & Dormant Skill Scoping

> **Pull Requests Đã Hợp Nhất (`--squash --delete-branch`):**
> - [#955](https://github.com/vvChu/ccba-agent-platform/pull/955) (`3c1ee05a097d07f2fc0153bb4a70e1b542507cb1`, hợp nhất `2026-12-01T00:27:22Z`) | **Branch:** `feat/wave2-top5-evals-and-contracts-pr3` (`8dfd85bc`, đã xóa local & remote) | **Base:** `c576fdeb`
> - [#956](https://github.com/vvChu/ccba-agent-platform/pull/956) (`9d68c746a9787311129a7d835c36f724cce46d03`, hợp nhất `2026-12-01T00:30:31Z`) | **Branch:** `feat/wave2-skill-lifecycle-scoping-pr4` (`30989c30` -> sync `60e5f384`, đã xóa local & remote) | **Base:** `3c1ee05a`
>
> **Trạng thái chung:** ✅ **PR #955 & PR #956 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS TRÊN CẢ HAI (`12/12` TARGETS; `root-tests` `#955`: `645 passed, 1 skipped, 10 deselected` `30.68s`/`31.30s`; `#956`: `639 passed, 1 skipped, 10 deselected` `30.29s`/`30.81s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0` cho cả 2 PR, `verify-patch --preset ci` `7/7 PASS`, `scripts/tests/` `492 passed, 1 skipped, 3 deselected`, `mypy` `0` ERRORS, GPI `#956` `ccba-pptx`: `12.00` / `ccba-promote-sandbox`: `14.00` / `ccba-docs-manager`: `14.00` / `ccba-platform`: `Tier 3`, `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — Wave 2 (`PR #955` & `PR #956`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Tier-1 `TIER_B` Evals (`#955`)** | [`eval_grilling.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_grilling.json), [`eval_release_feature.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_release_feature.json), [`eval_session_retrospective.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_session_retrospective.json) & [`eval_update_spoke.json`](../../../.agents/skills/ccba-eval-gate/test_cases/eval_update_spoke.json) | Nâng `eval_grilling.json` (`5 -> 12` items, cập nhật [`test_nightly_tuner_daemon.py`](../../../scripts/tests/test_nightly_tuner_daemon.py#L311-L312)) và bổ sung 3 bộ Tier-1 (`N=12`, `8` tuning / `4` holdout) cho Top-5 skills. | Verified |
| **2. Zero-LLM Contract Tests & `ccba-ask` L3 (`#955`)** | [`test_ccba_ask_contracts.py`](../../../tests/governance/test_ccba_ask_contracts.py), [`test_ccba_grilling_contracts.py`](../../../tests/governance/test_ccba_grilling_contracts.py), [`test_ccba_release_feature_contracts.py`](../../../tests/governance/test_ccba_release_feature_contracts.py), [`test_ccba_session_retrospective_contracts.py`](../../../tests/governance/test_ccba_session_retrospective_contracts.py), [`test_ccba_update_spoke_contracts.py`](../../../tests/governance/test_ccba_update_spoke_contracts.py) & [`builtin_vs_ccba.md`](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md) | Khóa bất biến `SKILL.md` nguyên văn, `AdaptiveDataSlicer` `TIER_B` (`8`/`4`), giữ fail-closed `UNCONFIGURED` cho `3` skill ít dùng (`ccba-book-compiler`, `ccba-create-verification-skill`, `ccba-vllm-manager`), và thêm `ccba-book-compiler`/`ccba-legal-ingest` vào Level-3 `builtin_vs_ccba.md` (`ccba-ask/SKILL.md` `0` token tăng thêm). | Verified |
| **3. Dormant Skill Lifecycle Scoping (`#956`)** | [`ccba-pptx`](../../../.agents/skills/ccba-pptx/SKILL.md), [`ccba-platform`](../../../.agents/skills/ccba-platform/SKILL.md), [`ccba-promote-sandbox`](../../../.agents/skills/ccba-promote-sandbox/SKILL.md), [`ccba-docs-manager`](../../../.agents/skills/ccba-docs-manager/SKILL.md), [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml) & [`test_skill_lifecycle_scoping.py`](../../../tests/governance/test_skill_lifecycle_scoping.py) | Chuyển `ccba-pptx` sang `bundle: _consulting`, chuyển 3 skill quản trị/nội bộ sang `scope: hub` (giữ `ccba-init-spoke`, `ccba-chrome-debug`, giữ `ccba-platform <= 4,393` tokens và alias trong `coordinator.py`), tái biên dịch `catalog.yaml` (`77` skills) & `docs/`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left Verification (cả `WT3` & `WT4`):** `verify-patch --preset ci` **7/7 PASS** (`ruff check`, `ruff format --check`, `mypy` `0` errors, `pytest`, `validate_skills.py --enforce-gpi` `77/77`, `compile_catalog.py --check`, `sync_hub_adr_matrix.py --check`); `pytest scripts/tests/ -q`: **`492 passed, 1 skipped, 3 deselected`**; `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: cả hai đều `ONE_WAY_DOOR` (`tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release (tuần tự trên isolated worktree `WT3` & `WT4` — Cổng 0.1–0.3):**
  - **PR `#955` (`8dfd85bc`):** Cổng 0.1 **PASS**; Cổng 0.2 `run_isolated_tests.py --all --stress` **12/12 targets PASS** (`ccba-ai` `5.02s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.94s`, `ccba-legal-intel` `50.31s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.27s`, `ccba-pdf-prep` `9.84s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.41s`, `scripts` `16.76s`, `root-tests` **`645 passed, 1 skipped, 10 deselected` in `30.68s`** / `31.30s` tổng); Cổng 0.3 **PASS** (`100% Hermetic`).
  - **PR `#956` (`30989c30`):** Cổng 0.1 **PASS**; Cổng 0.2 `run_isolated_tests.py --all --stress` **12/12 targets PASS** (`ccba-ai` `5.07s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.74s`, `ccba-legal-intel` `51.16s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.07s`, `ccba-pdf-prep` `9.70s`, `ccba-qc-core` `1.16s`, `mdconverter` `2.31s`, `scripts` `16.57s`, `root-tests` **`639 passed, 1 skipped, 10 deselected` in `30.29s`** / `30.81s` tổng); Cổng 0.3 **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** cho cả `#955` (`8dfd85bc` sau rerun job flake `CI/Deterministic Parity`) và `#956` (`60e5f384` sau đồng bộ `main`); `audit_pr_comments.py --pr 955` & `--pr 956`: Exit `0` (`CodeRabbit SKIPPED`, `0` reviews); đã gỡ nhãn `in-progress`, xóa sạch worktrees & nhánh local/remote.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Wave 1 (`PR #952` & `PR #953`)
### Feat(telemetry+retrospective): Harden Skill Telemetry, Effectiveness Probes & Knowledge Mutation CLI

> **Pull Requests Đã Hợp Nhất (`--squash --delete-branch`):**
> - [#952](https://github.com/vvChu/ccba-agent-platform/pull/952) (`d76b464fc9eb9dacfaddeefd27cb83264de311cd`, hợp nhất `2026-11-30T23:05:48Z`) | **Branch:** `feat/skill-telemetry-hardening-pr1` (`29b77c81`, đã xóa local & remote) | **Base:** `f61e880d`
> - [#953](https://github.com/vvChu/ccba-agent-platform/pull/953) (`394c2b25bf8483f258109706637f742e79e91132`, hợp nhất `2026-11-30T23:10:08Z`) | **Branch:** `feat/retrospective-upsert-cli-pr2` (`727525da` -> rebase-sync `5505ac2d`, đã xóa local & remote) | **Base:** `d76b464f`
>
> **Trạng thái chung:** ✅ **PR #952 & PR #953 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS TRÊN CẢ HAI (`12/12` TARGETS; `root-tests` `#952`: `635 passed, 1 skipped, 10 deselected` `30.69s`/`31.21s`; `#953`: `636 passed, 1 skipped, 10 deselected` `30.29s`/`30.86s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0` cho cả 2 PR, `verify-patch --preset ci` `7/7 PASS`, `scripts/tests/` `492 passed, 1 skipped, 3 deselected`, `mypy` `0` ERRORS, GPI `#953` `12.00` (`Tier 2B`, `ALLOWED`), `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — Wave 1 (`PR #952` & `PR #953`)

| Thành Phần | Tệp Thay Đổi | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Nightly Skill Ledger & Fleet `NO_DATA` Fix (`#952`)** | [`_fleet_scanner.py`](../../../packages/ccba-harness/src/ccba_harness/_fleet_scanner.py#L399-L420), [`run_nightly_tuner.sh`](../../../scripts/cron/run_nightly_tuner.sh) & [`audit_skill_effectiveness.py`](../../../scripts/governance/audit_skill_effectiveness.py) | Nối `--sync-ledger` (`--quiet-minutes 360`) vào `run_nightly_tuner.sh` Phase 2 để đồng bộ `.md/telemetry/skill_invocations.jsonl` (`3,326` events / `604` transcripts); sửa `_is_empty_summary_payload()` / `_try_parse_summary_json()` rơi qua HTML fallback trước khi kết luận `NO_DATA`, khử ghost `0-session / Compliant` across `6/6` Spokes. | Verified |
| **2. Behavioral Probes & Terminal/Router KPIs (`#952`)** | [`_turn_probes.py`](../../../packages/ccba-harness/src/ccba_harness/evals/_turn_probes.py), [`_turn_stream.py`](../../../packages/ccba-harness/src/ccba_harness/evals/_turn_stream.py#L281-L329), [`miner.py`](../../../packages/ccba-harness/src/ccba_harness/evals/miner.py) & [`skill_effectiveness_config.yaml`](../../../scripts/governance/skill_effectiveness_config.yaml) | Chuẩn hóa `_turn_stream` schema v2 (`implicit_skill_reads`, `subagent_skill_reads`, giữ default `min_quiet_minutes=0.0`), tách stateless probes về `_turn_probes.py` qua `miner.__all__`, externalize phân loại Terminal vs Router ra YAML, allowlist `.system_generated/scratch/` cho `ccba-code-review`, tách `TOOL_FRICTION` khỏi `UNEXPECTED_TOOL_ERROR` (`40` unit tests + Quyết sách Grilling `2026-11-30`). | Verified |
| **3. Byte-Exact Upsert/Append CLI & L3 Reference (`#953`)** | [`compact_session_learnings.py`](../../../scripts/governance/compact_session_learnings.py#L529-L615), [`SKILL.md`](../../../.agents/skills/ccba-session-retrospective/SKILL.md) & [`knowledge_mutation_cli.md`](../../../.agents/skills/ccba-session-retrospective/references/knowledge_mutation_cli.md) | Bổ sung `--upsert-rule` (trần chính xác `10,240` bytes, active invariant + dropped-rule guard) và `--append-entry --entry-target history\|log` cùng I/O nguyên tử `newline=""` & `_is_rule_deprecated` nhận `[OLD ...]`; trích xuất cú pháp CLI sang Level-3 `knowledge_mutation_cli.md`, nâng `ccba-session-retrospective` lên `v1.7.5` (`6,517 / 6,584` tokens, `16` tests PASS). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left Verification (cả `WT1` & `WT2`):** `verify-patch --preset ci` **7/7 PASS** (`ruff check`, `ruff format --check`, `mypy` `0` errors, `pytest`, `validate_skills.py --enforce-gpi` `77/77`, `compile_catalog.py --check`, `sync_hub_adr_matrix.py --check`); `pytest scripts/tests/ -q`: **`492 passed, 1 skipped, 3 deselected`**; `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: cả hai đều `ONE_WAY_DOOR` (`tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release (tuần tự trên isolated worktree `WT1` & `WT2` — Cổng 0.1–0.3):**
  - **PR `#952` (`29b77c81`):** Cổng 0.1 **PASS**; Cổng 0.2 `run_isolated_tests.py --all --stress` **12/12 targets PASS** (`ccba-ai` `5.12s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.65s`, `ccba-legal-intel` `52.03s`, `ccba-maskara` `0.30s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `5.97s`, `ccba-pdf-prep` `9.69s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.31s`, `scripts` `16.71s`, `root-tests` **`635 passed, 1 skipped, 10 deselected` in `30.69s`** / `31.21s` tổng); Cổng 0.3 **PASS** (`100% Hermetic`).
  - **PR `#953` (`727525da`):** Cổng 0.1 **PASS**; Cổng 0.2 `run_isolated_tests.py --all --stress` **12/12 targets PASS** (`ccba-ai` `4.97s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.05s`, `ccba-legal-intel` `51.27s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.27s`, `ccba-pdf-prep` `9.69s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.41s`, `scripts` `16.65s`, `root-tests` **`636 passed, 1 skipped, 10 deselected` in `30.29s`** / `30.86s` tổng); Cổng 0.3 **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** cho cả `#952` (`29b77c81`) và `#953` (`5505ac2d` sau đồng bộ `main`); `audit_pr_comments.py --pr 952` & `--pr 953`: Exit `0` (`CodeRabbit SKIPPED`, `0` reviews); đã gỡ nhãn `in-progress`, xóa sạch worktrees & nhánh local/remote.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #949`
### Fix(governance): Support `--root`/CWD in `wiki_health_linter` & Dynamic Paths for `DocumentAuditor`

> **Pull Request Đã Hợp Nhất (`--squash`):** [#949](https://github.com/vvChu/ccba-agent-platform/pull/949) (`43716d736860abb2564f7ff2e8f59f0cb665e52b`, hợp nhất `2026-11-30T11:20:21Z`, đóng [#948](https://github.com/vvChu/ccba-agent-platform/issues/948)) | **Branch:** `fix/issue-948-wiki-health-linter-spoke-root` (`7e4877cf`, đã xóa local & remote) | **Base:** `6632f038`
> **Trạng thái chung:** ✅ **PR #949 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.80s`/`31.43s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 949` Exit `0`, `verify-patch --preset code` `5/5 PASS`, `scripts/tests/` `493 passed, 3 deselected`, `mypy` `0` ERRORS, `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#949`

| Thành Phần | Tệp Thay Đổi (`2` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Dynamic `@property` Paths & CLI `--root`** | [`wiki_health_linter.py`](../../../scripts/governance/wiki_health_linter.py#L37-L56) & [`main()`](../../../scripts/governance/wiki_health_linter.py#L275-L300) | Chuyển `knowledge_dir`, `index_file`, `log_file` từ cache tĩnh trong `__init__` sang `@property` tính động từ `self.project_root` (để `DocumentAuditor.project_root` setter cập nhật tức thì); thêm `_parse_args()` với cờ `--root` (mặc định `Path.cwd()`), resolve đường dẫn và trả exit `1` ra `sys.stderr` nếu `--root` không phải thư mục hợp lệ, đồng thời giữ fallback `BaseAuditor.__init__` cho Python API. | Verified |
| **2. Regression Unit Tests** | [`test_wiki_health_linter.py`](../../../scripts/tests/test_wiki_health_linter.py#L81-L139) | Bổ sung 4 regression tests (`9 passed` tổng): `test_wiki_health_linter_cli_explicit_root`, `test_wiki_health_linter_cli_defaults_to_cwd`, `test_wiki_health_linter_cli_nonexistent_root_returns_error`, và `test_document_auditor_project_root_setter_refreshes_wiki_linter`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`7e4877cf`):** `verify-patch --preset code --target scripts/governance/wiki_health_linter.py`: **5/5 PASS** (`38,830.7 ms` — `pytest` governance `66 passed`, `ruff check`, `ruff format --check`, `mypy scripts/governance/wiki_health_linter.py --follow-imports=silent` `0` errors, `pytest tests -q`); `pytest scripts/tests/ -q`: **`493 passed, 3 deselected` (`16.41s`)**; `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`cumulative_streak: 4`, `tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-949` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.57s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.25s`, `ccba-legal-intel` `49.59s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.12s`, `ccba-pdf-prep` `9.74s`, `ccba-qc-core` `1.15s`, `mdconverter` `2.36s`, `scripts` `17.35s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.80s`** / `31.43s` tổng).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 949`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]` và Issue `#948` `CLOSED` (đã gỡ nhãn `in-progress`).

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #946`
### Fix(harness): Align `[PEER-COOLDOWN]` Stderr Cap to 240 Chars & Sync Peer Docs

> **Pull Request Đã Hợp Nhất (`--squash`):** [#946](https://github.com/vvChu/ccba-agent-platform/pull/946) (`89309d1af7e57fcc56f6c3a85c8de222d2225769`, hợp nhất `2026-11-30T10:03:38Z`, `Escaped-From-PR: #939`) | **Branch:** `fix/peer-cooldown-snippet-and-doc-parity` (`8b245c6b`, đã xóa local & remote) | **Base:** `f49a19b1`
> **Trạng thái chung:** ✅ **PR #946 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.94s`/`31.52s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 946` Exit `0`, `verify-patch --preset code` `4/4 PASS` (`12.23s`), `pytest` (peer + guardrails) `98 passed`, `mypy` `0` ERRORS, `validate_docs.py --changed` Exit `0` (`23,999 <= 24,000` bytes), `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#946`

| Thành Phần | Tệp Thay Đổi (`4` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. `[PEER-COOLDOWN]` Stderr Cap & Normalization** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py#L559-L566) | Thay `str(rec.get("reason") or "quota")[:80]` trong `_emit_cooldown_logs()` bằng chuẩn hóa whitespace đơn dòng + giới hạn `DEFAULT_STDERR_SNIPPET_MAX_CHARS` (`240`), fallback `"quota"` khi chuỗi chỉ gồm khoảng trắng — bảo toàn nguyên vẹn `tokens (actual/limit): 634010/600000` trên stderr đồng nhất với `[PEER-FAILOVER]`. | Verified |
| **2. Regression Unit Test (`Incident-to-Eval`)** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L837-L886) | Bổ sung `test_peer_cooldown_stderr_preserves_240_char_quota_snippet_and_single_line` kiểm chứng giữ trọn đoạn quota `> 80` ký tự, gộp xuống dòng về 1 dòng stderr, đúng trần `240` ký tự và fallback `"quota"` khi whitespace-only. | Verified |
| **3. Peer Handshake & Coordination Guardrails Parity** | [`PEER_HANDSHAKE.md`](../../../.md/peer_exchange/PEER_HANDSHAKE.md#L64-L67) & [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md#L150) (`23,999` bytes) | Đồng bộ thông số PR `#937`/`#939`: TTL phân tầng `7200s` (`CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`) cho `subscription:free-usage-exhausted` / `rolling 24-hour window`, trần `280`/`240` ký tự, tag `[PEER-FAILOVER]`/`[PEER-COOLDOWN]` và `peers.grok.name` động trong `status.json`; giữ `execution_coordination_guardrails.md <= 24,000` bytes (`RULE-1.25`). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`8b245c6b`):** `verify-patch --preset code --target packages/ccba-harness`: **4/4 PASS** (`13,407.0 ms` — `ruff check`, `ruff format --check`, `mypy packages/ccba-harness/src/ --follow-imports=silent` `0` errors, `pytest packages/ccba-harness/tests -q` `12.23s`); targeted `pytest` (`test_peer_failover.py`, `test_peer.py`, `test_peer_dispatch_cli.py`, `test_peer_telemetry.py`, `test_agent_execution_guardrails.py`): **`98 passed in 2.15s`**; `validate_docs.py --changed`: **Exit `0`** (`execution_coordination_guardrails.md` = `23,999` bytes); `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`HUB_CONSTITUTION`, `cumulative_streak: 8`, `tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-946` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.62s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.49s`, `ccba-legal-intel` `50.12s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.17s`, `ccba-pdf-prep` `10.03s`, `ccba-qc-core` `1.16s`, `mdconverter` `2.36s`, `scripts` `16.96s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.94s`** / `31.52s` tổng).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 946`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]` và không có local issue mở cho PR Fast-Path này.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #944`
### Fix(release): Add `--help` & GraphQL `504` REST Fallback to `audit_pr_comments` & `ccba-release-feature`

> **Pull Request Đã Hợp Nhất (`--squash`):** [#944](https://github.com/vvChu/ccba-agent-platform/pull/944) (`a6ae52e43c2d8693316afeac525a9d158252c083`, hợp nhất `2026-11-29T14:06:11Z`, đóng [#943](https://github.com/vvChu/ccba-agent-platform/issues/943)) | **Branch:** `fix/issue-943-audit-pr-rest-fallback` (`d1aae788` + `806ecbad`, đã xóa local & remote) | **Base:** `a55f9407`
> **Trạng thái chung:** ✅ **PR #944 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.75s`/`31.32s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 944` Exit `0`, `verify-patch --preset skill` `4/4 PASS`, `scripts/tests/` `489 passed, 3 deselected`, `mypy` `0` ERRORS, `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#944`

| Thành Phần | Tệp Thay Đổi (`4` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. CLI `--help` & GraphQL `504` REST Fallback** | [`audit_pr_comments.py`](../../../scripts/validation/audit_pr_comments.py#L184-L207) (`630/800` LOC) | Bổ sung `-h`/`--help` (thoát `0`, giữ fail-closed `--pr --help`); thêm `_is_graphql_transient_error()`, `_parse_github_repo_from_remote()`, `_get_pr_number_via_rest()` (URL-encode `/` thành `%2F`, không dùng `gh repo view`, fail-closed khi detached HEAD/`404`/`PR #504 not found`) và `_fetch_pr_overview_via_rest()` cho `fetch_pr_overview()`. | Verified |
| **2. Regression Unit Tests** | [`test_audit_pr_comments.py`](../../../scripts/tests/test_audit_pr_comments.py#L533-L686) | Bổ sung 5 unit tests (`24 passed` tổng) kiểm chứng `-h`/`--help`, parse remote HTTPS/SSH, độ chính xác matcher transient error, REST fallback `get_current_pr_number()` và tích hợp end-to-end `fetch_pr_overview()` + `audit_pull_request()` khi GraphQL `HTTP 504`. | Verified |
| **3. Skill & Reference REST Fallback 504** | [`SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md#L66-L135) (`v1.3.10`, `3,535/4,000` tok) & [`release_scripts_and_recovery.md`](../../../.agents/skills/ccba-release-feature/references/release_scripts_and_recovery.md#L79-L132) | Bổ sung hướng dẫn REST fallback đồng bộ (không Bashism `$(...)`) cho phát hiện PR, tạo PR idempotent (`GET` trước `POST` + assignee), kiểm tra `check-runs`/`status` fail-closed và merge PR tuân thủ `RULE-2.21`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`d1aae788` / `806ecbad`):** `verify-patch --preset skill`: **4/4 PASS** (`4208.8 ms`); `pytest scripts/tests/ -q`: **`489 passed, 3 deselected` (`16.28s`)** (`test_audit_pr_comments.py`: **`24 passed`**); `ruff check` & `ruff format --check`: **PASS**; `mypy scripts/validation/audit_pr_comments.py`: **`0` errors**; `validate_skills.py --file .agents/skills/ccba-release-feature/SKILL.md`: **PASS** (`3,535 <= 4,000` tokens); `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-944` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.52s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.15s`, `ccba-legal-intel` `50.17s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.35s`, `ccba-ooxml` `6.92s`, `ccba-pdf-prep` `9.73s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.41s`, `scripts` `16.92s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.75s`** / `31.32s` tổng).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 944`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]` và Issue `#943` `CLOSED` (đã gỡ nhãn `in-progress`).

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #941`
### Fix(harness): Normalize `spoke_name` to Lowercase Slug Across POSIX & Windows Paths

> **Pull Request Đã Hợp Nhất (`--squash`):** [#941](https://github.com/vvChu/ccba-agent-platform/pull/941) (`de6c0e727d84eb24bc460cd3eb9c84f0761ac2fd`, hợp nhất `2026-11-29T11:43:14Z`) | **Branch:** `fix/peer-spoke-name-slug-normalization` (`e6c8e1ed` + `46c4eec8`, đã xóa local & remote) | **Base:** `6b79e7fb`
> **Trạng thái chung:** ✅ **PR #941 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `31.01s`/`31.57s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py --pr 941` Exit `0`, `verify-patch --preset code` `4/4 PASS`, `pytest` (`test_peer.py` + `test_peer_dispatch_cli.py`) `64 passed`, `mypy` `0` ERRORS (`111` files), `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#941`

| Thành Phần | Tệp Thay Đổi (`2` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Cross-Platform `spoke_name` Slug Normalization** | [`_peer_models.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py#L182-L194) (`792/800` LOC) | Cập nhật `_sanitize_spoke_slug(v)`: tách đồng bộ cả `/` và `\` (`re.split(r"[/\\]+", raw)`), fail-closed thành `None` với ổ đĩa trần (`re.fullmatch(r"[A-Za-z]:", spoke_base)` cho `C:`, `C:\`), và chuẩn hóa `.lower()` về lowercase slug sạch đường dẫn máy cho `PeerPromptEnvelope`, `PeerVerdictBlock`, `parse_envelope_from_md` và `resolve_spoke_slug_from_path` (chấm dứt lệch `"IDOP-CCBA-WAY"` vs `"idop-ccba-way"`). | Verified |
| **2. Regression Unit Tests** | [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py#L2134-L2178) | Bổ sung `test_sanitize_spoke_slug_lowercase_and_windows_paths` kiểm chứng chữ hoa/hỗn hợp, đường dẫn POSIX (`/home/.../IDOP-CCBA-WAY/`), đường dẫn Windows (`D:\dev\IDOP-CCBA-WAY\\` vượt qua `check_spoke_leakage.py`), trường hợp fail-closed (`None`, `""`, `"C:\\"`, `"C:"`, `"///"`, `".."`), và `resolve_spoke_slug_from_path` trên thư mục `.git` viết hoa. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`e6c8e1ed` / `46c4eec8`):** `verify-patch --preset code --target packages/ccba-harness/src/ccba_harness/_peer_models.py`: **4/4 PASS**; `pytest packages/ccba-harness/tests/test_peer.py packages/ccba-harness/tests/test_peer_dispatch_cli.py -q`: **`64 passed`**; `ruff check` & `ruff format --check`: **PASS**; `mypy packages/ccba-harness/src --follow-imports=silent`: **`0` errors (`111` files)**; `scripts/governance/check_spoke_leakage.py`: **`0` violations**; `scripts/governance/compile_catalog.py --check`: **`[OK]`**; `scripts/governance/check_dependency_contracts.py` (`569` files): **PASS**; `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`cumulative_streak: 9`, `tradeoff_card_valid: true`).
- **Thực chiến trên Spoke `IDOP-CCBA-WAY` (Wave 13C `WF-ARCH-59`):** Cả `prompt_grok_wave13c_catalog_batch_seeder_impl_review.md` và `grok_wave13c_catalog_batch_seeder_impl_review.md` tự chuẩn hóa thành `spoke_name: idop-ccba-way` (với `arch_audit` `APPROVE`, `risk: 2`, `0` blocking, kết hợp cooldown 2h `d563de9b`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-941` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.52s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.34s`, `ccba-legal-intel` `48.77s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.37s`, `ccba-pdf-prep` `9.98s`, `ccba-qc-core` `1.11s`, `mdconverter` `2.61s`, `scripts` `17.01s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `31.01s`** / `31.57s` tổng).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 941`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #939`
### Fix(harness): Tiered 24h Subscription Cooldown TTL & Preserved Quota `actual/limit` Snippet

> **Pull Request Đã Hợp Nhất (`--squash`):** [#939](https://github.com/vvChu/ccba-agent-platform/pull/939) (`b10493f0b2cd3fc5b097ccd11975d9db226b842d`, hợp nhất `2026-11-29T10:35:44Z`) | **Branch:** `fix/peer-failover-tiered-cooldown` (`d563de9b`, đã xóa local & remote) | **Base:** `feb6c142`
> **Trạng thái chung:** ✅ **PR #939 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.93s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0`, `verify-patch --preset ci` `7/7 PASS`, `--preset code` `4/4 PASS`, `ccba-harness` `800 passed, 6 skipped, 81 deselected`, `mypy` `0` ERRORS (`111` files), `door-triage` `ONE_WAY_DOOR` (`tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#939`

| Thành Phần | Tệp Thay Đổi (`2` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Tiered Subscription Cooldown TTL & Snippet Bounds** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`646/800` LOC) | Thêm `_resolve_cooldown_ttl(reason)`: giữ `1800s` (`CCBA_PEER_COOLDOWN_TTL`) cho burst 429 và nâng lên `7200s` (`DEFAULT_SUBSCRIPTION_COOLDOWN_TTL_SECONDS`) khi lỗi khớp `subscription:free-usage-exhausted` hoặc `rolling 24-hour window`, hỗ trợ override độc lập qua `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`, giữ tương thích ngược khi đặt tường minh `CCBA_PEER_COOLDOWN_TTL` và kill-switch `0`. Nới giới hạn cắt lỗi lên `280` ký tự (`DEFAULT_ERROR_SNIPPET_MAX_CHARS`) và `240` ký tự cho stderr (`DEFAULT_STDERR_SNIPPET_MAX_CHARS`) để giữ nguyên thông số `actual/limit` (như `634010/600000`) trong stderr và `.ccba_quota_cooldown.json` (giữ `[PEER-COOLDOWN]` log gọn `[:80]`). | Verified |
| **2. Regression Unit Tests** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py) | Bổ sung `test_tiered_subscription_cooldown_ttl_and_full_quota_snippet` kiểm chứng `5` kịch bản (`1800s` vs `7200s`, override `CCBA_PEER_COOLDOWN_TTL`, override `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`, kill-switch `0`, và giữ nguyên `634010/600000` qua `handle_candidate_failure`). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`d563de9b`):** `verify-patch --preset ci`: **7/7 PASS**; `verify-patch --preset code --target packages/ccba-harness/src/ccba_harness/_peer_failover.py`: **4/4 PASS**; `pytest -q packages/ccba-harness/tests`: **`800 passed, 6 skipped, 81 deselected`** (`11.99s`); `mypy packages/ccba-harness/src --follow-imports=silent`: **`0` errors (`111` files)**; `sanitize_review_diff.py --check`: **`[PASS]`**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`cumulative_streak: 8`, `tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-939` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.47s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.19s`, `ccba-legal-intel` `50.01s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.07s`, `ccba-pdf-prep` `9.78s`, `ccba-qc-core` `1.10s`, `mdconverter` `2.31s`, `scripts` `16.95s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.93s`** / `31.51s` tổng).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py 939`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #937`
### Fix(harness): Structured `updates.jsonl` Failure Classification, Cooldown Visibility & Dynamic `status.json`

> **Pull Request Đã Hợp Nhất (`--squash`):** [#937](https://github.com/vvChu/ccba-agent-platform/pull/937) (`e6a0664d1e852538ac6c8ddee91968e2703a7508`, hợp nhất `2026-11-29T10:01:14Z`) | **Branch:** `fix/peer-failover-json-observability` (`3fe0b1f7` + `c93f9e73`, đã xóa local & remote) | **Base:** `de082d66`
> **Trạng thái chung:** ✅ **PR #937 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `31.05s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0`, POST-IMPL `arch_audit` (`5b9e583a`, `APPROVE`, `risk: 2`, `0` blocking) + `C-01`/`C-02`/`C-03` HARDENING, `mypy` `0` ERRORS (`111` files), `door-triage` PASS (`ONE_WAY_DOOR`, `tradeoff_card_valid: true`), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#937`

| Thành Phần | Tệp Thay Đổi (`12` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Structured `updates.jsonl` & Anti-False-Positive (`Q1`)** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`618/800` LOC) | Thay `_read_session_updates_tail` bằng `UpdatesFailureSignals` + `6` helper `<= 50` LOC (`_clean_error_message`, `_read_jsonl_tail_events` đọc `"rb"` + `seek` + `readline()` `131_072` B + `errors="replace"` + guard `isinstance(params, dict)` `C-01`, `_slice_current_turn`, `_safe_int` `C-02`, `_extract_wasted_usage`, `_signals_from_turn_events`); cô lập lượt hiện tại, allowlist `turn_completed`/`retry_state(exhausted)`, bỏ regex `stdout` tự do + hỗ trợ JSON envelope `stopReason`/`error`, parse `updates.jsonl` 1 lần và log `wasted <N> tok / $<cost>`. | Verified |
| **2. Verdict Aliases, Prompts & `--dry-run` (`Q2`)** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`761/800` LOC), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`749/800` LOC) | Thêm `"REVISE_IMPL"`/`"REVISE_CODE"` $\to$ `"REVISE_PLAN"` vào `_VERDICT_ALIASES` (giữ nguyên `VerdictType`); thêm chỉ thị read-only & `telemetry.session_id` vào `AUDIT_BASE_SYSTEM_PROMPT` / `SYNTHESIS_FALLBACK_PROMPT` (+ `REJECT_PLAN`); tách `_apply_local_size_guard` (pure), log `[PEER-COOLDOWN]` tại `prepare_invoke_context`, tách `_print_dry_run_filter_lines` hiển thị `Size-Guard Dropped`, `Active Cooldowns`, `Effective Chain`. | Verified |
| **3. Dynamic `status.json` & `CombinedTelemetry` (`Q3`)** | [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`766/800` LOC), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`787/800` LOC) | `_build_latest_verdict` đọc an toàn `getattr(verdict.telemetry, "primary_model", None)` (xử lý `CombinedTelemetry`) + thêm `"model"`; `_format_peer_auditor_name` đổi nhãn hiển thị `peers.grok.name` (`COND-08`) sang `"Peer Auditor & Gatekeeper (<model>)"` hoặc `"Peer Auditor & Gatekeeper"`; giữ nguyên `PeerVerdictTelemetry` (`extra="forbid"`) và `turn_count`. | Verified |
| **4. Tests & Decision Log** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py), [`test_peer_dispatch_cli.py`](../../../packages/ccba-harness/tests/test_peer_dispatch_cli.py), [`test_peer.py`](../../../packages/ccba-harness/tests/test_peer.py), [`test_peer_telemetry.py`](../../../packages/ccba-harness/tests/test_peer_telemetry.py), [`2026-11-29_peer_failover_json_classification_and_observability_grilling_resolution.md`](../decisions/2026-11-29_peer_failover_json_classification_and_observability_grilling_resolution.md), [`index.md`](../index.md), [`log.md`](../log.md) | Bổ sung `7` nhóm regression tests + `C-01`/`C-02`/`C-03` edge-case tests (`6ceda4d2`/`b7262ad9`, adversarial false-positive, turn-scoping, oversized single-line fallback, `REVISE_IMPL`, `[PEER-COOLDOWN]`/`--dry-run`, `CombinedTelemetry` & `status.json`) và cập nhật LLM-Wiki. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Phản biện Kế hoạch & Kiểm toán Hậu Triển Khai Chéo Họ (`claude-opus-5-5-high [FALLBACK]`):**
  - Plan Audit: Pass 1 (`0a4f0b64`, `REVISE` `3` blocking `COND-01..03` + `COND-04..09`) $\to$ Pass 2 (`5fbcaa4d`, **`APPROVE_PLAN`**, `risk: 2`, `0` blocking, `COND-P2-01..04`).
  - Post-Impl `arch_audit` (`resume_session_id: "new"` trên `3fe0b1f7`): `5b9e583a-9c2b-402c-88ff-1cfe5c065616`, **`APPROVE`** (`risk_score: 2`, `0` blocking, `[PEER-COOLDOWN]` xác nhận trực tiếp trên `stderr`, `total_tokens: 226792`, `cost_usd: $0.5965`). Đã vá bổ sung `C-01`/`C-02`/`C-03` tại `c93f9e73`.
- **Shift-Left & Scoped Verification (`c93f9e73`):** `verify-patch --preset code --target packages/ccba-harness`: **4/4 PASS** (`ruff check`, `ruff format --check`, `mypy` `0` errors / `111` files, `pytest packages/ccba-harness/tests -q`); `verify-patch --preset code`: **3/3 PASS** (`31.08s`); `check_ast_function_length` (`<= 50` LOC) & `check_module_size_budget` (`<= 800` LOC): **PASS**; `sanitize_review_diff.py --check`: `[PASS]`; `compile_catalog.py --check`: `[OK]`; `check_dependency_contracts.py` (`569` files): **PASS**; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-937` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): **PASS** (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.32s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.24s`, `ccba-legal-intel` `49.96s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.07s`, `ccba-pdf-prep` `9.74s`, `ccba-qc-core` `1.20s`, `mdconverter` `2.31s`, `scripts` `17.06s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `31.05s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): **PASS** (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 937`: Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check`: `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #935`
### Docs(knowledge): Option 3 (`NO-GO`) Grok Claude Routing Research & M80 Gemini Thinking Learnings

> **Pull Request Đã Hợp Nhất (`--squash`):** [#935](https://github.com/vvChu/ccba-agent-platform/pull/935) (`74fe0de60828c08f3cb34015374620f991e1ee37`, hợp nhất `2026-11-29T08:44:22Z`) | **Branch:** `docs/gateway-404-500-research-and-learnings` (`d60f6b51` + `8173b67d`, đã xóa local & remote) | **Base:** `c47d0a30`
> **Trạng thái chung:** ✅ **PR #935 MERGED (`--squash --delete-branch`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.92s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0`, `door-triage` PASS (`TWO_WAY_DOOR`, `tradeoff_card_valid: true`), `wiki_health_linter.py` 100% PASS, `compact_session_learnings.py` `9.83 KB <= 10.0 KB`, `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Tài Liệu & Tri Thức — PR `#935`

| Thành Phần | Tệp Thay Đổi (`5` files) | Nội Dung Tri Thức Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Nghiên cứu Option 3 (`NO-GO`)** | [`research-route-grok-claude-via-litellm-8090.md`](../research_and_studies/research-route-grok-claude-via-litellm-8090.md) (`+127`) | Hợp nhất báo cáo `/ccba-research` phản biện kép từ commit `d129ea65`: kết luận **NO-GO** chuyển model Claude trên Grok CLI sang LiteLLM `:8090` vì `:8045` giữ nguyên native Anthropic Messages API + prompt caching và log `0ms GET /` `404` từ `xai_grok_sampler::prewarm` là vô hại. | Verified |
| **2. Bất biến Active (`RULE-5.8`)** | [`session_learnings.md`](../session_learnings.md#L54) (`10,063` B / `9.83 KB`) | Mở rộng `RULE-5.8 [Think]` ghi nhận cơ chế dùng chung `maxOutputTokens` trên Gemini 3/4, bảng sàn `256/2k/8k/16k/32k`, cấm bơm `minimal` trên Gemini 4, cưỡng chế kép pre-call + deployment, rào guard non-Gemini và đếm `input` cho `/v1/responses`. | Verified |
| **3. Lưu trữ Hồi cứu (`Mục 80`) & Chỉ mục** | [`session_learnings_history.md`](../archive/session_learnings_history.md#L1709), [`index.md`](../index.md#L98), [`log.md`](../log.md#L5-L8) | Ghi biên bản Mục 80 (404 prewarm + Option 2 `~/.grok/config.toml`, Option 3 `NO-GO`, HTTP 500 `dgx-spark-toolkit@5566135` / `PR #306`), đăng ký báo cáo nghiên cứu vào `index.md` và thêm nhật ký `[synthesize]` `2026-11-29`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Governance Linters:** `compact_session_learnings.py --check --max-size-kb 10.0` (`9.83 KB <= 10.0 KB`, `0` drop rule ID); `wiki_health_linter.py` (`100%` PASS); `check_hardcoded_parameters.py --dir .md/knowledge` (`0 violations`); `validate_docs.py --changed` (exit `0`, `0` hard broken-link error); `sanitize_review_diff.py --base origin/main --head HEAD --check` (`[PASS]`); `verify-patch --preset doc` (`31.2 ms`, PASS); `door-triage` (`TWO_WAY_DOOR`, `tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-935` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): PASS (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.47s`, `ccba-diagram` `0.35s`, `ccba-harness` `13.25s`, `ccba-legal-intel` `50.44s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.02s`, `ccba-pdf-prep` `9.69s`, `ccba-qc-core` `1.15s`, `mdconverter` `2.31s`, `scripts` `16.95s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.92s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): PASS (`100% Hermetic`).
- **CI, Catalog & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --repo vvChu/ccba-agent-platform --pr 935` Exit `0` (`CodeRabbit SKIPPED`); hậu hợp nhất `compile_catalog.py --check` `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #933`
### Feat(harness): 4-Tier Cross-Family Peer Failover, Selective Quota Cooldown & Co-Review Fallback Fix

> **Pull Request Đã Hợp Nhất (`--squash`):** [#933](https://github.com/vvChu/ccba-agent-platform/pull/933) (`d2bf4acca087ce1793582956be69befa1f9f11b7`, hợp nhất `2026-11-29T07:47:11Z`) | **Branch:** `feat/peer-4tier-failover-cooldown` (`327d0d2a` + `b6908eda`, đã xóa remote) | **Base:** `2b09abd4`
> **Trạng thái chung:** ✅ **PR #933 MERGED (`--squash`), CROSS-FAMILY PLAN AUDIT (`claude-opus-4-6` 2 Pass `3cb70b2a` $\to$ `1cce1cf9` `APPROVE_PLAN`, `risk_score: 2`, `0` blocking), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `30.99s`), `8/8` CI CHECKS PASS (`CodeRabbit SKIPPED`), `audit_pr_comments.py` Exit `0`, LIVE CANARY `claude-opus-5-5-high` (`1c2af57c`, `reasoning_tokens: 322`, `degraded_reasoning: false`), `door-triage` PASS (`ONE_WAY_DOOR`, Tradeoff Card Valid), `compile_catalog.py --check` `[OK]`**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#933`

| Thành Phần | Tệp Thay Đổi Chính (`16` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Selective Quota Cooldown & Failover Loop** | [`_peer_failover.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (`385/800` LOC), [`peer.py`](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`786/800` LOC) | Lưu cooldown chọn lọc tại `~/.grok/.ccba_quota_cooldown.json` (TTL `1800s`, ghi atomic dưới `FileMutexLock`, cô lập dưới `PYTEST_CURRENT_TEST`) chỉ cho lớp lỗi `QUOTA_EXHAUSTED` từ `stderr`/`stdout`/đuôi `64 KB` của `updates.jsonl`; fail-open khi hết ứng viên; bypass khi có `--model` hoặc `CCBA_PEER_IGNORE_COOLDOWN=1`; lọc prompt `> 40,960 B` khỏi Tier 4 local; sửa lệch `cand_sid` vs `eff_sid` trong `_execute_candidate_once` và giữ `_sync_if_peer_exchange_dir` tường minh cho strict `mypy`. | Verified |
| **2. 4-Tier Cross-Family Profiles & Co-Review Fix** | [`_peer_watchdog.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) (`754/800` LOC), [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py) (`369/800` LOC) | Cấu hình `fallback_models` 4 tầng trên cả `8` `PROFILE_SPECS` (xAI `grok-4.7` $\to$ Anthropic `claude-opus-5-5-high`/`4-6` $\to$ Gemini 4 `carbon`/`hydrogen`/`38-flash` $\to$ Local `qwen-local`/`local-coder`, giữ `deep_spec_audit` fail-closed ở Tier 3); gỡ ép cứng `model=spec.get("model")` trong `_run_co_review_workers`. | Verified |
| **3. Reasoning Telemetry, Advisory & FinOps** | [`_peer_telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) (`755/800` LOC), [`cli/commands/peer.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) (`718/800` LOC), [`telemetry.py`](../../../packages/ccba-harness/src/ccba_harness/telemetry.py) (`760/800` LOC) | Thêm `recover_session_reasoning_tokens(min_tokens=50)` quét ngược `chat_history.jsonl` tới ranh giới `user` gần nhất; gắn `COND-SAME-FAMILY-REVIEW (blocking=False)` khi fallback sang `gemini-*`; thêm `[FALLBACK]`/`[SAME-FAMILY]` & `Fallback Chain` (không gắn `[FALLBACK]` giả khi truyền `--model`); bổ sung rate cards `grok`, `opus`, `carbon`/`hydrogen`/`neon`. | Verified |
| **4. Tests, SOP Guardrails & Decision Log** | [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py) (`7` tests), [`PEER_HANDSHAKE.md`](../../peer_exchange/PEER_HANDSHAKE.md), [`execution_coordination_guardrails.md`](../../../docs/rules/execution_coordination_guardrails.md), [`2026-11-29_peer_4tier_failover_cooldown_grilling_resolution.md`](../decisions/2026-11-29_peer_4tier_failover_cooldown_grilling_resolution.md) | Phủ test failover, cooldown, `updates.jsonl`, `COND-SAME-FAMILY-REVIEW`, `session_id` parity, CLI tags & rate cards; đồng bộ guardrails (`23,937 <= 24,576 B`) và đăng ký LLM-Wiki [`index.md`](../index.md) / [`log.md`](../log.md). | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Phản biện Kế hoạch Chéo Họ (`claude-opus-4-6`):** Pass 1 (`3cb70b2a`, `REVISE_PLAN`, `2` blocking `COND-01..02` + `COND-03..07`) $\to$ Pass 2 (`1cce1cf9`, **`APPROVE_PLAN`**, `Risk: 2`, `0` blocking, `COND-P2-01..04` tiếp thu 100%).
- **Live Canary (`claude-opus-5-5-high`):** Tiền triển khai (`d8f30ecf`, `25.06s`) xác nhận `grok usage` trả `reasoningTokens: 0` dù có `type="reasoning"`; hậu triển khai (`1c2af57c-2c1d-4321-8550-6704ae7c7ad4`) khôi phục **`reasoning_tokens: 322`**, `input_tokens: 14838`, `cached_read_tokens: 13964`, `degraded_reasoning: false`, `[PEER-SUMMARY] ... | Model: claude-opus-5-5-high`.
- **Shift-Left & Scoped Verification:** `verify-patch --preset code`: **3/3 PASSED** (`30690.2 ms`); `mypy`: `Success: no issues found in 7 source files`; `compile_catalog.py --check`: `[OK]`; `check_dependency_contracts.py` (`569` files): PASS; `door-triage --enforce-tradeoff-card`: `ONE_WAY_DOOR` (`tradeoff_card_valid: true`).
- **Giao thức TRIHT Pre-Release trên isolated worktree `/tmp/wt-release-pr-933` (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): PASS (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.27s`, `ccba-diagram` `0.40s`, `ccba-harness` `13.39s`, `ccba-legal-intel` `48.90s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.35s`, `ccba-ooxml` `6.12s`, `ccba-pdf-prep` `9.68s`, `ccba-qc-core` `1.11s`, `mdconverter` `2.41s`, `scripts` `16.90s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `30.99s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): PASS (`100% Hermetic`).
- **CI & AI Review:** GitHub Actions **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --repo vvChu/ccba-agent-platform --pr 933` Exit `0` (CodeRabbit auto-review skipped do repo `<10★`).

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #929` (`#928`)
### Refactor(spoke-sync): Guarded Staged Backup Snapshots & Warn-Only Bootstrap Lockfile Drift

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#929](https://github.com/vvChu/ccba-agent-platform/pull/929) (`1e4b5c38623c324c682831012ea8e728fecb02f4`, hợp nhất `2026-11-27T13:46:00Z`) | **Branch:** `refactor/issue-928-skip-noop-backup-bootstrap-drift` (`9bff1fde` + `0828a71a`, đã xóa local & remote) | **Base:** `1918cebd` | **Issue Đã Đóng:** [#928](https://github.com/vvChu/ccba-agent-platform/issues/928) (`CLOSED`, gỡ `in-progress`, `#issuecomment-7219921208`)  
> **Trạng thái chung:** ✅ **PR #929 MERGED (`--merge`), GROK PLAN AUDIT PASS 3 `APPROVE` (`Risk: 2`, `0` blocking, `25c5bc42`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `31.45s`), `8/8` CI CHECKS PASS, `0` UNRESOLVED PR COMMENTS (`audit_pr_comments.py` Exit `0`), `door-triage` PASS (`ONE_WAY_DOOR`, Tradeoff Card Valid), ALL `verify-ccba-*` `sync_commit` REACHABLE (`git cat-file -e` Exit `0`), `compile_catalog.py --check` `[OK]`, ISSUE #928 CLOSED**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#929` (`#928`)

| Thành Phần | Tệp Thay Đổi Chính (`13` files, `+741/-53`) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Guarded Staged Backup Engine** | [`backup.py`](../../../scripts/spoke/sync/backup.py) (`259/800` LOC), [`coordinator.py`](../../../scripts/spoke/sync/coordinator.py) (`1827/1837` LOC) | Gỡ `create_backup()` khỏi `_prepare_hub_and_backup()` để `catalog_stale` / lỗi cấu hình thoát sớm trước khi tạo snapshot; thêm `create_backup(*, prune: bool = True)`, `stage_backup_if_enabled()`, `should_keep_snapshot()` (so cả action `.agents/*` lẫn byte diff `are_dirs_identical` bắt trọn `audit_spoke_markdown_links` và `--sync-item`), `finalize_backup()` (kiểm `is_relative_to(backup_root)`, nuốt `OSError` khi `rmdir`, chỉ `prune_backups()` khi `keep=True`); luồn `backup=backup` bằng keyword vào cả `_sync_full_bundle` và `_sync_single_item`. | Verified |
| **2. Warn-Only Bootstrap Lockfile Drift** | [`_bootstrap_deps.py`](../../../scripts/spoke/_bootstrap_deps.py) (`242/800` LOC), [`spoke_bootstrap.py`](../../../scripts/spoke/spoke_bootstrap.py) (`791/867` LOC), [`coordinator.py`](../../../scripts/spoke/sync/coordinator.py) | Thêm `parse_requirements_hub_lockfile()` (đa nền tảng `\` $\to$ `/`, `[extras]`, regex chặt `# hub_commit:`), `inspect_hub_git_pyproject_drift()` (`git rev-parse HEAD` & `git diff --name-only <locked>..HEAD -- packages/*/pyproject.toml` với `timeout=5`, cảnh báo riêng khi commit không xác minh được), và `check_bootstrap_lockfile_drift()` nối vào nhánh `import ccba_harness` PASS của `check_spoke_runtime_health()` (`stderr`, `exit code 0`). | Verified |
| **3. Test Suite & Harness Provenance Lock** | [`test_spoke_sync_backup_and_drift.py`](../../../scripts/tests/test_spoke_sync_backup_and_drift.py) (`11` tests), 8 tệp `verify-ccba-*/SKILL.md` | Phủ đủ `catalog_stale`, 3× no-op giữ nguyên 5 snapshot cũ, mutating update/REMOVED/link-fix/`--sync-item`, `dry_run` & `backup=False`, đường dẫn Windows, và 3 trạng thái drift (`exit code 0`); đồng bộ LF SHA-256 `covered_sha256` mới của `coordinator.py` (`ed83238f...`, giữ `sync_commit` trên `main`) trên cả 8 bộ `verify-ccba-*`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Phản biện Kế hoạch (`ONE_WAY_DOOR` / `CROSS_SPOKE_CONTRACT`):** Grok `audit_plan` Pass 1 (`REVISE_PLAN`, 5 blocking) $\to$ `signoff_diff` Pass 2 (`APPROVE_WITH_CONDITIONS`, 1 blocking) $\to$ Pass 3 **`APPROVE`** (`Risk: 2`, `0` blocking, session `25c5bc42-b619-484b-843e-c7e4ea472a8b`).
- **Shift-Left & Scoped Verification (`9bff1fde` + `0828a71a`):**
  - `verify-patch --preset code`: **3/3 PASSED** (`ruff check .`, `ruff format --check .`, `pytest tests/ -q` `635` items); `pytest scripts/tests/ -q`: **`481 passed`** in `10.36s`.
  - AST `<= 50 LOC` (`check_ast_function_length` trên `backup.py`, `coordinator.py`, `_bootstrap_deps.py`): PASS; Module Size Budget (`evaluate_module_budgets`): `0/573` vi phạm.
  - `sanitize_review_diff.py --check`: `[PASS]`; `compile_catalog.py --check`: `[OK]`; `check_dependency_contracts.py` (`567` files): PASS; `door-triage --enforce-tradeoff-card`: PASS (`ONE_WAY_DOOR`).
- **Giao thức TRIHT Pre-Release (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): stash tác vụ song song (`wip: concurrent work before release PR #929`) $\to$ `PASS` (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `5.07s`, `ccba-diagram` `0.30s`, `ccba-harness` `11.95s`, `ccba-legal-intel` `49.50s`, `ccba-maskara` `0.30s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.18s`, `ccba-pdf-prep` `9.70s`, `ccba-qc-core` `1.11s`, `mdconverter` `2.51s`, `scripts` `16.52s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `31.45s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): `PASS` (`100% Hermetic`).
- **CI, AI Review & Hậu Hợp Nhất (`1e4b5c38`, `--merge` theo `RULE-2.21`):**
  - GitHub Actions CI: **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage & Verifier `7/7`, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 929` (và `--require-review`) Exit `0` (CodeRabbit auto-review skipped do repo `<10` sao).
  - Hậu hợp nhất: merge `--merge --delete-branch` tại `1e4b5c38`, xóa nhánh `refactor/issue-928-skip-noop-backup-bootstrap-drift` local & remote, `git cat-file -e` PASS cho toàn bộ `verify-ccba-*` `sync_commit`, `compile_catalog.py --check` `[OK]`, Issue [#928](https://github.com/vvChu/ccba-agent-platform/issues/928) `CLOSED` & gỡ nhãn `in-progress`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #926` (`#918`)
### Docs(skills): Chuẩn Hóa Cổng Kiểm Chuẩn Software Spoke & Điều Hướng Hub-vs-Spoke

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#926](https://github.com/vvChu/ccba-agent-platform/pull/926) (`fb9e1939f96ebe7ac503774a6c3c9cde1f2bad6b`, hợp nhất `2026-11-26T23:26:24Z`) | **Branch:** `docs/issue-918-software-spoke-gates` (`d3af801a` + `ca5d36fd`, đã xóa local & remote) | **Base:** `a120c433` | **Issue Đã Đóng:** [#918](https://github.com/vvChu/ccba-agent-platform/issues/918) (`CLOSED`, gỡ `in-progress`, `#issuecomment-7205553726`)  
> **Trạng thái chung:** ✅ **PR #926 MERGED (`--merge`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `634 passed, 1 skipped, 10 deselected` in `31.30s`), `8/8` CI CHECKS PASS, `0` UNRESOLVED PR COMMENTS (`audit_pr_comments.py` Exit `0`), `door-triage` PASS (`ONE_WAY_DOOR`, Tradeoff Card Valid), `sync_commit` `d3af801a` REACHABLE (`git cat-file -e` Exit `0`), `compile_catalog.py --check` `[OK]`, `sync_spoke.py --all --apply` (`3/6` SUCCESS, `3/6` dirty-tree guarded), ISSUE #918 CLOSED**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#926` (`#918`)

| Thành Phần | Tệp Thay Đổi Chính (`6` files, `+60/-24`) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Software Spoke Shift-Left Gate** | [`ccba-create-pr/SKILL.md`](../../../.agents/skills/ccba-create-pr/SKILL.md) (`1.3.5` $\to$ `1.3.6`) | Tách Bước 1.2 thành **Legal / Knowledge Corpus Spokes** (`scripts/validate_legal_spoke.py`) và **Software / Enterprise Governance Spokes** (`.agents/skills/verify-<spoke>/harness/runner.py` hoặc scoped `pytest` + `scripts/_guardrails/check_spoke_cleanliness.py`); tinh gọn chú thích thừa để hạ dung lượng xuống `4331/4394` LF tokens (`-63` tokens). | Verified |
| **2. Software Spoke Release Gate & `CCBA_HUB_PATH` Guard** | [`ccba-release-feature/SKILL.md`](../../../.agents/skills/ccba-release-feature/SKILL.md) (`1.3.8` $\to$ `1.3.9`) | Tách Cổng 0.2 cho Legal vs Software/Enterprise Governance Spokes; bọc `ensure_single_instance('pytest')` ở Bước 3.1 theo Hub vs Spoke qua `CCBA_HUB_PATH` (0 bashism, tự bỏ qua an toàn khi không có `scripts/eval/*`); ghi rõ `(nếu tại Hub)` cho `compile_catalog.py` ở Bước 3.3 (`3335/4000` LF tokens). | Verified |
| **3. Phân Tách Vòng Đời Hub vs Spoke** | [`ccba-issue-to-hub/SKILL.md`](../../../.agents/skills/ccba-issue-to-hub/SKILL.md) (`1.1.0` $\to$ `1.1.1`) | Phân tách Bước 5 giữa **Triển khai trực tiếp tại Hub** (`/ccba-new-feature #[ISSUE_ID]` $\to$ `/ccba-create-pr` $\to$ `/ccba-release-feature`) và **Đóng góp mã nguồn từ Spoke lên Hub** (`/ccba-graduate-rd --issue #[ISSUE_ID]` $\to$ `/ccba-contribute-to-hub --issue #[ISSUE_ID]`) (`2521/4000` LF tokens). | Verified |
| **4. Provenance Lock & Contract Tests** | [`verify-ccba-create-pr/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-create-pr/SKILL.md) (`1.0.5` $\to$ `1.0.6`), [`test_create_pr_workflow.py`](../../../tests/test_create_pr_workflow.py), [`test_upstream_workflows.py`](../../../tests/test_upstream_workflows.py) | Re-anchor `sync_commit` sang `d3af801a6b732dc4452ae57587ba4ee89d2dfab9` và cập nhật LF SHA-256 `covered_sha256` của `ccba-create-pr/SKILL.md` (`69c93da3...`) ở Commit 2 (`ca5d36fd`); bổ sung contract tests cho cả 3 kỹ năng. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`d3af801a` + `ca5d36fd`):**
  - `validate_skills.py --enforce-gpi`: PASS 3/3 skills; `compile_catalog.py --check`, `compile_skills_docs.py --check`, `scripts/sync_hub_adr_matrix.py --check`: PASS `0` drift.
  - Token ratchet (`test_real_codebase_skill_token_budget_ratchet`): PASS (`ccba-create-pr` `4331 <= 4394`); `verify-patch --preset skill`: **4/4 PASSED** (`4223.1ms`).
  - 5-Block `verify-ccba-create-pr/harness/run_verify_create_pr.py`: **7/7 passed** (`0.72s`); `sanitize_review_diff.py --check`: `[PASS]`; `sync_spoke.py --all --dry-run`: **6/6 Spokes SUCCESS**.
- **Giao thức TRIHT Pre-Release (Cổng 0.1–0.3):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): stash tác vụ song song (`wip: concurrent work before release PR #926`) $\to$ `PASS` (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `6.23s`, `ccba-diagram` `0.35s`, `ccba-harness` `12.45s`, `ccba-legal-intel` `51.00s`, `ccba-maskara` `0.30s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.78s`, `ccba-pdf-prep` `9.75s`, `ccba-qc-core` `1.15s`, `mdconverter` `3.06s`, `scripts` `16.77s`, `root-tests` **`634 passed, 1 skipped, 10 deselected` in `31.30s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): `PASS` (`100% Hermetic`).
- **CI, AI Review & Hậu Hợp Nhất (`fb9e1939`, `--merge` theo `RULE-2.21`):**
  - GitHub Actions CI: **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity, Lint Markdown, PR Danger Triage & Verifier `7/7`, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 926` Exit `0` (CodeRabbit auto-review skipped do repo `<10` sao).
  - Hậu hợp nhất: merge `--merge --delete-branch` tại `fb9e1939`, xóa nhánh `docs/issue-918-software-spoke-gates` local & remote, `git cat-file -e d3af801a6b732dc4452ae57587ba4ee89d2dfab9^{commit}` Exit `0`, Issue [#918](https://github.com/vvChu/ccba-agent-platform/issues/918) `CLOSED` & gỡ nhãn `in-progress`, `compile_catalog.py --check` `[OK]`.
  - Đồng bộ Spokes (`sync_spoke.py --all --apply`): `IDOP-CCBA-WAY`, `ccba-legal-knowledge`, `dgx-spark-toolkit` **SUCCESS**; 3 Spokes (`IBST_UNIFIED_ERP`, `ctymmt_ai_native_organization`, `vvc-second-brain`) được bộ khóa dirty-tree giữ nguyên do có thay đổi `.agents/` chưa commit.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành `PR #921` (`#917`)
### Fix(harness): In `tradeoff_card_errors` Ra `sys.stderr` Trong Nhánh Non-JSON Của `door-triage`

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#921](https://github.com/vvChu/ccba-agent-platform/pull/921) (`b1df59f14c502651f5f35049e4a0d6b70ffe5c5c`, hợp nhất `2026-11-26T14:51:15Z`) | **Branch:** `fix/issue-917-door-triage-stderr` (`cacd81de`, đã xóa local & remote) | **Base:** `cdfd62e3` | **Issue Đã Đóng:** [#917](https://github.com/vvChu/ccba-agent-platform/issues/917) (`CLOSED`, `#issuecomment-7195435414`)  
> **Trạng thái chung:** ✅ **PR #921 MERGED (`--merge`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `ccba-harness` `11.79s`, `root-tests` `626 passed, 1 skipped, 10 deselected` in `29.29s`), `8/8` CI CHECKS PASS, `0` UNRESOLVED PR COMMENTS (`audit_pr_comments.py` Exit `0`), `door-triage` PASS (`ONE_WAY_DOOR`, Tradeoff Card Valid), `sync_commit` `13bec7b4` REACHABLE (`git cat-file -e` Exit `0`), `compile_catalog.py --check` `[OK]`, ISSUE #917 CLOSED**

---

## 1. Tổng Kết Thay Đổi Kỹ Thuật — PR `#921` (`#917`)

| Thành Phần | Tệp Thay Đổi Chính (`4` files, `+167/-3`) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Non-JSON `stderr` Diagnostics (`_execute_door_triage`)** | [`architecture.py`](../../../packages/ccba-harness/src/ccba_harness/cli/commands/architecture.py) | Trong nhánh non-JSON của `_execute_door_triage`, khi `args.enforce_tradeoff_card` được bật và `card_errors` không rỗng, in tiêu đề lỗi, danh sách lỗi `card_errors` và gợi ý 3 trường bắt buộc (`Core Invariant`, `Invalidation Condition`, `Git Hunk Reference`) ra `sys.stderr`; giữ nguyên 100% `stdout`, schema `--json` và exit codes (`0\|1\|4`). | Verified |
| **2. Unit Tests Matrix & JSON Parity** | [`test_agent_envelope.py`](../../../packages/ccba-harness/tests/test_agent_envelope.py) | Bổ sung kiểm tra `stderr == ""` trên toàn bộ ma trận `--json`; thêm unit tests cho 5 kịch bản lỗi non-JSON (`none`, `missing`, `oserror`, `missing_card`, `invalid_fields`) và 4 kịch bản không phát `stderr` (`valid`, unenforced, `PAVED_ROAD`, `TWO_WAY_DOOR`). | Verified |
| **3. Provenance Lock & Harness Suite (`FEAT-007`)** | [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md), [`test_harness_suite.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/harness/test_harness_suite.py) | Cập nhật LF SHA-256 `covered_sha256` cho `architecture.py` (`7fbf0de6...`, giữ nguyên `sync_commit` `13bec7b4...` trên `main`) và bổ sung kiểm tra non-JSON `stderr` trong `test_feat_007_agent_json_envelope_and_semantic_exit_codes`. | Verified |

---

## 2. Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất (`ADR-0058` / `ADR-0067`)

- **Shift-Left & Scoped Verification (`wt-issue-917`, `cacd81de`):**
  - `pytest packages/ccba-harness/tests -q`: **`782 passed, 6 skipped, 81 deselected`** in `11.56s`.
  - `pytest packages/ccba-harness/.agents/skills/verify-ccba-harness/harness/test_harness_suite.py -q`: **`8 passed`** in `0.36s`.
  - `python -m ccba_harness verify-patch --preset code`: **3/3 PASS** (`ruff check`, `ruff format --check`, `pytest tests/ -q` in `30.6s`).
  - `mypy packages/ccba-harness/src --follow-imports=silent`: **0 issues in 109 source files**; `compile_catalog.py --check` `[OK]`; `check_dependency_contracts.py` (`566` files, 0 vi phạm); `sanitize_review_diff.py --check` `[PASS]`.
- **Giao thức TRIHT Pre-Release (Cổng 0.1–0.3 trên `wt-issue-917`):**
  - Cổng 0.1 (`check_release_cleanliness.py --phase pre`): `PASS` (`100%` sạch sẽ).
  - Cổng 0.2 (`run_isolated_tests.py --all --stress`): **12/12 targets PASS** (`ccba-ai` `4.97s`, `ccba-diagram` `0.35s`, `ccba-harness` `11.79s`, `ccba-legal-intel` `51.33s`, `ccba-maskara` `0.35s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `6.07s`, `ccba-pdf-prep` `9.68s`, `ccba-qc-core` `1.21s`, `mdconverter` `2.36s`, `scripts` `16.51s`, `root-tests` **`626 passed, 1 skipped, 10 deselected` in `29.29s`**).
  - Cổng 0.3 (`check_release_cleanliness.py --phase post`): `PASS` (`100% Hermetic`).
- **CI, AI Review & Hậu Hợp Nhất (`b1df59f1`, `--merge` theo `RULE-2.21`):**
  - GitHub Actions CI: **8/8 PASS** (Python `3.10`/`3.11`/`3.12`, Deterministic Parity & Schema Audit, Lint Markdown, PR Danger Triage & Verifier Gate `7/7`, Security & Privacy Scan, Documentation Check); `audit_pr_comments.py --pr 921` Exit `0` (CodeRabbit auto-review skipped do repo `<10` sao).
  - Hậu hợp nhất: tháo worktree `wt-issue-917`, merge `--merge` tại `b1df59f1`, xóa nhánh `fix/issue-917-door-triage-stderr` local & remote, fast-forward `main`, `git cat-file -e 13bec7b4720d6562e1d8ca56f391e767da706017^{commit}` Exit `0`, đóng Issue [#917](https://github.com/vvChu/ccba-agent-platform/issues/917) (gỡ nhãn `in-progress`), `compile_catalog.py --check` `[OK]`.

---

## Lưu Trữ Phát Hành Trước Đó — Phát Hành Đợt Kép `PR #909` & `PR #911` (Nâng Cấp `/ccba-ask` v1.4.0, Khóa Hợp Đồng Slash Host & `ccba-knowledge-loop` v1.2.0)

> **PR `#909` Đã Hợp Nhất (`--squash --delete-branch`):** [#909](https://github.com/vvChu/ccba-agent-platform/pull/909) (`ce2a424ef113b0af68d6036ef5f2fd9eb70191be`, hợp nhất `2026-11-25T14:32:25Z`) | **Branch:** `feat/ccba-ask-v140` (đã xóa local & remote) | **Base:** `9096e22d`  
> **PR `#911` Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#911](https://github.com/vvChu/ccba-agent-platform/pull/911) (`d731dfbd9a39645ea2c8f2419d3943ffcf1fa116`, hợp nhất `2026-11-25T14:53:00Z`) | **Branch:** `feat/ccba-ask-contracts-and-knowledge-loop` (`76e698bb`, đã xóa local & remote) | **Base:** `ce2a424e` | **Backlog Issue:** [#910](https://github.com/vvChu/ccba-agent-platform/issues/910) (`OPEN`)  
> **Trạng thái chung:** ✅ **2/2 PRs MERGED, TRIHT CỔNG 0.1–0.3 PASS x2 (`12/12` TARGETS, `root-tests` `618` -> `623 passed, 1 skipped, 10 deselected` in `29.57s` / `29.75s`), `8/8` CI CHECKS PASS x2, `0` UNRESOLVED PR COMMENTS x2, `door-triage` PASS (`ONE_WAY_DOOR`, Tradeoff Card Valid), `verify-ccba-*` + `dogfood` + contracts `63 passed in 2.30s`, `compile_catalog.py --check` `[OK]`**

### Tổng Kết Thay Đổi Kỹ Thuật — PR `#909` & PR `#911`

| Thành Phần | Tệp Thay Đổi Chính (`12` + `8` files) | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Nâng Cấp `/ccba-ask` v1.4.0 & L3 Guides (PR `#909`)** | [`ccba-ask/SKILL.md`](../../../.agents/skills/ccba-ask/SKILL.md), [`delegation_matrix.md`](../../../.agents/skills/ccba-ask/references/delegation_matrix.md), [`builtin_vs_ccba.md`](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md), [`brainstorm_templates.md`](../../../.agents/skills/ccba-ask/references/brainstorm_templates.md), [`brainstorm_techniques.md`](../../../.agents/skills/ccba-ask/references/brainstorm_techniques.md), [`clarification_patterns.md`](../../../.agents/skills/ccba-ask/references/clarification_patterns.md) | Áp dụng khóa chỉ đọc cứng (`Read-Only Lock`) ngăn chặn lỗi `write_file` khi nhắc `/plan`, điều phối trạng thái tự động (`State-Aware Routing`), tách 2 hướng dẫn L3 (`delegation_matrix.md`, `builtin_vs_ccba.md`), thêm kỹ thuật `Reframe` (`pstack@2a562168`), dọn sạch rò rỉ Spoke `vvc-notes`, thu gọn ngân sách `3,733/4,013` tokens (`+280` headroom, `GPI 14.00`); tái biên dịch [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml), [`docs/index.html`](../../../docs/index.html) và `docs/skills/*`. | Verified |
| **2. Cho Phép Host Slash & Khóa Hợp Đồng (PR `#911`)** | [`_skill_content_checks.py`](../../../packages/ccba-harness/src/ccba_harness/_skill_content_checks.py), [`builtin_vs_ccba.md`](../../../.agents/skills/ccba-ask/references/builtin_vs_ccba.md), [`test_ccba_ask_contracts.py`](../../../tests/governance/test_ccba_ask_contracts.py) | Mở rộng `ALLOWED_HOST_COMMANDS` với `/plan`, `/teamwork`, `/swarm` (LF SHA-256 `e3fd35f2...`); chuẩn hóa cú pháp slash trong `builtin_vs_ccba.md`; thêm 5 contract tests khóa bất biến của `ccba-ask` v1.4.0 & `ccba-knowledge-loop` v1.2.0. | Verified |
| **3. Tinh Chỉnh `ccba-knowledge-loop` v1.2.0, Upstream Ledger & Re-Anchor Harnesses (PR `#911`)** | [`ccba-knowledge-loop/SKILL.md`](../../../.agents/skills/ccba-knowledge-loop/SKILL.md), [`upstream_sources.yaml`](../upstream_sources.yaml), [`test_upstream_evaluator.py`](../../../tests/test_upstream_evaluator.py), [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md), [`verify-ccba-knowledge-loop/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-knowledge-loop/SKILL.md) | Phân định ranh giới với `/ccba-ask`, nới lỏng `input_documents/`, bổ sung After-Friction Hook (`chief-of-staff@6f7f7831`, LF SHA-256 `aa04be52...`); bảo toàn `61` mục gốc `pstack@74bcc61b` & `aliases.ketchup = "ccba-handoff"`, ghi nhận `pstack/reframe -> ccba-ask` (`ADOPTED`, `2a562168`) và cập nhật `chief-of-staff` (`6f7f7831`); neo lại `covered_sha256` trên 2 harness skills (`sync_commit` giữ nguyên). | Verified |

---

### Bằng Chứng Kiểm Chứng Thực Nghiệm & Hậu Hợp Nhất — PR `#909` & PR `#911`

- **Kiểm toán Thực nghiệm & Phản biện Ngang hàng (Grok Peer Audit):**
  - Kiểm toán `543` transcripts (`2026-10-07` -> `2026-11-25`, `3,093` lượt `USER_INPUT`, `/ccba-ask` Top `#4/77`, `62T/46C`, `85.5%` hiệu quả hành vi); chốt 4/4 Frontiers qua `/ccba-grilling` và tạo Issue backlog [#910](https://github.com/vvChu/ccba-agent-platform/issues/910) (`RED_QUARANTINE_LOCKED` 61/77 skills & `eval_ccba_ask.json`).
  - Grok Pass 1 (`ba5aee9b-b871-4409-87b0-76a6b0d925f2`, `REVISE_PLAN`) -> Pass 2 (`fd94ba26-e718-4806-b791-710714b7fd68`, **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking); Seam Audit Receipt `NO_MATCH` (`index_sha256: 29d4ee1a...`).
- **Giao thức TRIHT Pre-Release (Cổng 0.1–0.3 x2):**
  - **PR `#909`:** Cổng 0.1 sạch 100%; Cổng 0.2 **12/12 targets PASS** (`root-tests` `618 passed, 1 skipped, 10 deselected` in `29.57s`); Cổng 0.3 `100% Hermetic`.
  - **PR `#911`:** Cổng 0.1 sạch 100% (stash tác vụ song song `wip: concurrent work before release PR #911`); Cổng 0.2 **12/12 targets PASS** (`ccba-ai` `4.87s`, `ccba-diagram` `0.30s`, `ccba-harness` `11.85s`, `ccba-legal-intel` `49.66s`, `ccba-maskara` `0.30s`, `ccba-notebooklm` `0.40s`, `ccba-ooxml` `5.92s`, `ccba-pdf-prep` `9.68s`, `ccba-qc-core` `1.15s`, `mdconverter` `2.31s`, `scripts` `16.41s`, `root-tests` **`623 passed, 1 skipped, 10 deselected` in `29.75s`** / `30.47s`); Cổng 0.3 `100% Hermetic`.
- **Shift-Left, CI & Post-Merge (`ce2a424e` & `d731dfbd`):**
  - `verify-patch --preset ci` (`7/7 PASS`), `--preset skill` (`4/4 PASS`), `test_telemetry_economy.py` (`10/10 PASS`), `compile_skills_docs.py --check` `[OK]`, `sanitize_review_diff.py --check` `[PASS]`.
  - GitHub Actions CI: **8/8 PASS** trên PR `#909` và **8/8 PASS** trên PR `#911`; `audit_pr_comments.py` exit `0` trên cả 2 PR; `door-triage --enforce-tradeoff-card` PASS (`ONE_WAY_DOOR`, `Streak: 7`).
  - Post-merge PR `#911`: `git cat-file -e` exit `0` trên `13bec7b4720d6562e1d8ca56f391e767da706017` (`verify-ccba-harness`) và `778c25d5e9d30f28c3ec1049b3d531bb5e12b9c2` (`verify-ccba-knowledge-loop`); `compile_catalog.py --check` `[OK]`; dogfood + contracts + upstream evaluator + 2 suites `verify-ccba-*`: **`63 passed in 2.30s`**; nhánh local & remote đã xóa sạch.

---

## 3. Lưu Trữ Phát Hành Trước Đó — Định Tuyến Alias `create-pr` $\to$ `ccba-create-pr` & Hỗ Trợ `$CCBA_HUB_PATH` Trong Audit Global Skill (`PR #899`)

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#899](https://github.com/vvChu/ccba-agent-platform/pull/899) (`23bdaf90791154448b4386fcf8fb8eb2606637fb`, hợp nhất `2026-11-24T08:19:26Z`) | **Branch:** `fix/create-pr-sync-alias-and-global-skill` (`b3fb046f`, đã xóa local & remote) | **Base:** `10d6934a` | **Issue:** N/A

- **Thành phần chính (`13 files, +44/-20`):** Xóa `"ccba-create-pr": "ccba-contribute-to-hub"` và đổi `"create-pr"` $\to$ `"ccba-create-pr"` trong `SKILL_DEPRECATION_ALIASES` ([`coordinator.py`](../../../scripts/spoke/sync/coordinator.py), LF SHA-256 `23defb1a...`, [`test_spoke_synchronizer.py`](../../../tests/test_spoke_synchronizer.py)); cập nhật [`test_global_skills_integrity.py`](../../../tests/governance/test_global_skills_integrity.py) hỗ trợ `$CCBA_HUB_PATH/...` và đồng bộ global `ccba-platform/SKILL.md`; cập nhật `FEAT-PR-005` ([`test_create_pr_suite.py`](../../../packages/ccba-harness/.agents/skills/verify-ccba-create-pr/harness/test_create_pr_suite.py)) và re-anchor `7` harnesses [`verify-ccba-*`](../../../packages/ccba-harness/.agents/skills/verify-ccba-create-pr/SKILL.md).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `618 passed, 1 skipped, 10 deselected` in `29.47s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 899` exit `0`, `door-triage` `ONE_WAY_DOOR` (`Streak: 5`), `7/7` `verify-ccba-*` + `dogfood` `55 passed in 1.39s`, `compile_catalog.py --check` `[OK]`, walkthrough PR [#900](https://github.com/vvChu/ccba-agent-platform/pull/900) (`61ea1535`).

---

## 4. Lưu Trữ Phát Hành Trước Đó — Phân Tách `/ccba-create-pr` vs `/ccba-contribute-to-hub` Trên Các Kỹ Năng `universal` (`PR #897`)

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#897](https://github.com/vvChu/ccba-agent-platform/pull/897) (`c750eed21fb44fc9e715ec698f7189e1b60d232b`, hợp nhất `2026-11-24T05:55:36Z`) | **Branch:** `fix/universal-skills-pr-routing` (`b91fb4df`, đã xóa local & remote) | **Base:** `39273beb` | **Issue:** N/A

- **Thành phần chính (`11 files, +76/-22`):** Phân tách `/ccba-create-pr` (repo hiện tại: Hub hoặc nội bộ Spoke) vs `/ccba-contribute-to-hub` (chỉ Spoke $\to$ Hub) trên [`ccba-new-feature`](../../../.agents/skills/ccba-new-feature/SKILL.md) (`5810/5846`), [`ccba-ask`](../../../.agents/skills/ccba-ask/SKILL.md) (`4003/4013`), [`ccba-code-review`](../../../.agents/skills/ccba-code-review/SKILL.md) (`4746/4763`), [`ccba-platform`](../../../.agents/skills/ccba-platform/SKILL.md) (`4384/4393`) và [`ccba-contribute-to-hub`](../../../.agents/skills/ccba-contribute-to-hub/SKILL.md) (`4991/5002`, gỡ trigger `ccba-create-pr`/`create-pr`); cập nhật LF SHA-256 trong [`verify-ccba-code-review/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-code-review/SKILL.md) (`761cecad...`); thêm `test_universal_skills_pr_routing_contract()` trong [`test_upstream_workflows.py`](../../../tests/test_upstream_workflows.py) và tái biên dịch [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml) / [`docs/index.html`](../../../docs/index.html) (`77` skills).
- **Nghiệm thu:** Grok Pass 2 `APPROVE_PLAN` (`43315150-4933-451e-8150-eddaad5e5e38`, `0` blocking), `validate_skills.py --enforce-gpi` & `token_economy.py check-ratchet` (`77` skills PASS), `verify-patch --preset skill` (`4/4`), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `617 passed, 1 skipped, 10 deselected` in `29.36s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 897` exit `0`, walkthrough PR [#898](https://github.com/vvChu/ccba-agent-platform/pull/898) (`10d6934a`).

---

## 5. Lưu Trữ Phát Hành Trước Đó — Khử Lỗi Bold-Glue `____`, Kiểm Định `MALFORMED_BOLD_GLUE`, NFC Gate 11 & Rào Chắn `ccba-legal-ingest` (`PR #895` / `#892`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#895](https://github.com/vvChu/ccba-agent-platform/pull/895) (`5d1a8af81c75110417928e3e7a8e0b01fe3a7de7`, hợp nhất `2026-11-24T04:37:05Z`) | **Branch:** `fix/issue-892-bold-glue-nfc-legal-ingest` (`bbdbf3e7` -> `b4d7b9ca`, đã xóa local & remote) | **Base:** `8154720a` | **Issue Đã Đóng:** [#892](https://github.com/vvChu/ccba-agent-platform/issues/892) (`CLOSED`)

- **Thành phần chính (`9 files, +219/-7`):** Gỡ xóa anchor trùng trong [`vbpl_admin.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/vbpl_admin.py) và bổ sung `_strip_mammoth_anchors_and_glue()` trong [`unit_normalizer.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/unit_normalizer.py); bổ sung `_MALFORMED_BOLD_GLUE_RE` & `_is_bold_glue_exempt()` trong [`visual_parity.py`](../../../packages/ccba-legal-intel/src/ccba_legal/visual_parity.py); chuẩn hóa `unicodedata.normalize("NFC", ...)` và bộ lọc preamble trong [`provenance.py`](../../../packages/ccba-legal-intel/src/ccba_legal/provenance.py); nâng [`SKILL.md`](../../../.agents/skills/ccba-legal-ingest/SKILL.md) `v1.4.0` (`GPI 24.50`), đăng ký `"scripts/hydrate_sources_from_vault.py"` trong [`test_workflow_script_parity.py`](../../../tests/governance/test_workflow_script_parity.py) và bổ sung tests hồi quy.
- **Nghiệm thu:** `verify-patch --preset code` (`4/4 PASS`), `--preset skill` (`4/4 PASS`), `run_verify_legal_intel.py` (`6 passed`), `packages/ccba-legal-intel/tests` (`473 passed, 2 skipped, 20 deselected`), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.51s` / `30.23s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 895` exit `0`, Issue `#892` `CLOSED`, walkthrough PR [#896](https://github.com/vvChu/ccba-agent-platform/pull/896) (`39273beb`).

---

## 6. Lưu Trữ Phát Hành Trước Đó — Cấu Hình `--verify-timeout` / `CCBA_VERIFY_TIMEOUT` & Chẩn Đoán Timeout (`PR #893` / `#889`)

> **Pull Request Đã Hợp Nhất (`--merge --delete-branch` theo `RULE-2.21`):** [#893](https://github.com/vvChu/ccba-agent-platform/pull/893) (`2f135728943920041ad146bc7b4bcbc46cfe786a`, hợp nhất `2026-11-24T03:50:11Z`) | **Branch:** `feat/issue-889-configurable-verify-timeout` (`f686ff6b` -> `227175bc`, đã xóa local & remote) | **Base:** `a2f371d1` | **Issue Đã Đóng:** [#889](https://github.com/vvChu/ccba-agent-platform/issues/889) (`CLOSED`, `#issuecomment-7121478815`)

- **Thành phần chính (`14 files, +514/-47`):** Bổ sung `DEFAULT_VERIFY_TIMEOUT = 180.0`, `CCBA_VERIFY_TIMEOUT`, `parse_positive_verify_timeout()`, `resolve_verify_timeout()` và `format_verify_failure_lines()` ([`base.py`](../../../scripts/spoke/sync/base.py)); truyền timeout qua `verify_spoke()` và các hàm đồng bộ ([`coordinator.py`](../../../scripts/spoke/sync/coordinator.py)); thêm `--verify-timeout SECONDS` ([`cli.py`](../../../scripts/spoke/sync/cli.py)) & cập nhật [`ccba-update-spoke`](../../../.agents/skills/ccba-update-spoke/SKILL.md) (`4293 <= 4412` tokens, `GPI 14.00`); thêm `39` unit tests ([`test_spoke_verify_timeout.py`](../../../scripts/tests/test_spoke_verify_timeout.py)) và re-anchor `7` [`verify-ccba-*`](../../../packages/ccba-harness/.agents/skills/verify-ccba-code-review/SKILL.md).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.36s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 893` exit `0`, `git cat-file -e <sync_commit>^{commit}` exit `0` trên `7/7` suites, `test_verification_harness_dogfood.py` `5 passed`, `compile_catalog.py --check` `[OK]`, walkthrough PR [#894](https://github.com/vvChu/ccba-agent-platform/pull/894) (`8154720a`).

---

## 7. Lưu Trữ Phát Hành Trước Đó — Mở Rộng Bao Đóng Phụ Thuộc Nội Bộ Hub & Đưa `ccba-maskara` Vào `tier0` (`PR #890` / `#888`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#890](https://github.com/vvChu/ccba-agent-platform/pull/890) (`fc85177ed3a9ae014fa8d6d739397e5e278ad6aa`, hợp nhất `2026-11-24T01:31:12Z`) | **Branch:** `fix/issue-888-spoke-bootstrap-transitive-deps` (`02cd2d58`, đã xóa local & remote) | **Base:** `6a21510f` | **Issue Đã Đóng:** [#888](https://github.com/vvChu/ccba-agent-platform/issues/888) (`CLOSED`, `2026-11-24T01:31:14Z`)

- **Thành phần chính (`5 files, +562/-162`):** Tạo [`_bootstrap_deps.py`](../../../scripts/spoke/_bootstrap_deps.py) (`157` LOC, `<= 40` LOC/hàm) chuẩn hóa PEP 503/508, đọc `[project.dependencies]`, tính bao đóng chuyển tiếp chống chu trình và sắp xếp Kahn; thu gọn [`spoke_bootstrap.py`](../../../scripts/spoke/spoke_bootstrap.py) (`867` -> `741` LOC) cho cả `resolve_install_set()` và `_resolve_legacy_target_packages()`; thêm `ccba-maskara` vào `package_bindings.tier0` trong [`catalog_base.yaml`](../../../.agents/skills/platform-loader/catalog_base.yaml) & biên dịch [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml); bổ sung 9 unit tests trong [`test_declarative_package_bindings.py`](../../../scripts/tests/test_declarative_package_bindings.py).
- **Nghiệm thu:** Clean-venv E2E (`enterprise_governance` `6/6`, `project_delivery` `8/8`), `pytest scripts/tests/ -q` (`419 passed, 3 deselected`), `verify-patch --preset ci` (`7/7`), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.43s` / `30.07s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 890` exit `0`, Issue `#888` `CLOSED`, walkthrough PR [#891](https://github.com/vvChu/ccba-agent-platform/pull/891) (`a2f371d1`).

---

## 8. Lưu Trữ Phát Hành Trước Đó — Nâng Cấp `actions/cache` Từ Version 4 Lên Version 6 (`PR #870`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#870](https://github.com/vvChu/ccba-agent-platform/pull/870) (`06d9132638e4279ccf5f86ef9dc8b41766d89ed5`, hợp nhất `2026-11-23T16:41:11Z`) | **Branch:** `dependabot/github_actions/actions/cache-6` (đã xóa remote) | **Base:** `4f5f658c` | **Issue:** N/A

- **Thành phần chính (`3 files, +4/-4`):** Nâng cấp `actions/cache@v4` -> `actions/cache@v6` trong [`.github/workflows/ci.yml`](../../../.github/workflows/ci.yml), [`.github/workflows/nightly-slow-tests.yml`](../../../.github/workflows/nightly-slow-tests.yml) và [`.github/workflows/pr-verifier.yml`](../../../.github/workflows/pr-verifier.yml).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `30.04s` / `30.73s`), `7/7` CI `SUCCESS`, `audit_pr_comments.py --pr 870` exit `0`, `door-triage` `ONE_WAY_DOOR` (Tradeoff Card Valid).

---

## 9. Lưu Trữ Phát Hành Trước Đó — Chuẩn Hóa Hướng Dẫn CLI/Seam Môi Trường Spoke Cho Maskara, Retrospective, Release Skills (`PR #880` / `#874`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#880](https://github.com/vvChu/ccba-agent-platform/pull/880) (`4f5f658cb977cad86917db68ef51733e7062a0d2`, hợp nhất `2026-11-23T16:36:01Z`) | **Branch:** `docs/issue-874-spoke-cli-skills` (đã xóa local & remote) | **Base:** `f2021607` | **Issue Đã Đóng:** [#874](https://github.com/vvChu/ccba-agent-platform/issues/874) (`CLOSED`, `2026-11-23T16:36:04Z`)  
> **Trạng thái chung:** ✅ **PR #880 MERGED (`--squash`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.75s`), `8/8` CI CHECKS PASS, `0` UNRESOLVED PR COMMENTS, `door-triage` PASS, `compile_catalog.py --check` `[OK]`, SPOKE SYNC APPLIED (`ccba-legal-knowledge`)**

- **Thành phần chính (`3 files, +48/-26`):** Nâng [`ccba-maskara`](../../../.agents/skills/ccba-maskara/SKILL.md) lên `v1.0.1` chuẩn hóa CLI đa môi trường `maskara` / `python -m ccba_maskara.cli` và seam `maskara_scanner.v1`; nâng [`ccba-session-retrospective`](../../../.agents/skills/ccba-session-retrospective/SKILL.md) lên `v1.7.4` ưu tiên `scripts/sync_adr_matrix.py` trên Spoke có SSOT và siết chặt token ratchet budget; biên dịch lại `headings` cho `ccba-maskara` tại [`docs/index.html`](../../../docs/index.html).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 880` exit `0`, Issue `#874` `CLOSED`, Spoke sync applied `ccba-legal-knowledge`.

---

## 10. Lưu Trữ Phát Hành Trước Đó — Mặc Định `docProps/core.xml` `IBST - CCBA` & Khối Ký Tùy Chọn (`PR #884` / `#883`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#884](https://github.com/vvChu/ccba-agent-platform/pull/884) (`0fb9cf28c26f36008a923788fe11e288541f471b`, hợp nhất `2026-11-23T15:46:44Z`) | **Branch:** `feat/issue-883-ooxml-core-props-signoff` (`419c4b0f` -> rebased `e079c3c6`, đã xóa local & remote) | **Base:** `5e62429c` | **Issue Đã Đóng:** [#883](https://github.com/vvChu/ccba-agent-platform/issues/883) (`CLOSED`, `2026-11-23T15:46:47Z`)  
> **Trạng thái chung:** ✅ **PR #884 MERGED (`--squash`), TRIHT CỔNG 0.1–0.3 PASS (`12/12` TARGETS, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.86s`), `8/8` CI CHECKS PASS, `0` UNRESOLVED PR COMMENTS, `door-triage` `ONE_WAY_DOOR` (Tradeoff Card Valid), `compile_catalog.py --check` `[OK]`**

- **Thành phần chính (`6 files, +144/-23`, `161` logic LOC):** Chuẩn hóa `IBST/CCBA` -> `IBST - CCBA` (`_report_chrome.py`); mở rộng `render_signoff_block(..., title=...)`; opt-in `header_include_revision`; gán `author`/`last_modified_by` và xóa `"generated by python-docx"` (`_tech_report.py`); bổ sung OpenXML DOM tests (`test_docx_tech_report.py`); đồng bộ schema và nâng `ccba-xu-ly-van-phong` `v2.3.2`.
- **Nghiệm thu:** `pytest packages/ccba-ooxml/tests` (`120 passed`), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, Issue `#883` `CLOSED`, walkthrough PR [#885](https://github.com/vvChu/ccba-agent-platform/pull/885) (`f2021607`).

---

## 11. Lưu Trữ Phát Hành Trước Đó — Gia Cố Rào Chắn Hậu Chỉnh Tay Word (`ccba-xu-ly-van-phong` v2.3.1) & Đường Dẫn Guardrails Spoke (`ccba-session-retrospective` v1.7.3) (`PR #876`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#876](https://github.com/vvChu/ccba-agent-platform/pull/876) (`843032defd57d1279e9c9e25b7a3c5d42ade2323`, hợp nhất `2026-11-23T15:12:58Z`) | **Branch:** `proposal/harden-docx-post-edit-and-spoke-retrospective-cli` (`99f10474` -> `f4b791af` -> `8f1ec7ab`) | **Base:** `65d91fc0` | **Refs:** [#874](https://github.com/vvChu/ccba-agent-platform/issues/874)

- **Thành phần chính (`4 files, +49/-21`):** Nâng [`ccba-xu-ly-van-phong`](../../../.agents/skills/ccba-xu-ly-van-phong/SKILL.md) lên `v2.3.1` với Rào chắn #5 (`Post-Manual-Word-Edit Hygiene`) & tính tùy chọn dòng tiêu đề khối ký tại [`docx.md`](../../../.agents/skills/ccba-xu-ly-van-phong/resources/docx.md); nâng [`ccba-session-retrospective`](../../../.agents/skills/ccba-session-retrospective/SKILL.md) lên `v1.7.3` sửa đường dẫn `scripts/spoke/` qua `CCBA_HUB_PATH` và bổ sung hướng dẫn Spoke non-git; lưu hồ sơ đề xuất [`2026-11-23_harden-docx-post-edit-and-spoke-retrospective-cli.md`](../../../.agents/proposals/2026-11-23_harden-docx-post-edit-and-spoke-retrospective-cli.md) (`status: "merged"`, `843032de`).
- **Nghiệm thu:** Tier 2 Boost (`77 GREEN`, `verify-patch --preset skill` `4/4`, `79 passed in 2.94s`, `tests/governance/` `367 passed, 1 skipped, 9 deselected in 12.74s` trên `f4b791af`), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, walkthrough PR [#881](https://github.com/vvChu/ccba-agent-platform/pull/881) (`21224846`).

---

## 12. Lưu Trữ Phát Hành Trước Đó — Gia Cố Nhận Diện `VBPL_ADMIN`, Cắt `Nơi nhận:`, `legal_basis` & Timeout Tải/Hydrate (`PR #877` / `#873`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#877](https://github.com/vvChu/ccba-agent-platform/pull/877) (`8d6ff9a1b47c84a32586001c3921b7944cb84dcb`, hợp nhất `2026-11-23T14:41:53Z`) | **Branch:** `fix/issue-873-harden-vbpl-ingest` (`58ac8f6c` -> `93a50e70` -> `386bcab9`, đã xóa local & remote) | **Base:** `ee9dbe71` | **Issue Đã Đóng:** [#873](https://github.com/vvChu/ccba-agent-platform/issues/873) (`CLOSED`, `2026-11-23T14:41:55Z`)

- **Thành phần chính (`10 files, +582/-149`, `+194` net logic LOC):** Bổ sung `_ADMIN_NUM_RE`, `_ADMIN_TYPES` và `_is_vbpl_admin_hint()` tại [`archetype_scanner.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/archetype_scanner.py) kèm sửa `\x08` -> `\b`; chia sẻ `_BODY_START_RE`, sửa `sig_pattern`, `_dump_yaml_no_aliases()` và `_infer_vbpl_doc_type()` tại [`vbpl_admin.py`](../../../packages/ccba-legal-intel/src/ccba_legal/converters/vbpl_admin.py); nâng timeout tải Chrome/hydrator tại [`session.py`](../../../packages/ccba-legal-intel/src/ccba_legal/session.py), [`cdp.py`](../../../packages/ccba-legal-intel/src/ccba_legal/cdp.py), [`tier_downloader.py`](../../../packages/ccba-legal-intel/src/ccba_legal/crawler/tier_downloader.py), [`hydrator.py`](../../../packages/ccba-legal-intel/src/ccba_legal/hydrator.py); nâng [`SKILL.md`](../../../.agents/skills/ccba-legal-ingest/SKILL.md) `v1.3.1` (`GPI 24.50`) và bổ sung unit tests hồi quy.
- **Nghiệm thu:** `467 passed, 2 skipped, 20 deselected`, tái chuyển đổi `4` mẫu DOCX đạt `0 Errors, 0 Warnings`, TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.62s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, walkthrough PR [#879](https://github.com/vvChu/ccba-agent-platform/pull/879) (`65d91fc0`).

---

## 13. Lưu Trữ Phát Hành Trước Đó — Chuẩn Hóa Phát Hiện `GENERIC` `ERROR` & Chống False Positive `SYSTEM_MESSAGE` Trong `evals.miner` (`PR #875`)

> **Pull Request Đã Hợp Nhất (`--squash`):** [#875](https://github.com/vvChu/ccba-agent-platform/pull/875) (`8a9f47c63fcbb274e7779ab449469d1d3e827831`, hợp nhất `2026-11-23T14:03:36Z`) | **Branch:** `fix/miner-generic-error-and-system-msg` (`a2e6aff4`, đã xóa local & remote) | **Base:** `badce709` | **Issue:** N/A

- **Thành phần chính (`2 files, +150/-35`):** Bổ sung `_TRACEBACK_MARKER` và `_classify_jsonl_step_response()` trong [`miner.py`](../../../packages/ccba-harness/src/ccba_harness/evals/miner.py) (`518` LOC, `max_fn_len <= 50`) để chỉ gắn lỗi khi `status == "ERROR"` hoặc chứa traceback thực sự, tách `active_user_prompt` khỏi `pending_planner_prompt`; bổ sung `4` unit tests trong [`test_miner.py`](../../../packages/ccba-harness/tests/test_miner.py) (`10/10` passed in `0.51s`).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `30.01s` / `30.64s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, `door-triage` `ONE_WAY_DOOR` (Tradeoff Card Valid), walkthrough PR [#878](https://github.com/vvChu/ccba-agent-platform/pull/878) (`ee9dbe71`).

---

## 14. Lưu Trữ Phát Hành Trước Đó — Kiểm Toán Song Song Hai Spoke (`ERP` Sóng 4 × `IDOP` Bridge Sóng 3) & Lộ Trình R&D Hub-Spoke CCBA WAY (`PR #871`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#871](https://github.com/vvChu/ccba-agent-platform/pull/871) (`67b6cb3ef97449aa4dadf47dee833741b9951f91`, hợp nhất `2026-11-23T04:43:20Z`) | **Branch:** `docs/hub-spoke-idop-ccba-way-research` (`585a106c` -> `bd4d8d75`) | **Base:** `e5dc4bf6` | **Issue:** N/A

- **Thành phần chính (`2 files, +172 insertions`):** Xuất bản [`research-hub-spoke-idop-ccba-way-next-steps.md`](../research_and_studies/research-hub-spoke-idop-ccba-way-next-steps.md) và đăng ký tại [`index.md`](../index.md) (kiểm toán `IBST_UNIFIED_ERP` Sóng 4 × `IDOP-CCBA-WAY` Issue `#177` Bridge Sóng 3, phát hiện va chạm chéo PG `:5433`, vạch lộ trình `H0.2 -> R1 -> R4`, nâng Node.js `v26.13.1` LTS).
- **Nghiệm thu:** `validate_docs.py .md/knowledge --changed` (`32/32`), `verify-patch --preset doc` (`1/1`), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `32.55s` / `34.42s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 871` exit `0`, `compile_catalog.py --check` `[OK]`, walkthrough PR [#872](https://github.com/vvChu/ccba-agent-platform/pull/872) (`badce709`).

---

## 15. Lưu Trữ Phát Hành Trước Đó — Bổ Sung `frontend/src` Vào `DEFAULT_PRODUCTION_ROOTS` & SSOT Module Size Budget (`PR #866` / `#865`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch` theo `RULE-2.21`):** [#866](https://github.com/vvChu/ccba-agent-platform/pull/866) (`ac6f83dc9b5931426728ffa9d5e78ea1d908eb02`, hợp nhất `2026-11-22T14:41:33Z`) | **Branch:** `proposal/module-budget-frontend-src` (`97bae48e` -> `fb2fcd53`) | **Base:** `368cdbd1` | **Issue:** [#865](https://github.com/vvChu/ccba-agent-platform/issues/865) (`CLOSED`)

- **Thành phần chính (`4 files, +94/-5, 51 logic LOC`):** Bổ sung `"frontend/src"` vào `DEFAULT_PRODUCTION_ROOTS` tại [`_module_size_budget.py`](../../../packages/ccba-harness/src/ccba_harness/_module_size_budget.py); đồng bộ SSOT sang [`check_spoke_cleanliness.py`](../../../scripts/spoke/check_spoke_cleanliness.py) (`930 <= 941` LOC); bổ sung `test_frontend_src_tsx_enforced_and_roots_parity` trong [`test_module_size_budget_seam.py`](../../../packages/ccba-harness/tests/test_module_size_budget_seam.py); cập nhật [`2026-11-22_module-budget-frontend-src.md`](../../../.agents/proposals/2026-11-22_module-budget-frontend-src.md) (`status: "merged"`, `merged_commit: ac6f83dc`, đính chính cờ `--ratchet-update`).
- **Nghiệm thu:** `809 passed, 6 skipped, 81 deselected` (`14.51s`), `ruff`/`mypy`/`check_spoke_leakage.py` (`0` violations), `validate_docs.py`/`compile_catalog.py`/`compile_skills_docs.py`/`sync_hub_adr_matrix.py` (`61` ADRs) PASS, `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, Issue `#865` `CLOSED`, walkthrough PR [#869](https://github.com/vvChu/ccba-agent-platform/pull/869) (`e5dc4bf6`).

---

## 16. Lưu Trữ Phát Hành Trước Đó — Thay `gemini-3.7-flash-high` Trong `ccba-ai-qc-pccc-audit` & Living Doc SSoT Parity (`PR #867` / `#847`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch`):** [#867](https://github.com/vvChu/ccba-agent-platform/pull/867) (`368cdbd13c80b16f976b1ebb2a6a033c4f83814b`, hợp nhất `2026-11-22T14:35:28Z`) | **Branch:** `fix/issue-847-pccc-audit-living-doc-drift` (`42aac9ae`) | **Base:** `ccf3ab44` | **Issue:** [#847](https://github.com/vvChu/ccba-agent-platform/issues/847) (`CLOSED`)

- **Thành phần chính (`3 files, +149/-117`):** Thay thế `ModelArchetype.REASONING` / `gemini-3.7-flash-high` bằng `ModelArchetype.TIER_REASONING` / `"tier-reasoning"` (khớp [`routing.py`](../../../packages/ccba-ai/src/ccba_ai/routing.py)) trong [`SKILL.md`](../../../.agents/skills/ccba-ai-qc-pccc-audit/SKILL.md) (`v1.0.1`); nhập khẩu `LIVING_DOC_BANNED_TOKENS` từ [`check_spoke_cleanliness.py`](../../../scripts/spoke/check_spoke_cleanliness.py) vào [`audit_skills_hygiene.py`](../../../scripts/governance/audit_skills_hygiene.py) (`_scan_living_doc_drift()`, thu gọn `819` -> `782` LOC); bổ sung 2 test parity trong [`test_audit_skills_hygiene.py`](../../../tests/governance/test_audit_skills_hygiene.py).
- **Nghiệm thu:** `verify-patch --preset skill` (`4/4`) & `--preset ci` (`7/7`), `audit_skills_hygiene.py --check` (`77 GREEN`), `79` governance tests + `406` script tests pass, TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `616 passed, 1 skipped, 10 deselected` in `29.28s` / `29.84s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 867` exit `0`, Issue `#847` `CLOSED`, và walkthrough PR [#868](https://github.com/vvChu/ccba-agent-platform/pull/868) (`5c23674f`).

---

## 17. Lưu Trữ Phát Hành Trước Đó — Bộ Chuẩn Bảng Màu, Template Tier 2A & YAML Schema Báo Cáo Đánh Giá Kỹ Thuật DOCX CCBA Brand v3.4 (`PR #863` / `Part 2 of #856`)

> **Pull Request Đã Hợp Nhất (`--squash --delete-branch` theo `RULE-2.21`):** [#863](https://github.com/vvChu/ccba-agent-platform/pull/863) (`478991cc8c65d5fc0bb3fe97f2bcc3d6de8786d0`, hợp nhất `2026-11-22T13:59:41Z`) | **Branch:** `docs/issue-856-docx-tech-report-standards` (`91d1f8e3`) | **Base:** `357520a0` | **Issue:** [#856](https://github.com/vvChu/ccba-agent-platform/issues/856) (`CLOSED`)

- **Thành phần chính (`5 files, +258/-1`):** Chuẩn hóa [`docx-ccba-brand.md`](../../../.agents/skills/ccba-xu-ly-van-phong/standards/color/docx-ccba-brand.md), [`docx-ky-thuat-bao-cao-danh-gia.md`](../../../.agents/skills/ccba-xu-ly-van-phong/templates/docx-ky-thuat-bao-cao-danh-gia.md), [`tech_report_template_schema.yaml`](../../../.agents/skills/ccba-xu-ly-van-phong/templates/tech_report_template_schema.yaml), định tuyến `TechnicalReportBuilder` / `build_tech_report_from_yaml` trong [`docx.md`](../../../.agents/skills/ccba-xu-ly-van-phong/resources/docx.md) và nâng [`SKILL.md`](../../../.agents/skills/ccba-xu-ly-van-phong/SKILL.md) lên `v2.3.0`.
- **Nghiệm thu:** `ccba-ooxml tech-report` (`success: true`), 3-page PDF Visual QA PASS, `verify-patch --preset ci` (`7/7 PASS`), `116` governance tests pass, TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `614 passed, 1 skipped, 10 deselected`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 863` exit `0`, Issue `#856` `CLOSED`, walkthrough PR [#864](https://github.com/vvChu/ccba-agent-platform/pull/864) (`ccf3ab44`).

---

## 18. Lưu Trữ Phát Hành Trước Đó — Bộ Dựng Báo Cáo Đánh Giá Kỹ Thuật DOCX CCBA Brand v3.4 & CLI `tech-report` (`PR #861` / `Part 1 of #856`)

> **Pull Request Đã Hợp Nhất (`--merge` theo `RULE-2.21`):** [#861](https://github.com/vvChu/ccba-agent-platform/pull/861) (`42e15a42eab82252cd4209189ff96f57f90e32e6`) | **Branch:** `feat/issue-856-docx-tech-report-builder` (`d708cae6`) | **Base:** `4b699aa4` | **Issue:** [#856](https://github.com/vvChu/ccba-agent-platform/issues/856) (`CLOSED` sau PR `#863`)

- **Thành phần chính:** Bổ sung `CCBADocxTheme` & XSD helpers ([`_report_theme.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/docx/_report_theme.py)), Page 1 cover/chrome/KPIs/khối ký đối xứng ([`_report_chrome.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/docx/_report_chrome.py)), `TechnicalReportBuilder` / `build_tech_report_from_yaml` & CLI `ccba-ooxml tech-report` ([`_tech_report.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/docx/_tech_report.py), [`cli.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/cli.py)), mở rộng PEP 562 lazy exports (`78 → 81`) tại [`__init__.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/__init__.py), cập nhật [`seam-contracts.yaml`](../../../seam-contracts.yaml), 6 neo [`verify-ccba-ooxml/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ooxml/SKILL.md) (`LF SHA-256 ca1c57e8...`), [`catalog.yaml`](../../../.agents/skills/platform-loader/catalog.yaml), [`docs/index.html`](../../../docs/index.html), và 4 unit/XML DOM tests ([`test_docx_tech_report.py`](../../../packages/ccba-ooxml/tests/test_docx_tech_report.py)).
- **Nghiệm thu:** `pytest packages/ccba-ooxml/tests` (`119 passed`), `run_verify_ooxml.py` (`6 passed`), `verify-patch --preset ci` (`7/7 PASSED`), `mypy` (`69` files clean), `check_spoke_leakage.py` (`0` violations), 3-page PDF Visual QA PASS, TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `614 passed, 1 skipped, 10 deselected` in `29.16s` / `29.67s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 861` exit `0`, và walkthrough PR [#862](https://github.com/vvChu/ccba-agent-platform/pull/862) (`357520a0`).

---

## 19. Lưu Trữ Phát Hành Trước Đó — Bộ Quy Chuẩn & Mẫu YAML IR Bảng Tính Song Ngữ XLSX (`PR #853` / `Part 2 of #851`)

> **Pull Request Đã Hợp Nhất (`--squash`):** [#853](https://github.com/vvChu/ccba-agent-platform/pull/853) (`22dc01a372ec8d58e9a87564015be17831a86b79`) | **Branch:** `proposal/xu-ly-van-phong-xlsx-calc-standards` (`718e5e05` -> `8fe88b44`, đồng bộ `19f8ece7`) | **Base:** `19f8ece7` | **Issue:** [#851](https://github.com/vvChu/ccba-agent-platform/issues/851) (`CLOSED`)

- **Thành phần chính:** Bổ sung [`xlsx-bang-tinh-ky-thuat-song-ngu.md`](../../../.agents/skills/ccba-xu-ly-van-phong/templates/xlsx-bang-tinh-ky-thuat-song-ngu.md), [`calc_sheet_template_schema.yaml`](../../../.agents/skills/ccba-xu-ly-van-phong/templates/calc_sheet_template_schema.yaml), **Palette X4** trong [`xlsx-palettes.md`](../../../.agents/skills/ccba-xu-ly-van-phong/standards/color/xlsx-palettes.md), [`xlsx-structure.md`](../../../.agents/skills/ccba-xu-ly-van-phong/standards/structure/xlsx-structure.md), định tuyến Deep Seam & 5 bẫy thực chiến trong [`xlsx.md`](../../../.agents/skills/ccba-xu-ly-van-phong/resources/xlsx.md), nâng [`SKILL.md`](../../../.agents/skills/ccba-xu-ly-van-phong/SKILL.md) `v2.2.0`, kèm [`2026-11-22_xu-ly-van-phong-xlsx-calc-standards.md`](../../../.agents/proposals/2026-11-22_xu-ly-van-phong-xlsx-calc-standards.md).
- **Nghiệm thu:** `validate_skills.py --enforce-gpi` `77/77 PASSED` (`GPI = 9.50 < 12.0`), `106` governance tests pass, `ruff check`/`format` pass (`908` files), PDF smoke test A4 Portrait 4 trang (`Q=18`, `V=64.8`, `formula_errors=[]`), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, Issue `#851` `CLOSED`.

---

## 20. Lưu Trữ Phát Hành Trước Đó — Bộ Dựng Bảng Tính Song Ngữ & Windows Excel COM Engine (`PR #852` / `Part 1 of #851`)

> **Pull Request Đã Hợp Nhất (`--merge` theo `RULE-2.21`):** [#852](https://github.com/vvChu/ccba-agent-platform/pull/852) (`e7530dd0dbe564453efa64a7a2ad57492f3884d4`) | **Branch:** `proposal/ooxml-xlsx-calc-sheet-and-excel-com` (`9cc97214` -> `978b46e2`, rebased trên `8b1ace7e`) | **Base:** `8b1ace7e` | **Issue:** [#851](https://github.com/vvChu/ccba-agent-platform/issues/851)

- **Thành phần chính:** Nâng cấp [`converter.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/converter.py) (`_convert_via_excel`, `xlsx_to_pdf`), [`calc.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/calc.py) (`_recalc_via_excel_com`, `audit_xlsx_formula_errors`), bổ sung [`_calc_sheet.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/xlsx/_calc_sheet.py), [`_theme.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/xlsx/_theme.py), [`_calc_chrome.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/xlsx/_calc_chrome.py), CLI `ccba-ooxml calc-sheet` ([`cli.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/cli.py)), mở rộng `ccba_ooxml.__all__` (`72 -> 78`), cập nhật [`seam-contracts.yaml`](../../../seam-contracts.yaml), [`verify-ccba-ooxml`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ooxml/SKILL.md) và [`2026-11-22_ooxml-xlsx-calc-sheet-and-excel-com.md`](../../../.agents/proposals/2026-11-22_ooxml-xlsx-calc-sheet-and-excel-com.md).
- **Nghiệm thu:** Tier 2 Boost (`121 passed`, `mypy` `66` files clean, `ruff` `82` files, `77/77` skills), TRIHT Cổng 0.1–0.3 (**12/12 targets PASS**, `root-tests` `614 passed, 1 skipped, 10 deselected` in `29.34s` / `30.00s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py` exit `0`, `compile_catalog.py --check` PASS, `test_verification_harness_dogfood.py` `5 passed`, `run_verify_ooxml.py` `6 passed`.

---

## 21. Lưu Trữ Phát Hành Trước Đó — Đăng Ký Spoke `SDS for Data Center` & Nâng Cấp Chuẩn `ADR-0062` (`PR #846`)

> **Pull Request Đã Hợp Nhất (`--squash`):** [#846](https://github.com/vvChu/ccba-agent-platform/pull/846) (`ad4dc12c7b76d698ef728b5c0b641b1359dec37a`) | **Branch:** `chore/sync-windows-spoke-registry-adr0062` (`bb5f7d50` -> `9cc07fca`, rebased trên `4083d561`) | **Base:** `4083d561` | **Issue:** N/A

- **Thành phần chính:** Cập nhật [`spoke_registry.yaml`](../../../.md/data/spoke_registry.yaml) (`13 -> 14` spokes): đăng ký mới `SDS for Data Center` (`b35979ec03bf`, `project_delivery`) và nâng cấp 4 Windows spokes lên `ADR-0062` (`static_hash` + `archetype`, đạt `14/14` = `100%` chuẩn `ADR-0062`, `256-byte` RSA-2048 ciphertexts).
- **Nghiệm thu:** `sanitize_review_diff.py` `[PASS]`, `check_spoke_leakage.py` `0` violations, `door-triage` `PAVED_ROAD`, TRIHT Cổng 0.1–0.3 (`12/12` targets PASS trên `9cc07fca`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 846` exit `0`, `compile_catalog.py --check` `[OK]`.

---

## 22. Lưu Trữ Phát Hành Trước Đó — Phân Tách Operations OS & Financial Ledger Trong `HUB-ADR-0060` (`PR #854` / `#849`)

> **Pull Request Đã Hợp Nhất (`--squash`):** [#854](https://github.com/vvChu/ccba-agent-platform/pull/854) (`6d1d3f5e7e6dc671b7da2531f7c522f8fc64df56`) | **Branch:** `docs/issue-849-adr-0060-erp-sor-separation` (`1b85482c`) | **Base:** `609afbc1` | **Issue:** [#849](https://github.com/vvChu/ccba-agent-platform/issues/849) (`CLOSED`)

- **Thành phần chính:** Cập nhật [`0060-4hub-federated-spokes-architecture.md`](../../../docs/adr/0060-4hub-federated-spokes-architecture.md) (Mục 1 & Mục 7 Amendment `2026-11-22`): phân tách cứng SOR điều hành (`IDOP-CCBA-WAY`) khỏi SOR sổ cái `31v` (`IBST_UNIFIED_ERP` trên `[Spoke PG16 loopback]`), ủy thác chi tiết vận hành Spoke về Spoke ADR-0011 (`Accepted`), đặt cầu Closed-Loop `IDOP → ERP` loopback-only (`127.0.0.1`), xác thực kép + taxonomy fail-closed SHA-256 (`IBST_IDOP_TAXONOMY_DIR`), và chuẩn hóa 5 trục tương tác IBST.
- **Nghiệm thu:** Grok Peer Audit Pass 2 `APPROVE_PLAN` (`risk_score: 2`, `0` blocking), `validate_docs.py` / `sync_hub_adr_matrix.py --check` (`61` ADRs) / `verify-patch --preset adr,doc` / `door-triage` (`ONE_WAY_DOOR`, `tradeoff_card_valid: true`) PASS, TRIHT Cổng 0.1–0.3 (`12/12` targets PASS, `root-tests` `614 passed, 1 skipped, 10 deselected` in `29.47s` / total `30.00s`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 854` exit `0`, Issue `#849` `CLOSED` (`#issuecomment-7074500733`).

---

## 23. Lưu Trữ Phát Hành Trước Đó — Phát Hành Đợt Kép `PR #845` (`#844`) & `PR #848` (`#842`)

> **PR `#845` Đã Hợp Nhất (`--squash`):** [#845](https://github.com/vvChu/ccba-agent-platform/pull/845) (`76f48be83790a24ec28817b7f8d3f5e8f44086e8`) | **Issue:** [#844](https://github.com/vvChu/ccba-agent-platform/issues/844) (`CLOSED`) | **Branch:** `fix/issue-844-md-spoke-retrospective-gates` (`e2a42753`)  
> **PR `#848` Đã Hợp Nhất (`--merge` theo `RULE-2.21`):** [#848](https://github.com/vvChu/ccba-agent-platform/pull/848) (`deeae22d7564f629f54298403cae9d24f0c71dd1`) | **Issue:** [#842](https://github.com/vvChu/ccba-agent-platform/issues/842) (`CLOSED`) | **Branch:** `feat/issue-842-ooxml-xlsx-seam` (`07c6549e`, rebased trên `76f48be8`)

- **Thành phần chính PR `#845`:** Bổ sung `resolve_target_adr_dir()`, `--adr-dir`, `--create-adr-dir` tại [`sync_hub_adr_matrix.py`](../../../scripts/sync_hub_adr_matrix.py); thêm `--profile generic-spoke` tại [`compact_session_learnings.py`](../../../scripts/governance/compact_session_learnings.py); nâng `/ccba-session-retrospective` `v1.7.2`; bổ sung 5 ca test tại [`test_sync_adr_matrix.py`](../../../tests/governance/test_sync_adr_matrix.py) và [`test_compact_session_learnings.py`](../../../tests/governance/test_compact_session_learnings.py).
- **Thành phần chính PR `#848`:** Triển khai deep subpackage `ccba_ooxml.xlsx` ([`xlsx/__init__.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/xlsx/__init__.py), PEP 562 lazy exports tại [`__init__.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/__init__.py), [`calc.py`](../../../packages/ccba-ooxml/src/ccba_ooxml/calc.py), [`seam-contracts.yaml`](../../../seam-contracts.yaml), [`verify-ccba-ooxml/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-ooxml/SKILL.md), [`test_xlsx.py`](../../../packages/ccba-ooxml/tests/test_xlsx.py), [`2026-11-22_issue_842_ooxml_xlsx_seam_grilling_resolution.md`](../decisions/2026-11-22_issue_842_ooxml_xlsx_seam_grilling_resolution.md)).
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (`12/12 targets PASS` x2), `8/8` CI `SUCCESS` x2, `audit_pr_comments.py` exit `0`, `git cat-file -e 7259350d8020834c52ab88e4c5681e165612cc8b^{commit}` exit `0`, `compile_catalog.py --check` PASS, `test_verification_harness_dogfood.py` `5 passed`, `run_verify_ooxml.py` `6 passed`.

---

## 24. Lưu Trữ Phát Hành Trước Đó — Siết Chặt Startup `.env` ASGI & Neo `.ruff.toml` `conftest.py` (`PR #841`)

> **Pull Request Đã Hợp Nhất (`--merge` theo `RULE-2.21`):** [#841](https://github.com/vvChu/ccba-agent-platform/pull/841) (`3d582834d0e652f7932318daa3cc83456dabe778`) | **Issue Đã Đóng:** [#840](https://github.com/vvChu/ccba-agent-platform/issues/840) (`CLOSED`) | **Branch:** `docs/issue-840-harden-asgi-env-conftest-ruff` (`f9e3e71f` -> `c3ce5041`) | **Base:** `a0282a9e`

- **Thành phần chính:** Bổ sung checklist startup `.env` & session active (`api.md`), bump `/ccba-code-review` `v1.8.1`, bump `/ccba-implement` `v1.2.2` neo `./conftest.py` và `urlunparse()`, re-anchor `verify-ccba-code-review` & `verify-ccba-implement` tại `a0282a9e`.
- **Nghiệm thu:** TRIHT Cổng 0.1–0.3 (`12/12 targets PASS`), `8/8` CI `SUCCESS`, `audit_pr_comments.py --pr 841` exit `0`, `test_verification_harness_dogfood.py` `5 passed`.

---

## 25. Lưu Trữ Phát Hành Trước Đó — Nâng Cấp `/ccba-book-compiler` v1.5.4 (`PR #817`)

> **Pull Request Đã Hợp Nhất (`--squash`):** [#817](https://github.com/vvChu/ccba-agent-platform/pull/817) (`1de529cb5a47274d6d570f310b87bff193274140`) | **Nhánh:** `feat/book-compiler-v154` (`ba079377` -> `1de529cb`) | **Base:** `170c04f3`

| Thành Phần | Tệp Thay Đổi Chính | Nội Dung Kỹ Thuật Cốt Lõi | Trạng Thái |
| :--- | :--- | :--- | :---: |
| **1. Đồng bộ Kernel Skill `v1.5.4`** | [`.agents/skills/ccba-book-compiler/SKILL.md`](../../../.agents/skills/ccba-book-compiler/SKILL.md) | Nâng phiên bản `1.5.3` -> `1.5.4` (`6-Phase SOP v1.5.4`); đăng ký hai Spoke pipeline seams mới (`scripts/pipeline/book_staging_recovery.py`, `scripts/pipeline/book_link_verifier.py`) và cập nhật Bất biến #1 cho phép staging lũy đẳng từ thư mục `<Book_Stem>_MD` sạch hoặc khi `.epub`/`.pdf` gốc đã lưu trữ (đối ứng Spoke PR `vvChu/vvc-second-brain-scripts#144`). | Verified |
| **2. Đăng ký Parity Seams của Spoke** | [`tests/governance/test_workflow_script_parity.py`](../../../tests/governance/test_workflow_script_parity.py) | Bổ sung `scripts/pipeline/book_link_verifier.py` và `scripts/pipeline/book_staging_recovery.py` vào `SPOKE_SPECIFIC_SCRIPTS` để bảo đảm 100% kiểm định liên kết nội tuyến trong skill. | Verified |
| **3. Tái biên dịch Cổng Tài liệu Tĩnh** | [`docs/index.html`](../../../docs/index.html) | Cập nhật cổng web tĩnh qua `python3 scripts/governance/compile_skills_docs.py --write` và đối soát qua `--check`. | Verified |

- **TRIHT & Dual-Gate (`PR #817`):** Cổng 0.1 `PASS`, Cổng 0.2 **12/12 PASS** (`root-tests` `602 passed, 1 skipped, 10 deselected` in `27.93s`), Cổng 0.3 `PASS`; `8/8` CI `SUCCESS`, `audit_pr_comments.py` Exit Code `0` (`IC_kwDOQzfV088AAAABoRr_IA`), Grok Pass 3 `APPROVE_PLAN` (`3b5fd6e0-d35f-4560-973a-244bf9aa7245`, `risk_score: 2`, `0` blocking).
