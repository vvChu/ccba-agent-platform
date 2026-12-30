# Copyright (c) 2026 CCBA. All rights reserved.
"""Unit tests for OKF v2.5 Wave 2 Visual Blind-Spot Deep Seams."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
import pytest

from ccba_legal import (
    can_safely_expand_stacked_table,
    classify_pdf_origin,
    classify_table_cell_media,
    iter_raw_math_spans,
    unfold_two_up_parallel_table,
)
from ccba_legal.packager.index_builder import _safe_truncate_markdown_inline


def test_iter_raw_math_spans_catches_dual_backtick_and_multiline_cot() -> None:
    """Ensure dual backticks across table cells do not mask `$` CoT leaks."""
    md = (
        "| $` delimiters as requested.$ | $0,75 + 0,02 ` as requested.$ |\n"
        "Normal code `$HOME` and unclosed ` literal then $a + b = c$\n"
        "   ````python\n"
        "   x = '$ignored$'\n"
        "   ````\n"
        "Multiline leak: $`.\n\nDraft: `$ end.\n"
    )
    spans = iter_raw_math_spans(md)
    assert len(spans) == 4
    assert spans[0] == ("inline", 1, "` delimiters as requested.")
    assert spans[1] == ("inline", 1, "0,75 + 0,02 ` as requested.")
    assert spans[2] == ("inline", 2, "a + b = c")
    assert spans[3][0] == "inline"
    assert "\n\nDraft: `" in spans[3][2]


def test_safe_truncate_markdown_inline_never_slices_inside_math() -> None:
    """Prevent `index.md` truncation from slicing inside `$...$` or right after `$$`."""
    title = "Bảng 9 - Giới hạn độ bền kéo và cường độ tính toán của bê tông nặng $R_{b,ser}$ và $R_{bt,ser}$ theo cấp độ bền"
    cut = _safe_truncate_markdown_inline(title, 73)  # index 73 lands right inside `$R_{b,ser}$`
    spans = iter_raw_math_spans(cut)
    assert all(inner != "__UNCLOSED__" for _, _, inner in spans)

    disp = "Mục 4.2 — Công thức tổng quát $$\\sigma = \\frac{N}{A} + \\frac{M}{W}$$ cho cấu kiện chịu nén lệch tâm"
    cut_disp = _safe_truncate_markdown_inline(disp, 32)  # right after opening `$$`
    assert all(inner != "__UNCLOSED__" for _, _, inner in iter_raw_math_spans(cut_disp))


def test_classify_table_cell_media_2d_headers_and_formula_guard() -> None:
    """Verify 2D column + transposed row header routing and `{cases}` formula column protection."""
    assert classify_table_cell_media("Sơ đồ tiết diện và độ lệch tâm", "1") == "CELL_DIAGRAM"
    assert classify_table_cell_media("Hình dạng tiết diện", "2. Chữ T") == "CELL_DIAGRAM"
    assert classify_table_cell_media("Tiết diện", "1") == "CELL_DIAGRAM"
    assert classify_table_cell_media("Loại tiết diện", "1") == "CELL_FORMULA"
    # Transposed row-header sketch rows (`Bảng 31`, `Bảng G.6`, `Bảng L.1`)
    assert classify_table_cell_media("1,0", "Sơ đồ liên kết hai đầu cột") == "CELL_DIAGRAM"
    assert (
        classify_table_cell_media("Bu lông — chữ L", "Dạng cấu tạo của bu lông") == "CELL_DIAGRAM"
    )
    # Tall `{cases}` equations inside `Giá trị...` / `Hệ số...` columns MUST remain CELL_FORMULA
    assert (
        classify_table_cell_media("Giá trị các hệ số — β khi > 3,14", "Sơ đồ 1") == "CELL_FORMULA"
    )
    assert classify_table_cell_media("Hệ số µ", "1. Khung tự do") == "CELL_FORMULA"


def test_unfold_two_up_parallel_table_unfolds_d1_and_rejects_overlapping_keys() -> None:
    """Verify 5-key lossless unfolding on `Bảng D.1` and rejection of Before/After grids."""
    hdrs = [
        "Độ mảnh quy ước $\\bar{\\lambda}$",
        "Giá trị φ — a",
        "Giá trị φ — b",
        "Giá trị φ — c",
        "Độ mảnh quy ước $\\bar{\\lambda}$",
        "Giá trị φ — a",
        "Giá trị φ — b",
        "Giá trị φ — c",
    ]
    rows = [
        [
            "0,4<br>0,6<br>0,8",
            "1,000<br>0,994<br>0,981",
            "1,000<br>0,986<br>0,967",
            "0,984<br>0,956<br>0,929",
            "4,6<br>4,8",
            "0,359<br>0,330",
            "0,359<br>0,330",
            "0,329<br>0,308",
        ],
        [
            "0,4<br>0,6<br>0,8",
            "1,000<br>0,994<br>0,981",
            "1,000<br>0,986<br>0,967",
            "0,984<br>0,956<br>0,929",
            "5,8<br>6,0",
            "0,226<br>0,211",
            "0,226<br>0,211",
            "0,226<br>0,211",
        ],
    ]
    ok, new_h, new_r = unfold_two_up_parallel_table(hdrs, rows)
    assert ok is True
    assert len(new_h) == 4
    assert len(new_r) == 7  # 3 deduplicated left + 2 + 2 right
    assert [r[0] for r in new_r] == ["0,4", "0,6", "0,8", "4,6", "4,8", "5,8", "6,0"]

    # Overlapping Before/After keys MUST be rejected
    overlap_rows = [
        ["0,4<br>0,6<br>0,8", "1,0<br>0,9<br>0,8", "1,0<br>0,9<br>0,8", "1,0<br>0,9<br>0,8"] * 2
    ]
    ok_ov, _, _ = unfold_two_up_parallel_table(hdrs, overlap_rows)
    assert ok_ov is False


def test_one_to_k_full_grammar_and_per_row_exempt_indices() -> None:
    """Verify `1-to-K` full-segment quantitative grammar and per-row `exempt_row_indices`."""
    rows = [
        [
            "$\\delta = -1{,}0$",
            "1<br>2<br>3<br>4",
            "0,10<br>0,15<br>0,20<br>0,25",
            "0,30<br>0,35<br>0,40<br>0,45",
        ]
    ]
    ok, exp, keep = can_safely_expand_stacked_table(rows)
    assert ok is True and not keep
    assert len(exp) == 4
    assert all(r[0] == "$\\delta = -1{,}0$" for r in exp)
    assert [r[2] for r in exp] == ["0,10", "0,15", "0,20", "0,25"]

    # Prose in trailing column MUST reject 1-to-K
    bad_rows = [
        [
            "Nhóm 1",
            "1<br>2<br>3<br>4",
            "Kiểm tra bulông<br>Kiểm tra mối hàn<br>Sơn chống gỉ<br>Nghiệm thu",
            "0,10<br>0,15<br>0,20<br>0,25",
        ]
    ]
    ok_bad, _, _ = can_safely_expand_stacked_table(bad_rows)
    assert ok_bad is False

    # Per-row exempt_row_indices skips row 0 while still detecting unexpanded row 1
    mixed = [
        bad_rows[0],
        rows[0],
    ]
    ok_ex, exp_ex, _ = can_safely_expand_stacked_table(mixed, exempt_row_indices={0})
    assert ok_ex is True
    assert len(exp_ex) == 5


@pytest.mark.parametrize(
    ("producer", "with_sig", "expected"),
    [
        ("Microsoft® Word for Microsoft 365", False, "docx_vector_rendered"),
        ("LibreOffice 24.2", False, "docx_vector_rendered"),
        ("ABBYY FineReader 14", False, "born_digital_vector_pdf"),
        ("Microsoft® Word 2021; modified using iText", True, "born_digital_signed_pdf"),
    ],
)
def test_classify_pdf_origin_pkcs7_precedence_and_office_producer(
    tmp_path: Path, producer: str, with_sig: bool, expected: str
) -> None:
    """Ensure PKCS#7 wins unconditionally and unsigned Word/LibreOffice PDFs map to docx_vector_rendered."""
    pdf_p = tmp_path / "doc.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(
        fitz.Rect(50, 50, 540, 750),
        "Cong hoa xa hoi chu nghia Viet Nam Doc lap Tu do Hanh phuc " * 20,
    )
    doc.set_metadata({"producer": producer, "creator": producer})
    doc.save(pdf_p)
    doc.close()

    if with_sig:
        raw = (
            pdf_p.read_bytes()
            + b"\n% /Type /Sig /SubFilter /adbe.pkcs7.detached /ByteRange [0 10 20 30]\n"
        )
        pdf_p.write_bytes(raw)

    # Even if declared_origin was 'docx_vector_rendered', PKCS#7 signature must win!
    origin = classify_pdf_origin(
        pdf_p,
        declared_origin="docx_vector_rendered" if with_sig else "born_digital_vector_pdf",
    )
    assert origin == expected

    # Inside a bundle's sources/ folder without any .docx/.doc or _raw_scan.pdf, an unsigned
    # PDF-only asset is an upstream born_digital_vector_pdf (unless PKCS#7 signed).
    if not with_sig and expected == "docx_vector_rendered":
        src_dir = tmp_path / "sources"
        src_dir.mkdir(exist_ok=True)
        pdf_only = src_dir / "pdf_only.pdf"
        pdf_only.write_bytes(pdf_p.read_bytes())
        assert classify_pdf_origin(pdf_only) == "born_digital_vector_pdf"
        (src_dir / "pdf_only.docx").write_bytes(b"PK\x03\x04")
        assert classify_pdf_origin(pdf_only) == "docx_vector_rendered"


