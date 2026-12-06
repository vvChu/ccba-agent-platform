"""Unit tests for CookieVault encryption, Human Takeover, and Cache-First provider."""

from __future__ import annotations

import importlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from ccba_legal.crawler import ChromeCDP, ChromeCDPError, TVPLCrawler, TVPLVIPDocProvider
from ccba_legal.crawler import providers as providers_module
from ccba_legal.session import CookieVault

pytestmark = [pytest.mark.fast, pytest.mark.unit]


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Isolate XDG paths, vault env vars, and Cloudflare alert cooldown."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("CCBA_COOKIE_VAULT_KEY", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("TVPL_HEADLESS", raising=False)
    monkeypatch.delenv("HEADLESS", raising=False)
    cdp_module = importlib.import_module("ccba_legal.cdp")
    monkeypatch.setattr(cdp_module, "_LAST_CF_ALERT_TS", 0.0)


def test_cookie_vault_local_encryption_and_permissions(tmp_path: Path) -> None:
    """Verify local-key tier encrypts cookies at rest with 0600 permissions."""
    vault = CookieVault(
        vault_path=tmp_path / "vault" / "cookies.enc",
        key_path=tmp_path / "cfg" / "vault.key",
    )
    cookies = [
        {
            "name": "ASP.NET_SessionId",
            "value": "super_secret_token_123",
            "domain": ".thuvienphapluat.vn",
        }
    ]
    vault.save_cookies(cookies)

    raw_bytes = vault.vault_path.read_bytes()
    assert b"super_secret_token_123" not in raw_bytes
    assert b"ASP.NET_SessionId" not in raw_bytes
    assert raw_bytes.startswith(b"CCBA_CVL:")
    assert vault.load_cookies() == cookies

    if os.name == "posix":
        assert stat.S_IMODE(vault.vault_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(vault.key_path.stat().st_mode) == 0o600


def test_cookie_vault_env_passphrase_tier_and_wrong_key(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify CCBA_COOKIE_VAULT_KEY tier encrypts portably and fails safe on mismatch."""
    vault_file = tmp_path / "portable" / "cookies.enc"
    key_file = tmp_path / "portable" / "vault.key"
    cookies = [{"name": "cf_clearance", "value": "cf_val_xyz", "domain": ".thuvienphapluat.vn"}]

    monkeypatch.setenv("CCBA_COOKIE_VAULT_KEY", "correct-horse-battery-staple")
    CookieVault(vault_path=vault_file, key_path=key_file).save_cookies(cookies)
    assert vault_file.read_bytes().startswith(b"CCBA_CV1:")
    assert not key_file.exists()

    assert CookieVault(vault_path=vault_file, key_path=key_file).load_cookies() == cookies

    monkeypatch.setenv("CCBA_COOKIE_VAULT_KEY", "wrong-passphrase")
    assert CookieVault(vault_path=vault_file, key_path=key_file).load_cookies() == []


def test_cookie_vault_rejects_plaintext_and_checks_xdg_default(tmp_path: Path) -> None:
    """Verify legacy plaintext JSON fails safe and default path stays out of repo."""
    legacy_file = tmp_path / "cookies.json"
    legacy_file.write_text(json.dumps([{"name": "sid", "value": "abc"}]), encoding="utf-8")
    vault = CookieVault(vault_path=legacy_file, key_path=tmp_path / "vault.key")
    assert vault.load_cookies() == []

    default_vault = CookieVault()
    assert default_vault.vault_path == tmp_path / "state" / "ccba-legal" / "cookies.enc"


def test_cookie_vault_restore_cookies_to_cdp(tmp_path: Path) -> None:
    """Verify restore_cookies_to_cdp drops invalid expires/scope and sends Network.setCookies."""
    vault = CookieVault(vault_path=tmp_path / "cookies.enc", key_path=tmp_path / "vault.key")
    vault.save_cookies(
        [
            {
                "name": "ASP.NET_SessionId",
                "value": "sess_1",
                "domain": ".thuvienphapluat.vn",
                "path": "/",
                "expires": -1,
                "extraIgnored": "drop_me",
            },
            {
                "name": "VIPAuth",
                "value": "tok_999",
                "domain": ".thuvienphapluat.vn",
                "path": "/",
                "expires": 1893456000.0,
            },
            {
                "name": "ZeroExp",
                "value": "z_val",
                "domain": ".thuvienphapluat.vn",
                "expires": 0,
            },
            {"name": "OrphanCookie", "value": "orphan_val"},
            {"invalid": "missing_name_and_value"},
        ]
    )
    mock_cdp = MagicMock()
    assert vault.restore_cookies_to_cdp(mock_cdp) is True
    mock_cdp.send_command.assert_called_once_with(
        "Network.setCookies",
        {
            "cookies": [
                {
                    "name": "ASP.NET_SessionId",
                    "value": "sess_1",
                    "domain": ".thuvienphapluat.vn",
                    "path": "/",
                },
                {
                    "name": "VIPAuth",
                    "value": "tok_999",
                    "domain": ".thuvienphapluat.vn",
                    "path": "/",
                    "expires": 1893456000.0,
                },
                {
                    "name": "ZeroExp",
                    "value": "z_val",
                    "domain": ".thuvienphapluat.vn",
                },
            ]
        },
    )


def test_handle_cloudflare_headless_fails_fast_without_mouse_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify headless Cloudflare challenge alerts once, raises immediately, and never clicks."""
    monkeypatch.setenv("CI", "1")
    cdp = ChromeCDP(port=9222)
    sent_methods: list[str] = []
    alerts: list[str] = []

    monkeypatch.setattr(
        cdp,
        "evaluate_js",
        lambda expr: (
            "https://thuvienphapluat.vn/doc.aspx" if "window.location.href" in expr else True
        ),
    )
    monkeypatch.setattr(
        cdp, "send_command", lambda method, params=None: sent_methods.append(method) or {}
    )
    monkeypatch.setattr(
        "ccba_legal.cdp.TelegramAlertHandler.send_alert",
        lambda self, msg, **kwargs: alerts.append(msg) or True,
    )

    with pytest.raises(ChromeCDPError, match="headless mode"):
        cdp.handle_cloudflare()

    assert "Input.dispatchMouseEvent" not in sent_methods
    assert len(alerts) == 1


def test_handle_cloudflare_interactive_takeover_and_cooldown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify takeover brings Chrome to front, only stamps cooldown on sent=True, and resumes."""
    monkeypatch.setenv("TVPL_CLOUDFLARE_WAIT", "5")
    cdp = ChromeCDP(port=9222)
    sent_methods: list[str] = []
    send_results = [False, True, True]
    alerts: list[str] = []
    eval_calls = {"count": 0}

    def fake_eval(expr: str) -> Any:
        if "window.location.href" in expr:
            return "https://thuvienphapluat.vn/doc.aspx"
        eval_calls["count"] += 1
        return eval_calls["count"] in (1, 3, 5)

    def fake_alert(self: Any, msg: str, **kwargs: Any) -> bool:
        alerts.append(msg)
        return send_results.pop(0)

    monkeypatch.setattr(cdp, "evaluate_js", fake_eval)
    monkeypatch.setattr(
        cdp, "send_command", lambda method, params=None: sent_methods.append(method) or {}
    )
    monkeypatch.setattr(cdp, "wait_ready", lambda timeout_sec=15: None)
    monkeypatch.setattr("ccba_legal.cdp.sleep_with_jitter", lambda *args, **kwargs: 0.0)
    monkeypatch.setattr("ccba_legal.cdp.TelegramAlertHandler.send_alert", fake_alert)

    cdp.handle_cloudflare()
    cdp.handle_cloudflare()
    cdp.handle_cloudflare()

    assert "Input.dispatchMouseEvent" not in sent_methods
    assert sent_methods.count("Page.bringToFront") == 3
    assert len(alerts) == 2


def test_handle_cloudflare_indeterminate_none_and_invalid_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify None eval does not falsy-clear challenge and invalid wait env falls back safely."""
    monkeypatch.setenv("CI", "1")
    cdp = ChromeCDP(port=9222)
    monkeypatch.setattr(
        cdp,
        "evaluate_js",
        lambda expr: (
            "https://thuvienphapluat.vn/doc.aspx" if "window.location.href" in expr else None
        ),
    )
    monkeypatch.setattr(
        "ccba_legal.cdp.TelegramAlertHandler.send_alert", lambda self, msg, **kwargs: False
    )
    with pytest.raises(ChromeCDPError, match="indeterminate"):
        cdp.handle_cloudflare()

    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("TVPL_CLOUDFLARE_WAIT", "not-a-number")
    seq = iter([True, None, False])
    monkeypatch.setattr(
        cdp,
        "evaluate_js",
        lambda expr: (
            "https://thuvienphapluat.vn/doc.aspx" if "window.location.href" in expr else next(seq)
        ),
    )
    monkeypatch.setattr(cdp, "send_command", lambda method, params=None: {})
    monkeypatch.setattr(cdp, "wait_ready", lambda timeout_sec=15: None)
    monkeypatch.setattr("ccba_legal.cdp.sleep_with_jitter", lambda *args, **kwargs: 0.0)

    cdp.handle_cloudflare()
    assert next(seq, "exhausted") == "exhausted"


def test_provider_cache_first_skips_cdp_and_session_lifecycle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Verify TVPLVIPDocProvider restores/saves vault cookies and hits sidecar cache without CDP."""
    vault = CookieVault(vault_path=tmp_path / "cookies.enc", key_path=tmp_path / "vault.key")
    vault.save_cookies([{"name": "VIP", "value": "restored_val", "domain": ".thuvienphapluat.vn"}])
    out_dir = tmp_path / "extracted"
    provider = TVPLVIPDocProvider(port=9222, output_dir=out_dir, cookie_vault=vault)

    mock_cdp = MagicMock()
    mock_cdp.get_pages.return_value = [{"webSocketDebuggerUrl": "ws://localhost:9222/page/1"}]
    login_checks = {"count": 0}

    def fake_eval(expr: str) -> Any:
        if "innerText.trim()" in expr:
            login_checks["count"] += 1
            return None if login_checks["count"] == 1 else "VIP_PRO_USER"
        return None

    mock_cdp.evaluate_js.side_effect = fake_eval

    def fake_send(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        if method == "Network.getAllCookies":
            return {
                "result": {
                    "cookies": [
                        {"name": "VIP", "value": "fresh_val", "domain": ".thuvienphapluat.vn"}
                    ]
                }
            }
        return {"result": {}}

    mock_cdp.send_command.side_effect = fake_send

    def fake_trigger_download(
        cdp: Any, download_dir: Path, slug_name: str, **kwargs: Any
    ) -> dict[str, Any]:
        docx_file = download_dir / f"{slug_name}.docx"
        pdf_file = download_dir / f"{slug_name}.pdf"
        docx_file.write_bytes(b"PK\x03\x04cached-docx")
        pdf_file.write_bytes(b"%PDF-1.4 cached-pdf")
        return {
            "success": True,
            "docx_path": str(docx_file),
            "pdf_path": str(pdf_file),
            "attachments": [],
        }

    monkeypatch.setattr(providers_module, "ChromeCDP", lambda port=None: mock_cdp)
    monkeypatch.setattr(providers_module, "verify_tvpl_vip_status", lambda cdp: True)
    monkeypatch.setattr(
        providers_module,
        "resolve_tvpl_url",
        lambda cdp, q: "https://thuvienphapluat.vn/van-ban/nd-123.aspx",
    )
    monkeypatch.setattr(
        providers_module,
        "get_tvpl_metadata",
        lambda cdp, u: {"document_number": "123/2024/ND-CP", "type": "Nghị định"},
    )
    monkeypatch.setattr(
        providers_module, "get_crawled_doc_data", lambda cdp, u: ("ND 123", "Body", [])
    )
    monkeypatch.setattr(providers_module, "trigger_download", fake_trigger_download)
    monkeypatch.setattr(
        providers_module,
        "get_tvpl_credentials",
        MagicMock(side_effect=AssertionError("Must not login with password")),
    )

    res1 = provider.fetch_doc("123/2024/ND-CP")
    assert res1["slug"] == "123_2024_nd_cp"
    assert vault.get_cookie_dict()["VIP"] == "fresh_val"
    sidecar_path = out_dir / "123_2024_nd_cp" / "metadata.json"
    assert sidecar_path.exists()
    assert json.loads(sidecar_path.read_text(encoding="utf-8"))["cache_complete"] is True

    with patch.object(
        providers_module, "ChromeCDP", side_effect=AssertionError("CDP must not open on cache hit")
    ):
        res2 = provider.fetch_doc("123/2024/ND-CP")
    assert res2["title"] == "ND 123"
    assert res2["docx_path"] == res1["docx_path"]
    assert res2["pdf_path"] == res1["pdf_path"]


def test_provider_cache_rejects_partial_and_url_alias(tmp_path: Path) -> None:
    """Verify partial downloads do not freeze cache and URL lookups check exact URL match."""
    vault = CookieVault(vault_path=tmp_path / "cookies.enc", key_path=tmp_path / "vault.key")
    out_dir = tmp_path / "extracted"
    provider = TVPLVIPDocProvider(port=9222, output_dir=out_dir, cookie_vault=vault)

    partial_dir = out_dir / "123_2024_nd_cp"
    partial_dir.mkdir(parents=True, exist_ok=True)
    docx_only = partial_dir / "123_2024_nd_cp.docx"
    docx_only.write_bytes(b"PK\x03\x04only-docx")
    provider._save_doc_cache_sidecar(
        partial_dir, {"slug": "123_2024_nd_cp", "docx_path": str(docx_only), "pdf_path": None}
    )
    assert not (partial_dir / "metadata.json").exists()
    assert provider._try_load_cached_doc("123/2024/ND-CP") is None

    alias_dir = out_dir / "nd_123"
    alias_dir.mkdir(parents=True, exist_ok=True)
    alias_docx = alias_dir / "nd_123.docx"
    alias_pdf = alias_dir / "nd_123.pdf"
    alias_docx.write_bytes(b"PK\x03\x04alias")
    alias_pdf.write_bytes(b"%PDF-1.4 alias")
    provider._save_doc_cache_sidecar(
        alias_dir,
        {
            "slug": "nd_123",
            "url": "https://thuvienphapluat.vn/van-ban/other/nd-123.aspx",
            "docx_path": str(alias_docx),
            "pdf_path": str(alias_pdf),
        },
    )
    assert (
        provider._try_load_cached_doc("https://thuvienphapluat.vn/van-ban/xay-dung/nd-123.aspx")
        is None
    )
    assert (
        provider._try_load_cached_doc("https://thuvienphapluat.vn/van-ban/other/nd-123.aspx")
        is not None
    )


def test_tvpl_crawler_facade_propagates_cookie_vault(tmp_path: Path) -> None:
    """Verify TVPLCrawler passes its cookie_vault into default TVPLVIPDocProvider."""
    custom_vault = CookieVault(vault_path=tmp_path / "cookies.enc", key_path=tmp_path / "vault.key")
    crawler = TVPLCrawler(cookie_vault=custom_vault)
    assert isinstance(crawler.engine.provider, TVPLVIPDocProvider)
    assert crawler.engine.provider.cookie_vault is custom_vault


def test_cdp_standalone_import_without_circular_error() -> None:
    """Verify ccba_legal.cdp imports cleanly in isolation before ccba_legal.crawler."""
    pkg_src = Path(__file__).resolve().parents[1] / "src"
    harness_src = Path(__file__).resolve().parents[2] / "ccba-harness" / "src"
    existing_pp = os.environ.get("PYTHONPATH", "")
    pp_parts = [str(pkg_src), str(harness_src)] + ([existing_pp] if existing_pp else [])
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(pp_parts)}
    proc = subprocess.run(
        [sys.executable, "-c", "import ccba_legal.cdp as m; assert hasattr(m, 'ChromeCDP')"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_handle_login_escapes_quotes_and_backslashes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify handle_login escapes quotes and backslashes via json.dumps."""
    cdp = ChromeCDP(port=9222)
    captured_js: list[str] = []

    monkeypatch.setattr(
        "ccba_legal.cdp.get_tvpl_credentials",
        lambda: ('user"1', 'val\\with"quote'),
    )
    monkeypatch.setattr(
        cdp,
        "evaluate_js",
        lambda expr: captured_js.append(expr) or "Inputs not found",
    )

    assert cdp.handle_login() is False
    assert len(captured_js) == 1
    assert json.dumps('user"1') in captured_js[0]
    assert json.dumps('val\\with"quote') in captured_js[0]
