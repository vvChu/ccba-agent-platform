"""Unit tests for Round 5 OKF v2.5 visual fidelity & verified override remediation."""

from __future__ import annotations

import csv
import hashlib
import json
import zipfile
from pathlib import Path

import yaml

from ccba_legal import (
    apply_verified_formula_and_table_overrides_v25,
    normalize_markdown_inline_tables_and_headings_v25,
    rehydrate_broken_grid_tables_from_docx_v25,
)


def _write_minimal_docx(
    docx_path: Path, rels_xml: str, doc_xml: str, media: dict[str, bytes]
) -> None:
    """Create a minimal valid OpenXML archive for deterministic unit testing."""
    docx_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(docx_path, "w") as zf:
        zf.writestr("word/_rels/document.xml.rels", rels_xml)
        zf.writestr("word/document.xml", doc_xml)
        for name, payload in media.items():
            zf.writestr(name, payload)


def test_normalize_markdown_strips_truncated_stub_and_flattens_two_tier_tables(
    tmp_path: Path,
) -> None:
    """Truncated 'Bảng 31 -' stubs are dropped and 2-tier GFM headers flatten cleanly."""
    annex = tmp_path / "annexes" / "phu_luc_e.md"
    annex.parent.mkdir(parents=True)
    annex.write_text(
        "\n".join(
            [
                "### E.3.3 Tỷ lệ lỗ mở",
                "",
                "Bảng E.3 - Giới hạn chịu lửa của tường ngoài",
                "",
                "| Nhà thuộc nhóm | Khoảng cách, m | Khoảng cách, m | Diện tích |",
                "| --- | --- | --- | --- |",
                "| Nhà thuộc nhóm | ≤ 1,5 | > 1,5 | Diện tích |",
                "| 1. Nhóm F3 | E 120 | E 60 | Xem E.4a |",
                "",
                "Bảng E.4a - Tỷ lệ tổng diện tích lớn nhất",
                "",
                '### <a id="bang-31" name="bang-31"></a>Bảng 31 -',
                "",
                "| Khoảng cách, m | Tổng diện tích, m2 | Tổng diện tích, m2 |",
                "| --- | --- | --- |",
                "| Khoảng cách, m | 9 | 14 |",
                "| 1,2 | 4 | 4 |",
                "",
            ]
        ),
        encoding="utf-8",
    )

    changed = normalize_markdown_inline_tables_and_headings_v25(tmp_path)
    assert changed == 3
    result = annex.read_text(encoding="utf-8")
    assert "Bảng 31 -" not in result
    assert (
        '### <a id="bang-e-4a" name="bang-e-4a"></a>Bảng E.4a - Tỷ lệ tổng diện tích lớn nhất'
        in result
    )
    assert (
        "| Nhà thuộc nhóm | Khoảng cách, m — ≤ 1,5 | Khoảng cách, m — > 1,5 | Diện tích |" in result
    )
    assert "| Khoảng cách, m | Tổng diện tích, m2 — 9 | Tổng diện tích, m2 — 14 |" in result
    # Idempotent on second run
    assert normalize_markdown_inline_tables_and_headings_v25(tmp_path) == 0


