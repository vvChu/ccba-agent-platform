# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q5`) & Kế Hoạch Hardening Cơ Chế Phối Hợp Antigravity ↔ Grok (`IMP-1..IMP-5`)

> **Ngày chốt:** `2026-12-01`  
> **Baseline:** `main @ 9d75b6bb`  
> **Phiên tham chiếu thực đo:** `c933f51a-b9ae-437f-a634-4398a4490132` (`IDOP-CCBA-WAY` — 3 vòng Peer Audit hậu nâng cấp `#931`–`#946`)  
> **Biên lai ADR-0061:** `compile_catalog.py --in markdown --out json --json` → `status: NO_MATCH`, `index_sha256: 29d4ee1aa2efb369ce154585cd65e1c44ec31efed8ec4096a8f603b8944b6c49`  
> **Trạng thái:** `IMPLEMENTED & VERIFIED — Local Commit Ready for PR (141/141 test_peer*.py, 7/7 verify-patch --preset ci)`  
> **Báo cáo Peer Audit:** [Pass 1 (`0ef56b5f`)](../../peer_exchange/grok_peer_coordination_hardening_plan.md) · [Pass 2 (`c3f8223e`)](../../peer_exchange/grok_peer_coordination_hardening_plan_signoff.md)

---

## 1. Bối Cảnh Thực Đo & Động Lực

