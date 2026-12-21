# Quyết Định `/ccba-grilling` (`Q1`–`Q3`) — Wave 2 Grok SDLC Hardening: Property-Based Testing (`hypothesis`) & Rule-to-Gate Diet

> **Ngày chốt:** 2026-12-21  
> **Trạng thái:** `[COMPLETED — PR #1115 @ 5bd8982b, PR #1116 @ d05df546]`  
> **Cổng bàn giao:** `ONE_WAY_DOOR` (`2` Atomic Micro-PRs tuần tự: chạm `DEPENDENCY_LICENSE` (`hypothesis>=6.100.0`) + `HUB_CONSTITUTION` (`.github/workflows/*.yml`, `conftest.py`) ở PR 3; thêm `tests/governance/test_rule_invariants.py` và giải nén `session_learnings.md` in-place ở PR 4)  
> **ADR-0061 Audit Receipt (`index_sha256`):** `4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af`
> - Query (`--in text --out json`): `NO_MATCH` — Wave 2 bổ sung Property-Based Testing dev-only + static invariant tests + giải nén bộ nhớ tại chỗ, không tạo runtime Seam trùng lặp.

---

## 1. Bối Cảnh & Tự Phản Biện Thực Đo (`[đo thực tế]`)

Hậu hoàn tất Wave 1 (`PR #1095 @ f6924a5b`, `PR #1113 @ 8330360a`, `Issue #1096`), đối chiếu 2 trụ cột còn lại của *Grok SDLC* trên `ccba-agent-platform`:

1. **Vì sao không xây LLM A/B Rule Ablation mới:**
   - Kiểm tra `packages/ccba-harness/src/ccba_harness/evals/` cho **`0` kết quả** nạp `.md/knowledge/session_learnings.md` hay `docs/rules/*.md` vào prompt.
2. **Áp lực bộ nhớ Prose có thật:**
   - [session_learnings.md](../session_learnings.md) hiện có **`47` luật `RULE-X.Y`**, chạm **`10,234 / 10,240 B`** (chỉ còn **`6 B`** headroom).
   - [execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md) đã đạt **`23,475 / 24,576 B`** mà chưa có test CI chặn trần `24 KB` (`RULE-1.25`).
3. **Thiếu Property-Based Testing (`hypothesis`) cho state machines:**
   - `hypothesis` chưa được cài trong `.venv`, `pyproject.toml`, hay CI; `.gitignore` cũng chưa loại trừ `.hypothesis/`.

---

## 2. Biên Bản Quyết Định (`Q1`–`Q3`) — Đã Chỉnh Theo Peer Pass 1 (`C1`–`C10`, `N1`–`N2`)

