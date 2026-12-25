---
name: ccba-pptx
description: Công cụ tạo và chỉnh sửa file trình chiếu PowerPoint (.pptx) nâng cao
  bằng HTML conversion hoặc OOXML.
role: sub_skill
master_skill: ccba-xu-ly-van-phong
disable-model-invocation: true
user-invocable: true
command: /ccba-pptx
when_to_use: Invoke for presentation deck creation, edits, or extraction.
category: multimedia
gpi:
  s: 3.0
  k: 2.0
  a: 1.0
  p: 1.0
keywords:
- ccba-pptx
- powerpoint
- slides
- office
license: Proprietary. LICENSE.txt has complete terms
metadata:
  author: CCBA
  version: 1.2.0
bundle: _consulting
scope: universal
posture: seam-exempt
tier: kernel
triggers:
- ccba-pptx
- powerpoint
- slides
- office
- slide
- create slide
- html2pptx
- slide layout
---
# PPTX creation, editing, and analysis

## Overview

A user may ask you to create, edit, or analyze the contents of a .pptx file. A .pptx file is essentially a ZIP archive containing XML files and other resources that you can read or edit. You have different tools and workflows available for different tasks.

---

## Reading and analyzing content

### Text extraction
If you just need to read the text contents of a presentation, you should convert the document to markdown:

```bash
# Convert document to markdown
python -m markitdown path-to-file.pptx
```

### Raw XML access
You need raw XML access for: comments, speaker notes, slide layouts, animations, design elements, and complex formatting. For any of these features, you'll need to unpack a presentation and read its raw XML contents.

#### Unpacking a file
`python -m ccba_ooxml unpack <office_file> <output_dir>`

**Note**: Unpacking is provided by the `ccba-ooxml` package via `python -m ccba_ooxml unpack`.

#### Key file structures
* `ppt/presentation.xml` - Main presentation metadata and slide references
* `ppt/slides/slide{N}.xml` - Individual slide contents (slide1.xml, slide2.xml, etc.)
* `ppt/notesSlides/notesSlide{N}.xml` - Speaker notes for each slide
* `ppt/comments/modernComment_*.xml` - Comments for specific slides
* `ppt/slideLayouts/` - Layout templates for slides
* `ppt/slideMasters/` - Master slide templates
* `ppt/theme/` - Theme and styling information
* `ppt/media/` - Images and other media files

#### Typography and color extraction
**When given an example design to emulate**: Always analyze the presentation's typography and colors first using the methods below:
1. **Read theme file**: Check `ppt/theme/theme1.xml` for colors (`<a:clrScheme>`) and fonts (`<a:fontScheme>`)
2. **Sample slide content**: Examine `ppt/slides/slide1.xml` for actual font usage (`<a:rPr>`) and colors
3. **Search for patterns**: Use Select-String (PowerShell) or git grep to find color (`<a:solidFill>`, `<a:srgbClr>`) and font references across all XML files

## Creating a new PowerPoint presentation **without a template** (or from content docs)

Choose the engine by host environment and deck purpose:
- **Path A — Windows Native `python-pptx` + `ccba_ooxml.pptx` (Recommended Default on Windows / Executive Decks):** Zero Node/LibreOffice dependency; supports **02 Official Presets** — **Preset A: CCBA Executive / Town Hall** (`add_executive_chrome`, `add_native_chart`, `append_ooxml_bullet`, `add_tricolor_slogan`, `add_browser_showcase_frame`, `add_photo_gallery_grid`) for annual reports/leadership conferences, and **Preset B: CCBA Swiss v3.4** (`DeckBuilder` / `CCBAPresentationTheme`) for fast Markdown decks.
- **Path B — `html2pptx` (Node.js + Playwright + PptxGenJS):** Use only when the host has `pptxgenjs`, `playwright`, `sharp`, `soffice`, and `pdftoppm` installed.
- **Template Warning:** Never run `unpack/replace.py` on a reference `.pptx` whose charts/cards are raster PNGs (`0` native charts); instead extract its logo/design tokens and rebuild natively via **Path A**.

### Standard 6-Phase Adaptive Workflow (Path A — Native `ccba_ooxml.pptx`)

1. **Phase 1 — Source Audit & Reference Autopsy (Automatic):** Verify arithmetic totals, rounding, years, and duplicates across all source tables/documents; inspect any reference `.pptx` for dimensions, colors, fonts, logo asset, and static PNG traps.
   **Completion Criterion:** Toàn bộ sai lệch số học/lỗi năm/mục trùng trong tài liệu nguồn và cấu trúc mẫu tham chiếu được liệt kê rõ ràng trước khi dựng slide.
