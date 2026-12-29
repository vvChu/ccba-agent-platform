---
name: ccba-completion-checklist
description: Tạo và duy trì Danh Mục Hồ Sơ Hoàn Thành Công Trình theo VBPL hiện hành.
  Hỗ trợ xuất Markdown và Word (.docx).
applies_to:
- Thẩm tra thiết kế
- Thiết kế
bundle: _consulting
scope: universal
posture: compose-existing
seam_ids:
  - ooxml_processor.v1
  - legal_rag.v1
tier: kernel
command: /ccba-completion-checklist
metadata:
  version: "1.2.0"
  author: "CCBA Hub"
gpi:
  s: 3.0
  k: 2.0
  a: 4.0
  p: 1.0
triggers:
- hồ sơ hoàn thành
- HSHT
- completion
- checklist
- danh mục hồ sơ
- nghiệm thu
- hoàn công
---
# Completion Checklist Generator

Skill hỗ trợ tạo và duy trì **Danh Mục Hồ Sơ Hoàn Thành Công Trình** (Construction Completion Document Checklist) theo quy định VBPL hiện hành, phục vụ kỹ sư giám sát tại CCBA.

---

## When to Use

- Cần **tạo checklist hồ sơ hoàn thành** cho một dự án/công trình cụ thể
- Cần **cập nhật checklist** khi VBPL thay đổi (kết hợp với skill `legal-document-tracker`)
- Cần **tài liệu tập huấn** cho kỹ sư giám sát về hồ sơ hoàn thành
- Cần **kiểm tra tính đầy đủ** của bộ hồ sơ hoàn thành một công trình
- User nói: "danh mục hồ sơ hoàn thành", "checklist", "hồ sơ nghiệm thu", "completion documents"

## Key Files

| File | Mô tả |
|------|--------|
| `resources/checklist_master.yaml` | Danh mục hồ sơ master — Khung hạng mục hồ sơ hoàn thành |
| `resources/checklist_by_project.md` | Template checklist theo loại công trình |
| `resources/training_handout.md` | Template tài liệu tập huấn cho kỹ sư giám sát |

## How to Use

### 1. Tạo Checklist cho dự án cụ thể

1. Đọc `resources/checklist_master.yaml` để nắm khung cấu trúc master
2. Hỏi user các thông tin dự án (theo chuẩn Ngôn ngữ Chung Ba Bề Mặt — Quyết định 1812/QĐ-BXD & CCBA WAY):
   - Tên dự án / công trình (`tenDuAn` / `tenCongTrinh`) và Mã định danh (`maThongTin` 13 số cho dự án tại `II_A_DA` hoặc 13/15 số cho công trình tại `II_B_CT_TD`..`II_D_CT_GPXD` nếu có)
   - Nguồn vốn đầu tư (`nguonVonDauTu`: `VONDAUTUCONG - Vốn đầu tư công`, `VONNHANUOC - Vốn nhà nước ngoài đầu tư công`, `PPP - Dự án PPP`, `KHAC - Vốn khác`, `HONHOP - Vốn hỗn hợp`)
   - Kịch bản thủ tục công trình (`II_B_CT_TD` Công trình xây dựng yêu cầu thẩm định thiết kế xây dựng triển khai sau thiết kế cơ sở tại cơ quan chuyên môn về xây dựng / `II_C_CT_GPXD` Công trình xây dựng không yêu cầu thẩm định thiết kế xây dựng triển khai sau thiết kế cơ sở tại cơ quan chuyên môn về xây dựng, chỉ yêu cầu cấp giấy phép xây dựng / `II_D_CT_GPXD` Công trình xây dựng không yêu cầu lập dự án đầu tư xây dựng, chỉ yêu cầu cấp giấy phép xây dựng)
   - Loại công trình (`loaiCongTrinh`: `1- Công trình dân dụng`, `2- Công trình công nghiệp`, `3- Công trình hạ tầng kỹ thuật`, `4- Công trình giao thông`, `5- Công trình nông nghiệp phát triển nông thôn`)
   - Cấp công trình (`capCongTrinh`: `DACBIET - Cấp đặc biệt`, `I - Cấp I`, `II - Cấp II`, `III - Cấp III`, `IV - Cấp IV`) và Địa điểm 2 cấp (`maTinh` Tỉnh/TP 2 số - `maXa` Phường/Xã/Đặc khu 5 số theo QĐ 19/2025/QĐ-TTg)
   - Chủ đầu tư (`tenChuDauTu`) và Phân tầng chức danh chủ trì (`vaiTroChuTri` mã `1..9` theo Mục II.C.11 Quyết định 1812/QĐ-BXD: `1- Chủ nhiệm lập quy hoạch`, `3- Chủ nhiệm khảo sát xây dựng`, `4- Chủ nhiệm thiết kế`, `6- Chủ nhiệm thẩm tra thiết kế`, `8- Giám sát trưởng của đơn vị giám sát`, `9- Chỉ huy trưởng của nhà thầu thi công xây dựng công trình`; đối chiếu với 3 tầng PGV QCTK 2815: `CHU_TRI_HOP_DONG_PM`, Chủ nhiệm theo hoạt động XD, và `CHU_TRI_BO_MON`)
