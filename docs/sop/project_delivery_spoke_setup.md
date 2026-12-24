# 📘 SOP: Khởi Tạo & Vận Hành Project Delivery Spoke Trên OneDrive / SharePoint

> **Mã quy trình**: `CCBA-SOP-DELIVERY-001`  
> **Phiên bản**: Rev 1.0 (2026)  
> **Tham chiếu**: [CCBA-SOP-SYNC-001](hub_spoke_sync_runbook.md), [CCBA-GOV-SYNC-2026](../governance/hub_spoke_synchronization_and_multi_device_governance.md), [ADR 0041](../adr/0041-hub-spoke-ecosystem-taxonomy-and-archetypes.md), [ADR 0042](../adr/0042-tiered-ai-pre-submission-gate-and-tri-repo-sync.md), [ADR 0043](../adr/0043-idop-active-dev-resilience-and-fallback.md), [ADR 0044](../adr/0044-spoke-hub-package-bootstrap-standard.md)

## 1. Mục Đích & Phạm Vi Áp Dụng

Quy trình thao tác chuẩn (SOP) này hướng dẫn chi tiết các bước thiết lập, cấu hình và vận hành một **Project Delivery Spoke** (Không gian làm việc dự án tư vấn / thẩm tra / kiểm định) trên môi trường thư mục đồng bộ đám mây OneDrive của CCBA.

### 🏛️ Các Nguyên Tắc Bất Biến (Core Invariants):
1. **Không Sử Dụng Git Remote**: Dự án tư vấn sản xuất hồ sơ thực tế chứa các tệp nhạy cảm của khách hàng và các tệp đồ họa dung lượng lớn (Revit `.rvt`, AutoCAD `.dwg`, PDF scan). Tuyệt đối **không** tạo kho Git remote công khai hoặc đẩy lên GitHub.
2. **Đồng Bộ Xuôi 1 Chiều (Downstream Sync)**: Spoke dự án kế thừa 100% Kỹ năng (`.agents/skills/`) từ Central Hub (`ccba-agent-platform`) thông qua công cụ đồng bộ cục bộ.
3. **Local-First IDOP Staging**: Toàn bộ biên bản, báo cáo thẩm tra và kết quả kiểm định được lưu tạm thời vào hàng đợi `.md/idop_staged/` trước khi đồng bộ lên hệ thống SharePoint Lists IDOP và CDE Master.

---

## 2. Quy Trình Khởi Tạo 4 Bước (4-Step Bootstrap Runbook)

```mermaid
graph TD
    S1["Bước 1: Tạo Thư Mục Dự Án<br/>(D:\OneDrive - IBST BIM\00 Works\...)"] --> S2["Bước 2: Khởi Tạo workspace_context.yaml<br/>(Sao chép từ template chuẩn)"]
    S2 --> S3["Bước 3: Chạy Lệnh Adopt Spoke<br/>(python scripts/adopt_spoke.py ...)"]
    S3 --> S4["Bước 4: Cấu Hình .env & AI Gateway<br/>(AI_GATEWAY_KEY=<YOUR_AI_GATEWAY_KEY>)"]
    S4 --> Complete["🎉 Sẵn Sàng Thực Thi AI Workflows"]
```

---

### 📂 BƯỚC 1: TẠO THƯ MỤC DỰ ÁN TRÊN ONEDRIVE

Tạo thư mục dự án theo cấu trúc **Golden Layout** tại ổ đĩa `D:\`:

```powershell
# Cấu trúc đặt tên chuẩn: YYYY-MM [Mã_Dự_Án] [Tên_Viết_Tắt]
$PROJECT_DIR = "D:\OneDrive - IBST BIM\00 Works\2026-04 DH Viet Nhat"
New-Item -ItemType Directory -Path $PROJECT_DIR -Force
cd $PROJECT_DIR
```

---

### 📄 BƯỚC 2: KHỞI TẠO CẤU HÌNH DỰ ÁN (`workspace_context.yaml`)

Tạo thư mục `.md` và sao chép tệp cấu hình mẫu từ Hub:

```powershell
New-Item -ItemType Directory -Path "$PROJECT_DIR\.md" -Force

# Sao chép template từ Hub sang Spoke (ưu tiên biến môi trường CCBA_HUB_PATH)
Copy-Item "$env:CCBA_HUB_PATH\templates\workspace_context.delivery.yaml" `
          -Destination "$PROJECT_DIR\.md\workspace_context.yaml"
```

Chỉnh sửa tệp `.md\workspace_context.yaml` để cập nhật thông tin thực tế:
- `project.name`: Tên thư mục dự án.
- `project.project_code`: Mã dự án theo IDOP (ví dụ `2026-04-DH-VIET-NHAT`).
- `project.type`: Chọn `Thẩm tra thiết kế` / `Kiểm định` / `Thiết kế` / `BIM`.
- `organizational_identity`: Cập nhật `owner_name`, `owner_email`, `department`, `seat_role`.
- `qc_governance.authorized_qc_level`: Thiết lập cấp thẩm tra tối đa (`LEVEL_2` đến `LEVEL_5`).

