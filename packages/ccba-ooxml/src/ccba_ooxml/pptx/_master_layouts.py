"""Canonical 10 Slide Layout XML definitions for CCBA Master PowerPoint Template."""

from __future__ import annotations

from enum import IntEnum

from lxml import etree

from ._master_xml import (
    _NS_A,
    _NS_P,
    _NS_R,
    _build_pic_xml,
    _build_placeholder_xml,
    _build_rect_xml,
    _build_static_textbox_xml,
    _sub,
)
from .executive import FONT_EXEC_BLACK, FONT_EXEC_SEMI


class CCBALayout(IntEnum):
    """Canonical 0-indexed Slide Layout positions inside `CCBA_Master_Template_v3.4.potx`."""

    TITLE_COVER = 0
    SECTION_DIVIDER_DARK = 1
    TITLE_AND_CONTENT = 2
    TWO_COLUMN_SPLIT = 3
    THREE_COLUMN_KPI = 4
    DATA_AND_CHART_FOCUS = 5
    IMAGE_DEMO_SHOWCASE = 6
    FOUR_GRID_PILLARS = 7
    CLOSING_SLOGAN = 8
    BLANK_CHROME = 9


CCBA_LAYOUT_NAMES: tuple[str, ...] = (
    "01_Title_Cover",
    "02_Section_Divider_Dark",
    "03_Title_and_Content",
    "04_Two_Column_Split",
    "05_Three_Column_KPI",
    "06_Data_and_Chart_Focus",
    "07_Image_and_Demo_Showcase",
    "08_Four_Grid_Pillars",
    "09_Closing_Slogan",
    "10_Blank_Chrome",
)


def _new_layout_shell(
    name: str,
    layout_type: str = "cust",
    *,
    show_master_sp: bool = True,
    bg_hex: str | None = None,
) -> tuple[etree._Element, etree._Element]:
    """Create a clean XSD-compliant `<p:sldLayout>` shell returning `(root, spTree)`."""
    attrib = {"type": layout_type, "preserve": "1"}
    if not show_master_sp:
        attrib["showMasterSp"] = "0"
    nsmap = {"a": _NS_A, "r": _NS_R, "p": _NS_P}
    root = etree.Element(f"{{{_NS_P}}}sldLayout", attrib=attrib, nsmap=nsmap)
    c_sld = _sub(root, _NS_P, "cSld", name=name)
    if bg_hex:
        bg = _sub(c_sld, _NS_P, "bg")
        bg_pr = _sub(bg, _NS_P, "bgPr")
        sf = _sub(bg_pr, _NS_A, "solidFill")
        _sub(sf, _NS_A, "srgbClr", val=bg_hex)
        _sub(bg_pr, _NS_A, "effectLst")
    sp_tree = _sub(c_sld, _NS_P, "spTree")
    nv_grp = _sub(sp_tree, _NS_P, "nvGrpSpPr")
    _sub(nv_grp, _NS_P, "cNvPr", id="1", name="")
    _sub(nv_grp, _NS_P, "cNvGrpSpPr")
    _sub(nv_grp, _NS_P, "nvPr")
    grp_pr = _sub(sp_tree, _NS_P, "grpSpPr")
    xfrm = _sub(grp_pr, _NS_A, "xfrm")
    _sub(xfrm, _NS_A, "off", x="0", y="0")
    _sub(xfrm, _NS_A, "ext", cx="0", cy="0")
    _sub(xfrm, _NS_A, "chOff", x="0", y="0")
    _sub(xfrm, _NS_A, "chExt", cx="0", cy="0")
    clr_ovr = _sub(root, _NS_P, "clrMapOvr")
    _sub(clr_ovr, _NS_A, "masterClrMapping")
    return root, sp_tree


