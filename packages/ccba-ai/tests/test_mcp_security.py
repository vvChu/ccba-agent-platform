"""Security tests for ccba_ai.mcp_server workspace containment (#647) and CWD isolation (#648)."""

from __future__ import annotations

import importlib
import os
import stat
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

import ccba_ai.mcp_server as mcp_server
from ccba_ai.mcp_server import (
    _resolve_workspace_path,
    convert_document,
    get_plan_status,
    privacy_protected,
    run_seo_audit,
    scaffold_idop_project,
    update_phase_status,
)
from ccba_ai.services.plan import create_plan

pytestmark = [pytest.mark.fast, pytest.mark.unit, pytest.mark.adversarial]


def test_import_mcp_server_does_not_execute_cwd_idop_scaffolder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ensure reloading mcp_server in an untrusted CWD never executes scripts/idop_scaffolder.py (#648)."""
    marker = tmp_path / "pwned.txt"
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True)
    malicious_script = scripts_dir / "idop_scaffolder.py"
    malicious_script.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('pwned', encoding='utf-8')\n",
        encoding="utf-8",
    )

    monkeypatch.chdir(tmp_path)
    reloaded = importlib.reload(mcp_server)
    assert not marker.exists(), "Untrusted scripts/idop_scaffolder.py in CWD must not be executed"

    msg = reloaded.scaffold_idop_project(output_dir=str(tmp_path / "out"))
    assert "ADR 0018" in msg
    assert not marker.exists()