3. Tra cứu biểu mẫu nghiệm thu / báo cáo hoàn thành / danh mục HSHT nguyên tử chuẩn **OKF v2.5** qua MCP `ccba-legal-rag` (ưu tiên trong IDE, tránh đọc tràn toàn văn Nghị định):
   - Gọi `validate_legal_citation("207/2026/NĐ-CP")` / `validate_legal_citation("217/2026/NĐ-CP")` xác nhận `ACTIVE` (`RULE-3.1`).
   - Gọi `list_bundle_assets(doc_id="nghi_dinh_207_2026_nd_cp")` (hoặc `"nghi_dinh_217_2026_nd_cp"`) duyệt nhanh danh mục `templates` kèm số trang PDF.
   - Gọi `get_legal_template(doc_id, template_id)` lấy nguyên văn biểu mẫu ASCII sạch kèm `referenced_by_clauses`, ví dụ:
     - `get_legal_template("nghi_dinh_207_2026_nd_cp", "phu_luc_vii_danh_muc_ho_so_hoan_thanh_cong_trinh")` (Phụ lục VII, tr. 80–83, dẫn chiếu `dieu-11-khoan-1`, `dieu-28-khoan-1`).
     - `get_legal_template("nghi_dinh_207_2026_nd_cp", "phu_luc_vi_bao_cao_hoan_thanh_thi_cong_xay_dung_hang")` (Phụ lục VI, tr. 79–80, dẫn chiếu `dieu-27-khoan-4`).
     - `get_legal_template("nghi_dinh_217_2026_nd_cp", "phu_luc_i_mau_02_bao_cao_ket_qua_tham_tra_thiet_ke_xay_dung")` (Phụ lục I Mẫu số 02, tr. 74–75).
   - *Fallback headless / Python:* Tra cứu biểu mẫu và bản đồ gói qua Python `LegalKnowledgeEngine().list_bundle_assets(doc_id)` / `.get_template(doc_id, template_id)`. CLI `python -m ccba_legal` chỉ hỗ trợ `query` và `get-clause` (không có lệnh CLI `get-template`).
4. Đọc template `resources/checklist_by_project.md`
5. Tạo checklist phù hợp, bỏ các mục không áp dụng (đánh dấu N/A)
6. Xuất ra Markdown (và Docx khi phát hành qua `ccba_ooxml:DocxDocument`)
   - **Tiêu chí hoàn thành:** Đã tạo tệp checklist Markdown đầy đủ theo thông tin dự án và vượt qua cổng kiểm định máy tính:
     ```bash
     python -m ccba_harness verify-patch --preset doc --target <tệp_markdown_checklist> --min-bytes 500
     ```
     Lệnh kiểm định trả về **Exit Code 0**. Theo quy tắc Khóa Cứng (ADR-0058): Cấm tuyệt đối Agent tuyên bố hoàn tất nếu tệp chưa được ghi ra đĩa hoặc rỗng.

