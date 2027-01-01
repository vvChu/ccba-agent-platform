"""Regression and contract tests for OKF v2.5 Unified Pipeline Hardening (GAP-01..GAP-07)."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from ccba_legal import (
    FederatedLegalEngine,
    LegalKnowledgeEngine,
    canonicalize_clause_id,
    ensure_bundle_templates_frontmatter_v25,
    generate_bundle_ast_and_qa,
    inject_semantic_anchors,
    normalize_docx_markdown,
    normalize_staged_tables_json_v25,
    rewrite_modular_annex_fragments,
    scan_docx_table_units_and_dom,
)
from ccba_legal.converters.standard.handlers.heading_handler import (
    compose_standard_clause_anchor,
)
from ccba_legal.mcp_server import get_legal_clause_tool, get_legal_figure_tool


def test_amendment_quote_and_bare_dieu_preserve_outer_current_dieu() -> None:
    """Verify quoted and bare amendment `Điều` blocks never overwrite outer `current_dieu`."""
    raw_vbpl = (
        "Điều 1. Sửa đổi, bổ sung một số điều của Luật Quy hoạch\n\n"
        "1. Sửa đổi, bổ sung Điều 2 như sau:\n"
        "Điều 2. Giải thích từ ngữ trong luật cũ\n"
        "1. Quy hoạch là việc sắp xếp, phân bố không gian.\n"
        "2. Quy hoạch tích hợp là phương pháp tiếp cận tổng hợp.”.\n\n"
        "2. Sửa đổi, bổ sung Điều 9 và Điều 15a như sau:\n"
        "“Điều 9. Chi phí cho hoạt động quy hoạch\n"
        "1. Chi phí lập quy hoạch dùng vốn đầu tư công.\n"
        "Điều 15a. Thẩm quyền đặc thù\n"
        "1. Chính phủ quy định chi tiết Điều này.”.\n\n"
        "3. Sửa đổi, bổ sung khoản 2 Điều 16 như sau:\n"
        "“2. Cơ quan lập quy hoạch chủ trì phối hợp.”.\n"
    )
    anchored = inject_semantic_anchors(raw_vbpl, archetype="VBPL_ADMIN")
    assert '<a id="dieu-1"></a>' in anchored
    assert '<a id="dieu-1-khoan-1"></a>' in anchored
    assert '<a id="dieu-1-khoan-2"></a>' in anchored
    assert '<a id="dieu-1-khoan-3"></a>' in anchored
    assert '<a id="dieu-2"></a>' not in anchored
    assert '<a id="dieu-9"></a>' not in anchored
    assert '<a id="dieu-15a"></a>' not in anchored
    assert '<a id="dieu-9-khoan-3"></a>' not in anchored


def test_compose_standard_clause_anchor_multipart_and_annex_disambiguation() -> None:
    """Verify `(multipart × annex)` anchor composition eliminates collisions."""
    single_main = SimpleNamespace(is_multipart_doc=False, current_part="p01", current_target="main")
    assert compose_standard_clause_anchor(single_main, "1.1") == "muc-1-1"

    multi_main = SimpleNamespace(is_multipart_doc=True, current_part="p02", current_target="main")
    assert compose_standard_clause_anchor(multi_main, "1.1") == "muc-p02-1-1"

    annex_a_match = SimpleNamespace(is_multipart_doc=False, current_part=None, current_target="A")
    assert compose_standard_clause_anchor(annex_a_match, "A.1.2") == "muc-a-1-2"
    assert compose_standard_clause_anchor(annex_a_match, "1.2") == "phu-luc-a-muc-1-2"
    # Roman I.1 inside Annex A vs Annex B must carry phu-luc-a / phu-luc-b prefix
    assert compose_standard_clause_anchor(annex_a_match, "I.1") == "phu-luc-a-muc-i-1"
    annex_b_roman = SimpleNamespace(is_multipart_doc=False, current_part=None, current_target="B")
    assert compose_standard_clause_anchor(annex_b_roman, "I.1") == "phu-luc-b-muc-i-1"

    multi_annex = SimpleNamespace(is_multipart_doc=True, current_part="p01", current_target="A")
    assert compose_standard_clause_anchor(multi_annex, "1.1") == "phu-luc-a-p01-muc-1-1"


def test_ast_absorbs_asset_anchors_and_get_clause_annex_alias_and_mcp_ambiguous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify asset anchors do not truncate clauses, annex clauses resolve, and ambiguous MCP errors."""
    corpus = tmp_path / "legal_docs"
    reg_path = tmp_path / "legal_registry.yaml"
    bdir = corpus / "02_qcvn" / "qcvn_07_test"
    (bdir / "annexes").mkdir(parents=True)
    (bdir / "figures" / "images").mkdir(parents=True)
    (bdir / "figures" / "cards").mkdir(parents=True)
    (bdir / "tables" / "csv").mkdir(parents=True)
    (bdir / "tables" / "json").mkdir(parents=True)
    (bdir / "templates").mkdir(parents=True)

    reg_path.write_text(
        yaml.safe_dump(
            {
                "standards": [
                    {
                        "id": "qcvn_07_test",
                        "document_number": "QCVN 07:2023/BXD",
                        "status": "active",
                        "bundle_path": "legal_docs/02_qcvn/qcvn_07_test/",
                    }
                ]
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    (bdir / "metadata.yaml").write_text(
        "id: qcvn_07_test\ndocument_number: QCVN 07:2023/BXD\nstatus: active\n",
        encoding="utf-8",
    )
    (bdir / "qcvn_07_test.md").write_text(
        "---\nid: qcvn_07_test\n---\n\n"
        "## MỤC LỤC\n- [PHỤ LỤC A](#phu-luc-a)\n\n"
        "## Lời nói đầu\n\n"
        '<a id="muc-p01-1-1"></a>\n### 1.1  Cấp nước đô thị:\n\n'
        '<a id="formula-1"></a>\n$$Q = v \\cdot A \\qquad (1)$$\n\n'
        '<a id="hinh-1"></a>\n![Hình 1](figures/images/hinh_1.png)\n\n'
        '<a id="muc-p02-1-1"></a>\n### 1.1  Thoát nước đô thị\nNội dung phần 2.\n\n'
        '<a id="muc-p02-2-1"></a>\n### 2.1  Mục chỉ có ở phần 2\nNội dung riêng 2.1.\n',
        encoding="utf-8",
    )
    (bdir / "annexes" / "phu_luc_a_thiet_ke.md").write_text(
        '<a id="phu-luc-a"></a>\n## PHỤ LỤC A (Quy định) — Tính toán chi tiết\n\n'
        '<a id="muc-a-1-1"></a>\n### A.1.1  Công thức kiểm tra trong phụ lục\nNội dung phụ lục A.1.1.\n',
        encoding="utf-8",
    )
    (bdir / "figures" / "images" / "hinh_1.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00")
    (bdir / "figures" / "images" / "tbl_01_abcdef12.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00")
    (bdir / "tables" / "csv" / "bang_01.csv").write_text("Cột 1,Cột 2\nA,B\n", encoding="utf-8")
    (bdir / "tables" / "json" / "bang_01.json").write_text(
        json.dumps(
            {
                "title": "Bảng 1",
                "headers": ["Cột 1", "Cột 2"],
                "records": [{"Cột 1": "A", "Cột 2": "B"}],
                "rows_count": 2,
            }
        ),
        encoding="utf-8",
    )
    (bdir / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "doc_id": "qcvn_07_test",
                "total_tables": 1,
                "tables": [
                    {
                        "table_id": "bang_01",
                        "file_stem": "bang_01",
                        "table_number": "1",
                        "title": "Bảng 1",
                        "rows_count": 2,
                        "columns_count": 2,
                        "headers": ["Cột 1", "Cột 2"],
                        "csv_path": "tables/csv/bang_01.csv",
                        "json_path": "tables/json/bang_01.json",
                        "footnotes": ["Chú thích chuẩn"],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (bdir / "templates" / "mau_01.md").write_text(
        "# Mẫu số 01: Đơn đề nghị đấu nối\nNội dung [mục](5).\n", encoding="utf-8"
    )
    (bdir / "templates" / "templates_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "doc_id": "qcvn_07_test",
                "total_templates": 1,
                "templates": [
                    {
                        "template_id": "mau_01",
                        "code": "Mẫu số 01",
                        "title": "Đơn đề nghị đấu nối hạ tầng",
                        "rel_path": "templates/mau_01.md",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    rewrite_modular_annex_fragments(bdir)
    assert "(annexes/phu_luc_a_thiet_ke.md#phu-luc-a)" in (bdir / "qcvn_07_test.md").read_text(
        encoding="utf-8"
    )

    normalize_staged_tables_json_v25(bdir / "tables")
    t_json = json.loads((bdir / "tables" / "json" / "bang_01.json").read_text(encoding="utf-8"))
    assert t_json["schema_version"] == "2.5"
    assert "records" not in t_json
    assert t_json["rows_count"] == 1 == len(t_json["rows"])
    assert t_json["footnotes"] == ["Chú thích chuẩn"]

    ensure_bundle_templates_frontmatter_v25(bdir, "QCVN 07:2023/BXD")
    tpl_txt = (bdir / "templates" / "mau_01.md").read_text(encoding="utf-8")
    assert tpl_txt.startswith("---\n")
    assert r"\(5\)" in tpl_txt

    clauses, qa = generate_bundle_ast_and_qa(bdir)
    c_ids = [c["clause_id"] for c in clauses]
    assert "formula-1" not in c_ids and "hinh-1" not in c_ids
    p01_node = next(c for c in clauses if c["clause_id"] == "muc-p01-1-1")
    assert "formula-1" in p01_node["adjacency"]["formulas"]
    assert "hinh-1" in p01_node["adjacency"]["figures"]
    assert not any("$$" in q["question"] for q in qa)
    assert (bdir / "annexes" / "annexes_catalog.json").is_file()
    fig_cat = yaml.safe_load(
        (bdir / "figures" / "figures_catalog.yaml").read_text(encoding="utf-8")
    )
    assert fig_cat["schema_version"] == "2.5"
    roles = {Path(f["image_relpath"]).name: f["role"] for f in fig_cat["figures"]}
    assert roles["tbl_01_abcdef12.png"] == "table_cell_sketch"

    engine = LegalKnowledgeEngine(registry_path=reg_path, corpus_dir=corpus)
    # 1. Annex clause lookup (both canonical and dotted A.1.1)
    assert canonicalize_clause_id("A.1.1") == "muc-a-1-1"
    anx_clause = engine.get_clause("qcvn_07_test", "A.1.1")
    assert anx_clause is not None
    assert "bundle_path" not in anx_clause
    assert anx_clause["source_file"] == "annexes/phu_luc_a_thiet_ke.md"
    assert "Nội dung phụ lục A.1.1" in anx_clause["content"]

    # 2. Parent clause includes equation without truncation + reverse asset lookup works
    full_p01 = engine.get_clause("qcvn_07_test", "muc-p01-1-1")
    assert full_p01 is not None and "Q = v" in full_p01["content"]
    rev_asset = engine.get_clause("qcvn_07_test", "formula-1")
    assert rev_asset is not None and rev_asset["clause_id"] == "muc-p01-1-1"
    assert rev_asset["resolved_from_asset"] == "formula-1"

    # 3. Unambiguous single-candidate alias vs ambiguous multi-part error on MCP
    unamb = engine.get_clause("qcvn_07_test", "muc-2-1")
    assert unamb is not None and unamb["clause_id"] == "muc-p02-2-1"
    assert unamb["resolved_from_alias"] == "muc-2-1"

    monkeypatch.setenv("CCBA_LEGAL_CORPUS_PATH", str(corpus))
    from ccba_legal import mcp_server

    mcp_server._KNOWLEDGE_ENGINE_CACHE.clear()
    mcp_server._ENGINE_CACHE.clear()
    amb_payload, is_err = get_legal_clause_tool("qcvn_07_test", "1.1")
    assert is_err is True
    assert amb_payload["ambiguous"] is True
    assert amb_payload["ambiguous_candidates"] == ["muc-p01-1-1", "muc-p02-1-1"]

    fig_payload, fig_err = get_legal_figure_tool("qcvn_07_test", "tbl_01_abcdef12")
    assert fig_err is False
    assert fig_payload["role"] == "table_cell_sketch"
    assert "bundle_path" not in fig_payload

    # 4. FederatedLegalEngine indexes template & table surrogates with scope support
    fed = FederatedLegalEngine(
        corpus_paths=[corpus], registry_path=reg_path, embedding_enabled=False
    )
    tpl_hits = fed.query("Đơn đề nghị đấu nối hạ tầng", scope="templates", top_k=3)
    assert tpl_hits and tpl_hits[0]["chunk_type"] == "template"
    assert tpl_hits[0]["asset_id"] == "mau_01"

    assert normalize_docx_markdown("Xem chú thích [1](#_ftn1) và [Mục 2](#_Toc999).") == (
        "Xem chú thích 1 và Mục 2."
    )
    assert callable(scan_docx_table_units_and_dom)
