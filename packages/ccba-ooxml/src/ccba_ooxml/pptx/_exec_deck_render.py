"""Slide archetype renderers for the declarative YAML-IR `exec-deck` engine."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

from ._master_layouts import CCBALayout
from .executive import (
    EXEC_AMBER,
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
    add_browser_showcase_frame,
    add_executive_chrome,
    add_native_chart,
    add_photo_gallery_grid,
    add_tricolor_slogan,
    append_ooxml_bullet,
)
from .master_template import _set_ph_card_bullets, _set_ph_text

_COLOR_MAP: dict[str, RGBColor] = {
    "navy": EXEC_NAVY,
    "red": EXEC_RED,
    "blue": EXEC_BLUE,
    "green": EXEC_GREEN,
    "amber": EXEC_AMBER,
    "dark": EXEC_DARK,
    "muted": EXEC_MUTED,
    "gray": EXEC_CHROME,
}

_CHART_MAP: dict[str, XL_CHART_TYPE] = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "doughnut": XL_CHART_TYPE.DOUGHNUT,
}


def resolve_accent(name: str | None, default: RGBColor = EXEC_NAVY) -> RGBColor:
    """Resolve a semantic color token name (`navy`, `red`, `blue`, `green`, `amber`) to RGBColor."""
    if not name:
        return default
    return _COLOR_MAP.get(name.strip().lower(), default)


def _add_card(slide: Any, x: float, y: float, w: float, h: float, accent: RGBColor) -> None:
    """Add a clean CCBA Brand v3.4 light card with a top accent stripe."""
    card = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = EXEC_CARD
    card.line.color.rgb = EXEC_BORDER
    card.line.width = Pt(1.0)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()


def render_cover(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render an Executive Cover slide on `01_Title_Cover`."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TITLE_COVER])
    _set_ph_text(
        s,
        13,
        str(cfg.get("kicker", "BÁO CÁO CCBA")).upper(),
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(s, 14, str(cfg.get("date_line", "")), 15.0, EXEC_MUTED, FONT_EXEC_SEMI, True)
    title_lines = [str(cfg.get("title", "BÁO CÁO CCBA"))]
    if cfg.get("title_accent"):
        title_lines.append(str(cfg["title_accent"]))
    for ph in s.placeholders:
        if ph.placeholder_format.idx == 0:
            ph.text_frame.clear()
            append_ooxml_bullet(
                ph.text_frame,
                [(title_lines[0], 44.0, EXEC_NAVY, FONT_EXEC_BLACK, False)],
                bullet_char=None,
                space_after=4.0,
                first=True,
            )
            if len(title_lines) > 1:
                append_ooxml_bullet(
                    ph.text_frame,
                    [(title_lines[1], 42.0, EXEC_RED, FONT_EXEC_BLACK, False)],
                    bullet_char=None,
                    space_after=0.0,
                )
    _set_ph_text(s, 1, str(cfg.get("subtitle", "")), 18.0, EXEC_DARK, FONT_EXEC_SEMI, True)
    _add_footer_overlay(s, str(cfg.get("footer", footer_default)), page_num, dark=False)
    return s


def render_section_divider(
    prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str
) -> Any:
    """Render a full-bleed `#363883` dark section divider slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.SECTION_DIVIDER_DARK])
    _set_ph_text(
        s,
        13,
        str(cfg.get("kicker", "")).upper(),
        15.0,
        RGBColor(0x93, 0xC5, 0xFD),
        FONT_EXEC_SEMI,
        True,
    )
    _set_ph_text(s, 0, str(cfg.get("title", "")), 44.0, EXEC_WHITE, FONT_EXEC_BLACK, False)
    _set_ph_text(
        s, 1, str(cfg.get("summary", "")), 16.0, RGBColor(0xBF, 0xDB, 0xFE), FONT_EXEC_REG, False
    )
    _add_footer_overlay(s, str(cfg.get("footer", footer_default)), page_num, dark=True)
    return s


