# Cấu trúc Trình chiếu (PPTX Structure)

Quy chuẩn bố cục, phân cấp nội dung, layout cho file PowerPoint.

---

## Kiến trúc slide deck chuẩn

| Vị trí | Loại slide | Nội dung |
|---|---|---|
| Slide 1 | Title | Tiêu đề + phụ đề + logo |
| Slide 2 | Agenda / Outline | Mục lục nội dung |
| Slides 3-N | Content | Nội dung chính |
| Slide N+1 | Summary / Key Takeaways | Tóm tắt 3-5 điểm chính |
| Slide cuối | Thank you / CTA | Thông tin liên hệ |

---

## Nguyên tắc bố cục slide

### Quy tắc 1 — Không slide thuần text
Mỗi slide phải có **ít nhất 1 yếu tố thị giác**: ảnh, biểu đồ, icon, shape, hoặc số lớn.

### Quy tắc 2 — Cỡ chữ tối thiểu
| Vai trò | Size tối thiểu |
|---|---|
| Title slide | 36-44pt |
| Section header | 24-32pt |
| Content heading | 20-24pt |
| Body text | 14-16pt |
| Caption / source | 10-12pt |

### Quy tắc 3 — Margin & spacing
- Margin tối thiểu: 0.5 inch (1.27 cm) các cạnh
- Gap giữa content blocks: 0.3-0.5 inch

### Quy tắc 4 — Không lặp layout
Vary giữa các slide: two-column, icon grid, stat callout, half-bleed image...

---

## Layout patterns

| Pattern | Mô tả | Dùng cho |
|---|---|---|
| **Two-column** | Text trái + illustration phải | Giải thích concept |
| **Icon rows** | 3-4 icon trong circle + label | Liệt kê tính năng |
| **2×2 Grid** | 4 box ngang nhau | So sánh, phân loại |
| **Half-bleed image** | Ảnh chiếm 50% slide + text overlay | Storytelling, case study |
| **Stat callout** | Số lớn 60-72pt + label nhỏ dưới | KPI, metric nhấn mạnh |
| **Timeline / flow** | Mũi tên nối các bước | Quy trình, roadmap |
| **Quote slide** | Text lớn italic + attribution | Trích dẫn ấn tượng |

---

## Font pairing

Không default Arial. Chọn cặp font có cá tính:

| Heading | Body | Tông |
|---|---|---|
| Georgia | Calibri | Classic formal |
| Arial Black | Arial | Bold modern |
| Cambria | Calibri | Warm professional |
| Impact | Arial | High energy |
| Montserrat | Open Sans | Tech startup |

---

## Phân cấp thông tin trên slide

| Cấp | Style | Ví dụ |
|---|---|---|
| Title | Bold, màu Primary, 24-32pt | "Kết quả Phase 1" |
| Subtitle | Regular, màu Secondary, 16-20pt | "Tháng 5/2026 — Viettel Construction" |
| Bullet | Regular, 14-16pt | "- Hoàn thành 95% mục tiêu" |
| Nhấn mạnh | Bold + màu Accent | "95%" |
| Source / note | Italic 10pt, góc dưới phải | "Nguồn: Báo cáo nội bộ Q1/2026" |

---

## Điều cấm & 06 Rào chắn Bắt buộc (CCBA PPTX Guardrails)

| Điều cấm / Rào chắn | Lý do & Cách tuân thủ |
|---|---|
| Không copy-paste bảng Word vào slide | Bể format, không editable — luôn dùng native PowerPoint table/chart |
| Không quên `data_labels.show_value = True` | Trong `python-pptx`, chỉ đặt `has_data_labels=True` sẽ khiến PowerPoint ẩn nhãn số; dùng `ccba_ooxml.pptx.add_native_chart()` |
| Không tách rời textbox cho từng bullet `•` | Gây chồng chữ dọc khi mở khác máy; gộp 1 `text_frame` + OOXML `<a:buChar>` (`append_ooxml_bullet`) |
| Không để khung chờ ảnh trống trên mạch chính | Mạch chính phải sẵn sàng trình chiếu ngay; gom các khung chờ ảnh sang Phụ lục lưới `3×2` (`add_photo_gallery_grid`) |
| Không giữ thanh bookmark cá nhân hay credentials | Cắt sạch thanh trình duyệt bằng `crop_browser_screenshot()`; tuyệt đối cấm ghi user/password lên slide hoặc script |
| Tuân thủ cấp hành chính (khi báo cáo mang danh CCBA) | Công tác **tham mưu** dừng ở cấp **Lãnh đạo Viện** (`IBST`), không viết trực tiếp "tham mưu Lãnh đạo Bộ" |
| Không quá 6 bullet trên 1 slide / tránh từ mồ côi | Quá tải thông tin & gây mất cân đối thị giác; phải soi kiểm qua Visual QA |

---

## Bảng màu
Xem `standards/color/slide-palettes.md` cho 10 bộ màu gợi ý.

<!-- NDT-0904004920 -->
