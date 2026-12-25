"""12-slide CCBA Component Kit (.pptx) showcase built atop the CCBA Master Template."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from ._master_layouts import CCBALayout
from .deck_builder import _save_presentation_safe
from .executive import (
    EXEC_BLUE,
    EXEC_BODY,
    EXEC_BORDER,
    EXEC_CARD,
    EXEC_CHROME,
    EXEC_DARK,
    EXEC_GREEN,
    EXEC_LINE,
    EXEC_MUTED,
    EXEC_NAVY,
    EXEC_RED,
    EXEC_SOFT_GRAY,
    EXEC_WHITE,
    FONT_EXEC_BLACK,
    FONT_EXEC_REG,
    FONT_EXEC_SEMI,
    ChartSeriesSpec,
    GalleryTileSpec,
    add_executive_chrome,
    add_native_chart,
    add_photo_gallery_grid,
    append_ooxml_bullet,
)
from .master_template import _set_ph_card_bullets, _set_ph_text, load_ccba_master_template


def _add_card_box(slide: Any, x: float, y: float, w: float, h: float, accent: RGBColor) -> Any:
    """Add a standard light card with top color accent stripe."""
    card = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = EXEC_CARD
    card.line.color.rgb = EXEC_BORDER
    card.line.width = Pt(1.0)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()
    return card


def _add_section_divider(prs: Any, kicker: str, title: str, summary: str) -> Any:
    """Add a full-bleed `#363883` dark section divider slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.SECTION_DIVIDER_DARK])
    _set_ph_text(s, 13, kicker.upper(), 15.0, RGBColor(0x93, 0xC5, 0xFD), FONT_EXEC_SEMI, True)
    _set_ph_text(s, 0, title, 44.0, EXEC_WHITE, FONT_EXEC_BLACK, False)
    _set_ph_text(s, 1, summary, 16.0, RGBColor(0xBF, 0xDB, 0xFE), FONT_EXEC_REG, False)
    return s


