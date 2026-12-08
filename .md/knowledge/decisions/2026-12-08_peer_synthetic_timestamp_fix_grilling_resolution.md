# Biên Bản Phỏng Vấn Grilling (`Q1`–`Q3`) — Vá Lỗ Hổng Synthetic Timestamp trên `PeerPromptEnvelope` & Write-Time Verdict Stamping

> **Ngày chốt:** `2026-12-08`  
> **Baseline:** `main @ 9054437b` (sau `PR #1033`)  
> **Biên lai ADR-0061:** `.venv/bin/python scripts/governance/compile_catalog.py --in markdown --out json --json` $\rightarrow$ `status: "NO_MATCH"`, `index_sha256: "4f877081ebb0b185acc8cc63a5ab6bcae0ece1e086804fd5d3e336a5029668af"` $\rightarrow$ mở rộng trực tiếp Public Seam `ccba_harness.peer` (`PeerPromptEnvelope`), không tạo utility/silo mới.  
> **Trạng thái:** `COMPLETED (PR #1034, main @ 2c2d0226)`  
> **Báo cáo Peer Audit (`gemini-4-carbon-high [FALLBACK]` — `grok-4.7` cooldown `subscription:free-usage-exhausted`, `claude-opus-5-5-high` `429 Gateway Scheduling Limited`):**
> - **Pre-Impl Plan Pass 1 (`audit_plan`):** `f6d005f3-9476-4e14-af6d-fcc0608e13ae` · Verdict: **`APPROVE_WITH_CONDITIONS`**, Risk Score: **`2`**, Blocking: **`1`** (`COND-01`), Advisory: **`2`** (`COND-02`, `COND-03`) + `COND-SAME-FAMILY-REVIEW` · `636,180` tokens, `313.06s`, `\$0.4261`
> - **Pre-Impl Plan Pass 2 (`signoff_diff`, `--fork-session`):** `c185a8d7-aace-45c1-9628-2170c20b0027` · Verdict: **`APPROVE_PLAN`**, Risk Score: **`1`**, Blocking: **`0`** · `240,599` tokens, `33.08s`, `\$0.1121`

---

## 1. Bước 0 — Dữ Kiện Thực Tế & Outside Check

