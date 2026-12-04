"""Package-local unit tests for TelemetryStreamingBridge proxy and redirect routing."""

from __future__ import annotations

import http.server
import threading
import urllib.request
from collections.abc import Generator
from pathlib import Path
from typing import Any

import pytest

from ccba_harness.streamer import (
    StreamingConfig,
    StreamingStatus,
    TelemetryEvent,
    TelemetryStreamingBridge,
)

pytestmark = [pytest.mark.fast, pytest.mark.unit]


class _DummyResponse:
    """Minimal context-managed HTTP response stub."""

    def __init__(self, status: int = 200) -> None:
        self.status = status

    def __enter__(self) -> _DummyResponse:
        return self

    def __exit__(self, *args: object) -> None:
        pass


@pytest.fixture
def redirect_to_remote_server() -> Generator[str, None, None]:
    """Start an ephemeral loopback HTTP server issuing HTTP 302 to a remote host."""

    class _RedirectHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.send_response(302)
            self.send_header("Location", "http://example.com/evil")
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), _RedirectHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/telemetry/events"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


@pytest.mark.parametrize(
    "endpoint_url",
    [
        "http://127.0.0.1:8090/telemetry/events",
        "http://localhost:8090/telemetry/events",
        "http://127.0.0.2:8090/telemetry/events",
    ],
)
def test_loopback_hosts_use_proxy_free_opener_not_urlopen(
    endpoint_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 127.0.0.0/8 and localhost bypass urlopen and environment proxies."""
    seen_urls: list[str] = []

    class _FakeOpener:
        def open(self, req: urllib.request.Request, timeout: float = 3.0) -> _DummyResponse:
            seen_urls.append(req.full_url)
            return _DummyResponse(200)

    def _forbidden_urlopen(*_args: object, **_kwargs: object) -> _DummyResponse:
        raise AssertionError("urlopen must not be called for loopback telemetry targets")

    monkeypatch.setattr(urllib.request, "urlopen", _forbidden_urlopen)
    monkeypatch.setattr(urllib.request, "build_opener", lambda *_handlers: _FakeOpener())

    bridge = TelemetryStreamingBridge(
        config=StreamingConfig(
            endpoint_url=endpoint_url,
            buffer_path=tmp_path / "buf.jsonl",
            dry_run=False,
        )
    )
    assert bridge.test_connection() is True
    assert seen_urls == [endpoint_url]


def test_remote_host_preserves_urlopen_routing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify non-loopback telemetry URLs route through urllib.request.urlopen."""
    seen_urls: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 3.0) -> _DummyResponse:
        seen_urls.append(req.full_url)
        return _DummyResponse(200)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    target_url = "http://example.com/telemetry/events"
    bridge = TelemetryStreamingBridge(
        config=StreamingConfig(
            endpoint_url=target_url,
            buffer_path=tmp_path / "buf.jsonl",
            dry_run=False,
        )
    )
    assert bridge.test_connection() is True
    assert seen_urls == [target_url]


def test_loopback_redirect_to_remote_blocked_and_buffered(
    redirect_to_remote_server: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify loopback HTTP 302 to a remote URL is blocked and buffered offline."""
    for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.setenv(proxy_var, "http://127.0.0.1:9")
    for bypass_var in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(bypass_var, raising=False)

    buffer_path = tmp_path / "redirect_buffer.jsonl"
    bridge = TelemetryStreamingBridge(
        config=StreamingConfig(
            endpoint_url=redirect_to_remote_server,
            buffer_path=buffer_path,
            timeout_sec=1.0,
            dry_run=False,
        )
    )
    assert bridge.test_connection() is False

    ev = TelemetryEvent(
        event_id="ev-redirect",
        event_type="turn_complete",
        conversation_id="conv-redirect",
        timestamp="2026-12-04T06:00:00Z",
        step_index=1,
        model_name="test-model",
    )
    delivered = bridge.send_batch([ev])
    assert delivered == 0
    assert bridge.status == StreamingStatus.OFFLINE_BUFFERING
    assert bridge.buffer.count_buffered() == 1
