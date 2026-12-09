# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Gia Cố Cổng Post-Impl trên Layer 1 Constitution, Vá Lineage `signoff_diff` trong `door_policy.py` & Hậu Kiểm Spoke `IDOP-CCBA-WAY`

> **Ngày chốt:** `2026-12-08`  
> **Baseline:** `ccba-agent-platform main @ 3c3115f6` | `IDOP-CCBA-WAY main @ abeb000`  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/governance/compile_catalog.py --in markdown --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` $\rightarrow$ mở rộng trực tiếp Public Seam [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) (`650` $\to$ `< 720 / 800` LOC, không tạo module hay dependency mới).  
> **Trạng thái:** `COMPLETED (PR #1042 @ a1c6e9b2 + IDOP Post-Impl code_review a77b6077 + 6/6 Spokes synced)`  
> **Báo cáo Peer Plan Audit (`gemini-4-carbon-high [FALLBACK] [SAME-FAMILY]`):**
> - **Pass 1 (`audit_plan`):** `2572463d-08a0-4fb6-ad73-90d9610e3525` · Verdict: **`REVISE_PLAN`**, Risk: **`3`**, Blocking: **`3`** (`COND-01`..`COND-03`), Advisory: **`2`** (`COND-04`, `COND-SAME-FAMILY-REVIEW`) · `8` calls, `turn_count: 1`, `539,505` tokens (`406,367` cached `79.7%`), `398.73s`, `\$0.4041` (`grok-4.7` skip cooldown; `claude-opus-5-5-high` lỗi `429 Gateway Scheduling Limited` [`QUOTA_EXHAUSTED`], chưa xuất hiện `MODEL_REFUSAL`).
> - **Pass 2 (`signoff_diff`, `--fork-session`):** `6839cf98-ce74-43fd-8ced-fa1c753e06c0` · Verdict: **`APPROVE_PLAN`**, Risk: **`1`**, Blocking: **`0`**, Advisory: **`1`** (`COND-SAME-FAMILY-REVIEW`) · `2` calls, `turn_count: 2`, `251,499` tokens (`207,166` cached `83.6%`), `80.49s`, `\$0.1338` (cả `grok-4.7` và `claude-opus-5-5-high` skip cooldown trong `0ms`).

---

## 1. Dữ Kiện Thực Tế & Phân Tích Nguyên Nhân Gốc

1. **Lỗ hổng bỏ trống Post-Impl tại phiên `4666190c-89d5-478d-b792-b92dd5002efb` (`IDOP-CCBA-WAY`):**
   - Pha Plan Audit (`19:34`–`19:46`) đạt hiệu suất cao (`-25%` loops, `-60%` tokens, `0` Auto-Synthesis, `86.3%` KV-cache), nhưng khi user phản hồi ngắn (`2`, `tiếp`) mà không qua `/ccba-implement` hay `/ccba-release-feature`, Planner rơi vào *"Plan Audit Halo Effect"* và bỏ sót `verify-patch`, `door-triage`, cùng Post-Impl `code_review` khỏi Execution Plan.
   - Hậu quả: cả `3` PR `ONE_WAY_DOOR` (`#277`, `#279`, `#278` — phạm vi `013494f..abeb000`, `23` tệp, `~112` logic LOC, `#278` chạm `AUTHZ_SECURITY`, `cumulative_streak: 15`) đều đã squash-merge vào `main` với trạng thái `POST_IMPL_REVIEW_MISSING`.
2. **Lỗi false-negative trong `verify_post_impl_review_evidence()` ([`door_policy.py:543,593`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L543-L593)):**
   - Khi kiểm thử trên `.md/peer_exchange/` thật của `IDOP-CCBA-WAY`, chuỗi Post-Impl hợp lệ 3 vòng của `WF-PORTAL-17B` (`grok_review_wf_portal_17b_code.md` $\to$ `grok_signoff_wf_portal_17b_code.md` $\to$ `grok_signoff_wf_portal_17b_code_r2.md` [`APPROVE`, `0` blocking]) bị từ chối sai do `:593` chặn mọi `resume_session_id != "new"` và `:543` không hỗ trợ truy ngược lineage từ `signoff_diff` về phiên gốc `code_review`/`arch_audit`.

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3`)

- **`Q1` (Thứ tự liên kho):** Thực thi & merge **PR Hub trước** (gia cố Layer 1 Constitution + vá lineage `door_policy.py`), sau đó xử lý **Spoke `IDOP-CCBA-WAY` trong 1 lượt** (hậu kiểm `code_review` + `door-triage` + `verify-patch` + `sync_spoke.py --apply` kéo đồng thời `PR #1040`, `PR #1041` và `AGENTS.md` mới).
- **`Q2` (Phạm vi KISS PR Hub):** Không sửa `.githooks/pre-push` hay thêm CI gate Spoke; gộp đồng bộ trong 1 PR Hub (2 commit theo `RULE-2.21` kèm Tradeoff Card `HUB_CONSTITUTION`):
  1. Bổ sung 1 invariant vào cả [`AGENTS.md`](../../../AGENTS.md) và [`.agents/AGENTS.md`](../../../.agents/AGENTS.md) + kiểm thử parity tại [`test_agent_execution_guardrails.py`](../../../tests/test_agent_execution_guardrails.py) + đồng bộ [`TRACEABILITY_MATRIX.md`](../../../docs/adr/TRACEABILITY_MATRIX.md).
  2. Vá lineage `signoff_diff` trong [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) + unit tests tại [`test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py) + đồng bộ provenance [`verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md).
- **`Q3` (Phạm vi & kịch bản Spoke `IDOP-CCBA-WAY`):** Chạy `1` lượt `peer_dispatch --profile code_review` (`resume_session_id: "new"`) phủ `013494f..abeb000`; nếu `blocking == 0` thì xác minh `door-triage` + `verify-patch --preset code` và mở `1` PR sync; nếu `blocking > 0` thì sửa `1` micro-PR hotfix RED→GREEN + Pass 2 `signoff_diff --fork-session` (kiểm chứng thực địa bản vá lineage mới) trước khi mở PR sync.

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (`[TRIAGE-GATE §20.3]`)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Đặc tả khóa cứng |
|---|---|---|---|---|
| `COND-01` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Khóa 4 bất biến bảo mật lineage tại `door_policy.py:102-111,517-650` (khớp `_peer_frontmatter.py:90`, `_peer_profiles.py:365`, `test_door_policy.py:350-391`): (1) nút có `resume_session_id` khác rỗng/`"new"` chỉ nhận `prof in {"signoff_diff", "code_review", "arch_audit"}` hoặc `(not prof and req_type in {"review", "verify"})`, nút gốc giữ `_POST_IMPL_PROFILES` hoặc `(not prof and req_type == "review")`; (2) mọi nút tổ tiên phải có `verdict in {"APPROVE", "APPROVE_WITH_CONDITIONS", "APPROVE_WITH_RESERVATIONS", "FINAL_ACCEPT", "REJECT"}` (chặn `*_PLAN`, `HANDOFF`, `GATE_FAIL`); (3) kiểm `node_ts <= now + 300.0` và `node_ts >= since_epoch` trên **toàn bộ chuỗi** (gốc $\to$ trung gian $\to$ lá) kèm `parent_ts <= child_ts + 300.0`; (4) lập chỉ mục `by_sid` chỉ từ `PeerVerdictTelemetry` có `session_id` hợp lệ (loại trừ `CombinedTelemetry` khỏi các nút forked và khỏi `by_sid`), đưa mọi `session_id` trùng ở `> 1` tệp verdict vào `ambiguous_sids` để từ chối fail-closed, max depth `5`, cycle-safe. |
| `COND-02` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Theo `architecture.py:124-149,187-193,226,240`, `door_policy.py:206,394-410,478-487` & `execution_coordination_guardrails.md:132-134`: bullet trong `AGENTS.md` & `.agents/AGENTS.md` bắt buộc ghi đủ `<changed_files...>`, `--logic-loc <N>`, `[--wave-mode pre-live --since-ref <base>]` đúng ngưỡng Hybrid Gate v2.7 (tránh xanh giả `[] -> PAVED_ROAD` và tránh ép sai Hub `PUBLIC`); Phase B truyền `$(git diff --name-only 013494f..abeb000)` + `--logic-loc 112`. |
| `COND-03` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | Theo `verifier.py:449`, `sync_hub_adr_matrix.py:209-213,236`, `TRACEABILITY_MATRIX.md:73`: đưa `docs/adr/TRACEABILITY_MATRIX.md` vào Commit 1 và chạy `.venv/bin/python scripts/sync_hub_adr_matrix.py` để cập nhật hàng `HUB-ADR 0067` (khi thêm `(ADR-0058 / ADR-0067)` vào `AGENTS.md` / `.agents/AGENTS.md`). |
| `COND-04` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | (1) `tests/test_agent_execution_guardrails.py:6-44` kiểm tra nguyên văn bullet mới trên cả `AGENTS.md` và `.agents/AGENTS.md` (theo `test_skill_scaffolding_and_gpi.py:882-901`); (2) Commit 2 Hub cập nhật `sync_commit` (`:20`), `covered_sha256` (`:28`) và mã SHA văn xuôi tại `verify-ccba-harness/SKILL.md:62`, chạy đột biến ngữ nghĩa (`:132-136`) + đính Tradeoff Card (`HUB_CONSTITUTION`); (3) Phase B truyền `--target` khoanh vùng vào `verify-patch --preset code` (`_verifier_code_preset.py:78-84`) và luôn ghi tường minh `resume_session_id` trong YAML frontmatter khi có `signoff_diff`. |
| `COND-SAME-FAMILY-REVIEW` | Pass 1–2 | `blocking: false` | **`[ADOPT_AS_IS]`** | Ghi nhận chạy trên `gemini-4-carbon-high [FALLBACK]`. |

---

## 4. Kế Hoạch Triển Khai Chi Tiết (Sau Lệnh `proceed`)

### Phase A — Hub PR (`ccba-agent-platform`, 2 commits theo `RULE-2.21` trên isolated `git worktree`)
- **Commit 1 (Code, Constitution, Tests & ADR Matrix):**
  1. Bổ sung bullet `Post-Impl & Merge Verification Gate (ADR-0058 / ADR-0067)` đồng bộ vào [`AGENTS.md`](../../../AGENTS.md) và [`.agents/AGENTS.md`](../../../.agents/AGENTS.md) + chạy `.venv/bin/python scripts/sync_hub_adr_matrix.py` cập nhật [`docs/adr/TRACEABILITY_MATRIX.md`](../../../docs/adr/TRACEABILITY_MATRIX.md).
  2. Cập nhật [`tests/test_agent_execution_guardrails.py`](../../../tests/test_agent_execution_guardrails.py) xác minh parity bullet mới trên cả hai tệp `AGENTS.md`.
  3. Triển khai helper lineage (`<= 50` LOC/hàm, `< 720 / 800` LOC tổng tệp) trong [`packages/ccba-harness/src/ccba_harness/door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) thỏa toàn bộ 4 bất biến `COND-01`, và bổ sung unit tests (chuỗi `code_review -> signoff_diff -> signoff_diff`, anti-anchoring `audit_plan -> signoff_diff`, legacy plan `request_type: review`, duplicate `session_id`, `CombinedTelemetry` guard, cycle/missing parent, stale root vs `--since-ref`) trong [`packages/ccba-harness/tests/test_door_policy.py`](../../../packages/ccba-harness/tests/test_door_policy.py).
  4. Chạy kiểm định xác nhận Commit 1: `pytest` (`test_door_policy.py`, `test_agent_execution_guardrails.py`), `verify-patch --preset ci`, `verify-ccba-harness`.
- **Commit 2 (Provenance Sync & PR Release):**
  1. Cập nhật `sync_commit`, `covered_sha256` (`door_policy.py`), và mã SHA văn xuôi tại [`packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md`](../../../packages/ccba-harness/.agents/skills/verify-ccba-harness/SKILL.md) khớp Commit 1 + thực hiện kiểm thử đột biến ngữ nghĩa.
  2. Chạy lại `.venv/bin/python -m ccba_harness verify-patch --preset ci` & `run_verify_harness.py` đạt `exit 0`.
  3. Tạo PR kèm Tradeoff Card (`HUB_CONSTITUTION`), kiểm tra `door-triage --enforce-tradeoff-card`, chờ CI + CodeRabbit xanh, và squash-merge vào Hub `main`.

### Phase B — Spoke `IDOP-CCBA-WAY` (1 lượt hậu kiểm + đồng bộ sau khi Hub PR merge)
1. Gọi `peer_dispatch` (`profile: "code_review"`, `request_type: "review"`, `resume_session_id: "new"`, `root: "/home/vvc/ccba/IDOP-CCBA-WAY"`) qua prompt `.md/peer_exchange/prompt_grok_review_followup_m1_m2_wave.md` phủ diff `013494f..abeb000` (`PR #277`, `#279`, `#278`).
2. Nếu `blocking > 0`: triage §20.3, mở 1 micro-PR hotfix RED→GREEN trên `IDOP-CCBA-WAY`, chạy Pass 2 `signoff_diff --fork-session` (kiểm chứng thực địa ngay bản vá lineage `door_policy.py` mới merge).
3. Chạy `door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref 013494f --logic-loc 112 $(git diff --name-only 013494f..abeb000)` xác nhận `valid: true`, cùng `verify-patch --preset code --target ...` đạt `exit 0`.
4. Chạy `CCBA_SKIP_GIT_PULL=1 .venv/bin/python scripts/sync_spoke.py --spoke /home/vvc/ccba/IDOP-CCBA-WAY --apply` (trên nhánh feature / worktree của Spoke), mở **1 PR sync duy nhất** (`PR #1040` + `PR #1041` + `AGENTS.md` mới + Hub PR mới), đợi CI xanh và merge.

---

## 5. Bằng Chứng Hoàn Tất Thực Tế (`2026-12-08` – `2026-12-09`)

- **Hub (`ccba-agent-platform`) — [PR #1042](https://github.com/vvChu/ccba-agent-platform/pull/1042) (`a1c6e9b2`):**
  - Commit 1 (`766b8019`): bổ sung bất biến `Post-Impl & Merge Verification Gate (ADR-0058 / ADR-0067)` vào `AGENTS.md` & `.agents/AGENTS.md`, đồng bộ `docs/adr/TRACEABILITY_MATRIX.md`, thêm kiểm thử parity tại `tests/test_agent_execution_guardrails.py`, và triển khai lineage `signoff_diff` trong `door_policy.py` (`758` LOC, mọi hàm `<= 50` LOC) kèm `test_door_policy.py`.
  - Commit 2 (`64d13fc8`): đồng bộ provenance `verify-ccba-harness` (`v1.0.5`, `sync_commit: 766b8019...`, `covered_sha256[door_policy.py]: d6e6a219...`).
  - Kiểm định: Semantic Mutation Proof (`MUTATED EXIT CODE: 1` $\to$ hoàn nguyên $\to$ `8 passed in 0.28s`), `verify-patch --preset ci` `7/7` PASS, `test_door_policy.py` + `test_peer.py` `80 passed in 1.86s`, `door-triage --enforce-tradeoff-card` `tradeoff_card_valid: true`, GitHub Actions CI `8/8` PASS, và live smoke test trên `IDOP-CCBA-WAY` `WF-PORTAL-17B` trả về `valid: True` (`grok_signoff_wf_portal_17b_code_r2.md`).
- **Spoke `IDOP-CCBA-WAY` (`abeb000`):**
  - Retrospective `code_review` (`a77b6077-0358-43f9-9fcf-2e5af221f859`, `gemini-4-hydrogen-xhigh`): **`APPROVE`**, `risk_score: 2`, **`0` blocking** (`6` calls, `turn_count: 1`, `316,014` tokens, `152.17s`, `\$0.3162`).
  - `door-triage --repo-visibility private --wave-mode pre-live --require-post-impl-review --since-ref 013494f --logic-loc 112 $(git diff --name-only 013494f..HEAD)` $\to$ `valid: true` (`exit 0`); `ruff check` `tools/` pass; `.agents/` đồng bộ cục bộ (`4` cập nhật, `.agents/` nằm trong `.gitignore`).
- **Đồng bộ Cụm `6/6` Spokes:**
  - `IBST_UNIFIED_ERP` (`a69844e`), `ctymmt_ai_native_organization` (`0ad2a37`), `IDOP-CCBA-WAY` (`abeb000` + `.agents/`), `ccba-legal-knowledge` (`PR #88` $\to$ `a5d624e`), `dgx-spark-toolkit` (`PR #415` $\to$ `76ac0c2`), `vvc-second-brain-scripts` (`PR #169` $\to$ `5bbb8ae` trên `origin/main`; bản cục bộ `/home/vvc/VvC_Notes` giữ nguyên WIP dirty theo `RULE-4.21`).
