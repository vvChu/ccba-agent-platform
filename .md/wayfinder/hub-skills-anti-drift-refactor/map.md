# 🗺️ Bản đồ Định hướng: Refactor Chống Drift 3 Sóng Trên Hub Skills (`v1.1` — Post-Grilling Locked)

> **Mã định danh:** `WAYFINDER-HUB-SKILLS-ANTI-DRIFT-20261225`  
> **Trạng thái:** `COMPLETED` *(Hoàn tất `100%` 3 Sóng + `WF-R1` trên `origin/main @ 0bc8c528` qua PRs `#1174` [`60caac0d`], `#1175` [`228fca30`], `#1176` [`0a20b64a`], và `#1184` [`0bc8c528`, gộp `WF-B1..B6` + `WF-R1`]; Base-Ancestor PASS cho cả `verify-ccba-xia` & `verify-ccba-create-pr`; global `~/.gemini/config/skills/ccba-platform/SKILL.md` đã đồng bộ)*  
> **Khởi tạo:** `2026-12-25` | **Chế độ dự án:** `hybrid` (`ccba-agent-platform` Hub Monorepo, neo `HEAD` `7e352976`)  
> **Biên bản Grilling:** [2026-12-25_hub_skills_anti_drift_3wave_grilling_resolution.md](../../knowledge/decisions/2026-12-25_hub_skills_anti_drift_3wave_grilling_resolution.md)  
> **Phạm vi áp dụng:** `14` Hub Skills trải trên `3` Sóng (Sóng A: `3` skills pháp lý/văn phòng; Sóng B: `6` skills SDLC/điều phối lõi; Sóng C: `5` skills còn tham chiếu `.agents/workflows/`) + `tests/governance/test_taxonomy_integrity.py`  
> **ADR-0061 Audit Receipt:** `ccba-platform find-seam --in markdown --out governance --json` $\to$ `NO_MATCH` (`count: 0`, tái sử dụng seam kiểm định hiện hữu `SkillValidator` + `check_skill_token_budget`) | `index_sha256`: `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`

---

## 🎯 1. Điểm Đích (Destination)

Hoàn tất chiến dịch refactor chống drift **3 Sóng** trên toàn bộ `14` Hub skills mục tiêu thông qua chuỗi Micro-PR nguyên tử (`<= 200 LOC/PR`), mỗi PR độc lập module theo `door_policy.extract_canonical_module()` (`streak == 1`, `PAVED_ROAD`) và có điểm kiểm chứng CI tất định (`exit 0`):

1. **Sóng A — Vá Luật Cũ `RULE-3.1` & Số Điều Verbatim `ADR-0059` (`135/2025/QH15`, `217/2026/NĐ-CP`, `207/2026/NĐ-CP`, `206/2026/NĐ-CP`):**
   - Hiệu đính đồng bộ cả `checklist_master.yaml`, `checklist_by_project.md` và `training_handout.md` tại `ccba-completion-checklist` theo đúng số Điều & `Phụ lục VII` verbatim của `NĐ 207/2026/NĐ-CP` (`Điều 6–8`, `Điều 14–16`, `Điều 22–28`, `Chương III Mục 2 Điều 34–39`, `Chương IV Điều 45–48`) và `NĐ 217/2026/NĐ-CP` (`Điều 11–15` cho Khảo sát xây dựng), xóa lỗi sai nghiêm trọng `NĐ 105/2025` thay thế `NĐ 06/2021`.
   - Cập nhật `ccba-legal-document-tracker` (`SKILL.md`, `legal_registry.yaml`, `notebooklm_prompts.md`) theo `Điều 52 Khoản 2 NĐ 207/2026` (chuyển `ND-QLCL-2026`, `ND-35-2023`, `ND-14-2026`, `VBHN-19-2026` sang `status: superseded` từ `01/07/2026`; bảo toàn `100%` lịch sử `superseded` của `ND-06-2021`, `ND-15-2021`, `ND-175-2024`, `LXD-2014`) và `ccba-xu-ly-van-phong` (`templates/docx-ky-thuat-bao-cao-hoan-thanh-tvgs.md`).
2. **Sóng B — Đồng bộ `ADR-0061` / `ADR-0067` + Tách Progressive Disclosure L3 (`6` skills điều phối/SDLC lõi):**
   - Đồng bộ đầy đủ `ADR-0061` (`ccba-platform find-seam --in <t> --out <t> --json`, dán `index_sha256`, quy tắc `# ccba:quarantine` + issue) và `ADR-0067` (`ccba-harness door-triage --require-post-impl-review`, `ONE_WAY_DOOR`, `TradeoffCard`, Post-Impl `ccba-peer` `code_review`/`arch_audit` `blocking == 0`, nguyên tắc `Plan != Post-Impl`) vào `ccba-platform`, `ccba-to-spec`, `ccba-new-feature`, `ccba-teamwork`, `ccba-create-pr`, `ccba-release-feature`.
   - Tách L3 (`references/*.md`) kéo cả `6` `SKILL.md` xuống `<= 3,500–3,600` LF tokens mà **không chạm** `scripts/skill_token_budget_baseline.json` hay `catalog.yaml` ở từng PR lẻ (`--wave-mode mid-wave`, tránh kích nổ `streak >= 3 / 72h -> ONE_WAY_DOOR` trên module `"scripts"`), sau đó prune dứt điểm `4` khóa Sóng B + khóa hợp đồng tham số hóa tại `WF-R1`.
   - Bảo toàn `100%` ranh giới liên kết `ADR-0066` (cấm relative link `universal -> hub` hoặc `_core -> non-_core`).