def render_agenda(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 4-item numbered executive agenda slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "NỘI DUNG")),
        str(cfg.get("title", "Bố Cục Trình Bày")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    items = cfg.get("items", [])[:4]
    defaults = (EXEC_NAVY, EXEC_RED, EXEC_BLUE, EXEC_DARK)
    for idx, item in enumerate(items):
        y = 2.25 + idx * 1.08
        col = resolve_accent(item.get("color"), defaults[idx % len(defaults)])
        circ = s.shapes.add_shape(
            MSO_SHAPE.OVAL, Inches(0.85), Inches(y + 0.06), Inches(0.68), Inches(0.68)
        )
        circ.fill.solid()
        circ.fill.fore_color.rgb = col
        circ.line.fill.background()
        circ.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        append_ooxml_bullet(
            circ.text_frame,
            [(f"{idx + 1:02d}", 16.0, EXEC_WHITE, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            align=PP_ALIGN.CENTER,
            space_after=0.0,
            first=True,
        )
        tb = s.shapes.add_textbox(Inches(1.78), Inches(y), Inches(10.65), Inches(0.92))
        tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            tb.text_frame,
            [(str(item.get("heading", "")), 17.0, EXEC_DARK, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=3.0,
            first=True,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(str(item.get("description", "")), 13.0, EXEC_BODY, FONT_EXEC_REG, False)],
            bullet_char=None,
            space_after=0.0,
        )
    return s


def render_kpi_cards(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 3-card executive KPI dashboard slide with optional takeaway strip."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "KPI")),
        str(cfg.get("title", "")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    cards = cfg.get("cards", [])[:3]
    xs = (0.729, 4.792, 8.854)
    defaults = (EXEC_NAVY, EXEC_GREEN, EXEC_RED)
    for idx, card in enumerate(cards):
        col = resolve_accent(card.get("color"), defaults[idx % 3])
        _add_card(s, xs[idx], 2.28, 3.75, 3.38, col)
        tb = s.shapes.add_textbox(Inches(xs[idx] + 0.22), Inches(2.54), Inches(3.31), Inches(2.96))
        tb.text_frame.word_wrap = True
        append_ooxml_bullet(
            tb.text_frame,
            [(str(card.get("label", "")).upper(), 10.5, EXEC_MUTED, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=10.0,
            first=True,
        )
        append_ooxml_bullet(
            tb.text_frame,
            [(str(card.get("value", "")), 36.0, col, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            space_after=8.0,
        )
        if card.get("delta"):
            append_ooxml_bullet(
                tb.text_frame,
                [(str(card["delta"]), 12.5, col, FONT_EXEC_SEMI, True)],
                bullet_char=None,
                space_after=12.0,
            )
        if card.get("detail"):
            append_ooxml_bullet(
                tb.text_frame,
                [(str(card["detail"]), 12.0, EXEC_BODY, FONT_EXEC_REG, False)],
                bullet_char=None,
                space_after=0.0,
            )

    if cfg.get("takeaway"):
        strip = s.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.729), Inches(5.90), Inches(11.875), Inches(0.66)
        )
        strip.adjustments[0] = 0.12
        strip.fill.solid()
        strip.fill.fore_color.rgb = RGBColor(0xEF, 0xF6, 0xFF)
        strip.line.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)
        strip.line.width = Pt(1.0)
        strip.text_frame.word_wrap = True
        strip.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        append_ooxml_bullet(
            strip.text_frame,
            [(str(cfg["takeaway"]), 12.5, EXEC_DARK, FONT_EXEC_SEMI, False)],
            bullet_char=None,
            space_after=0.0,
            first=True,
        )
    return s


def render_chart_focus(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 38% insight-card + 62% native editable chart slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "PHÂN TÍCH")),
        str(cfg.get("title", "")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    _add_card(s, 0.729, 2.20, 4.40, 4.34, resolve_accent(cfg.get("accent"), EXEC_NAVY))
    tb = s.shapes.add_textbox(Inches(0.95), Inches(2.44), Inches(3.96), Inches(3.96))
    tb.text_frame.word_wrap = True
    if cfg.get("insight_heading"):
        append_ooxml_bullet(
            tb.text_frame,
            [(str(cfg["insight_heading"]), 11.5, EXEC_NAVY, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            space_after=10.0,
            first=True,
        )
        first_b = False
    else:
        first_b = True
    for i, bullet in enumerate(cfg.get("insights", [])):
        append_ooxml_bullet(
            tb.text_frame,
            [(str(bullet), 12.5, EXEC_BODY, FONT_EXEC_REG, False)],
            bullet_color=EXEC_NAVY,
            space_after=8.0,
            first=(first_b and i == 0),
        )

    chart_cfg = cfg.get("chart", {})
    c_type = _CHART_MAP.get(
        str(chart_cfg.get("type", "column")).lower(), XL_CHART_TYPE.COLUMN_CLUSTERED
    )
    series_specs = [
        ChartSeriesSpec(
            name=str(ser.get("name", f"Series {i + 1}")),
            values=tuple(float(v) for v in ser.get("values", ())),
            color=resolve_accent(ser.get("color"), EXEC_NAVY if i == 0 else EXEC_BLUE),
            show_data_labels=bool(ser.get("show_data_labels", True)),
        )
        for i, ser in enumerate(chart_cfg.get("series", []))
    ]
    if series_specs:
        add_native_chart(
            s,
            c_type,
            5.42,
            2.20,
            7.18,
            4.34,
            [str(c) for c in chart_cfg.get("categories", [])],
            series_specs,
            show_legend=len(series_specs) > 1 or bool(chart_cfg.get("show_legend", False)),
            number_format=str(chart_cfg.get("number_format", "0.0")),
        )
    return s


def render_table_focus(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a native styled `#363883` table slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "SỐ LIỆU")),
        str(cfg.get("title", "")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    headers = [str(h) for h in cfg.get("headers", [])]
    rows = [[str(v) for v in r] for r in cfg.get("rows", [])]
    if not headers or not rows:
        return s
    tbl = s.shapes.add_table(
        len(rows) + 1,
        len(headers),
        Inches(0.729),
        Inches(2.24),
        Inches(11.875),
        Inches(min(4.20, 0.55 * (len(rows) + 1))),
    ).table
    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.fill.solid()
        cell.fill.fore_color.rgb = EXEC_NAVY
        append_ooxml_bullet(
            cell.text_frame,
            [(h, 11.5, EXEC_WHITE, FONT_EXEC_SEMI, True)],
            bullet_char=None,
            align=PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.RIGHT,
            space_after=0.0,
            first=True,
        )
    highlight_last = bool(cfg.get("highlight_last_row", True))
    for ri, row in enumerate(rows, start=1):
        is_last = highlight_last and ri == len(rows)
        for ci, val in enumerate(row[: len(headers)]):
            cell = tbl.cell(ri, ci)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = (
                RGBColor(0xEF, 0xF6, 0xFF)
                if is_last
                else (EXEC_CARD if ri % 2 == 0 else EXEC_WHITE)
            )
            append_ooxml_bullet(
                cell.text_frame,
                [
                    (
                        val,
                        11.5,
                        EXEC_NAVY if is_last else EXEC_DARK,
                        FONT_EXEC_SEMI if is_last else FONT_EXEC_REG,
                        is_last,
                    )
                ],
                bullet_char=None,
                align=PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.RIGHT,
                space_after=0.0,
                first=True,
            )
    return s


def render_two_column(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 2-column balanced split slide using Layout 04."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.TWO_COLUMN_SPLIT])
    _set_ph_text(
        s,
        13,
        str(cfg.get("kicker", "")).upper(),
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(s, 0, str(cfg.get("title", "")), 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False)
    _set_ph_text(s, 14, str(cfg.get("subtitle", "")), 14.0, EXEC_BODY)
    for idx, key in ((1, "left"), (2, "right")):
        col_cfg = cfg.get(key, {})
        _set_ph_card_bullets(
            s,
            idx,
            str(col_cfg.get("heading", "")),
            tuple(str(b) for b in col_cfg.get("bullets", [])),
            heading_color=resolve_accent(col_cfg.get("color"), EXEC_NAVY if idx == 1 else EXEC_RED),
        )
    _add_footer_overlay(s, str(cfg.get("footer", footer_default)), page_num, dark=False)
    return s


def render_four_grid(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 2x2 four-pillar grid slide using Layout 08."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.FOUR_GRID_PILLARS])
    _set_ph_text(
        s,
        13,
        str(cfg.get("kicker", "")).upper(),
        10.5,
        EXEC_CHROME,
        FONT_EXEC_SEMI,
        True,
        PP_ALIGN.RIGHT,
    )
    _set_ph_text(s, 0, str(cfg.get("title", "")), 30.0, EXEC_NAVY, FONT_EXEC_BLACK, False)
    _set_ph_text(s, 14, str(cfg.get("subtitle", "")), 14.0, EXEC_BODY)
    defaults = (EXEC_NAVY, EXEC_RED, EXEC_BLUE, EXEC_GREEN)
    for idx, card in enumerate(cfg.get("cards", [])[:4], start=1):
        _set_ph_card_bullets(
            s,
            idx,
            str(card.get("heading", "")),
            tuple(str(b) for b in card.get("bullets", [])),
            heading_color=resolve_accent(card.get("color"), defaults[idx - 1]),
            body_size=12.0,
        )
    _add_footer_overlay(s, str(cfg.get("footer", footer_default)), page_num, dark=False)
    return s


def render_chevrons(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 4-pillar Chevron progression slide with optional bottom gap pill."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "CHIẾN LƯỢC")),
        str(cfg.get("title", "")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    fills = (EXEC_SOFT_GRAY, RGBColor(0xEF, 0xF6, 0xFF), RGBColor(0xDB, 0xEA, 0xFE), EXEC_NAVY)
    xs = (0.729, 3.737, 6.745, 9.753)
    for idx, item in enumerate(cfg.get("pillars", [])[:4]):
        fill_c = fills[idx]
        shp = s.shapes.add_shape(
            MSO_SHAPE.CHEVRON, Inches(xs[idx]), Inches(2.26), Inches(2.852), Inches(2.90)
        )
        shp.adjustments[0] = 0.14
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_c
        shp.line.fill.background()
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left, tf.margin_right = Inches(0.32), Inches(0.24)
        is_dark = fill_c == EXEC_NAVY
        append_ooxml_bullet(
            tf,
            [
                (
                    str(item.get("tag", f"NHÓM 0{idx + 1}")),
                    10.0,
                    RGBColor(0x93, 0xC5, 0xFD) if is_dark else EXEC_NAVY,
                    FONT_EXEC_SEMI,
                    True,
                )
            ],
            bullet_char=None,
            space_after=5.0,
            first=True,
        )
        append_ooxml_bullet(
            tf,
            [
                (
                    str(item.get("title", "")),
                    15.0,
                    EXEC_WHITE if is_dark else EXEC_DARK,
                    FONT_EXEC_BLACK,
                    False,
                )
            ],
            bullet_char=None,
            space_after=6.0,
        )
        append_ooxml_bullet(
            tf,
            [
                (
                    str(item.get("body", "")),
                    10.8,
                    RGBColor(0xBF, 0xDB, 0xFE) if is_dark else EXEC_BODY,
                    FONT_EXEC_REG,
                    False,
                )
            ],
            bullet_char=None,
            space_after=0.0,
        )

    if cfg.get("gap_pill"):
        bar = s.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(2.50), Inches(5.84), Inches(8.33), Inches(0.05)
        )
        bar.fill.solid()
        bar.fill.fore_color.rgb = EXEC_LINE
        bar.line.fill.background()
        pill = s.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(3.85), Inches(5.46), Inches(5.63), Inches(0.80)
        )
        pill.adjustments[0] = 0.25
        pill.fill.solid()
        pill.fill.fore_color.rgb = RGBColor(0xFE, 0xE2, 0xE2)
        pill.line.color.rgb = EXEC_RED
        pill.line.width = Pt(1.4)
        pill.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        append_ooxml_bullet(
            pill.text_frame,
            [(str(cfg["gap_pill"]), 13.0, EXEC_RED, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            align=PP_ALIGN.CENTER,
            space_after=0.0,
            first=True,
        )
    return s


def render_browser_showcase(
    prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str, base_dir: Path
) -> Any:
    """Render a left-highlights + right browser-framed screenshot showcase slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "PHỤ LỤC")),
        str(cfg.get("title", "")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    _add_card(s, 0.729, 2.20, 4.25, 4.34, EXEC_NAVY)
    tb = s.shapes.add_textbox(Inches(0.95), Inches(2.44), Inches(3.82), Inches(3.92))
    tb.text_frame.word_wrap = True
    for i, b in enumerate(cfg.get("bullets", [])):
        append_ooxml_bullet(
            tb.text_frame,
            [(str(b), 12.0, EXEC_BODY, FONT_EXEC_REG, False)],
            bullet_color=EXEC_NAVY,
            space_after=8.0,
            first=(i == 0),
        )

    img_raw = cfg.get("image")
    if img_raw:
        img_path = Path(str(img_raw))
        if not img_path.is_absolute():
            img_path = (base_dir / img_path).resolve()
        if img_path.is_file():
            add_browser_showcase_frame(
                s, 5.22, 2.20, 7.38, 4.34, str(cfg.get("url_label", "")), img_path
            )
    return s


def render_photo_gallery(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render a 3x2 appendix photo placeholder gallery slide."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "PHỤ LỤC ẢNH")),
        str(cfg.get("title", "Hình Ảnh Hoạt Động")),
        str(cfg.get("footer", footer_default)),
        page_num,
        subtitle=cfg.get("subtitle"),
        master_backed=True,
    )
    tiles = [
        GalleryTileSpec(
            tag=str(t.get("tag", "")),
            caption=str(t.get("caption", "")),
            accent_color=resolve_accent(t.get("color"), EXEC_NAVY),
        )
        for t in cfg.get("tiles", [])[:6]
    ]
    if tiles:
        add_photo_gallery_grid(s, tiles)
    return s


def render_closing(prs: Any, cfg: dict[str, Any], page_num: int, footer_default: str) -> Any:
    """Render an Executive Closing slide with tri-color CCBA Brand v3.4 slogan."""
    s = prs.slides.add_slide(prs.slide_layouts[CCBALayout.BLANK_CHROME])
    add_executive_chrome(
        s,
        str(cfg.get("kicker", "KẾT THÚC")),
        None,
        str(cfg.get("footer", footer_default)),
        page_num,
        master_backed=True,
    )
    tb = s.shapes.add_textbox(Inches(0.729), Inches(2.05), Inches(11.875), Inches(2.10))
    tb.text_frame.word_wrap = True
    tb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    append_ooxml_bullet(
        tb.text_frame,
        [(str(cfg.get("title", "TRÂN TRỌNG CẢM ƠN")), 50.0, EXEC_NAVY, FONT_EXEC_BLACK, False)],
        bullet_char=None,
        align=PP_ALIGN.CENTER,
        space_after=6.0,
        first=True,
    )
    if cfg.get("subtitle"):
        append_ooxml_bullet(
            tb.text_frame,
            [(str(cfg["subtitle"]), 32.0, EXEC_RED, FONT_EXEC_BLACK, False)],
            bullet_char=None,
            align=PP_ALIGN.CENTER,
            space_after=0.0,
        )
    add_tricolor_slogan(s, 0.729, 4.36, 11.875, 0.60, font_size=20.0, with_accent_bar=True)
    cap_tb = s.shapes.add_textbox(Inches(0.729), Inches(5.16), Inches(11.875), Inches(0.45))
    cap_tb.text_frame.word_wrap = True
    append_ooxml_bullet(
        cap_tb.text_frame,
        [
            (
                str(
                    cfg.get(
                        "unit_caption",
                        "TRUNG TÂM TƯ VẤN VÀ ỨNG DỤNG BIM TRONG XÂY DỰNG (CCBA) — VIỆN KHCN XÂY DỰNG",
                    )
                ),
                12.5,
                EXEC_MUTED,
                FONT_EXEC_SEMI,
                False,
            )
        ],
        bullet_char=None,
        align=PP_ALIGN.CENTER,
        space_after=0.0,
        first=True,
    )
    return s


def _add_footer_overlay(slide: Any, footer_tag: str, page_num: int, *, dark: bool) -> None:
    """Render left footer tag and right 2-digit page number cleanly on placeholder slides."""
    f_col = RGBColor(0xBF, 0xDB, 0xFE) if dark else EXEC_CHROME
    p_col = EXEC_WHITE if dark else EXEC_DARK
    ftb = slide.shapes.add_textbox(Inches(0.729), Inches(6.92), Inches(4.25), Inches(0.30))
    append_ooxml_bullet(
        ftb.text_frame,
        [(footer_tag.upper(), 8.6, f_col, FONT_EXEC_SEMI, False)],
        bullet_char=None,
        space_after=0.0,
        first=True,
    )
    ptb = slide.shapes.add_textbox(Inches(11.804), Inches(6.88), Inches(0.80), Inches(0.34))
    append_ooxml_bullet(
        ptb.text_frame,
        [(f"{page_num:02d}", 12.0, p_col, FONT_EXEC_SEMI, True)],
        bullet_char=None,
        align=PP_ALIGN.RIGHT,
        space_after=0.0,
        first=True,
    )