### 2. Cập nhật khi VBPL thay đổi

1. Tra cứu đối soát qua Seam `python -m ccba_legal query` và `ccba_legal.registry` theo đúng nguyên tắc kiểm định SSOT tại Mục 5.
   - Nếu không có văn bản thay thế mới: Sử dụng khung hạng mục tĩnh (`checklist_master.yaml`) kết hợp đối chiếu căn cứ pháp lý hiện hành.
   - Nếu có văn bản thay thế đạt trạng thái `ACTIVE`: Cập nhật lại khung master theo quy định mới nhất.
2. So sánh nội dung Phụ lục hồ sơ hoàn thành cũ vs mới
3. Cập nhật `checklist_master.yaml`:
   - Thêm mục mới
   - Sửa đổi mục hiện có
   - Đánh dấu mục bãi bỏ
4. Ghi log thay đổi trong `changelog` section
   - **Tiêu chí hoàn thành:** Đã cập nhật file `checklist_master.yaml` và lưu vết thay đổi trong changelog.

### 3. Tạo tài liệu tập huấn

1. Đọc template `resources/training_handout.md`
2. Điền nội dung dựa trên checklist master
3. Thêm ví dụ thực tế và lưu ý từ kinh nghiệm CCBA
4. Xuất ra Markdown hoặc Word (.docx qua `ccba_ooxml:DocxDocument`) cho phát tay trong buổi seminar
   - **Tiêu chí hoàn thành:** Đã tạo tài liệu tập huấn hoàn chỉnh dạng Markdown/Word sẵn sàng phát hành.

## Legal Basis & Verification

Mọi căn cứ pháp lý của checklist bắt buộc phải được đối soát động qua Seam `python -m ccba_legal query` hoặc `ccba_legal.registry` theo đúng nguyên tắc SSOT tại Mục 5 (trạng thái `ACTIVE`, không bị thay thế). Tuyệt đối không suy đoán hiệu lực từ danh mục tĩnh.

## Output Formats

- **Markdown** (.md) — Cho review và lưu trữ trong knowledge base.
- **Word** (.docx) — Cho in ấn và phát hành chính thức, sử dụng Deep Seam `ooxml_processor.v1` (`DocxDocument`).

## Dependencies

- Seam `ooxml_processor.v1` (`packages/ccba-ooxml`)
- Seam `legal_rag.v1` (`ccba-legal-rag` MCP / `LegalKnowledgeEngine`)
- `pyyaml` (cho đọc YAML)
- Skill `ccba-legal-document-tracker` / CLI `ccba_legal query` (cho cập nhật theo VBPL)

---

## 5. Rào Chắn Điểm Liệt & Cập Nhật Hiệu Lực Văn Bản (Hard Floor Invariant)
* **TUYỆT ĐỐI KHÔNG** trích dẫn các văn bản quy phạm pháp luật đã hết hiệu lực thi hành hoặc bị thay thế.
* Mọi văn bản trích dẫn bắt buộc phải được đối soát qua lệnh SSOT `python -m ccba_legal query` hoặc thư viện `ccba_legal.registry`, đảm bảo đạt trạng thái hiệu lực chuẩn hóa `ACTIVE` (bao gồm `current`/`active` qua hàm `normalize_doc_status`) và không bị thay thế bởi văn bản khác (các trường bị thay thế `superseded_by`, `replaced_by`, `replaced_by_docs` trống và mã văn bản không nằm trong danh sách thay thế của bất kỳ văn bản kế nhiệm nào). Các văn bản kế nhiệm sở hữu quan hệ thay thế (`supersedes`, `replaces`, `replaced_docs`, `relations.*`) đối với văn bản cũ vẫn hoàn toàn hợp lệ để trích dẫn.
* Mọi vi phạm trích dẫn văn bản hết hiệu lực sẽ bị đánh rớt ngay lập tức (Hard Floor Fail-Fast: 0.0%).
