"""Unit tests for CCBA Executive PPTX preset helpers and deterministic QA gate."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches, Pt

from ccba_ooxml.pptx import (
    COLOR_BIM_BRIGHT_BLUE,
    COLOR_CCBA_DARK_BLUE,
    COLOR_IBST_RED,
    COLOR_PRIMARY_UI_BLUE,
    EXEC_BLUE,
    EXEC_BODY,
    EXEC_GREEN,
    EXEC_NAVY,
    EXEC_RED,
    SLIDE_HEIGHT_16_9,
    SLIDE_WIDTH_16_9,
    ChartSeriesSpec,
    GalleryTileSpec,
    add_browser_showcase_frame,
    add_executive_chrome,
    add_native_chart,
    add_photo_gallery_grid,
    add_tricolor_slogan,
    append_ooxml_bullet,
    audit_and_validate_pptx,
    check_brand_compliance,
    crop_browser_screenshot,
    export_slides_com_safe,
)


def _new_exec_prs() -> Presentation:
    """Create a 16:9 widescreen presentation."""
    prs = Presentation()
    prs.slide_width = SLIDE_WIDTH_16_9
    prs.slide_height = SLIDE_HEIGHT_16_9
    return prs


@pytest.mark.fast
def test_executive_chrome_ooxml_bullets_and_tricolor_slogan_pass_qa(tmp_path: Path) -> None:
    """Executive chrome + OOXML bullets + Brand v3.4 slogan must pass XSD & inventory QA."""
    prs = _new_exec_prs()

    # Slide 1: Chrome + native OOXML bullets (no manual_bullet_symbol warning)
    s1 = prs.slides.add_slide(prs.slide_layouts[6])
    add_executive_chrome(
        s1,
        kicker="PHẦN I · TỔNG QUAN",
        title="Báo Cáo Tổng Kết Năm 2026",
        footer_tag="IBST · CCBA EXECUTIVE",
        page_num=1,
        subtitle="Hoàn thành vượt mức kế hoạch giao của Viện.",
    )
    tb = s1.shapes.add_textbox(Inches(0.729), Inches(2.2), Inches(11.0), Inches(3.0))
    tb.text_frame.word_wrap = True
    append_ooxml_bullet(
        tb.text_frame,
        [
            ("Mục tiêu 01: ", 13.0, EXEC_NAVY, "Segoe UI Semibold", True),
            ("Hoàn thành 103,6% KH.", 13.0, EXEC_BODY, "Segoe UI", False),
        ],
        bullet_char="•",
        bullet_color=EXEC_NAVY,
        first=True,
    )

    # Slide 2: Tri-color Brand v3.4 Slogan
    s2 = prs.slides.add_slide(prs.slide_layouts[6])
    add_executive_chrome(s2, "KẾT THÚC", None, "THANK YOU", 2)
    slogan_tb = add_tricolor_slogan(s2, 0.729, 3.8, 11.875)
    runs = slogan_tb.text_frame.paragraphs[0].runs
    colors = {
        r.text.strip(): r.font.color.rgb
        for r in runs
        if r.text.strip() in {"SMARTER", "FASTER", "BETTER"}
    }
    assert colors == {
        "SMARTER": COLOR_CCBA_DARK_BLUE,
        "FASTER": COLOR_IBST_RED,
        "BETTER": COLOR_BIM_BRIGHT_BLUE,
    }

    out = tmp_path / "exec_demo.pptx"
    prs.save(str(out))

    inv_json = tmp_path / "inv_issues.json"
    report = audit_and_validate_pptx(out, inventory_output=inv_json)
    assert report.ooxml_valid is True
    assert report.inventory_issue_count == 0
    assert report.brand_issues == []
    assert report.passed is True
    assert inv_json.exists()
    assert EXEC_NAVY == COLOR_CCBA_DARK_BLUE
    assert EXEC_BLUE == COLOR_PRIMARY_UI_BLUE


@pytest.mark.fast
def test_check_brand_compliance_catches_all_4_invariants_and_allows_opt_out(tmp_path: Path) -> None:
    """Brand compliance gate must flag RULE-6.1, non-Segoe font, #0093DD WCAG, and #1E3A8A drift."""
    prs = _new_exec_prs()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tb = slide.shapes.add_textbox(Inches(0.8), Inches(1.0), Inches(10.0), Inches(3.0))
    tb.text_frame.word_wrap = True
    p = tb.text_frame.paragraphs[0]

    r1 = p.add_run()
    r1.text = "Ký tại Viện IBST "
    r1.font.name = "Arial"
    r1.font.size = Pt(14)
    r1.font.color.rgb = RGBColor(0x1E, 0x3A, 0x8A)

    r2 = p.add_run()
    r2.text = "Số liệu sai tương phản"
    r2.font.name = "Segoe UI"
    r2.font.size = Pt(14)
    r2.font.color.rgb = COLOR_BIM_BRIGHT_BLUE

    bad_pptx = tmp_path / "brand_violations.pptx"
    prs.save(str(bad_pptx))

    issues = check_brand_compliance(bad_pptx)
    joined = "\n".join(issues)
    assert "Viện IBST" in joined
    assert "Arial" in joined
    assert "#1E3A8A" in joined
    assert "#0093DD" in joined

    strict_report = audit_and_validate_pptx(bad_pptx, check_brand=True)
    assert strict_report.passed is False
    assert len(strict_report.brand_issues) == 4

    opt_out_report = audit_and_validate_pptx(bad_pptx, check_brand=False)
    assert opt_out_report.brand_issues == []
    assert opt_out_report.passed is True


