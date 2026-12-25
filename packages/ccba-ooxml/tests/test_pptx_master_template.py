"""Tests for CCBA Master PowerPoint Template (.potx), Loader, and Component Kit."""

from __future__ import annotations

import zipfile
from pathlib import Path

from ccba_ooxml.pptx import (
    CCBA_LAYOUT_NAMES,
    CCBALayout,
    audit_and_validate_pptx,
    build_ccba_component_kit,
    build_ccba_master_template,
    get_master_template_path,
    load_ccba_master_template,
)


def test_build_and_load_master_template_potx(tmp_path: Path) -> None:
    """Generated `.potx` has CCBA Brand v3.4 theme, 10 named layouts, and loads cleanly."""
    potx_path = tmp_path / "CCBA_Master_Template_v3.4.potx"
    built = build_ccba_master_template(potx_path)
    assert built.is_file()

    with zipfile.ZipFile(built, "r") as zf:
        ct_xml = zf.read("[Content_Types].xml").decode("utf-8")
        assert "presentationml.template.main+xml" in ct_xml
        assert "slideLayout11.xml" not in ct_xml
        theme_xml = zf.read("ppt/theme/theme1.xml").decode("utf-8")
        assert 'name="CCBA Brand v3.4"' in theme_xml
        assert 'val="363883"' in theme_xml
        assert 'val="DA251C"' in theme_xml
        assert 'val="005A9C"' in theme_xml
        assert 'typeface="Segoe UI"' in theme_xml
        master_xml = zf.read("ppt/slideMasters/slideMaster1.xml").decode("utf-8")
        assert "Smarter" in master_xml
        assert "Faster" in master_xml
        assert "Better" in master_xml

    # Loading with keep_starter_slide=True exposes the starter Cover slide
    prs_starter = load_ccba_master_template(built, keep_starter_slide=True)
    assert len(prs_starter.slides) == 1
    assert tuple(lay.name for lay in prs_starter.slide_layouts) == CCBA_LAYOUT_NAMES

    # Loading with default keep_starter_slide=False yields 0 slides + full 10 layouts
    prs_clean = load_ccba_master_template(built, keep_starter_slide=False)
    assert len(prs_clean.slides) == 0
    assert len(prs_clean.slide_layouts) == 10
    assert (
        prs_clean.slide_layouts[CCBALayout.SECTION_DIVIDER_DARK].name == "02_Section_Divider_Dark"
    )
    assert prs_clean.slide_layouts[CCBALayout.BLANK_CHROME].name == "10_Blank_Chrome"


def test_bundled_potx_and_component_kit_pass_ooxml_and_brand_gate(tmp_path: Path) -> None:
    """Bundled `.potx` and generated 12-slide Component Kit pass OOXML + Brand v3.4 QA."""
    bundled = get_master_template_path()
    assert bundled is not None and bundled.is_file()

    # Verify a deck instantiated from bundled .potx passes OOXML + Brand QA
    prs_from_bundled = load_ccba_master_template(bundled, keep_starter_slide=True)
    starter_pptx = tmp_path / "from_bundled_master.pptx"
    prs_from_bundled.save(str(starter_pptx))
    starter_report = audit_and_validate_pptx(starter_pptx, check_brand=True)
    assert starter_report.ooxml_valid, f"Schema issues: {starter_report.schema_issues}"
    assert starter_report.brand_issues == [], f"Brand issues: {starter_report.brand_issues}"

    # Verify full 12-slide Component Kit passes deterministic OOXML + geometry + brand QA
    kit_path = tmp_path / "CCBA_Component_Kit_v3.4.pptx"
    saved_kit = build_ccba_component_kit(kit_path, template_path=bundled)
    assert saved_kit.is_file()
    kit_report = audit_and_validate_pptx(saved_kit, check_brand=True)
    assert kit_report.ooxml_valid, f"Kit schema issues: {kit_report.schema_issues}"
    assert kit_report.brand_issues == [], f"Kit brand issues: {kit_report.brand_issues}"
    assert kit_report.inventory_issue_count == 0, f"Kit geom issues: {kit_report.inventory_issues}"
    assert kit_report.passed