- **Nguyên nhân gốc đã xác minh:** [`_normalize_envelope_frontmatter`](../../../packages/ccba-harness/src/ccba_harness/_peer_frontmatter.py#L218-L255) tự gán `datetime.now(UTC)` khi prompt thiếu trường `timestamp:`:
  1. Làm thủng cổng fail-closed [`door_policy.verify_post_impl_review_evidence`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L582-L593) (tái hiện live: `since_epoch=now-60` trả `valid=True` nhờ khớp biên bản cũ ngày `2026-12-03`).
  2. Làm sai lệch [`audit_peer_effectiveness.py`](../../../scripts/governance/audit_peer_effectiveness.py#L293-L301): `48/607` prompt thiếu `timestamp:` khiến `4` biên bản lịch sử (`2026-11-11`, `2026-11-14` x2, `2026-12-03`) nhận synthetic `now()` và vượt mặt `session_ts` (`events.jsonl`), đẩy số lượt hậu PR #1031 từ `4` thành `8`.
- **Outside Checks sau triển khai:**
  1. `verify_post_impl_review_evidence(Path(".md/peer_exchange"), since_epoch=time.time() - 60)` chuyển từ `valid=True` $\to$ `valid=False`.
  2. `audit_peer_effectiveness.py --cutoff 2026-12-08T05:58:15+07:00 --baseline-since 2026-12-07T00:27:41+07:00 --format json` trả đúng `post_v26.runs == 4` (không còn `4` biên bản lịch sử và `2` gate files).

---

## 2. Quyết Định Đã Chốt Qua `/ccba-grilling` (`Q1`–`Q3`)

- **`Q1` — Scope Boundary:** Đóng gói 1 Atomic PR tập trung xử lý triệt để cụm bug `synthetic timestamp`; tách riêng 3 vấn đề vận hành khác (`claude-opus-5-5-high` `:8045` refusal, tối ưu `max_turns` Auto-Synthesis, và sync Spoke `IDOP-CCBA-WAY`).
- **`Q2` — Root-Cause Fix tại Schema/Parser:** Đổi [`PeerPromptEnvelope.timestamp`](../../../packages/ccba-harness/src/ccba_harness/_peer_models.py#L215) từ `str` $\to$ `str | None = None` kèm `@field_validator("timestamp", mode="before")` (`_sanitize_optional_timestamp`) trên cả `PeerPromptEnvelope` lẫn `PeerVerdictBlock`; bỏ fallback `datetime.now()` khi đọc trong `_normalize_envelope_frontmatter`; chỉ tự đóng dấu `now(UTC)` lúc ghi trong [`publish_peer_message`](../../../packages/ccba-harness/src/ccba_harness/peer.py#L214-L231). Không sửa [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py) để giữ nguyên `verify-ccba-harness` SHA-256 provenance.
- **`Q3` — Write-Time Authoritative Stamping & Historical Policy:** Harness luôn đóng dấu UTC thực tế ở [`_attach_verdict_lineage`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L765-L789), xuất `"timestamp": report.created_at` ở [`render_consensus_report_markdown`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L215-L229), và truyền `timestamp=result.timestamp` ở [`write_verdict_file`](../../../packages/ccba-harness/src/ccba_harness/peer_gate.py#L732-L740). Biên bản lịch sử giữ fail-closed ở `door_policy` và fallback `session_ts` ở `audit_peer_effectiveness.py`.

---

## 3. Bảng Đối Chiếu Phán Quyết Peer (§20.3)

| Điều kiện | Vòng | Mức độ | Phân loại §20.3 | Bằng chứng `file:line` & Hành động |
|---|---|---|---|---|
| `COND-01` | Pass 1 | `blocking: true` $\to$ CLOSED | **`[ADOPT_AS_IS]`** | [`audit_peer_effectiveness.py`](../../../scripts/governance/audit_peer_effectiveness.py#L329-L333): Bổ sung `if verdict.verdict in ("GATE_PASS", "GATE_FAIL"): continue` sau khi [`peer_gate.py`](../../../packages/ccba-harness/src/ccba_harness/peer_gate.py#L732-L740) đóng dấu `result.timestamp`, kèm test hồi quy trong [`test_audit_peer_effectiveness.py`](../../../scripts/tests/test_audit_peer_effectiveness.py). |
| `COND-02` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | [`_peer_co_review.py`](../../../packages/ccba-harness/src/ccba_harness/_peer_co_review.py#L215-L259): Giữ sửa đổi `render_consensus_report_markdown` đúng 1 dòng `"timestamp": report.created_at,` (`45 <= 50` dòng AST). |
| `COND-03` | Pass 1 | `blocking: false` | **`[ADOPT_AS_IS]`** | Ghi nhận follow-up hardening cho đợt đồng bộ [`door_policy.py`](../../../packages/ccba-harness/src/ccba_harness/door_policy.py#L582-L585) + `verify-ccba-harness` kế tiếp: yêu cầu ISO-8601 timezone-aware và trần clock-skew `ts_epoch <= now + 300` trong `door_policy._evaluate_verdict_candidate` (đóng rủi ro [`_parse_iso_ts`](../../../packages/ccba-harness/src/ccba_harness/_peer_telemetry.py#L446-L449) ép chuỗi naive về UTC). |

---

## 4. Phân Loại `ONE_WAY_DOOR: PUBLIC_API_SEAM` (Tradeoff Card)

- **Core Invariant:** Nới lỏng kiểu `PeerPromptEnvelope.timestamp` từ `str` sang `str | None = None` bảo toàn tương thích ngược 100% cho mọi caller truyền `timestamp`, đồng thời ngăn parser tự bịa `datetime.now()` lúc đọc để giữ bất biến fail-closed cho `door_policy` và thứ tự ưu tiên `verdict.timestamp -> prompt.timestamp -> events.jsonl` cho `audit_peer_effectiveness.py`.
- **Invalidation Condition:** Hoàn tác hoặc siết lại bắt buộc nếu tồn tại consumer bên ngoài đọc `envelope.timestamp` trực tiếp mà không kiểm tra `None` (có thể phát hiện tức thì qua `mypy packages/*/src` hoặc `AttributeError` khi parse prompt không có `timestamp`), hoặc nếu yêu cầu bắt buộc mọi prompt file lịch sử trên đĩa phải được backfill trường `timestamp:`.
- **Git Hunk Reference:** `packages/ccba-harness/src/ccba_harness/_peer_models.py#L79-L87,L215,L245-L248,L340-L343` (`PeerPromptEnvelope` & `PeerVerdictBlock` timestamp validator & optional type).
