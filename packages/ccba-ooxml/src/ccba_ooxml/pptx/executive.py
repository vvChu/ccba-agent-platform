"""CCBA Executive / Town Hall Presentation Preset & Native Component Helpers.

Provides reusable native python-pptx builders adhering to the CCBA Executive /
Town Hall visual system alongside CCBA Brand Guidelines v3.4 tri-color slogan
tokens, native editable charts with enforced data labels, OOXML bullets,
browser showcase frames, and appendix photo gallery grids.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (IBST).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

from .templates import (
    COLOR_BIM_BRIGHT_BLUE,
    COLOR_CCBA_DARK_BLUE,
    COLOR_IBST_RED,
    COLOR_PRIMARY_UI_BLUE,
    FONT_OFFICE_SAFE,
    get_logo_asset_path,
)

# CCBA Executive / Town Hall Color Tokens (100% Unified with CCBA Brand Guidelines v3.4)
EXEC_NAVY = COLOR_CCBA_DARK_BLUE  # #363883 — Primary Brand Dark Blue
EXEC_RED = COLOR_IBST_RED  # #DA251C — IBST Brand Red
EXEC_BLUE = COLOR_PRIMARY_UI_BLUE  # #005A9C — WCAG AA Primary UI Blue on light surfaces
EXEC_BRIGHT_BLUE = COLOR_BIM_BRIGHT_BLUE  # #0093DD — Graphical accents & slogan 'BETTER' only
EXEC_GREEN = RGBColor(0x16, 0xA3, 0x4A)
EXEC_AMBER = RGBColor(0xD9, 0x77, 0x06)
EXEC_DARK = RGBColor(0x11, 0x18, 0x27)
EXEC_BODY = RGBColor(0x4B, 0x55, 0x63)
EXEC_MUTED = RGBColor(0x6B, 0x72, 0x80)
EXEC_CHROME = RGBColor(0x9C, 0xA3, 0xAF)
EXEC_BORDER = RGBColor(0xE5, 0xE7, 0xEB)
EXEC_LINE = RGBColor(0xD1, 0xD5, 0xDB)
EXEC_CARD = RGBColor(0xF9, 0xFA, 0xFB)
EXEC_SOFT_GRAY = RGBColor(0xF3, 0xF4, 0xF6)
EXEC_WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_EXEC_REG = FONT_OFFICE_SAFE
FONT_EXEC_SEMI = "Segoe UI Semibold"
FONT_EXEC_BLACK = "Segoe UI Black"


@dataclass(frozen=True)
class ChartSeriesSpec:
    """Configuration for a single series inside a native PowerPoint chart."""

    name: str
    values: Sequence[float]
    color: RGBColor | None = None
    point_colors: Sequence[RGBColor] | None = None
    show_data_labels: bool = True


@dataclass(frozen=True)
class GalleryTileSpec:
    """Configuration for one tile in a 3x2 appendix photo placeholder grid."""

    tag: str
    caption: str
    accent_color: RGBColor = EXEC_NAVY


def _add_styled_rect(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    fill: RGBColor,
    *,
    border: RGBColor | None = None,
    border_pt: float = 1.0,
    rounded: bool = False,
    dashed: bool = False,
) -> Any:
    """Create a rectangle or rounded rectangle shape with explicit fill/border."""
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if rounded:
        shp.adjustments[0] = 0.06
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if border is not None:
        shp.line.color.rgb = border
        shp.line.width = Pt(border_pt)
        if dashed:
            shp.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    else:
        shp.line.fill.background()
    return shp


def append_ooxml_bullet(
    text_frame: Any,
    runs: Sequence[tuple[str, float, RGBColor, str, bool]],
    *,
    bullet_char: str | None = "•",
    bullet_color: RGBColor | None = None,
    space_before: float = 0.0,
    space_after: float = 6.0,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    line_spacing: float = 1.15,
    first: bool = False,
) -> Any:
    """Append a multi-run paragraph with native OOXML `<a:buChar>` bulleting.

    Avoids manual bullet characters in text runs so `extract_text_inventory`
    reports zero `manual_bullet_symbol` warnings and hanging indents align cleanly.
    """
    p = text_frame.paragraphs[0] if first else text_frame.add_paragraph()
    p.alignment = align
    p.space_before = Pt(space_before)
    p.space_after = Pt(space_after)
    p.line_spacing = line_spacing
    if bullet_char:
        p_pr = p._p.get_or_add_pPr()
        p_pr.set("marL", "171450")
        p_pr.set("indent", "-171450")
        if bullet_color is not None:
            bu_clr = OxmlElement("a:buClr")
            srgb = OxmlElement("a:srgbClr")
            srgb.set("val", str(bullet_color))
            bu_clr.append(srgb)
            p_pr.append(bu_clr)
        bu_ch = OxmlElement("a:buChar")
        bu_ch.set("char", bullet_char)
        p_pr.append(bu_ch)
    for text, size_pt, color, font_name, is_bold in runs:
        run = p.add_run()
        run.text = text
        run.font.size = Pt(size_pt)
        run.font.color.rgb = color
        run.font.name = font_name
        run.font.bold = is_bold
    return p


def add_executive_chrome(
    slide: Any,
    kicker: str,
    title: str | None,
    footer_tag: str,
    page_num: int,
    *,
    subtitle: str | None = None,
    logo_path: str | Path | None = None,
    master_backed: bool = False,
) -> None:
    """Render CCBA Executive / Town Hall chrome with non-wrapping text boxes.

    When `master_backed=True` (slide created from `CCBA_Master_Template_v3.4.potx`),
    the fixed Slide Master shapes (logo, top-right red rule, bottom hairline, and
    centered tri-color slogan) are inherited automatically without duplication.
    """
    if not master_backed:
        resolved_logo = Path(logo_path) if logo_path else get_logo_asset_path("logo_ccba_full.png")
        if resolved_logo and resolved_logo.exists():
            slide.shapes.add_picture(
                str(resolved_logo),
                Inches(0.167),
                Inches(0.167),
                width=Inches(1.009),
                height=Inches(0.550),
            )

    kicker_tb = slide.shapes.add_textbox(Inches(7.604), Inches(0.44), Inches(5.00), Inches(0.28))
    kicker_tb.text_frame.word_wrap = True
    append_ooxml_bullet(
        kicker_tb.text_frame,
        [(kicker.upper(), 10.5, EXEC_CHROME, FONT_EXEC_SEMI, True)],
        bullet_char=None,
        space_after=0.0,
        align=PP_ALIGN.RIGHT,
        first=True,
    )
    if not master_backed:
        _add_styled_rect(slide, 11.404, 0.74, 1.20, 0.028, EXEC_RED)

    if title:
        t_tb = slide.shapes.add_textbox(Inches(0.729), Inches(0.98), Inches(11.875), Inches(0.62))
        t_tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            t_tb.text_frame,
            [(title, 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=0.0,
            first=True,
        )
    if subtitle:
        s_tb = slide.shapes.add_textbox(Inches(0.729), Inches(1.62), Inches(11.875), Inches(0.38))
        s_tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            s_tb.text_frame,
            [(subtitle, 14.0, EXEC_BODY, FONT_EXEC_REG, False)],
            bullet_char=None,
            space_after=0.0,
            first=True,
        )

    if not master_backed:
        _add_styled_rect(slide, 0.729, 6.82, 11.875, 0.015, EXEC_BORDER)
    f_tb = slide.shapes.add_textbox(Inches(0.729), Inches(6.92), Inches(4.15), Inches(0.30))
    append_ooxml_bullet(
        f_tb.text_frame,
        [(footer_tag.upper(), 8.8, EXEC_CHROME, FONT_EXEC_SEMI, False)],
        bullet_char=None,
        space_after=0.0,
        first=True,
    )
    if not master_backed:
        # Centered CCBA Brand v3.4 tri-color footer slogan
        s_footer = slide.shapes.add_textbox(Inches(5.05), Inches(6.91), Inches(3.25), Inches(0.30))
        append_ooxml_bullet(
            s_footer.text_frame,
            [
                ("Smarter", 9.0, COLOR_CCBA_DARK_BLUE, FONT_EXEC_SEMI, True),
                ("  ·  ", 9.0, EXEC_CHROME, FONT_EXEC_SEMI, True),
                ("Faster", 9.0, COLOR_IBST_RED, FONT_EXEC_SEMI, True),
                ("  ·  ", 9.0, EXEC_CHROME, FONT_EXEC_SEMI, True),
                ("Better", 9.0, COLOR_BIM_BRIGHT_BLUE, FONT_EXEC_SEMI, True),
            ],
            bullet_char=None,
            space_after=0.0,
            align=PP_ALIGN.CENTER,
            first=True,
        )
    p_tb = slide.shapes.add_textbox(Inches(11.804), Inches(6.88), Inches(0.80), Inches(0.34))
    append_ooxml_bullet(
        p_tb.text_frame,
        [(f"{page_num:02d}", 12.0, EXEC_DARK, FONT_EXEC_SEMI, True)],
        bullet_char=None,
        space_after=0.0,
        align=PP_ALIGN.RIGHT,
        first=True,
    )


def add_native_chart(
    slide: Any,
    chart_type: XL_CHART_TYPE,
    left: float,
    top: float,
    width: float,
    height: float,
    categories: Sequence[str],
    series_specs: Sequence[ChartSeriesSpec],
    *,
    show_legend: bool = False,
    show_value_axis: bool = False,
    number_format: str = "0.0",
    gap_width: int = 75,
) -> Any:
    """Insert a native editable PowerPoint chart with explicit `show_value=True` labels."""
    data = CategoryChartData()
    data.categories = list(categories)
    for spec in series_specs:
        data.add_series(spec.name, tuple(spec.values))

    chart = slide.shapes.add_chart(
        chart_type, Inches(left), Inches(top), Inches(width), Inches(height), data
    ).chart
    chart.has_title = False
    chart.has_legend = show_legend
    if show_legend:
        chart.legend.position = XL_LEGEND_POSITION.TOP
        chart.legend.include_in_layout = False
        chart.legend.font.name = FONT_EXEC_SEMI
        chart.legend.font.size = Pt(10.5)

    if chart_type != XL_CHART_TYPE.DOUGHNUT:
        chart.category_axis.has_major_gridlines = False
        chart.category_axis.tick_labels.font.name = FONT_EXEC_SEMI
        chart.category_axis.tick_labels.font.size = Pt(11.0)
        chart.category_axis.tick_labels.font.color.rgb = EXEC_DARK
        chart.value_axis.visible = show_value_axis
        chart.value_axis.has_major_gridlines = show_value_axis
        chart.plots[0].gap_width = gap_width

    plot = chart.plots[0]
    if chart_type != XL_CHART_TYPE.DOUGHNUT and any(s.show_data_labels for s in series_specs):
        plot.has_data_labels = True

    for s_idx, spec in enumerate(series_specs):
        ser = plot.series[s_idx]
        if spec.point_colors:
            for p_idx, p_col in enumerate(spec.point_colors):
                ser.points[p_idx].format.fill.solid()
                ser.points[p_idx].format.fill.fore_color.rgb = p_col
        elif spec.color is not None:
            ser.format.fill.solid()
            ser.format.fill.fore_color.rgb = spec.color
        if chart_type != XL_CHART_TYPE.DOUGHNUT:
            ser.data_labels.show_value = spec.show_data_labels
            if spec.show_data_labels:
                ser.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
                ser.data_labels.number_format = number_format
                ser.data_labels.font.name = FONT_EXEC_SEMI
                ser.data_labels.font.size = Pt(11.0)
                ser.data_labels.font.bold = True
                ser.data_labels.font.color.rgb = spec.color or EXEC_DARK
    return chart


def add_tricolor_slogan(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float = 0.65,
    *,
    font_size: float = 20.0,
    with_accent_bar: bool = True,
) -> Any:
    """Render official CCBA Brand v3.4 tri-color slogan (Smarter · Faster · Better)."""
    if with_accent_bar:
        seg_w = 0.60
        bar_x = left + (width - seg_w * 3) / 2.0
        for idx, col in enumerate((COLOR_CCBA_DARK_BLUE, COLOR_IBST_RED, COLOR_BIM_BRIGHT_BLUE)):
            _add_styled_rect(slide, bar_x + idx * seg_w, top, seg_w, 0.08, col)
        text_top = top + 0.24
    else:
        text_top = top

    tb = slide.shapes.add_textbox(Inches(left), Inches(text_top), Inches(width), Inches(height))
    tb.text_frame.word_wrap = True
    append_ooxml_bullet(
        tb.text_frame,
        [
            ("SMARTER", font_size, COLOR_CCBA_DARK_BLUE, FONT_EXEC_BLACK, False),
            ("  ·  ", font_size, EXEC_CHROME, FONT_EXEC_SEMI, True),
            ("FASTER", font_size, COLOR_IBST_RED, FONT_EXEC_BLACK, False),
            ("  ·  ", font_size, EXEC_CHROME, FONT_EXEC_SEMI, True),
            ("BETTER", font_size, COLOR_BIM_BRIGHT_BLUE, FONT_EXEC_BLACK, False),
        ],
        bullet_char=None,
        space_after=0.0,
        align=PP_ALIGN.CENTER,
        first=True,
    )
    return tb


def crop_browser_screenshot(
    src_path: str | Path,
    dst_path: str | Path,
    *,
    top_ratio: float = 0.09,
    bottom_ratio: float = 1.0,
) -> Path:
    """Crop browser chrome/bookmarks bar from a web screenshot before slide insertion."""
    if not (0.0 <= top_ratio < bottom_ratio <= 1.0):
        raise ValueError(f"Invalid crop ratios: top={top_ratio}, bottom={bottom_ratio}")
    src = Path(src_path)
    dst = Path(dst_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    from PIL import Image

    with Image.open(src) as img:
        w, h = img.size
        cropped = img.crop((0, int(h * top_ratio), w, int(h * bottom_ratio)))
        cropped.save(dst)
    return dst


def add_browser_showcase_frame(
    slide: Any,
    left: float,
    top: float,
    width: float,
    height: float,
    url_label: str,
    image_path: str | Path,
) -> None:
    """Wrap a cropped screenshot inside a minimalist browser frame keeping aspect ratio."""
    bar_h = 0.34
    _add_styled_rect(slide, left, top, width, height, EXEC_WHITE, border=EXEC_LINE, border_pt=1.1)
    _add_styled_rect(
        slide, left, top, width, bar_h, EXEC_SOFT_GRAY, border=EXEC_LINE, border_pt=0.7
    )
    for idx, dot_col in enumerate((EXEC_RED, EXEC_AMBER, EXEC_GREEN)):
        dot = slide.shapes.add_shape(
            MSO_SHAPE.OVAL,
            Inches(left + 0.14 + idx * 0.17),
            Inches(top + 0.11),
            Inches(0.10),
            Inches(0.10),
        )
        dot.fill.solid()
        dot.fill.fore_color.rgb = dot_col
        dot.line.fill.background()

    pill_w = min(width * 0.62, 4.40)
    pill = _add_styled_rect(
        slide,
        left + (width - pill_w) / 2.0,
        top + 0.05,
        pill_w,
        0.24,
        EXEC_WHITE,
        border=EXEC_BORDER,
        border_pt=0.6,
        rounded=True,
    )
    pill.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    append_ooxml_bullet(
        pill.text_frame,
        [(url_label, 8.8, EXEC_MUTED, FONT_EXEC_SEMI, False)],
        bullet_char=None,
        space_after=0.0,
        align=PP_ALIGN.CENTER,
        first=True,
    )

    img_file = Path(image_path)
    if img_file.exists():
        from PIL import Image

        with Image.open(img_file) as im:
            iw, ih = im.size
        avail_w = width - 0.06
        avail_h = height - bar_h - 0.06
        scale = min(avail_w / iw, avail_h / ih)
        draw_w, draw_h = iw * scale, ih * scale
        slide.shapes.add_picture(
            str(img_file),
            Inches(left + (width - draw_w) / 2.0),
            Inches(top + bar_h + (height - bar_h - draw_h) / 2.0),
            width=Inches(draw_w),
            height=Inches(draw_h),
        )


def add_photo_gallery_grid(
    slide: Any,
    tiles: Sequence[GalleryTileSpec],
    *,
    top: float = 2.12,
) -> None:
    """Render up to 6 labeled photo placeholder frames in a 3x2 appendix grid."""
    col_x = (0.729, 4.792, 8.854)
    row_y = (top, top + 2.30)
    for idx, tile in enumerate(tiles[:6]):
        tx, ty = col_x[idx % 3], row_y[idx // 3]
        _add_styled_rect(slide, tx, ty, 3.75, 2.12, EXEC_CARD, border=EXEC_BORDER)
        _add_styled_rect(slide, tx, ty, 3.75, 0.06, tile.accent_color)
        ph = _add_styled_rect(
            slide,
            tx + 0.14,
            ty + 0.16,
            3.47,
            1.36,
            EXEC_SOFT_GRAY,
            border=EXEC_CHROME,
            border_pt=1.0,
            rounded=True,
            dashed=True,
        )
        ph.text_frame.word_wrap = True
        ph.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        append_ooxml_bullet(
            ph.text_frame,
            [("KHUNG CHÈN ẢNH", 10.0, EXEC_NAVY, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=2.0,
            align=PP_ALIGN.CENTER,
            first=True,
        )
        append_ooxml_bullet(
            ph.text_frame,
            [(tile.tag, 10.0, EXEC_MUTED, FONT_EXEC_REG, False)],
            bullet_char=None,
            space_after=0.0,
            align=PP_ALIGN.CENTER,
        )
        cap = slide.shapes.add_textbox(
            Inches(tx + 0.14), Inches(ty + 1.56), Inches(3.47), Inches(0.50)
        )
        cap.text_frame.word_wrap = True
        cap.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        append_ooxml_bullet(
            cap.text_frame,
            [
                (f"{tile.tag}: ", 9.8, tile.accent_color, FONT_EXEC_SEMI, True),
                (tile.caption, 9.8, EXEC_BODY, FONT_EXEC_REG, False),
            ],
            bullet_char=None,
            space_after=0.0,
            line_spacing=1.12,
            first=True,
        )
