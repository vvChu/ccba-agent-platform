"""Unit tests for OKF v2.5 Visual Fidelity Deep Seams (5-Zone Appendices, Cards, KaTeX, MCP Annex)."""

from __future__ import annotations

import io
import json
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from ccba_legal.converters._vbpl_appendix_renderer import extract_vbpl_appendices_from_docx
from ccba_legal.converters.standard.handlers.formula_handler import (
    handle_formula_block,
)
from ccba_legal.converters.standard.handlers.table_handler import _normalize_and_format_grid
from ccba_legal.converters.standard.state_manager import HierarchyStateManager
from ccba_legal.converters.table_extractor import (
    _dedupe_repeated_footnote,
    classify_and_extract_tables,
)
from ccba_legal.engine import LegalKnowledgeEngine
from ccba_legal.figure_extractor import render_markdown_figure_card
from ccba_legal.formula_harvester import _validate_katex


def _set_cell_span(tc, *, grid_span: int | None = None, v_merge: str | None = None) -> None:
    tc_pr = tc.get_or_add_tcPr()
    if grid_span and grid_span > 1:
        gs = OxmlElement("w:gridSpan")
        gs.set(qn("w:val"), str(grid_span))
        tc_pr.append(gs)
    if v_merge is not None:
        vm = OxmlElement("w:vMerge")
        if v_merge:
            vm.set(qn("w:val"), v_merge)
        tc_pr.append(vm)


