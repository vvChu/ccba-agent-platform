# Copyright (c) 2026 CCBA. All rights reserved.
"""Unit tests for OKF v2.5 Systemic Visual Remediation fixes across Hub pipeline."""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from lxml import etree

from ccba_legal._pdf_span_locator import _detect_form_directory_page, _detect_toc_page
from ccba_legal.converters._openxml_sym_decoder import (
    W_NS,
    decode_openxml_sym_nodes,
    decode_sym_char,
    is_signature_block_table_v25,
)
from ccba_legal.converters._table_cell_media_router import _render_xml_cell_with_overrides
from ccba_legal.converters._table_grid_topology_v25 import detect_and_merge_multirow_headers_v25
from ccba_legal.converters._table_headerless_guard_v25 import (
    dedupe_footnote_entries_v25,
    is_headerless_data_grid,
    prune_trailing_orphan_columns_v25,
)
from ccba_legal.converters._vbpl_appendix_renderer import _split_forms_in_appendix
from ccba_legal.packager.compartment_catalogs_v25 import (
    sync_bundle_figures_catalog_v25,
    write_annexes_catalog_v25,
)


def test_decode_sym_char_and_in_place_dom_replacement() -> None:
    """Verify `<w:sym>` SSOT decodes Adobe Symbol, Wingdings 2, PUA & replaces DOM in-place."""
    assert decode_sym_char("Symbol", "F06D") == "μ"
    assert decode_sym_char("Symbol", "F0B3") == "≥"
    assert decode_sym_char("Symbol", "F0B1") == "±"
    assert decode_sym_char("Symbol", "F067") == "γ"
    assert decode_sym_char("Symbol", "F0B0") == "°"
    assert decode_sym_char("Wingdings 2", "F050") == "✓"
    assert decode_sym_char("Arial", "00B0") == "°"

    xml_str = (
        f'<w:p xmlns:w="{W_NS}">'
        "<w:r><w:t>Hệ số </w:t></w:r>"
        '<w:r><w:sym w:font="Symbol" w:char="F06D"/><w:t> = 1,5</w:t></w:r>'
        "</w:p>"
    )
    root = etree.fromstring(xml_str.encode("utf-8"))
    replaced = decode_openxml_sym_nodes(root)
    assert replaced == 1
    # Must remove `<w:sym>` so downstream renderers never double-decode
    assert root.xpath(".//*[local-name()='sym']") == []
    text = "".join(root.xpath(".//*[local-name()='t']/text()"))
    assert text == "Hệ số μ = 1,5"

    # Also decode `<w:rFonts w:ascii="Symbol"/>` runs (TCVN 5575 Bảng 24 `` `l `` -> `λ̄`)
    sym_font_xml = (
        f'<w:p xmlns:w="{W_NS}">'
        '<w:r><w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol"/></w:rPr><w:t>`</w:t></w:r>'
        '<w:r><w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol"/></w:rPr><w:t>l</w:t></w:r>'
        "<w:r><w:t>uf,1</w:t></w:r>"
        "</w:p>"
    )
    root2 = etree.fromstring(sym_font_xml.encode("utf-8"))
    assert decode_openxml_sym_nodes(root2) == 2
    assert "".join(root2.xpath(".//*[local-name()='t']/text()")) == "λ\u0304uf,1"

    # COND-2 guard: `<w:r>` with BOTH Symbol rFonts AND `<w:sym>` must NOT double-decode `μ` -> `…`
    combined_xml = (
        f'<w:p xmlns:w="{W_NS}">'
        '<w:r><w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol"/></w:rPr>'
        '<w:sym w:font="Symbol" w:char="F06D"/><w:t>a</w:t></w:r>'
        "</w:p>"
    )
    root3 = etree.fromstring(combined_xml.encode("utf-8"))
    decode_openxml_sym_nodes(root3)
    assert "".join(root3.xpath(".//*[local-name()='t']/text()")) == "μα"


def test_signature_block_table_detection_and_data_table_safety() -> None:
    """Verify 1-3 row signature blocks are unwrapped while real numeric tables stay intact."""
    assert (
        is_signature_block_table_v25(
            "NGƯỜI LẬP NGƯỜI CHỦ TRÌ (Ký, ghi rõ họ tên) (Ký, ghi rõ họ tên)",
            rows_cnt=2,
            cols_cnt=2,
            num_density=0.0,
        )
        is True
    )
    assert (
        is_signature_block_table_v25(
            "STT Giá trị 1 125.5",
            rows_cnt=2,
            cols_cnt=2,
            num_density=0.45,
        )
        is False
    )


