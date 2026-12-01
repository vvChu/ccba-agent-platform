# 🧭 CCBA Central Knowledge Base Index (LLM-Wiki Master Catalog)

> **Vai trò:** Bản đồ Danh mục & Cấu trúc Phân loại Tri thức Trung tâm (Master Knowledge Catalog) cho CCBA Agent Platform.  
> **Mô hình:** 3-Tier LLM-Wiki (Raw Sources $\rightarrow$ Curated Wiki Index/Log $\rightarrow$ Health Linter/Query).  
> **Nhật ký Đột biến:** Xem lịch sử cập nhật chi tiết tại [log.md](log.md).

---

## 📌 1. Nền Tảng Cốt Lõi & Từ Điển Thuật Ngữ (Core Invariants & Vocabulary)

- [CONTEXT.md](CONTEXT.md): Từ điển thuật ngữ domain xây dựng, BIM, pháp điển hóa và các nguyên lý kiến trúc nền tảng.
- [session_learnings.md](session_learnings.md): Kho tri thức 30+ nguyên lý thực chiến qua các phiên làm việc (Process Locks, 2-Tier Test SLA, Windows Subprocess, Deep Modules).
- [wiki/index.md](wiki/index.md): **[MỚI]** Chỉ mục điều hướng trung tâm của Historical LLM Wiki (`.md/knowledge/wiki/`, `COND-02`/`COND-03` — *"Write History, Not the Present"*).
- [wiki/verification-harness-and-skill-governance-evolution.md](wiki/verification-harness-and-skill-governance-evolution.md): **[MỚI]** Biên niên sử tiến hóa Quản trị Kỹ năng (`ADR-0057`) và Hệ thống Kiểm định 5 Khối Single-Source (`ccba-agent-platform@ae5c1b28`).
- [port_recommendations.md](port_recommendations.md): Tổng hợp khuyến nghị porting tính năng từ các nguồn upstream.
- [upstream_skills_mapping.md](upstream_skills_mapping.md): Bản đồ phân rã và ánh xạ kỹ năng giữa ClaudeKit, MattPocock và CCBA Platform.
- [upstream_sources.yaml](upstream_sources.yaml): Định nghĩa các nguồn upstream chính thức.

---

## 📜 2. Quy Chuẩn & Phương Pháp Luận Nghiệp Vụ (Domain Guidelines & Standards)

- [fdi_client_communication_playbook.md](fdi_client_communication_playbook.md): **[MỚI]** Cẩm nang Chuẩn Mực Hành Văn & Ngoại Giao Kỹ Thuật Với Khách Hàng FDI (Internal Forwarding Optimization).
- [ccba_brand_identity_guidelines.md](ccba_brand_identity_guidelines.md): **[MỚI]** Quy chuẩn Nhận diện Thương hiệu CCBA (ver 3.4) — Hệ thống màu WCAG AAA, Responsive Logo, Typography 2 tầng và Slogan.
- [guidelines/domain_success_criteria_rubrics.md](guidelines/domain_success_criteria_rubrics.md): **[MỚI]** Quy chuẩn Tiêu chí Thành công & Barem điểm Rubrics Định lượng Đa miền (QC PCCC 40/30/20/10, Pháp điển VBHN 35/35/20/10, Viết Học thuật 35/25/25/15).
- [guidelines/phuong_phap_luan_lap_trinh_agentic.md](guidelines/phuong_phap_luan_lap_trinh_agentic.md): Cẩm nang phương pháp luận lập trình Agentic AI thực chiến.
- [guidelines/CCBA_ADM_QD_006_Rev00_BoNhiemMEP.md](guidelines/CCBA_ADM_QD_006_Rev00_BoNhiemMEP.md): Quyết định bổ nhiệm nhân sự phụ trách bộ môn MEP.
- [guidelines/CCBA_RD_VBPL_004_Rev00-ND_30_2020_CongTacVanThu.md](guidelines/CCBA_RD_VBPL_004_Rev00-ND_30_2020_CongTacVanThu.md): Hướng dẫn công tác văn thư theo Nghị định 30/2020/NĐ-CP.
- [guidelines/CCBA_SOP_001_Rev00-Brainstorming_Workflow.md](guidelines/CCBA_SOP_001_Rev00-Brainstorming_Workflow.md): Quy trình thao tác chuẩn cho phiên Brainstorming.
- [questionnaires/to-questionnaire-sample-pccc.md](questionnaires/to-questionnaire-sample-pccc.md): Bảng câu hỏi mẫu Discovery thẩm tra PCCC đa bộ môn.

---

## 🏗️ 3. Quyết Định Kiến Trúc & Thiết Kế (Architecture & ADRs)

