# Copyright (c) 2026 CCBA. All rights reserved.
"""Unit tests for OKF v2.5 Round 2 Precision Visual Remediation across Hub pipeline."""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from types import SimpleNamespace

from docx.oxml import parse_xml
from PIL import Image

from ccba_legal._pdf_span_locator import (
    PdfPageIndex,
    _table_natural_sort_key,
    locate_table_spans_v25,
    locate_template_spans_v25,
)
from ccba_legal.converters._table_headerless_guard_v25 import (
    fold_near_duplicate_headers_and_subheaders_v25,
    merge_duplicate_continuation_tables_v25,
)
from ccba_legal.converters._vbpl_appendix_renderer import _render_table_to_gfm
from ccba_legal.converters._vbpl_openxml_helpers import (
    W_NS,
    compose_multipanel_figure_from_docx_v25,
    row_has_majority_diagram_siblings,
)
from ccba_legal.converters.table_extractor import _harvest_table_footnotes
from ccba_legal.packager.compartment_catalogs_v25 import sync_bundle_figures_catalog_v25


def test_table_natural_sort_and_scatter_back_order_r21(tmp_path: Path) -> None:
    """Verify natural order (`bang_f_2 < bang_f_10`), scatter-back `out[orig_idx]`, and boundary stop."""
    # Lexicographical input order: bang_f_10 before bang_f_2
    items = [
        {
            "table_id": "bang_f_10",
            "title": "Bảng F.10 - Giá trị cuối",
            "csv_path": "tables/csv/bang_f_10.csv",
        },
        {
            "table_id": "bang_f_2",
            "title": "Bảng F.2 - Giá trị đầu",
            "csv_path": "tables/csv/bang_f_2.csv",
        },
    ]
    ordered = sorted(enumerate(items), key=_table_natural_sort_key)
    assert [t["table_id"] for _, t in ordered] == ["bang_f_2", "bang_f_10"]

    (tmp_path / "tables" / "csv").mkdir(parents=True)
    (tmp_path / "tables" / "csv" / "bang_f_2.csv").write_text(
        "Mục,Hệ số\n1,Giá trị riêng bảng hai alpha\n", encoding="utf-8-sig"
    )
    (tmp_path / "tables" / "csv" / "bang_f_10.csv").write_text(
        "Mục,Hệ số\n10,Giá trị riêng bảng mười omega\n", encoding="utf-8-sig"
    )
    pages = [
        "Nội dung mở đầu chung của tiêu chuẩn kỹ thuật quốc gia về kết cấu.",
        "Bảng F.2 - Giá trị đầu\nMục | Hệ số\n1 | Giá trị riêng bảng hai alpha\n",
        "PHẦN II QUY ĐỊNH MỚI\nNội dung hoàn toàn khác không liên quan bảng hai.\n",
        "Bảng F.10 - Giá trị cuối\nMục | Hệ số\n10 | Giá trị riêng bảng mười omega\n",
    ]
    idx = PdfPageIndex(pages)
    spans = locate_table_spans_v25(idx, tmp_path, items, clauses=[])
    # Scatter-back preserves input order: spans[0] -> bang_f_10 (p.4), spans[1] -> bang_f_2 (p.2)
    assert spans[0] == (4, 4)
    assert spans[1] == (2, 2)


def test_template_mixed_article_and_form_dir_penalty_r21(tmp_path: Path) -> None:
    """Verify mixed end-of-body article + form-directory page (`ND217 tr.74`) is penalized."""
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "mau_01.md").write_text(
        "# Mẫu số 01\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTỜ TRÌNH THẨM ĐỊNH DỰ ÁN\nKính gửi: Bộ Xây dựng\n",
        encoding="utf-8",
    )
    pages = [
        "Điều 92. Hiệu lực thi hành và điều khoản chuyển tiếp.\n"
        "Phụ lục I\nMẫu số 01: Tờ trình thẩm định dự án\n"
        "Mẫu số 02: Báo cáo kết quả thẩm tra\nMẫu số 03: Thông báo kết quả thẩm định\n",
        "Nội dung trang trung gian giải thích quy trình thực hiện đầu tư xây dựng công trình.",
        "Mẫu số 01\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTỜ TRÌNH THẨM ĐỊNH DỰ ÁN\nKính gửi: Bộ Xây dựng\n",
    ]
    idx = PdfPageIndex(pages)
    spans = locate_template_spans_v25(
        idx,
        tmp_path,
        [{"code": "Mẫu số 01", "title": "Tờ trình thẩm định", "rel_path": "templates/mau_01.md"}],
    )
    assert spans == [(3, 3)]


