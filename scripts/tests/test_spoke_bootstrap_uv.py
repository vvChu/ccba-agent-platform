"""Unit tests for `SpokeBootstrapper.get_install_cmd` uv/pip fallback behavior."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from scripts.spoke import spoke_bootstrap
from scripts.spoke.spoke_bootstrap import SpokeBootstrapper


def _make_bootstrapper(tmp_path: Path) -> SpokeBootstrapper:
    spoke = tmp_path / "spoke"
    hub = tmp_path / "hub"
    spoke.mkdir(parents=True, exist_ok=True)
    hub.mkdir(parents=True, exist_ok=True)
    return SpokeBootstrapper(spoke_path=str(spoke), hub_path=str(hub))


def test_get_install_cmd_prefers_windows_pip(tmp_path: Path) -> None:
    """Uses `Scripts/pip.exe` when present in Windows venv layout."""
    venv = tmp_path / ".venv"
    win_pip = venv / "Scripts" / "pip.exe"
    win_pip.parent.mkdir(parents=True, exist_ok=True)
    win_pip.write_text("", encoding="utf-8")
    pkg = tmp_path / "hub" / "packages" / "ccba-harness"

    cmd = _make_bootstrapper(tmp_path).get_install_cmd(venv, pkg)
    assert cmd == [str(win_pip), "install", "-e", str(pkg)]


def test_get_install_cmd_prefers_posix_pip(tmp_path: Path) -> None:
    """Uses `bin/pip` when present in POSIX venv layout."""
    venv = tmp_path / ".venv"
    posix_pip = venv / "bin" / "pip"
    posix_pip.parent.mkdir(parents=True, exist_ok=True)
    posix_pip.write_text("", encoding="utf-8")
    pkg = tmp_path / "hub" / "packages" / "ccba-harness"

    cmd = _make_bootstrapper(tmp_path).get_install_cmd(venv, pkg)
    assert cmd == [str(posix_pip), "install", "-e", str(pkg)]


def test_get_install_cmd_falls_back_to_uv_pip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uses `uv pip install --python <py> -e <pkg>` for uv venvs without `pip`."""
    venv = tmp_path / ".venv"
    posix_py = venv / "bin" / "python"
    posix_py.parent.mkdir(parents=True, exist_ok=True)
    posix_py.write_text("", encoding="utf-8")
    pkg = tmp_path / "hub" / "packages" / "ccba-harness"

    def fake_which(name: str) -> str | None:
        return "/fake/uv" if name == "uv" else None

    monkeypatch.setattr(spoke_bootstrap.shutil, "which", fake_which)
    cmd = _make_bootstrapper(tmp_path).get_install_cmd(venv, pkg)
    assert cmd == ["/fake/uv", "pip", "install", "--python", str(posix_py), "-e", str(pkg)]


def test_get_install_cmd_falls_back_to_python_m_pip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Falls back to `<python> -m pip install -e <pkg>` when neither `pip` nor `uv` exists."""
    venv = tmp_path / ".venv"
    posix_py = venv / "bin" / "python"
    posix_py.parent.mkdir(parents=True, exist_ok=True)
    posix_py.write_text("", encoding="utf-8")
    pkg = tmp_path / "hub" / "packages" / "ccba-harness"

    def fake_which(_name: str) -> Any:
        return None

    monkeypatch.setattr(spoke_bootstrap.shutil, "which", fake_which)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    cmd = _make_bootstrapper(tmp_path).get_install_cmd(venv, pkg)
    assert cmd == [str(posix_py), "-m", "pip", "install", "-e", str(pkg)]
