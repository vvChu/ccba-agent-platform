# API Circuit Breaker & Rate Limiter Recipes (Tier 2A Reference)

> **Owning Master Skill:** `ccba-ai-gateway-sdk` (hạ cấp từ standalone skill `ccba-api-circuit-breaker` theo ADR-0057 / Wave 2 `#1120`).
> **Package Seam:** `packages/ccba-ai/src/ccba_ai/circuit_breaker.py` (`CircuitBreaker`, `CircuitState`, `CircuitBreakerOpenError`).

Tài liệu tham chiếu Level 3 cho `ccba-ai-gateway-sdk`, bao gồm mẫu **Circuit Breaker 3 trạng thái**, **Kháng lỗi ngân sách LiteLLM (`BudgetExceededError`)**, **Soft Cooldown Auto-Downgrade (`:8090`)**, và **Rejected Items Caching** cho batch pipelines.

---

## 1. Sơ Đồ Trạng Thái (3-State Machine)

```text
          success (HALF_OPEN)
    ┌────────────────────────────────┐
    │                                ▼
[CLOSED] ──fail×N──► [OPEN] ──30s──► [HALF_OPEN]
    ▲                                    │
    └────────── success ─────────────────┘
                         fail → back to OPEN
```

### Kháng Lỗi Ngân Sách LiteLLM & Local Fallback (`RULE-2.12`)
LiteLLM Gateway v1.83+ trả về lỗi ngân sách dưới cả JSON `{"type": "budget_exceeded"}` lẫn chuỗi `Budget has been exceeded! ...` (`"budget" in str(e).lower() and "exceeded" in str(e).lower()`):
- **Fast-Fail tức thì:** Ngắt ngay sang `CircuitState.OPEN` không chờ đủ `failure_threshold`.
- **Self-Healing stderr JSON:** `ccba_ai` xuất cấu trúc JSON (`status="error"`, `error_code="CIRCUIT_BREAKER_OPEN"`, `recovery_suggestion`) để Agent tự chuyển sang `choose_model("local")` hoặc tạm dừng luồng an toàn.
- **Chống Retry vô hạn:** Kết hợp `cache_rejected()` bỏ qua item lỗi ở các vòng sau.

---

## 2. Batch Pipeline Với `CircuitBreaker`

```python
from ccba_ai import ai, choose_model
from ccba_ai.circuit_breaker import CircuitBreaker

# Khởi tạo 1 lần duy nhất dùng chung cho toàn bộ luồng lặp
breaker = CircuitBreaker(
    failure_threshold=3,    # 3 lỗi liên tiếp -> OPEN circuit
    recovery_timeout=30.0,  # Chuyển HALF_OPEN sau 30s
)


def audit_drawing(drawing_text: str) -> dict | None:
    """Audit 1 bản vẽ — có circuit breaker bảo vệ."""
    if not breaker.allow_request():
        return None
    try:
        result = ai.chat(
            f"Audit bản vẽ sau: {drawing_text}",
            model=choose_model("general"),
        )
        breaker.record_success()
        return result
    except Exception as exc:
        breaker.record_failure(exc)
        return None


results = []
skipped = 0
for drawing in drawings:
    result = audit_drawing(drawing.text)
    if result is None:
        skipped += 1
    else:
        results.append(result)
```

---

## 3. Centralized Gateway (`:8090`) & Soft Cooldown Auto-Downgrade

Toàn bộ archetypes định tuyến qua Gateway duy nhất `:8090` (`http://${CCBA_AI_GATEWAY_HOST}:8090/v1`). Khi upstream trả `503`/`429` trên task `reasoning`:

```text
Request (task="reasoning") -> [In 30s Cooldown?]
  ├── Yes -> [Auto-Downgrade to Fallback General (:8090), was_downgraded=True]
  └── No  -> Gateway :8090
               ├── HTTP 200 -> Result (was_downgraded=False)
               └── HTTP 503/429 -> Set 30s cooldown -> Fallback General (:8090)
```

```python
import time
from ccba_ai import choose_model

_model_cooldown_until: dict[str, float] = {}


def call_gateway_with_meta(
    prompt: str,
    *,
    task_or_model: str = "reasoning",
    timeout: int = 90,
) -> tuple[str, bool]:
    """Gọi LLM Gateway (:8090) có theo dõi metadata giáng cấp (was_downgraded)."""
    cooldown_until = _model_cooldown_until.get(task_or_model, 0.0)
    if time.time() < cooldown_until:
        remaining = int(cooldown_until - time.time())
        logger.warning(
            "Task/Model %s in cooldown (%ss left). Auto-downgrading to fallback model...",
            task_or_model,
            remaining,
        )
        return _call_fallback_gateway(prompt, timeout=timeout), True

    try:
        resolved_model = choose_model(task_or_model)
        content = _call_gateway_endpoint(prompt, model=resolved_model, timeout=timeout)
        return content, False
    except (GatewayHttp503Error, GatewayHttp429Error) as exc:
        _model_cooldown_until[task_or_model] = time.time() + 30.0
        logger.warning(
            "Task/Model %s limited: %s. Cooldown 30s set. Downgrading to fallback...",
            task_or_model,
            exc,
        )
        return _call_fallback_gateway(prompt, timeout=timeout), True
```

### Transparency UI Callout Format
Khi `was_downgraded == True`, chèn callout minh bạch:

```markdown
> [!info] ℹ️ Mô hình chính đang trong thời gian hồi phục tài khoản (cooldown), hệ thống đã tự động phản hồi bằng mô hình dự phòng (General/Fast) để bạn không phải chờ đợi.
```

---

## 4. Rejected Items Caching (Chống Infinite Retry Loop)

```python
import json
import sys
from pathlib import Path
from ccba_ai.circuit_breaker import CircuitBreaker

REJECTED_CACHE = Path(".rejected_items.json")


def load_rejected_cache() -> set[str]:
    """Tải danh sách các item bị reject."""
    if REJECTED_CACHE.exists():
        try:
            return set(json.loads(REJECTED_CACHE.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return set()
    return set()


def cache_rejected(item_id: str) -> None:
    """Cache lại item_id bị reject để phòng tránh infinite retry loop."""
    rejected = load_rejected_cache()
    rejected.add(item_id)
    try:
        REJECTED_CACHE.write_text(json.dumps(sorted(rejected)), encoding="utf-8")
    except OSError as exc:
        print(f"[Warning] Failed to write rejected cache: {exc}", file=sys.stderr)


breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=30.0)
rejected_cache = load_rejected_cache()

for item in items:
    if item.id in rejected_cache:
        continue
    if not breaker.allow_request():
        continue
    try:
        result = process(item)
        breaker.record_success()
    except Exception as exc:
        breaker.record_failure(exc)
        cache_rejected(item.id)
```