def test_harvest_numbered_footnotes_and_stop_at_form_head_r22() -> None:
    """Verify `(1)..(N)` multi-paragraph footnotes are captured while stopping at `Mẫu số 03`."""
    blocks = [
        ("tbl", None),
        ("p", SimpleNamespace(text="Ghi chú:")),
        ("p", SimpleNamespace(text="(1) Yêu cầu về vốn chủ sở hữu xác định trên tổng vốn đầu tư.")),
        ("p", SimpleNamespace(text="Vốn chủ sở hữu căn cứ báo cáo tài chính đã kiểm toán.")),
        ("p", SimpleNamespace(text="(2) Kinh nghiệm thực hiện các dự án tương tự.")),
        ("p", SimpleNamespace(text="Mẫu số 03")),
        ("p", SimpleNamespace(text="THỎA THUẬN LIÊN DANH")),
    ]
    fns = _harvest_table_footnotes(blocks, 0)
    assert len(fns) == 3
    assert fns[0] == "Ghi chú:"
    assert "báo cáo tài chính" in fns[1]
    assert fns[2].startswith("(2) Kinh nghiệm")
    assert all("Mẫu số 03" not in f for f in fns)


def test_gfm_gridspan_body_row_dedup_keeps_headers_intact_r22() -> None:
    """Verify horizontal `gridSpan >= 2` dedups body banners while preserving multi-tier headers."""
    tbl_xml = (
        f'<w:tbl xmlns:w="{W_NS}">'
        "<w:tblGrid><w:gridCol/><w:gridCol/><w:gridCol/><w:gridCol/></w:tblGrid>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>STT</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Mã</w:t></w:r></w:p></w:tc>"
        '<w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>Thông số</w:t></w:r></w:p></w:tc>'
        "</w:tr>"
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>A</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t></w:t></w:r></w:p></w:tc>"
        '<w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>MÁY THI CÔNG ĐẤT</w:t></w:r></w:p></w:tc>'
        "</w:tr>"
        "</w:tbl>"
    )
    md = _render_table_to_gfm(parse_xml(tbl_xml))
    lines = md.splitlines()
    # Body row must contain 'MÁY THI CÔNG ĐẤT' only ONCE (last spanned cell blanked)
    assert lines[2].count("MÁY THI CÔNG ĐẤT") == 1


