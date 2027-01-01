# Biên Bản Phỏng Vấn Grilling — Nén `execution_coordination_guardrails.md` & Khắc Phục `Escaped-From-PR` False Zero

- **Ngày chốt:** `2026-12-30`
- **Nhánh triển khai:** `fix/guardrails-diet-and-escaped-pr-audit`
- **Phân loại cửa (`ADR-0067`):** `ONE_WAY_DOOR` (`HUB_CONSTITUTION` — chạm [docs/rules/execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md))
- **Biên lai `ADR-0061` (`find-seam`):** `index_sha256: 68cc9aa71541bd82458250361321e96a447daaa1c640335c368e404e65efba12` (`NO_MATCH`, mở rộng tại chỗ `scripts/governance/audit_peer_effectiveness.py` theo KISS)
- **Thẩm định kế hoạch Pre-Impl (`audit_plan`):** `local-coder [FALLBACK] [LOCAL]`, session `6a0f37ff-8e29-4a44-aafb-a29d9088b9fc`, `APPROVE_WITH_CONDITIONS` (`risk: 2`, `0` blocking, `3` advisory — tiếp thu `3/3` theo `§20.3`).

---

## 1. Bối Cảnh & Bước 0 (`in-your-own-words` & `sharpen`)

Sau 9 ngày vận hành hậu nâng cấp Grok SDLC (`2026-12-21 → 2026-12-30`, `71` PRs merged, `0` revert, `0` quarantine trên `677` tệp Python), kiểm toán thực nghiệm phát hiện 2 lỗ hổng cấu trúc cần xử lý:

1. **Áp lực trần `RULE-1.25` (`24,576 B`):** [docs/rules/execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md) đã đạt `23,875 / 24,576 B` (`97.1%`), trong đó riêng `§20.1–20.2` chiếm `6,896 B` vì lặp lại chi tiết runtime nội bộ của `ccba_harness.peer`.
2. **`Escaped Defects = 0` giả (`False Zero`):** [scripts/governance/audit_peer_effectiveness.py](../../../scripts/governance/audit_peer_effectiveness.py) chỉ quét `git log`, bỏ sót `PR #1199` (`b700f709`) dù PR body đã ghi rõ `- **Escaped-From-PR**: #1194` và `- **Prior-Reviewed-By**: grok` (bị rơi khi squash-merge qua REST `PUT /pulls/<id>/merge` không truyền `commit_message`).
3. **Loại trừ over-specification bằng bằng chứng log:** Tỷ lệ `copilot-gpt-4-1` (`11/47` lượt ở giai đoạn `27–30/12`) được xác minh là do `9/11` lượt thuộc `signoff_diff` (theo thiết kế `PR #1194`) cộng với việc 5/5 cloud models đang ở cooldown 4h (`402`/`403`) trong `~/.grok/.ccba_quota_cooldown.json` — không phải lỗi mã nguồn.

---

## 2. Quyết Định Qua 4 Câu Hỏi Frontier (`Q1`–`Q4`)

| Câu hỏi | Nội dung | Quyết định đã chốt |
| :---: | :--- | :--- |
| **Q1** | Phạm vi sóng xử lý | Chỉ gom **Hạng mục A** (nén `execution_coordination_guardrails.md`) + **Hạng mục B** (vá `False Zero` cho `Escaped-From-PR`); loại `copilot-gpt-4-1` fallback, `TOOL_FRICTION` và lỗi lẻ `Python 3.10` khỏi đợt này. |
| **Q2** | Kiến trúc vá `Escaped-From-PR` | **Phòng thủ 2 lớp (offline-safe):** (1) cập nhật [.agents/skills/ccba-release-feature/SKILL.md](../../../.agents/skills/ccba-release-feature/SKILL.md) (`v1.3.17`) và [references/release_scripts_and_recovery.md](../../../.agents/skills/ccba-release-feature/references/release_scripts_and_recovery.md) (§5.4) buộc truyền `commit_message` chứa `Escaped-From-PR` & `Prior-Reviewed-By` khi squash-merge PR `fix:`/`revert:`; (2) thêm cờ opt-in `--fetch-pr-bodies` (1 lệnh batch `gh pr list --state merged --limit 300 --json number,body`, mặc định tắt cho CI offline) vào `audit_peer_effectiveness.py`. |
| **Q3** | Ranh giới nén `execution_coordination_guardrails.md` | Giữ nguyên `§9–§19.2` và `§20.3–§20.4`; chỉ rút gọn chi tiết runtime nội bộ ở `§20.1–20.2` xuống `<= 20.5 KB` (`20,992 B`), bảo toàn 100% quy tắc hành vi Agent, con trỏ SSOT sang `peer.PROFILE_SPECS` / `PEER_HANDSHAKE.md` và mọi token đang có test khóa (`14400s`, `### 20.3.`, 3 nhãn triage, `--require-post-impl-review`, `in-progress`, `--force-with-lease`). |
| **Q4** | Đóng gói & cô lập môi trường | Triển khai **1 PR nguyên tử duy nhất** trên `git worktree` cô lập tách từ `origin/main` (`05ad5ec3`), không động chạm nhánh đang làm việc ở thư mục gốc. |

---

## 3. Triage `§20.3` Phán Quyết Pre-Impl `audit_plan` (`6a0f37ff-8e29-4a44-aafb-a29d9088b9fc`)

- `A-14400s-preserve` (`blocking: false`) → **`[ADOPT_AS_IS]`** ([tests/test_agent_execution_guardrails.py](../../../tests/test_agent_execution_guardrails.py) dòng 33): giữ nguyên văn token `14400s` trong `§20.2`.
- `B1-contract-test-version` (`blocking: false`) → **`[ADOPT_AS_IS]`** ([tests/governance/test_ccba_release_feature_contracts.py](../../../tests/governance/test_ccba_release_feature_contracts.py) dòng 24–55): xác minh test không khóa chuỗi version cũ và chạy kiểm thử ngay sau khi bump `1.3.16 → 1.3.17`.
- `B2-pr-num-re-placement` (`blocking: false`) → **`[ADOPT_AS_IS]`** ([scripts/governance/audit_peer_effectiveness.py](../../../scripts/governance/audit_peer_effectiveness.py) dòng 20–26): đặt `_PR_NUM_RE` cạnh nhóm regex đầu module.

---

## 4. Liên Kết Tham Chiếu Nội Bộ
- [docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md](../../../docs/adr/0061-platform-aware-kiss-v2-and-quarantine-governance.md)
- [docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md](../../../docs/adr/0067-one-way-door-manifest-and-backpressure-circuit-breaker.md)
- [scripts/tests/test_audit_peer_effectiveness.py](../../../scripts/tests/test_audit_peer_effectiveness.py)