2. **Phase 2 — Adaptive Alignment Gate (3–5 Quick Decisions):** Before generating `.pptx`, ask 3–5 concise questions covering audience & duration, resolution of any source data discrepancies, tone for sensitive/limitation slides, photo/appendix strategy, and Speaker Notes (skip only if the user explicitly requests a straight build).
   **Completion Criterion:** Các quyết định cốt lõi về khán giả, số liệu chốt và sắc thái nội dung được người dùng xác nhận hoặc ủy quyền mặc định.
3. **Phase 3 — 06 Mandatory Brand, Security & Governance Guardrails:**
   - **CCBA Brand v3.4 & Typography:** Use `Segoe UI` (`Regular / Semibold / Black`) for zero-drift Vietnamese rendering on Windows; render the tri-color slogan **`SMARTER` (`#363883`) · `FASTER` (`#DA251C`) · `BETTER` (`#0093DD`)** via `add_tricolor_slogan()`.
   - **Native Charts (`show_value=True`) & OOXML Bullets:** Always use `add_native_chart()` (which enforces `data_labels.show_value = True` so PowerPoint displays bar/column numbers) and `append_ooxml_bullet()` (`<a:buChar>`, single `text_frame` per card to prevent vertical overlap).
   - **Zero Blank Photo Boxes on Main Slides:** Never leave empty dashed photo placeholders on main presentation slides unless explicitly requested; move waiting image slots to an Appendix `3×2` gallery via `add_photo_gallery_grid()`.
   - **Screenshot Hygiene & Zero Credentials:** Strip personal browser tabs/bookmarks via `crop_browser_screenshot()` and wrap in `add_browser_showcase_frame()`; NEVER embed usernames, passwords, or secrets in slides, scripts, or blueprints.
   - **CCBA Institutional Hierarchy (Auto-active for CCBA/IBST decks):** Keep advisory phrasing (`tham mưu`) strictly at Institute Leadership (`Lãnh đạo Viện`), never directly advising Ministry Leadership.
   - **Safe File Saving:** Always save through `ccba_ooxml.pptx.deck_builder._save_presentation_safe()` to handle OneDrive/PowerPoint file locks gracefully.
   **Completion Criterion:** Script dựng slide áp dụng đầy đủ 06 rào chắn và không chứa thông tin nhạy cảm hay khung ảnh trống trên mạch chính.
4. **Phase 4 — Native Build & Speaker Notes:** Generate the `.pptx` with 100% native editable charts/tables and concise Speaker Notes per slide.
   **Completion Criterion:** File `.pptx` được sinh thành công và mở hợp lệ bằng `python-pptx`.
5. **Phase 5 — Deterministic `ccba_ooxml` QA Gate:** Run `audit_and_validate_pptx(out_path)` (unifying `OOXMLValidator` + `extract_text_inventory(issues_only=True)`). Fix every error until `ooxml_valid == True` and `inventory_issue_count == 0`.
   **Completion Criterion:** `PPTXQAReport.passed == True` (`0` lỗi XSD/relationships và `0` lỗi overflow/overlap/manual bullet).
6. **Phase 6 — Visual QA Loop (Windows COM Temp-Copy Export):** Export slide PNGs via `export_slides_com_safe()` (opens an isolated temp copy so PowerPoint never renders a stale cached version of an open deck) and visually inspect every slide for hidden chart labels, orphan single-word wraps, card bottom overflow, or misaligned bars; iterate until clean.
   **Completion Criterion:** Toàn bộ ảnh PNG xuất từ bản mới nhất được soi trực quan và xác nhận không còn lỗi hiển thị.

### Path B — Legacy `html2pptx` Workflow (Optional when Node/LibreOffice available)

1. **MANDATORY - READ ENTIRE FILE**: Read [`html2pptx.md`](references/html2pptx.md) completely from start to finish with no range limits before presentation creation.
   **Completion Criterion:** Việc đọc toàn bộ file `html2pptx.md` được ghi nhận rõ ràng trong nhật ký suy nghĩ (thought trace) của Agent.
2. Create HTML slides (`720pt × 405pt`), convert with [`html2pptx.js`](scripts/html2pptx.js), add PptxGenJS charts/tables, and run visual thumbnail QA via `python scripts/thumbnail.py`.
   **Completion Criterion:** File `.pptx` và lưới thumbnail được tạo thành công, xác nhận không có lỗi hiển thị.

## Editing an existing PowerPoint presentation

Use OOXML directly when modifying existing decks:
1. **MANDATORY - READ ENTIRE FILE**: Read [`ooxml.md`](references/ooxml.md) completely without range limits before editing.
   **Completion Criterion:** Việc đọc toàn bộ file `ooxml.md` được ghi nhận rõ ràng trong nhật ký suy nghĩ (thought trace) của Agent.
