# bigbim-vbpl-digest

> **Mô tả ngắn**: Tra cứu và tóm lược quy định pháp lý BIM Việt Nam (Luật 135/2025, NĐ 206/207/217/2026) và ISO 19650-1/2/3/5. Không dùng cho tư vấn, hợp nhất VBHN ngoài BIM/ISO 19650.

---

## 1. Action Header & Kích Hoạt Nhanh

### Cú pháp Lệnh (Slash Command)
```bash
/bigbim-vbpl-digest
```

### Đồng bộ sang Phân vùng Spoke
```bash
python "$CCBA_HUB_PATH/scripts/sync_spoke.py" --spoke . --sync-item bigbim-vbpl-digest --apply
```

### Thông Số & Huy Hiệu Kỹ Năng
| Thuộc tính | Chi tiết |
| :--- | :--- |
| **Cổng Điều Hướng (Portal)** | 📐 BIGBIM & Thẩm tra AI-QC |
| **Phân Tầng Kiến Trúc (Tier)** | `Tier 2B (Kernel)` |
| **Gói Bundle** | `_bim` |
| **Phương Thức Triệu Hồi** | Model-invoked (Tự động kích hoạt qua bối cảnh) |
| **Điểm Đánh Giá GPI (ADR-0057)** | `S=3.0 | K=2.0 | A=4.0 | P=1.0 (GPI: 18.00)` |

---

## 2. Mục Đích & Rào Chắn Bất Biến (Defining Constraints)

### Mục Đích Hoạt Động
Tra cứu và tóm lược quy định pháp lý BIM Việt Nam (Luật 135/2025, NĐ 206/207/217/2026) và ISO 19650-1/2/3/5. Không dùng cho tư vấn, hợp nhất VBHN ngoài BIM/ISO 19650.

Kỹ năng này hoạt động như một giao diện nhận thức chuẩn mực cho AI Agent và kỹ sư, đảm bảo tính tất định và khả năng tái lập trong toàn bộ vòng đời dự án.

### Rào Chắn Bất Biến (Platform Invariants)
1. **Bảo Vệ Ngân Sách Ngữ Cảnh (ADR-0030)**: Tệp `SKILL.md` của kỹ năng chỉ chứa hướng dẫn tác nghiệp cốt lõi, không chứa văn xuôi tiếp thị hay nội dung dư thừa gây tràn Context Window.
2. **Khóa Cứng Kỷ Luật Hoàn Thành (ADR-0058)**: Agent tuyệt đối không được báo cáo hoàn thành nhiệm vụ nếu bất kỳ lệnh kiểm thử tự động nào trả về mã lỗi khác 0 (`exit code != 0`).
3. **Cô Lập Vùng Ghi (Artifact Scope)**: Mọi tệp thành phẩm sinh ra phải nằm trong thư mục quy định của dự án, không làm ô nhiễm thư mục gốc (Project Root).
4. **Bảo Mật Bí Mật (Zero Secret Leaks)**: Tuyệt đối không hardcode API Keys, mật khẩu hoặc khóa chứng thực vào bất kỳ tệp tài liệu hay mã nguồn nào.

---

## 3. Khi Nào Sử Dụng & Kích Hoạt (Triggers)

### Từ Khóa Kích Hoạt (Triggers)
- `nghị định BIM`
- `điều khoản BIM`
- `ISO 19650`
- `luật xây dựng BIM`
- `pháp lý BIM`
- `quy định nộp BIM`
- `bắt buộc BIM`
- `Luật 135/2025`
- `NĐ 206/2026`
- `NĐ 207/2026`
- `NĐ 217/2026`
- `NĐ 175`

### Ngữ Cảnh Khuyến Nghị Triệu Hồi
- Khi cần thực thi nghiệp vụ liên quan trực tiếp đến vai trò: Tóm lược các nghị định, thông tư và tiêu chuẩn ISO 19650 cho BIM.
- Trong chuỗi phát triển khi nhận tín hiệu bàn giao từ: **Yêu cầu tra cứu quy chuẩn BIM Việt Nam**

### Khi Nào KHÔNG Nên Dùng (Anti-patterns)
- Không dùng nếu cần tư vấn định hướng ban đầu: hãy gọi `/ccba-ask`.
- Không tự ý sửa đổi thủ công định nghĩa kỹ năng nếu gặp lỗi: hãy dùng `/ccba-skill-repair`.

---

## 4. Vị Trí Trong Chuỗi Giá Trị (The Pipeline Trail)

Kỹ năng `bigbim-vbpl-digest` giữ vị trí then chốt trong chuỗi giá trị tích hợp của nền tảng:

```text
[ Yêu cầu tra cứu quy chuẩn BIM Việt Nam ]
          │
          ▼
    >>> [ bigbim-vbpl-digest ] <<<  (Tóm lược các nghị định, thông tư và tiêu chuẩn ISO 19650 cho BIM.)
          │
          ▼
[ Tư vấn thiết kế / Thẩm tra tuân thủ ]
```

- **Đầu vào (Upstream)**: Nhận bối cảnh từ `Yêu cầu tra cứu quy chuẩn BIM Việt Nam`.
- **Thực thi (In-flight)**: Áp dụng các quy tắc kỹ thuật và công cụ tự động hóa để sản sinh kết quả chuẩn mực.
- **Đầu ra & Bàn giao (Downstream)**: Chuyển giao thành phẩm sạch sẽ sang `Tư vấn thiết kế / Thẩm tra tuân thủ`.

---

## 5. Khóa Cứng Kỷ Luật & Tiêu Chí Hoàn Thành (ADR-0058)

### Lệnh Kiểm Thử Tự Động Bắt Buộc
Mọi thay đổi liên quan đến kỹ năng này bắt buộc phải vượt qua toàn bộ các kiểm thử tự động sau:
```bash
python -m ccba_harness verify-patch --preset skill
python scripts/validate_skills.py --file .agents/skills/bigbim-vbpl-digest/SKILL.md --enforce-gpi
```

### Danh Mục Kiểm Thức Hoàn Thành (Definition of Done - DoD)
- [ ] Lệnh kiểm chứng `verify-patch` trả về mã thoát `exit code 0`.
- [ ] Toàn bộ thuộc tính frontmatter trong `SKILL.md` đồng bộ 100% với `catalog.yaml`.
- [ ] Không có liên kết nội bộ bị đứt gãy hoặc tham chiếu file không tồn tại.
- [ ] Thành phẩm sinh ra nằm gọn trong thư mục đích, tuân thủ nguyên tắc KISS.