def _append_standard_header(
    sp_tree: etree._Element, start_id: int = 2, *, include_title: bool = True
) -> int:
    """Append Kicker, Title, Subtitle, Footer, and Slide Number placeholders."""
    nid = start_id
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Kicker",
            "body",
            13,
            7.604,
            0.44,
            5.00,
            0.28,
            "PHẦN · NHÃN CHƯƠNG",
            sz=1050,
            color_hex="9CA3AF",
            font_name=FONT_EXEC_SEMI,
            bold=True,
            align="r",
            anchor="ctr",
        )
    )
    nid += 1
    if include_title:
        sp_tree.append(
            _build_placeholder_xml(
                nid,
                "Title",
                "title",
                None,
                0.729,
                0.98,
                11.875,
                0.62,
                "Nhập tiêu đề chính của slide",
                sz=3000,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
            )
        )
        nid += 1
        sp_tree.append(
            _build_placeholder_xml(
                nid,
                "Subtitle",
                "body",
                14,
                0.729,
                1.62,
                11.875,
                0.38,
                "Nhập 01 dòng tóm tắt thông điệp chính của slide.",
                sz=1400,
                color_hex="4B5563",
            )
        )
        nid += 1
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Footer",
            "ftr",
            11,
            0.729,
            6.92,
            4.25,
            0.30,
            "IBST · CCBA",
            sz=860,
            color_hex="9CA3AF",
            font_name=FONT_EXEC_SEMI,
            anchor="ctr",
        )
    )
    nid += 1
    sp_tree.append(
        _build_placeholder_xml(
            nid,
            "Slide Number",
            "sldNum",
            12,
            11.804,
            6.88,
            0.80,
            0.34,
            "‹#›",
            sz=1200,
            color_hex="111827",
            font_name=FONT_EXEC_SEMI,
            bold=True,
            align="r",
            anchor="ctr",
            is_slidenum=True,
        )
    )
    return nid + 1


