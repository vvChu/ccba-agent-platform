# ccba-pdf-prep

> Tối ưu hóa PDF cho AI Vision & LLM: đọc trang bằng PyMuPDF seams, phân đoạn, tiling bản vẽ và chia chunks.

## Cài đặt

```bash
pip install -e "packages/ccba-pdf-prep"
```

## Python API (Public Deep Seams)

```python
from pathlib import Path
from ccba_pdf_prep import (
    PDFDocumentReader,
    PDFProcessingPipeline,
    extract_pdf_page_texts,
    get_pdf_page_count,
)

pdf = Path("path/to/document.pdf")
page_count = get_pdf_page_count(pdf)
texts = extract_pdf_page_texts(pdf)

with PDFDocumentReader(pdf) as reader:
    first_page = reader[0]  # PDFPageView

result = PDFProcessingPipeline().process(pdf, Path("./out"))
```

> Lưu ý: Các lớp nội bộ (`PDFAnalyzer`, `VisionOptimizer`, ...) không phải public contract — luôn dùng các Public Deep Seams khai báo tại [AGENTS.md](AGENTS.md).

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams (SSOT):** [AGENTS.md](AGENTS.md)
- **Tests:** `pytest packages/ccba-pdf-prep/tests`