2. Unpack: `python -m ccba_ooxml unpack <office_file> <output_dir>`
   **Completion Criterion:** Thư mục `<output_dir>` được tạo và chứa các tệp tin XML của slide (ví dụ `ppt/slides/slide1.xml`).
3. Edit slide/related XML (`ppt/slides/slide{N}.xml`).
   **Completion Criterion:** Các sửa đổi XML được lưu lại thành công và đúng thẻ cú pháp OOXML.
4. Validate after every edit: `python -m ccba_ooxml validate <dir> --original <file>`
   **Completion Criterion:** Lệnh validate chạy thành công và không phát hiện lỗi cấu trúc XML.
5. Repack: `python -m ccba_ooxml pack <input_directory> <office_file>`
   **Completion Criterion:** File `.pptx` được đóng gói lại thành công từ thư mục tạm và không bị lỗi định dạng khi mở.

## Creating a new PowerPoint presentation **using a template**

### Workflow
1. Extract text (`python -m markitdown template.pptx > template-content.md`, read in full) and generate thumbnails (`python scripts/thumbnail.py template.pptx`).
   **Completion Criterion:** File văn bản `template-content.md` và tệp hình ảnh lưới thumbnail (`thumbnails.jpg`) được tạo thành công.
2. Visually analyze thumbnails and write a 0-indexed `template-inventory.md` listing every slide layout and image placeholder.
   **Completion Criterion:** File phân tích `template-inventory.md` được lưu trữ thành công và chứa đầy đủ danh mục slide 0-indexed.
3. Author `outline.md` with exact content-to-placeholder mapping (`1/2/3`-column layouts match exact item count; quote layouts only for real quotes; `template_mapping` indices within bounds).
   **Completion Criterion:** File dàn ý `outline.md` được tạo chứa bản đồ ánh xạ `template_mapping` hợp lệ (chỉ số nằm trong dải slides khả dụng).
4. Duplicate/reorder/delete slides via `python scripts/rearrange.py template.pptx working.pptx 0,34,34,50,52`.
   **Completion Criterion:** Lệnh rearrange tạo ra file `working.pptx` thành công với số slide và thứ tự khớp với bản đồ ánh xạ.
5. Extract all shapes via `python scripts/inventory.py working.pptx text-inventory.json` and read the entire JSON file without range limits.
   **Completion Criterion:** File dữ liệu `text-inventory.json` được trích xuất thành công và chứa đầy đủ cấu trúc của slide đích.
6. Author `replacement-text.json` with valid `"paragraphs"` objects (any inventory shape without `"paragraphs"` is cleared; `"bullet": true` requires `"level": 0+` without literal bullet chars or `"alignment"` — schema details in `references/design_palettes_and_templates.md`).
   **Completion Criterion:** File cấu hình thay thế `replacement-text.json` được tạo thành công và chứa đúng định dạng `paragraphs`.
7. Apply and verify overflow/shape errors: `python scripts/replace.py working.pptx replacement-text.json output.pptx`.
   **Completion Criterion:** File `output.pptx` được ghi thành công, Agent chạy xác minh không có lỗi XML hay lỗi tràn ô (overflow).

## Thumbnails, Image Conversion & Dependencies

- **Thumbnails & Slide-to-Image:** `python scripts/thumbnail.py template.pptx [prefix] --cols 4` (3-6 cols) or `soffice --headless --convert-to pdf template.pptx && pdftoppm -jpeg -r 150 template.pdf slide`.
- **Code Style:** Write concise PPTX scripts without verbose variables or debug print noise.
- **Dependencies:** `markitdown[pptx]`, `pptxgenjs`, `playwright`, `react-icons`, `sharp`, `LibreOffice`, `Poppler` (`pdftoppm`), `defusedxml`.

## Progressive Disclosure & Reference Index (Level 3)

| Tệp Tham Chiếu | Ngữ Cảnh Triệu Hồi & Mục Đích Sử Dụng |
| :--- | :--- |
| `references/html2pptx.md` | Quy trình chuyển đổi HTML/CSS sang PPTX qua pptxgenjs và playwright |
| `references/ooxml.md` | Cấu trúc định dạng OpenXML (.pptx) và chỉnh sửa trực tiếp XML của slide |
| `references/design_palettes_and_templates.md` | Bộ 18 bảng màu thiết kế, chi tiết styling hình khối/chart, lược đồ `text-inventory.json` & `replacement-text.json`, và tùy chọn thumbnail/PDF |

---
*Tạo bởi CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng*
