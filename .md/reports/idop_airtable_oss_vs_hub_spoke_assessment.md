# Đánh giá tích hợp/thay thế IDOP bằng Airtable hoặc giải pháp mã nguồn mở & Hiệu quả mô hình kiến trúc Hub‑Spoke (CCBA WAY)

> **Metadata báo cáo**
> - **Ngày lập:** 2026-11-21
> - **Phạm vi:** `IDOP-CCBA-WAY`, `IBST_UNIFIED_ERP`, Hub (`ccba-agent-platform`)
> - **Phương pháp:** Đọc trực tiếp ADR-0041, ADR-0043, ADR-0060, `IDOP-CCBA-WAY/openspec/project.md`, `IBST_UNIFIED_ERP/README.md`, đối chiếu cấu trúc repo thực tế và thống kê `git log` 90 ngày tính từ `2026-08-21`.
> - **Ghi chú phương pháp đo:** Số liệu commit "quản trị/đồng bộ" (`governance/sync`) được lọc theo từ khóa trong tiêu đề commit (`sync`, `hub`, `governance`, `harness`, `guardrail`, `peer`, `grok`); đây là ước lượng thô, không phải phân loại chính xác từng commit.

---

## Kết luận nhanh

1. **Không nên thay IDOP (Microsoft 365) bằng Airtable hay một nền tảng mã nguồn mở tương đương vào lúc này.** Lợi ích thêm vào ít, trong khi chi phí chuyển đổi và rủi ro vận hành cao.
2. **Chỉ một hướng tích hợp đáng làm thử nghiệm nhỏ:** gắn NocoDB hoặc Teable lên PostgreSQL của `IBST_UNIFIED_ERP`, làm giao diện bảng cho người quản lý dữ liệu. Đây là tùy chọn, không bắt buộc.
3. **Mô hình Hub‑Spoke khả thi về kỹ thuật và đã ra kết quả thật.** Nhưng có 3 rủi ro cấu trúc quan trọng hơn chuyện chọn công cụ: chỉ một người duy trì toàn bộ hệ thống, chi phí quản trị và đồng bộ chiếm khoảng 1/3 công sức, và **chưa có quy ước dữ liệu nào thuộc hệ thống nào** giữa IDOP và ERP.

---

## 1. Hiện trạng IDOP (đọc từ repo)

| Hạng mục | Thực trạng | Nguồn |
|---|---|---|
| Nền tảng | SharePoint Online, Power Automate, Power BI, Teams (tenant `ibstbim`) | `README.md`, `openspec/project.md` |
| Mô hình dữ liệu | **62 SharePoint List, 710 cột, 21 bộ thuật ngữ**, 6 nhóm nghiệp vụ | `openspec/project.md` |
| Phân quyền | 15 vai trò (`ROLE_ID`) và 16 nhóm tài khoản Entra ID, chia 2 vùng (cổng nội bộ công khai / vùng vận hành bảo mật) | như trên |
| Tự động hóa | 5 luồng Power Automate (PA‑01..05) đang chạy; khoảng 71,8k dòng Python trong `tools/` | đếm thực tế |
| Lưu trữ file | OneDrive 5TB `ccba-storage` (iOPS/iCDE), không đính kèm file vào List | như trên |
| Tiến độ | P0 đến P8.10 đã xong | `openspec/project.md` |
| Hệ thống chạy song song | `IBST_UNIFIED_ERP` (PostgreSQL 16, FastAPI, Next.js) đã nạp 6.836 hợp đồng và 27.274 bút toán, có cầu nối PGV sang IDOP | `IBST_UNIFIED_ERP/README.md` |

---

## 2. So sánh: giữ, tích hợp hay thay thế?

