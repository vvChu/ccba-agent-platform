# Slide Palettes — Bộ màu cho PPTX

Chọn palette phù hợp với chủ đề. Không default sang xanh dương generic.

---

## Bộ màu Chuẩn Thương hiệu CCBA (Ưu tiên mặc định cho slide IBST - CCBA)

| Preset | Primary | Secondary / Accent | Slogan 3 màu bắt buộc (Brand v3.4) | Dùng cho |
|---|---|---|---|---|
| **Preset A · CCBA Executive / Town Hall** | `#363883` (CCBA Dark Blue) | `#DA251C` (IBST Red) · `#005A9C` (Primary UI Blue, WCAG AA) · `#16A34A` (Green) · `#F9FAFB` (Card) | `SMARTER` `#363883` · `FASTER` `#DA251C` · `BETTER` `#0093DD` *(kèm giữa footer mọi slide)* | Báo cáo tổng kết năm, Hội nghị, Báo cáo Ban Lãnh đạo Viện |
| **Preset B · CCBA Swiss v3.4 (`DeckBuilder`)** | `#363883` (CCBA Dark Blue) | `#DA251C` (IBST Red) · `#005A9C` (UI Blue) · `#0093DD` (BIM Bright Blue — chỉ đồ họa) · `#F8FAFC` (Card) | `Smarter` `#363883` · `Faster` `#DA251C` · `Better` `#0093DD` | Thuyết trình nhanh từ Markdown, báo cáo kỹ thuật nội bộ |

> **Quy tắc bắt buộc:** Cả 02 Preset thống nhất **01 bộ màu CCBA Brand v3.4 duy nhất** (`#363883 / #005A9C / #DA251C / #0093DD`, không dùng `#1E3A8A / #3B82F6`), dùng đồng nhất họ font **`Segoe UI`** (`Regular / Semibold / Black`) trên Windows, và được cưỡng chế tự động qua `audit_and_validate_pptx(check_brand=True)`.

---

## 10 bộ màu gợi ý (dự án ngoài thương hiệu CCBA)

| Theme | Primary | Secondary | Accent |
|---|---|---|---|
| **Midnight Executive** | `#1E2761` (navy) | `#CADCFC` (ice blue) | `#FFFFFF` |
| **Forest & Moss** | `#2C5F2D` (forest) | `#97BC62` (moss) | `#F5F5F5` |
| **Coral Energy** | `#F96167` (coral) | `#F9E795` (gold) | `#2F3C7E` |
| **Warm Terracotta** | `#B85042` (terracotta) | `#E7E8D1` (sand) | `#A7BEAE` |
| **Ocean Gradient** | `#065A82` (deep blue) | `#1C7293` (teal) | `#21295C` |
| **Charcoal Minimal** | `#36454F` (charcoal) | `#F2F2F2` (off-white) | `#212121` |
| **Teal Trust** | `#028090` (teal) | `#00A896` (seafoam) | `#02C39A` |
| **Berry & Cream** | `#6D2E46` (berry) | `#A26769` (dusty rose) | `#ECE2D0` |
| **Sage Calm** | `#84B59F` (sage) | `#69A297` (eucalyptus) | `#50808E` |
| **Cherry Bold** | `#990011` (cherry) | `#FCF6F5` (off-white) | `#2F3C7E` |

---

## Nguyên tắc phối màu slide

- **Dominance over equality**: 1 màu chiếm 60-70%, 1-2 phụ, 1 accent nhấn.
- **Dark/light contrast**: Slide title + conclusion nền tối, nội dung nền sáng.
- **Commit to motif**: Chọn 1 yếu tố đặc trưng (rounded frame, icon circle, thick border) và lặp lại xuyên suốt.
- Mọi tổ hợp text/background phải đạt **WCAG contrast ratio**.

<!-- NDT-0904004920 -->