---

### 🔄 BƯỚC 3: ĐỒNG BỘ KỸ NĂNG TỪ HUB

Tại thư mục Hub, thực thi lệnh `adopt_spoke.py` để tự động sao chép các kỹ năng tương ứng với bundle của dự án:

```powershell
# Đứng tại thư mục Hub (thiết lập biến môi trường CCBA_HUB_PATH trước)
cd $env:CCBA_HUB_PATH

# Kích hoạt đồng bộ xuôi vào Spoke dự án
python scripts/adopt_spoke.py `
  --spoke "$PROJECT_DIR" `
  --archetype "project_delivery" `
  --type "Thẩm tra thiết kế" `
  --mode "consulting"
```

Lệnh này sẽ tự động:
1. Đọc tệp `.md/workspace_context.yaml`.
2. Khởi tạo cấu trúc `.agents/skills/` trong Spoke dự án.
3. Đồng bộ các kỹ năng thẩm tra chuyên dụng (`ccba-ai-qc-pccc-audit`, `ccba-completion-checklist`).
4. Cài đặt các hook bảo vệ và rào chắn an toàn dữ liệu.

---

### 🔑 BƯỚC 4: THIẾT LẬP KẾT NỐI AI GATEWAY (`.env`)

Tạo tệp `.env` tại thư mục gốc của Spoke dự án:

```env
AI_GATEWAY_URL=http://<AI_GATEWAY_HOST>:8090/v1
AI_GATEWAY_KEY=<YOUR_AI_GATEWAY_KEY>
# Chọn model theo ModelArchetype của ccba-ai (không ghi cứng model cũ)
AI_MODEL=qwen-local-primary
```

> [!NOTE]
> Khóa `AI_GATEWAY_KEY` thuộc Tier 2 (Project Delivery) được cấp phát tự động theo mã dự án và có quyền gọi các mô hình Deep Reasoning & Multimodal Vision Quad-view qua `ccba_ai.routing.choose_model()`.

---

## 3. Vận Hành & Thực Thi AI Skills Trong Dự Án

Sau khi hoàn tất khởi tạo, Kỹ sư mở thư mục dự án trong Antigravity IDE hoặc Visual Studio Code và có thể thực thi ngay các lệnh:

### 1. Thẩm Tra Chất Lượng Bản Vẽ PCCC (Quad-view Vision)
```text
/ccba-ai-qc-pccc-audit
```
*Tác dụng*: Tự động trích xuất bản vẽ CAD/PDF, chia 4 góc nhìn (Quad-view), đối chiếu với QCVN 06:2022/BXD và Sửa đổi 1:2023, xuất báo cáo thẩm tra Markdown và bảng tổng hợp lỗi.

### 2. Lập Danh Mục Hồ Sơ Hoàn Thành Công Trình & Khảo Sát Yêu Cầu
Kích hoạt `/ccba-completion-checklist` để lập danh mục hồ sơ nghiệm thu hoàn thành công trình (đối chiếu Luật PCCC & CNCH `55/2024/QH15` + NĐ `105/2025/NĐ-CP` cho phần PCCC, và Luật Xây dựng `135/2025/QH15` + NĐ `206/2026`, `207/2026`, `217/2026` cho phần xây dựng). Khi cần tạo bảng câu hỏi khảo sát bất đồng bộ, dùng `/ccba-grilling` kèm tài liệu tham chiếu `references/to-questionnaire.md`.

---

## 4. Đóng Gói & Bàn Giao Hồ Sơ Vào IDOP

Khi hoàn thành một mốc tiến độ hoặc có sản phẩm cần trình duyệt:

1. Agent hoặc Kỹ sư lưu sản phẩm cuối cùng vào thư mục bàn giao:
   ```text
   $PROJECT_DIR\.md\idop_staged\
   ```
2. Tệp tin sẽ tự động được gán nhãn biên nhận PGV (ví dụ `PGV-2026-08-014.json`).
3. Cầu nối `IDOPBridge` sẽ đẩy các bản ghi lên SharePoint Lists IDOP của CCBA khi có kết nối mạng.

---

## 5. Bảo Trì & Cập Nhật Kỹ Năng Mới Từ Hub

Khi Hub có thêm các quy trình kiểm tra hoặc tiêu chuẩn mới, PM dự án chỉ cần chạy lệnh cập nhật:

```powershell
cd $env:CCBA_HUB_PATH
python scripts/sync_spoke.py --spoke "D:\OneDrive - IBST BIM\00 Works\2026-04 DH Viet Nhat" --apply
```

Lệnh cập nhật sẽ giữ nguyên toàn bộ dữ liệu dự án hiện có và chỉ cập nhật các kỹ năng (skills) của hệ thống.
