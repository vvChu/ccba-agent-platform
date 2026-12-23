# File Stability Guard Pattern (Tier 2A Reference)

> **Owning Master Skill:** `ccba-implement` (hạ cấp từ standalone skill `ccba-file-stability-guard` theo ADR-0057 / Wave 2 `#1120`).

Pattern phát hiện **tệp đã đồng bộ hoàn toàn** trước khi pipeline xử lý — giải quyết lớp lỗi **Cloud Sync Race Condition** (Google Drive Desktop, OneDrive, SharePoint Sync, hoặc bất kỳ `watchdog` / `FileSystemWatcher` nào) mà `time.sleep(N)` tùy tiện không thể bảo đảm.

---

## 1. Vấn Đề: Cloud Sync Race Condition

Khi người dùng tải tệp lên đám mây hoặc thư mục đồng bộ (Junction/Symlink), `watchdog` thường phát sự kiện `on_created` ngay lúc tệp mới bắt đầu ghi xuống đĩa (chưa tải đủ byte). Đọc/OCR ngay lúc đó gây đầu ra rỗng, hỏng cấu trúc hoặc lỗi âm thầm.

**Anti-pattern cần tránh:** `time.sleep(2)` — giá trị chờ cứng không phản ánh kích thước tệp thật hay tốc độ mạng.

---

## 2. Triển Khai Tham Chiếu: `is_file_stable()`

```python
import time
from pathlib import Path


def is_file_stable(
    path: Path,
    check_interval: float = 1.5,
    max_retries: int = 20,
) -> bool:
    """Xác nhận tệp đã đồng bộ xong bằng cách so sánh kích thước ổn định.

    Args:
        path: Đường dẫn tới tệp cần kiểm tra.
        check_interval: Khoảng cách giữa hai lần kiểm tra (giây). Mặc định 1.5s.
        max_retries: Số lần kiểm tra tối đa. Mặc định 20 (~30s timeout).

    Returns:
        True nếu kích thước tệp > 0 và không đổi qua 2 lần đo liên tiếp.
        False nếu tệp bị xóa hoặc vẫn đang tăng dung lượng sau timeout.
    """
    prev_size = -1
    for _ in range(max_retries):
        try:
            current_size = path.stat().st_size
        except FileNotFoundError:
            return False

        if current_size == prev_size and current_size > 0:
            return True

        prev_size = current_size
        time.sleep(check_interval)

    return False
```

---

## 3. Tích Hợp Vào Watchdog Pipeline

```python
from pathlib import Path
from watchdog.events import FileSystemEventHandler


class PipelineHandler(FileSystemEventHandler):
    def on_created(self, event) -> None:
        if event.is_directory:
            return

        path = Path(event.src_path)
        if not is_file_stable(path):
            logger.warning("Tệp chưa ổn định sau timeout, bỏ qua: %s", path.name)
            return

        process_file(path)
```

---

## 4. Ngưỡng Tham Số Khuyến Nghị

| Tình huống | `check_interval` | `max_retries` | Tổng timeout |
| :--- | :---: | :---: | :---: |
| Tệp nhỏ (`< 5 MB`, ảnh chụp) | `1.5s` | `20` | `30s` |
| Tệp lớn (`PDF`, `ZIP`, bản vẽ) | `3.0s` | `20` | `60s` |
| LAN nội bộ tốc độ cao | `0.5s` | `10` | `5s` |
| Tải lên qua mạng chậm / 4G | `2.0s` | `30` | `60s` |

---

## 5. So Sánh Với `time.sleep()` & Ứng Dụng CCBA

| Tiêu chí | `time.sleep(N)` | `is_file_stable()` |
| :--- | :--- | :--- |
| Tính đúng đắn | Giá trị `N` tùy tiện | Dựa trên kích thước thực tế trên đĩa |
| Hiệu năng | Luôn chờ hết `N` giây | Trả về ngay khi ổn định |
| Tệp lớn | Dễ đọc tệp chưa tải xong | Co giãn theo thời gian đồng bộ thật |
| Độ tin cậy | Fail âm thầm | Log rõ ràng và trả `False` khi timeout |

Áp dụng cho mọi service nhận tệp từ đám mây hoặc thư mục đồng bộ như `ccba-ai-pdf-preprocessor`, `ccba-ai-qc` batch orchestrator, và mọi worker dùng `watchdog`.
