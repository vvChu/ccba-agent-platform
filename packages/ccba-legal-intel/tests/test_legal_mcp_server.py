"""Fast unit and contract tests for `ccba_legal.mcp_server` (`ccba-legal mcp`)."""

from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests

from ccba_legal.cli import main as cli_main
from ccba_legal.mcp_server import (
    _ENGINE_CACHE,
    _KNOWLEDGE_ENGINE_CACHE,
    run_legal_mcp_cli,
    serve_legal_mcp,
)

pytestmark = [pytest.mark.fast, pytest.mark.unit]


def _run_rpc(messages: list[str | dict[str, Any]]) -> list[dict[str, Any]]:
    raw = [m if isinstance(m, str) else json.dumps(m, ensure_ascii=False) for m in messages]
    in_s = io.StringIO("\n".join(raw) + "\n")
    out_s = io.StringIO()
    assert serve_legal_mcp(stdin=in_s, stdout=out_s) == 0
    return [json.loads(line) for line in out_s.getvalue().splitlines() if line.strip()]


@pytest.fixture(autouse=True)
def _clear_engine_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _ENGINE_CACHE.clear()
    _KNOWLEDGE_ENGINE_CACHE.clear()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg_cfg"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("RAG_SERVICE_TOKEN", raising=False)
    monkeypatch.delenv("RAG_SERVICE_URL", raising=False)


def test_legal_mcp_handshake_tools_list_and_cli_help() -> None:
    """Verify initialize, ping, 4 strict tool schemas, error handling, and CLI --help."""
    responses = _run_rpc(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2024-11-05"},
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            "{bad-json",
            {"jsonrpc": "2.0", "id": 4, "method": "unknown/op"},
        ]
    )
    assert responses[0]["result"]["serverInfo"]["name"] == "ccba-legal-rag"
    assert responses[0]["result"]["protocolVersion"] == "2024-11-05"
    assert responses[1] == {"jsonrpc": "2.0", "id": 2, "result": {}}
    tools = {t["name"]: t for t in responses[2]["result"]["tools"]}
    assert set(tools) == {
        "search_legal_corpus",
        "validate_legal_citation",
        "inspect_vector_stats",
        "inspect_document_preview",
        "get_legal_clause",
        "get_legal_table",
        "get_legal_template",
        "get_legal_annex",
        "get_legal_figure",
        "list_bundle_assets",
    }
    for spec in tools.values():
        assert spec["inputSchema"]["additionalProperties"] is False
    assert responses[3]["error"]["code"] == -32700
    assert responses[4]["error"]["code"] == -32601

    assert run_legal_mcp_cli(["--help"]) == 0
    with patch.object(sys, "argv", ["ccba-legal", "mcp", "--help"]):
        with pytest.raises(SystemExit) as exc:
            cli_main()
        assert exc.value.code == 0


def test_legal_mcp_diverts_fd1_noise_to_stderr() -> None:
    """Verify stray writes to OS fd 1 inside tool execution are diverted to stderr."""
    src_dir = str(Path(__file__).resolve().parents[1] / "src")
    maskara_dir = str(Path(__file__).resolve().parents[3] / "packages" / "ccba-maskara" / "src")
    harness_dir = str(Path(__file__).resolve().parents[3] / "packages" / "ccba-harness" / "src")
    ai_dir = str(Path(__file__).resolve().parents[3] / "packages" / "ccba-ai" / "src")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([src_dir, maskara_dir, harness_dir, ai_dir])}
    code = (
        "import os\n"
        "from unittest.mock import patch\n"
        "from ccba_legal import mcp_server\n"
        "def noisy(*_a, **_kw):\n"
        "    os.write(1, b'STRAY_LEGAL_FD1\\n')\n"
        "    return {'chunks': 42}, False\n"
        "with patch.dict(mcp_server._TOOL_SPECS, {'inspect_vector_stats': ('s', {'type': 'object', 'properties': {}, 'additionalProperties': False}, noisy)}):\n"
        "    raise SystemExit(mcp_server.run_legal_mcp_cli([]))\n"
    )
    req = (
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {"name": "inspect_vector_stats", "arguments": {}},
            }
        )
        + "\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        input=req,
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0
    out_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(out_lines) == 1
    assert json.loads(out_lines[0])["id"] == 7
    assert "STRAY_LEGAL_FD1" not in proc.stdout
    assert "STRAY_LEGAL_FD1" in proc.stderr