def _build_layout_xml(index: int) -> bytes:
    """Generate the exact OOXML bytes for one of the 10 canonical CCBA layouts."""
    if index == CCBALayout.TITLE_COVER:
        root, tree = _new_layout_shell("01_Title_Cover", "title")
        nid = _append_standard_header(tree, include_title=False)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Date & Location",
                "body",
                14,
                0.729,
                1.75,
                8.00,
                0.42,
                "THÁNG 12 NĂM 2026  ·  HÀ NỘI",
                sz=1500,
                color_hex="6B7280",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Cover Title",
                "ctrTitle",
                None,
                0.729,
                2.25,
                11.875,
                1.90,
                "TIÊU ĐỀ BÁO CÁO CHÍNH",
                sz=4400,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
            )
        )
        tree.append(
            _build_rect_xml(nid + 2, "Cover Navy Accent", 0.729, 4.32, 1.15, 0.085, "363883")
        )
        tree.append(
            _build_placeholder_xml(
                nid + 3,
                "Cover Subtitle",
                "subTitle",
                1,
                0.729,
                4.62,
                11.00,
                1.20,
                "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)\nViện Khoa học Công nghệ Xây dựng (IBST)",
                sz=1800,
                color_hex="111827",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
    elif index == CCBALayout.SECTION_DIVIDER_DARK:
        root, tree = _new_layout_shell(
            "02_Section_Divider_Dark", "secHead", show_master_sp=False, bg_hex="363883"
        )
        tree.append(
            _build_rect_xml(2, "Logo Badge BG", 0.729, 0.48, 1.38, 0.76, "FFFFFF", rounded=True)
        )
        tree.append(_build_pic_xml(3, "IBST-BIM Logo", "rId2", 0.915, 0.585, 1.009, 0.550))
        tree.append(_build_rect_xml(4, "Section Red Bar", 0.729, 4.46, 1.15, 0.085, "DA251C"))
        tree.append(_build_rect_xml(5, "Section Cyan Bar", 1.879, 4.46, 0.95, 0.085, "0093DD"))
        tree.append(_build_rect_xml(6, "Dark Footer Rule", 0.729, 6.82, 11.875, 0.015, "005A9C"))
        tree.append(
            _build_placeholder_xml(
                7,
                "Section Kicker",
                "body",
                13,
                0.729,
                1.82,
                8.00,
                0.48,
                "PHẦN I · CHƯƠNG TRỌNG TÂM",
                sz=1500,
                color_hex="93C5FD",
                font_name=FONT_EXEC_SEMI,
                bold=True,
            )
        )
        tree.append(
            _build_placeholder_xml(
                8,
                "Section Title",
                "title",
                None,
                0.729,
                2.38,
                11.875,
                1.92,
                "Tiêu Đề Phần Chuyển Chương",
                sz=4400,
                color_hex="FFFFFF",
                font_name=FONT_EXEC_BLACK,
            )
        )
        tree.append(
            _build_placeholder_xml(
                9,
                "Section Summary",
                "body",
                1,
                0.729,
                4.78,
                10.50,
                1.20,
                "Tóm tắt ngắn gọn 1–2 dòng định hướng nội dung của phần tiếp theo.",
                sz=1600,
                color_hex="BFDBFE",
            )
        )
        tree.append(
            _build_placeholder_xml(
                10,
                "Footer Dark",
                "ftr",
                11,
                0.729,
                6.92,
                5.00,
                0.30,
                "IBST · CCBA",
                sz=860,
                color_hex="BFDBFE",
                font_name=FONT_EXEC_SEMI,
                anchor="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                11,
                "Slide Number Dark",
                "sldNum",
                12,
                11.804,
                6.88,
                0.80,
                0.34,
                "‹#›",
                sz=1200,
                color_hex="FFFFFF",
                font_name=FONT_EXEC_SEMI,
                bold=True,
                align="r",
                anchor="ctr",
                is_slidenum=True,
            )
        )
    elif index == CCBALayout.TITLE_AND_CONTENT:
        root, tree = _new_layout_shell("03_Title_and_Content", "obj")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Main Content",
                None,
                1,
                0.729,
                2.16,
                11.875,
                4.44,
                "Nhập nội dung, bảng hoặc biểu đồ...",
                sz=1400,
                color_hex="4B5563",
                bullet=True,
            )
        )
    elif index == CCBALayout.TWO_COLUMN_SPLIT:
        root, tree = _new_layout_shell("04_Two_Column_Split", "twoObj")
        nid = _append_standard_header(tree)
        for idx, x in enumerate((0.729, 6.854), start=1):
            tree.append(
                _build_placeholder_xml(
                    nid + idx - 1,
                    f"Column {idx}",
                    None,
                    idx,
                    x,
                    2.16,
                    5.75,
                    4.44,
                    f"Nội dung cột {idx}...",
                    sz=1350,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
    elif index == CCBALayout.THREE_COLUMN_KPI:
        root, tree = _new_layout_shell("05_Three_Column_KPI", "cust")
        nid = _append_standard_header(tree)
        for idx, (x, top_hex) in enumerate(
            ((0.729, "363883"), (4.792, "DA251C"), (8.854, "005A9C")), start=1
        ):
            tree.append(_build_rect_xml(nid, f"Card {idx} Top Bar", x, 2.18, 3.75, 0.08, top_hex))
            nid += 1
            tree.append(
                _build_placeholder_xml(
                    nid,
                    f"KPI Card {idx}",
                    None,
                    idx,
                    x,
                    2.26,
                    3.75,
                    4.34,
                    f"Thẻ KPI / Trụ cột {idx}...",
                    sz=1300,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
            nid += 1
    elif index == CCBALayout.DATA_AND_CHART_FOCUS:
        root, tree = _new_layout_shell("06_Data_and_Chart_Focus", "objTx")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Key Insights",
                "body",
                1,
                0.729,
                2.16,
                4.45,
                4.44,
                "Điểm nhấn số liệu & phân tích...",
                sz=1350,
                color_hex="4B5563",
                bullet=True,
                card_bg="F9FAFB",
                card_border="E5E7EB",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Chart or Table Area",
                None,
                2,
                5.45,
                2.16,
                7.15,
                4.44,
                "Chèn biểu đồ hoặc bảng dữ liệu...",
                sz=1300,
                color_hex="6B7280",
            )
        )
    elif index == CCBALayout.IMAGE_DEMO_SHOWCASE:
        root, tree = _new_layout_shell("07_Image_and_Demo_Showcase", "picTx")
        nid = _append_standard_header(tree)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Showcase Notes",
                "body",
                1,
                0.729,
                2.16,
                4.25,
                4.44,
                "Mô tả tính năng, ảnh công trình hoặc giao diện hệ thống...",
                sz=1300,
                color_hex="4B5563",
                bullet=True,
                card_bg="F9FAFB",
                card_border="E5E7EB",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 1,
                "Showcase Picture",
                "pic",
                2,
                5.22,
                2.16,
                7.38,
                4.44,
                "Bấm để chèn hình ảnh / ảnh màn hình",
                sz=1300,
                color_hex="6B7280",
                align="ctr",
                anchor="ctr",
                card_bg="F3F4F6",
                card_border="D1D5DB",
            )
        )
    elif index == CCBALayout.FOUR_GRID_PILLARS:
        root, tree = _new_layout_shell("08_Four_Grid_Pillars", "cust")
        nid = _append_standard_header(tree)
        quads = (
            (1, 0.729, 2.16, "363883"),
            (2, 6.854, 2.16, "DA251C"),
            (3, 0.729, 4.46, "005A9C"),
            (4, 6.854, 4.46, "16A34A"),
        )
        for q_idx, x, y, top_hex in quads:
            tree.append(_build_rect_xml(nid, f"Grid {q_idx} Top Bar", x, y, 5.75, 0.065, top_hex))
            nid += 1
            tree.append(
                _build_placeholder_xml(
                    nid,
                    f"Grid Card {q_idx}",
                    "body",
                    q_idx,
                    x,
                    y + 0.065,
                    5.75,
                    2.05,
                    f"Nội dung nhóm 0{q_idx}...",
                    sz=1250,
                    color_hex="4B5563",
                    bullet=True,
                    card_bg="F9FAFB",
                    card_border="E5E7EB",
                )
            )
            nid += 1
    elif index == CCBALayout.CLOSING_SLOGAN:
        root, tree = _new_layout_shell("09_Closing_Slogan", "title")
        nid = _append_standard_header(tree, include_title=False)
        tree.append(
            _build_placeholder_xml(
                nid,
                "Closing Headline",
                "ctrTitle",
                None,
                0.729,
                1.95,
                11.875,
                2.05,
                "TRÂN TRỌNG CẢM ƠN",
                sz=4800,
                color_hex="363883",
                font_name=FONT_EXEC_BLACK,
                align="ctr",
                anchor="ctr",
            )
        )
        tree.append(_build_rect_xml(nid + 1, "Slogan Bar Navy", 5.77, 4.24, 0.60, 0.08, "363883"))
        tree.append(_build_rect_xml(nid + 2, "Slogan Bar Red", 6.37, 4.24, 0.60, 0.08, "DA251C"))
        tree.append(_build_rect_xml(nid + 3, "Slogan Bar Bright", 6.97, 4.24, 0.60, 0.08, "0093DD"))
        tree.append(
            _build_static_textbox_xml(
                nid + 4,
                "Closing Tri-Color Slogan",
                0.729,
                4.52,
                11.875,
                0.55,
                [
                    ("SMARTER", 2000, "363883", FONT_EXEC_BLACK, False),
                    ("  ·  ", 2000, "9CA3AF", FONT_EXEC_SEMI, True),
                    ("FASTER", 2000, "DA251C", FONT_EXEC_BLACK, False),
                    ("  ·  ", 2000, "9CA3AF", FONT_EXEC_SEMI, True),
                    ("BETTER", 2000, "0093DD", FONT_EXEC_BLACK, False),
                ],
                align="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                nid + 5,
                "Closing Unit Info",
                "subTitle",
                1,
                0.729,
                5.18,
                11.875,
                0.90,
                "TRUNG TÂM TƯ VẤN VÀ ỨNG DỤNG BIM TRONG XÂY DỰNG (CCBA) — VIỆN KHCN XÂY DỰNG",
                sz=1250,
                color_hex="6B7280",
                font_name=FONT_EXEC_SEMI,
                align="ctr",
            )
        )
    else:  # CCBALayout.BLANK_CHROME
        root, tree = _new_layout_shell("10_Blank_Chrome", "blank")
        tree.append(
            _build_placeholder_xml(
                2,
                "Footer",
                "ftr",
                11,
                0.729,
                6.92,
                4.25,
                0.30,
                "IBST · CCBA",
                sz=860,
                color_hex="9CA3AF",
                font_name=FONT_EXEC_SEMI,
                anchor="ctr",
            )
        )
        tree.append(
            _build_placeholder_xml(
                3,
                "Slide Number",
                "sldNum",
                12,
                11.804,
                6.88,
                0.80,
                0.34,
                "‹#›",
                sz=1200,
                color_hex="111827",
                font_name=FONT_EXEC_SEMI,
                bold=True,
                align="r",
                anchor="ctr",
                is_slidenum=True,
            )
        )

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
