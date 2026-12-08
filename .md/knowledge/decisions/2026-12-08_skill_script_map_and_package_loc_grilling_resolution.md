# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Bảng Tra Script Quản Trị Hub & Quy Tắc Trần LOC Cấp Package

> **Ngày chốt:** `2026-12-08`  
> **Baseline:** `main @ d555b335`  
> **Biên lai ADR-0061:** `.venv/bin/ccba-platform find-seam --in skill,markdown --out markdown,validation --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` $\rightarrow$ cập nhật trực tiếp tài liệu skill và hợp đồng `AGENTS.md`, `0` thay đổi Python runtime.  
> **Phân loại Cửa (`ADR-0067`):** `ONE_WAY_DOOR` (`PUBLIC_API_SEAM`, `HUB_CONSTITUTION`, `touched_modules: 4`)  
> **Báo cáo Peer Plan Audit (`gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]`):**  
> - `audit_plan` Pass 1 (`6f52174f-ff1b-49c7-b998-bf0cc764e9c2`, `` `.md/peer_exchange/grok_review_skill_updates_plan.md` ``) · Verdict: **`APPROVE_WITH_CONDITIONS`** · Risk Score: **`2`** · Blocking: **`0`** · Advisory: **`5`** (`COND-01`..`COND-04`, `COND-SAME-FAMILY-REVIEW` — `100%` `[ADOPT_AS_IS]`) · `742,767` tokens, `371.1s`, `\$0.4718`  
> - Failover telemetry ghi nhận `grok-4.7` cooldown `429` và `claude-opus-5-5-high` gặp `MODEL_REFUSAL` fail-fast (`PR #1031`).  
> **Trạng thái:** `IMPLEMENTED & VERIFIED (IN_PR)`

---

## 1. Quyết Định Grilling (`Q1`–`Q3`) & Nguồn Chứng Minh

1. **`Q1` — Bảng tra nhanh `6` script quản trị Hub:** Bổ sung mục `### 5. Đường Dẫn Script Quản Trị Hub ($CCBA_HUB_PATH)` vào [`platform-loader/SKILL.md`](../../../.agents/skills/platform-loader/SKILL.md) (bọc đường dẫn trong backtick code span theo `COND-02`, đánh số lại mục cuối thành `## 6. Tiêu Chí Hoàn Thành` theo `COND-03`); giữ nguyên [`ccba-session-retrospective/SKILL.md`](../../../.agents/skills/ccba-session-retrospective/SKILL.md) vì chỉ còn `+44` tokens headroom trước trần `6,584` tại [`test_ccba_session_retrospective_contracts.py`](../../../tests/governance/test_ccba_session_retrospective_contracts.py).
2. **`Q2` — Tách 2 tầng quy tắc trần LOC cấp module/package (0 Spoke-leakage):**
   - **Tầng Package SSoT:** Ghi rõ quy chuẩn `< 650` LOC cho 6 peer split modules (kiểm chứng tại [`test_peer_failover.py`](../../../packages/ccba-harness/tests/test_peer_failover.py#L1795-L1814)) vào [`packages/ccba-harness/AGENTS.md`](../../../packages/ccba-harness/AGENTS.md).
   - **Tầng Universal Skill & L3 Checklist:** Nhắc đọc `packages/<pkg>/AGENTS.md` và kiểm tra trần LOC riêng cấp module/test tại [`ccba-implement/SKILL.md`](../../../.agents/skills/ccba-implement/SKILL.md) (Bước 1.3) và [`python.md`](../../../.agents/skills/ccba-code-review/references/checklists/python.md) (Pass 1 Mục 4); giữ nguyên nội dung [`ccba-code-review/SKILL.md`](../../../.agents/skills/ccba-code-review/SKILL.md) (chỉ bump version `1.8.2`, giữ nguyên `4,703 / 4,763` tokens).
3. **`Q3` — Phát hành 1 Atomic Hub PR & hoãn Spoke sync:** Phát hành theo quy trình `2`-Commit `RULE-2.21` (`merge_method=merge`) để giữ `sync_commit` cho [`verify-ccba-implement/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-implement/SKILL.md) và [`verify-ccba-code-review/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-code-review/SKILL.md), kèm Tradeoff Card `ADR-0067`; đồng bộ xuống Spokes ở lượt riêng sau khi PR này hợp nhất.