| Câu hỏi | Quyết định đã chốt | Lý do & Ràng buộc |
| :--- | :--- | :--- |
| **Q1 (Kiến trúc & PR)** | Tách Wave 2 thành **2 Atomic Micro-PRs tuần tự**: **PR 3** (`test/wave2-pbt-hypothesis-state-machines`) → **PR 4** (`refactor/wave2-rule-static-coverage-and-memory-diet`). Thay LLM A/B ablation bằng **Kiểm toán Phủ Tĩnh** | Cô lập `DEPENDENCY_LICENSE` + CI workflow khỏi đợt dọn Prose/memory; giữ KISS |
| **Q2 (PR 3 — `hypothesis` PBT)** | Thêm `hypothesis>=6.100.0` vào `[project.optional-dependencies] dev` của `packages/ccba-harness/pyproject.toml` + cài `packages/ccba-harness[dev]` ở **cả 2 install blocks của [ci.yml](../../../.github/workflows/ci.yml#L49-L60)** (`test` & `deterministic-parity` `#L103-L115`) lẫn [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml#L43-L58) + thêm `.hypothesis/` vào `.gitignore`. Đăng ký profile `ccba_ci` trong [conftest.py](../../../conftest.py) (`try/except ImportError`, `max_examples=50`, `derandomize=True`, `deadline=None`, `suppress_health_check=[HealthCheck.too_slow]`). Đặt `test_sync_spoke_properties.py` tại **`tests/governance/`** để `verify-patch --preset ci` tự thu thập | `0-flake`, `< 2s`/test (`pytest.mark.fast`), không sót job CI nào |
| **Q3 (PR 4 — Static Checks & Diet)** | Thêm `tests/governance/test_rule_invariants.py` cưỡng chế 3 bất biến khớp thực trạng repo: (`RULE-1.25`) `docs/rules/*.md <= 24,576 B`; (`RULE-2.1`) cấm `ignore_errors = true` cho `ccba_harness._*` và cấm **mọi override nội bộ mới** ngoài 2 entry đã có tại `pyproject.toml:168-173` (`ccba_ooxml.validation.*`, `ccba_ooxml.pptx.*`); (`RULE-1.23`/`RULE-5.11`) kiểm tra 3 nhãn `Core Invariant`, `Invalidation Condition`, `Git Hunk Reference` là substring của `.github/pull_request_template.md`. Giải nén [session_learnings.md](../session_learnings.md) **trực tiếp tại chỗ (in-place)** từ `10,234 B` xuống **`<= 8,200 B`** (tuyệt đối không dùng `--compact` ghi đè `COMPACTED_WORKING_MEMORY_TEMPLATE`), kiểm định với `find_dropped_rules == []` so với pre-image & `verify_invariants(REQUIRED_INVARIANTS)` | Xanh ngay ngày đầu tiên, giữ nguyên 100% mã `RULE-X.Y`, `REQUIRED_INVARIANTS` và `SOFT_TARGET_SIZE_KB = 10.0` |

---

## 3. Kế Hoạch Triển Khai Chi Tiết (Đã Hiệu Chỉnh Hợp Đồng PBT)

### PR 3: `test/wave2-pbt-hypothesis-state-machines`
1. **Cấu hình phụ thuộc & cách ly:**
   - [packages/ccba-harness/pyproject.toml](../../../packages/ccba-harness/pyproject.toml): thêm `[project.optional-dependencies] dev = ["hypothesis>=6.100.0"]`.
   - [ci.yml](../../../.github/workflows/ci.yml#L49-L60) (`test` job), [ci.yml](../../../.github/workflows/ci.yml#L103-L115) (`deterministic-parity` job) và [pr-verifier.yml](../../../.github/workflows/pr-verifier.yml#L43-L58): thêm `hypothesis` vào lệnh `uv pip install --system` và đổi sang `-e "packages/ccba-harness[dev]"`.
   - `.gitignore`: thêm `.hypothesis/`.
   - [conftest.py](../../../conftest.py): đăng ký profile `ccba_ci` trong khối `try: ... except ImportError: pass`.
2. **12 định lý PBT chính xác theo implementation thật (`pytest.mark.fast`, mỗi test `< 2s`):**
   - `packages/ccba-harness/tests/test_door_policy_properties.py` (**5 định lý** — chạy bởi `run_harness_evals --all`):
     1. *Monotonicity (`C1`):* Tăng `logic_loc` đơn lẻ trên cùng tập `changed_files` không bao giờ hạ cấp `ONE_WAY_DOOR`; thêm tệp **không** thuộc `TWO_WAY_DOOR` allowlist vào PR đã `ONE_WAY_DOOR` không bao giờ hạ cấp (ghi rõ ngoại lệ thiết kế: thêm tệp allowlisted vào list rỗng với `logic_loc > max_paved_loc` trả `TWO_WAY_DOOR` theo `door_policy.py:415-416`).
     2. *Salami-Slicing Streak (`C2`):* Chỉ xét các `code_modules` ngoài `{".md", "docs", "root", "tests"}` khi `!is_two_way_door_only`; đếm các bản ghi `PAVED_ROAD` trước đó trong `window_hours`, dừng khi gặp `ONE_WAY_DOOR` hoặc `taste_holder_approved=True`; `streak = 1 + max_prior` luôn nâng lên `ONE_WAY_DOOR` khi `>= escalation_k`.
     3. *Deterministic 10% Sampler (`N2`):* `is_sampled_for_audit` tất định theo `(repo, pr_number)`, trả `False` khi `pr_number <= 0`, và `classify_pr_door` luôn đặt `sampled_for_audit=False` cho `ONE_WAY_DOOR`.
     4. *Backpressure Anti-Deadlock Bypass:* `evaluate_backpressure_queue` không bao giờ `is_tripped=True` khi `is_existing_pr_update=True` hoặc `is_hotfix=True`, và chỉ đếm phần tử `door_type == "ONE_WAY_DOOR"`.
     5. *Tradeoff Card Fail-Closed (`C3`):* `validate_tradeoff_card` từ chối đúng tập `_PLACEHOLDER_VALUES` (sau `strip().lower()`) và tính độ dài hunk theo hit `_LINE_RANGE_RE` đầu tiên (hoặc số dòng non-blank trong fenced block), chỉ báo lỗi khi `span > max_lines`.
   - `packages/ccba-harness/tests/test_peer_failover_properties.py` (**4 định lý** — chạy bởi `run_harness_evals --all`):
     6. *Cooldown TTL Clamping (`C4`):* Dùng `monkeypatch.delenv` xóa **cả 3 biến** `CCBA_PEER_COOLDOWN_TTL`, `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`, `CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL`; `_resolve_cooldown_ttl("Cooldown wait <N>s")` với `N > 0` luôn nằm trong `[60.0, 21600.0]`.
     7. *Filter Fail-Open & Order Preservation (`N1`):* Khi `sized` (kết quả `_apply_local_size_guard`, vốn đã fail-open khi lọc hết local) không rỗng, `filter_candidates_for_dispatch` không trả rỗng (`or sized`) và giữ nguyên thứ tự tương đối.
     8. *Session-Sticky Affinity Safety (`N2`):* Truyền `session_root=tmp_path` tường minh; `apply_session_sticky_affinity` bảo toàn `set(out) == set(in)` và không nâng model local lên vị trí `0`.
     9. *Dedup Key Determinism & Sensitivity:* `build_dispatch_dedup_key` tất định và thay đổi khi đổi `request_id`, `prompt_sha256`, `profile`, hoặc `workspace_state_digest`.
   - `tests/governance/test_sync_spoke_properties.py` (**3 định lý** — chạy tự động trong **`verify-patch --preset ci`** theo `C9`):
     10. *Non-Destructive Preservation (`C5`):* `merge_agents_constitution` giữ 100% custom level-2 headings của Spoke; `merge_core_invariants_block` giữ 100% custom invariant keys sau khi chuẩn hóa qua `normalize_invariant_key` (gồm `INVARIANT_KEY_ALIASES` & khử hậu tố ADR).
     11. *Idempotency (`C5`):* `merge_agents_constitution(H, merge_agents_constitution(H, S, spoke_root), spoke_root) == merge_agents_constitution(H, S, spoke_root)` với đầu vào có **unique level-2 headings** và `spoke_root` cố định.
     12. *Cross-Drive Portability (`C6`, `N3`):* Chạy **chỉ trên `tmp_path`** (vì hàm `copy2` backup và ghi đè `ctx_path`), fixture **không** có sẵn `project.hub_path` tương đối; mock `os.path.relpath` ném `ValueError` (mô phỏng khác ổ đĩa Windows) xác nhận `merge_workspace_context` đặt `project.hub_path = None` thay vì ghi đường dẫn tuyệt đối.

### PR 4: `refactor/wave2-rule-static-coverage-and-memory-diet`
1. **Thêm `tests/governance/test_rule_invariants.py`:**
   - `RULE-1.25`: mọi tệp `docs/rules/*.md` `<= 24,576` bytes.
   - `RULE-2.1` (`C7`): cấm `ignore_errors = true` cho `ccba_harness._*` và khóa danh sách grandfathered nội bộ chính xác là `{"ccba_ooxml.validation.*", "ccba_ooxml.pptx.*"}` trong `pyproject.toml:168-173` (mọi override nội bộ mới đều fail CI).
   - `RULE-1.23` / `RULE-5.11` (`C8`): kiểm tra 3 nhãn `Core Invariant`, `Invalidation Condition`, `Git Hunk Reference` xuất hiện dưới dạng substring trong `.github/pull_request_template.md` (không gọi `validate_tradeoff_card` lên raw template chứa HTML comment).
2. **Giải nén [session_learnings.md](../session_learnings.md) in-place (`C10`):**
   - Sửa trực tiếp tại chỗ (không chạy `--compact` ghi đè template), hạ `10,234 B → <= 8,200 B` (giữ `SOFT_TARGET_SIZE_KB = 10.0`).
   - Trước khi commit, chạy assertion kiểm tra: `find_dropped_rules(pre_image, post_image) == []`, `verify_invariants(post_image)` đạt `100%` `REQUIRED_INVARIANTS`, `len(post_image.encode("utf-8")) <= 8200`, và lưu chi tiết đã rút gọn sang `archive/session_learnings_history.md` nếu chưa có.

### Kiểm Chứng Bắt Buộc Sau Mỗi PR
- `verify-patch --preset ci` (`8/8` PASS gồm `--strict-quarantine`).
- Scoped `pytest` các tệp PBT & `test_rule_invariants.py` (`0-flake`, `< 2s`/test).
- `compact_session_learnings.py --check`.
- Post-Impl `code_review` (`resume_session_id: "new"`) qua `ccba-peer` + `door-triage --enforce-tradeoff-card --require-post-impl-review`.

---

## 4. Kết Quả Peer Plan Audit (`ccba-peer`)

### Pass 1 (`audit_plan`, `session_id: 0103f40c-d1f8-41c4-8998-c944d0beafb6`, `grok-4.7-build`, `\$0.5909`) — `REVISE_PLAN` (`10` blocking, `2` advisory)

| ID | Triage (`§20.3`) | Bằng chứng `file:line` & Xử lý |
| :--- | :--- | :--- |
| `C1` | `[ADOPT_AS_IS]` | `door_policy.py:213-214,415-425` → Đã viết lại định lý monotonicity khớp nhánh `is_two_way_door_only` |
| `C2` | `[ADOPT_AS_IS]` | `door_policy.py:288-307` → Khớp `code_modules`, `PAVED_ROAD` trong `window_hours`, dừng khi gặp `ONE_WAY_DOOR`/`taste_holder_approved`, `1 + max_prior` |
| `C3` | `[ADOPT_AS_IS]` | `backpressure.py:18,110-120` → Khớp exact `_PLACEHOLDER_VALUES` & hit `_LINE_RANGE_RE` đầu tiên / fenced-lines `> max_lines` |
| `C4` | `[ADOPT_AS_IS]` | `_peer_failover.py:131-141`, `conftest.py:98-101` → Xóa cả 3 env cooldown (`CCBA_PEER_COOLDOWN_TTL`, `CCBA_PEER_SUBSCRIPTION_COOLDOWN_TTL`, `CCBA_PEER_GATEWAY_COOLDOWN_MAX_TTL`) |
| `C5` | `[ADOPT_AS_IS]` | `graduation.py:50-69` → Dùng `normalize_invariant_key` & `INVARIANT_KEY_ALIASES`; giới hạn idempotency cho unique level-2 headings & `spoke_root` cố định |
| `C6` | `[ADOPT_AS_IS]` | `spoke_adopter.py:159-164,212-214` → Chỉ chạy trên `tmp_path` và mock `os.path.relpath` ném `ValueError` |
| `C7` | `[ADOPT_AS_IS]` | `pyproject.toml:168-173`, `session_learnings.md:20` → Cấm `ccba_harness._*` và khóa allowlist grandfathered `ccba_ooxml.validation.*`, `ccba_ooxml.pptx.*` |
| `C8` | `[ADOPT_AS_IS]` | `.github/pull_request_template.md:39-41`, `backpressure.py:86` → Assert 3 nhãn substring thay vì gọi `validate_tradeoff_card` lên raw template |
| `C9` | `[ADOPT_AS_IS]` | `verifier.py:436-439`, `ci.yml:49-60,103-115` → Đặt `test_sync_spoke_properties.py` tại `tests/governance/` và thêm `hypothesis` ở cả 2 job `ci.yml` + `pr-verifier.yml` |
| `C10` | `[ADOPT_AS_IS]` | `compact_session_learnings.py:47-68,324-333` → Sửa in-place `session_learnings.md`, không dùng `--compact`, kiểm bằng `find_dropped_rules` + `verify_invariants` |
| `N1`, `N2` *(Advisory)* | `[ADOPT_AS_IS]` | `_peer_refusal_guard.py:454-464`, `door_policy.py:267` → Giới hạn `sized` non-empty, `session_root=tmp_path`, `pr_number > 0`, `< 2s`/test |

### Pass 2 (`signoff_diff`, `session_id: 35fccc62-8a22-45b0-b7ac-8ef532f69c4b`, `grok-4.7-build`, `\$0.3520`) — **`APPROVE_PLAN`** (`0` blocking, `1` advisory, `risk_score: 2`)

- **Kết quả:** Đóng `10/10` blocking conditions (`C1`–`C10`) và `N1`–`N2`.
- **`N3` *(Advisory)* — `[ADOPT_AS_IS]`:** Fixture `C6` (`spoke_adopter.py:159-164`) không đặt sẵn `project.hub_path` tương đối khi mock `os.path.relpath` ném `ValueError` để khẳng định `project.hub_path is None`.

---

## 5. Biên Bản Nghiệm Thu Thực Thi (`[COMPLETED]`)

| PR | Nhánh / Merge SHA | Nội dung chính | Post-Impl Peer Review (`grok-4.7-build`) | GitHub Actions CI |
| :--- | :--- | :--- | :--- | :--- |
| **`PR #1115`** | `test/wave2-pbt-hypothesis-state-machines` → **`5bd8982b`** | `hypothesis>=6.100.0` (dev extra + `ci.yml` `2` jobs + `pr-verifier.yml` + `.gitignore` + `conftest.py` `ccba_ci`), `12` định lý PBT (`test_door_policy_properties.py`, `test_peer_failover_properties.py`, `tests/governance/test_sync_spoke_properties.py`, `12 passed in 0.74s`) | `fc2772ff` (`APPROVE_WITH_CONDITIONS`: `1` blocking `COND-STREAK-MODULE` + `3` advisory, `\$0.5019`) → `c5b8410c` (**`FINAL_ACCEPT`**, `0` blocking, Risk `1`, `\$0.2609`) | **`8/8 SUCCESS`** (`CodeRabbit: SKIPPED`) |
| **`PR #1116`** | `refactor/wave2-rule-static-coverage-and-memory-diet` → **`d05df546`** | `tests/governance/test_rule_invariants.py` (`RULE-1.25` `24 KB`, `RULE-2.1` khóa `ignore_errors = true` toàn cục/wildcard/internal ngoài `ccba_ooxml.*`, `RULE-1.23`/`5.11` nhãn Tradeoff Card; `4 passed in 0.02s`), snapshot `## 110.` + giải nén in-place `session_learnings.md` `10,234 B → 7,813 B` (`-2,421 B`, `0` luật rơi, `14/14` invariants) | `bb6c71ce` (`APPROVE_WITH_CONDITIONS`: `1` blocking `COND-2-1-MATCH` + `1` advisory `COND-LOADER-PARITY`, `\$0.5247`) → `d302f6ac` (**`FINAL_ACCEPT`**, `0` blocking, Risk `1`, `\$0.1537`) | **`8/8 SUCCESS`** (`CodeRabbit: SKIPPED`) |
