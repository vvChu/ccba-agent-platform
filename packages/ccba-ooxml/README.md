# ccba-ooxml

Thư viện Deep Module xử lý, định dạng và thẩm tra cấu trúc OpenXML (`.docx`, `.pptx`, `.xlsx`) hoàn toàn offline.

## Cài đặt

```bash
pip install -e "packages/ccba-ooxml"
```

## Cấu trúc Public API (Wave 3)

Root `ccba_ooxml` được thu gọn về Core Kernel (`__all__`); các symbol chuyên sâu chuyển sang Domain Facades (`ccba_ooxml.docx`, `ccba_ooxml.tables`, `ccba_ooxml.pptx`, `ccba_ooxml.form_filler`, `ccba_ooxml.xlsx`, `ccba_ooxml.calc`, `ccba_ooxml.converter`). Các `_DEPRECATED_SHIMS` ở root có hạn sunset **`2027-06-30`**.

```python
from ccba_ooxml import pack_document, unpack_document, validate_document
from ccba_ooxml.calc import recalc_xlsx
```

## Tham chiếu & Kiểm thử

- **Danh sách Public Deep Seams & hợp đồng (SSOT):** [AGENTS.md](AGENTS.md)
- **Invariants:** `no_network=True`, `resolve_entities=False`, bảo vệ file mẫu bất biến (`TemplateProtectionError`), chuẩn Nghị định 30 & CCBA Brand v3.4.
- **Tests:** `pytest packages/ccba-ooxml/tests`
