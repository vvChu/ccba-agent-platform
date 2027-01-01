# Copyright (c) 2026 CCBA. All rights reserved.
"""Comprehensive unit & cross-family regression suite for OKF v2.5 PAT-01..PAT-04 remediation.

Covers:
- PAT-01: `INLINE_SYMBOLS_MAP == {}` + `heal_poisoned_inline_symbols_from_docx`
- PAT-02: `.json`/`.txt` Vision cache, overspan width clamping, section-banner isolation,
  strict `<w:vMerge>` scoping, and Cold-Start empty-cache Clean-Formula Conservation (`cond-03`)
- PAT-03: Monotonic `CHÚ THÍCH 1..N` ordering + 3-layer `Các ký hiệu` & `> CHÚ THÍCH` sync
- PAT-04: 4-case Same-Leaf-Header Coalescing + Cross-family backward compatibility (`cond-01`)
  across TCVN (`tcvn_5575_2024`) + 4 non-TCVN families: Law (`luat_57_2024_qh15`),
  Decree (`nghi_dinh_217_2026_nd_cp`), Circular (`thong_tu_37_2026_tt_bxd`), QCVN (`qcvn_07_2023_bxd`)
- 2-Pass byte-for-byte idempotency (`cond-02`)
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from docx import Document
from PIL import Image

from ccba_legal.converters._standard_visual_rehydrator import (
    _fix_reversed_table_notes,
    rehydrate_standard_visual_fidelity,
)
from ccba_legal.converters._table_grid_topology_v25 import (
    clamp_overspanned_table_width_v25,
    coalesce_markdown_duplicate_header_tables_v25,
    coalesce_same_leaf_header_subcolumns_v25,
    detect_and_merge_multirow_headers_v25,
    has_dropped_var_double_operator,
    heal_poisoned_inline_symbols_from_docx,
    is_poisoned_inline_formula,
    order_and_normalize_footnotes_v25,
)
from ccba_legal.converters._table_schema_v25 import normalize_staged_tables_json_v25
from ccba_legal.converters._vbpl_openxml_helpers import parse_docx_table_headers_and_cells
from ccba_legal.converters._vision_tiny_preprocessor import _FOOTNOTE_ROW_PREFIX_RE
from ccba_legal.converters.standard.handlers.table_handler import (
    _extract_footnote_row,
    _parse_footnote_row_parts,
)
from ccba_legal.converters.technical_formulas import (
    INLINE_SYMBOLS_MAP,
    LEGACY_INLINE_SYMBOLS_MAP,
)


def _make_png_bytes(
    width: int = 48, height: int = 24, color: tuple[int, int, int] = (240, 240, 240)
) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def test_pat01_inline_symbols_map_emptied_and_retroactive_docx_healer(tmp_path: Path) -> None:
    """PAT-01: Global `INLINE_SYMBOLS_MAP` must be empty and poisoned leaks healed idempotently."""
    assert INLINE_SYMBOLS_MAP == {}
    assert "rId106" in LEGACY_INLINE_SYMBOLS_MAP
    assert is_poisoned_inline_formula(r"$\frac{q_{sw,1} Z_1}{R_s A_{s,1}}$", "tcvn_5575_2024")
    assert not is_poisoned_inline_formula(r"$\frac{q_{sw,1} Z_1}{R_s A_{s,1}}$", "tcvn_5574_2018")
    assert has_dropped_var_double_operator("Giá trị khi 0,8 ≤≤ 4")
    assert not has_dropped_var_double_operator(r"$$M \le \left( a + b \right)$$")

    bundle_dir = tmp_path / "tcvn_5575_2024"
    (bundle_dir / "sources").mkdir(parents=True)
    (bundle_dir / "tables" / "json").mkdir(parents=True)

    docx_p = bundle_dir / "sources" / "tcvn_5575_2024.docx"
    img_b = _make_png_bytes(32, 18)
    doc = Document()
    doc.save(str(docx_p))
    # Inject a paragraph referencing rId123 into word/document.xml
    with zipfile.ZipFile(docx_p, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}
    entries["word/media/image_f123.png"] = img_b
    rels_xml = entries["word/_rels/document.xml.rels"].decode("utf-8")
    rels_xml = rels_xml.replace(
        "</Relationships>",
        '<Relationship Id="rId123" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image_f123.png"/></Relationships>',
    )
    entries["word/_rels/document.xml.rels"] = rels_xml.encode("utf-8")
    doc_xml = entries["word/document.xml"].decode("utf-8")
    injected_p = (
        '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<w:r><w:t>Bảng 10 - Độ mảnh quy ước giới hạn của phần vươn cánh </w:t></w:r>"
        '<w:r><a:blip r:embed="rId123"/></w:r></w:p>'
    )
    doc_xml = doc_xml.replace("<w:sectPr", f"{injected_p}<w:sectPr", 1)
    entries["word/document.xml"] = doc_xml.encode("utf-8")
    with zipfile.ZipFile(docx_p, "w") as zout:
        for k, v in entries.items():
            zout.writestr(k, v)

    (bundle_dir / "formulas_override.yaml").write_text(
        "rId123:\n  formula_id: F_RID123\n  latex: \\bar{\\lambda}_{uf}\n",
        encoding="utf-8",
    )
    md_p = bundle_dir / "tcvn_5575_2024.md"
    poison = r"$\frac{q_{sw,1} Z_1}{R_s A_{s,1}}$"
    md_p.write_text(
        f"### Bảng 10 - Độ mảnh quy ước giới hạn của phần vươn cánh {poison}\n",
        encoding="utf-8",
    )
    cat_p = bundle_dir / "tables" / "tables_catalog.json"
    cat_p.write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "tables": [
                    {
                        "table_id": "bang_10",
                        "file_stem": "bang_10",
                        "title": f"Bảng 10 - Độ mảnh quy ước giới hạn của phần vươn cánh {poison}",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    healed_1 = heal_poisoned_inline_symbols_from_docx(bundle_dir, docx_p, [md_p])
    assert healed_1 >= 2
    assert r"$\bar{\lambda}_{uf}$" in md_p.read_text(encoding="utf-8")
    assert "q_{sw,1}" not in md_p.read_text(encoding="utf-8")
    assert "q_{sw,1}" not in cat_p.read_text(encoding="utf-8")

    snap_md = md_p.read_bytes()
    snap_cat = cat_p.read_bytes()
    healed_2 = heal_poisoned_inline_symbols_from_docx(bundle_dir, docx_p, [md_p])
    assert healed_2 == 0
    assert md_p.read_bytes() == snap_md
    assert cat_p.read_bytes() == snap_cat


def test_pat03_footnote_ordering_and_three_layer_sync(tmp_path: Path) -> None:
    """PAT-03: `CHÚ THÍCH 1..5` must stay ordered and post-table legends + notes must sync."""
    squashed_row = [
        "CHÚ THÍCH 1: Các hệ số γ_c < 1 không lấy đồng thời.<br>"
        "CHÚ THÍCH 2: Khi tính toán độ bền lỗ bu lông.<br>"
        "CHÚ THÍCH 3: Khi tính toán bản đế."
    ]
    parts = _parse_footnote_row_parts(squashed_row)
    assert parts[0].startswith("CHÚ THÍCH 1:")
    out_fns: list[str] = []
    _extract_footnote_row(squashed_row, out_fns)
    assert out_fns[0].startswith("**CHÚ THÍCH 1:**")
    assert out_fns[1].startswith("**CHÚ THÍCH 2:**")
    assert out_fns[2].startswith("**CHÚ THÍCH 3:**")

    # Retroactive healing of already-reversed catalog footnotes (e.g. bang_01, bang_p09_01)
    reversed_fns = [
        "CHÚ THÍCH 2: Điều khoản thứ hai.",
        "CHÚ THÍCH 3: Điều khoản thứ ba.",
        "**CHÚ THÍCH:** Điều khoản thứ nhất bị mất số 1.",
    ]
    healed = order_and_normalize_footnotes_v25(reversed_fns)
    assert healed == [
        "CHÚ THÍCH 1: Điều khoản thứ nhất bị mất số 1.",
        "CHÚ THÍCH 2: Điều khoản thứ hai.",
        "CHÚ THÍCH 3: Điều khoản thứ ba.",
    ]

    # Markdown blockquote unnumbered Note 1 swap
    md_reversed = "> **CHÚ THÍCH 2:** Nội dung hai.\n>\n> **CHÚ THÍCH:** Nội dung một.\n"
    fixed_bq = _fix_reversed_table_notes(md_reversed)
    assert fixed_bq.startswith("> **CHÚ THÍCH 1:** Nội dung một.")
    assert "**CHÚ THÍCH 2:** Nội dung hai." in fixed_bq

    # 3-layer sync: `Các ký hiệu trong Bảng 32` + `> **CHÚ THÍCH:** Đối với cột biên...`
    bundle_dir = tmp_path / "tcvn_5575_2024"
    (bundle_dir / "tables" / "csv").mkdir(parents=True)
    (bundle_dir / "tables" / "json").mkdir(parents=True)
    (bundle_dir / "tcvn_5575_2024.md").write_text(
        '<a id="bang-bang-32"></a>\n'
        "### Bảng 32 - Hệ số chiều dài tính toán µ\n\n"
        "| Sơ đồ khung | Hệ số — p | Hệ số — n | Hệ số µ |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| Sơ đồ 1 | 0 | n | $\\mu = 2$ |\n\n"
        "Các ký hiệu trong Bảng 32:\n\n"
        "$I_{s1}$, $I_{s2}$ là các mô men quán tính;\n\n"
        "> **CHÚ THÍCH:** Đối với cột biên của khung tự do nhiều nhịp thì hệ số µ lấy như khung một nhịp.\n",
        encoding="utf-8",
    )
    with open(
        bundle_dir / "tables" / "csv" / "bang_32.csv", "w", encoding="utf-8-sig", newline=""
    ) as fh:
        csv.writer(fh).writerows(
            [
                ["Sơ đồ khung", "Hệ số — p", "Hệ số — n", "Hệ số µ"],
                ["Sơ đồ 1", "0", "n", "$\\mu = 2$"],
            ]
        )
    (bundle_dir / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "tables": [
                    {
                        "table_id": "bang_32",
                        "file_stem": "bang_32",
                        "table_number": "32",
                        "title": "Bảng 32 - Hệ số chiều dài tính toán µ",
                        "footnotes": [
                            "Các ký hiệu trong Bảng 32: $I_{s1}$, $I_{s2}$ là các mô men quán tính;"
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    normalize_staged_tables_json_v25(bundle_dir / "tables")
    j32 = json.loads((bundle_dir / "tables" / "json" / "bang_32.json").read_text(encoding="utf-8"))
    c32 = json.loads((bundle_dir / "tables" / "tables_catalog.json").read_text(encoding="utf-8"))[
        "tables"
    ][0]
    assert any("Đối với cột biên của khung tự do nhiều nhịp" in fn for fn in j32["footnotes"])
    assert j32["footnotes"] == c32["footnotes"]


def test_pat04_tcvn_and_four_non_tcvn_families_backward_compat_cond01(tmp_path: Path) -> None:
    """PAT-04 + cond-01: Coalesce phantom/formula/cond columns while preserving 4 non-TCVN families."""
    # 1. TCVN Bảng 8 (11 -> 4 cols: formula + `trong đó:` sub-grid)
    h8 = ["Loại", "Sơ đồ", *(["có bản giằng"] * 4), *(["có thanh giằng"] * 5)]
    r8 = [
        ["1", "diag1", *(["$F_1$"] * 4), *(["$F_2$"] * 5)],
        [
            "1",
            "↳",
            "trong đó:",
            "trong đó:",
            "$n = a/b$",
            "$n = a/b$",
            "trong đó:",
            "trong đó:",
            "$\\alpha = c$",
            "$\\alpha = c$",
            "$\\alpha = c$",
        ],
    ]
    nh8, nr8 = coalesce_same_leaf_header_subcolumns_v25(h8, r8)
    assert nh8 == ["Loại", "Sơ đồ", "có bản giằng", "có thanh giằng"]
    assert nr8[1][2] == "trong đó: $n = a/b$"
    assert nr8[1][3] == "trong đó: $\\alpha = c$"

    # 2. TCVN Bảng 9 & Bảng 10 (formula + `(22)` equation tag)
    h9 = ["Tiết diện", "Độ mảnh", "Giới hạn", "Giới hạn"]
    r9 = [["diag", "≤ 2,0", "$1,0 + 0,2\\bar{\\lambda}$", "(22)"]]
    nh9, nr9 = coalesce_same_leaf_header_subcolumns_v25(h9, r9)
    assert nh9 == ["Tiết diện", "Độ mảnh", "Giới hạn"]
    assert nr9[0][2] == "$1,0 + 0,2\\bar{\\lambda} \\qquad (22)$"

    # 3. TCVN Bảng 23 (`Điều kiện áp dụng...` >= 50% spanned)
    h23 = [
        "Loại",
        "Sơ đồ",
        "Điều kiện áp dụng các công thức",
        "Điều kiện áp dụng các công thức",
        "Công thức",
    ]
    r23 = [
        ["1", "d1", "1 ≤ m_x ≤ 10", "$\\lambda_x < 2$", "$F_{124}$"],
        ["1", "↳", "1 ≤ m_x ≤ 10", "$\\lambda_x \\ge 2$", "$F_{125}$"],
        ["2", "d2", "1 ≤ α ≤ 2", "1 ≤ α ≤ 2", "$F_{126}$"],
        ["3", "d3", "m_y ≥ 1", "m_y ≥ 1", "$F_{129}$"],
    ]
    nh23, nr23 = coalesce_same_leaf_header_subcolumns_v25(h23, r23)
    assert len(nh23) == 4
    assert nr23[0][2] == "1 ≤ m_x ≤ 10; $\\lambda_x < 2$"
    assert nr23[2][2] == "1 ≤ α ≤ 2"

    # 4. TCVN Bảng 7 (`a | [Sơ đồ] | α | β` data row 1 must NOT be merged into header)
    g7 = [
        ["Các trường hợp", "Các trường hợp", "Các hệ số", "Các hệ số"],
        ["a", "![Sơ đồ](figures/images/x.png)", "α", "β"],
    ]
    mg7, _ = detect_and_merge_multirow_headers_v25(g7)
    assert len(mg7) == 2

    # --- Non-TCVN Family 1: Law (`luat_57_2024_qh15`, `01_vbpl`) ---
    g_law = [["STT", "Tên quy hoạch", "Cơ quan lập"], ["1", "Quy hoạch đô thị", "UBND cấp tỉnh"]]
    mg_law, h_law = detect_and_merge_multirow_headers_v25(g_law)
    nh_law, nr_law = coalesce_same_leaf_header_subcolumns_v25(h_law, mg_law[1:])
    assert nh_law == ["STT", "Tên quy hoạch", "Cơ quan lập"]
    assert nr_law == [["1", "Quy hoạch đô thị", "UBND cấp tỉnh"]]

    # --- Non-TCVN Family 2: Decree (`nghi_dinh_217_2026_nd_cp`, `01_vbpl` 2-col parent-child taxonomy) ---
    h_nd = ["TT", "Loại công trình", "Loại công trình", "Cấp I"]
    r_nd = [
        ["I", "Công trình dân dụng", "Công trình dân dụng", ""],
        ["1", "Nhà ở", "Chung cư", "≥ 20 tầng"],
        ["2", "Công trình giáo dục", "Trường tiểu học", "≥ 1.000 học sinh"],
    ]
    nh_nd, nr_nd = coalesce_same_leaf_header_subcolumns_v25(h_nd, r_nd)
    # MUST keep both parent and child columns separate ('keep' mode), only isolating the category banner!
    assert len(nh_nd) == 4
    assert nr_nd[0] == ["I", "**Công trình dân dụng**", "", ""]
    assert nr_nd[1] == ["1", "Nhà ở", "Chung cư", "≥ 20 tầng"]

    # --- Non-TCVN Family 3: Circular (`thong_tu_37_2026_tt_bxd`, `01_vbpl` 3-tier header) ---
    g_tt = [
        ["Trạm quan trắc", "Thời gian", "Thời gian"],
        ["Trạm quan trắc", "b.đầu", "k.thúc"],
        ["Trạm quan trắc", "(h:ph)", "(h:ph)"],
        ["Trạm 1", "07:30", "17:00"],
    ]
    mg_tt, h_tt = detect_and_merge_multirow_headers_v25(g_tt)
    assert h_tt == ["Trạm quan trắc", "Thời gian — b.đầu — (h:ph)", "Thời gian — k.thúc — (h:ph)"]
    assert mg_tt[1:] == [["Trạm 1", "07:30", "17:00"]]

    # --- Non-TCVN Family 4: QCVN (`qcvn_07_2023_bxd`, `02_qcvn` multi-part `part_id` + Note 1 heal) ---
    q_dir = tmp_path / "qcvn_07_2023_bxd" / "tables"
    (q_dir / "csv").mkdir(parents=True)
    (q_dir / "json").mkdir(parents=True)
    with open(q_dir / "csv" / "bang_p09_01.csv", "w", encoding="utf-8-sig", newline="") as fh:
        csv.writer(fh).writerows(
            [["Loại hình - hạng mục", "Tỷ lệ, %"], ["1. Cơ sở tái chế", "100"]]
        )
    (q_dir / "tables_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "tables": [
                    {
                        "table_id": "bang_p09_01",
                        "file_stem": "bang_p09_01",
                        "table_number": "1",
                        "part_id": "p09",
                        "title": "Bảng 1 - Tỷ lệ sử dụng đất",
                        "footnotes": [
                            "CHÚ THÍCH 2: Không yêu cầu bố trí dải cây xanh.",
                            "**CHÚ THÍCH:** Yêu cầu tại Bảng 1 áp dụng cho dự án mới.",
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    normalize_staged_tables_json_v25(q_dir)
    qj = json.loads((q_dir / "json" / "bang_p09_01.json").read_text(encoding="utf-8"))
    assert qj["part_id"] == "p09"
    assert qj["footnotes"][0].startswith("CHÚ THÍCH 1: Yêu cầu tại Bảng 1")
    assert qj["footnotes"][1].startswith("CHÚ THÍCH 2: Không yêu cầu")


def test_pat02_overspan_clamp_coldstart_conservation_and_two_pass_idempotency_cond02_cond03(
    tmp_path: Path,
) -> None:
    """PAT-02 + cond-02 + cond-03: Empty Vision cache preserves clean LaTeX & Pass 2 changes 0 bytes."""
    # Overspanned trailing gridSpan clamp (Bảng F.1 col_9 regression)
    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    tbl_xml = ET.fromstring(
        f'<w:tbl xmlns:w="{w_ns}">'
        "<w:tr><w:tc><w:p><w:r><w:t>Cột A</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Cột B</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc>"
        '<w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>1,30</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:tcPr><w:gridSpan w:val="3"/></w:tcPr><w:p><w:r><w:t>CHÚ THÍCH: Ghi chú</w:t></w:r></w:p></w:tc></w:tr>'
        "</w:tbl>"
    )
    hdr_rows, _, raw_grid = parse_docx_table_headers_and_cells(tbl_xml)
    assert clamp_overspanned_table_width_v25(raw_grid, hdr_rows, _FOOTNOTE_ROW_PREFIX_RE) == 2

    # Build a cold-start bundle (empty `.md/cache/formula_vision/`) with:
    # - Diagram cell (`rId901`) + Unresolved formula cell (`rId902`) whose clean LaTeX lives ONLY in CSV/MD
    # - Duplicate formula + `(22)` sub-column (`4 -> 3` cols) + Section banner (`1. Khung tự do`)
    ws_root = tmp_path / "spoke_ws"
    (ws_root / ".md" / "cache" / "formula_vision").mkdir(parents=True)  # EMPTY cache_dir!
    bundle_dir = ws_root / "legal_docs" / "03_tcvn" / "tcvn_cold_2025"
    (bundle_dir / "sources").mkdir(parents=True)
    (bundle_dir / "tables" / "csv").mkdir(parents=True)
    (bundle_dir / "tables" / "json").mkdir(parents=True)
    (bundle_dir / "figures" / "images").mkdir(parents=True)

    diag_bytes = _make_png_bytes(160, 140, (220, 230, 240))
    form_bytes = _make_png_bytes(60, 22, (250, 250, 250))
    docx_p = bundle_dir / "sources" / "tcvn_cold_2025.docx"
    Document().save(str(docx_p))
    with zipfile.ZipFile(docx_p, "r") as zin:
        entries = {name: zin.read(name) for name in zin.namelist()}
    entries["word/media/diag1.png"] = diag_bytes
    entries["word/media/form1.png"] = form_bytes
    rels_s = (
        entries["word/_rels/document.xml.rels"]
        .decode("utf-8")
        .replace(
            "</Relationships>",
            '<Relationship Id="rId901" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/diag1.png"/>'
            '<Relationship Id="rId902" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/form1.png"/>'
            "</Relationships>",
        )
    )
    entries["word/_rels/document.xml.rels"] = rels_s.encode("utf-8")
    tbl_block = (
        '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:r><w:t>Bảng 9 - Độ mảnh giới hạn</w:t></w:r></w:p>"
        '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        "<w:tr>"
        "<w:tc><w:p><w:r><w:t>Sơ đồ khung</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Hệ số</w:t></w:r></w:p></w:tc>"
        '<w:tc><w:tcPr><w:gridSpan w:val="2"/></w:tcPr><w:p><w:r><w:t>Công thức tính</w:t></w:r></w:p></w:tc>'
        "</w:tr>"
        "<w:tr>"
        '<w:tc><w:tcPr><w:gridSpan w:val="4"/></w:tcPr><w:p><w:r><w:t>1. Khung tự do</w:t></w:r></w:p></w:tc>'
        "</w:tr>"
        "<w:tr>"
        '<w:tc><w:p><w:r><a:blip r:embed="rId901"/></w:r></w:p></w:tc>'
        "<w:tc><w:p><w:r><w:t>0,5</w:t></w:r></w:p></w:tc>"
        '<w:tc><w:p><w:r><a:blip r:embed="rId902"/></w:r></w:p></w:tc>'
        "<w:tc><w:p><w:r><w:t>(22)</w:t></w:r></w:p></w:tc>"
        "</w:tr>"
        "</w:tbl>"
    )
    doc_s = (
        entries["word/document.xml"]
        .decode("utf-8")
        .replace("<w:sectPr", f"{tbl_block}<w:sectPr", 1)
    )
    entries["word/document.xml"] = doc_s.encode("utf-8")
    with zipfile.ZipFile(docx_p, "w") as zout:
        for k, v in entries.items():
            zout.writestr(k, v)

    clean_ocr_formula = r"$1,0 + 0,2\bar{\lambda} \le 1,6$"
    with open(
        bundle_dir / "tables" / "csv" / "bang_09.csv", "w", encoding="utf-8-sig", newline=""
    ) as fh:
        csv.writer(fh).writerows(
            [
                ["Sơ đồ khung", "Hệ số", "Công thức tính", "Công thức tính"],
                ["1. Khung tự do", "1. Khung tự do", "1. Khung tự do", "1. Khung tự do"],
                ["", "0,5", clean_ocr_formula, "(22)"],
            ]
        )
    (bundle_dir / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "tables": [
                    {
                        "table_id": "bang_09",
                        "file_stem": "bang_09",
                        "table_number": "9",
                        "title": "Bảng 9 - Độ mảnh giới hạn",
                        "footnotes": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    md_p = bundle_dir / "tcvn_cold_2025.md"
    md_p.write_text(
        '<a id="bang-bang-09"></a>\n'
        "### Bảng 9 - Độ mảnh giới hạn\n\n"
        "| Sơ đồ khung | Hệ số | Công thức tính | Công thức tính |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| 1. Khung tự do | 1. Khung tự do | 1. Khung tự do | 1. Khung tự do |\n"
        f"|  | 0,5 | {clean_ocr_formula} | (22) |\n",
        encoding="utf-8",
    )

    # Pass 1 (with EMPTY Vision cache!)
    rehydrate_standard_visual_fidelity(bundle_dir, docx_p)
    normalize_staged_tables_json_v25(bundle_dir / "tables")

    with open(
        bundle_dir / "tables" / "csv" / "bang_09.csv", encoding="utf-8-sig", newline=""
    ) as fh:
        pass1_rows = list(csv.reader(fh))
    # 4 -> 3 columns coalesced, banner isolated to col 0 only, AND clean formula + (22) conserved!
    assert pass1_rows[0] == ["Sơ đồ khung", "Hệ số", "Công thức tính"]
    assert pass1_rows[1][0].strip("*") == "1. Khung tự do" and pass1_rows[1][1:] == ["", ""]
    assert pass1_rows[2][2] == r"$1,0 + 0,2\bar{\lambda} \le 1,6 \qquad (22)$"
    md_out = md_p.read_text(encoding="utf-8")
    assert "![Sơ đồ](figures/images/tbl_09_" in md_out
    assert any(
        "1. Khung tự do" in ln and ln.count("1. Khung tự do") == 1
        for ln in md_out.splitlines()
        if ln.startswith("|")
    )

    def _bundle_digest(root: Path) -> dict[str, str]:
        return {
            p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and "sources" not in p.relative_to(root).parts
        }

    digest_pass1 = _bundle_digest(bundle_dir)

    # Pass 2 Idempotency Check (`cond-02` + `cond-03` on already-coalesced 3-column CSV!)
    rehydrate_standard_visual_fidelity(bundle_dir, docx_p)
    normalize_staged_tables_json_v25(bundle_dir / "tables")
    digest_pass2 = _bundle_digest(bundle_dir)
    assert digest_pass2 == digest_pass1

    # Also verify pure-Markdown GFM duplicate-header coalescing is idempotent
    raw_md = "| Cột A | Giá trị | Giá trị |\n| :--- | :--- | :--- |\n| Mục 1 | 10 | 10 |\n"
    c1, n1 = coalesce_markdown_duplicate_header_tables_v25(raw_md)
    assert n1 == 1
    assert "| Cột A | Giá trị |" in c1
    c2, n2 = coalesce_markdown_duplicate_header_tables_v25(c1)
    assert n2 == 0
    assert c2 == c1