| Phương án | Giá trị thêm | Độ phức tạp | Rủi ro | Hợp nguyên tắc KISS | Kết luận |
|---|---|---|---|---|---|
| **A. Giữ M365, gia cố thêm** | Đã có bản quyền M365 và Entra ID; tích hợp sẵn Teams/Outlook và luồng Trình ký | Thấp | Giới hạn của SharePoint List (ngưỡng 5.000 bản ghi mỗi view, liên kết quan hệ yếu, bị Graph API chặn lỗi 429) | ✅ | **Khuyến nghị** |
| **B. Thay bằng Airtable** | Giao diện đẹp hơn, Interface Designer | Cao: chuyển 62 List, viết lại 5 luồng, tài khoản đăng nhập riêng | Tính phí theo đầu người; dữ liệu của đơn vị sự nghiệp nằm trên cloud nước ngoài; phải trả gói Enterprise mới có SSO | ❌ | **Loại** |
| **C. Thay bằng mã nguồn mở tự vận hành** (Baserow, NocoBase, Teable) | Tự chủ dữ liệu, không phí theo đầu người | Rất cao: mất phần tích hợp SharePoint, Teams, OneDrive và Entra; phải tự lo đăng nhập, sao lưu, giám sát | Hạ tầng chỉ có 1 máy chủ (DGX Spark vốn dành cho AI) nên dễ sập toàn bộ; không có đội IT vận hành | ❌ | **Loại ở giai đoạn này** |
| **D. Kết hợp: thêm NocoDB hoặc Teable lên PostgreSQL của ERP** | Có giao diện bảng để làm sạch và đối chiếu dữ liệu mà không phải viết thêm màn hình Next.js | Thấp: 1 container, chỉ cần trỏ vào DB | Thêm một chỗ có thể ghi dữ liệu nếu không khóa ở chế độ chỉ đọc | ⚠️ | **Có thể thử nghiệm nhỏ, chỉ đọc** |

Một điểm cần nhớ khi so với Airtable: các tính năng tương đương đều đã có trong M365. Bảng tương đương Airtable Base là SharePoint List, Interface Designer tương đương HTML Cockpit/SPFx, Automations tương đương Power Automate. Lớp AI thì Hub đã có sẵn: `ccba-ai`, LiteLLM Gateway và Milvus. Đổi công cụ không giải được vấn đề nào hiện chưa giải được.

**Khi nào nên xem xét lại phương án C:**
- Có List sắp chạm ngưỡng 5.000 bản ghi mỗi view mà không đánh chỉ mục được.
- Hàng đợi lỗi của cầu nối M365 (DLQ) phải phát lại thường xuyên.
- Chi phí connector Premium của Power Automate tăng mạnh.
- Cần cổng cho khách hàng bên ngoài không có tài khoản M365.

---

## 3. Đánh giá mô hình Hub‑Spoke

### Bằng chứng về hiệu quả (đo thực tế trong 90 ngày)

| Repo | Commit | Commit về quản trị/đồng bộ | Commit `feat` |
|---|---|---|---|
| Hub `ccba-agent-platform` | 694 | 244 (**35%**) | 268 |
| `IDOP-CCBA-WAY` | 251 | 86 (**34%**) | 95 |
| `ccba-legal-knowledge` | 281 | 58 (21%) | 95 |
| `IBST_UNIFIED_ERP` | 19 | 8 (**42%**) | 7 |

*Cách đo: lọc theo từ khóa trong tiêu đề commit (sync, hub, governance, harness, guardrail, peer, grok). Đây là ước lượng thô, không phải phân loại chính xác.*

**Những gì đang hoạt động tốt:**
- **Phân vai rõ ràng** (ADR‑0041): tài liệu quy chế nội bộ CCBA không bị lẫn với kho pháp luật, mã dự án không bị lẫn với nền tảng.
- **Tái sử dụng thật:** cầu nối M365 (giới hạn tốc độ và hàng đợi lỗi), cơ chế xác thực hai chế độ DEV/PROD, kiểm tra CI phát hiện thay đổi schema (ADR‑0043), AI Gateway cấp khóa riêng cho từng Spoke.
- **Chịu được mất kết nối:** khi SharePoint bảo trì, dữ liệu được lưu tạm tại chỗ (`STAGED_LOCAL`) rồi đẩy lên sau, nên kỹ sư dự án không bị chặn việc.
- **Ra sản phẩm thật:** IDOP đã chạy tới P8.10, ERP đã nạp dữ liệu lịch sử đầy đủ.