Qua theo dõi trực tiếp 3 vòng Peer Audit của phiên `c933f51a-b9ae-437f-a634-4398a4490132` sau chuỗi nâng cấp `#931`–`#946`:
- **Điểm đã đạt:** Failover 4 tầng bắt `429 subscription:free-usage-exhausted (606817/600000)` trong `~7s`; cooldown phân tầng `7200s` loại bỏ `100%` lượt `429` lặp lại ở Pass 2–3; `recover_session_reasoning_tokens` khôi phục `3,002` / `1,250` / `522` tokens tránh báo động giả `COND-DEGRADED-REASONING`; KV-cache tăng `76.0% → 79.7% → 92.1%` và bắt được lỗi production thật (`C02-S6`).
- **5 lỗ hổng còn lại cần hardening:**
  1. `status.json` & `grok_live_summary.md` vẫn hiển thị `idle` suốt thời gian `peer-dispatch` đang chạy và không sync khi thất bại (`IMP-1`).
  2. Thiếu Session-Sticky Model Affinity khi `--resume` — nếu hết cooldown giữa chừng, Pass 2 có thể nhảy chéo provider từ Claude sang `grok-4.7`, mất KV-cache (`IMP-2`).
  3. Mâu thuẫn giữa văn xuôi (*"không cần thêm vòng thẩm định plan"*) và YAML `blocking: true` trong báo cáo Audit (`IMP-3`).
  4. Thiếu kỷ luật đối soát call-site & gắn thẻ 3 trạng thái ở Pass 2+ `signoff_diff` (`IMP-4`).
  5. Sai lệch tài liệu `64 KB` vs mã nguồn `128 KB` (`131_072` B) tại `PEER_HANDSHAKE.md:65` và `execution_coordination_guardrails.md:156` (`IMP-5`).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q5`) & Cập Nhật Từ Peer Audit

### `Q1` — Phạm Vi Atomic Micro-PR (`Đồng ý`)
- Đóng gói trọn bộ **`IMP-1..IMP-5`** trong **1 Atomic Micro-PR** trên Hub (`~+70–85` LOC mã nguồn trên `4` tệp Python + `2` tệp docs + `4` bộ tests).
- **Giữ ngoài phạm vi:** Không sửa Public Deep Seam trong [peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py) (`__all__`), không chạm [SKILL.md](../../../.agents/skills/ccba-grilling/SKILL.md) (tránh mở khóa `verify-ccba-grilling`), và giữ đồng bộ sang Spoke (`sync_spoke`) là bước riêng sau khi PR Hub merge.

### `Q2` — Chính Sách Session-Sticky Model Affinity Khi `--resume` (`IMP-2`, `Đồng ý`)
- **Độ phân giải session (`COND-01`):** Lấy `eff_resume = opts.get("resume_session_id")` (đầu ra đã giải quyết của `_resolve_grok_profile_options()` tại [_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py#L715-L761) & `_resolve_effective_resume_session()` tại [_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L670-L689), bao phủ CLI, YAML, khử token opt-out `new`/`none`/`false`/`0`, và tự dò cho `signoff_diff`).
- **Đọc model phiên cha (`COND-03`, `COND-04`, `N-01`, `N-04`):**
  - `_resolve_session_root(session_root=None)` tôn trọng `CCBA_PEER_SESSION_ROOT` và trả `None` dưới `PYTEST_CURRENT_TEST` khi không truyền override.
  - `resolve_parent_session_model(session_id, session_root=None)`: kiểm tra `session_id` bằng regex an toàn (`^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$`, chặn glob/traversal), ưu tiên tra cứu thư mục `cwd` URL-encoded trước khi fallback sang `sorted(root.rglob(f"{sid}/usage.json"))` (`N-04`), đọc `turns[-1].primaryModelId` rồi `session.primaryModelId` (fallback trả `None` an toàn khi thiếu `usage.json` theo `N-01`).
- **Phạm vi ưu tiên & phục hồi (`N-03`, `N-05`):**
  - `apply_session_sticky_affinity(candidates, eff_resume, explicit_model=..., ...)`: chỉ kích hoạt khi `not explicit_model` và `eff_resume` khác rỗng.
  - Chuẩn hóa khớp ứng viên theo **tiền tố dài nhất với kiểm tra ranh giới** (`cand == parent_model` hoặc `parent_model.startswith(cand)` và ký tự kế tiếp thuộc `('-', '.', '_')`, `N-03`).
  - **Chỉ bám Tier 1–2 chéo họ:** nếu `matched` không thuộc `is_same_family_model` (`gemini-*`) và không thuộc `is_local_model` (`qwen-local` / `local-*`) thì đưa lên đầu `candidates` (kể cả khi `grok-4.7` đã hết cooldown — `N-05`), giữ nguyên các ứng viên khác phía sau để fallback nếu model cha lỗi/cooldown; nếu phiên cha từng rơi xuống Tier 3/4, tự phục hồi về Tier 1–2.
  - Giữ nguyên `is_fb = cand != primary_model` (`COND-05`: tag `[FALLBACK]` vẫn phản ánh trung thực việc dùng model khác `spec["model"]`).
- **Dry-Run & Observability (`COND-02`):**
  - Trong `_print_dispatch_dry_run()` ([cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py#L190-L236)): truyền `effective_profile=active_profile` vào `_resolve_grok_profile_options()`, tính chuỗi hiệu lực (gồm sticky) **trước** khi chọn `model` cho `[DRY-RUN] Model:` và `build_grok_cmd(...)` khi `not args.model`.
  - Trong `_print_dry_run_filter_lines()`: chỉ thoát sớm khi `not dropped and not active_cd and not sticky_model`, in `[DRY-RUN] Session-Sticky: ...` + `[DRY-RUN] Effective Chain: ...` (giữ nguyên ẩn khi có `--model` tường minh). Runtime stderr ghi `[PEER-STICKY] Preferring <model> for resumed session <sid[:8]>`.

### `Q3` — Đồng Bộ Live `status.json` & `grok_live_summary.md` (`IMP-1`, `Đồng ý`)
- Trong `invoke_grok_cli()` ([peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py#L748-L787), `~+2` LOC ròng → `~789/800` LOC):
  - Gọi `sync_peer_exchange_dirs(prompt_path.parent, target_out.parent)` ngay trước `run_candidates_with_failover(...)` để `status.json` chuyển sang `antigravity: "waiting_for_grok"`, `grok: "in_progress"`, `pending_grok: [prompt_path.name]` trong suốt quá trình chạy.
  - Bọc `run_candidates_with_failover(...)` trong `try ... finally:` gọi lại `sync_peer_exchange_dirs(...)` dù `ok` là `True` hay `False` (thuần state-derived, không tạo PID lock rời).
  - Ghi chú vào [PEER_HANDSHAKE.md](../../peer_exchange/PEER_HANDSHAKE.md) theo `COND-06` + `N-02`: việc sync trước dispatch cập nhật `.bridge_cache.json` cho cả prompt hiện tại lẫn các prompt khác xuất hiện trong cùng thư mục ở cửa sổ đó, khiến watcher `--auto-grok` chạy song song sẽ bỏ qua chúng.

### `Q4` — Siết Nhất Quán Prose↔YAML (`IMP-3`) & Kỷ Luật Pass 2+ (`IMP-4`, `IMP-5`, `Đồng ý`)
- **`IMP-3` (`_peer_watchdog.py:156-160`, `COND-07`, `~+3` LOC → `~764/800`):** Bổ sung vào `AUDIT_BASE_SYSTEM_PROMPT` câu neo vào đúng khung 4 lớp lỗi hiện có:
  > `"Within those 4 classes, keep prose and YAML consistent: set blocking: true ONLY when another review pass is genuinely required before proceeding; if a minor 1-3 line fix is safe to verify in PR code review without another plan pass, set blocking: false."`
- **`IMP-4` (Runtime + Docs, `COND-01`, `COND-09`, `~+16` LOC tại `_peer_failover.py`):**
  - Thêm `_check_signoff_triage_tags(prompt_path, content, effective_profile, eff_resume)` trong [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) (chọn đặt tại đây kèm docstring giải thích giữ [_peer_telemetry.py](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py) xa trần `800` LOC và nêu rõ kiểm tra từ khóa là tham khảo phi chặn): chỉ khi `effective_profile == "signoff_diff"` và `eff_resume` khác rỗng, nếu thân prompt sau frontmatter thiếu cả 3 thẻ `ADOPT_AS_IS` / `ADOPT_ADAPTED` / `REBUT_WITH_EVIDENCE` thì ghi `[WARN-SIGNOFF-MISSING-TRIAGE]` ra `sys.stderr`.
  - Cập nhật [PEER_HANDSHAKE.md](../../peer_exchange/PEER_HANDSHAKE.md) §4: bắt buộc dùng `read_file`/`grep` đối soát call-site trước khi soạn delta Pass 2+, gắn thẻ 3 trạng thái kèm `file:line`, tách lượt `write_file` khỏi `peer-dispatch`, và ghi rõ chính sách Session-Sticky (`COND-05`, `N-05`) cùng lưu ý cache (`N-02`).
- **`IMP-5` (`COND-08`):** Đổi `64 KB` → `128 KB` tại [PEER_HANDSHAKE.md](../../peer_exchange/PEER_HANDSHAKE.md#L65) và [execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md#L156) (`+1` B trên tệp rules, không tăng thêm bất kỳ prose nào vào tệp rules).

### `Q5` — Kiểm Định, Outside Check & Cổng `ONE_WAY_DOOR` (`Đồng ý`)
- **Tradeoff Card (`ADR-0067`):** Bắt buộc đính kèm khi mở PR vì `packages/ccba-harness/` đã có `6` PR trong `72h` ($K = 6 \ge 3$).
  - *Core Invariant:* Mọi hành vi điều phối runtime (`status.json` state-derived, `eff_resume` từ `_resolve_effective_resume_session`, sticky chỉ cho Tier 1–2 sau lọc cooldown/size-guard, `is_fb` so với `spec["model"]`) bảo toàn bất biến single-source và không phá chữ ký `peer.__all__`.
  - *Invalidation Condition:* Nếu CLI `grok` ngừng ghi `usage.json` hoặc đổi schema `primaryModelId`, `resolve_parent_session_model` tự trả `None` (no-op an toàn về chuỗi fallback mặc định).

---

## 3. Tóm Tắt Peer Plan Audit (`2` Vòng, `0` Blocking)

| Vòng | Session / Model | Verdict / Risk / Blocking | Triage & Kết quả |
| :--- | :--- | :--- | :--- |
| **Pass 1 (`audit_plan`)** | `0ef56b5f` (`claude-opus-5-5-high [FALLBACK]`) | `APPROVE_WITH_CONDITIONS` · Risk `2` · `1` Blocking | Bắt lỗi `COND-01-EFFECTIVE-RESUME` (`eff_resume` phải lấy từ `opts["resume_session_id"]`) + `8` khuyến nghị `COND-02..09` (`8` `[ADOPT_AS_IS]`, `1` `[ADOPT_ADAPTED]`). |
| **Pass 2 (`signoff_diff`)** | `c3f8223e` (`claude-opus-5-5-high [FALLBACK]`) | **`APPROVE_PLAN`** · Risk `2` · **`0` Blocking** | Đóng `9/9` điều kiện (`67.1s`, `$0.6751`); ghi nhận `5` lưu ý không chặn `N-01..N-05` đã khóa vào §2. |

---

## 4. Ma Trận Tệp Tác Động & Kiểm Định Thực Thi (Sau Khi User Xác Nhận `proceed`)

| Tệp dự kiến | Thay đổi chính | Trần / Ghi chú |
| :--- | :--- | :--- |
| [peer.py](../../../packages/ccba-harness/src/ccba_harness/peer.py) | `IMP-1`: sync pre-dispatch + `finally:` trong `invoke_grok_cli()` | `787 → ~789 <= 800` LOC (`0` đổi `__all__`) |
| [_peer_failover.py](../../../packages/ccba-harness/src/ccba_harness/_peer_failover.py) | `IMP-2` (sticky helpers + `eff_resume` + `N-01, N-03, N-04`) + `IMP-4` (`_check_signoff_triage_tags`) | `648 → ~715 <= 800` LOC |
| [_peer_watchdog.py](../../../packages/ccba-harness/src/ccba_harness/_peer_watchdog.py) | `IMP-3`: 1 câu nhất quán Prose↔YAML neo 4 lớp lỗi trong `AUDIT_BASE_SYSTEM_PROMPT` | `761 → ~764 <= 800` LOC |
| [cli/commands/peer.py](../../../packages/ccba-harness/src/ccba_harness/cli/commands/peer.py) | `IMP-2` / `COND-02`: nối `effective_profile` & sticky vào `--dry-run` | `749 → ~762 <= 800` LOC |
| [PEER_HANDSHAKE.md](../../peer_exchange/PEER_HANDSHAKE.md) | `IMP-4`, `IMP-5`, `COND-05`, `N-02`, `N-05` | `~9 KB` |
| [execution_coordination_guardrails.md](../../../docs/rules/execution_coordination_guardrails.md) | `IMP-5`: `64 KB` → `128 KB` (`+1 B`) | Giữ nguyên quy mô |
| `tests/test_peer*.py` | Unit/CLI tests cho `IMP-1..IMP-4`, `COND-01..04`, `N-01`, `N-03`, `N-05` | `pytest` toàn bộ bộ `test_peer*.py` |

### Cổng Kiểm Định Khi Thực Thi
1. `.venv/bin/python -m pytest packages/ccba-harness/tests/test_peer*.py -q`
2. `.venv/bin/python -m ccba_harness verify-patch --preset ci` (`exit 0`, gồm `mypy`, `ruff`, AST `<= 800` LOC).
3. **Outside check độc lập:** `CCBA_PEER_IGNORE_COOLDOWN=1 ccba-harness peer-dispatch --prompt-file /home/vvc/ccba/IDOP-CCBA-WAY/.md/peer_exchange/prompt_grok_cockpit_v1_0_6_0_c02_plan_signoff.md --profile signoff_diff --resume 1be0695e-94d9-4011-979b-9a2581f69842 --dry-run` → xác nhận `Effective Chain` ưu tiên `claude-opus-5-5-high` thay vì `grok-4.7`.
4. `ccba-harness door-triage --enforce-tradeoff-card` + Peer Code Review độc lập (`--profile arch_audit`, `resume_session_id: "new"`).