@pytest.mark.fast
def test_add_native_chart_enforces_show_value_true(tmp_path: Path) -> None:
    """Native column/bar charts MUST explicitly set data_labels.show_value = True."""
    prs = _new_exec_prs()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    chart = add_native_chart(
        slide,
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        left=0.729,
        top=2.2,
        width=6.0,
        height=3.6,
        categories=["2023", "2024", "2025", "2026"],
        series_specs=[
            ChartSeriesSpec(
                name="Ký mới",
                values=[37.0, 50.0, 128.3, 143.9],
                point_colors=[EXEC_BODY, EXEC_BODY, EXEC_NAVY, EXEC_RED],
                show_data_labels=True,
            )
        ],
    )
    plot = chart.plots[0]
    ser = plot.series[0]
    assert plot.has_data_labels is True
    assert ser.data_labels.show_value is True

    out = tmp_path / "chart_demo.pptx"
    prs.save(str(out))
    report = audit_and_validate_pptx(out)
    assert report.passed is True


@pytest.mark.fast
def test_crop_browser_screenshot_showcase_and_photo_gallery(tmp_path: Path) -> None:
    """Browser screenshot cropping, showcase frame, and 3x2 gallery must pass QA cleanly."""
    raw_img = tmp_path / "raw_browser.png"
    Image.new("RGB", (1000, 800), color=(240, 245, 255)).save(raw_img)

    cropped = crop_browser_screenshot(
        raw_img, tmp_path / "clean_browser.png", top_ratio=0.10, bottom_ratio=0.80
    )
    with Image.open(cropped) as im:
        assert im.size == (1000, 560)

    with pytest.raises(ValueError, match="Invalid crop ratios"):
        crop_browser_screenshot(raw_img, tmp_path / "bad.png", top_ratio=0.9, bottom_ratio=0.5)

    prs = _new_exec_prs()
    s1 = prs.slides.add_slide(prs.slide_layouts[6])
    add_executive_chrome(s1, "PHỤ LỤC 01", "Cổng Chia Sẻ Tri Thức", "APPENDIX 01", 1)
    add_browser_showcase_frame(
        s1, 5.2, 2.2, 7.4, 4.3, "vvchu.github.io/ccba-agent-platform/", cropped
    )

    s2 = prs.slides.add_slide(prs.slide_layouts[6])
    add_executive_chrome(s2, "PHỤ LỤC 02", "Hình Ảnh Hoạt Động", "APPENDIX 02", 2)
    tiles = [
        GalleryTileSpec(
            f"0{i} · Chủ đề {i}",
            f"Chú thích hoạt động tiêu biểu số {i}",
            EXEC_GREEN if i == 6 else EXEC_NAVY,
        )
        for i in range(1, 7)
    ]
    add_photo_gallery_grid(s2, tiles)

    out = tmp_path / "gallery_demo.pptx"
    prs.save(str(out))
    report = audit_and_validate_pptx(out)
    assert report.passed is True


@pytest.mark.fast
def test_export_slides_com_safe_uses_temp_copy_not_original(tmp_path: Path) -> None:
    """COM exporter must open an isolated temp copy (never the original path) to avoid cache."""
    prs = _new_exec_prs()
    prs.slides.add_slide(prs.slide_layouts[6])
    src = tmp_path / "live_deck.pptx"
    prs.save(str(src))

    opened_paths: list[str] = []
    mock_pres = MagicMock()
    mock_pres.Slides.Count = 1

    def _fake_export(path_str: str, fmt: str, w: int, h: int) -> None:
        Path(path_str).write_bytes(b"PNG")

    mock_slide = MagicMock()
    mock_slide.Export.side_effect = _fake_export
    mock_pres.Slides.side_effect = lambda idx: mock_slide

    mock_app = MagicMock()

    def _fake_open(path_str: str, **kwargs: object) -> MagicMock:
        opened_paths.append(path_str)
        return mock_pres

    mock_app.Presentations.Open.side_effect = _fake_open

    fake_win32 = MagicMock()
    fake_win32.client.Dispatch.return_value = mock_app

    with patch.dict("sys.modules", {"win32com": fake_win32, "win32com.client": fake_win32.client}):
        exported = export_slides_com_safe(src, tmp_path / "pngs")

    assert len(exported) == 1
    assert exported[0].name == "slide_01.png"
    assert len(opened_paths) == 1
    assert Path(opened_paths[0]).resolve() != src.resolve()
    assert "qa_copy_" in Path(opened_paths[0]).name