def test_fold_duplicate_cols_subheaders_and_merge_continuation_r22(tmp_path: Path) -> None:
    """Verify `bang_d_2` dup-col fold, `bang_07` `α/β` subheader promotion & `bang_h` merge."""
    h1, r1 = fold_near_duplicate_headers_and_subheaders_v25(
        ["Loại", "Giá trị — A", "Giá trị — A", "Giá trị — B"],
        [["1", "1,0", "1,0", "1,5"], ["2", "0,8", "0,8", "1,2"]],
    )
    assert h1 == ["Loại", "Giá trị — A", "Giá trị — B"]
    assert r1 == [["1", "1,0", "1,5"], ["2", "0,8", "1,2"]]

    h2, r2 = fold_near_duplicate_headers_and_subheaders_v25(
        ["Ký hiệu", "Hình dạng", "Giá trị", "Giá trị"],
        [["a", "[Sơ đồ]", "α", "β"], ["b", "[Sơ đồ]", "0,04", "0,09"]],
    )
    assert h2 == ["Ký hiệu", "Hình dạng", "Giá trị — α", "Giá trị — β"]
    assert r2[0][2:] == ["", ""]

    # Continuation duplicate table merge (`bang_h` -> `bang_h_1`)
    (tmp_path / "tables" / "csv").mkdir(parents=True)
    (tmp_path / "tables" / "json").mkdir(parents=True)
    csv_body = "Nhóm,Cấu kiện\n1,Thép cán\n2,Liên kết hàn\n"
    (tmp_path / "tables" / "csv" / "bang_h_1.csv").write_text(csv_body, encoding="utf-8-sig")
    (tmp_path / "tables" / "csv" / "bang_h.csv").write_text(csv_body, encoding="utf-8-sig")
    (tmp_path / "tables" / "json" / "bang_h_1.json").write_text(
        json.dumps({"table_id": "bang_h_1", "footnotes": []}), encoding="utf-8"
    )
    (tmp_path / "tables" / "json" / "bang_h.json").write_text(
        json.dumps({"table_id": "bang_h", "footnotes": ["CHÚ THÍCH: Xem Bảng 37."]}),
        encoding="utf-8",
    )
    (tmp_path / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "total_tables": 2,
                "tables": [
                    {
                        "table_id": "bang_h_1",
                        "file_stem": "bang_h_1",
                        "title": "Bảng H.1 - Nhóm cấu kiện",
                        "footnotes": [],
                    },
                    {
                        "table_id": "bang_h",
                        "file_stem": "bang_h",
                        "title": "Bảng H - 1 (tiếp theo)",
                        "footnotes": ["CHÚ THÍCH: Xem Bảng 37."],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    assert merge_duplicate_continuation_tables_v25(tmp_path) == 1
    assert not (tmp_path / "tables" / "csv" / "bang_h.csv").exists()
    p_cat = json.loads((tmp_path / "tables" / "tables_catalog.json").read_text(encoding="utf-8"))
    assert p_cat["total_tables"] == 1
    assert p_cat["tables"][0]["footnotes"] == ["CHÚ THÍCH: Xem Bảng 37."]


def test_figure_cross_blank_legend_row_majority_and_multipanel_r23(tmp_path: Path) -> None:
    """Verify cross-blank-line figure legend refresh, row-majority diagram, and 3-panel vertical stack."""
    # 1. Cross-blank-line legend refresh (`QCVN 12 FIG_E_1`)
    (tmp_path / "doc.md").write_text(
        "![Hình E.1](figures/images/hinh_e_1.png)\n\n"
        '<p align="center"><strong>Hình E.1 — Hệ thống nối đất</strong></p>\n\n'
        "**CHÚ THÍCH:**\n\n"
        "M vỏ kim loại của thiết bị.\n\n"
        "B cực nối đất chính.\n",
        encoding="utf-8",
    )
    (tmp_path / "figures" / "images").mkdir(parents=True)
    (tmp_path / "figures" / "cards").mkdir(parents=True)
    (tmp_path / "figures" / "images" / "hinh_e_1.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "figures" / "cards" / "hinh_e_1.md").write_text(
        "# Hình E.1\n\n## Chú dẫn & Chú thích\n\n**CHÚ THÍCH:**\n", encoding="utf-8"
    )
    (tmp_path / "figures" / "figures_catalog.yaml").write_text(
        "figures:\n  - tag: 'E.1'\n    slug: 'e_1'\n    role: standalone_figure\n"
        "    image_relpath: figures/images/hinh_e_1.png\n",
        encoding="utf-8",
    )
    sync_bundle_figures_catalog_v25(tmp_path, clauses=[], tables_list=[])
    card_txt = (tmp_path / "figures" / "cards" / "hinh_e_1.md").read_text(encoding="utf-8")
    assert "M vỏ kim loại" in card_txt and "B cực nối đất" in card_txt

    # 2. Row-majority diagram siblings (`tcvn_2737::bang_f_15`)
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    tcs = [
        ET.fromstring(
            f'<w:tc xmlns:w="{W_NS}" xmlns:r="{r_ns}"><w:p><w:r><v:imagedata xmlns:v="urn:schemas-microsoft-com:vml" r:id="rId{i}"/></w:r></w:p></w:tc>'
        )
        for i in range(1, 5)
    ]
    assert (
        row_has_majority_diagram_siblings(
            [(tc, idx, False) for idx, tc in enumerate(tcs)],
            {"rId2": "img2", "rId3": "img3", "rId4": "img4"},
        )
        is True
    )

    # 3. 3-panel Vertical Stack (`tcvn_2737::Hình F.1`)
    def _png_bytes(h: int, color: tuple[int, int, int]) -> bytes:
        b = io.BytesIO()
        Image.new("RGB", (120, h), color).save(b, "PNG")
        return b.getvalue()

    (tmp_path / "figures" / "images" / "hinh_f_1.png").write_bytes(_png_bytes(40, (255, 0, 0)))
    docx_p = tmp_path / "sample.docx"
    with zipfile.ZipFile(docx_p, "w") as zf:
        zf.writestr("word/media/p1.png", _png_bytes(50, (240, 240, 255)))
        zf.writestr("word/media/p2.png", _png_bytes(50, (240, 255, 240)))
        zf.writestr("word/media/p3.png", _png_bytes(50, (255, 240, 240)))
        zf.writestr(
            "word/_rels/document.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId47" Target="media/p1.png"/>'
            '<Relationship Id="rId48" Target="media/p2.png"/>'
            '<Relationship Id="rId49" Target="media/p3.png"/>'
            "</Relationships>",
        )
        zf.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{W_NS}" xmlns:r="{r_ns}" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><w:body>'
            "<w:p><w:r><w:t>Khi L &gt; 4h</w:t></w:r></w:p>"
            '<w:p><w:r><a:blip r:embed="rId47"/></w:r></w:p>'
            "<w:p><w:r><w:t>Khi L ≤ 4h</w:t></w:r></w:p>"
            '<w:p><w:r><a:blip r:embed="rId48"/></w:r></w:p>'
            "<w:p><w:r><w:t>Khi L ≤ 2h</w:t></w:r></w:p>"
            '<w:p><w:r><a:blip r:embed="rId49"/></w:r></w:p>'
            "<w:p><w:r><w:t>Hình F.1 - Các vùng trên tường phẳng</w:t></w:r></w:p>"
            "</w:body></w:document>",
        )
    assert compose_multipanel_figure_from_docx_v25(tmp_path, docx_p) == 1
    with Image.open(tmp_path / "figures" / "images" / "hinh_f_1.png") as stacked:
        # 3 panels (50px each) + 3 labels (32px) + 4 margins (44px) >= 380px
        assert stacked.height >= 380


def test_round3_overbar_run_math_br_detach_fn_and_mm2_dedupe() -> None:
    """Verify Round 3 fixes: cross-run Symbol overbar, `$...<br>...$` split, trailing footnote detach, `mm²` dedupe."""
    from ccba_legal.converters._openxml_sym_decoder import decode_symbol_run_with_overbar
    from ccba_legal.converters._table_headerless_guard_v25 import (
        clean_math_html_br_in_rows_v25,
        dedupe_footnote_entries_v25,
        detach_trailing_footnote_rows_v25,
    )

    t1, bar = decode_symbol_run_with_overbar("`", True, False)
    assert t1 == "" and bar is True
    t2, bar2 = decode_symbol_run_with_overbar("l", True, bar)
    assert t2 == "λ\u0304" and bar2 is False

    cleaned = clean_math_html_br_in_rows_v25(
        [
            ["4", r"$1 - a; \\<br>\beta = 1 \text{ khi } x < 0,5$"],
            ["5", r"$a$<br>$b$"],
        ]
    )
    assert cleaned[0][1] == r"$1 - a;$<br>$\beta = 1 \text{ khi } x < 0,5$"
    assert cleaned[1][1] == r"$a$<br>$b$"

    rows, fns = detach_trailing_footnote_rows_v25(
        [
            ["Khu vực L1", "5,0"],
            ["$^{1)}$ Tải trọng cho các khu vực này lấy theo nhiệm vụ thiết kế.", ""],
        ],
        ["CHÚ THÍCH 1: Ghi chú sẵn có."],
    )
    assert len(rows) == 1
    assert len(fns) == 2

    dedup = dedupe_footnote_entries_v25(
        [
            "(c) Phải tăng các trị số này lên thành 75 mm².",
            r"&nbsp;&nbsp;\- <sup>(c)</sup> Phải tăng các trị số này lên thành 75 $mm^{2}$.",
        ]
    )
    assert len(dedup) == 1


def test_round4_bid_datasheet_vbhn_endnotes_span_group_and_annex_clamp(tmp_path: Path) -> None:
    """Verify Round 4 fixes: CDNĐT headerless guard, footnote split/prune, span/group repair, VBHN endnotes, annex clamp."""
    import json

    from ccba_legal import (
        build_synthetic_headers_v25,
        clean_table_footnotes_v25,
        distribute_vbhn_bracketed_endnotes_v25,
        is_headerless_data_grid,
        repair_span_and_group_rows_v25,
    )
    from ccba_legal._pdf_span_locator import PdfPageIndex, locate_clause_spans_v25

    bid_grid = [
        ["CDNĐT 1.1", "Tên và địa chỉ của bên mời thầu: ___ [ghi tên bên mời thầu]"],
        ["CDNĐT 1.2", "Tổng vốn đầu tư ___ [ghi tổng vốn đầu tư]"],
    ]
    assert is_headerless_data_grid(bid_grid) is True
    assert build_synthetic_headers_v25(bid_grid) == ["Mục", "Nội dung"]

    fns = clean_table_footnotes_v25(
        [
            "3. Phòng câu lạc bộ có sân khấu, nhà hát",
            "1) Trụ sở cơ quan nhà nước. 2) Nhà công cộng và công trình tương tự.",
            "Các ký hiệu trong Bảng G.1: L là nhịp tính toán.",
            "*Ký hiệu:*",
            r"\- $L$ là nhịp tính toán.",
        ]
    )
    assert fns == [
        "1) Trụ sở cơ quan nhà nước.",
        "2) Nhà công cộng và công trình tương tự.",
        "Các ký hiệu trong Bảng G.1: L là nhịp tính toán.",
    ]

    repaired_rows = repair_span_and_group_rows_v25(
        [
            ["Cấp đô thị", "", "100"],
            ["Cấp đô thị", "1. Đường cao tốc đô thị", "80"],
            ["Cấp đô thị", "", "60"],
            ["2. Dầm cầu trục", "Công nghệ", "L/350"],
            [r"\- tải trọng di chuyển trên ray:", "Công nghệ", "L/350"],
            [r"&nbsp;&nbsp;\+ khổ hẹp", "Công nghệ", "L/400"],
        ]
    )
    assert repaired_rows[0][1] == "1. Đường cao tốc đô thị"
    assert repaired_rows[2][1] == "1. Đường cao tốc đô thị"
    assert repaired_rows[4][1:] == ["", ""]

    # VBHN bracketed endnotes (`[1]..[12]`)
    (tmp_path / "annexes").mkdir()
    (tmp_path / "tables" / "csv").mkdir(parents=True)
    (tmp_path / "tables" / "json").mkdir(parents=True)
    notes_tail = "\n\n".join(
        f"[{k}] Khoản này được sửa đổi, bổ sung theo Thông tư số {k}/2024." for k in range(1, 13)
    )
    (tmp_path / "annexes" / "phu_luc_iv.md").write_text(
        "# Phụ lục IV\n\n| 5.7[12] | Nhà văn hóa |\n\n" + notes_tail + "\n", encoding="utf-8"
    )
    (tmp_path / "tables" / "csv" / "bang_01.csv").write_text(
        "STT,Hạng mục\n1.1[11],Phòng học\n", encoding="utf-8-sig"
    )
    (tmp_path / "tables" / "json" / "bang_01.json").write_text(
        json.dumps({"headers": ["STT", "Hạng mục"], "rows": [], "footnotes": []}), encoding="utf-8"
    )
    (tmp_path / "tables" / "tables_catalog.json").write_text(
        json.dumps({"tables": [{"file_stem": "bang_01", "footnotes": []}]}), encoding="utf-8"
    )
    assert distribute_vbhn_bracketed_endnotes_v25(tmp_path) >= 2
    j1 = json.loads((tmp_path / "tables" / "json" / "bang_01.json").read_text(encoding="utf-8"))
    assert "[11] Khoản này được sửa đổi, bổ sung theo Thông tư số 11/2024." in j1["footnotes"]
    assert "<sup>[11]</sup>" in (tmp_path / "tables" / "csv" / "bang_01.csv").read_text(
        encoding="utf-8-sig"
    )
    pl4_after = (tmp_path / "annexes" / "phu_luc_iv.md").read_text(encoding="utf-8")
    assert "[12] Khoản này" in pl4_after and "[1] Khoản này" not in pl4_after

    # Annex clause clamping
    p_idx = PdfPageIndex.from_pdf(
        None,
        preloaded_pages=[
            "PHỤ LỤC E Khoảng cách phòng cháy chống cháy\n"
            "E.3.3 Tỷ lệ tổng diện tích lớn nhất của các lỗ mở không được bảo vệ chống cháy.",
            "Bảng E.4b Tỷ lệ diện tích lỗ mở tường ngoài theo khoảng cách phòng cháy chống cháy.",
            "PHỤ LỤC G Quy định khoảng cách đến đường ranh giới\n"
            "G.1 Quy định chung đối với khoảng cách an toàn phòng cháy chữa cháy khu đất.",
        ],
    )
    cl_spans = locate_clause_spans_v25(
        p_idx,
        [
            {
                "clause_id": "muc-e-3-3",
                "title": "E.3.3 Tỷ lệ tổng diện tích lớn nhất của các lỗ mở không được bảo vệ chống cháy",
                "source_file": "annexes/phu_luc_e.md",
            },
            {
                "clause_id": "muc-g-1",
                "title": "G.1 Quy định chung đối với khoảng cách an toàn phòng cháy chữa cháy khu đất",
                "source_file": "annexes/phu_luc_g.md",
            },
        ],
        [
            "E.3.3 Tỷ lệ tổng diện tích lớn nhất của các lỗ mở không được bảo vệ chống cháy. "
            "Bảng E.4b Tỷ lệ diện tích lỗ mở tường ngoài theo khoảng cách phòng cháy chống cháy. "
            "khoảng cách an toàn phòng cháy chữa cháy khu đất.",
            "G.1 Quy định chung đối với khoảng cách an toàn phòng cháy chữa cháy khu đất.",
        ],
    )
    assert cl_spans[0] == (1, 2)
    assert cl_spans[1] == (3, 3)


def test_round4cd_category_reattach_ct_dedupe_empty_link_and_group_fill() -> None:
    """Verify Round 4c/4d fixes: category reattach, CHÚ THÍCH N dedupe, empty `]()` link cleanup, group `:` fill."""
    from ccba_legal import (
        clean_math_html_br_in_rows_v25,
        clean_table_footnotes_v25,
        detach_trailing_footnote_rows_v25,
        fold_near_duplicate_headers_and_subheaders_v25,
        repair_span_and_group_rows_v25,
    )

    rows_cat, fns_cat = detach_trailing_footnote_rows_v25(
        [
            ["**2. Nhà hành chính 1)**", "", ""],
            ["≤ 10 tầng", "1", "2,5"],
            ["≤ 300 chỗ", "2", "2,5"],
            ["> 300 chỗ", "2", "5,0"],
            ["**4. Ký túc xá 2)**", "", ""],
        ],
        [
            "3. Phòng câu lạc bộ có sân khấu, nhà hát",
            "1) Trụ sở cơ quan nhà nước.",
        ],
    )
    assert rows_cat[2][0] == "**3. Phòng câu lạc bộ có sân khấu, nhà hát**"
    assert fns_cat == ["1) Trụ sở cơ quan nhà nước."]

    ct_dedup = clean_table_footnotes_v25(
        [
            r"CHÚ THÍCH 1: Giá trị $\sum_{uf,1}$ lấy theo công thức.",
            r"CHÚ THÍCH 1: Giá trị $\bar{\lambda}_{uf,1}$ lấy theo công thức.",
        ]
    )
    assert ct_dedup == [r"CHÚ THÍCH 1: Giá trị $\bar{\lambda}_{uf,1}$ lấy theo công thức."]

    cleaned_cells = clean_math_html_br_in_rows_v25(
        [
            ["CDNĐT 3.5", "[ghi tên đơn vị tư vấn] (1) (); [ghi địa chỉ](); [ghi mã](2)"],
        ]
    )
    assert cleaned_cells[0][1] == "[ghi tên đơn vị tư vấn] (1); [ghi địa chỉ]; [ghi mã] (2)"

    grp_filled = repair_span_and_group_rows_v25(
        [
            ["b) từ cabin ứng với chế độ:", "Công nghệ", "", ""],
            ["nhóm A1 đến A6", "", "L/400", "Tải trọng 1"],
            ["nhóm A7", "", "L/500", "Tải trọng 1"],
            ["2. Dầm mái:", "", "", ""],
        ]
    )
    assert grp_filled[0][1] == ""
    assert grp_filled[1][1] == "Công nghệ" and grp_filled[2][1] == "Công nghệ"

    h_fold, _ = fold_near_duplicate_headers_and_subheaders_v25(
        [
            "Số điểm",
            "Biểu đồ M_x — Biểu đồ M_x [Sơ đồ: figures/images/a.png]",
            "Giá trị λ<sub>ef</sub>",
        ],
        [["1", "[Sơ đồ: figures/images/b.png]", "2"]],
    )
    assert h_fold[1] == "Biểu đồ M_x [Sơ đồ: figures/images/a.png]"
    assert h_fold[2] == r"Giá trị $\lambda_{ef}$"
