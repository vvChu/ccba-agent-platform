"""Deterministic tests verifying Wave 2 PR 4 dormant skill lifecycle scoping."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from scripts.spoke.sync.coordinator import SpokeSynchronizer
from scripts.spoke.sync.scope_pruner import should_sync_skill_to_spoke

from ccba_harness.economy import count_skill_tokens_lf

pytestmark = [pytest.mark.fast, pytest.mark.unit]

HUB_ROOT = Path(__file__).resolve().parent.parent.parent
CATALOG_PATH = HUB_ROOT / ".agents" / "skills" / "platform-loader" / "catalog.yaml"


def test_lifecycle_skill_scoping_in_catalog_and_software_spoke_filter(tmp_path: Path) -> None:
    """Verify dormant skills are excluded from Software Spokes without breaking universal tools."""
    catalog = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8")) or {}
    skills = {s["name"]: s for s in catalog.get("skills", [])}

    assert skills["ccba-pptx"]["bundle"] == "_consulting"
    assert skills["ccba-pptx"]["scope"] == "universal"
    assert skills["ccba-tvpl-vip-crawler"]["bundle"] == "_consulting"
    assert skills["ccba-tvpl-vip-crawler"]["scope"] == "universal"

    for hub_skill in (
        "ccba-platform",
        "ccba-promote-sandbox",
        "ccba-docs-manager",
        "ccba-init-spoke",
    ):
        assert skills[hub_skill]["scope"] == "hub", f"{hub_skill} must have scope: hub"
        assert should_sync_skill_to_spoke(skills[hub_skill]) is False

    assert skills["ccba-chrome-debug"]["bundle"] == "_software"
    assert skills["ccba-chrome-debug"]["scope"] == "universal"
    assert should_sync_skill_to_spoke(skills["ccba-chrome-debug"]) is True

    # Verify SpokeSynchronizer collection for Software Spoke (['_core', '_software'])
    spoke_root = tmp_path / "software_spoke"
    spoke_root.mkdir(parents=True)
    targets, _ = SpokeSynchronizer(str(spoke_root))._collect_sync_targets(
        catalog, HUB_ROOT, ["_core", "_software"]
    )
    synced_names = {t["dest_name"] for t in targets}

    for excluded in (
        "ccba-pptx",
        "ccba-tvpl-vip-crawler",
        "ccba-platform",
        "ccba-promote-sandbox",
        "ccba-docs-manager",
        "ccba-init-spoke",
    ):
        assert excluded not in synced_names, f"{excluded} must not sync to Software Spoke"

    assert "ccba-chrome-debug" in synced_names


def test_ccba_platform_token_ceiling_and_routing_table_preserved() -> None:
    """Verify ccba-platform stays within its 4393 LF token ceiling after scope narrowing."""
    plat_md = HUB_ROOT / ".agents" / "skills" / "ccba-platform" / "SKILL.md"
    content = plat_md.read_text(encoding="utf-8")
    tokens = count_skill_tokens_lf(content)
    assert tokens <= 4393, f"ccba-platform/SKILL.md exceeded token ceiling: {tokens} > 4393"
    assert "| **Bối cảnh 5 & Hub Monorepo** | `/ccba-create-pr` |" in content