def _add_kit_sample_slides(prs: Any) -> None:
    """Populate the 12 reusable showcase slides inside the CCBA Component Kit."""
    # 01 Cover
    s1 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_COVER])
    _set_ph_text(
        s1,
        13,
        "CCBA MASTER COMPONENT KIT v3.4",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s1,
        14,
        "BỘ THƯ VIỆN COMPONENT MẪU  ·  CHUẨN NHẬN DIỆN v3.4",
        15.0,
        EXEC_MUTED,
        FONT_EXEC_SEMI,
        True,
    )
    _set_ph_text(
        s1,
        0,
        "CCBA SLIDE COMPONENT KIT\n& MASTER TEMPLATE v3.4",
        42.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s1,
        1,
        "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)\nViện Khoa học Công nghệ Xây dựng (IBST)",
        18.0,
        EXEC_DARK,
        FONT_EXEC_SEMI,
        True,
    )

    # 02 Section Divider Dark
    _add_section_divider(
        prs,
        "PHẦN I · MẪU CHUYỂN CHƯƠNG NỀN ĐẬM",
        "Nhịp Nghỉ Thị Giác\nCho Báo Cáo Quản Trị",
        "Sử dụng Layout 02_Section_Divider_Dark giữa các chương lớn để người nghe định vị mạch trình bày.",
    )

    # 03 Standard Title & Content
    s3 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_AND_CONTENT])
    _set_ph_text(
        s3,
        13,
        "LAYOUT 03 · NỘI DUNG TIÊU CHUẨN",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s3, 0, "Nguyên Tắc Trình Bày Chuẩn CCBA Brand v3.4", 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False
    )
    _set_ph_text(
        s3,
        14,
        "Mỗi slide tập trung 01 thông điệp chính, bảng màu chuẩn #363883 / #005A9C / #DA251C và font Segoe UI.",
        14.0,
        EXEC_BODY,
    )
    for ph in s3.placeholders:
        if ph.placeholder_format.idx == 1:
            ph.text_frame.clear()
            for i, (lead, txt) in enumerate(
                (
                    (
                        "Màu chủ đạo (#363883): ",
                        "Tiêu đề, khung dữ liệu chính và sắc xanh đồng nhất với logo IBST-BIM.",
                    ),
                    (
                        "Xanh UI chuẩn WCAG AA (#005A9C): ",
                        "Dùng cho nhãn phụ, liên kết và thẻ thứ cấp trên nền sáng.",
                    ),
                    (
                        "Đỏ nhấn (#DA251C) & Xanh sáng (#0093DD): ",
                        "Đỏ nhấn chỉ tiêu nổi bật; #0093DD chỉ dùng cho đồ họa và chữ Better.",
                    ),
                    (
                        "Danh xưng chuẩn RULE-6.1: ",
                        "Dùng IBST và CCBA độc lập theo quy chuẩn, không lặp thừa tiền tố hành chính.",
                    ),
                )
            ):
                append_ooxml_bullet(
                    ph.text_frame,
                    [
                        (lead, 14.0, EXEC_DARK, FONT_EXEC_SEMI, True),
                        (txt, 14.0, EXEC_BODY, FONT_EXEC_REG, False),
                    ],
                    bullet_color=EXEC_NAVY,
                    space_after=10.0,
                    first=(i == 0),
                )

    # 04 Two-Column Split
    s4 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TWO_COLUMN_SPLIT])
    _set_ph_text(
        s4,
        13,
        "LAYOUT 04 · CHIA HAI CỘT 50/50",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s4, 0, "Bố Cục So Sánh & Phân Tích Hai Cột", 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False
    )
    _set_ph_text(
        s4,
        14,
        "Phù hợp cho cấu trúc Hiện trạng vs Đề xuất, Tổ chức bộ máy hoặc Phân tích hai nhóm nội dung.",
        14.0,
        EXEC_BODY,
    )
    _set_ph_card_bullets(
        s4,
        1,
        "CỘT TRÁI — ĐIỂM NHẤN HIỆN TRẠNG",
        (
            "Trình bày 3–4 ý súc tích.",
            "Mỗi ý ≤ 2 dòng để giữ khoảng trắng thoáng.",
            "Ưu tiên con số thực chứng.",
        ),
        heading_color=EXEC_NAVY,
        body_size=13.5,
    )
    _set_ph_card_bullets(
        s4,
        2,
        "CỘT PHẢI — GIẢI PHÁP / HÀNH ĐỘNG",
        (
            "Đối chiếu trực tiếp với cột bên trái.",
            "Gắn mốc thời gian và đơn vị chủ trì.",
            "Dễ dàng dán bảng hoặc biểu đồ vào khung.",
        ),
        heading_color=EXEC_RED,
        body_size=13.5,
    )

    # 05 Three-Column KPI Dashboard
    s5 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s5,
        "LAYOUT 05 · KPI DASHBOARD",
        "Mẫu Dashboard 03 Thẻ Chỉ Số Chính (KPI)",
        "COMPONENT KIT · KPI CARDS",
        5,
        subtitle="Sao chép cụm 3 thẻ KPI chuẩn màu CCBA cho trang tổng quan tài chính hoặc tiến độ dự án.",
        master_backed=True,
    )
    for x, acc, lbl, val, delta in (
        (0.729, EXEC_NAVY, "CHỈ TIÊU 01 · KÝ MỚI", "143,9 Tỷ", "▲  200,4% Kế hoạch năm"),
        (4.792, EXEC_GREEN, "CHỈ TIÊU 02 · THỰC HIỆN", "74,4 Tỷ", "▲  103,6% Kế hoạch giao"),
        (8.854, EXEC_RED, "CHỈ TIÊU 03 · TIỀN VỀ", "75,9 Tỷ", "▲  102,0% Doanh thu"),
    ):
        _add_card_box(s5, x, 2.30, 3.75, 3.40, acc)
        tb = s5.shapes.add_textbox(Inches(x + 0.22), Inches(2.58), Inches(3.31), Inches(2.90))
        tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            tb.text_frame,
            [(lbl, 10.5, EXEC_MUTED, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=10.0,
            first=True,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(val, 38.0, acc, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=8.0,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(delta, 12.5, acc, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=0.0,
        )

    # 06 Native Chart Focus
    s6 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s6,
        "LAYOUT 06 · BIỂU ĐỒ NATIVE",
        "Mẫu Biểu Đồ Cột Ghép Sửa Trực Tiếp Trong PowerPoint",
        "COMPONENT KIT · NATIVE CHARTS",
        6,
        subtitle="Mọi số liệu biểu đồ đều là native OOXML — nhấp chuột phải -> Edit Data để thay số liệu nhanh.",
        master_backed=True,
    )
    _add_card_box(s6, 0.729, 2.20, 4.40, 4.32, EXEC_NAVY)
    tb6 = s6.shapes.add_textbox(Inches(0.95), Inches(2.48), Inches(3.95), Inches(3.85))
    tb6.text_frame.word_wrap = True
    append_ooxml_bullet(
        tb6.text_frame,
        [("CÁCH DÙNG BIỂU ĐỒ MẪU", 11.0, EXEC_NAVY, FONT_EXEC_SEMI, True)],
        bullet_char=None,
        space_after=10.0,
        first=True,
    )
    append_ooxml_bullet(
        tb6.text_frame,
        [
            (
                "Bấm phải vào biểu đồ → chọn Edit Data để cập nhật bảng Excel nhúng.",
                13.0,
                EXEC_BODY,
                FONT_EXEC_REG,
                False,
            )
        ],
        bullet_color=EXEC_NAVY,
        space_after=10.0,
    )
    append_ooxml_bullet(
        tb6.text_frame,
        [
            (
                "Nhãn số liệu trên đỉnh cột đã bật sẵn (showVal=1), không bị ẩn khi trình chiếu.",
                13.0,
                EXEC_BODY,
                FONT_EXEC_REG,
                False,
            )
        ],
        bullet_color=EXEC_NAVY,
        space_after=0.0,
    )
    add_native_chart(
        s6,
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        5.42,
        2.20,
        7.18,
        4.32,
        ["2023", "2024", "2025", "2026"],
        [
            ChartSeriesSpec("Ký mới", (37.0, 50.0, 128.3, 143.9), color=EXEC_NAVY),
            ChartSeriesSpec("Thực hiện", (27.4, 44.6, 77.3, 74.4), color=EXEC_BLUE),
        ],
        show_legend=True,
    )

    # 07 Table + Doughnut Mix
    s7 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s7,
        "LAYOUT 06B · BẢNG & CƠ CẤU",
        "Mẫu Bảng Số Liệu Chuẩn CCBA (#363883)",
        "COMPONENT KIT · NATIVE TABLE",
        7,
        subtitle="Header nền #363883 chữ trắng, dòng xen kẽ sáng #F9FAFB và dòng tổng cộng nổi bật.",
        master_backed=True,
    )
    tbl = s7.shapes.add_table(5, 4, Inches(0.729), Inches(2.26), Inches(11.875), Inches(3.60)).table
    rows = [
        ("Hạng mục / Nhóm dịch vụ", "Kế hoạch", "Thực hiện", "Tỷ lệ đạt"),
        ("Tư vấn Giám sát & QLDA", "25,00", "30,27", "121,1%"),
        ("Tư vấn Thiết kế", "22,00", "20,85", "94,8%"),
        ("Tư vấn BIM & Chuyển đổi số", "0,80", "4,16", "520,2%"),
        ("TỔNG CỘNG MẪU", "47,80", "55,28", "115,6%"),
    ]
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            cell = tbl.cell(r_i, c_i)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            if r_i == 0:
                cell.fill.fore_color.rgb = EXEC_NAVY
                col = EXEC_WHITE
            elif r_i == 4:
                cell.fill.fore_color.rgb = RGBColor(0xEF, 0xF6, 0xFF)
                col = EXEC_NAVY
            else:
                cell.fill.fore_color.rgb = EXEC_CARD if r_i % 2 == 0 else EXEC_WHITE
                col = EXEC_DARK
            append_ooxml_bullet(
                cell.text_frame,
                [
                    (
                        val,
                        12.0,
                        col,
                        FONT_EXEC_SEMI if r_i in (0, 4) else FONT_EXEC_REG,
                        r_i in (0, 4),
                    )
                ],
                bullet_char=None,
                align=PP_ALIGN.LEFT if c_i == 0 else PP_ALIGN.RIGHT,
                space_after=0.0,
                first=True,
            )

    # 08 Image / Demo Showcase
    s8 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.IMAGE_DEMO_SHOWCASE])
    _set_ph_text(
        s8,
        13,
        "LAYOUT 07 · MINH HỌA HỆ THỐNG / ẢNH",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s8,
        0,
        "Mẫu Giới Thiệu Phần Mềm, CDE Hoặc Công Trình",
        30.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s8,
        14,
        "Bấm biểu tượng ảnh ở khung bên phải để chèn trực tiếp ảnh màn hình web hoặc ảnh thực tế.",
        14.0,
        EXEC_BODY,
    )
    _set_ph_card_bullets(
        s8,
        1,
        "ĐIỂM NỔI BẬT",
        (
            "Tỷ lệ 38% mô tả trái · 62% hình ảnh phải.",
            "Luôn cắt bỏ thanh tab/bookmark cá nhân trước khi chèn ảnh web.",
            "Không hiển thị mật khẩu hay tài khoản nhạy cảm.",
        ),
        heading_color=EXEC_NAVY,
        body_size=13.0,
    )

    # 09 Four-Grid Pillars
    s9 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.FOUR_GRID_PILLARS])
    _set_ph_text(
        s9,
        13,
        "LAYOUT 08 · LƯỚI 2×2 BỐN NHÓM",
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(
        s9,
        0,
        "Mẫu Lưới 2×2 Cho 04 Trọng Tâm / Nhóm Giải Pháp",
        30.0,
        EXEC_NAVY,
        FONT_EXEC_BLACK,
        False,
    )
    _set_ph_text(
        s9,
        14,
        "Tự động phân bổ 04 ô cân bằng với 04 thanh màu thương hiệu ở đỉnh mỗi ô.",
        14.0,
        EXEC_BODY,
    )
    grid_colors = (EXEC_NAVY, EXEC_RED, EXEC_BLUE, EXEC_GREEN)
    for idx, g_col in enumerate(grid_colors, start=1):
        _set_ph_card_bullets(
            s9,
            idx,
            f"NHÓM 0{idx} · TIÊU ĐỀ NGẮN",
            (f"Tóm tắt trọng tâm hành động 0{idx} trong 2–3 dòng súc tích.",),
            heading_color=g_col,
            body_size=12.5,
        )

    # 10 Chevron Progression + Strategic Gap Bar
    s10 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s10,
        "COMPONENT · LỘ TRÌNH & CHÊNH LỆCH",
        "Mẫu Tiến Trình 04 Mũi Tên (Chevron) & Khoảng Cách",
        "COMPONENT KIT · CHEVRON & GAP",
        10,
        subtitle="Sao chép khối Chevron cho định hướng chiến lược 4 giai đoạn hoặc 4 nhóm dịch vụ trọng tâm.",
        master_backed=True,
    )
    chev_fills = (EXEC_SOFT_GRAY, RGBColor(0xEF, 0xF6, 0xFF), RGBColor(0xDB, 0xEA, 0xFE), EXEC_NAVY)
    for idx, (x, fill_c) in enumerate(
        zip((0.729, 3.737, 6.745, 9.753), chev_fills, strict=True), start=1
    ):
        shp = s10.shapes.add_shape(
            MSO_SHAPE.CHEVRON, Inches(x), Inches(2.28), Inches(2.852), Inches(2.75)
        )
        shp.adjustments[0] = 0.14
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_c
        shp.line.fill.background()
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left, tf.margin_right = Inches(0.32), Inches(0.24)
        txt_c = EXEC_WHITE if fill_c == EXEC_NAVY else EXEC_DARK
        append_ooxml_bullet(
            tf,
            [
                (
                    f"TRỤ CỘT 0{idx}",
                    10.5,
                    RGBColor(0x93, 0xC5, 0xFD) if fill_c == EXEC_NAVY else EXEC_NAVY,
                    FONT_EXEC_SEMI,
                    True,
                )
            ],
            bullet_char=None,
            space_after=6.0,
            first=True,
        )
        append_ooxml_bullet(
            tf,
            [(f"Nhóm Dịch Vụ 0{idx}", 15.0, txt_c, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=6.0,
        )
        append_ooxml_bullet(
            tf,
            [
                (
                    "Mô tả ngắn định hướng mũi nhọn 2027.",
                    11.0,
                    RGBColor(0xBF, 0xDB, 0xFE) if fill_c == EXEC_NAVY else EXEC_BODY,
                    FONT_EXEC_REG,
                    False,
                )
            ],
            bullet_char=None,
            space_after=0.0,
        )

    # Bottom Gap Pill component
    bar = s10.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(2.50), Inches(5.78), Inches(8.33), Inches(0.05)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = EXEC_LINE
    bar.line.fill.background()
    pill = s10.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(4.15), Inches(5.40), Inches(5.03), Inches(0.82)
    )
    pill.adjustments[0] = 0.25
    pill.fill.solid()
    pill.fill.fore_color.rgb = RGBColor(0xFE, 0xE2, 0xE2)
    pill.line.color.rgb = EXEC_RED
    pill.line.width = Pt(1.4)
    ptf = pill.text_frame
    ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
    append_ooxml_bullet(
        ptf,
        [("CHÊNH LỆCH CHIẾN LƯỢC:  +69,5 TỶ", 13.5, EXEC_RED, FONT_EXEC_BLACK, False)],
        bullet_char=None,
        align=PP_ALIGN.CENTER,
        space_after=0.0,
        first=True,
    )

    # 11 Appendix 3x2 Photo Gallery
    s11 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s11,
        "COMPONENT · PHỤ LỤC ẢNH 3×2",
        "Mẫu Thư Viện Hình Ảnh Hoạt Động (Phụ Lục)",
        "COMPONENT KIT · PHOTO GALLERY",
        11,
        subtitle="Giữ slide chính luôn sạch đẹp; đặt khung chờ ảnh vào Phụ lục theo lưới 3×2 chuẩn.",
        master_backed=True,
    )
    add_photo_gallery_grid(
        s11,
        [
            GalleryTileSpec("01 · Hợp tác Quốc tế", "Lễ ký MOU & Tọa đàm công nghệ", EXEC_NAVY),
            GalleryTileSpec(
                "02 · Hội thảo Khoa học", "Trình bày Keynote & bài báo chuyên đề", EXEC_RED
            ),
            GalleryTileSpec(
                "03 · Dự án Trọng điểm", "Ảnh công trình thực tế đang triển khai", EXEC_BLUE
            ),
            GalleryTileSpec("04 · Đào tạo Địa phương", "Tập huấn BIM cho cán bộ QLNN", EXEC_NAVY),
            GalleryTileSpec(
                "05 · Seminar Nội bộ", "Sinh hoạt chuyên môn & thử nghiệm AI", EXEC_BLUE
            ),
            GalleryTileSpec(
                "06 · Văn thể & Gắn kết", "Hoạt động công đoàn & tập thể Trung tâm", EXEC_GREEN
            ),
        ],
    )

    # 12 Closing Slide
    s12 = prs.slides.add_slide(prs.slide_layouts[CCBALayout.CLOSING_SLOGAN])
    _set_ph_text(s12, 13, "KẾT THÚC", 10.5, EXEC_CHROME, FONT_EXEC_SEMI, True, PP_ALIGN.RIGHT)
    _set_ph_text(
        s12, 0, "TRÂN TRỌNG CẢM ƠN", 52.0, EXEC_NAVY, FONT_EXEC_BLACK, False, PP_ALIGN.CENTER
    )
    _set_ph_text(
        s12,
        1,
        "TRUNG TÂM TƯ VẤN VÀ ỨNG DỤNG BIM TRONG XÂY DỰNG (CCBA) — VIỆN KHCN XÂY DỰNG",
        12.5,
        EXEC_MUTED,
        FONT_EXEC_SEMI,
        False,
        PP_ALIGN.CENTER,
    )


def build_ccba_component_kit(
    output_path: str | Path,
    *,
    template_path: str | Path | None = None,
) -> Path:
    """Build the 12-slide `CCBA_Component_Kit_v3.4.pptx` built atop the Master Template."""
    prs = load_ccba_master_template(template_path, keep_starter_slide=False)
    _add_kit_sample_slides(prs)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return _save_presentation_safe(prs, target)