def test_headerless_guard_preserves_row0_in_body_rows() -> None:
    """Verify 1-row & multi-row headerless data tables keep row 0 inside `norm_grid[1:]` (COND-02)."""
    single_row = [["Phụ lục IV", "Định mức dự toán lắp đặt hệ thống kỹ thuật"]]
    assert is_headerless_data_grid(single_row) is True
    norm1, hdrs1 = detect_and_merge_multirow_headers_v25(single_row)
    assert hdrs1 == ["Phụ lục", "Nội dung"]
    assert norm1[0] == ["Phụ lục", "Nội dung"]
    assert norm1[1:] == single_row

    amend_rows = [
        ["29", "Sửa đổi khoản 3 Điều 15 Luật Đầu tư công về thẩm quyền quyết định"],
        ["32", "Bãi bỏ điểm b khoản 2 Điều 18 Nghị định số 10/2021/NĐ-CP"],
    ]
    assert is_headerless_data_grid(amend_rows) is True
    norm2, hdrs2 = detect_and_merge_multirow_headers_v25(amend_rows)
    assert hdrs2 == ["Mã / STT", "Nội dung"]
    assert norm2[0] == ["Mã / STT", "Nội dung"]
    assert norm2[1:] == amend_rows

    normal_tbl = [
        ["STT", "Nội dung công việc", "Đơn vị"],
        ["1", "Đào đất hố móng", "m3"],
    ]
    assert is_headerless_data_grid(normal_tbl) is False
    # COND-1 guard: single-row standard header stub must NOT be misclassified as headerless data
    assert is_headerless_data_grid([["STT", "Nội dung", "Đơn vị"]]) is False
    norm3, hdrs3 = detect_and_merge_multirow_headers_v25(normal_tbl)
    assert hdrs3 == normal_tbl[0]
    assert norm3[0] == normal_tbl[0]
    assert norm3[1:] == [normal_tbl[1]]


def test_prune_trailing_orphan_columns_and_dedupe_footnotes() -> None:
    """Verify `col_N` orphan column folding (`bang_f_1`) and footnote dedupe (`qcvn_12`)."""
    headers = ["Loại", "Giá trị A", "Giá trị B", "col_4"]
    rows = [
        ["I", "1.0", "1.0", "2.5"],
        ["II", "3.0", "4.0", ""],
    ]
    new_h, new_r = prune_trailing_orphan_columns_v25(headers, rows)
    assert new_h == ["Loại", "Giá trị A", "Giá trị B"]
    assert new_r == [["I", "1.0", "2.5"], ["II", "3.0", "4.0"]]

    fns = [
        "- ^(a) Không cần xem xét.",
        "(a) Không cần xem xét.",
        "$^{(a)}$ Không cần xem xét.",
        "(b) Áp dụng cho cấp II.",
    ]
    assert dedupe_footnote_entries_v25(fns) == [
        "- ^(a) Không cần xem xét.",
        "(b) Áp dụng cho cấp II.",
    ]


def test_render_xml_cell_zero_silent_drop_cond01() -> None:
    """Verify unresolved `<w:pict><v:imagedata>` triggers fallback asset instead of empty cell."""
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    tc_xml = (
        f'<w:tc xmlns:w="{W_NS}" xmlns:r="{r_ns}" xmlns:v="urn:schemas-microsoft-com:vml">'
        '<w:p><w:r><w:pict><v:shape><v:imagedata r:id="rId99"/></v:shape></w:pict></w:r></w:p>'
        "</w:tc>"
    )
    tc_el = ET.fromstring(tc_xml)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/media/image99.png", b"fake-png-bytes")
    buf.seek(0)
    with zipfile.ZipFile(buf, "r") as zf:
        rendered = _render_xml_cell_with_overrides(
            tc_el,
            is_diagram_cell=False,
            diag_map={},
            overrides={},
            mtef_map={},
            rels={"rId99": "media/image99.png"},
            docx_zf=zf,
            cache_dir=None,
            doc_id="thong_tu_36_2026_tt_bxd",
            existing_clean_fallback="",
            fallback_asset_fn=lambda rid: f"![Sơ đồ](figures/images/tbl_27_{rid}.png)",
        )
    assert "![Sơ đồ](figures/images/tbl_27_rId99.png)" in rendered


def test_split_forms_in_appendix_long_header_and_prose_guard() -> None:
    """Verify long `Mẫu số XX` headers up to 380 chars split while inline prose stays intact."""
    p_xmls = [
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Mẫu số 01: TỜ TRÌNH THẨM ĐỊNH BÁO CÁO NGHIÊN CỨU KHẢ THI</w:t></w:r></w:p>',
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Kính gửi: Cơ quan chuyên môn về xây dựng</w:t></w:r></w:p>',
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Mẫu số 01(i)/DT-QLDA lập riêng cho dự án đầu tư xây dựng có cấu phần công nghệ thông tin.</w:t></w:r></w:p>',
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Nội dung chi tiết của mẫu thứ nhất.</w:t></w:r></w:p>',
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Mẫu số 02: '
        + "THÔNG BÁO KẾT QUẢ THẨM ĐỊNH BÁO CÁO NGHIÊN CỨU KHẢ THI ĐẦU TƯ XÂY DỰNG "
        + "ÁP DỤNG CHO DỰ ÁN NHÓM A, NHÓM B, NHÓM C SỬ DỤNG VỐN ĐẦU TƯ CÔNG VÀ VỐN NHÀ NƯỚC NGOÀI ĐẦU TƯ CÔNG"
        + "</w:t></w:r></w:p>",
        f'<w:p xmlns:w="{W_NS}"><w:r><w:t>Kính gửi: Chủ đầu tư</w:t></w:r></w:p>',
    ]
    elems = [etree.fromstring(x.encode("utf-8")) for x in p_xmls]
    slices = _split_forms_in_appendix(elems)
    assert [num for num, _ in slices] == ["01", "02"]
    # Inline prose mention remains inside Mẫu số 01
    assert len(slices[0][1]) == 4
    assert len(slices[1][1]) == 2