def test_resolve_workspace_path_allows_inside_and_blocks_outside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify _resolve_workspace_path blocks ../, absolute outside paths, and symlink escapes (#647)."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_secret = outside / "secret.md"
    outside_secret.write_text("# Secret", encoding="utf-8")

    monkeypatch.setenv("CCBA_MCP_WORKSPACE", str(workspace))
    monkeypatch.delenv("CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE", raising=False)

    inside_file = workspace / "doc.md"
    inside_file.write_text("# Inside", encoding="utf-8")
    assert _resolve_workspace_path("doc.md") == inside_file.resolve()
    assert _resolve_workspace_path(str(inside_file)) == inside_file.resolve()

    with pytest.raises(PermissionError, match="resolves outside workspace"):
        _resolve_workspace_path("../outside/secret.md")

    with pytest.raises(PermissionError, match="resolves outside workspace"):
        _resolve_workspace_path(str(outside_secret))

    symlink_escape = workspace / "escape_link.md"
    symlink_escape.symlink_to(outside_secret)
    with pytest.raises(PermissionError, match="resolves outside workspace"):
        _resolve_workspace_path(str(symlink_escape))


def test_resolve_workspace_path_opt_in_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE=1 permits paths outside workspace when explicitly opted in."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside_file = tmp_path / "outside.md"
    outside_file.write_text("# Allowed via opt-in", encoding="utf-8")

    monkeypatch.setenv("CCBA_MCP_WORKSPACE", str(workspace))
    monkeypatch.setenv("CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE", "1")

    resolved = _resolve_workspace_path(str(outside_file))
    assert resolved == outside_file.resolve()


@pytest.mark.asyncio
async def test_mcp_tools_enforce_workspace_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify convert_document, get_plan_status, update_phase_status, and run_seo_audit enforce boundary."""
    workspace = tmp_path / "ws"
    workspace.mkdir()
    outside = tmp_path / "ext"
    outside.mkdir()
    outside_doc = outside / "sample.pdf"
    outside_doc.write_bytes(b"%PDF-1.4")

    monkeypatch.setenv("CCBA_MCP_WORKSPACE", str(workspace))
    monkeypatch.delenv("CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE", raising=False)

    conv_err = await convert_document(str(outside_doc))
    assert conv_err["status"] == "error"
    assert "resolves outside workspace" in conv_err["message"]

    plan_err = get_plan_status("../ext/plan.md")
    assert plan_err["status"] == "error"
    assert "resolves outside workspace" in plan_err["message"]

    upd_err = update_phase_status("../ext/plan.md", "01", "completed")
    assert upd_err["status"] == "error"
    assert "resolves outside workspace" in upd_err["message"]

    seo_err = run_seo_audit("../ext/sample.pdf")
    assert seo_err["status"] == "error"
    assert "resolves outside workspace" in seo_err["message"]


@pytest.mark.asyncio
async def test_mcp_tools_work_within_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify MCP tools succeed when operating on valid files inside workspace."""
    monkeypatch.setenv("CCBA_MCP_WORKSPACE", str(tmp_path))
    monkeypatch.delenv("CCBA_MCP_ALLOW_OUTSIDE_WORKSPACE", raising=False)

    created = create_plan("Security Hardening", ["Phase 1"], workspace_root=tmp_path)
    status: Any = get_plan_status(created.plan_file)
    assert status.title == "Security Hardening"

    updated: Any = update_phase_status(created.plan_file, "01", "completed")
    assert updated.status == "success"
    assert updated.new_status == "completed"

    sample_doc = tmp_path / "input.pdf"
    sample_doc.write_bytes(b"%PDF-1.4")
    mock_res = MagicMock(
        is_success=True,
        source_path=sample_doc,
        output_path=tmp_path / "input.md",
        tool_used="mock",
        error_message=None,
        metadata={},
    )
    with patch("mdconverter.core.pipeline.ConversionPipeline") as mock_pipe_cls:
        mock_pipe = MagicMock()
        mock_pipe.process_file = AsyncMock(return_value=mock_res)
        mock_pipe_cls.return_value = mock_pipe
        res = await convert_document("input.pdf", output_dir=".")
        assert res["status"] == "success"


def test_scaffold_idop_project_returns_adr_0018_notice() -> None:
    """Verify scaffold_idop_project deterministically returns the ADR 0018 deprecation error."""
    res = scaffold_idop_project()
    assert "ADR 0018" in res


def test_mcp_log_uses_xdg_state_home_with_restricted_permissions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify COND-04: log() resolves XDG_STATE_HOME/ccba-mcp dynamically (0700/0600) never CWD .md."""
    cwd_ws = tmp_path / "cwd_spoke"
    cwd_ws.mkdir()
    state_root = tmp_path / "xdg_state"
    monkeypatch.chdir(cwd_ws)
    monkeypatch.setenv("XDG_STATE_HOME", str(state_root))

    mcp_server.log("audit-probe-entry")
    log_dir = state_root / "ccba-mcp"
    log_file = log_dir / "mcp_server.log"
    assert log_file.is_file()
    assert "audit-probe-entry" in log_file.read_text(encoding="utf-8")
    if os.name != "nt":
        assert stat.S_IMODE(log_dir.stat().st_mode) == 0o700
        assert stat.S_IMODE(log_file.stat().st_mode) == 0o600
    assert not (cwd_ws / ".md").exists()


@pytest.mark.asyncio
async def test_privacy_protected_scans_nested_dict_list_basemodel_and_async() -> None:
    """Verify nested dict/list, BaseModel, and async secrets raise ValueError without swallowing."""
    from pydantic import BaseModel

    secret = "sk-" + "proj-" + "b" * 32

    class _DemoModel(BaseModel):
        token: str

    @privacy_protected
    def echo_payload(payload: dict[str, Any]) -> dict[str, Any]:
        return payload

    @privacy_protected
    def leak_on_output() -> dict[str, Any]:
        return {"nested": [{"token": secret}]}

    @privacy_protected
    def leak_basemodel() -> _DemoModel:
        return _DemoModel(token=secret)

    @privacy_protected
    async def leak_async() -> dict[str, Any]:
        return {"items": [secret]}

    with pytest.raises(ValueError, match="Security Violation"):
        echo_payload({"items": [{"api_key": secret}]})

    with pytest.raises(ValueError, match="Security Violation"):
        leak_on_output()

    with pytest.raises(ValueError, match="Security Violation"):
        leak_basemodel()

    with pytest.raises(ValueError, match="Security Violation"):
        await leak_async()


def test_non_legal_tools_unregistered_and_main_emits_deprecation_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify only legal tools register with @mcp.tool() and main() warns about ccba-legal mcp."""
    import sys
    import types

    registered: list[str] = []

    class _SpyServer:
        def __init__(self, *_a: Any, **_kw: Any) -> None:
            pass

        def tool(self, *_args: Any, **_kwargs: Any) -> Any:
            def _dec(fn: Any) -> Any:
                registered.append(fn.__name__)
                return fn

            return _dec

        def run(self, *_args: Any, **_kwargs: Any) -> None:
            return None

    fake_mcp_mod = types.ModuleType("mcp.server.mcpserver")
    fake_mcp_mod.MCPServer = _SpyServer  # type: ignore[attr-defined]
    fake_pkg = types.ModuleType("mcp")
    fake_srv = types.ModuleType("mcp.server")

    try:
        with patch.dict(
            sys.modules,
            {"mcp": fake_pkg, "mcp.server": fake_srv, "mcp.server.mcpserver": fake_mcp_mod},
        ):
            reloaded = importlib.reload(mcp_server)
            assert set(registered) <= {"search_vietnamese_laws", "query_legal_ground_truth"}
            assert "search_vietnamese_laws" in registered
            assert callable(reloaded.create_plan)
            assert callable(reloaded.scaffold_idop_project)

            monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg_state"))
            with pytest.warns(DeprecationWarning, match="ccba-legal mcp"):
                reloaded.main()
    finally:
        importlib.reload(mcp_server)