def test_apply_verified_formula_context_override_requires_matching_sha256(tmp_path: Path) -> None:
    """Formula override applies only when DOCX media SHA-256 and surrounding context match."""
    img_bytes = b"fake-png-lambda-uf"
    img_sha = hashlib.sha256(img_bytes).hexdigest()
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId129" Target="media/image126.png"/>'
        "</Relationships>"
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        ' xmlns:v="urn:schemas-microsoft-com:vml"'
        ' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<w:body><w:p>"
        "<w:r><w:t>CHÚ THÍCH: giá trị độ mảnh quy ước giới hạn </w:t></w:r>"
        '<w:r><w:pict><v:shape><v:imagedata r:id="rId129"/></v:shape></w:pict></w:r>'
        "<w:r><w:t> tính được theo các công thức (36) và (37).</w:t></w:r>"
        "</w:p></w:body></w:document>"
    )
    _write_minimal_docx(
        tmp_path / "sources" / "doc.docx", rels, doc_xml, {"word/media/image126.png": img_bytes}
    )

    (tmp_path / "formulas_override.yaml").write_text(
        yaml.safe_dump(
            {
                "rId129": {
                    "formula_id": "F_B10_NOTE",
                    "sha256": img_sha,
                    "latex": r"\bar{\lambda}_{uf}",
                }
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )
    md_file = tmp_path / "doc.md"
    md_file.write_text(
        "Giữ nguyên $\\bar{\\lambda}_{ef}$ ở nơi khác.\n"
        "> **CHÚ THÍCH:** giá trị độ mảnh quy ước giới hạn $\\bar{\\lambda}_{ef}$ tính được theo các công thức (36) và (37).\n",
        encoding="utf-8",
    )
    json_dir = tmp_path / "tables" / "json"
    json_dir.mkdir(parents=True)
    j_file = json_dir / "bang_10.json"
    j_file.write_text(
        json.dumps(
            {
                "footnotes": [
                    "CHÚ THÍCH: giá trị độ mảnh quy ước giới hạn $\\bar{\\lambda}_{ef}$ tính được theo các công thức (36) và (37)."
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    n_applied = apply_verified_formula_and_table_overrides_v25(tmp_path)
    assert n_applied == 2
    assert "Giữ nguyên $\\bar{\\lambda}_{ef}$ ở nơi khác." in md_file.read_text(encoding="utf-8")
    assert "giới hạn $\\bar{\\lambda}_{uf}$ tính được" in md_file.read_text(encoding="utf-8")
    assert "\\bar{\\lambda}_{uf}" in json.loads(j_file.read_text(encoding="utf-8"))["footnotes"][0]


def test_apply_table_errata_overrides_enforces_dual_sha256(tmp_path: Path) -> None:
    """Dual-SHA-256 PDF+DOCX table errata receipt patches exact cell and fails closed on hash mismatch."""
    src_dir = tmp_path / "sources"
    src_dir.mkdir(parents=True)
    pdf_p = src_dir / f"{tmp_path.name}.pdf"
    docx_p = src_dir / f"{tmp_path.name}.docx"
    pdf_p.write_bytes(b"%PDF-1.4-official")
    docx_p.write_bytes(b"PK-tvpl-docx")

    csv_dir = tmp_path / "tables" / "csv"
    json_dir = tmp_path / "tables" / "json"
    csv_dir.mkdir(parents=True)
    json_dir.mkdir(parents=True)
    cp = csv_dir / "bang_01.csv"
    with cp.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Hạng mục", "Mức độ 1"])
        w.writerow(["Khu sinh hoạt chung", "1,0m2/trẻ em"])
    jp = json_dir / "bang_01.json"
    jp.write_text(
        json.dumps(
            {
                "headers": ["Hạng mục", "Mức độ 1"],
                "rows": [{"Hạng mục": "Khu sinh hoạt chung", "Mức độ 1": "1,0m2/trẻ em"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    errata = {
        "source_pdf_sha256": hashlib.sha256(pdf_p.read_bytes()).hexdigest(),
        "source_docx_sha256": "0" * 64,  # wrong hash -> fail-closed
        "overrides": [
            {
                "table_id": "bang_01",
                "row_match": "Khu sinh hoạt chung",
                "col_index": 1,
                "old_substring": "1,0m2/trẻ em",
                "new_substring": "1,50m2/trẻ em",
            }
        ],
    }
    (tmp_path / "table_errata_overrides.yaml").write_text(yaml.safe_dump(errata), encoding="utf-8")
    assert apply_verified_formula_and_table_overrides_v25(tmp_path) == 0

    errata["source_docx_sha256"] = hashlib.sha256(docx_p.read_bytes()).hexdigest()
    (tmp_path / "table_errata_overrides.yaml").write_text(yaml.safe_dump(errata), encoding="utf-8")
    assert apply_verified_formula_and_table_overrides_v25(tmp_path) == 1
    assert "1,50m2/trẻ em" in cp.read_text(encoding="utf-8-sig")
    assert json.loads(jp.read_text(encoding="utf-8"))["rows"][0]["Mức độ 1"] == "1,50m2/trẻ em"


def test_rehydrate_broken_grid_tables_fallback_flattens_empty_headers_and_drops_dup_row(
    tmp_path: Path,
) -> None:
    """Fallback repairs empty-parent headers and duplicate row 0 even when DOCX is absent."""
    csv_dir = tmp_path / "tables" / "csv"
    json_dir = tmp_path / "tables" / "json"
    csv_dir.mkdir(parents=True)
    json_dir.mkdir(parents=True)

    cp1 = csv_dir / "bang_f_6.csv"
    with cp1.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Góc dốc", "Các vùng", "", ""])
        w.writerow(["Góc dốc", "F", "G", "H"])
        w.writerow(["5", "-1,7", "-1,2", "-0,6"])
    (json_dir / "bang_f_6.json").write_text(
        json.dumps({"headers": [], "rows": []}), encoding="utf-8"
    )

    cp2 = csv_dir / "bang_dup.csv"
    with cp2.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["STT", "Tên", "Giá trị"])
        w.writerow(["STT", "Tên", "Giá trị"])
        w.writerow(["1", "A", "10"])
    (json_dir / "bang_dup.json").write_text(
        json.dumps({"headers": [], "rows": []}), encoding="utf-8"
    )

    repaired = rehydrate_broken_grid_tables_from_docx_v25(tmp_path)
    assert repaired == 2
    j1 = json.loads((json_dir / "bang_f_6.json").read_text(encoding="utf-8"))
    assert j1["headers"] == ["Góc dốc", "Các vùng — F", "Các vùng — G", "Các vùng — H"]
    assert j1["rows_count"] == 1
    j2 = json.loads((json_dir / "bang_dup.json").read_text(encoding="utf-8"))
    assert j2["rows_count"] == 1
    assert rehydrate_broken_grid_tables_from_docx_v25(tmp_path) == 0


def test_round52_figure_formula_bar_lambda_subscript_and_md_errata(tmp_path: Path) -> None:
    """Verify image-SHA formula replacement, bar-lambda cell repair, DOCX subscripts, and MD errata."""
    img_dir = tmp_path / "figures" / "images"
    img_dir.mkdir(parents=True)
    img_p = img_dir / "tbl_23_demo.png"
    img_p.write_bytes(b"fake-lambda-x-img")
    img_sha = hashlib.sha256(img_p.read_bytes()).hexdigest()

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:tbl><w:tr><w:tc><w:p>"
        "<w:r><w:t>G</w:t></w:r>"
        '<w:r><w:rPr><w:vertAlign w:val="subscript"/></w:rPr><w:t>XD</w:t></w:r>'
        "<w:r><w:t> và GTGT và T</w:t></w:r>"
        '<w:r><w:rPr><w:vertAlign w:val="superscript"/></w:rPr><w:t>GTGT</w:t></w:r>'
        "</w:p></w:tc></w:tr></w:tbl></w:body></w:document>"
    )
    rels = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'
    docx_p = tmp_path / "sources" / f"{tmp_path.name}.docx"
    pdf_p = tmp_path / "sources" / f"{tmp_path.name}.pdf"
    _write_minimal_docx(docx_p, rels, doc_xml, {})
    pdf_p.write_bytes(b"%PDF-1.4-main")

    (tmp_path / "formulas_override.yaml").write_text(
        yaml.safe_dump({"tbl_23_demo": {"sha256": img_sha, "latex": r"\bar{\lambda}_x"}}),
        encoding="utf-8",
    )
    csv_dir = tmp_path / "tables" / "csv"
    json_dir = tmp_path / "tables" / "json"
    csv_dir.mkdir(parents=True)
    json_dir.mkdir(parents=True)
    with (csv_dir / "bang_24.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Loại", r"Giá trị $\lambda _{uf}$", "Hệ số"])
        w.writerow(
            ["1", r"[Sơ đồ: figures/images/tbl_23_demo.png] < 2; $\lambda _{x}$; GXD GTGT", ""]
        )
    (json_dir / "bang_24.json").write_text(
        json.dumps({"headers": [], "rows": [], "footnotes": [r"$\tau = \frac{V}{2t_w h_w}b_{f}$"]}),
        encoding="utf-8",
    )
    annex_p = tmp_path / "annexes" / "phu_luc_a.md"
    annex_p.parent.mkdir(parents=True)
    annex_p.write_text("hướng dẫn khí có sự cố;\n", encoding="utf-8")
    (tmp_path / "table_errata_overrides.yaml").write_text(
        yaml.safe_dump(
            {
                "source_pdf_sha256": hashlib.sha256(pdf_p.read_bytes()).hexdigest(),
                "source_docx_sha256": hashlib.sha256(docx_p.read_bytes()).hexdigest(),
                "overrides": [
                    {
                        "table_id": "bang_24",
                        "row_match": "1",
                        "col_index": 2,
                        "old_substring": "",
                        "new_substring": "1,13",
                    }
                ],
                "markdown_overrides": [
                    {
                        "file": "annexes/phu_luc_a.md",
                        "old_substring": "hướng dẫn khí có sự cố;",
                        "new_substring": "hướng dẫn khi có sự cố;",
                    }
                ],
            },
            allow_unicode=True,
        ),
        encoding="utf-8",
    )

    total = apply_verified_formula_and_table_overrides_v25(tmp_path)
    assert total >= 6
    csv_txt = (csv_dir / "bang_24.csv").read_text(encoding="utf-8-sig")
    assert r"$\bar{\lambda}_x$" in csv_txt
    assert r"\bar{\lambda}_{uf}" in csv_txt
    assert r"\bar{\lambda}_{x}" in csv_txt
    assert "G<sub>XD</sub> GTGT" in csv_txt
    assert "G<sup>TGT</sup>" not in csv_txt
    assert ",1,13" in csv_txt or ',"1,13"' in csv_txt
    j24 = json.loads((json_dir / "bang_24.json").read_text(encoding="utf-8"))
    assert "$); $b_{f}$" in j24["footnotes"][0]
    assert "hướng dẫn khi có sự cố;" in annex_p.read_text(encoding="utf-8")