def test_pdf_rear_toc_and_form_directory_cond04() -> None:
    """Verify rear-of-book `Mục lục` detection and `>= 2` form directory `COND-04` prose guard."""
    assert (
        _detect_toc_page("MỤC LỤC\n1. Phạm vi áp dụng ..... 3\n2. Tài liệu ..... 5", 56, 57) is True
    )
    assert _detect_toc_page("Phụ lục F — Công thức tính toán", 55, 57) is False

    dir_page = (
        "PHỤ LỤC VII\n"
        "Mẫu số 01: Bảng tổng hợp chi phí quản lý dự án\n"
        "Mẫu số 02: Bảng xác định chi phí tư vấn đầu tư xây dựng\n"
    )
    assert _detect_form_directory_page(dir_page) is True

    real_form_page = (
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Mẫu số 01: Đơn đề nghị\n"
        "Kính gửi: Bộ Xây dựng\n"
        "Mẫu số 02 được đính kèm theo hồ sơ.\n"
    )
    assert _detect_form_directory_page(real_form_page) is False


def test_figure_card_notes_harvest_and_annex_monotonic_clamping_cond05(tmp_path: Path) -> None:
    """Verify `CHÚ DẪN` harvesting into figure cards and `COND-05` monotonic annex clamping."""
    (tmp_path / "doc.md").write_text(
        "# Test\n\n![Hình 1](figures/images/hinh_1.png)\n\n"
        "CHÚ DẪN:\n- 1: Trục chính\n- 2: Thanh giằng\n\n## Mục 2\n",
        encoding="utf-8",
    )
    (tmp_path / "figures" / "images").mkdir(parents=True)
    (tmp_path / "figures" / "images" / "hinh_1.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "figures" / "figures_catalog.yaml").write_text(
        "figures:\n  - tag: '1'\n    slug: '1'\n    title: 'Sơ đồ khung'\n"
        "    role: standalone_figure\n    image_relpath: figures/images/hinh_1.png\n",
        encoding="utf-8",
    )
    sync_bundle_figures_catalog_v25(tmp_path, clauses=[], tables_list=[])
    card_txt = (tmp_path / "figures" / "cards" / "hinh_1.md").read_text(encoding="utf-8")
    assert "## Chú dẫn & Chú thích" in card_txt
    assert "1: Trục chính" in card_txt

    anx_dir = tmp_path / "annexes"
    anx_dir.mkdir()
    (anx_dir / "phu_luc_a.md").write_text("# Phụ lục A\nNội dung A\n", encoding="utf-8")
    (anx_dir / "phu_luc_b.md").write_text("# Phụ lục B\nNội dung B\n", encoding="utf-8")
    (anx_dir / "phu_luc_c.md").write_text("# Phụ lục C\nNội dung C\n", encoding="utf-8")
    clauses = [
        {
            "clause_id": "a1",
            "source_file": "annexes/phu_luc_a.md",
            "pdf_page_start": 10,
            "pdf_page_end": 18,
        },
        {
            "clause_id": "b1",
            "source_file": "annexes/phu_luc_b.md",
            "pdf_page_start": 14,
            "pdf_page_end": 14,
        },
        {
            "clause_id": "c1",
            "source_file": "annexes/phu_luc_c.md",
            "pdf_page_start": None,
            "pdf_page_end": None,
        },
    ]
    cat = write_annexes_catalog_v25(tmp_path, clauses=clauses)
    assert cat is not None
    by_id = {a["annex_id"]: a for a in cat["annexes"]}
    # Bleed overlap 18 > 14 clamped to transition page 14; None on phu_luc_c stays safe
    assert by_id["phu_luc_a"]["pdf_page_start"] == 10
    assert by_id["phu_luc_a"]["pdf_page_end"] == 14
    assert by_id["phu_luc_b"]["pdf_page_end"] == 14
    assert by_id["phu_luc_c"]["pdf_page_start"] is None
    assert (
        json.loads((anx_dir / "annexes_catalog.json").read_text(encoding="utf-8"))["total_annexes"]
        == 3
    )