def test_wave2_post_impl_hardening_pkcs7_short_symlink_prune_json_and_lexer(
    tmp_path: Path,
) -> None:
    """Cover Post-Impl review invariants: short-text PKCS#7, symlink parent, CSV-cited PNG, dup JSON keys, lexer, and truncation."""
    from ccba_legal.converters._table_cell_media_router import (
        _resolve_existing_csv_stem,
        _save_media_bytes_as_png,
    )
    from ccba_legal.converters._vision_tiny_preprocessor import unique_json_headers
    from ccba_legal.figure_extractor import scan_and_prune_orphan_figures
    from ccba_legal.packager.index_builder import _safe_truncate_markdown_inline

    # 1. PKCS#7 wins even when extracted text has < 200 characters
    short_pdf = tmp_path / "short_signed.pdf"
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_textbox(fitz.Rect(50, 50, 300, 150), "Ky so")
    doc.save(short_pdf)
    doc.close()
    short_pdf.write_bytes(
        short_pdf.read_bytes()
        + b"\n% /Type /Sig /SubFilter /adbe.pkcs7.detached /ByteRange [0 1 2 3]\n"
    )
    assert classify_pdf_origin(short_pdf) == "born_digital_signed_pdf"

    # 2. Symlinked parent directory (figures/images -> outside) must be rejected
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    bundle = tmp_path / "b_sym"
    (bundle / "figures").mkdir(parents=True)
    (bundle / "figures" / "images").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        _save_media_bytes_as_png(
            b"not-an-image", "png", bundle / "figures" / "images" / "x.png", allowed_root=bundle
        )

    # 3. scan_and_prune_orphan_figures must keep tbl_*.png cited in CSV [Sơ đồ: figures/images/...]
    b_keep = tmp_path / "b_keep"
    (b_keep / "figures" / "images").mkdir(parents=True)
    (b_keep / "tables" / "csv").mkdir(parents=True)
    kept_png = b_keep / "figures" / "images" / "tbl_d_2_abc1234567.png"
    orphan_png = b_keep / "figures" / "images" / "tbl_d_2_deadbeef00.png"
    kept_png.write_bytes(b"\x89PNG\r\n")
    orphan_png.write_bytes(b"\x89PNG\r\n")
    (b_keep / "tables" / "csv" / "bang_d_2.csv").write_text(
        "col\n[Sơ đồ: figures/images/tbl_d_2_abc1234567.png]\n", encoding="utf-8"
    )
    res_prune = scan_and_prune_orphan_figures(b_keep, prune=True)
    assert kept_png.is_file() and not orphan_png.exists()
    assert res_prune["pruned_count"] == 1

    # 4. _resolve_existing_csv_stem must NOT clobber bang_h when distinct table 'H' exists
    (b_keep / "tables" / "csv" / "bang_h.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    assert _resolve_existing_csv_stem(b_keep, "H.1", {"H", "H.1"}) is None
    assert _resolve_existing_csv_stem(b_keep, "H.1", {"H.1"}) == "bang_h"

    # 5. unique_json_headers preserves duplicate headers and avoids _row_id collision
    assert unique_json_headers(["_row_id", "A", "A", ""]) == [
        "col__row_id",
        "A",
        "A (2)",
        "col_4",
    ]

    # 6. iter_raw_math_spans: 4-space indented ``` is NOT a fence, trailing text doesn't close fence, unclosed $$ doesn't drop later $
    lexer_sample = (
        "    ```\n$in_4space_indent$\n    ```\n"
        "```text\n$inside_real_fence$\n``` trailing_not_close\n$still_inside_fence$\n```\n"
        "$$unclosed_display\n$later_inline_caught$\n"
    )
    l_spans = iter_raw_math_spans(lexer_sample)
    assert ("inline", 2, "in_4space_indent") in l_spans
    assert not any("inside" in s[2] for s in l_spans)
    assert ("display", 9, "__UNCLOSED__") in l_spans
    assert ("inline", 10, "later_inline_caught") in l_spans

    # 7. _safe_truncate_markdown_inline bounds length even when starting with unclosed or huge math
    long_unclosed = "$" + ("x + y " * 30)
    tr_u = _safe_truncate_markdown_inline(long_unclosed, 40)
    assert len(tr_u) <= 45 and not any(x[2] == "__UNCLOSED__" for x in iter_raw_math_spans(tr_u))
    long_closed = "$" + ("x + y " * 30) + "$ tail"
    tr_c = _safe_truncate_markdown_inline(long_closed, 40)
    assert tr_c == "[công thức]…"


def test_prose_bounded_figure_zone_does_not_steal_equation_and_gfm_sodo_idempotency(
    tmp_path: Path,
) -> None:
    """Ensure `collect_contiguous_figure_zone` drops leading wide equation after `:` prose and `format_gfm_grid_for_md` normalizes `[Sơ đồ: ...]`."""
    import io as _io
    import zipfile

    from docx import Document
    from docx.shared import Inches
    from PIL import Image as _Image

    from ccba_legal.converters._standard_visual_rehydrator import (
        _clean_ghost_figure_tables_and_restore_eq_tags,
    )
    from ccba_legal.converters._table_cell_media_router import (
        classify_table_cell_media,
        extract_docx_table_cell_diagrams,
    )
    from ccba_legal.converters._vision_tiny_preprocessor import format_gfm_grid_for_md
    from ccba_legal.figure_extractor import (
        collect_contiguous_figure_zone,
        parse_table_figures,
        render_figure_zone_png,
    )

    # 1. Build a mini DOCX mimicking D.6.4 + Equation (D.4) (320x72) + Diagram Hình D.1 (105x148) + Caption
    docx_p = tmp_path / "d64.docx"
    doc = Document()
    doc.add_paragraph("D.6.4 Tính toán ổn định với c_max được tính theo công thức:")

    eq_buf = _io.BytesIO()
    _Image.new("RGB", (320, 72), (255, 255, 255)).save(eq_buf, format="PNG")
    eq_buf.seek(0)
    p_eq = doc.add_paragraph()
    p_eq.add_run().add_picture(eq_buf, width=Inches(3.2))

    fig_buf = _io.BytesIO()
    _Image.new("RGB", (105, 148), (240, 240, 240)).save(fig_buf, format="PNG")
    fig_buf.seek(0)
    p_fig = doc.add_paragraph()
    p_fig.add_run().add_picture(fig_buf, width=Inches(1.1))

    doc.add_paragraph("Hình D.1 - Sơ đồ tiết diện cấu kiện được liên kết dọc theo cánh")
    doc.save(docx_p)

    doc_reloaded = Document(str(docx_p))
    body_els = list(doc_reloaded.element.body.iterchildren())
    cap_idx = next(idx for idx, el in enumerate(body_els) if "Hình D.1" in "".join(el.itertext()))
    with zipfile.ZipFile(docx_p, "r") as zf:
        zone_items, lead_txt = collect_contiguous_figure_zone(
            body_els, cap_idx, doc_reloaded.part.rels, zf, fig_tag="D.1"
        )
        assert "công thức:" in lead_txt
        assert len(zone_items) == 1
        _rid, full_m, _cap = zone_items[0]
        with _Image.open(_io.BytesIO(zf.read(full_m))) as picked_im:
            assert picked_im.size == (105, 148)

    # 2. Idempotent CELL_DIAGRAM classification on `[Sơ đồ: figures/images/...]` & few-shot leak
    assert (
        classify_table_cell_media("Loại tải trọng trong nhịp", "1. Không có điểm") == "CELL_DIAGRAM"
    )
    assert (
        classify_table_cell_media("Col", "Row", "[Sơ đồ: figures/images/tbl_f_1_8cae7043a7.png]")
        == "CELL_DIAGRAM"
    )
    gfm = format_gfm_grid_for_md(
        [
            ["H1", "H2"],
            ["1", "[Sơ đồ: figures/images/tbl_d_5_abc.png]"],
            ["2", "[Sơ đồ: ../figures/images/tbl_d_5_abc.png]"],
        ],
        "../",
    )
    assert "![Sơ đồ](../figures/images/tbl_d_5_abc.png)" in gfm
    assert "| 2 | ↳ |" in gfm

    # 3. 1-to-K grouped col-0 diagram cell (Bảng D.5 bending-moment diagram pattern: 120x64 image in col 0, 7 <w:p> in col 1..2)
    d5_docx = tmp_path / "d5.docx"
    d5 = Document()
    d5.add_paragraph("Bảng D.5 - Độ lệch tâm tương đối quy đổi")
    tbl = d5.add_table(rows=2, cols=3)
    tbl.rows[0].cells[0].text = "δ = M2/M1"
    tbl.rows[0].cells[1].text = "λ"
    tbl.rows[0].cells[2].text = "Giá trị mef"
    mom_buf = _io.BytesIO()
    _Image.new("RGB", (124, 60), (245, 245, 245)).save(mom_buf, format="PNG")
    mom_buf.seek(0)
    tbl.rows[1].cells[0].paragraphs[0].add_run().add_picture(mom_buf, width=Inches(1.2))
    tbl.rows[1].cells[1].paragraphs[0].text = "1"
    tbl.rows[1].cells[2].paragraphs[0].text = "0,10"
    for k in range(2, 5):
        tbl.rows[1].cells[1].add_paragraph(str(k))
        tbl.rows[1].cells[2].add_paragraph(f"0,{k}0")
    d5.save(d5_docx)
    extracted_d5 = extract_docx_table_cell_diagrams(d5_docx, tmp_path / "imgs_d5")
    assert len(extracted_d5) == 1
    assert "tbl_d_5_" in next(iter(extracted_d5.values()))

    # 4. Wide equation strip (220x50, w/h=4.4 > 2.9) in col 0 of 1-to-K row must NOT be misrouted as diagram
    eq_tbl_docx = tmp_path / "eq1tok.docx"
    deq = Document()
    deq.add_paragraph("Bảng X.1 - Kiểm tra dải công thức rộng")
    t_eq = deq.add_table(rows=2, cols=3)
    t_eq.rows[0].cells[0].text = "δ = M2/M1"
    t_eq.rows[0].cells[1].text = "λ"
    t_eq.rows[0].cells[2].text = "mef"
    wide_eq = _io.BytesIO()
    _Image.new("RGB", (220, 50), (255, 255, 255)).save(wide_eq, format="PNG")
    wide_eq.seek(0)
    t_eq.rows[1].cells[0].paragraphs[0].add_run().add_picture(wide_eq, width=Inches(2.2))
    for k in range(1, 5):
        if k == 1:
            t_eq.rows[1].cells[1].paragraphs[0].text = "1"
            t_eq.rows[1].cells[2].paragraphs[0].text = "0,10"
        else:
            t_eq.rows[1].cells[1].add_paragraph(str(k))
            t_eq.rows[1].cells[2].add_paragraph(f"0,{k}0")
    deq.save(eq_tbl_docx)
    assert extract_docx_table_cell_diagrams(eq_tbl_docx, tmp_path / "imgs_eq") == {}

    # 5. Multi-panel `(a)`/`(b)` backward scan + equation drop before `(a)` + non-colon wide panel preserved + symlink containment
    mp_docx = tmp_path / "multipanel.docx"
    dmp = Document()
    dmp.add_paragraph("Hình minh họa không có dấu hai chấm.")
    p_w1 = dmp.add_paragraph()
    b_w1 = _io.BytesIO()
    _Image.new("RGB", (300, 70), (235, 235, 235)).save(b_w1, format="PNG")
    b_w1.seek(0)
    p_w1.add_run().add_picture(b_w1, width=Inches(3.0))
    dmp.add_paragraph("(a) Sơ đồ thứ nhất")
    p_w2 = dmp.add_paragraph()
    b_w2 = _io.BytesIO()
    _Image.new("RGB", (180, 140), (225, 225, 225)).save(b_w2, format="PNG")
    b_w2.seek(0)
    p_w2.add_run().add_picture(b_w2, width=Inches(1.8))
    dmp.add_paragraph("(b) Sơ đồ thứ hai")
    dmp.add_paragraph("Hình 99 - Sơ đồ đa phần")
    dmp.save(mp_docx)
    dmp_rel = Document(str(mp_docx))
    mp_els = list(dmp_rel.element.body.iterchildren())
    mp_cap = next(i for i, e in enumerate(mp_els) if "Hình 99" in "".join(e.itertext()))
    with zipfile.ZipFile(mp_docx, "r") as zf_mp:
        mp_zone, _ = collect_contiguous_figure_zone(
            mp_els, mp_cap, dmp_rel.part.rels, zf_mp, fig_tag="99"
        )
        assert len(mp_zone) == 2  # Neither wide panel 1 nor panel above (a)/(b) was dropped!
        sym_bundle = tmp_path / "sym_fig_bundle"
        (sym_bundle / "figures").mkdir(parents=True)
        outside_fig = tmp_path / "outside_fig_dir"
        outside_fig.mkdir()
        (sym_bundle / "figures" / "images").symlink_to(outside_fig, target_is_directory=True)
        with pytest.raises(ValueError, match="symlink"):
            render_figure_zone_png(
                mp_zone,
                zf_mp,
                sym_bundle / "figures" / "images" / "hinh_99.png",
                allowed_root=sym_bundle,
            )

    # 6. Cyrillic `а)` sub-caption folding in parse_table_figures + ghost sub-caption GFM stripping + DOCX equation tag restoration
    cyr_docx = tmp_path / "cyr_fig.docx"
    dc = Document()
    tbl_c = dc.add_table(rows=2, cols=2)
    b_c1, b_c2 = _io.BytesIO(), _io.BytesIO()
    _Image.new("RGB", (200, 130), (240, 240, 240)).save(b_c1, format="PNG")
    _Image.new("RGB", (200, 130), (230, 230, 230)).save(b_c2, format="PNG")
    b_c1.seek(0)
    b_c2.seek(0)
    tbl_c.rows[0].cells[0].paragraphs[0].add_run().add_picture(b_c1, width=Inches(1.5))
    tbl_c.rows[0].cells[1].paragraphs[0].add_run().add_picture(b_c2, width=Inches(1.5))
    tbl_c.rows[1].cells[0].text = "\u0430) Nút chữ K tam giác"
    tbl_c.rows[1].cells[1].text = "b) Nút chữ K xiên"
    dc.save(cyr_docx)
    dc_rel = Document(str(cyr_docx))
    parsed_cyr = parse_table_figures(dc_rel.tables[0]._tbl)
    assert [cap for _, cap in parsed_cyr] == ["a) Nút chữ K tam giác", "b) Nút chữ K xiên"]

    sample_md = (
        "\u0430) Phản lực biên:\n\n"
        '<a id="formula-i_1"></a>\n$$P_1 \\le t^2 f_{yd}$$\n\n'
        "b) \\- Phản lực trung gian:\n\n"
        "| \u0430) Nút chữ K tam giác | b) Nút chữ K xiên |  |\n| :--- | :--- | :--- |\n\n"
        '<a id="hinh-i_2"></a>\n\n<p align="center">\n\n![Hình I.2](../figures/images/hinh_i_2.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình I.2 — Nút giàn</strong></p>\n\n'
        "**CHÚ THÍCH:** Không thể hiện mặt bích.\n\n"
        "c) \\- Nút gối tựa\n\n"
        '<p align="center"><strong>Hình I.2 (kết thúc)</strong></p>\n'
    )
    cleaned_md, n_fix = _clean_ghost_figure_tables_and_restore_eq_tags(
        sample_md, {"I.1"}, stitched_subcaps={"c) Nút gối tựa"}
    )
    assert n_fix >= 3
    assert "\\qquad (I.1)" in cleaned_md
    assert "| :--- |" not in cleaned_md
    assert "(kết thúc)" not in cleaned_md
    assert "c) Nút gối tựa" not in cleaned_md
    # When NOT in stitched_subcaps, the intervening sub-caption line MUST be preserved!
    cleaned_keep, _ = _clean_ghost_figure_tables_and_restore_eq_tags(sample_md, {"I.1"})
    assert "c) Nút gối tựa" in cleaned_keep and "(kết thúc)" not in cleaned_keep
    assert "**CHÚ THÍCH:** Không thể hiện mặt bích." in cleaned_md
    assert "\na) Phản lực biên:" in f"\n{cleaned_md}"
    assert "\nb) Phản lực trung gian:" in cleaned_md

    # 7. Formula-frame <w:tbl> `(I.2)` stops backward scan so wide panel `a)` (443x114) of Hình I.1 is preserved
    i1_docx = tmp_path / "hinh_i1.docx"
    di1 = Document()
    di1.add_paragraph("b) Phản lực trung gian: theo công thức")
    eq_tbl = di1.add_table(rows=1, cols=2)
    b_eq_i2 = _io.BytesIO()
    _Image.new("RGB", (148, 47), (255, 255, 255)).save(b_eq_i2, format="PNG")
    b_eq_i2.seek(0)
    eq_tbl.rows[0].cells[0].paragraphs[0].add_run().add_picture(b_eq_i2, width=Inches(1.4))
    eq_tbl.rows[0].cells[1].text = "(I.2)"
    for w_p, h_p, lbl in ((443, 114, "\u0430) Sơ đồ tải trọng"), (416, 135, "b) Sơ đồ bản đệm")):
        buf_p = _io.BytesIO()
        _Image.new("RGB", (w_p, h_p), (235, 235, 235)).save(buf_p, format="PNG")
        buf_p.seek(0)
        di1.add_paragraph().add_run().add_picture(buf_p, width=Inches(3.2))
        di1.add_paragraph(lbl)
    di1.add_paragraph("Hình I.1 - Sơ đồ tính toán ổn định cục bộ")
    di1.save(i1_docx)
    di1_rel = Document(str(i1_docx))
    i1_els = list(di1_rel.element.body.iterchildren())
    i1_cap = next(i for i, e in enumerate(i1_els) if "Hình I.1" in "".join(e.itertext()))
    with zipfile.ZipFile(i1_docx, "r") as zf_i1:
        i1_zone, i1_lead = collect_contiguous_figure_zone(
            i1_els, i1_cap, di1_rel.part.rels, zf_i1, fig_tag="I.1"
        )
        assert i1_lead == "(I.2)"
        assert [c for _, _, c in i1_zone] == ["a) Sơ đồ tải trọng", "b) Sơ đồ bản đệm"]

    # 8. Multi-Cyrillic gridSpan split with leading non-spanned image in same row (span_ord vs row-wide ordinal)
    span_docx = tmp_path / "span_cyr.docx"
    dsp = Document()
    tsp = dsp.add_table(rows=2, cols=3)
    for ci_s in range(3):
        bs = _io.BytesIO()
        _Image.new("RGB", (150, 110), (240, 240, 240)).save(bs, format="PNG")
        bs.seek(0)
        tsp.rows[0].cells[ci_s].paragraphs[0].add_run().add_picture(bs, width=Inches(1.2))
    tsp.rows[1].cells[0].text = "\u0430) Hình đầu"
    merged_12 = tsp.rows[1].cells[1].merge(tsp.rows[1].cells[2])
    merged_12.text = "\u0441) Hình giữa \u0435) Hình cuối"
    dsp.save(span_docx)
    dsp_rel = Document(str(span_docx))
    assert [c for _, c in parse_table_figures(dsp_rel.tables[0]._tbl)] == [
        "a) Hình đầu",
        "c) Hình giữa",
        "e) Hình cuối",
    ]

    # 9. Wave 2.3: Intervening CHÚ DẪN table (Hình I.4) and plain-text callouts (Hình I.9) do not block zone,
    #    apply_figure_hard_fence_on_markdown never bridges across clauses to a later figure RID,
    #    relocates plain-text CHÚ DẪN below ![Hình], and strips duplicate painted pre-figure sub-captions.
    from ccba_legal.converters._standard_figure_fence import apply_figure_hard_fence_on_markdown

    i4_docx = tmp_path / "hinh_i4.docx"
    di4 = Document()
    di4.add_paragraph("b) Độ bền của liên kết hàn.")
    for w_p, h_p, lbl in (
        (320, 140, "a) Các dạng đuôi nút giằng"),
        (280, 95, "b) Liên kết dùng/bản mã"),
    ):
        buf_i4 = _io.BytesIO()
        _Image.new("RGB", (w_p, h_p), (230, 230, 230)).save(buf_i4, format="PNG")
        buf_i4.seek(0)
        di4.add_paragraph().add_run().add_picture(buf_i4, width=Inches(2.5))
        di4.add_paragraph(lbl)
    di4.add_paragraph("CHÚ DẪN:")
    leg_tbl = di4.add_table(rows=3, cols=3)
    leg_tbl.rows[0].cells[0].text = "1 Đường trọng tâm"
    leg_tbl.rows[0].cells[1].text = "4 Sườn"
    leg_tbl.rows[0].cells[2].text = "7 Mặt bích"
    di4.add_paragraph("Hình I.4 - Nút giằng thép định hình uốn hàn")
    # Also add Hình I.9 with plain-text CHÚ DẪN: A Mũi / B Điểm bên / C Gót
    buf_i9 = _io.BytesIO()
    _Image.new("RGB", (340, 220), (225, 225, 225)).save(buf_i9, format="PNG")
    buf_i9.seek(0)
    di4.add_paragraph().add_run().add_picture(buf_i9, width=Inches(2.8))
    di4.add_paragraph("CHÚ DẪN:")
    di4.add_paragraph("A Mũi")
    di4.add_paragraph("B Điểm bên")
    di4.add_paragraph("C Gót")
    di4.add_paragraph("Hình I.9 - Các sơ đồ tiết diện đường hàn")
    di4.save(i4_docx)

    di4_rel = Document(str(i4_docx))
    i4_els = list(di4_rel.element.body.iterchildren())
    i4_cap = next(i for i, e in enumerate(i4_els) if "Hình I.4" in "".join(e.itertext()))
    i9_cap = next(i for i, e in enumerate(i4_els) if "Hình I.9" in "".join(e.itertext()))
    with zipfile.ZipFile(i4_docx, "r") as zf_i4:
        z_i4, _ = collect_contiguous_figure_zone(
            i4_els, i4_cap, di4_rel.part.rels, zf_i4, fig_tag="I.4"
        )
        assert [c for _, _, c in z_i4] == ["a) Các dạng đuôi nút giằng", "b) Liên kết dùng/bản mã"]
        z_i9, _ = collect_contiguous_figure_zone(
            i4_els, i9_cap, di4_rel.part.rels, zf_i4, fig_tag="I.9"
        )
        assert len(z_i9) == 1 and z_i9[0][2] == ""

    md_w23 = (
        "### I.1.2.3.1 Đối với nút giằng thép định hình uốn hàn (Hình I.4) cần kiểm tra:\n\n"
        "b) Độ bền của liên kết hàn.\n\n"
        "a) Các dạng đuôi nút giằng\n\n"
        '<p align="center">\n\n![Sơ đồ kỹ thuật](../figures/images/diagram_image851.png)\n\n</p>\n\n'
        "b) Liên kết dùng/bản mã\n\n"
        '<a id="hinh-i_4"></a>\n\n<p align="center">\n\n![Hình I.4](../figures/images/hinh_i_4.png)\n\n</p>\n\n'
        "**CHÚ DẪN:**\n\n- 1 Đường trọng tâm; 4 Sườn\n\n"
        '<p align="center"><strong>Hình I.4 — Nút giằng thép định hình uốn hàn</strong></p>\n\n'
        '<a id="muc-i-1-2-4-1"></a>\n### I.1.2.4.1 Chiều dài tính toán:\n\n'
        '<a id="formula-i_20"></a>\n$$L_{ef} = \\mu L \\qquad (I.20)$$\n'
        '<!-- formula_id: "F_TCVN_5575_2024_FORMULA_I_20" -->\n\n'
        '<a id="muc-i-1-2-4-2"></a>\n### I.1.2.4.2 Tỷ số chiều cao trên chiều dày thành không lớn hơn 45.\n\n'
        "$$a) Nút chữ K$$\n"
        '<!-- formula_id: "F_TCVN_5575_2024_RID932" -->\n\n'
        "c) Nút gối tựa\n\n"
        '<a id="hinh-i_5"></a>\n\n<p align="center">\n\n![Hình I.5](../figures/images/hinh_i_5.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình I.5 — Các dạng nút giao</strong></p>\n\n'
        "Chiều dài đoạn đường hàn:\n\n"
        "**CHÚ DẪN:**\n\nA Mũi\n\nB Điểm bên\n\nC Gót\n\n"
        '<a id="hinh-i_9"></a>\n\n<p align="center">\n\n![Hình I.9](../figures/images/hinh_i_9.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình I.9 — Các sơ đồ tiết diện đường hàn</strong></p>\n'
    )
    fenced_md, f_cnt = apply_figure_hard_fence_on_markdown(
        md_w23,
        {"rId932"},
        {"image850", "image851"},
        {
            "hinh-i_4": {"a) các dạng đuôi nút giằng", "b) liên kết dùng/bản mã"},
            "hinh-i_5": {"c) nút gối tựa"},
        },
    )
    assert f_cnt >= 3
    assert "b) Độ bền của liên kết hàn." in fenced_md
    assert "a) Các dạng đuôi nút giằng" not in fenced_md
    assert "diagram_image851.png" not in fenced_md
    assert "b) Liên kết dùng/bản mã" not in fenced_md
    assert "### I.1.2.4.2 Tỷ số chiều cao trên chiều dày thành không lớn hơn 45." in fenced_md
    assert "RID932" not in fenced_md
    assert "c) Nút gối tựa" not in fenced_md
    assert (
        fenced_md.index("![Hình I.9]")
        < fenced_md.index("A Mũi")
        < fenced_md.index("<strong>Hình I.9")
    )

    # 10. Post-Impl Adversarial Hardening:
    # (a) Multiline odd `$$` with clause text inside NEVER swallows the clause in _strip_collision or _fix_display_block
    odd_md = (
        "$$\n\\alpha = 1\n\nĐiều 5. Quy định bắt buộc không được xóa.\n$$\n"
        '<!-- formula_id: "F_TEST_RID932" -->\n'
    )
    kept_odd, odd_cnt = apply_figure_hard_fence_on_markdown(odd_md, {"rId932"})
    assert odd_cnt == 0 and "Điều 5. Quy định bắt buộc không được xóa." in kept_odd

    # (b) Illustrated `Bảng` data table (caption inside cell or multi-row data grid) blocks figure zone traversal
    b_docx = tmp_path / "bang_illustrated.docx"
    db = Document()
    btbl = db.add_table(rows=4, cols=3)
    btbl.rows[0].cells[0].text = "Bảng D.6 - Các hệ số"
    btbl.rows[1].cells[0].text = "Loại"
    btbl.rows[1].cells[2].text = "Hệ số"
    for r_k in (2, 3):
        btbl.rows[r_k].cells[0].text = str(r_k - 1)
        bb = _io.BytesIO()
        _Image.new("RGB", (130, 90), (240, 240, 240)).save(bb, format="PNG")
        bb.seek(0)
        btbl.rows[r_k].cells[1].paragraphs[0].add_run().add_picture(bb, width=Inches(1.1))
        btbl.rows[r_k].cells[2].text = "0,25"
    bf_d1 = _io.BytesIO()
    _Image.new("RGB", (260, 180), (210, 210, 210)).save(bf_d1, format="PNG")
    bf_d1.seek(0)
    db.add_paragraph().add_run().add_picture(bf_d1, width=Inches(2.2))
    db.add_paragraph("Hình D.1 - Sơ đồ tiết diện")
    db.save(b_docx)
    db_rel = Document(str(b_docx))
    db_els = list(db_rel.element.body.iterchildren())
    d1_cap = next(i for i, e in enumerate(db_els) if "Hình D.1" in "".join(e.itertext()))
    with zipfile.ZipFile(b_docx, "r") as zf_db:
        z_d1, _ = collect_contiguous_figure_zone(
            db_els, d1_cap, db_rel.part.rels, zf_db, fig_tag="D.1"
        )
        assert len(z_d1) == 1

    # (c) figure_handler stops right at CHÚ DẪN header (never steals clause `1 Phạm vi` above CHÚ DẪN)
    from types import SimpleNamespace

    from ccba_legal.converters.standard.handlers.figure_handler import handle_figure_card

    emitted: list[str] = []
    p_buf = ["1 Phạm vi áp dụng của phụ lục.\n\n", "**CHÚ DẪN:**\n\n", "A Mũi\n\n", "B Gót\n\n"]
    fake_ctx = SimpleNamespace(
        active_parts=p_buf,
        figure_rids=set(),
        emit=emitted.append,
        state_mgr=SimpleNamespace(reset=lambda: None),
    )
    assert handle_figure_card(fake_ctx, "Hình I.9 - Sơ đồ đường hàn", 0) == 1
    assert p_buf == ["1 Phạm vi áp dụng của phụ lục.\n\n"]
    joined_em = "".join(emitted)
    assert (
        joined_em.index("![Hình I.9]")
        < joined_em.index("A Mũi")
        < joined_em.index("<strong>Hình I.9")
    )

    # (d) _save_appendix_image rejects symlinked `figures` ancestor before mkdir
    from ccba_legal.converters._vbpl_openxml_helpers import _save_appendix_image

    b_root = tmp_path / "app_bundle"
    b_root.mkdir()
    outside = tmp_path / "outside_escape"
    outside.mkdir()
    (b_root / "figures").symlink_to(outside, target_is_directory=True)
    png_1x1 = _io.BytesIO()
    _Image.new("RGB", (4, 4), (0, 0, 0)).save(png_1x1, format="PNG")
    with pytest.raises(ValueError, match="Symlink"):
        _save_appendix_image(png_1x1.getvalue(), b_root / "figures" / "images", "pl1", [0], "")
    assert not (outside / "images").exists()

    # (e) Under-header numbered clause (`**CHÚ DẪN:**` -> `1 Phạm vi áp dụng của phụ lục.` -> `A Mũi`) NEVER relocated
    em_under: list[str] = []
    p_under = ["**CHÚ DẪN:**\n\n", "1 Phạm vi áp dụng của phụ lục.\n\n", "A Mũi\n\n", "B Gót\n\n"]
    ctx_u = SimpleNamespace(
        active_parts=p_under,
        figure_rids=set(),
        emit=em_under.append,
        state_mgr=SimpleNamespace(reset=lambda: None),
    )
    assert handle_figure_card(ctx_u, "Hình I.9 - Sơ đồ đường hàn", 0) == 1
    assert "1 Phạm vi áp dụng của phụ lục.\n\n" in p_under
    assert "1 Phạm vi áp dụng" not in "".join(em_under)
    md_under = (
        "**CHÚ DẪN:**\n\n1 Phạm vi áp dụng của phụ lục.\n\nA Mũi\n\nB Gót\n\n"
        '<a id="hinh-i_9"></a>\n\n<p align="center">\n\n![Hình I.9](figures/images/hinh_i_9.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình I.9 — Sơ đồ</strong></p>\n'
    )
    fenced_u, cnt_u = apply_figure_hard_fence_on_markdown(md_under, set())
    assert cnt_u == 0 and fenced_u.index("1 Phạm vi áp dụng") < fenced_u.index('<a id="hinh-i_9">')

    # (f) Lettered clause `b) Độ bền của liên kết hàn.` with orphan panel image within 3 nodes blocks zone absorption
    lc_docx = tmp_path / "lettered_clause_stop.docx"
    dlc = Document()
    b_orph = _io.BytesIO()
    _Image.new("RGB", (260, 160), (200, 200, 200)).save(b_orph, format="PNG")
    b_orph.seek(0)
    dlc.add_paragraph().add_run().add_picture(b_orph, width=Inches(2.2))
    dlc.add_paragraph("b) Độ bền của liên kết hàn.")
    b_fig = _io.BytesIO()
    _Image.new("RGB", (260, 160), (220, 220, 220)).save(b_fig, format="PNG")
    b_fig.seek(0)
    dlc.add_paragraph().add_run().add_picture(b_fig, width=Inches(2.2))
    dlc.add_paragraph("Hình I.4 - Nút giằng")
    dlc.save(lc_docx)
    dlc_rel = Document(str(lc_docx))
    dlc_els = list(dlc_rel.element.body.iterchildren())
    lc_cap = next(i for i, e in enumerate(dlc_els) if "Hình I.4" in "".join(e.itertext()))
    with zipfile.ZipFile(lc_docx, "r") as zf_lc:
        z_lc, lead_lc = collect_contiguous_figure_zone(
            dlc_els, lc_cap, dlc_rel.part.rels, zf_lc, fig_tag="I.4"
        )
        assert len(z_lc) == 1 and lead_lc == "b) Độ bền của liên kết hàn."

    # (g) _DISPLAY_REFUSAL_BLOCK_RE never bridges across a blank line into ordinary prose even with override/refusal
    from ccba_legal.converters._standard_visual_rehydrator import rehydrate_standard_visual_fidelity

    vr_dir = tmp_path / "vr_blankline"
    (vr_dir / "sources").mkdir(parents=True)
    vr_docx = vr_dir / "sources" / "vr_blankline.docx"
    Document().save(str(vr_docx))
    (vr_dir / "formulas_override.yaml").write_text(
        '"1.1":\n  formula_id: "F_TEST_OVR"\n  latex: "x = 1"\n', encoding="utf-8"
    )
    vr_md = vr_dir / "vr_blankline.md"
    vr_md.write_text(
        "$$\n\\alpha = 1\n\nChiều dài tính toán lấy bằng L.\n\n"
        '$$không chứa công thức$$\n<!-- formula_id: "F_TEST_OVR" -->\n',
        encoding="utf-8",
    )
    rehydrate_standard_visual_fidelity(vr_dir, vr_docx)
    vr_out = vr_md.read_text(encoding="utf-8")
    assert "Chiều dài tính toán lấy bằng L." in vr_out and "$$x = 1$$" in vr_out