### Rủi ro về khả thi (xếp theo mức độ)

1. **Chỉ một người duy trì.** 100% commit trong 90 ngày ở cả 3 repo đều của một người (`vvChu`/`vvc`, có AI hỗ trợ). ADR‑0060 thiết kế phân quyền cho `tta`, `tat`, `mtt`, nhưng chưa có commit nào từ các tài khoản này. Hệ thống có 67 ADR, 77 skill và khoảng 331k dòng Python ở Hub, khó chuyển giao cho người khác.
2. **Chi phí quản trị khoảng 1/3 công sức, và đồng bộ bằng cách chép file.** Ví dụ commit gần nhất của ERP: `chore(sync): sync _workspace_roots.py mypy fix from Hub`. Mỗi bản sửa ở Hub phải chép sang N Spoke, nên chi phí tăng theo số Spoke. Dùng Hub dưới dạng package có phiên bản (như `ccba-ai`, `ccba-harness`) bền hơn chép file.
3. **Thiếu quy ước dữ liệu nào thuộc hệ thống nào.** Hub‑Spoke đang quản trị *code, skill và tri thức*, nhưng chưa quản trị *dữ liệu nghiệp vụ*. Hợp đồng và phân bổ doanh thu hiện có ở cả SharePoint List (IDOP) lẫn PostgreSQL (ERP), nên dễ ghi hai nơi và lệch số. **Đây là rủi ro lớn hơn nhiều so với chuyện chọn Airtable hay NocoDB.**
4. **Tập trung hạ tầng vào một máy.** DGX Spark đang chạy cả LiteLLM, Milvus, Neo4j lẫn GitHub Actions runner của IDOP (`~/.actions-runner-idop-ccba-way`). Máy này dừng là CI và AI cùng dừng.
5. **Tên gọi không thống nhất.** ADR‑0060 đặt tên "4‑Hubs" nhưng liệt kê 5 Hub. IDOP vừa được gọi là Spoke (ADR‑0041) vừa là "Operations Hub" (ADR‑0060).

### Đánh giá chung

- **Về kỹ thuật:** khả thi cao, cơ chế chịu lỗi tốt, quy ước rõ ràng.
- **Về tổ chức:** độ bền thấp, cho tới khi có ít nhất người thứ hai đóng góp được mà không cần đọc hết 67 ADR.

---

## 4. Đề xuất bước tiếp theo

1. **Viết một ADR về quyền sở hữu dữ liệu:** bảng liệt kê từng thực thể (Hợp đồng, Dự án, Phân bổ, Hóa đơn, CDE) kèm hệ thống giữ bản gốc (M365 hay Postgres), chiều đồng bộ và khóa nối (`ContractId`, `ProjectCode`). Ưu tiên cao nhất.
2. **Giữ IDOP trên M365.** Loại Airtable khỏi danh sách cân nhắc. Ghi lại các dấu hiệu ở mục 2 để biết khi nào cần xem xét lại.
3. **Giảm chi phí đồng bộ:** chuyển các file đang chép (`_workspace_roots.py`, `conftest`, guardrail) thành package có phiên bản, Spoke chỉ cần nâng phiên bản.
4. **(Tùy chọn) Thử NocoDB ở chế độ chỉ đọc** trên PostgreSQL của ERP trong khoảng 1 ngày. Chỉ giữ lại nếu thực sự giảm được việc phải viết màn hình quản trị.
5. **Kiểm tra khả năng chuyển giao:** để một kỹ sư khác tự làm một task nhỏ trên IDOP và ghi lại các điểm vướng.

