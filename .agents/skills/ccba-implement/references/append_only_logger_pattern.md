# Append-Only Logger Pattern (Tier 2A Reference)

> **Owning Master Skill:** `ccba-implement` (hạ cấp từ standalone skill `ccba-append-only-logger` theo ADR-0057 / Wave 2 `#1120`).
> **Nguồn:** VvC LLM OS v2.0 Logger — giải quyết mojibake tiếng Việt dưới `pythonw.exe`, race condition khi nhiều daemon ghi song song vào cùng tệp log, và mất sự kiện do ghi đè.

Thread-safe logging pattern cho các pipeline chạy nhiều daemon/process đồng thời: thay thế anti-pattern **read $\to$ regex $\to$ rewrite** bằng **pure append (`"a"`, `encoding="utf-8"`)** kết hợp khóa `threading.Lock`.

---

## 1. Anti-Pattern Cần Tránh

```python
# SAI LẦM — read -> regex -> rewrite: dễ corrupt, lỗi encoding, race condition
with open("log.md", "r", encoding="utf-8") as f:
    content = f.read()
content = re.sub(r"old_entry", new_entry, content)
with open("log.md", "w", encoding="utf-8") as f:
    f.write(content)
```

- Tiếng Việt dễ thành mojibake khi `pythonw.exe` chạy headless.
- Daemon A đọc tệp $\to$ Daemon B ghi đè $\to$ Daemon A ghi đè lại $\to$ mất log của Daemon B.
- Chậm hơn `10-50x` so với pure append trên tệp log lớn.

---

## 2. Triển Khai Tham Chiếu (`update_log` & `rotate_log`)

```python
import re
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

from ccba_ai import CCBAErrorCode, format_error_json

_log_lock = threading.Lock()
DEFAULT_LOG_FILE = Path("log.md")


def update_log(
    category: str,
    message: str,
    level: str = "info",
    log_file: Path = DEFAULT_LOG_FILE,
) -> None:
    """Append một log entry vào shared log file theo cơ chế thread-safe."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    entry = f"- `{timestamp}` **[{category}]** {message}\n"

    try:
        with _log_lock:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(entry)
    except OSError as exc:
        error_json = format_error_json(
            CCBAErrorCode.LOGGER_WRITE_FAIL,
            f"Failed to write log entry to {log_file.name}: {exc}",
            f"Check if log file '{log_file.name}' is read-only, locked, or disk is full.",
        )
        print(error_json, file=sys.stderr)


def rotate_log(log_file: Path = DEFAULT_LOG_FILE, max_age_days: int = 30) -> None:
    """Lưu trữ các dòng log cũ hơn max_age_days sang log_archive_YYYY-MM.md."""
    if not log_file.exists():
        return
    try:
        cutoff = datetime.now() - timedelta(days=max_age_days)
        archive_path = log_file.parent / f"log_archive_{cutoff.strftime('%Y-%m')}.md"
        with _log_lock:
            lines = log_file.read_text(encoding="utf-8").splitlines(keepends=True)
            recent, old = [], []
            for line in lines:
                match = re.search(r"`(\d{4}-\d{2}-\d{2})", line)
                if match and datetime.strptime(match.group(1), "%Y-%m-%d") < cutoff:
                    old.append(line)
                else:
                    recent.append(line)
            log_file.write_text("".join(recent), encoding="utf-8")
            if old:
                with open(archive_path, "a", encoding="utf-8") as f:
                    f.writelines(old)
    except OSError as exc:
        error_json = format_error_json(
            CCBAErrorCode.LOGGER_WRITE_FAIL,
            f"Failed to rotate log file {log_file.name}: {exc}",
            "Verify write permissions for both main log and archive log files.",
        )
        print(error_json, file=sys.stderr)
```

---

## 3. Quy Ước Event Category & Self-Healing JSON

| Category | Ý nghĩa | Ví dụ |
| :--- | :--- | :--- |
| `lifecycle` | Khởi động/dừng daemon | `Daemon v2.0 started` |
| `ingest` | Trạng thái nạp & xử lý tệp | `Created: concept_xyz (from image.jpg)` |
| `error` | Lỗi nghiêm trọng, Exception | `Vision API returned empty` |
| `warn` | Cảnh báo không nghiêm trọng | `Garbled output detected, retrying` |
| `skip` | Bỏ qua dữ liệu đầu vào | `OCR text too short (12 chars)` |
| `timeout` | Quá thời gian xử lý | `Stage 3 timed out after 120s` |

Khi gặp lỗi I/O (quyền ghi, khóa tệp, đầy đĩa), logger không làm sập pipeline mà xuất JSON chuẩn hóa (`CCBAErrorCode.LOGGER_WRITE_FAIL` + `recovery_suggestion`) ra `stderr`.

---

## 4. Tương Thích PowerShell / Windows

Python `logging` mặc định ghi vào `stderr`, dễ khiến PowerShell nhận nhầm lỗi (exit code `1`). Luôn gọi `reconfigure` trước `basicConfig`:

```python
import logging
import sys

sys.stdout.reconfigure(encoding="utf-8")
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stdout,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
```