def test_legal_mcp_tier1_http_auth_timeout_and_ssrf_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Tier-1 RAG call passes 1.5s connect timeout, Bearer token, RULE-3.1, and blocks file:// URLs."""
    monkeypatch.setenv("RAG_SERVICE_URL", "https://spark.example.ts.net:8005")
    monkeypatch.setenv("RAG_SERVICE_TOKEN", "tok-test-token")
    fake_resp = MagicMock(status_code=200)
    fake_resp.json.return_value = {"results": [{"text": "Luật mới"}]}
    with patch("ccba_legal.mcp_server.requests.request", return_value=fake_resp) as req_mock:
        resps = _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "search_legal_corpus",
                        "arguments": {"query": "Nghị định 15/2021/NĐ-CP thẩm định"},
                    },
                }
            ]
        )
    assert req_mock.call_args.kwargs["timeout"] == (1.5, 30.0)
    assert req_mock.call_args.kwargs["allow_redirects"] is False
    assert req_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer tok-test-token"}
    payload = json.loads(resps[0]["result"]["content"][0]["text"])
    assert resps[0]["result"]["isError"] is False
    assert payload["source_tier"] == "SPARK_RAG_8005"
    assert any("217/2026/NĐ-CP" in w for w in payload["warnings"])

    monkeypatch.setenv("RAG_SERVICE_URL", "file:///etc/passwd")
    monkeypatch.setenv("CCBA_LEGAL_CORPUS_PATH", str(Path("/nonexistent_empty_dir_xyz")))
    with patch("ccba_legal.mcp_server.LegalRegistryManager") as mgr_cls:
        mgr_cls.return_value.registry_path = Path("/nonexistent_reg.yaml")
        err_resps = _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "inspect_vector_stats", "arguments": {}},
                }
            ]
        )
    assert err_resps[0]["result"]["isError"] is True
    assert json.loads(err_resps[0]["result"]["content"][0]["text"])["reason"] == "health_timeout"


def test_legal_mcp_tier2_fallback_preserves_qcvn_clause_and_filters_bm25_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Tier-2 fallback preserves QCVN 10.1.2.1 verbatim and rejects 0-score noise."""
    bundle = tmp_path / "qcvn_06"
    bundle.mkdir()
    (bundle / "metadata.yaml").write_text(
        "doc_id: qcvn-06-2022\nstatus: ACTIVE\nterritory: VN\n", encoding="utf-8"
    )
    (bundle / "qcvn.md").write_text(
        "Mục 10.1.2.1 Khoảng cách thoát nạn cho nhà dân dụng là 25m.\n", encoding="utf-8"
    )
    (bundle / "clauses.json").write_text(
        json.dumps(
            [{"clause_id": "muc-10.1.2.1", "title": "Mục 10.1.2.1", "line_start": 1, "line_end": 1}]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("CCBA_LEGAL_CORPUS_PATH", str(bundle))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    with patch(
        "ccba_legal.mcp_server.requests.request", side_effect=requests.ConnectTimeout("timeout")
    ):
        resps = _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "search_legal_corpus",
                        "arguments": {"query": "Mục 10.1.2.1 thoát nạn"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "search_legal_corpus",
                        "arguments": {"query": "unrelatedxyzterm"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "validate_legal_citation",
                        "arguments": {"so_hieu": "50/2014/QH13"},
                    },
                },
            ]
        )
    hit_payload = json.loads(resps[0]["result"]["content"][0]["text"])
    assert hit_payload["source_tier"] == "[FALLBACK_LOCAL_CORPUS]"
    assert len(hit_payload["results"]) == 1
    assert "10.1.2.1" in hit_payload["results"][0]["text"]
    assert "[MASKARA_REDACTED" not in hit_payload["results"][0]["text"]

    miss_payload = json.loads(resps[1]["result"]["content"][0]["text"])
    assert miss_payload["results"] == []

    cit_payload = json.loads(resps[2]["result"]["content"][0]["text"])
    assert cit_payload["source_tier"] == "[FALLBACK_LOCAL_CORPUS]"
    assert any("135/2025/QH15" in w for w in cit_payload["rule_3_1_warnings"])

    log_dir = tmp_path / "state" / "ccba-mcp"
    log_file = log_dir / "legal_mcp.log"
    assert log_file.is_file()
    assert stat.S_IMODE(log_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(log_file.stat().st_mode) == 0o600


def test_legal_mcp_empty_local_corpus_quarantines_and_maskara_blocks_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Quarantine on empty corpus and fail-closed secret blocking on inputs/outputs."""
    empty_corpus = tmp_path / "empty_corpus"
    empty_corpus.mkdir()
    monkeypatch.setenv("CCBA_LEGAL_CORPUS_PATH", str(empty_corpus))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))

    with patch(
        "ccba_legal.mcp_server.requests.request", side_effect=requests.ConnectionError("down")
    ):
        resps = _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "search_legal_corpus",
                        "arguments": {"query": "Luật Xây dựng"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "inspect_document_preview",
                        "arguments": {"doc_id": "06/2021/TT-BXD"},
                    },
                },
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "search_legal_corpus",
                        "arguments": {"query": "sk-" + "proj-" + "a" * 32},
                    },
                },
            ]
        )
    assert resps[0]["result"]["isError"] is True
    assert json.loads(resps[0]["result"]["content"][0]["text"])["reason"] == "health_timeout"
    assert resps[1]["result"]["isError"] is True
    assert json.loads(resps[1]["result"]["content"][0]["text"])["seam_id"] == "legal_rag.v1"
    assert resps[2]["result"]["isError"] is True
    assert "[SECURITY_BLOCKED]" in resps[2]["result"]["content"][0]["text"]