3. **Sóng C — Dọn Sạch `11` Dòng `.agents/workflows/` Di Sản & Khóa CI 3 Lớp:**
   - Gỡ bỏ `100%` (`11/11` dòng `[đo thực tế]`) tham chiếu `.agents/workflows/` trên `5` skills (`ccba-adr-lifecycle`, `ccba-build-skill`, `ccba-contribute-to-hub`, `ccba-sync-upstream`, `ccba-xia`) với delta `<= 0` LF tokens.
   - Khóa CI 3 lớp không allowlist tại [test_taxonomy_integrity.py](../../../tests/governance/test_taxonomy_integrity.py): (1) cấm chuỗi `.agents/workflows` (cả `/` và `\`) trong toàn bộ `.agents/skills/**/*.md` (trừ `.skill_versions/`), (2) khóa `not WORKFLOWS_DIR.exists()` trên Hub, và (3) khóa `catalog.yaml["workflows"] == []`.
4. **Nghiệm Thu Toàn Sàn (`WF-R1` / `ADR-0058`):**
   - Prune `4` khóa Sóng B khỏi [skill_token_budget_baseline.json](../../../scripts/skill_token_budget_baseline.json) (`--ratchet-update`), bổ sung `1` hàm parametrized contract test (~`25 LOC`) cho `6` skills Sóng B, chạy `3` SSOT writers (`compile_catalog.py`, `compile_skills_docs.py --write`, `sync_hub_adr_matrix.py`), và vượt `python -m ccba_harness verify-patch --preset ci` (`exit 0`).

---

## 📝 2. Ghi Chú (Notes)

- **Nguyên tắc `Plan, don't do` & Cổng Handoff `ADR-0067`:** Đã hoàn tất Pre-Impl Peer Plan Audit (`7dd2ac83-4606-443f-bbaa-2483f7e38885`, `APPROVE_WITH_CONDITIONS`, `Risk: 2`, `0` blocking, `3/3` advisory đã tiếp thu theo `§20.3`). Dừng chờ Kỹ sư xác nhận `proceed` trước khi nhận ticket Frontier đầu tiên.
- **Cô Lập Streak & Kỷ Luật SSOT Writers Giữa 9 Frontier PRs (`Q2` + `COND-SSOT-WRITER-BEHAVIOR` Locked):**
  - Mọi PR trong `WF-A1`, `WF-A2`, `WF-B1..WF-B6`, `WF-C1` giữ nguyên YAML frontmatter (không chạm `catalog.yaml`) và không sửa `scripts/skill_token_budget_baseline.json` cho đến `WF-R1` (`streak = 1` trên từng skill module).
  - Vì `verify-patch --preset skill` kiểm tra cứng `test_skills_docs_integrity.py:142` và `sync_hub_adr_matrix.py --check` (`verifier.py:31, 473`) vốn đọc **thân bài `SKILL.md`**, mọi PR có thay đổi thân `SKILL.md` (`WF-A2`, `WF-B1..WF-B6`, `WF-C1`) sẽ chạy kèm `compile_skills_docs.py --write` và `sync_hub_adr_matrix.py` (nếu `docs/adr/TRACEABILITY_MATRIX.md` có diff khớp `docs/adr/*` tại `door_policy.py:112`, đính kèm `### Tradeoff Card (ADR-0067)` `<= 30L` trong PR body và chạy ở `--wave-mode mid-wave` để gom Post-Impl peer review một lần tại `WF-R1` `--wave-mode pre-live`).
- **Kỹ năng & Tài liệu Hiến pháp Tham Chiếu:**
  - [session_learnings.md](../../knowledge/session_learnings.md), [research-ccba-ask-fitness-and-adaptability.md](../../knowledge/research_and_studies/research-ccba-ask-fitness-and-adaptability.md), [2026-12-25_hub_skills_anti_drift_3wave_grilling_resolution.md](../../knowledge/decisions/2026-12-25_hub_skills_anti_drift_3wave_grilling_resolution.md)
  - [ADR-0057](../../../docs/adr/0057-two-stage-granularity-decision-framework-and-gpi.md), [ADR-0058](../../../docs/adr/0058-live-collaboration-artifacts-workspace-mirroring-and-charter-alignment.md), [ADR-0059](../../../docs/adr/0059-legal-verbatim-grounding-and-mandatory-acquisition-invariant.md), [ADR-0061](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md), [ADR-0066](../../../docs/adr/0066-skills-taxonomy-and-multi-environment-distribution-matrix.md), [ADR-0067](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)

---

## ✅ 3. Quyết Định Đã Chốt (Decisions So Far)

- `[DECISION-001]` **Kiểm Đo Thực Địa Toàn Bộ 3 Sóng Trên Repo `HEAD` `7e352976` `[đo thực tế]`:**
  - `0/20` `verify-ccba-*` Profile-B verifiers có `covered_paths` chồng lấn với `14` skills mục tiêu (`0` nhu cầu re-anchor `covered_sha256`).
  - **Sóng B Token Headroom:** `ccba-platform` (`4,382 / 4,393` = `11` tok), `ccba-to-spec` (`1,532 / 4,000`), `ccba-new-feature` (`5,840 / 5,846` = `6` tok), `ccba-teamwork` (`5,682 / 5,693` = `11` tok), `ccba-create-pr` (`4,381 / 4,394` = `13` tok), `ccba-release-feature` (`3,957 / 4,000` = `43` tok) $\to$ bắt buộc tách L3 đồng thời với bổ sung `ADR-0061`/`ADR-0067`.
  - **Sóng C `11` dòng `.md`:** `ccba-adr-lifecycle` (`2`), `ccba-build-skill` (`6`), `ccba-contribute-to-hub` (`1`), `ccba-sync-upstream` (`1`), `ccba-xia` (`1`); `.agents/workflows/` đã xóa trên đĩa (`exists = False`) và `catalog.yaml["workflows"] == []`.
- `[DECISION-002]` **Đối Soát Verbatim Văn Bản Gốc `NĐ 207/2026/NĐ-CP` & `NĐ 217/2026/NĐ-CP` (`[đo thực tế]`):**
  - Xác thực trực tiếp trên `../ccba-legal-knowledge/legal_docs/01_vbpl/nghi_dinh_207_2026_nd_cp/nghi_dinh_207_2026_nd_cp.md` (`1,984L`) và `nghi_dinh_217_2026_nd_cp.md`: Danh mục HSHT thuộc **`Phụ lục VII` & `Điều 28` NĐ 207/2026** (không phải `Phụ lục VIb` / `Điều 27`); Khảo sát XD thuộc **`Điều 11–15` NĐ 217/2026**; Thí nghiệm/Quan trắc/Kiểm định thuộc **`Điều 6–8` NĐ 207/2026**; Vật liệu/Trách nhiệm NT & CĐT thuộc **`Điều 14–16`**; Nghiệm thu thuộc **`Điều 22–24`**; Kiểm tra nghiệm thu thuộc **`Điều 25–27`**; Bảo trì thuộc **`Chương III Mục 2 (Điều 34–39)`**; Sự cố thuộc **`Chương IV (Điều 45–48)`**; `Điều 52 Khoản 2` chấm dứt hiệu lực `NĐ 06/2021` cùng các phần sửa đổi tại `NĐ 35/2023`, `NĐ 175/2024`, `NĐ 14/2026` từ `01/07/2026`.
- `[DECISION-003]` **Khóa Thiết Kế Sau Phỏng Vấn `/ccba-grilling` (`Q1`–`Q4`, [Biên bản Grilling](../../knowledge/decisions/2026-12-25_hub_skills_anti_drift_3wave_grilling_resolution.md)):**
  - `Q1` (`[FOG-001]`, `[FOG-002]` Resolved): Mở rộng `WF-A1` hiệu đính đồng bộ cả `checklist_master.yaml`, `checklist_by_project.md`, `training_handout.md` khớp số Điều & `Phụ lục VII` verbatim (`~100–130 LOC <= 200 LOC`); tại `WF-A2` chuyển `ND-QLCL-2026`, `ND-35-2023`, `ND-14-2026`, `VBHN-19-2026` sang `status: superseded` theo `Điều 52 Khoản 2 NĐ 207/2026`.
  - `Q2` (`[FOG-003]` Resolved): Giữ `6` PR Sóng B độc lập 1-skill-1-PR (`--wave-mode mid-wave`, không chạm `skill_token_budget_baseline.json` và `catalog.yaml` ở PR lẻ để giữ `streak = 1`); gom `--ratchet-update` + bump version + `3` SSOT writers về `WF-R1` (`--wave-mode pre-live`); đồng bộ tệp rời `~/.gemini/config/skills/ccba-platform/SKILL.md` ngay khi đóng `WF-B1`.
  - `Q3` (`[FOG-004]` Resolved): Không đẻ thêm 5 file test rời; thêm `1` hàm `@pytest.mark.parametrize` (~`25 LOC`) vào `test_taxonomy_integrity.py` tại `WF-R1` khóa cả `6` skills Sóng B (`audit_skill_directory == []`, đủ neo `find-seam` + `door-triage` + `Plan != Post-Impl`, và `SKILL.md <= 3,600` LF tokens).
  - `Q4` (`[FOG-005]` Resolved): Tại `WF-C1`, khóa CI 3 lớp không allowlist trong `test_taxonomy_integrity.py` (`.agents/skills/**/*.md` sạch `.agents/workflows` `/` & `\`, `not WORKFLOWS_DIR.exists()`, `catalog["workflows"] == []`); giữ nguyên Spoke backward-compat guards trong `scripts/`, `eval_general_domain.json`, và chuyển hint CLI `skill_generator.py:517` + `upstream_evaluator.py:737` sang `Out of Scope`.
- `[DECISION-004]` **Đối Soát `§20.3` Kết Quả Pre-Impl Peer Plan Audit (`7dd2ac83-4606-443f-bbaa-2483f7e38885`, `APPROVE_WITH_CONDITIONS`, `Risk: 2`, `0` blocking, `3` advisory):**
  - `COND-SSOT-WRITER-BEHAVIOR` $\to$ **`[ADOPT_ADAPTED]`** (`verifier.py:31, 473`, `sync_hub_adr_matrix.py:194-256`, `compile_skills_docs.py:117, 211`, `door_policy.py:112, 290, 496`): PR sửa thân `SKILL.md` chạy `compile_skills_docs.py --write` + `sync_hub_adr_matrix.py` tại chỗ (kèm `TradeoffCard` `<= 30L` dưới `--wave-mode mid-wave` nếu `docs/adr/TRACEABILITY_MATRIX.md` đổi), vẫn giữ bất biến không chạm `catalog.yaml` & `skill_token_budget_baseline.json` tới `WF-R1`.
  - `COND-PARAMETRIZED-TEST-SCOPE` $\to$ **`[ADOPT_AS_IS]`** (`test_taxonomy_integrity.py:440-480`): hàm `@pytest.mark.parametrize` ở `WF-R1` gộp đọc cả `SKILL.md` lẫn `sorted((skill_dir / "references").glob("*.md"))` để kiểm đủ `4` neo (`find-seam`, `index_sha256`, `door-triage`, `Plan != Post-Impl`), đồng thời kiểm riêng `SKILL.md <= 3,600` LF tokens.
  - `COND-LEGAL-REGISTRY-SCHEMA` $\to$ **`[ADOPT_AS_IS]`** (`legal_registry.yaml:139, 192, 215`, `registry.py:146-210`): xác nhận `replaced_by` + `status: superseded` là schema chuẩn hiện hành và thêm `python scripts/legal/legal_rag_indexer.py` vào bước kiểm chứng `WF-A2`.

---

## ⚡ 4. Biên Giới & Sơ Đồ Phụ Thuộc Ticket (The Frontier & Ticket DAG)

```mermaid
flowchart LR
  subgraph WAVE_A["Song A - RULE-3.1 & Verbatim ADR-0059"]
    WFA1["WF-A1: ccba-completion-checklist"]
    WFA2["WF-A2: legal-doc-tracker + xu-ly-van-phong"]
  end

  subgraph WAVE_B["Song B - ADR-0061/0067 + Tach L3 (mid-wave)"]
    WFB1["WF-B1: ccba-platform"]
    WFB2["WF-B2: ccba-to-spec"]
    WFB3["WF-B3: ccba-new-feature"]
    WFB4["WF-B4: ccba-teamwork"]
    WFB5["WF-B5: ccba-create-pr"]
    WFB6["WF-B6: ccba-release-feature"]
  end

  subgraph WAVE_C["Song C - Don .agents/workflows + Khoa CI 3 Lop"]
    WFC1["WF-C1: 11 dong 5 skills + test_taxonomy_integrity"]
  end

  subgraph ROLLUP["Nghiem thu Pre-Live (WF-R1)"]
    WFR1["WF-R1: Ratchet Prune + Parametrized Test + 3w SSOT"]
  end

  WFA1 --> WFR1
  WFA2 --> WFR1
  WFB1 --> WFR1
  WFB2 --> WFR1
  WFB3 --> WFR1
  WFB4 --> WFR1
  WFB5 --> WFR1
  WFB6 --> WFR1
  WFC1 --> WFR1
```

### 4.1. Biên Giới Hiện Tại (Active Frontier — 9 Tickets Unblocked, Độc Lập 100% Tệp Nguồn, `<= 200 LOC/PR`)

| Ticket (Tên Đầy Đủ & Liên Kết) | Sóng | Loại | Ngân Sách Diff | Tệp Độc Quyền (Exclusive Scope) | Trạng Thái | Assignee |
| :--- | :---: | :--- | :---: | :--- | :---: | :---: |
| [WF-A1: Vá RULE-3.1 & Verbatim ADR-0059 tại ccba-completion-checklist](#wf-a1-vá-rule-31--verbatim-adr-0059-tại-ccba-completion-checklist) | A | `Task [AFK]` | `~100–130 LOC` | `.agents/skills/ccba-completion-checklist/resources/{checklist_master.yaml,checklist_by_project.md,training_handout.md}` | `MERGED (#1175)` | `Antigravity` |
| [WF-A2: Vá RULE-3.1 tại ccba-legal-document-tracker & ccba-xu-ly-van-phong](#wf-a2-vá-rule-31-tại-ccba-legal-document-tracker--ccba-xu-ly-van-phong) | A | `Task [AFK]` | `~45–65 LOC` | `.agents/skills/ccba-legal-document-tracker/{SKILL.md,resources/legal_registry.yaml,resources/notebooklm_prompts.md}`, `.agents/skills/ccba-xu-ly-van-phong/templates/docx-ky-thuat-bao-cao-hoan-thanh-tvgs.md` | `MERGED (#1176)` | `Antigravity` |
| [WF-B1: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-platform](#wf-b1-đồng-bộ-adr-00610067--tách-l3-cho-ccba-platform) | B | `Task [AFK]` | `4,382 → 1,668 tok` | `.agents/skills/ccba-platform/{SKILL.md,references/context_dispatch_matrix.md}` | `MERGED (#1184)` | `Antigravity` |
| [WF-B2: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-to-spec](#wf-b2-đồng-bộ-adr-00610067--tách-l3-cho-ccba-to-spec) | B | `Task [AFK]` | `1,532 → 982 tok` | `.agents/skills/ccba-to-spec/{SKILL.md,references/spec_template.md}` | `MERGED (#1184)` | `Antigravity` |
| [WF-B3: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-new-feature](#wf-b3-đồng-bộ-adr-00610067--tách-l3-cho-ccba-new-feature) | B | `Task [AFK]` | `5,840 → 2,055 tok` | `.agents/skills/ccba-new-feature/{SKILL.md,references/backlog_and_planning_guardrails.md}` | `MERGED (#1184)` | `Antigravity` |
| [WF-B4: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-teamwork](#wf-b4-đồng-bộ-adr-00610067--tách-l3-cho-ccba-teamwork) | B | `Task [AFK]` | `5,682 → 2,068 tok` | `.agents/skills/ccba-teamwork/{SKILL.md,references/worker_execution_protocol.md}` | `MERGED (#1184)` | `Antigravity` |
| [WF-B5: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-create-pr](#wf-b5-đồng-bộ-adr-00610067--tách-l3-cho-ccba-create-pr) | B | `Task [AFK]` | `4,381 → 2,096 tok` | `.agents/skills/ccba-create-pr/{SKILL.md,references/pr_body_and_dual_gate_guide.md}`, `verify-ccba-create-pr` | `MERGED (#1184)` | `Antigravity` |
| [WF-B6: Đồng bộ ADR-0061/0067 & Tách sâu L3 cho ccba-release-feature](#wf-b6-đồng-bộ-adr-00610067--tách-sâu-l3-cho-ccba-release-feature) | B | `Task [AFK]` | `3,957 → 1,965 tok` | `.agents/skills/ccba-release-feature/{SKILL.md,references/release_scripts_and_recovery.md}`, `test_ccba_release_feature_contracts.py` | `MERGED (#1184)` | `Antigravity` |
| [WF-C1: Dọn 11 dòng .agents/workflows/ ở 5 skills & Khóa CI 3 lớp tại test_taxonomy_integrity.py](#wf-c1-dọn-11-dòng-agentsworkflows-ở-5-skills--khóa-ci-3-lớp-tại-test_taxonomy_integritypy) | C | `Task [AFK]` | `~55–65 LOC` | `7` tệp `.md` tại `5` skills, `verify-ccba-xia`, `tests/governance/test_taxonomy_integrity.py` | `MERGED (#1174)` | `Antigravity` |

### 4.2. Đường Ống Hạ Nguồn (Downstream Tickets — Blocked Chờ Frontier)

| Ticket (Tên Đầy Đủ & Liên Kết) | Chặn Bởi | Loại | Ngân Sách Diff | Mục Tiêu | Trạng Thái |
| :--- | :--- | :--- | :---: | :--- | :---: |
| [WF-R1: Khóa Token Ratchet, Parametrized Wave-B Contract Test & Đồng bộ 3 SSOT Writers](#wf-r1-khóa-token-ratchet-parametrized-wave-b-contract-test--đồng-bộ-3-ssot-writers) | `WF-A1`, `WF-A2`, `WF-B1..WF-B6`, `WF-C1` | `Task [AFK]` | `15 → 10 baseline` | Prune `5` khóa khỏi `skill_token_budget_baseline.json` (`8` hạ trần), thêm `1` parametrized test (~`36 LOC`) vào `test_taxonomy_integrity.py`, chạy `3` SSOT writers, `verify-patch --preset ci` `8/8` PASS, Post-Impl `0a3426ee` `0` blk. | `MERGED (#1184)` |

---

## 📋 5. Đặc Tả Chi Tiết Frontier Tickets & Điểm Kiểm Chứng CI

### WF-A1: Vá RULE-3.1 & Verbatim ADR-0059 tại ccba-completion-checklist
- **Sóng / Phân loại:** Sóng A | `Task [AFK]` | Ngân sách: `~100–130 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`).
- **Phạm vi sửa đổi chính xác (`Q1` Locked):**
  1. [checklist_master.yaml](../../../.agents/skills/ccba-completion-checklist/resources/checklist_master.yaml) & [checklist_by_project.md](../../../.agents/skills/ccba-completion-checklist/resources/checklist_by_project.md): hiệu đính đồng bộ theo đúng văn bản gốc `nghi_dinh_207_2026_nd_cp.md` và `nghi_dinh_217_2026_nd_cp.md`:
     - Đổi căn cứ phụ lục hiện hành sang **`Nghị định 207/2026/NĐ-CP (Điều 28, Phụ lục VII)`** (chỉ giữ `Phụ lục VIb NĐ 06/2021` ở `4` dòng ghi chú lịch sử chuyển tiếp `L3, L13, L431, L436`).
     - Nhóm II (Khảo sát XD `II.1..II.4`): đổi từ `NĐ 207/2026, Điều 5..9` / `NĐ 06` sang **`NĐ 217/2026, Điều 11` (`II.1`), `Điều 12` (`II.2`), `Điều 14` (`II.3`), `Điều 15` (`II.4`)**; `II.5` sang `Luật XD 135/2025; NĐ 217/2026`.
     - Nhóm III (QLCL Thi công): `III.1` (BVHC) $\to$ `NĐ 207/2026, Điều 28, Phụ lục VII`; `III.2` (NT công việc) $\to$ `NĐ 207/2026, Điều 22`; `III.3` (NT giai đoạn/bộ phận) $\to$ `NĐ 207/2026, Điều 23`; `III.4` (TN vật liệu) $\to$ `NĐ 207/2026, Điều 6, Điều 14`; `III.5` (Quan trắc) $\to$ `NĐ 207/2026, Điều 7`; `III.6` & `III.7` & `III.8` (TN đối chứng, kiểm định, chịu lực) $\to$ `NĐ 207/2026, Điều 8`; `III.10` (Nhật ký TC) $\to$ `NĐ 207/2026, Điều 15, Phụ lục II`; `III.13` (KH kiểm soát CL) $\to$ `NĐ 207/2026, Điều 15`.
     - Nhóm IV (Nghiệm thu & Bảo trì): `IV.1` (BB NT hoàn thành) $\to$ `NĐ 207/2026, Điều 24`; `IV.2` (TB kiểm tra CQ QLNN) $\to$ `NĐ 207/2026, Điều 25-27`; `IV.4` (Quy trình bảo trì) $\to$ `NĐ 207/2026, Chương III Mục 2 (Điều 34-39)`; `IV.5` (Hồ sơ sự cố) $\to$ `NĐ 207/2026, Chương IV (Điều 45-48)`.
  2. [training_handout.md](../../../.agents/skills/ccba-completion-checklist/resources/training_handout.md): sửa `L13`, `L17`, xóa lỗi sai `NĐ 105/2025/NĐ-CP` tại `L26` ($\to$ `NĐ 207/2026/NĐ-CP, Phụ lục VII`), cập nhật Mục `4.2` (`L109-113`) từ *"Dự thảo tháng 3/2026"* sang `NĐ 207/2026/NĐ-CP` (hiệu lực `01/07/2026`, chuyển tiếp theo `Điều 53`).
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/validate_skills.py --file .agents/skills/ccba-completion-checklist/SKILL.md --enforce-gpi
  .venv/bin/pytest tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-A2: Vá RULE-3.1 tại ccba-legal-document-tracker & ccba-xu-ly-van-phong
- **Sóng / Phân loại:** Sóng A | `Task [AFK]` | Ngân sách: `~45–65 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`).
- **Phạm vi sửa đổi chính xác:**
  1. [ccba-legal-document-tracker/SKILL.md](../../../.agents/skills/ccba-legal-document-tracker/SKILL.md) (`L44`): đổi `NĐ 06/2021 vs dự thảo NĐ QLCL 2026` $\to$ `NĐ 06/2021 vs NĐ 207/2026` (giữ nguyên frontmatter).
  2. [legal_registry.yaml](../../../.agents/skills/ccba-legal-document-tracker/resources/legal_registry.yaml): bảo toàn `ND-06-2021`, `ND-15-2021`, `ND-175-2024`, `LXD-2014` (`status: superseded`); căn cứ `Điều 52 Khoản 2 NĐ 207/2026`, chuyển `ND-QLCL-2026` (`draft`), `ND-35-2023`, `ND-14-2026`, và `VBHN-19-2026` sang `status: superseded` (`superseded_date: '2026-07-01'`, `replaced_by: ND-207-2026`, kèm ghi chú chuyển tiếp `Điều 53 NĐ 207/2026`).
  3. [notebooklm_prompts.md](../../../.agents/skills/ccba-legal-document-tracker/resources/notebooklm_prompts.md) (`L13, L15, L20, L114`): chuyển ví dụ hiện hành sang `NĐ 207/2026 (Phụ lục VII)` & `Luật XD 135/2025`.
  4. [docx-ky-thuat-bao-cao-hoan-thanh-tvgs.md](../../../.agents/skills/ccba-xu-ly-van-phong/templates/docx-ky-thuat-bao-cao-hoan-thanh-tvgs.md) (`L35-36`): đổi sang `Luật Xây dựng số 135/2025/QH15` và `Nghị định số 207/2026/NĐ-CP` (kèm chú thích chuyển tiếp trước `01/07/2026`).
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/legal/legal_rag_indexer.py
  .venv/bin/python scripts/governance/compile_skills_docs.py --write
  .venv/bin/pytest tests/test_legal_registry_rag.py tests/governance/test_skill_taxonomy_and_gates.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B1: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-platform
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~130–160 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, **không sửa** `skill_token_budget_baseline.json` / `catalog.yaml`).
- **Phạm vi sửa đổi chính xác (`Q2` Locked):**
  1. Tạo `.agents/skills/ccba-platform/references/context_dispatch_matrix.md`: di chuyển chi tiết `5` Bối cảnh (`L46-73`) và Bảng Ma Trận `22` lệnh (`L86-113`) từ [ccba-platform/SKILL.md](../../../.agents/skills/ccba-platform/SKILL.md) (bảo toàn `$CCBA_HUB_PATH/.agents/skills/...`), bổ sung dòng `ccba-platform find-seam` (`ADR-0061`) và `ccba-harness door-triage` / `ccba-peer` (`ADR-0067`).
  2. Gọn hóa `SKILL.md` xuống `<= 3,500` LF tokens (giữ nguyên frontmatter và ít nhất 1 liên kết `$CCBA_HUB_PATH/...` hợp lệ cho `test_global_skills_integrity.py`): tóm tắt `5` Bối cảnh + bảng Level 3, bổ sung cổng `ADR-0061` (`ccba-platform find-seam --in <t> --out <t> --json`, `index_sha256`, `# ccba:quarantine`) và `ADR-0067` (`door-triage --require-post-impl-review`, `ONE_WAY_DOOR`, `Plan != Post-Impl`, Post-Impl `ccba-peer` `blocking == 0`).
  3. Đồng bộ bản rời cục bộ `~/.gemini/config/skills/ccba-platform/SKILL.md` ngay sau khi kiểm định để `test_global_skills_integrity.py` xanh 100%.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/governance/token_economy.py check-ratchet
  .venv/bin/pytest tests/governance/test_global_skills_integrity.py tests/governance/test_platform_cli_doc_parity.py tests/governance/test_seam_contracts_cli.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B2: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-to-spec
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~120–150 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, giữ nguyên frontmatter).
- **Phạm vi sửa đổi chính xác:**
  1. Tạo `.agents/skills/ccba-to-spec/references/spec_template.md`: di chuyển `<spec-template>` (`L36-108`) từ [ccba-to-spec/SKILL.md](../../../.agents/skills/ccba-to-spec/SKILL.md), đổi link tương đối `../ccba-mermaid-diagram/...` thành `../../ccba-mermaid-diagram/references/statechart_verification_guide.md` (`_core, universal`), thêm mục `ADR-0061 Seam Receipt (index_sha256)` và `ADR-0067 Door Classification (One-way / Two-way, Blast Radius, Post-Impl Peer Gate)`.
  2. Cập nhật `SKILL.md` (`<= 1,600` LF tokens): Bước 2 & `Atomic Micro-Task Slicing` bắt buộc `ccba-platform find-seam --in <t> --out <t> --json` + dán `index_sha256` + `# ccba:quarantine` time-box (`ADR-0061`), kèm cổng `door-triage` / `TradeoffCard` / `Plan != Post-Impl` cho `ONE_WAY_DOOR` (`ADR-0067`), và đăng ký `references/spec_template.md` vào bảng Level 3.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/validate_skills.py --file .agents/skills/ccba-to-spec/SKILL.md --enforce-gpi
  .venv/bin/pytest tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B3: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-new-feature
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~170–195 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, **không sửa** `skill_token_budget_baseline.json` / `catalog.yaml`).
- **Phạm vi sửa đổi chính xác:**
  1. Tạo `.agents/skills/ccba-new-feature/references/backlog_and_planning_guardrails.md`: di chuyển Bước `3.1–3.5` (Backlog Discovery, Type Weights, HITL menu, Peer Claim Lock & Yield Protocol) và `4` câu hỏi `Problem-Validity Audit` + `2-Phase Planning Guardrail` từ [ccba-new-feature/SKILL.md](../../../.agents/skills/ccba-new-feature/SKILL.md) (đổi relative link `../../../.github/bugbot-rules.md` thành `../../../../.github/bugbot-rules.md` nếu chuyển xuống `references/`).
  2. Cập nhật `SKILL.md` (kéo từ `5,840` xuống `<= 3,500` LF tokens, giữ nguyên frontmatter): bổ sung bảng Level 3, cập nhật Bước 6 `Reuse Assessment` dùng `ccba-platform find-seam --in <t> --out <t> --json` + `index_sha256` + `# ccba:quarantine` (`ADR-0061`), và bổ sung tại Bước 6 & 8 quy tắc `Plan != Post-Impl` + `ccba-harness door-triage --require-post-impl-review` + Post-Impl `ccba-peer` `code_review`/`arch_audit` (`blocking == 0`, `ADR-0067`).
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/governance/token_economy.py check-ratchet
  .venv/bin/pytest tests/governance/test_orchestrator_parity.py tests/governance/test_catalog_cli_queries.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B4: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-teamwork
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~150–185 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, **không sửa** `skill_token_budget_baseline.json` / `catalog.yaml`).
- **Phạm vi sửa đổi chính xác:**
  1. Tạo `.agents/skills/ccba-teamwork/references/worker_execution_protocol.md`: di chuyển chi tiết Giai đoạn 3 (`Canary Unit COND-03`, `Routing Note & Quoted User Constraint`, `DROPPED`/`HANDBACK`/Timeout, carve-out `ADR-0035`/`run_workflow`, chuẩn 5 khóa `PATCHED|DROPPED|HANDBACK`, `Stateful Auditor Re-Verify`; đổi link `../../../docs/rules/...` thành `../../../../docs/rules/...`) từ [ccba-teamwork/SKILL.md](../../../.agents/skills/ccba-teamwork/SKILL.md).
  2. Cập nhật `SKILL.md` (kéo từ `5,682` xuống `<= 3,500` LF tokens, giữ nguyên frontmatter và Single-Writer markers `Single-Writer` / `Read-Only` / `Duy nhất Orchestrator` cho `test_orchestrator_parity.py`): bổ sung `ccba-platform find-seam` + `index_sha256` vào `team_sheet.md` + `# ccba:quarantine` ở Giai đoạn 1–2 (`ADR-0061`), và `ccba-harness door-triage --require-post-impl-review` + `TradeoffCard` + `Plan != Post-Impl` ở Giai đoạn 4 (`ADR-0067`), kèm bảng Level 3.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/governance/token_economy.py check-ratchet
  .venv/bin/pytest tests/governance/test_orchestrator_parity.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B5: Đồng bộ ADR-0061/0067 & Tách L3 cho ccba-create-pr
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~150–185 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, **không sửa** `skill_token_budget_baseline.json` / `catalog.yaml`).
- **Phạm vi sửa đổi chính xác:**
  1. Tạo `.agents/skills/ccba-create-pr/references/pr_body_and_dual_gate_guide.md`: di chuyển khuôn mẫu `PR Body` 3 phần + fallback thủ công (`L128-169`) và chi tiết `Zero-Polling Policy` / `Self-Healing Loop` (`L181-202`, đổi link `../../../.github/...` thành `../../../../.github/...`) từ [ccba-create-pr/SKILL.md](../../../.agents/skills/ccba-create-pr/SKILL.md).
  2. Cập nhật `SKILL.md` (kéo từ `4,381` xuống `<= 3,500` LF tokens, giữ nguyên frontmatter và thứ tự `verify-patch` trước `git push` + `3` Spoke markers cho `tests/test_create_pr_workflow.py`): bổ sung rà `# ccba:quarantine` + Seam `find-seam` (`index_sha256`) tại Bước 1 (`ADR-0061`), nâng Bước 3 `door-triage` kèm `--require-post-impl-review` (`--wave-mode pre-live` / `ONE_WAY_DOOR`) + Post-Impl `ccba-peer` (`blocking == 0`, `Plan != Post-Impl`, `ADR-0067`), và thêm bảng Level 3.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/python scripts/governance/token_economy.py check-ratchet
  .venv/bin/pytest tests/test_create_pr_workflow.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-B6: Đồng bộ ADR-0061/0067 & Tách sâu L3 cho ccba-release-feature
- **Sóng / Phân loại:** Sóng B | `Task [AFK]` | Ngân sách: `~90–130 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, giữ nguyên frontmatter).
- **Phạm vi sửa đổi chính xác:**
  1. Mở rộng [release_scripts_and_recovery.md](../../../.agents/skills/ccba-release-feature/references/release_scripts_and_recovery.md): chuyển ghi chú dài về symlink `.venv`, mô tả chi tiết `Quota-Lock` & REST fallback, và đoạn Python one-liner dài của Spoke `process_safety` từ [ccba-release-feature/SKILL.md](../../../.agents/skills/ccba-release-feature/SKILL.md) sang L3 (bảo toàn `3` L3 markers `merge_method=squash`, `REQUIRED_STATUS_CHECKS`, `docs/walkthrough-pr-`).
  2. Cập nhật `SKILL.md` (kéo từ `3,957` xuống `<= 3,550` LF tokens, giữ đủ `16` L2 markers hiện hữu): bổ sung `find-seam` / kiểm tra `# ccba:quarantine` tồn đọng (`ADR-0061`) và `--require-post-impl-review` + `Plan != Post-Impl` (`ccba-peer` `code_review`/`arch_audit` `blocking == 0`, `ADR-0067`) tại Bước 1.
  3. Cập nhật [test_ccba_release_feature_contracts.py](../../../tests/governance/test_ccba_release_feature_contracts.py): khóa thêm `--require-post-impl-review` và `Plan != Post-Impl`.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/pytest tests/governance/test_ccba_release_feature_contracts.py tests/governance/test_orchestrator_parity.py tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-C1: Dọn 11 dòng .agents/workflows/ ở 5 skills & Khóa CI 3 lớp tại test_taxonomy_integrity.py
- **Sóng / Phân loại:** Sóng C | `Task [AFK]` | Ngân sách: `~55–65 LOC` (`PAVED_ROAD`, `streak = 1`, `--wave-mode mid-wave`, giữ nguyên frontmatter & delta `<= 0` LF tokens trên 3 baseline skills).
- **Phạm vi sửa đổi chính xác (`Q4` Locked):**
  1. Dọn sạch `11` dòng trên `7` tệp `.md` của `5` skills:
     - `ccba-adr-lifecycle`: [architecture_sync_guide.md](../../../.agents/skills/ccba-adr-lifecycle/references/architecture_sync_guide.md) (`L67, L97`)
     - `ccba-build-skill`: [SKILL.md](../../../.agents/skills/ccba-build-skill/SKILL.md) (`L99`), [skill_authoring_guide.md](../../../.agents/skills/ccba-build-skill/references/skill_authoring_guide.md) (`L93, L109, L114`), [skill_review_checklist.md](../../../.agents/skills/ccba-build-skill/references/skill_review_checklist.md) (`L24, L45` — viết lại câu cấm wrapper thành *"không tạo tệp workflow wrapper di sản ngoài `.agents/skills/`"*)
     - `ccba-contribute-to-hub`: [SKILL.md](../../../.agents/skills/ccba-contribute-to-hub/SKILL.md) (`L56`)
     - `ccba-sync-upstream`: [SKILL.md](../../../.agents/skills/ccba-sync-upstream/SKILL.md) (`L99`)
     - `ccba-xia`: [SKILL.md](../../../.agents/skills/ccba-xia/SKILL.md) (`L165`)
  2. Bổ sung khóa CI 3 lớp không allowlist vào [test_taxonomy_integrity.py](../../../tests/governance/test_taxonomy_integrity.py):
     - Quét `100%` `.agents/skills/**/*.md` (bỏ qua `.skill_versions/`), fail ngay nếu khớp `.agents/workflows` hoặc `.agents\workflows`;
     - Khẳng định `not WORKFLOWS_DIR.exists() or not any(WORKFLOWS_DIR.iterdir())`;
     - Khẳng định `catalog.yaml["workflows"] == []`.
- **Điểm kiểm chứng CI (bắt buộc `exit 0`):**
  ```bash
  .venv/bin/pytest tests/governance/test_taxonomy_integrity.py tests/governance/test_telemetry_economy.py -q
  .venv/bin/python -m ccba_harness verify-patch --preset skill
  ```

### WF-R1: Khóa Token Ratchet, Parametrized Wave-B Contract Test & Đồng bộ 3 SSOT Writers
- **Phân loại:** Downstream Rollup (`--wave-mode pre-live`) | `Task [AFK]` | Chặn bởi `WF-A1`, `WF-A2`, `WF-B1..WF-B6`, `WF-C1` | Ngân sách: `~60–90 LOC`.
- **Phạm vi sửa đổi & Nghiệm thu toàn sàn (`Q2` & `Q3` Locked):**
  1. Bổ sung `1` hàm `@pytest.mark.parametrize` (~`25 LOC`) vào [test_taxonomy_integrity.py](../../../tests/governance/test_taxonomy_integrity.py) kiểm tra cả `6` skills Sóng B: `SkillValidator(HUB_ROOT).audit_skill_directory(skill_dir) == []`, nối chuỗi `(SKILL.md + sorted(references/*.md))` kiểm đủ `4` neo `find-seam` + `index_sha256` (`ADR-0061`) và `door-triage` + `Plan != Post-Impl` (`ADR-0067`), đồng thời khóa riêng `count_skill_tokens_lf(SKILL.md) <= 3600`.
  2. Bump `metadata.version` (nếu áp dụng), chạy `--ratchet-update` xóa vĩnh viễn `4` khóa (`ccba-platform`, `ccba-new-feature`, `ccba-teamwork`, `ccba-create-pr`) khỏi [skill_token_budget_baseline.json](../../../scripts/skill_token_budget_baseline.json), chạy `3` SSOT writers, và cập nhật bản đồ sang `COMPLETED`:
  ```bash
  .venv/bin/python scripts/governance/token_economy.py check-ratchet --ratchet-update
  .venv/bin/python scripts/governance/compile_catalog.py
  .venv/bin/python scripts/governance/compile_skills_docs.py --write
  .venv/bin/python scripts/governance/sync_hub_adr_matrix.py
  .venv/bin/python -m ccba_harness verify-patch --preset ci
  ```

---

## 🌫️ 6. Sương Mù Chiến Trận / Chưa Xác Định Rõ (Not Yet Specified)

*(Không còn sương mù mở — toàn bộ `5/5` mục `[FOG-001..FOG-005]` đã được giải quyết dứt điểm bằng đối chiếu văn bản gốc + mã thực + phỏng vấn `/ccba-grilling` `Q1`–`Q4`.)*

- `[FOG-001]` `[RESOLVED — Verbatim Gazette + Q1]` Đã đối chiếu trực tiếp `nghi_dinh_207_2026_nd_cp.md` & `nghi_dinh_217_2026_nd_cp.md`; mở rộng `WF-A1` sửa cả `checklist_master.yaml` theo đúng số Điều & `Phụ lục VII`.
- `[FOG-002]` `[RESOLVED — Điều 52 Khoản 2 NĐ 207/2026]` Phần sửa đổi `NĐ 06/2021` của `NĐ 35/2023`, `NĐ 175/2024`, `NĐ 14/2026` hết hiệu lực toàn bộ từ `01/07/2026` $\to$ chuyển sang `status: superseded` trong `WF-A2`.
- `[FOG-003]` `[RESOLVED — Fact Check + Q2]` `~/.gemini/config/skills/ccba-platform/SKILL.md` là tệp rời (`14,239B`), được đồng bộ cục bộ ngay khi đóng `WF-B1`; dồn `--ratchet-update` & `3w` về `WF-R1` để tránh `streak >= 3` trên `"scripts"`.
- `[FOG-004]` `[RESOLVED — Q3]` Khóa cả `6` skills Sóng B bằng `1` hàm `@pytest.mark.parametrize` (~`25 LOC`) trong `test_taxonomy_integrity.py` tại `WF-R1` (`<= 3,600` LF tokens + `ADR-0061`/`0067` markers + `audit_skill_directory`).
- `[FOG-005]` `[RESOLVED — Q4]` Khóa CI 3 lớp trên Hub trong `test_taxonomy_integrity.py` tại `WF-C1`; giữ nguyên Spoke backward-compat guards và tách thông báo Python CLI sang backlog riêng.

---

## 🚫 7. Ngoài Phạm Vi (Out of Scope)

- **Nâng cấp `/ccba-ask` `v1.5.0`:** Đã hoàn tất trước đó tại `PR #1168` (`fff8dd4d`) & `PR #1169` (`2ae1967f`).
- **Xóa bản ghi lịch sử chuyển tiếp hợp lệ:** Bảo toàn `ND-06-2021`, `ND-15-2021`, `ND-175-2024`, `LXD-2014` (`status: superseded`) trong `legal_registry.yaml` và `4` dòng ghi chú chuyển tiếp trước `01/07/2026` trong `checklist_master.yaml`.
- **Chỉnh sửa `.skill_versions/` và `eval_general_domain.json`:** Dữ liệu snapshot lịch sử và JSON trace lịch sử không thuộc chỉ dẫn `.md` vận hành của skill.
- **Sửa chuỗi `.agents/workflows/` trong mã Python tương thích ngược Spoke & CLI scaffolding:** Giữ nguyên `scripts/spoke/check_spoke_cleanliness.py`, `scripts/governance/check_spoke_leakage.py`, `tests/test_spoke_synchronizer.py`; tách việc đổi câu nhắc CLI tại `scripts/scaffolding/skill_generator.py:517` + `scripts/spoke/upstream_evaluator.py:737` (cùng `test_skill_scaffolding_and_gpi.py:103`) sang backlog Python riêng ngoài chiến dịch Hub skills này (`Q4`).

---

*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*