- [decisions/2026-12-01_peer_coordination_hardening_grilling_resolution.md](decisions/2026-12-01_peer_coordination_hardening_grilling_resolution.md): **[AWAITING_PROCEED — Peer Plan Audit Pass 2 APPROVED]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q5`) & Kế Hoạch Hardening Cơ Chế Phối Hợp Antigravity ↔ Grok (`IMP-1..IMP-5`) hậu thực đo `c933f51a` (**Cross-Family Peer Plan Audit `claude-opus-5-5-high [FALLBACK]` 2 Pass** `0ef56b5f` $\to$ `c3f8223e` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking, tiếp thu `COND-01..09` & `N-01..05`): đồng bộ live `status.json` pre/finally (`peer.py`), Session-Sticky Model Affinity cho Tier 1–2 khi `--resume` qua `opts["resume_session_id"]` & `usage.json` (`N-01`, `N-03`, `N-04`, `N-05`, nối `--dry-run` `COND-02`), nhất quán Prose↔YAML `blocking: true` (`_peer_watchdog.py`), cảnh báo phi chặn `[WARN-SIGNOFF-MISSING-TRIAGE]` + kỷ luật call-site (`PEER_HANDSHAKE.md`), và sửa doc drift `64 KB -> 128 KB`.
- [decisions/2026-11-30_skill_usage_effectiveness_and_telemetry_hardening_grilling_resolution.md](decisions/2026-11-30_skill_usage_effectiveness_and_telemetry_hardening_grilling_resolution.md): **[AWAITING_PROCEED — Peer Plan Audit 3 Pass APPROVED]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q5`) & Kế Hoạch Khép Vòng Telemetry, Hiệu Chỉnh Bộ Đo Hiệu Quả Skill & Giảm Ma Sát Retrospective (`Cross-Family Peer Audit` `claude-opus-5-5-high [FALLBACK]` 3 Pass `539397c4` $\to$ `1b21ef77` $\to$ `1d085283` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking, tiếp thu `COND-01..16`, `COND-P2-01..06`, `COND-P3-01..02`): chia 2 Đợt — Đợt 1 (`PR 1` nối `--sync-ledger` vào Phase 2 cron, vá Ghost `0-token` fallback HTML trước `NO_DATA`, hiệu chỉnh `_turn_stream.py` v2 `TOOL_FRICTION` vs `Traceback`, miễn scratch `ccba-code-review`, tách KPI Terminal vs Router qua YAML; `PR 2` thêm `--upsert-rule` byte-exact `10,240` B & `--append-entry` vào `compact_session_learnings.py`, giữ `ccba-session-retrospective <= 6,584` tokens); Đợt 2 (`PR 3` Top-5 Tier-1 `N=12` eval + contract tests; `PR 4` + Spoke PR tinh gọn skill ngủ đông & dọn `34` skill dư ở `dgx-spark-toolkit`).
- [decisions/2026-11-29_peer_failover_json_classification_and_observability_grilling_resolution.md](decisions/2026-11-29_peer_failover_json_classification_and_observability_grilling_resolution.md): **[COMPLETED — `PR #937` @ `e6a0664d`]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) & Kế Hoạch Vá Phân Loại JSON `updates.jsonl` (cô lập lượt hiện tại, allowlist `retry_state(exhausted)`/`turn_completed`, bỏ regex trên `stdout` tự do + kiểm `stopReason` JSON envelope), Alias `REVISE_IMPL`/`REVISE_CODE` + Chỉ thị Read-Only System Prompt, Log `[PEER-COOLDOWN]` + `--dry-run` `Effective Chain`, và `peers.grok.name` / `latest_verdict.model` động trong `status.json` (**Cross-Family Peer Plan Audit `claude-opus-5-5-high [FALLBACK]` 2 Pass** `0a4f0b64` $\to$ `5fbcaa4d`, `risk_score: 2`, `0` blocking, tiếp thu `COND-01..09` + `COND-P2-01..04`; hậu triển khai `arch_audit` `5b9e583a` `APPROVE`).
- [decisions/2026-11-29_peer_4tier_failover_cooldown_grilling_resolution.md](decisions/2026-11-29_peer_4tier_failover_cooldown_grilling_resolution.md): **[COMPLETED — `PR #933` @ `d2bf4acc`]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) & Triển Khai Peer Failover 4 Tầng Chéo Họ (`grok-4.7` $\to$ Anthropic `claude-opus-5-5-high`/`4-6` $\to$ Gemini 4 `carbon`/`hydrogen`/`38-flash` $\to$ Local `qwen-local`/`local-coder`), Selective Quota Cooldown (`~/.grok/.ccba_quota_cooldown.json`, 30m TTL), Sửa lỗi `peer-co-review`, Option A `recover_session_reasoning_tokens` ($\ge 50$), `COND-SAME-FAMILY-REVIEW` & Opus/Gemini4/Grok FinOps Rate Cards (**Cross-Family Peer Plan Audit `claude-opus-4-6` 2 Pass** `3cb70b2a` $\to$ `1cce1cf9` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking).
- [decisions/2026-11-27_peer_v27_post_upgrade_hardening_resolution.md](decisions/2026-11-27_peer_v27_post_upgrade_hardening_resolution.md): **[PR-1 MERGED (`#931` @ `bd8f4c50`) — PR-2 IN_PROGRESS]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q5`) & Kế Hoạch Triển Khai `v2.7.1` Hardening Cơ Chế Phối Hợp Peer Hậu Kiểm Toán `75` Lượt Thực Tế (`Grok Peer Audit` 2 Pass `1d5b5afb` $\to$ `a986055b` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking, `COND-YAML-01`, `COND-CHAIN-02`, `COND-CR-03`, `COND-Q3-04`, `COND-PORT-05` `100%` `[ADOPT_AS_IS]`/`[ADOPT_ADAPTED]`): tách `2` Atomic Micro-PRs (`PR-1` tạo `_peer_yaml.py` strict-first/fail-closed + block-scalar tracker cứu `3/3` ca `ScannerError` giữ `_peer_models.py <= 789/800` LOC và nâng `code_review.timeout` `450s -> 600s`; `PR-2` chặn False Green skip-review `< 10★` CodeRabbit trong `audit_pr_comments.py`, thêm `--baseline-since` + port predicate ghép chuỗi `12h` vào `audit_peer_effectiveness.py`, đồng bộ `execution_coordination_guardrails.md <= 24,576 B` + `PEER_HANDSHAKE.md` với ngưỡng `audit_direct <= 100 LOC / <= 3` tệp) và `Phase 3` `sync_spoke.py --all --apply`.
- [decisions/2026-11-26_self_telemetry_and_eval_overhaul_grilling_resolution.md](decisions/2026-11-26_self_telemetry_and_eval_overhaul_grilling_resolution.md): **[IN_PROGRESS — Wave 0 Issue `#910`]** Biên Bản Phỏng Vấn Grilling (`Q1`–`Q4`) & Kế Hoạch Triển Khai `v3` Cải Tổ Hệ Thống Tự Thu Thập Dữ Liệu & Cơ Chế Tự Cải Tiến (`Grok Peer Audit` 3 Pass `358fac61` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking): tách 3 Atomic Micro-PRs (Wave 0 đóng `#910` với `_eval_guards.py`, `router_advisor` + `eval_ccba_ask.json` `12` ca `TIER_B`, `skill_governance` `v2` + `locked` mặc định + Hard Holdout Gate trước commit; Wave 1 `_turn_stream.py` + `SIDE_EFFECT_VIOLATION` + `skill_invocations.jsonl` + `_fleet_scanner.py` Maskara/`spoke_id`; Wave 2 `audit_skill_effectiveness.py` Pre/Post A/B + `--drift-check`).
- [decisions/2026-11-26_ccba_codebase_design_v150_grilling_resolution.md](decisions/2026-11-26_ccba_codebase_design_v150_grilling_resolution.md): **[COMPLETED — `PR #914` @ `a338d14e`, `PR #915` @ `ef14e517`]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai `v1.1` Nâng Cấp `/ccba-codebase-design` `v1.5.0` & Bộ Kiểm Định Profile-B `verify-ccba-codebase-design` (`Q1`–`Q4` + Grok Pass 1 `39058d39` / Pass 2 `d426e9a2` **`APPROVE_PLAN`**, `risk_score: 2`, `0` blocking, `COND-01..06` `100%` `[ADOPT_AS_IS]`).
- [decisions/2026-11-25_peer_v27_closed_loop_grilling_resolution.md](decisions/2026-11-25_peer_v27_closed_loop_grilling_resolution.md): **[PR-1 MERGED (#904 @ 222420ec) — PR-2 IN_PROGRESS]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai `v2.7`: Closed-Loop Measurement & Hybrid `$0/month` Advisory PR Review (`Q1`–`Q5` + Grok Pass 1..3 `46854cf9` / `8bbe8aea` / `58895492`, `COND-01..08` `100%` `[ADOPT_AS_IS]`/`[ADOPT_ADAPTED]`): thay thế Copilot Pro hết hạn bằng **CodeRabbit Free** (`.coderabbit.yaml` schema v2 cho `2` repo `PUBLIC` `ccba-agent-platform` + `ccba-legal-knowledge`, SSOT `.github/bugbot-rules.md`) kết hợp **Grok `code_review`** cho `3` Spoke `PRIVATE` & `2` repo local; mở rộng `audit_pr_comments.py` đa bot (`copilot` + `coderabbitai[bot]`, check `Actionable comments posted: [1-9]\d*` trước marker walkthrough theo `COND-07`, `NO_AI_REVIEW` `[WARN]` `exit 0` / `--require-review` `exit 3`, giữ `parse_cli_args()` 2-tuple), thêm `Escaped-From-PR` / `Incident-to-Eval` + re-anchor `verify-ccba-create-pr`, tạo `audit_peer_effectiveness.py` đo 5 KPI `Pre/Post-v2.6`, khóa ngưỡng opt-in `peer-co-review` (`0` sửa `_peer_co_review.py`), và gỡ `copilot_code_review` khỏi `#11593010` / `#23696513` + `sync_spoke.py --all --apply`.
- [decisions/2026-11-24_peer_collaboration_v26_grilling_resolution.md](decisions/2026-11-24_peer_collaboration_v26_grilling_resolution.md): **[IN_PROGRESS — `PR #902` merged @ `e07cf8c4`]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Nâng Cấp Cơ Chế Hợp Tác Peer Collaboration `v2.6` (`Q1`–`Q5` + Grok Pass 2 `APPROVE_PLAN`, `risk_score: 2`, `blocking_conditions: 0`): định vị *"Antigravity Build + Grok Adversarial Gatekeeper"* (`ADR-0063`), hạ `audit_plan` `12 -> 9` turns + ép batching tool & Bản đồ `file:line`, khóa `blocking: true` 4 nhóm lỗi + KISS check §20.3, sửa FinOps chiết khấu `cachedReadTokens` (`telemetry.py` / `_peer_telemetry.py`) & chuyển `code_review` sang `grok-4.7` (`8`t, `high`, `450s`, fallback `grok-4.7-build-fast`), và cảnh báo + untrack an toàn `203` tệp nháp trên 5 Spoke.
- [decisions/2026-11-22_issue_842_ooxml_xlsx_seam_grilling_resolution.md](decisions/2026-11-22_issue_842_ooxml_xlsx_seam_grilling_resolution.md): **[PR-1 MERGED (`#931` @ `bd8f4c50`) — PR-2 IN_PROGRESS]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Issue `#842` (`Q1`–`Q4` + Grok Pass 2 `APPROVE_PLAN` `blocking_conditions: 0`): mở rộng `ooxml_processor.v1` với deep subpackage `ccba_ooxml.xlsx` (`XlsxTemplateFiller`, `XlsxWorkbookWriter`, `XlsxReader`, `XlsxFillConfig`, `XlsxHeaderStyle`, `sanitize_xlsx_value`, `XlsxMediaLimitError`, `MergedCellWriteError` — nâng public exports `64 -> 72`), `openpyxl>=3.1.0` lazy-exported, preflight `RULE-5.13` dùng chung, và đồng bộ `seam-contracts.yaml` / `verify-ccba-ooxml`.
- [decisions/2026-11-21_wave3_ccba_dune_h4_skill_diet_scope_ratchet_grilling_resolution.md](decisions/2026-11-21_wave3_ccba_dune_h4_skill_diet_scope_ratchet_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Đợt 3 (`Q1`–`Q4`, `H4`: `PR #836` `f3fcc3e1`, `PR #837` `91d55695`, `PR #838` `3fe13a53` + `IDOP-CCBA-WAY` `I4` sync): Token Ratchet 1 chiều (`3,500` MI / `4,000` DMI), nén `Platform-Aware Architecture Posture` sang frontmatter `posture`/`seam_ids` trên `77/77` skills, điền `scope` & thu gọn `_core` (`45 -> 33`, `MI: 10 -> 7`), gọt Level-3 `11` bloated skills (`0` MI còn trong baseline, `15` DMI grandfathered `<= 6,863` tok), và đồng bộ `--prune-unscoped` sang `IDOP-CCBA-WAY` (`69 -> 63` thư mục, `-26.20%` dung lượng `SKILL.md`).
- [decisions/2026-11-20_wave2_ccba_dune_idop_h2_h3_i3_grilling_resolution.md](decisions/2026-11-20_wave2_ccba_dune_idop_h2_h3_i3_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Đợt 2 Xuyên Trục (`Q1`–`Q4`, `H2 + H3 + I3`): Kích hoạt `Ruff TID251` + CI Parity `seam-contracts.yaml` + Seam Fix-Hints (`PR-H2`), Tier-0 Pure-Stdlib `_guardrail_manifest.py` LF-SHA-256 + xuất `scope` & `scope_pruner.py --prune-unscoped` giữ nguyên trần ratchet Wave 1 (`PR-H3`), và Playwright Cockpit Visual Evidence cô lập + đồng bộ manifest sang `IDOP-CCBA-WAY` (`PR-I3`).
- [decisions/2026-11-20_wave1_ccba_dune_idop_h1_i1_i2_grilling_resolution.md](decisions/2026-11-20_wave1_ccba_dune_idop_h1_i1_i2_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Đợt 1 Xuyên Trục (`Q1`–`Q4`, `H1 + I1 + I2`): Tier-0 `_module_size_budget.py` Đa Layout Ratchet, Khóa Trần `30` PY + `2` JS Monoliths & Ruff 2 Tầng trên `IDOP-CCBA-WAY`, cùng `4` Định Lý `Hypothesis` QCTK 2815 Điều 11 (`0-flake`).
- [decisions/2026-11-20_hub_hygiene_spoke_ci_monolith_zero_grilling_resolution.md](decisions/2026-11-20_hub_hygiene_spoke_ci_monolith_zero_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Nghiệm Thu 2 Đợt (`Q1`–`Q5`, `PR #822..#830`): Hub Hygiene (`nightly-slow-tests.yml` + `6` nhánh), Cài Runner ARM64 `vvc-second-brain` & Sync `6/6` Spokes (`PR #253`/`#60`/`#145`), Bước B Spoke CI (`PR #254`/`#61`), và Hoàn Tất Wave 4 Monolith Zero (`0/7`, `module_budget_baseline.json == {}`, `8,670 -> 0 LOC` ratchet, đóng `[FOG-003]`).
- [decisions/2026-11-18_workspace_maskara_ooxml_grilling_resolution.md](decisions/2026-11-18_workspace_maskara_ooxml_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Nghiệm Thu Thực Thi 3 Ứng Viên Làm Sâu Seam Workspace/Hub, Maskara & OOXML (`PR #804..#808`: `resolve_workspace_and_hub_roots` `6.17 ms` / `10` adapters, `redact_secrets_and_pii` `3` dialects + `PII_REGEX_PATTERNS`, `ParsedOOXMLPackage` `16` unpacked parses / `0% parser=None` / `5.65 ms` & ZIP SHA-256 tất định).
- [decisions/2026-11-16_harness_agent_envelope_grilling_resolution.md](decisions/2026-11-16_harness_agent_envelope_grilling_resolution.md): **[MỚI]** Biên Bản Phỏng Vấn Grilling & Kế Hoạch Triển Khai Clean-Room Agent-First JSON Envelope, `next_actions` & Semantic Exit Codes cho `ccba-harness` (`Q1`–`Q4`, `ADR-0067`).
- [decisions/2026-11-15_core_seams_and_governance_grilling_resolution.md](decisions/2026-11-15_core_seams_and_governance_grilling_resolution.md): **[COMPLETED]** Biên Bản Phỏng Vấn Grilling & Nghiệm Thu Thực Thi 3 Ứng Viên Kiến Trúc Lõi (`PR #751..#758`: PEP 562 4 package lõi `4.27–22.06 ms`, `parse_markdown_frontmatter` 13 callers & `SkillValidator <= 450 LOC`, `_parameter_cleanliness` stdlib Tier-0 scanner `0.30s`).
- [../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md](../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md): **[MỚI]** ADR-0067: Danh mục Cửa Một Chiều 3 Tầng (One-Way Door Manifest) và Cơ chế Áp lực ngược (Backpressure Circuit-Breaker).
- [../../docs/adr/0060-4hub-federated-spokes-architecture.md](../../docs/adr/0060-4hub-federated-spokes-architecture.md): **[MỚI]** ADR-0060: Kiến trúc Liên bang 4-Hubs × Spokes & Điều phối Hệ sinh thái Tri thức Phi tập trung.
- [decisions/2026-11-11_sync_upstream_xia_grilling_resolution.md](decisions/2026-11-11_sync_upstream_xia_grilling_resolution.md): **[MỚI]** Biên Bản Quyết Định & Kế Hoạch Triển Khai v2.2: Nâng Cấp `/ccba-sync-upstream` ↔ `/ccba-xia` (`APPROVE_PLAN`, Issue #706).
- [decisions/2026-11-11_ccba_build_skill_grilling_resolution.md](decisions/2026-11-11_ccba_build_skill_grilling_resolution.md): **[MỚI]** Biên Bản Phỏng Vấn Grilling & Stress-Test Kiến Trúc Kỹ Năng `/ccba-build-skill` (`v1.1.1`).
- [decisions/2026-11-11_ccba_skill_repair_grilling_resolution.md](decisions/2026-11-11_ccba_skill_repair_grilling_resolution.md): **[MỚI]** Biên Bản Phỏng Vấn Grilling & Stress-Test Kiến Trúc Kỹ Năng `/ccba-skill-repair` (`v1.1.0`).
- [grilling_live_artifacts_and_charter.md](grilling_live_artifacts_and_charter.md): **[MỚI]** Biên Bản Phỏng Vấn Socratic Grilling: Thiết Kế Live State Artifacts & Tích Hợp 11 Ghế CCBA Charter (ADR-0058).
- [specs_and_roadmaps/Arch_Proposal_Hub_Spoke_Sync_Strategy.md](specs_and_roadmaps/Arch_Proposal_Hub_Spoke_Sync_Strategy.md): Chiến lược đồng bộ hóa Hub-and-Spoke giữa Platform và các dự án vệ tinh.
- [specs_and_roadmaps/adr_0010_skills_integration.md](specs_and_roadmaps/adr_0010_skills_integration.md): ADR-0010 về tích hợp kỹ năng AI.
- [specs_and_roadmaps/adr_0011_legal_intel_deep_module.md](specs_and_roadmaps/adr_0011_legal_intel_deep_module.md): ADR-0011 về Deep Module hóa gói `ccba-legal-intel`.
- [specs_and_roadmaps/adr_0012_ccba_ai_pure_gateway.md](specs_and_roadmaps/adr_0012_ccba_ai_pure_gateway.md): ADR-0012 về kiến trúc AI Gateway thuần túy.
- [specs_and_roadmaps/adr_0013_knowledge_evolution_loop.md](specs_and_roadmaps/adr_0013_knowledge_evolution_loop.md): ADR-0013 về Vòng lặp Tiến hóa Tri thức Knowledge Loop.
- [adr/adr_20260815_224158_chuan_hoa_deep_seams_cho_4_sub_systems_t.md](adr/adr_20260815_224158_chuan_hoa_deep_seams_cho_4_sub_systems_t.md): Chuẩn hóa Deep Seams cho 4 hệ thống con.

---

## 🔬 4. Nghiên Cứu Chuyên Sâu & Phân Tích Upstream (Research & Studies)

- [research_and_studies/research-self-telemetry-and-self-improvement-lessons.md](research_and_studies/research-self-telemetry-and-self-improvement-lessons.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép (`Dual-Agent Adversarial`): Bài Học Từ Kiểm Toán Thực Nghiệm `/ccba-ask` (`543` transcripts, `62T/46C`) Cho Hệ Thống Tự Thu Thập Dữ Liệu & Cơ Chế Tự Cải Tiến (`70/77` `velocity_state.json`, `61` `RED_QUARANTINE_LOCKED`, `74` `*_plateau.md`, lộ trình 3 Waves đóng Issue `#910`).
- [research_and_studies/research-hub-spoke-idop-ccba-way-next-steps.md](research_and_studies/research-hub-spoke-idop-ccba-way-next-steps.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép (`Dual-Agent Adversarial`): Kiểm Toán Hoạt Động Song Song Hai Spoke (`ERP` Sóng 4 × `IDOP` Bridge Sóng 3) & Lộ Trình R&D Tiếp Theo Cho Mô Hình Hub-Spoke Vận Hành CCBA WAY Trên Nền Tảng IDOP.
- [research_and_studies/research-tose-sh-public-architecture.md](research_and_studies/research-tose-sh-public-architecture.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép (`Dual-Agent Adversarial`): Giải Phẫu Kiến Trúc Công Khai Của TOSE (`tose.sh`) & Bản Đồ Đối Sánh Cho Hệ Sinh Thái CCBA.
- [research_and_studies/research-3-tier-portal-progressive-disclosure.md](research_and_studies/research-3-tier-portal-progressive-disclosure.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép (`RES-2026-UX-3TIER-001`): Kiến Trúc Cổng Thông Tin 3 Tầng ("Tối Giản & Hé Lộ Dần" / 3-Tier Progression of Attention) & Định Tuyến 14 Kho Mã Nguồn Mở UI/UX.
- [research_and_studies/research-reverse-engineer-anything-and-hub-spoke-applications.md](research_and_studies/research-reverse-engineer-anything-and-hub-spoke-applications.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép: Hệ Sinh Thái "Reverse Engineer Anything" (`morluto/rea`, `kong`, `replica-skill`, `unbrowse`) & Ứng Dụng Vào Kiến Trúc `4-Hubs × Federated Spokes`.
- [research_and_studies/research-cursor-bugbot-adaptations.md](research_and_studies/research-cursor-bugbot-adaptations.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép: Áp Dụng Mô Hình "2,500 PRs/Month" & Bugbot Review Vào CCBA Agent Platform.
- [research_and_studies/decision-log-sprint1-improvements.md](research_and_studies/decision-log-sprint1-improvements.md): **[MỚI]** Biên Bản Quyết Định Thiết Kế: Cải Tiến Nền Tảng CCBA Theo Mô Hình Cursor/Bugbot (Sprint 1).

- [research_and_studies/research-ccba-issue-tree-upgrade-proposals.md](research_and_studies/research-ccba-issue-tree-upgrade-proposals.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép: Phương Hướng Nâng Cấp Kỹ Năng /ccba-issue-tree, Tra Cứu Tri Thức Liên-Spoke 3 Tầng & Cơ Chế Cắt Tỉa Nhánh Tự Động.
- [research_and_studies/research-ccba-ai-module-architecture.md](research_and_studies/research-ccba-ai-module-architecture.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện Kép: Kiến trúc Module ccba-ai, Embedding Compatibility, Streaming Tokens & Timeout Scaling (Issue #280).
- [research_and_studies/research-agent-architecture-packages-skills-orchestrators.md](research_and_studies/research-agent-architecture-packages-skills-orchestrators.md): **[MỚI]** Báo cáo Nghiên cứu RES-2026-ARCH-001 v1.2: Kiến trúc Agent 3 Tầng, Khung Quyết Định Hai Giai Đoạn và Chỉ số Phân rã Kỹ năng (GPI).
- [research_and_studies/research-rename-skills-vs-alias.md](research_and_studies/research-rename-skills-vs-alias.md): **[MỚI]** Báo cáo Nghiên cứu & Phản biện: Đổi tên trực tiếp Skills sang namespace ccba-* vs Cơ chế Alias.
- [research_and_studies/research-brand-refinements.md](research_and_studies/research-brand-refinements.md): **[MỚI]** Báo cáo Đánh giá & Tinh chỉnh Bộ Nhận diện Thương hiệu CCBA (ver 3.3 $\rightarrow$ ver 3.4).
- [research_and_studies/research-minimalist-slide-design.md](research_and_studies/research-minimalist-slide-design.md): **[MỚI]** Nghiên cứu Kiến trúc Trình chiếu Tối giản Thụy Sĩ (Swiss Minimalist Presentation System).
- [research_and_studies/research-storytelling-with-you-patterns.md](research_and_studies/research-storytelling-with-you-patterns.md): **[MỚI]** Báo cáo Nghiên cứu & Ứng dụng "Storytelling With You" (Cole Nussbaumer Knaflic).
- [research_and_studies/codebase_summary.md](research_and_studies/codebase_summary.md): Báo cáo tóm tắt kiến trúc codebase CCBA.
- [research_and_studies/vibe_coding_sdlc_analysis.md](research_and_studies/vibe_coding_sdlc_analysis.md): Phân tích quy trình phát triển phần mềm theo định hướng AI-first.
- [research_and_studies/thuvienphapluat_structure_analysis.md](research_and_studies/thuvienphapluat_structure_analysis.md): Phân tích cấu trúc dữ liệu và API của Thư Viện Pháp Luật (TVPL).
- [research_and_studies/claudekit_architectural_study.md](research_and_studies/claudekit_architectural_study.md): Nghiên cứu kiến trúc framework ClaudeKit.
- [research_and_studies/claudekit_skills_analysis.md](research_and_studies/claudekit_skills_analysis.md): Khảo sát hệ thống skills của ClaudeKit.
- [research_and_studies/claudekit_mattpocock_skills_reference.md](research_and_studies/claudekit_mattpocock_skills_reference.md): Tài liệu tham chiếu chi tiết skills của Matt Pocock.
- [research_and_studies/claudekit_docs_manager_research.md](research_and_studies/claudekit_docs_manager_research.md): Nghiên cứu quản trị tài liệu kỹ thuật.
- [research_and_studies/claudekit_docs_manager_resolution.md](research_and_studies/claudekit_docs_manager_resolution.md): Biên bản thống nhất giải pháp Docs Manager.
- [research_and_studies/claudekit_marketing_port_analysis.md](research_and_studies/claudekit_marketing_port_analysis.md): Phân tích module Marketing & Copywriting.
- [research_and_studies/claudekit_porting_comparison.md](research_and_studies/claudekit_porting_comparison.md): So sánh chi tiết trước và sau khi porting.
- [research_and_studies/power_platform_skills_comparison.md](research_and_studies/power_platform_skills_comparison.md): Đánh giá tích hợp Microsoft Power Platform.
- [research_and_studies/research-platform-init-setup-sync.md](research_and_studies/research-platform-init-setup-sync.md): Nghiên cứu cơ chế khởi tạo và đồng bộ Hub-Spoke.
- [research_and_studies/port_recommendations.md](research_and_studies/port_recommendations.md): Danh mục chi tiết đề xuất porting.
- [research_and_studies/ai_gateway_quota_matrix_and_routing_architecture.md](research_and_studies/ai_gateway_quota_matrix_and_routing_architecture.md): Ma trận Quota và Kiến trúc Định tuyến AI Gateway Server Spark.
- [research_and_studies/research-issue-232-federated-rag-adversarial.md](research_and_studies/research-issue-232-federated-rag-adversarial.md): Báo cáo Phản biện Kép (Dual-Agent Adversarial) cho Issue #232 — Federated Cross-Spoke Legal RAG Engine.
- [research_and_studies/research-ccba-ai-module-architecture.md](research_and_studies/research-ccba-ai-module-architecture.md): Báo cáo Nghiên cứu Kiến trúc & Phân tích Đối kháng Module `ccba-ai` (ADR-0035, ADR-0055).
- [research_and_studies/research-route-grok-claude-via-litellm-8090.md](research_and_studies/research-route-grok-claude-via-litellm-8090.md): Báo cáo Nghiên cứu Phản biện Kép Option 3 — Đánh giá định tuyến model Claude trên Grok CLI qua LiteLLM AI Gateway (`:8090`) so với Antigravity Tools (`:8045`) (Kết luận `NO-GO`).

---

## 📋 5. Đặc Tả Kỹ Thuật & Lộ Trình Phát Triển (Specs & Roadmaps)

- [blueprints/fleet_skills_3tier_migration_blueprint.md](blueprints/fleet_skills_3tier_migration_blueprint.md): **[MỚI]** Kế hoạch & Bản đồ Di trú Toàn diện 100 Agent Skills (BLUEPRINT-2026-SKILLS-001) theo Kiến trúc 3 Tầng và Khung Quyết Định Hai Giai Đoạn.
- [plans/evals_sprint1_refactor_plan.md](plans/evals_sprint1_refactor_plan.md): **[MỚI]** Kế hoạch Triển khai Sprint 1: Tái cấu trúc Evals Engine (Declarative Mutation Strategies, SSOT Archetypes & Fault-Tolerant Scoring).
- [plans/evals_sprint2_refactor_plan.md](plans/evals_sprint2_refactor_plan.md): **[MỚI]** Kế hoạch Triển khai Sprint 2: Hoàn tất Evals Engine Refactor (Dataset Fallback ADR-0060, Scorers Modularization & Tuner Git Mutex).
- [scripts_migration_manifest.md](scripts_migration_manifest.md): **[MỚI]** Báo Cáo Khảo Sát & Ma Trận Ánh Xạ Di Trú 52 Scripts Monorepo (Ticket 3 Manifest).
- [specs/spec-structured-diff-protocol.md](specs/spec-structured-diff-protocol.md): **[MỚI]** Đặc tả Giao thức Structured Diff Protocol & Cơ chế Kiểm soát Single-Writer Engine (Ticket 4).
- [specs_and_roadmaps/agentic_programming_roadmap.md](specs_and_roadmaps/agentic_programming_roadmap.md): Lộ trình phát triển hệ sinh thái lập trình Agentic.
- [specs_and_roadmaps/auto_dev_loop_spec.md](specs_and_roadmaps/auto_dev_loop_spec.md): Đặc tả vòng lặp phát triển phần mềm tự động (Auto-Dev Loop).
- [specs_and_roadmaps/legal_sync_pipeline_spec.md](specs_and_roadmaps/legal_sync_pipeline_spec.md): Đặc tả pipeline đồng bộ văn bản pháp luật tự động.
- [specs_and_roadmaps/marketing_integration_plan.md](specs_and_roadmaps/marketing_integration_plan.md): Kế hoạch tích hợp các công cụ soạn thảo thương mại.
- [specs_and_roadmaps/spec.md](specs_and_roadmaps/spec.md): Tài liệu đặc tả kỹ thuật chung của hệ thống.
- [specs/spec-deep-seams-implementation.md](specs/spec-deep-seams-implementation.md): Đặc tả triển khai kiến trúc Deep Seams Monorepo.
- [specs/spec-safe-execution-sandbox.md](specs/spec-safe-execution-sandbox.md): Đặc tả Safe Execution Sandbox và Process Guards.
- [specs/spec-system-stability-auto-guardrails.md](specs/spec-system-stability-auto-guardrails.md): Đặc tả hệ thống rào chắn tự động ổn định hệ thống.
- [specs/spec-test-isolation-and-stability.md](specs/spec-test-isolation-and-stability.md): Đặc tả cô lập và ổn định hóa kiểm thử Pytest.
- [specs/spec-deepen-tvpl-crawler.md](specs/spec-deepen-tvpl-crawler.md): Đặc tả Deepening module TVPL VIP Crawler.
- [specs/spec-legal-intel-deep-module.md](specs/spec-legal-intel-deep-module.md): Đặc tả Deep Module cho dịch vụ Pháp điển hóa.
- [specs/spec-tu-van-phap-luat-tu-dong.md](specs/spec-tu-van-phap-luat-tu-dong.md): Đặc tả tính năng trợ lý tư vấn pháp luật tự động.
- [specs/spec-wayfinder-cancelled-error.md](specs/spec-wayfinder-cancelled-error.md): Đặc tả khắc phục lỗi timeout/cancel trong Wayfinder.

---

## 📊 6. Báo Cáo Kiểm Định, Chất Lượng & Đánh Giá (Audits & Reports)

- [../dogfood/BAO_CAO_THAM_TRA_PCCC_KIEN_TRUC.md](../dogfood/BAO_CAO_THAM_TRA_PCCC_KIEN_TRUC.md): **[MỚI]** Báo Cáo Thẩm Tra Kỹ Thuật PCCC & Kiến Trúc Dự Án Thực Tế (Mẫu PC13) — Đợt Thực Chiến Liên Hoàn Dogfooding Swarm Map-Reduce.
- [shallow_modules_audit.md](shallow_modules_audit.md): Báo cáo rà soát và đánh giá các module nông (Shallow Modules) trong toàn bộ codebase.
- [reports/ccba_docs_evaluation_report.md](reports/ccba_docs_evaluation_report.md): Báo cáo đánh giá chất lượng hệ thống tài liệu CCBA.
- [reports/drawing_comprehension_report.md](reports/drawing_comprehension_report.md): Báo cáo năng lực hiểu bản vẽ kỹ thuật của AI Vision.
- [reports/qwen_evaluation_report.md](reports/qwen_evaluation_report.md): Báo cáo benchmark các model dòng Qwen trên hạ tầng Spark.
- [reports/qwen_ntp_eval_report.md](reports/qwen_ntp_eval_report.md): Báo cáo đánh giá hiệu năng tiếp nhận tác vụ nghiệp vụ của Qwen.
- [reports/session_retrospective_2026-04-15.md](reports/session_retrospective_2026-04-15.md): Báo cáo tổng kết phiên làm việc định kỳ.
- [brainstorm_session_software_micro_agent.md](brainstorm_session_software_micro_agent.md): Biên bản thảo luận ý tưởng Micro-Agent phần mềm.
- [brainstorm_session_tvpl_vip_knowledge_pipeline.md](brainstorm_session_tvpl_vip_knowledge_pipeline.md): Biên bản thảo luận pipeline tri thức TVPL VIP.
- [brainstorm_skills_eval_legal_guardrails.md](brainstorm_skills_eval_legal_guardrails.md): Biên bản thảo luận rào chắn an toàn cho Legal Skills.
- [brainstorm_session_lauren_tan_ccba_dune_idop.md](brainstorm_session_lauren_tan_ccba_dune_idop.md): **[COMPLETED — P4 7/7]** Biên bản phiên brainstorming (Party Mode) đối chiếu triết lý "All Code Is Slop" (Lauren Tan) với 5 codebase CCBA/IBST, chiến lược cắt giảm prose SKILL.md và lộ trình 7 lát cắt P4 (Hub `H1..H4` -> `IDOP-CCBA-WAY` `I1..I3` & đồng bộ `I4`).

---

## 🛠️ 7. Vận Hành, Cài Đặt & Kết Nối Hệ Thống (Operations & Setup)

- [client-setup-guide.md](client-setup-guide.md): Hướng dẫn chi tiết thiết lập môi trường trạm làm việc cho Kỹ sư mới.
- [remote-access.md](remote-access.md): Hướng dẫn cấu hình VPN Tailscale và truy cập hạ tầng GPU Server Spark.
- [configs/SETUP_USER_GLOBAL.md](configs/SETUP_USER_GLOBAL.md): Cấu hình môi trường toàn cục và quy chuẩn tích hợp Agent.

---

## 🗄️ 8. Không Gian Vấn Đề Kỹ Thuật (Feature Issues & Trackers)

  - [issues/doc-auto-evolution/map.md](issues/doc-auto-evolution/map.md): **[MỚI]** Hệ thống Tự Tiến Hóa & Bảo Trì Tài Liệu Tự Động (AST Grounding, Zero-Deletion, Nightly PR & Telegram Alert).
  - [issues/idop-bridge/map.md](issues/idop-bridge/map.md): Cầu Nối Dữ Liệu Tầng 1 (Dự Án) ↔ Tầng 2 (IDOP CCBA & Cổng Viện).
  - [issues/5-layer-eval-legal-framework/map.md](issues/5-layer-eval-legal-framework/map.md)
  - [issues/safe-execution-sandbox/map.md](issues/safe-execution-sandbox/map.md)
  - [issues/pydantic-pure-domain-services/map.md](issues/pydantic-pure-domain-services/map.md)
  - [issues/prevent-agent-cancellation/map.md](issues/prevent-agent-cancellation/map.md)
  - [issues/ccba-ai-sdk-enhancements/map.md](issues/ccba-ai-sdk-enhancements/map.md)
  - [issues/triage-infrastructure/map.md](issues/triage-infrastructure/map.md)
  - Và các thư mục issue chuyên đề khác.
