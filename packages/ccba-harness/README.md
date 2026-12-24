# ccba-harness

Framework đánh giá tất định, quản trị kiến trúc (`ADR-0057`/`0058`/`0067`), `TraceRegressionHarness` và điều phối Peer Agent (`ADR-0063`..`0067`) cho CCBA Agent Platform.

## Cài đặt

```bash
pip install -e "packages/ccba-harness"
```

## Cấu trúc Public API (Wave 3)

Root `ccba_harness` được thu gọn về Core Kernel (`__all__`); các nhóm API chuyên sâu chuyển sang Domain Facades (`ccba_harness.evals`, `ccba_harness.peer`, `ccba_harness.governance`). Các `_DEPRECATED_SHIMS` ở root có hạn sunset **`2027-06-30`**.

```python
from ccba_harness import HarnessEngine, classify_pr_door, parse_markdown_frontmatter
from ccba_harness.governance import run_full_gate
```

## Tính năng gần đây

- **Offline Trace-to-Regression (`#1105`):** `TraceRegressionHarness`, `FailureTraceBundle`, `LockedRegressionCase`.
- **Peer Auto-Context (PR `#1149`):** Tự nhúng diff (`24 KB`) và anchor excerpts (`12 KB`) trong `_peer_prompt_context.py`; tắt qua `CCBA_PEER_AUTO_CONTEXT=0`. Chi tiết tại [.md/peer_exchange/PEER_HANDSHAKE.md](../../.md/peer_exchange/PEER_HANDSHAKE.md).

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams & CLI (SSOT):** [AGENTS.md](AGENTS.md)
- **Tests:** `pytest packages/ccba-harness/tests`