---

## Phụ lục: Tóm tắt nghiên cứu nền

### Phụ lục A. Tổng quan giải pháp của nền tảng Airtable

Airtable là nền tảng xây dựng ứng dụng vận hành nội bộ theo hướng Low-Code / No-Code tích hợp AI (AI-native App Platform), lấp khoảng trống giữa Spreadsheet truyền thống (thiếu toàn vẹn quan hệ, khó phân quyền), phần mềm đóng gói (quy trình cố định) và phần mềm tự phát triển (tốn chi phí, chậm thay đổi).

- **Kiến trúc 4 tầng:**
  1. **Data Layer:** Relational Base (`Linked Records`, `Lookup`, `Rollup`, `Formula`), Airtable Sync và **HyperDB** (gói Enterprise hỗ trợ hàng trăm triệu bản ghi).
  2. **Presentation Layer:** Views (Grid, Kanban, Gantt, Timeline, Calendar, Form), **Interface Designer** (tạo giao diện/dashboard phân quyền theo vai trò tách biệt khỏi bảng gốc) và **Portals** (mở truy cập có kiểm soát cho đối tác ngoài).
  3. **Logic & Automation:** Automations (`Trigger → Action`), JavaScript Scripting, REST API và Webhooks.
  4. **AI & Agentic Layer:** **Cobuilder** (sinh schema + giao diện từ ngôn ngữ tự nhiên), **AI Fields / Field Agents** và **Omni** (trích xuất dữ liệu tài liệu, phân loại, kết hợp logic điều kiện).
- **Giới hạn chính:** Tính phí theo từng user (seat-based), tính năng quy mô lớn nằm ở gói Enterprise, không có bản self-hosted (dữ liệu lưu hoàn toàn trên cloud của nhà cung cấp), không phù hợp thay thế Core Transactional DB / ERP.

### Phụ lục B. So sánh các giải pháp mã nguồn mở tương đương Airtable

| Tiêu chí | **NocoDB** | **Baserow** | **Teable** | **NocoBase** |
| :--- | :--- | :--- | :--- | :--- |
| **Định vị cốt lõi** | Lớp UI bảng tính gắn lên SQL DB sẵn có | Nền tảng No-Code trọn gói (giống Airtable nhất) | Spreadsheet-DB hiệu năng cao trên PostgreSQL | Nền tảng xây ứng dụng nghiệp vụ (ERP/CRM/PMO) |
| **CSDL hỗ trợ** | PostgreSQL, MySQL, MariaDB, SQLite, MSSQL | PostgreSQL (+ Redis cho real-time) | PostgreSQL-native | PostgreSQL, MySQL, MariaDB, SQLite |
| **Real-time Collab** | Hạn chế (thường cần reload) | Tốt (đồng bộ tức thì qua Redis) | Rất tốt (tối ưu cho grid lớn) | Theo cơ chế workflow / record-level |
| **Interface / App Builder** | Cơ bản (Views, Forms, Share) | Mạnh (**Application Builder** tích hợp sẵn) | Đang phát triển tốt (Views, Dashboard, App blocks) | Rất mạnh (tách biệt Data Model & UI Blocks theo vai trò) |
| **Giấy phép (License)** | **SUL 1.0** *(Source-available / Fair-code)* | **MIT** (Core) + Enterprise thương mại | **AGPL-3.0** (Core) / MIT (packages) | **Apache-2.0** (Core) + Plugin thương mại |
| **Gợi ý phù hợp** | Gắn UI bảng tính lên SQL DB sẵn có (không migrate) | Thay thế Airtable toàn diện theo mô hình OSS core | Xử lý grid lớn, tốc độ cao trên PostgreSQL & API | Xây hệ thống nghiệp vụ phức tạp, phân quyền sâu, mua đứt plugin |
