"""Tests for PPTX Suite v2: CLI, title-wrap QA, DeckBuilder Master hook, Source Audit & Exec Deck."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

from docx import Document

from ccba_ooxml.pptx import (
    CCBA_LAYOUT_NAMES,
    DeckBuilder,
    add_executive_chrome,
    audit_and_validate_pptx,
    audit_source_tables,
    build_exec_deck_from_yaml,
    export_ccba_template_bundle,
    load_ccba_master_template,
    parse_vn_number,
)


def test_deck_builder_inherits_ccba_master_theme_and_layouts(tmp_path: Path) -> None:
    """16:9 Markdown decks built via DeckBuilder embed CCBA Brand v3.4 theme & 10 layouts."""
    out = tmp_path / "swiss_with_master.pptx"
    DeckBuilder().build_from_markdown("# Title Slide\n\n---\n\n## Slide Two\n\n- Bullet one\n", out)
    assert out.is_file()
    with zipfile.ZipFile(out, "r") as zf:
        theme_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
        assert 'name="CCBA Brand v3.4"' in theme_xml
        assert 'typeface="Segoe UI"' in theme_xml
    from pptx import Presentation

    prs = Presentation(str(out))
    assert tuple(lay.name for lay in prs.slide_layouts) == CCBA_LAYOUT_NAMES


def test_qa_detects_single_line_title_wrap_and_word_density(tmp_path: Path) -> None:
    """QA catches 30pt executive titles that wrap onto 2 lines and collide with subtitle."""
    prs = load_ccba_master_template(keep_starter_slide=False)
    slide = prs.slides.add_slide(prs.slide_layouts[9])
    add_executive_chrome(
        slide,
        "TEST",
        "Tiêu Đề Quá Dài Sẽ Gãy Sang Dòng Thứ Hai Và Đè Lên Dòng Dẫn Ý Phía Dưới",
        "FOOTER",
        1,
        subtitle="Dòng phụ ngay bên dưới tiêu đề chính.",
        master_backed=True,
    )
    out = tmp_path / "title_wrap.pptx"
    prs.save(str(out))

    report = audit_and_validate_pptx(out, check_brand=True, max_words_per_slide=10)
    assert any("wraps onto 2 lines" in msg for msg in report.brand_issues)
    assert len(report.density_warnings) == 1
    assert report.word_counts[1] > 10


def test_export_ccba_template_bundle_creates_all_four_files(tmp_path: Path) -> None:
    """Template bundle contains .potx, Component Kit .pptx, PS1 installer, and Vietnamese guide."""
    res = export_ccba_template_bundle(tmp_path / "bundle", include_installer=True)
    assert set(res.keys()) == {"potx", "component_kit", "installer_ps1", "guide_md"}
    for p in res.values():
        assert p.is_file() and p.stat().st_size > 100
    assert "Custom Office Templates" in res["installer_ps1"].read_text(encoding="utf-8-sig")


def test_source_audit_parses_vn_numbers_and_catches_sum_and_year_errors(tmp_path: Path) -> None:
    """Phase 1 source audit detects sum mismatches and header year typos in `.docx` tables."""
    assert parse_vn_number("143,89") == 143.89
    assert parse_vn_number("1.234,56") == 1234.56
    assert parse_vn_number("121,1%") is None
    assert parse_vn_number("3-5") is None

    doc = Document()
    tbl = doc.add_table(rows=4, cols=3)
    data = [
        ("Lĩnh vực", "Kế hoạch 2026", "Tiền về 2026"),
        ("TVGS", "25,00", "30,23"),
        ("Thiết kế", "22,00", "21,32"),
        ("Tổng cộng", "47,00", "51,70"),  # sum is 51.55 -> delta +0.15
    ]
    for r_i, row in enumerate(data):
        for c_i, val in enumerate(row):
            tbl.cell(r_i, c_i).text = val
    docx_path = tmp_path / "sample_report.docx"
    doc.save(str(docx_path))

    report = audit_source_tables(docx_path, target_year=2027)
    assert report.tables_scanned == 1
    assert not report.clean
    kinds = {i.kind for i in report.issues}
    assert "sum_mismatch" in kinds
    assert "year_mismatch" in kinds


def test_exec_deck_yaml_compiles_all_archetypes_and_passes_qa(tmp_path: Path) -> None:
    """Declarative YAML-IR exec-deck builds native Master-backed deck passing full Brand QA."""
    yaml_spec = tmp_path / "demo_2027.yaml"
    yaml_spec.write_text(
        """
meta:
  footer_default: "IBST · CCBA 2027"
  check_brand: true
