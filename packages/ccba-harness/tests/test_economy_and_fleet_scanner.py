"""Unit tests for economy skill scanning exclusions and fleet registry fallback loader."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest

from ccba_harness import _fleet_scanner
from ccba_harness.economy import scan_all_skills_economy


def _write_skill(path: Path, name: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: test\n---\n# {name}\n", encoding="utf-8")


def test_scan_all_skills_economy_anchors_repo_root(tmp_path: Path) -> None:
    """Repo root with .agents/skills anchors directly there and ignores noise directories."""
    _write_skill(tmp_path / ".agents" / "skills" / "ccba-core" / "SKILL.md", "ccba-core")
    _write_skill(tmp_path / ".md" / "scratch" / "noise" / "SKILL.md", "noise-md")
    _write_skill(tmp_path / "packages" / "pkg" / "SKILL.md", "noise-pkg")
    _write_skill(tmp_path / ".venv" / "lib" / "SKILL.md", "noise-venv")
    _write_skill(tmp_path / "input_documents" / "ref" / "SKILL.md", "noise-input")

    metrics = scan_all_skills_economy(tmp_path)
    assert [m.skill_name for m in metrics] == ["ccba-core"]


def test_scan_all_skills_economy_direct_skills_dir(tmp_path: Path) -> None:
    """Direct skills directory containing */SKILL.md uses direct glob cleanly."""
    _write_skill(tmp_path / "alpha" / "SKILL.md", "alpha")
    _write_skill(tmp_path / "beta" / "SKILL.md", "beta")

    metrics = scan_all_skills_economy(tmp_path)
    assert [m.skill_name for m in metrics] == ["alpha", "beta"]


def test_scan_all_skills_economy_rglob_excludes_relative_parts_only(tmp_path: Path) -> None:
    """Fallback rglob filters relative_to(root).parts so parent dir names like packages/ do not hide skills."""
    host_root = tmp_path / "packages" / "workspace"
    _write_skill(host_root / "nested" / "custom-skill" / "SKILL.md", "custom-skill")
    _write_skill(host_root / ".md" / "scratch" / "SKILL.md", "skip-md")
    _write_skill(host_root / "packages" / "sub" / "SKILL.md", "skip-pkg")
    _write_skill(host_root / ".venv" / "sub" / "SKILL.md", "skip-venv")
    _write_skill(host_root / ".skill_versions" / "v1" / "SKILL.md", "skip-snap")

    metrics = scan_all_skills_economy(host_root)
    assert [m.skill_name for m in metrics] == ["custom-skill"]


def test_load_registered_spokes_missing_fallback_logs_debug(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Missing fallback script logs at DEBUG level (not WARNING) and returns empty list."""
    monkeypatch.setitem(sys.modules, "scripts.spoke.decrypt_spoke_registry", None)
    monkeypatch.setattr(_fleet_scanner, "_resolve_hub_registry_script", lambda root: None)

    with caplog.at_level(logging.DEBUG, logger=_fleet_scanner.__name__):
        res = _fleet_scanner._load_registered_spokes(tmp_path, None)

    assert res == []
    assert any(r.levelno == logging.DEBUG for r in caplog.records)
    assert not any(r.levelno >= logging.WARNING for r in caplog.records)


def test_load_registered_spokes_failing_fallback_logs_warning_without_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Failing fallback logs WARNING with exception class only and leaks no Spoke path."""
    spoke_dir = tmp_path / "spoke_private_repo"
    spoke_dir.mkdir()
    bad_script = spoke_dir / "decrypt_spoke_registry.py"
    bad_script.write_text(
        "raise RuntimeError('boom at /tmp/private_spoke_path')\n", encoding="utf-8"
    )

    monkeypatch.setitem(sys.modules, "scripts.spoke.decrypt_spoke_registry", None)
    monkeypatch.setattr(_fleet_scanner, "_resolve_hub_registry_script", lambda root: bad_script)

    with caplog.at_level(logging.WARNING, logger=_fleet_scanner.__name__):
        res = _fleet_scanner._load_registered_spokes(tmp_path, None)

    assert res == []
    warnings = [r.message for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "RuntimeError" in warnings[0]
    assert "spoke_private_repo" not in warnings[0]
    assert str(tmp_path) not in warnings[0]


def test_load_registered_spokes_fallback_cleans_sync_modules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid fallback script importing sync.base leaves zero stray sync modules in sys.modules."""
    spoke_dir = tmp_path / "scripts" / "spoke"
    sync_dir = spoke_dir / "sync"
    sync_dir.mkdir(parents=True)
    (sync_dir / "__init__.py").write_text("MARKER = 1\n", encoding="utf-8")
    (sync_dir / "base.py").write_text("VAL = 'ok'\n", encoding="utf-8")
    reg_script = spoke_dir / "decrypt_spoke_registry.py"
    reg_script.write_text(
        "from sync.base import VAL\n"
        "def get_registered_spokes(root):\n"
        "    return [{'name': 's1', 'marker': VAL}]\n",
        encoding="utf-8",
    )

    for key in [k for k in sys.modules if k == "sync" or k.startswith("sync.")]:
        monkeypatch.delitem(sys.modules, key, raising=False)
    monkeypatch.setitem(sys.modules, "scripts.spoke.decrypt_spoke_registry", None)
    monkeypatch.setattr(_fleet_scanner, "_resolve_hub_registry_script", lambda root: reg_script)

    res = _fleet_scanner._load_registered_spokes(tmp_path, None)
    assert res == [{"name": "s1", "marker": "ok"}]
    assert "sync" not in sys.modules
    assert "sync.base" not in sys.modules
