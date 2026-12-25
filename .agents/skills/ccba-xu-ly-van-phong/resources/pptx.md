# Kỹ năng PPTX — PowerPoint

Hướng dẫn đọc, tạo và kiểm tra slide.

---

## Đọc nội dung

```bash
python -m markitdown presentation.pptx     # Text extraction
python .agents/skills/ccba-xu-ly-van-phong/scripts/office/unpack.py presentation.pptx unpacked/  # Raw XML
```

---

## Tạo slide

| Tình huống | Dùng |
|---|---|
| Báo cáo điều hành / Hội nghị / Lãnh đạo (Windows) | **Preset A — `ccba_ooxml.pptx` Native** (`add_executive_chrome`, `add_native_chart`, `append_ooxml_bullet`, `add_tricolor_slogan`, `add_browser_showcase_frame`, `add_photo_gallery_grid`) |
| Thuyết trình nhanh từ Markdown | **Preset B — `ccba_ooxml.pptx.DeckBuilder`** (Swiss Brand v3.4) |
| Có template native editable (không phải PNG tĩnh) | Unpack → sửa XML → Pack (xem `office-xml.md`) |
| Môi trường Linux/Node có sẵn `pptxgenjs` | `pptxgenjs` (Node.js): `npm install -g pptxgenjs` |

> **Cảnh báo Template PNG tĩnh:** Nếu file mẫu chứa biểu đồ/thẻ số dạng ảnh PNG tĩnh (`0` native chart), **không** dùng `replace.py` — hãy tách logo & design tokens rồi dựng mới bằng `ccba_ooxml.pptx` native.

---

## Nguyên tắc thiết kế

- **Mỗi slide cần ít nhất 1 yếu tố thị giác** (image, chart, icon, shape). Slide chỉ text là điều không chấp nhận.
- **Chọn font pairing có cá tính**, không default Arial:

| Header | Body |
|---|---|
| Georgia | Calibri |
| Arial Black | Arial |
| Cambria | Calibri |
| Impact | Arial |

- **Cỡ chữ:** Title 36-44pt, section 20-24pt, body 14-16pt, caption 10-12pt.
- **Margin tối thiểu 0.5"**, gap giữa content blocks 0.3-0.5".
- **Không lặp layout** — vary columns, cards, callouts qua các slide.
- **KHÔNG dùng accent line dưới title** — dấu hiệu slide AI tạo.

---

## Layout options

- Two-column (text + illustration)
- Icon + text rows (icon trong circle màu)
- 2x2 / 2x3 grid
- Half-bleed image + content overlay
- Large stat callouts (số lớn 60-72pt + label nhỏ)
- Timeline / process flow

---

## QA bắt buộc

```python
from ccba_ooxml.pptx import audit_and_validate_pptx, export_slides_com_safe

# 1. Deterministic OOXML XSD + Geometry Overflow/Overlap Gate
report = audit_and_validate_pptx("output.pptx")
assert report.passed, (report.schema_issues, report.inventory_issues)

# 2. Windows PowerPoint COM Visual Export (tự mở bản copy tạm tránh cache PowerPoint)
pngs = export_slides_com_safe("output.pptx", "qa_pngs/")
```

*(Trên Linux/máy có LibreOffice + Poppler có thể dùng `soffice.py --headless --convert-to pdf` + `pdftoppm -jpeg -r 150`.)*

Kiểm tra trực quan: overlap, text overflow, nhãn số biểu đồ (`data_labels.show_value = True`), từ mồ côi 1 chữ, thanh bookmark trình duyệt chưa cắt, tương phản màu, placeholder ảnh trống trên mạch chính.

**Verification loop:** Audit nguồn → Align nhanh → Generate → `audit_and_validate_pptx` → Export PNG → Inspect → Fix → Re-verify. Không declare success trước khi `report.passed == True` và soi ảnh trực quan sạch 100%.

---

## Bảng màu

Xem `standards/color/slide-palettes.md` cho 10 bộ màu gợi ý.

---

## Dependencies

```
pip install "markitdown[pptx]" Pillow
npm install -g pptxgenjs
```