slides:
  - type: cover
    kicker: "BÁO CÁO KẾ HOẠCH 2027"
    date_line: "THÁNG 01 NĂM 2027 · HÀ NỘI"
    title: "KẾ HOẠCH CÔNG TÁC NĂM 2027"
    title_accent: "CHUYỂN ĐỔI SỐ & TĂNG TỐC"
    subtitle: "Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng (CCBA)"
    speaker_notes: "Lời mở đầu trình bày kế hoạch 2027."
  - type: section_divider
    kicker: "PHẦN I · CHIẾN LƯỢC"
    title: "Mục Tiêu & Đòn Bẩy Tăng Trưởng"
    summary: "Tập trung 04 nhóm dịch vụ mũi nhọn và chuẩn hóa nền tảng số."
  - type: agenda
    title: "Bố Cục Trình Bày"
    items:
      - heading: "Mục tiêu Tài chính"
        description: "Đăng ký doanh thu 65,0 tỷ đồng."
        color: navy
      - heading: "Chiến lược 04 Dịch vụ"
        description: "BIM-AI, TVTK, TVGS và Khảo sát Kiểm định."
        color: red
  - type: kpi_cards
    title: "03 Chỉ Tiêu Trọng Tâm 2027"
    cards:
      - label: "Đăng ký Doanh thu"
        value: "65,0 Tỷ"
        delta: "05 nhóm lĩnh vực"
        color: navy
      - label: "Mũi nhọn BIM"
        value: "5,0 Tỷ"
        delta: "7,7% cơ cấu"
        color: green
      - label: "Tuyển dụng mới"
        value: "5 – 9"
        delta: "Kỹ sư & Kiến trúc sư"
        color: red
    takeaway: "Kết hợp chuyên môn kỹ thuật sâu với trợ lý AI và IBST-iCDE."
  - type: chart_focus
    title: "Cơ Cấu Doanh Thu Dự Kiến"
    insight_heading: "ĐIỂM NHẤN CƠ CẤU"
    insights:
      - "TVGS & QLDA giữ vai trò trụ cột ổn định."
      - "BIM và Khảo sát tăng tỷ trọng lên 15,4%."
    chart:
      type: bar
      categories: ["BIM", "Khảo sát", "Thẩm tra", "Thiết kế", "TVGS"]
      series:
        - name: "Đăng ký 2027"
          values: [5.0, 5.0, 10.0, 20.0, 25.0]
          color: navy
  - type: table_focus
    title: "Bảng Phân Bổ Chỉ Tiêu"
    headers: ["Lĩnh vực", "Đăng ký (Tỷ)", "Tỷ trọng"]
    rows:
      - ["TVGS & QLDA", "25,0", "38,5%"]
      - ["Thiết kế", "20,0", "30,8%"]
      - ["TỔNG CỘNG", "45,0", "69,3%"]
  - type: two_column
    title: "So Sánh Hai Trọng Tâm"
    left:
      heading: "NĂNG LỰC CỐT LÕI"
      bullets: ["Đội ngũ 81 cán bộ cơ hữu", "Văn phòng Bắc – Nam"]
    right:
      heading: "ĐÒN BẨY CÔNG NGHỆ"
      bullets: ["Nền tảng IBST-iCDE", "Hệ sinh thái AI Hub – Spoke"]
  - type: four_grid
    title: "04 Trọng Tâm Cải Tiến"
    cards:
      - heading: "01 · Đấu thầu"
        bullets: ["Sàng lọc gói thầu theo năng lực lõi."]
      - heading: "02 · Công nợ"
        bullets: ["Rút ngắn chu kỳ hồ sơ nghiệm thu."]
      - heading: "03 · QLCL"
        bullets: ["Kiểm tra chéo định kỳ các dự án."]
      - heading: "04 · Số hóa"
        bullets: ["Triển khai IBST-iCDE đồng bộ."]
  - type: chevrons
    title: "04 Nhóm Dịch Vụ Chiến Lược"
    pillars:
      - tag: "NHÓM 01"
        title: "BIM & AI"
        body: "Tự động hóa kiểm chứng mô hình."
      - tag: "NHÓM 02"
        title: "TVTK & Thẩm tra"
        body: "Ưu tiên phân khúc Data Center."
      - tag: "NHÓM 03"
        title: "TVGS & QLDA"
        body: "Mở rộng dự án vốn FDI."
      - tag: "NHÓM 04"
        title: "Khảo sát & KĐ"
        body: "Phát triển thị trường phía Nam."
    gap_pill: "NGUỒN VIỆC CHUYỂN TIẾP DỒI DÀO CHO 2027"
  - type: photo_gallery
    title: "Thư Viện Ảnh Hoạt Động"
    tiles:
      - tag: "01 · HTQT"
        caption: "Ký kết MOU quốc tế"
      - tag: "02 · Học thuật"
        caption: "Hội thảo AI4Cons"
  - type: closing
    title: "TRÂN TRỌNG CẢM ƠN"
    subtitle: "CHÚC MỪNG NĂM MỚI 2027"
""",
        encoding="utf-8",
    )

    out_pptx = tmp_path / "demo_2027.pptx"
    summary = build_exec_deck_from_yaml(yaml_spec, out_pptx, run_qa=True)
    assert summary["success"] is True, f"QA failed: {summary.get('qa')}"
    assert summary["slide_count"] == 11
    assert summary["qa"]["passed"] is True

    # Verify CLI `pptx-qa` returns exit code 0 on the compiled presentation
    proc = subprocess.run(
        [sys.executable, "-m", "ccba_ooxml", "pptx-qa", str(out_pptx)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OVERALL_QA_PASSED: True" in proc.stdout
