---
proposal_id: "2026-12-25_pptx-executive-preset-and-qa-pipeline"
type: "tool"
name: "pptx-executive-preset-and-qa-pipeline"
status: "open"
priority: "Cao"
related_issue: "#1166"
proposed_by_project: "300 Bao cao hoat dong TT BIM"
proposed_by_archetype: "knowledge_corpus"
proposed_date: "2026-12-25"
applies_to: ["Phần mềm", "Thẩm tra thiết kế", "Thiết kế", "Kiểm định", "BIM", "Tác vụ Admin"]
---

# Proposal: Chuẩn Hóa Preset CCBA Executive / Town Hall & Pipeline QA Tất Định Cho `ccba-ooxml` / `ccba-pptx`

## 1. Bối cảnh & Vấn đề thực tế
Trong quá trình xây dựng bài trình bày Báo cáo Tổng kết năm 2026 của Trung tâm BIM (22 slides native editable), thực tế triển khai trên Windows bộc lộ 5 khoảng trống trong hệ skill `ccba-pptx` / `ccba-xu-ly-van-phong` và gói `packages/ccba-ooxml`:
1. `ccba-pptx` chỉ hướng dẫn `html2pptx` (phụ thuộc Node `pptxgenjs`/`playwright`/`sharp` + LibreOffice + Poppler) hoặc `unpack/replace.py` (thất bại khi file mẫu chứa biểu đồ PNG tĩnh), thiếu đường chạy Windows native `python-pptx` + `ccba_ooxml`.
2. Thiếu cổng kiểm toán số học tài liệu nguồn và cổng chốt nhanh quyết định (Adaptive Gate 3–5 câu) trước khi sinh `.pptx`.
3. `python-pptx` có bẫy ẩn nhãn số biểu đồ nếu thiếu `data_labels.show_value = True`; tách textbox cho bullet gây chồng chữ dọc; mở thẳng file `.pptx` đang mở qua PowerPoint COM trả về ảnh cache cũ.
4. `standards/color/pptx-palettes.md` chưa khai báo bộ màu **CCBA Executive / Town Hall** và **CCBA Brand v3.4** (nhất là slogan 3 màu `SMARTER #363883 · FASTER #DA251C · BETTER #0093DD`).
5. Thiếu 06 rào chắn chuẩn hóa (zero blank photo boxes trên mạch chính, cắt sạch thanh trình duyệt cá nhân & cấm credentials, chuẩn cấp hành chính `tham mưu` dừng ở Lãnh đạo Viện cho báo cáo CCBA).

## 2. Giải pháp Đề xuất (2 Lớp — Điểm rơi 4 + 5 theo ADR-0045/0057)
- **Lớp 1 (Deep Seam Helpers + Unit Tests trong `packages/ccba-ooxml`):**
  - Thêm `ccba_ooxml/pptx/executive.py`: Preset `CCBA Executive / Town Hall` song song với `CCBA Swiss v3.4` (`DeckBuilder`), gồm `add_executive_chrome`, `append_ooxml_bullet`, `add_native_chart` (cưỡng chế `data_labels.show_value = True`), `add_tricolor_slogan`, `crop_browser_screenshot`, `add_browser_showcase_frame`, `add_photo_gallery_grid`.
  - Thêm `ccba_ooxml/pptx/qa.py`: `PPTXQAReport`, `audit_and_validate_pptx()` (gộp `OOXMLValidator` + `extract_text_inventory(issues_only=True)`), và `export_slides_com_safe()` (luôn copy sang file tạm tránh cache PowerPoint COM).
  - Xuất khẩu qua Domain Facade `ccba_ooxml.pptx.__init__` (giữ nguyên Core Kernel).
  - Bổ sung unit tests tại `packages/ccba-ooxml/tests/test_pptx_executive_and_qa.py`.
- **Lớp 2 (Skills & Standards):**
  - Nâng cấp `.agents/skills/ccba-pptx/SKILL.md` (v1.2.0) với Quy trình 6 Pha Adaptive, 02 Preset chính thức và 06 Rào chắn bắt buộc.
  - Cập nhật `.agents/skills/ccba-xu-ly-van-phong/resources/pptx.md`, `standards/color/pptx-palettes.md`, `standards/structure/pptx-structure.md`.

## 3. Kiểm chứng
- `pytest packages/ccba-ooxml/tests`
- `ruff check` & `ruff format --check` trên `packages/ccba-ooxml`
- `python scripts/governance/compile_catalog.py`
- `python scripts/governance/compile_skills_docs.py --write`
- `python scripts/validate_skills.py --enforce-gpi`
- `python scripts/governance/check_spoke_leakage.py`
- `python -m ccba_harness verify-patch --preset code`