def test_legal_mcp_rejects_malformed_types_dot_segments_and_keeps_loop_alive() -> None:
    """Verify COND-PR2-02/03: bad runtime arg types and dot-segments return isError without crashing."""
    resps = _run_rpc(
        [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "search_legal_corpus",
                    "arguments": {"query": "q", "limit": None},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "search_legal_corpus",
                    "arguments": {"query": "q", "use_reranker": "false"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "inspect_document_preview",
                    "arguments": {"doc_id": "d", "page": "bad"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "validate_legal_citation", "arguments": {"so_hieu": ".."}},
            },
            {"jsonrpc": "2.0", "id": 5, "method": "ping"},
        ]
    )
    assert all(resps[i]["result"]["isError"] is True for i in range(4))
    assert "[INVALID_ARGS]" in resps[0]["result"]["content"][0]["text"]
    assert "[INVALID_ARGS]" in resps[1]["result"]["content"][0]["text"]
    assert "[INVALID_ARGS]" in resps[2]["result"]["content"][0]["text"]
    assert resps[4] == {"jsonrpc": "2.0", "id": 5, "result": {}}


def test_legal_mcp_env_precedence_quoting_and_xdg_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify os.environ > cwd/.env > XDG/ccba-mcp/rag.env, inline comments, and relative XDG fallback."""
    xdg_cfg = tmp_path / "xdg_cfg"
    rag_dir = xdg_cfg / "ccba-mcp"
    rag_dir.mkdir(parents=True)
    (rag_dir / "rag.env").write_text(
        "\n".join(
            [
                "# comment line",
                'export RAG_SERVICE_URL="https://xdg-host.ts.net:8005" # trailing comment',
                "RAG_SERVICE_TOKEN=xdg-val # inline note",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    fake_resp = MagicMock(status_code=200)
    fake_resp.json.return_value = {"chunks": 100}
    with patch("ccba_legal.mcp_server.requests.request", return_value=fake_resp) as req_mock:
        resps = _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "inspect_vector_stats", "arguments": {}},
                }
            ]
        )
    assert resps[0]["result"]["isError"] is False
    assert req_mock.call_args.args[1] == "https://xdg-host.ts.net:8005/stats"
    assert req_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer xdg-val"}

    # cwd/.env overrides XDG rag.env and preserves `#` inside matching quotes
    (tmp_path / ".env").write_text(
        "\n".join(
            [
                "RAG_SERVICE_URL='https://cwd-host.ts.net:8005/'",
                'RAG_SERVICE_TOKEN="tok#cwd"',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with patch("ccba_legal.mcp_server.requests.request", return_value=fake_resp) as req_mock:
        _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "inspect_vector_stats", "arguments": {}},
                }
            ]
        )
    assert req_mock.call_args.args[1] == "https://cwd-host.ts.net:8005/stats"
    assert req_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer tok#cwd"}

    # os.environ overrides both cwd/.env and XDG rag.env
    monkeypatch.setenv("RAG_SERVICE_TOKEN", "os-val")
    monkeypatch.setenv("RAG_SERVICE_URL", "https://os-host.ts.net:8005")
    with patch("ccba_legal.mcp_server.requests.request", return_value=fake_resp) as req_mock:
        _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "inspect_vector_stats", "arguments": {}},
                }
            ]
        )
    assert req_mock.call_args.args[1] == "https://os-host.ts.net:8005/stats"
    assert req_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer os-val"}

    # Relative XDG_CONFIG_HOME is ignored in favor of ~/.config fallback (does not read tmp_path relative dir)
    rel_xdg = tmp_path / "rel_xdg" / "ccba-mcp"
    rel_xdg.mkdir(parents=True)
    (rel_xdg / "rag.env").write_text("RAG_SERVICE_TOKEN=no-ld" + "\n", encoding="utf-8")
    (tmp_path / ".env").unlink()
    monkeypatch.delenv("RAG_SERVICE_TOKEN", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", "rel_xdg")
    fake_home = tmp_path / "fake_home"
    (fake_home / ".config" / "ccba-mcp").mkdir(parents=True)
    (fake_home / ".config" / "ccba-mcp" / "rag.env").write_text(
        "RAG_SERVICE_TOKEN=hm-val" + "\n", encoding="utf-8"
    )
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    with patch("ccba_legal.mcp_server.requests.request", return_value=fake_resp) as req_mock:
        _run_rpc(
            [
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {"name": "inspect_vector_stats", "arguments": {}},
                }
            ]
        )
    assert req_mock.call_args.kwargs["headers"] == {"Authorization": "Bearer hm-val"}


def test_legal_mcp_atomic_tools_symlink_rejection_and_no_bundle_path_leak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify deterministic atomic OKF v2.5 MCP tools reject symlinks and omit absolute bundle_path."""
    corpus = tmp_path / "legal_docs"
    bundle = corpus / "01_vbpl" / "nghi_dinh_217_2026_nd_cp"
    (bundle / "tables" / "csv").mkdir(parents=True)
    (bundle / "templates" / "phu_luc_i").mkdir(parents=True)

    (bundle / "metadata.yaml").write_text(
        "id: nghi_dinh_217_2026_nd_cp\ndocument_number: 217/2026/NĐ-CP\n"
        "title: Nghị định 217\nokf_spec: v2.5 Universal\npdf_origin: born_digital_signed_pdf\n",
        encoding="utf-8",
    )
    (bundle / "index.md").write_text("# Bản Đồ Định Vị\n", encoding="utf-8")
    (bundle / "nghi_dinh_217_2026_nd_cp.md").write_text(
        '<a id="dieu-1"></a>\n### Điều 1. Phạm vi điều chỉnh\nNội dung Điều 1.\n',
        encoding="utf-8",
    )
    (bundle / "clauses.json").write_text(
        json.dumps(
            [
                {
                    "clause_id": "dieu-1",
                    "anchor": "dieu-1",
                    "title": "Điều 1. Phạm vi điều chỉnh",
                    "breadcrumb": "217/2026/NĐ-CP > Điều 1. Phạm vi điều chỉnh",
                    "pdf_page_start": 2,
                    "pdf_page_end": 2,
                    "adjacency": {
                        "tables": ["bang_01"],
                        "templates": ["mau_01_don_de_nghi"],
                        "internal_refs": [],
                        "external_refs": [],
                    },
                }
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (bundle / "tables" / "csv" / "bang_01.csv").write_text("Cột A,Cột B\n1,2\n", encoding="utf-8")
    (bundle / "tables" / "tables_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "okf_spec": "v2.5 Universal",
                "doc_id": "nghi_dinh_217_2026_nd_cp",
                "total_tables": 1,
                "tables": [
                    {
                        "table_id": "bang_01",
                        "title": "Bảng 01",
                        "rows_count": 2,
                        "columns_count": 2,
                        "csv_path": "tables/csv/bang_01.csv",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    tpl_file = bundle / "templates" / "phu_luc_i" / "mau_01_don_de_nghi.md"
    tpl_file.write_text("# Mẫu số 01: Đơn đề nghị\nKính gửi...\n", encoding="utf-8")
    (bundle / "templates" / "templates_catalog.json").write_text(
        json.dumps(
            {
                "schema_version": "2.5",
                "okf_spec": "v2.5 Universal",
                "doc_id": "nghi_dinh_217_2026_nd_cp",
                "total_templates": 1,
                "templates": [
                    {
                        "template_id": "mau_01_don_de_nghi",
                        "code": "Mẫu số 01",
                        "title": "Đơn đề nghị",
                        "appendix_id": "phu_luc_i",
                        "rel_path": "templates/phu_luc_i/mau_01_don_de_nghi.md",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    outside_target = tmp_path / "outside.md"
    outside_target.write_text("OUTSIDE_PAYLOAD", encoding="utf-8")
    (bundle / "templates" / "phu_luc_i" / "mau_99_symlink.md").symlink_to(outside_target)

    monkeypatch.setenv("CCBA_LEGAL_CORPUS_PATH", str(corpus))
    resps = _run_rpc(
        [
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "get_legal_clause",
                    "arguments": {"doc_id": "nghi_dinh_217_2026_nd_cp", "clause_id": "d1"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "get_legal_table",
                    "arguments": {"doc_id": "nghi_dinh_217_2026_nd_cp", "table_id": "bang_01"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "get_legal_template",
                    "arguments": {
                        "doc_id": "nghi_dinh_217_2026_nd_cp",
                        "template_id": "mau_01_don_de_nghi",
                    },
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {
                    "name": "list_bundle_assets",
                    "arguments": {"doc_id": "nghi_dinh_217_2026_nd_cp"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {
                    "name": "get_legal_template",
                    "arguments": {
                        "doc_id": "nghi_dinh_217_2026_nd_cp",
                        "template_id": "mau_99_symlink",
                    },
                },
            },
        ]
    )
    for idx in range(4):
        assert resps[idx]["result"]["isError"] is False
        raw_txt = resps[idx]["result"]["content"][0]["text"]
        assert "bundle_path" not in raw_txt
        assert str(tmp_path) not in raw_txt

    clause_out = json.loads(resps[0]["result"]["content"][0]["text"])
    assert "217/2026/NĐ-CP > Điều 1" in clause_out["breadcrumb"]
    assert clause_out["pdf_page_start"] == 2
    assert clause_out["adjacency"]["tables"] == ["bang_01"]

    # Symlink template escape MUST fail-closed with isError=True and zero absolute host path leak
    assert resps[4]["result"]["isError"] is True
    err_txt = resps[4]["result"]["content"][0]["text"]
    assert "OUTSIDE_PAYLOAD" not in err_txt
    assert str(tmp_path) not in err_txt

    # Symlink primary .md inside bundle MUST also fail-closed without leaking host path
    _KNOWLEDGE_ENGINE_CACHE.clear()
    (bundle / "nghi_dinh_217_2026_nd_cp.md").unlink()
    (bundle / "nghi_dinh_217_2026_nd_cp.md").symlink_to(outside_target)
    sym_md_resp = _run_rpc(
        [
            {
                "jsonrpc": "2.0",
                "id": 15,
                "method": "tools/call",
                "params": {
                    "name": "get_legal_clause",
                    "arguments": {"doc_id": "nghi_dinh_217_2026_nd_cp", "clause_id": "d1"},
                },
            }
        ]
    )
    assert sym_md_resp[0]["result"]["isError"] is True
    assert "OUTSIDE_PAYLOAD" not in sym_md_resp[0]["result"]["content"][0]["text"]
    assert str(tmp_path) not in sym_md_resp[0]["result"]["content"][0]["text"]

    # Symlinked metadata.yaml must never be read during document_number discovery, and spaced paths are scrubbed
    from ccba_legal.mcp_server import _sanitize_mcp_error

    assert "/secret dir/file.yaml" not in _sanitize_mcp_error(
        ValueError("Failed opening '/secret dir/file.yaml'")
    )
    outside_meta = tmp_path / "outside_meta.yaml"
    outside_meta.write_text("id: leaked_doc\ndocument_number: 999/2026/NĐ-CP\n", encoding="utf-8")
    evil_bundle = corpus / "01_vbpl" / "evil_meta_bundle"
    evil_bundle.mkdir(parents=True)
    (evil_bundle / "metadata.yaml").symlink_to(outside_meta)
    _KNOWLEDGE_ENGINE_CACHE.clear()
    meta_sym_resp = _run_rpc(
        [
            {
                "jsonrpc": "2.0",
                "id": 16,
                "method": "tools/call",
                "params": {
                    "name": "list_bundle_assets",
                    "arguments": {"doc_id": "leaked_doc"},
                },
            }
        ]
    )
    assert meta_sym_resp[0]["result"]["isError"] is True
    meta_err_txt = meta_sym_resp[0]["result"]["content"][0]["text"]
    assert "not found in local OKF corpus" in meta_err_txt
    assert "evil_meta_bundle" not in meta_err_txt