def _build_synthetic_vbpl_docx(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("Điều 1. Phạm vi điều chỉnh")
    doc.add_paragraph("Quy định kèm theo Phụ lục I và Mẫu số 01 tại Phụ lục II.")

    # Appendix I: Technical Normative Lookup Table (no Mẫu số -> ZONE_TECHNICAL_ANNEX)
    doc.add_paragraph("PHỤ LỤC I")
    doc.add_paragraph("CHUYÊN MÔN VÀ LĨNH VỰC CẤP CHỨNG CHỈ")
    t1 = doc.add_table(rows=5, cols=4)
    # 2-tier merged header
    t1.cell(0, 0).text = "STT"
    t1.cell(0, 1).text = "Lĩnh vực"
    t1.cell(0, 2).text = "Chuyên môn"
    t1.cell(0, 3).text = "Chuyên môn"
    t1.cell(1, 0).text = "STT"
    t1.cell(1, 1).text = "Lĩnh vực"
    t1.cell(1, 2).text = "Theo văn bằng"
    t1.cell(1, 3).text = "Theo bảng điểm"
    # Data rows with vMerge on col 1
    t1.cell(2, 0).text = "1.1"
    t1.cell(2, 1).text = "Thiết kế xây dựng"
    t1.cell(2, 2).text = "Kết cấu công trình"
    t1.cell(2, 3).text = "Có môn kết cấu"
    _set_cell_span(t1.cell(2, 1)._tc, v_merge="restart")
    t1.cell(3, 0).text = "1.2"
    t1.cell(3, 1).text = ""
    t1.cell(3, 2).text = "Đường bộ"
    t1.cell(3, 3).text = "Có môn đường bộ"
    _set_cell_span(t1.cell(3, 1)._tc, v_merge="")
    # Footnote row repeated across all 4 cells
    for c_i in range(4):
        t1.cell(4, c_i).text = "* Ghi chú: Áp dụng theo quy định chuyển tiếp."

    # Appendix II: Administrative Forms (Mẫu số 01 & Mẫu số 02 -> ZONE_FORM_TEMPLATES)
    doc.add_paragraph("PHỤ LỤC II")
    doc.add_paragraph("MẪU ĐƠN HÀNH CHÍNH")
    doc.add_paragraph("Mẫu số 01")
    doc.add_paragraph("ĐƠN ĐỀ NGHỊ CẤP CHỨNG CHỈ")
    doc.add_paragraph("Kính gửi: Sở Xây dựng")
    tf = doc.add_table(rows=2, cols=3)
    tf.cell(0, 0).text = "STT"
    tf.cell(0, 1).text = "Dự án"
    tf.cell(0, 2).text = "Ghi chú"
    tf.cell(1, 0).text = "1"
    tf.cell(1, 1).text = "Công trình A"
    tf.cell(1, 2).text = ""

    doc.add_paragraph("Mẫu số 02")
    doc.add_paragraph("GIẤY ỦY QUYỀN")
    doc.add_paragraph("Người ủy quyền: ...")

    doc.save(str(path))
    return path


def test_vbpl_5zone_appendix_renderer_preserves_2d_tables_and_routes_compartments(tmp_path: Path):
    docx_p = _build_synthetic_vbpl_docx(tmp_path / "sample.docx")
    bundle_dir = tmp_path / "nghi_dinh_test"
    bundle_dir.mkdir()

    res = extract_vbpl_appendices_from_docx(docx_p, bundle_dir, "212/2026/NĐ-CP")

    assert len(res["annexes"]) == 1
    assert len(res["templates"]) == 2

    annex_p = bundle_dir / res["annexes"][0]["rel_path"]
    annex_md = annex_p.read_text(encoding="utf-8")
    assert (
        "| STT | Lĩnh vực | Chuyên môn — Theo văn bằng | Chuyên môn — Theo bảng điểm |" in annex_md
    )
    assert "| 1.2 | Thiết kế xây dựng | Đường bộ | Có môn đường bộ |" in annex_md
    assert "**Ghi chú: Áp dụng theo quy định chuyển tiếp.:**" in annex_md or "Ghi chú:" in annex_md
    assert "data:image/" not in annex_md

    tpl01 = bundle_dir / res["templates"][0]["rel_path"]
    tpl01_md = tpl01.read_text(encoding="utf-8")
    assert "| STT | Dự án | Ghi chú |" in tpl01_md
    assert (bundle_dir / "templates" / "templates_catalog.json").is_file()


def test_table_extractor_detaches_star_footnote_and_dedupes_repeated(tmp_path: Path):
    docx_p = _build_synthetic_vbpl_docx(tmp_path / "sample.docx")
    bundle_dir = tmp_path / "nghi_dinh_tbl"
    bundle_dir.mkdir()

    tables = classify_and_extract_tables(docx_p, bundle_dir)
    assert len(tables) == 1
    assert "Phụ lục I" in tables[0]["title"]
    assert len(tables[0]["footnotes"]) == 1
    csv_text = (bundle_dir / tables[0]["csv_path"]).read_text(encoding="utf-8-sig")
    assert "* Ghi chú:" not in csv_text

    repeated = "Ghi chú: Đối với các chứng chỉ hành nghề đã cấp trước thời điểm hiệu lực. " * 6
    assert _dedupe_repeated_footnote(repeated) == (
        "Ghi chú: Đối với các chứng chỉ hành nghề đã cấp trước thời điểm hiệu lực."
    )


def test_figure_card_uses_relative_parent_path_for_card_files():
    entry = {
        "tag": "1",
        "title": "Sơ đồ",
        "anchor": "hinh-1",
        "image_relpath": "figures/images/hinh_1.png",
    }
    inline_md = render_markdown_figure_card(entry)
    card_md = render_markdown_figure_card(entry, for_card_file=True)
    assert "![Hình 1](figures/images/hinh_1.png)" in inline_md
    assert "![Hình 1](../images/hinh_1.png)" in card_md


def test_validate_katex_rejects_llm_chatter_backticks_and_dangling_operators():
    assert _validate_katex(r"$$P_2 \le t^2 f_{yd} \gamma_c$$")
    assert not _validate_katex("$$`.\n* `P_2 \\le 5`\n* End with `$$")
    assert not _validate_katex("$$Constructing the LaTeX: - Fraction$$")
    assert not _validate_katex("$$Hình ảnh bạn cung cấp là sơ đồ kỹ thuật$$")
    assert not _validate_katex(r"$$P_1 \le$$")


def test_formula_handler_merges_lookahead_tag_for_plain_math_and_image(tmp_path: Path):
    class _FakeCtx:
        def __init__(self, bdir: Path):
            self.bundle_dir = bdir
            self.rid_to_katex = {"rId99": r"$$P_2 \le 10 t^2$$"}
            self.formula_overrides: dict = {}
            self.state_mgr = HierarchyStateManager()
            self.emitted: list[str] = []

        def emit(self, chunk: str) -> None:
            self.emitted.append(chunk)

    doc = Document()
    p_expr = doc.add_paragraph("f_ba = 0,8 f_y")
    p_tag = doc.add_paragraph("(1)")
    blocks = [("p", p_expr), ("p", p_tag)]
    ctx = _FakeCtx(tmp_path)
    next_i = handle_formula_block(
        ctx, blocks, 0, p_expr.text.strip(), p_expr, "$f_{ba}$ = 0,8 $f_{y}$"
    )
    assert next_i == 2
    joined = "".join(ctx.emitted)
    assert r"\qquad (1)" in joined
    assert r"\dots" not in joined


def test_normalize_grid_expands_stacked_2col_symbol_table():
    grid = [
        [
            "A<br>$A_b$<br>$_{i}$",
            "diện tích, mm²<br>diện tích bu lông, mm²<br>bán kính quán tính, mm",
        ]
    ]
    md, norm = _normalize_and_format_grid(grid)
    assert len(norm) == 4  # synthetic header + 3 expanded symbol rows
    assert "| $i$ | bán kính quán tính, mm |" in md


def test_engine_get_annex_enforces_containment_and_reads_annex(tmp_path: Path):
    reg_dir = tmp_path / "legal_docs" / "01_vbpl" / "nd_212"
    anx_dir = reg_dir / "annexes"
    anx_dir.mkdir(parents=True)
    (anx_dir / "phu_luc_i_chuyen_mon.md").write_text(
        "# Phụ lục I — Chuyên môn\n\n| A | B |\n", encoding="utf-8"
    )
    (reg_dir / "nd_212.md").write_text("# NĐ 212\n", encoding="utf-8")
    (reg_dir / "metadata.yaml").write_text(
        "id: nd_212\ndocument_number: 212/2026/NĐ-CP\n", encoding="utf-8"
    )
    (tmp_path / "legal_registry.yaml").write_text(
        "decrees:\n- id: nd_212\n  document_number: 212/2026/NĐ-CP\n  bundle_path: legal_docs/01_vbpl/nd_212/\n",
        encoding="utf-8",
    )

    eng = LegalKnowledgeEngine(
        registry_path=tmp_path / "legal_registry.yaml",
        corpus_dir=tmp_path / "legal_docs",
    )
    res = eng.get_annex("nd_212", "phu_luc_i")
    assert res is not None
    assert res["annex_id"] == "phu_luc_i_chuyen_mon"
    assert "| A | B |" in res["content"]

    # Reject path traversal
    try:
        eng.get_annex("nd_212", "../metadata")
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_rehydrate_standard_visual_fidelity_repairs_all_defects(tmp_path: Path):
    import zipfile

    from ccba_legal import rehydrate_standard_visual_fidelity

    bdir = tmp_path / "tcvn_sample"
    (bdir / "tables" / "csv").mkdir(parents=True)
    (bdir / "tables" / "json").mkdir(parents=True)
    (bdir / "figures" / "cards").mkdir(parents=True)
    (bdir / "sources").mkdir(parents=True)

    # Synthetic DOCX with word/media/image1.png
    docx_p = bdir / "sources" / "tcvn_sample.docx"
    doc = Document()
    doc.add_paragraph("Sample")
    doc.save(str(docx_p))
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
        b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with zipfile.ZipFile(docx_p, "a") as zf:
        zf.writestr("word/media/image1.png", png_bytes)

    (bdir / "tables" / "README.md").write_text("[CSV](tables/csv/t1.csv)\n", encoding="utf-8")
    (bdir / "tables" / "csv" / "t1.csv").write_text(
        "C1,C2\n1,$Hình ảnh bạn cung cấp không chứa công thức toán học$\n", encoding="utf-8-sig"
    )
    (bdir / "figures" / "cards" / "hinh_1.md").write_text(
        "![H1](figures/images/h1.png)\n", encoding="utf-8"
    )
    (bdir / "formulas_override.yaml").write_text(
        'rId10:\n  formula_id: "F-RID10"\n  latex: "P_1 \\\\le 5 t^2"\n',
        encoding="utf-8",
    )
    (bdir / "tcvn_sample.md").write_text(
        '$$`bad`$$\n<!-- formula_id: "F-RID10" -->\n\n'
        "<!-- DIAGRAM: word/media/image1.png -->\n\n"
        '$$a = b + c$$\n<a id="cong-thuc-1"></a>\n$$\\dots \\qquad (1)$$\n\n'
        "| $A$<br>$B$<br>$_{i}$ | area<br>width<br>radius |\n| :--- | :--- |\n\n"
        "> **CHÚ THÍCH 1:** ** Trùng lặp\n> **CHÚ THÍCH 1:** Trùng lặp\n",
        encoding="utf-8",
    )

    stats = rehydrate_standard_visual_fidelity(bdir, docx_p)
    assert stats["readme_links_fixed"] == 1
    assert stats["cards_fixed"] == 1
    assert stats["overrides_applied"] == 1
    assert stats["diagrams_extracted"] == 1
    assert stats["orphan_dots_merged"] == 1
    assert stats["inline_refusals_cleaned"] == 1

    md = (bdir / "tcvn_sample.md").read_text(encoding="utf-8")
    assert "$$P_1 \\le 5 t^2$$" in md
    assert "![Sơ đồ kỹ thuật](figures/images/diagram_image1.png)" in md
    assert "$$a = b + c \\qquad (1)$$" in md
    assert "| $i$ | radius |" in md
    assert md.count("CHÚ THÍCH 1:") == 1
    assert (bdir / "figures" / "images" / "diagram_image1.png").is_file()
    assert "](csv/t1.csv)" in (bdir / "tables" / "README.md").read_text(encoding="utf-8")
    assert "](../images/h1.png)" in (bdir / "figures" / "cards" / "hinh_1.md").read_text(
        encoding="utf-8"
    )
    assert "không chứa công thức" not in (bdir / "tables" / "csv" / "t1.csv").read_text(
        encoding="utf-8-sig"
    )


def test_rehydrate_detaches_trapped_table_footnotes_and_fixes_note_order(tmp_path: Path):
    from ccba_legal import rehydrate_standard_visual_fidelity

    bdir = tmp_path / "tcvn_fn"
    (bdir / "tables" / "csv").mkdir(parents=True)
    (bdir / "tables" / "json").mkdir(parents=True)
    (bdir / "tcvn_fn.md").write_text(
        "| Mác | Giá trị |\n| :--- | :---: |\n| S235 | 235 |\n"
        "| **<sup>1)</sup> Ghi chú một.<br><sup>2)</sup> Ghi chú hai.** |  |\n\n"
        "> CHÚ THÍCH 2: Hai.\n>\n> CHÚ THÍCH 3: Ba.\n>\n> CHÚ THÍCH 4: Bốn.\n>\n>\n\n"
        "**CHÚ THÍCH 1:** Một.\n",
        encoding="utf-8",
    )
    (bdir / "tables" / "csv" / "bang_1.csv").write_text(
        'Mác,Giá trị\nS235,235\n"**<sup>1)</sup> Ghi chú một.**",\n',
        encoding="utf-8-sig",
    )
    (bdir / "tables" / "json" / "bang_1.json").write_text(
        json.dumps(
            {
                "rows": [
                    {"_row_id": 1, "Mác": "S235", "Giá trị": "235"},
                    {"_row_id": 2, "Mác": "**<sup>1)</sup> Ghi chú một.**", "Giá trị": ""},
                ],
                "footnotes": [],
            }
        ),
        encoding="utf-8",
    )

    stats = rehydrate_standard_visual_fidelity(bdir)
    assert stats["footnotes_detached"] >= 2
    md = (bdir / "tcvn_fn.md").read_text(encoding="utf-8")
    assert "| **<sup>1)" not in md
    assert "<sup>1)</sup> Ghi chú một." in md
    assert md.index("CHÚ THÍCH 1:") < md.index("CHÚ THÍCH 2:")
    csv_lines = (
        (bdir / "tables" / "csv" / "bang_1.csv").read_text(encoding="utf-8-sig").splitlines()
    )
    assert len(csv_lines) == 2
    jdata = json.loads((bdir / "tables" / "json" / "bang_1.json").read_text(encoding="utf-8"))
    assert len(jdata["rows"]) == 1
    assert len(jdata["footnotes"]) == 1


def test_4key_stacked_table_guard_expands_b13_and_rejects_peer_counterexamples():
    from ccba_legal.converters._vision_tiny_preprocessor import can_safely_expand_stacked_table

    # 1. True Positive: Bảng B.13 (1 data row, K=4 >= 3, ratio/numeric columns, DOM w:p==4, w:br==0)
    b13_rows = [
        [
            "360<br>365<br>370<br>380",
            "343/327<br>348/332<br>352/336<br>362/346",
            "9/9<br>9/9<br>9/9<br>9/9",
        ]
    ]
    ok, exp, keep = can_safely_expand_stacked_table(
        b13_rows, dom_tr_checks=[([4, 4, 4], [0, 0, 0])]
    )
    assert ok and len(exp) == 4 and keep == []

    # 2. Soft <w:br/> in DOM: must NOT expand and must record keep_soft_br_rows=[0] for offline CI
    ok_br, _exp_br, keep_br = can_safely_expand_stacked_table(
        b13_rows, dom_tr_checks=[([1, 1, 1], [3, 3, 3])]
    )
    assert not ok_br and keep_br == [0]

    # 3. Counterexample A (tcvn_5574 phu_luc_m:131): callout legend `1 - Tường... | 4 - Sàn...`
    callout = [["1 - Tường;<br>2 - Cột;<br>3 - Sàn;", "4 - Dầm;<br>5 - Mái;<br>6 - Khe."]]
    assert not can_safely_expand_stacked_table(callout)[0]

    # 4. Counterexample B (tcvn_9362:158-160): Row A has K=4 with category header, Row B has K=2
    mixed_cat = [
        ["A. Theo sức chống nén<br>Rất bền<br>Bền<br>Ít bền", "$R_n$ (MPa)<br>120<br>50<br>15"],
        ["B. Theo hệ số<br>Không mềm", "0,75<br>0,50"],
    ]
    assert not can_safely_expand_stacked_table(mixed_cat)[0]

    # 5. Counterexample C (K=2 cells & pure ordinal witness 1..3 + prose): must NOT expand
    assert not can_safely_expand_stacked_table([["a<br>b", "10<br>20"]])[0]
    assert not can_safely_expand_stacked_table(
        [["1<br>2<br>3", "Thép tấm cán nóng<br>Thép hình chữ I<br>Thép hộp rỗng"]]
    )[0]


def test_vit_preprocessor_and_symbol_consistency_auditor():
    from PIL import Image

    from ccba_legal.converters._vision_tiny_preprocessor import (
        audit_formula_symbol_consistency,
        preprocess_formula_image_for_vit,
    )

    # Create tiny 32x12 palette (mode=P) transparent image like image591.png
    im = Image.new("P", (32, 12), 0)
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    out_png, w, h = preprocess_formula_image_for_vit(buf.getvalue())
    assert (w, h) == (32, 12)
    with Image.open(io.BytesIO(out_png)) as out_im:
        assert out_im.mode == "RGB"
        assert out_im.size == (32 * 4 + 48, 12 * 4 + 48)

    # Hallucinated Hình B.1 formulas flagged when absent from standard glossary
    vocab = {r"\bar", r"\sigma", r"\varepsilon", "f_y"}
    assert audit_formula_symbol_consistency(
        r"\ddot{\sigma} = c_f f_r", "là ứng suất pháp tương đối", vocab
    )
    assert audit_formula_symbol_consistency(r"\bar{\sigma}_{u, p, 8k}", "là ứng suất bền", vocab)
    # Valid seismic \ddot{u} NOT flagged when \ddot is in that standard's Ký hiệu glossary
    assert not audit_formula_symbol_consistency(r"\ddot{u}_g", "là gia tốc nền", {r"\ddot", "u_g"})


def test_figure_hard_fence_protects_preceding_table_and_moves_legend_below_image():
    from ccba_legal.converters._standard_dom_rehydrator import apply_figure_hard_fence_on_markdown

    sample = (
        '<a id="bang-bang-b-13"></a>\n### Bảng B.13 - Cường độ\n\n'
        "| fu | fc |\n| :---: | :--- |\n| 360 | 343 |\n\n"
        "> **CHÚ THÍCH:** Chú thích của Bảng B.13.\n\n"
        '$$\\bar{\\sigma}$$\n<!-- formula_id: "F_TCVN_RID659" -->\n\n'
        "**CHÚ THÍCH:**\n\n"
        "| $\\bar{\\varepsilon}$ là biến dạng | $\\bar{\\sigma}$ là ứng suất |\n"
        "| :--- | :--- |\n"
        "| $\\bar{\\varepsilon}_u$ là bền | $\\bar{\\sigma}_u$ là bền |\n\n"
        '<a id="hinh-b_1"></a>\n\n<p align="center">\n\n![Hình B.1](../figures/images/hinh_b_1.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình B.1 — Biểu đồ</strong></p>\n'
    )
    fixed, cnt = apply_figure_hard_fence_on_markdown(sample, {"rId659"})
    assert cnt == 2
    assert "RID659" not in fixed
    # Bảng B.13 and its blockquote note remain untouched BEFORE Hình B.1
    assert fixed.index("### Bảng B.13") < fixed.index("![Hình B.1]")
    assert fixed.index("Chú thích của Bảng B.13") < fixed.index("![Hình B.1]")
    # Legend bullets including promoted row 0 now sit BETWEEN ![Hình B.1] and <strong>Hình B.1
    assert (
        fixed.index("![Hình B.1]")
        < fixed.index("- $\\bar{\\varepsilon}$ là biến dạng; $\\bar{\\sigma}$ là ứng suất")
        < fixed.index("<strong>Hình B.1")
    )


def test_figure_hard_fence_never_bridges_across_earlier_uncommented_display_math():
    from ccba_legal.converters._standard_dom_rehydrator import apply_figure_hard_fence_on_markdown

    sample = (
        "$$R_{c,u} = q_b A_b \\qquad (G.1)$$\n\n"
        "Đoạn văn quy phạm quan trọng ở giữa hai khối toán học.\n\n"
        '$$\\text{DiagramNoise}$$\n<!-- formula_id: "F_TCVN_10304_RID59" -->\n'
    )
    fixed, cnt = apply_figure_hard_fence_on_markdown(sample, {"rId59"})
    assert cnt == 1
    assert "(G.1)" in fixed
    assert "Đoạn văn quy phạm quan trọng ở giữa hai khối toán học." in fixed
    assert "RID59" not in fixed


def test_rehydrate_vbpl_primary_markdown_extracts_base64_and_restores_flattened_table(tmp_path):
    import base64

    from docx import Document
    from PIL import Image

    from ccba_legal import rehydrate_vbpl_primary_markdown

    bdir = tmp_path / "luat_99_test"
    (bdir / "sources").mkdir(parents=True)
    doc = Document()
    tbl = doc.add_table(rows=3, cols=2)
    tbl.cell(0, 0).text = "STT"
    tbl.cell(0, 1).text = "NGÀNH, NGHỀ"
    tbl.cell(1, 0).text = "233"
    tbl.cell(1, 1).text = "Tài sản mã hóa"
    tbl.cell(2, 0).text = "234"
    tbl.cell(2, 1).text = "Dữ liệu cá nhân"
    docx_p = bdir / "sources" / "luat_99_test.docx"
    doc.save(str(docx_p))

    im = Image.new("RGB", (16, 16), (255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    b64_str = base64.b64encode(buf.getvalue()).decode("ascii")

    md_p = bdir / "luat_99_test.md"
    md_p.write_text(
        f"### Điều 1. Sửa đổi\n\n![Con dấu](data:image/png;base64,{b64_str})\n\n"
        "__STT__\n\n__NGÀNH, NGHỀ__\n\n233\n\nTài sản mã hóa\n\n234\n\nDữ liệu cá nhân\n\n"
        "b) Bãi bỏ mục 97.\n",
        encoding="utf-8",
    )
    stats = rehydrate_vbpl_primary_markdown(bdir, docx_p)
    assert stats["base64_extracted"] == 1
    assert stats["flattened_tables_restored"] == 1
    out_md = md_p.read_text(encoding="utf-8")
    assert "data:image/" not in out_md
    assert "figures/images/luat_99_test_inline_01.png" in out_md
    assert "| STT | NGÀNH, NGHỀ |" in out_md
    assert "| 233 | Tài sản mã hóa |" in out_md
    assert "b) Bãi bỏ mục 97." in out_md
    assert (bdir / "figures" / "figures_catalog.yaml").is_file()


def test_post_impl_review_guards_callout_unnumbered_appendix_and_dangling_symlinks(tmp_path):
    import zipfile

    import pytest
    from docx import Document

    from ccba_legal import extract_vbpl_appendices_from_docx
    from ccba_legal.converters._standard_dom_rehydrator import _extract_la_gloss_key
    from ccba_legal.converters._standard_visual_rehydrator import (
        _expand_stacked_symbol_tables,
        _extract_media_to_figures,
    )

    # 1. md-expand-bypasses-4key: callout row `1 - Tường... | 4 - Sàn...` MUST NOT be split or renamed
    callout_md = "| 1 - Tường;<br>2 - Cột;<br>3 - Sàn; | 4 - Dầm;<br>5 - Mái;<br>6 - Khe. |\n| :--- | :--- |\n"
    assert _expand_stacked_symbol_tables(callout_md) == callout_md

    # Real symbol glossary IS expanded
    sym_md = "| $A_s$<br>$f_{yd}$<br>$E_s$ | Diện tích cốt thép<br>Cường độ tính toán<br>Mô đun đàn hồi |\n| :--- | :--- |\n"
    expanded_sym = _expand_stacked_symbol_tables(sym_md)
    assert "| Ký hiệu | Ý nghĩa |" in expanded_sym
    assert "| $A_s$ | Diện tích cốt thép |" in expanded_sym

    # 2. unnumbered-phu-luc-alias-I: bare "Phụ lục" followed by "Phụ lục I" must NOT merge!
    doc = Document()
    doc.add_paragraph("Điều 1. Quy định")
    doc.add_paragraph("Phụ lục")
    doc.add_paragraph("Danh mục thiết bị A")
    t1 = doc.add_table(rows=2, cols=2)
    t1.cell(0, 0).text, t1.cell(0, 1).text = "STT", "Thiết bị"
    t1.cell(1, 0).text, t1.cell(1, 1).text = "1", "Cẩu tháp"
    doc.add_paragraph("Phụ lục I")
    doc.add_paragraph("Danh mục thiết bị B")
    t2 = doc.add_table(rows=2, cols=2)
    t2.cell(0, 0).text, t2.cell(0, 1).text = "STT", "Thiết bị"
    t2.cell(1, 0).text, t2.cell(1, 1).text = "1", "Vận thăng"
    bdir = tmp_path / "nd_unnum_test"
    (bdir / "sources").mkdir(parents=True)
    dp = bdir / "sources" / "nd_unnum_test.docx"
    doc.save(str(dp))
    res = extract_vbpl_appendices_from_docx(dp, bdir, "99/2026/NĐ-CP")
    annex_ids = [a["appendix_id"] for a in res["annexes"]]
    assert annex_ids == ["phu_luc", "phu_luc_i"]

    # 3. write-path-symlink-gaps: dangling symlink on diagram out_path & annexes dir rejected
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("word/media/image1.png", b"\x89PNG\r\n\x1a\n")
    zbuf.seek(0)
    img_dir = tmp_path / "fig_imgs"
    img_dir.mkdir()
    (img_dir / "diagram_image1.png").symlink_to(tmp_path / "nonexistent_outside_target.png")
    with zipfile.ZipFile(zbuf, "r") as zf, pytest.raises(ValueError, match="Symlink"):
        _extract_media_to_figures(zf, "word/media/image1.png", img_dir, "")

    sym_annex = tmp_path / "sym_annexes"
    sym_annex.symlink_to(tmp_path / "outside_dir")
    with pytest.raises(ValueError, match="Symlink"):
        extract_vbpl_appendices_from_docx(
            dp, tmp_path / "b2", "99/2026/NĐ-CP", annexes_dir=sym_annex
        )

    # 4. reocr-gloss-join-key: canonical `là ...` extraction matches full paragraph & capture
    assert (
        _extract_la_gloss_key("trong đó  là ứng suất chảy tương đối")
        == "là ứng suất chảy tương đối"
    )
    assert _extract_la_gloss_key("là ứng suất chảy tương đối") == "là ứng suất chảy tương đối"

    # 5. cong-an-elif-unscoped: non-BCA, non-QCVN06, non-PCCC bundle keeps CQXD even on chua-chay anchor
    from ccba_legal import generate_bundle_ast_and_qa

    b_non_fire = tmp_path / "thong_tu_99_bxd"
    b_non_fire.mkdir()
    (b_non_fire / "metadata.yaml").write_text(
        "id: thong_tu_99_bxd\nissued_by: Bộ Xây dựng\ntitle: Thông tư 99\n",
        encoding="utf-8",
    )
    (b_non_fire / "thong_tu_99_bxd.md").write_text(
        '<a id="dieu-5-chua-chay"></a>\n### Điều 5. Hạ tầng cấp nước chữa cháy đô thị\nNội dung.\n',
        encoding="utf-8",
    )
    c_nf, q_nf = generate_bundle_ast_and_qa(b_non_fire, output_dir=b_non_fire)
    assert c_nf[0]["jurisdiction"] == "CQXD"
    assert q_nf[0]["jurisdiction"] == "CQXD"


def test_wave24_chudan_fake_headings_synthetic_annex_legend_tables_and_h516(tmp_path: Path):
    import zipfile

    from docx import Document
    from docx.shared import Inches
    from PIL import Image

    from ccba_legal._figure_zone_helpers import collect_contiguous_figure_zone
    from ccba_legal.converters._standard_visual_rehydrator import rehydrate_standard_visual_fidelity
    from ccba_legal.converters.standard.handlers.heading_handler import (
        is_between_figure_image_and_caption,
    )

    bdir = tmp_path / "tcvn_w24"
    (bdir / "sources").mkdir(parents=True)
    (bdir / "figures" / "images").mkdir(parents=True)
    (bdir / "tables" / "csv").mkdir(parents=True)
    (bdir / "tables" / "json").mkdir(parents=True)
    (bdir / "annexes").mkdir(parents=True)

    doc = Document()
    doc.add_paragraph("1 Phạm vi áp dụng")
    doc.add_paragraph("PHỤ LỤC I")
    # Hình I.14: 2 panel images + a)/b) subcaps + CHÚ DẪN multi-column callouts + CHÚ THÍCH
    for c_idx, cap_s in enumerate(("a) Hai thanh bụng giao nhau", "b) Ba thanh bụng giao nhau")):
        buf = io.BytesIO()
        Image.new("RGB", (260, 150), (220 - c_idx * 15, 220, 220)).save(buf, format="PNG")
        buf.seek(0)
        doc.add_paragraph().add_run().add_picture(buf, width=Inches(2.2))
        doc.add_paragraph(cap_s)
    doc.add_paragraph("CHÚ DẪN:")
    doc.add_paragraph("1  Thanh bụng ‟không liên tục”        3  Đoạn giao nhau của các thanh bụng")
    doc.add_paragraph("2  Thanh bụng ‟xuyên”                    4  Thanh đứng")
    doc.add_paragraph("CHÚ THÍCH:")
    doc.add_paragraph("I Hình khai triển của ống 1")
    doc.add_paragraph("Hình I.14 - Nút giao không/bản mã có các thanh bụng giao nhau")

    # Hình 5.16: 1 image + CHÚ DẪN + uppercase A) ...; C) ...; / B) ...; D) ... .
    buf516 = io.BytesIO()
    Image.new("RGB", (260, 150), (210, 210, 210)).save(buf516, format="PNG")
    buf516.seek(0)
    doc.add_paragraph().add_run().add_picture(buf516, width=Inches(2.2))
    doc.add_paragraph("CHÚ DẪN:")
    doc.add_paragraph("A) cốt thép đi qua mối nối; C) mộng răng cưa chịu cắt;")
    doc.add_paragraph("B) cốt thép chạy dọc mối nối; D) vữa chèn giữa các panen.")
    doc.add_paragraph("Hình 5.16 - Tiết diện ngang của mối nối")
    docx_p = bdir / "sources" / "tcvn_w24.docx"
    doc.save(str(docx_p))

    doc_rel = Document(str(docx_p))
    blks = [("p", p) for p in doc_rel.paragraphs]
    idx_ch1 = next(i for i, (_, p) in enumerate(blks) if "1 Phạm vi" in p.text)
    idx_cd1 = next(i for i, (_, p) in enumerate(blks) if "không liên tục" in p.text)
    assert not is_between_figure_image_and_caption(blks, idx_ch1)
    assert is_between_figure_image_and_caption(blks, idx_cd1)

    els = list(doc_rel.element.body.iterchildren())
    cap_516 = next(i for i, e in enumerate(els) if "Hình 5.16" in "".join(e.itertext()))
    with zipfile.ZipFile(docx_p, "r") as zf:
        z516, _ = collect_contiguous_figure_zone(
            els, cap_516, doc_rel.part.rels, zf, fig_tag="5.16"
        )
        assert len(z516) == 1

    (bdir / "figures" / "figures_catalog.yaml").write_text(
        "figures:\n"
        "  - tag: I.14\n    anchor: hinh-i_14\n    image_relpath: figures/images/hinh_i_14.png\n"
        "  - tag: A.2\n    anchor: hinh-a_2\n    image_relpath: figures/images/hinh_a_2.png\n",
        encoding="utf-8",
    )
    Image.new("RGB", (60, 40), (255, 255, 255)).save(bdir / "figures" / "images" / "hinh_a_2.png")
    for s in ("bang_01", "bang_phu_luc_a_2", "bang_phu_luc_a_11"):
        (bdir / "tables" / "csv" / f"{s}.csv").write_text("A,B\n1,2\n", encoding="utf-8")
        (bdir / "tables" / "json" / f"{s}.json").write_text("{}", encoding="utf-8")
    (bdir / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "total_tables": 3,
                "tables": [
                    {"table_id": "bang_01"},
                    {"table_id": "bang_phu_luc_a_2"},
                    {"table_id": "bang_phu_luc_a_11"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (bdir / "tables" / "README.md").write_text(
        "- [bang_01](csv/bang_01.csv)\n- [a2](csv/bang_phu_luc_a_2.csv)\n- [a11](csv/bang_phu_luc_a_11.csv)\n",
        encoding="utf-8",
    )
    annex_md = bdir / "annexes" / "phu_luc_i.md"
    annex_md.write_text(
        "Đoạn văn quy định trước Hình I.14.\n\n"
        "a) Hai thanh bụng giao nhau\n\n"
        "b) Ba thanh bụng giao nhau\n\n"
        "**CHÚ DẪN:**\n\n"
        '<a id="phu-luc-i-muc-1"></a>\n'
        "## 1  THANH BỤNG ‟KHÔNG LIÊN TỤC”        3  ĐOẠN GIAO NHAU CỦA CÁC THANH BỤNG\n\n"
        '<a id="phu-luc-i-muc-2"></a>\n'
        "## 2  THANH BỤNG ‟XUYÊN”                    4  THANH ĐỨNG\n\n"
        '<a id="hinh-i_14"></a>\n\n<p align="center">\n\n![Hình I.14](../figures/images/hinh_i_14.png)\n\n</p>\n\n'
        "**CHÚ THÍCH:**\n\nI Hình khai triển của ống 1\n\n"
        '<p align="center"><strong>Hình I.14 — Nút giao</strong></p>\n\n'
        '<a id="bang-bang-phu-luc-a-11"></a>\n### Bảng Phụ lục A (Phần 11)\n\n'
        "| a) Mặt sau | b) Mặt bên |\n| :--- | :--- |\n\n"
        "**CHÚ DẪN**\n\n"
        '<a id="bang-bang-phu-luc-a-2"></a>\n### Bảng Phụ lục A (Phần 2)\n\n'
        "| A | Mặt đường chữa cháy |\n| :--- | :--- |\n| H | Chiều cao PCCC |\n\n"
        '<a id="hinh-a_2"></a>\n\n<p align="center">\n\n![Hình A.2](../figures/images/hinh_a_2.png)\n\n</p>\n\n'
        '<p align="center"><strong>Hình A.2 — Chiều cao PCCC</strong></p>\n',
        encoding="utf-8",
    )

    rehydrate_standard_visual_fidelity(bdir, docx_p)
    out = annex_md.read_text(encoding="utf-8")
    assert "## 1  THANH BỤNG" not in out and "phu-luc-i-muc-1" not in out
    assert "a) Hai thanh bụng giao nhau" not in out
    assert "### Bảng Phụ lục A" not in out
    assert (
        out.index("![Hình I.14]")
        < out.index("- 1 Thanh bụng ‟không liên tục”; 3 Đoạn giao nhau của các thanh bụng")
        < out.index("**CHÚ THÍCH:**")
        < out.index("<strong>Hình I.14")
    )
    assert (
        out.index("![Hình A.2]")
        < out.index("- A; Mặt đường chữa cháy")
        < out.index("<strong>Hình A.2")
    )
    cat_after = json.loads((bdir / "tables" / "tables_catalog.json").read_text(encoding="utf-8"))
    assert [t["table_id"] for t in cat_after["tables"]] == ["bang_01"]
    assert not (bdir / "tables" / "csv" / "bang_phu_luc_a_2.csv").exists()

    # Live handler coverage: hyperlinked lettered table survives, annex legend tbl gets no synthetic
    # caption, Đơn vị tính does not leak past formula frame, unit-led lines do not become ## headings,
    # and can_safely_expand_stacked_table keeps dom_tr_checks aligned across filtered rows.
    from docx.oxml import parse_xml

    from ccba_legal.converters._vision_tiny_preprocessor import can_safely_expand_stacked_table
    from ccba_legal.converters.standard.handlers.heading_handler import handle_structural_heading
    from ccba_legal.converters.standard.handlers.table_handler import handle_table_block
    from ccba_legal.converters.standard.strategy import StandardConversionContext

    doc_h = Document()
    doc_h.add_paragraph("5 mm - tại nút gối tựa;")
    doc_h.add_paragraph("16 và 25:………… 2,8;")
    t_link = doc_h.add_table(rows=1, cols=2)
    t_link.rows[0].cells[0].paragraphs[0]._p.append(
        parse_xml(
            '<w:hyperlink xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:id="rId99">'
            "<w:r><w:t>a) Hạng mục A</w:t></w:r></w:hyperlink>"
        )
    )
    t_link.rows[0].cells[1].text = "b) Hạng mục B"
    doc_h.add_paragraph("Hình 1 - Sơ đồ sau bảng hyperlink")
    doc_h.add_paragraph("Đơn vị tính: mm")
    t_form = doc_h.add_table(rows=1, cols=2)
    t_form.rows[0].cells[0].text = "x = y + z"
    t_form.rows[0].cells[1].text = "(1.1)"
    doc_h.add_paragraph("Bảng 1 - Thông số")
    t_data = doc_h.add_table(rows=2, cols=2)
    t_data.rows[0].cells[0].text, t_data.rows[0].cells[1].text = "Cột 1", "Cột 2"
    t_data.rows[1].cells[0].text, t_data.rows[1].cells[1].text = "1", "2"
    doc_h.add_paragraph("Phụ lục A (Quy định) Minh họa")
    buf_lg = io.BytesIO()
    Image.new("RGB", (60, 40), (200, 200, 200)).save(buf_lg, format="PNG")
    buf_lg.seek(0)
    doc_h.add_paragraph().add_run().add_picture(buf_lg, width=Inches(1.0))
    doc_h.add_paragraph("CHÚ DẪN")
    t_leg = doc_h.add_table(rows=1, cols=2)
    t_leg.rows[0].cells[0].text, t_leg.rows[0].cells[1].text = "A", "Mặt đường chữa cháy"
    doc_h.add_paragraph("Hình A.1 - Sơ đồ")

    p_iter, t_iter = iter(doc_h.paragraphs), iter(doc_h.tables)
    live_blks = [
        ("p", next(p_iter)) if el.tag.endswith("p") else ("tbl", next(t_iter))
        for el in doc_h.element.body.iterchildren()
        if el.tag.endswith(("p", "tbl"))
    ]
    ctx = StandardConversionContext(bundle_dir=bdir, output_filename=None)
    k = 0
    while k < len(live_blks):
        kind, obj = live_blks[k]
        if kind == "p":
            nxt = handle_structural_heading(
                ctx, live_blks, k, obj.text.strip(), obj.text.strip(), obj
            )
            if nxt is None:
                ctx.emit(f"{obj.text.strip()}\n\n")
                k += 1
            else:
                k = nxt
        else:
            handle_table_block(ctx, obj, k, live_blks)
            k += 1
    main_out = "".join(ctx.body_md_parts)
    annex_out = "".join(ctx.annex_buffers["A"]["parts"])
    assert "a) Hạng mục A" in main_out and "b) Hạng mục B" in main_out
    assert "## 5  MM" not in main_out and "## 16  VÀ 25" not in main_out
    assert "### Bảng Phụ lục A" not in annex_out
    assert len(ctx.tables_extracted) == 1 and ctx.tables_extracted[0].get("unit") is None

    ok_dom, _, soft_rows = can_safely_expand_stacked_table(
        [["", ""], ["10<br>20<br>30", "0.1<br>0.2<br>0.3"]],
        dom_tr_checks=[([1, 1], [0, 0]), ([3, 2], [0, 1])],
    )
    assert not ok_dom and soft_rows == [0]
