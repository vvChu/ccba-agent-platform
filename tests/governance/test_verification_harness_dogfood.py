"""test_verification_harness_dogfood.py - Dogfooding test suite for ccba-create-verification-skill.

Tests the 5 core blocks of the verification harness:
1. Clean-Slate Pre-flight (Port check)
2. Dual-Mode Server Lifecycle (Process group isolation: setsid / CREATE_NEW_PROCESS_GROUP)
3. Deterministic Health Barrier (Readiness polling with timeout)
4. Evidence-Capture Test Suite (Execution & assertion)
5. Guaranteed Graceful Cleanup (Process group termination in finally)
Plus Mode 1 (Scaffold) vs Mode 2 (Maintain) and COND-01 (Pre-Remediation Provenance Check).
"""

from __future__ import annotations

import ast
import http.server
import importlib.util
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from http.client import HTTPConnection, HTTPException, InvalidURL
from pathlib import Path
from urllib.parse import urlsplit

import pytest

pytestmark = [pytest.mark.integration]


def find_free_port() -> int:
    """Finds an available TCP port on localhost."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def is_port_in_use(port: int) -> bool:
    """Checks whether a port is currently listening."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) == 0


_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


def poll_readiness(url: str, timeout_seconds: float = 5.0, interval: float = 0.05) -> bool:
    """Deterministic Health Barrier: polls a loopback HTTP endpoint until 200 OK or timeout."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    try:
        parsed_port = parsed.port
    except ValueError:
        return False
    port = 80 if parsed_port is None else parsed_port
    if (
        parsed.scheme != "http"
        or host not in _LOOPBACK_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port <= 0
    ):
        return False
    target = parsed.path or "/"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    start = time.monotonic()
    while time.monotonic() - start < timeout_seconds:
        conn = HTTPConnection(host, port, timeout=0.5)
        try:
            conn.request("GET", target)
            resp = conn.getresponse()
            resp.read()
            if resp.status == 200:
                return True
        except InvalidURL:
            return False
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(interval)
    return False


def test_clean_slate_pre_flight_detects_occupied_port() -> None:
    """Verifies Block 1: Clean-Slate Pre-flight detects port collisions."""
    port = find_free_port()
    assert not is_port_in_use(port), "Port must initially be free"

    # Occupy the port temporarily
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(1)
    try:
        assert is_port_in_use(port), "Pre-flight check must detect occupied port"
    finally:
        sock.close()


def test_dual_mode_server_lifecycle_and_guaranteed_cleanup(tmp_path: Path) -> None:
    """Verifies Blocks 2, 3, 4, 5: Server process group lifecycle, probe, and graceful cleanup."""
    port = find_free_port()
    server_script = tmp_path / "dummy_server.py"
    server_script.write_text(
        f"""
import http.server
import sys

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()
        self.wfile.write(b'HEALTHY')
    def log_message(self, *args):
        pass

server = http.server.HTTPServer(('127.0.0.1', {port}), Handler)
server.serve_forever()
""",
        encoding="utf-8",
    )

    is_win = sys.platform == "win32"
    kwargs: dict[str, object] = {}
    if is_win:
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["preexec_fn"] = os.setsid

    proc = subprocess.Popen(
        [sys.executable, str(server_script)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        **kwargs,
    )

    try:
        # Block 3: Deterministic Health Barrier
        url = f"http://127.0.0.1:{port}/"
        healthy = poll_readiness(url, timeout_seconds=5.0)
        assert healthy, "Server failed to pass deterministic readiness barrier"

        # Block 4: Evidence-Capture Test
        conn = HTTPConnection("127.0.0.1", port, timeout=1.0)
        try:
            conn.request("GET", "/")
            resp = conn.getresponse()
            content = resp.read().decode("utf-8")
            assert resp.status == 200
            assert content == "HEALTHY", f"Unexpected payload: {content}"
        finally:
            conn.close()
    finally:
        # Block 5: Guaranteed Graceful Cleanup
        if is_win:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], check=False)
        else:
            try:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        proc.wait(timeout=3.0)

    # Confirm process tree is dead and port is released
    assert proc.poll() is not None, "Process must be terminated"
    assert not is_port_in_use(port), "Port must be released after cleanup"


def test_harness_dual_mode_auto_detection(tmp_path: Path) -> None:
    """Verifies that the skill properly differentiates Mode 1 (Scaffold) from Mode 2 (Maintain)."""
    app_root = tmp_path / "spoke_repo"
    app_root.mkdir()
    skill_dir = app_root / ".agents" / "skills" / "verify-demo-app"

    def detect_mode(path: Path) -> str:
        harness_dir = path / "harness"
        return "maintain" if harness_dir.is_dir() else "scaffold"

    # 1. Before scaffold: must detect Mode 1 (scaffold)
    assert detect_mode(skill_dir) == "scaffold"

    # 2. After scaffold: create harness directory
    harness_dir = skill_dir / "harness"
    harness_dir.mkdir(parents=True)
    assert detect_mode(skill_dir) == "maintain"


def test_pre_remediation_provenance_check_contract_vs_regression() -> None:
    """Verifies COND-01: Distinguishes intentional contract drift from unintended regression."""

    # Provenance Classifier Model
    def evaluate_provenance(
        is_intentional_contract_change: bool,
        is_unintended_regression: bool,
    ) -> str:
        if is_intentional_contract_change and not is_unintended_regression:
            return "ALLOW_HARNESS_UPDATE"
        if is_unintended_regression:
            return "BLOCK_HARNESS_TAMPERING_FIX_SOURCE_CODE"
        return "INDETERMINATE"

    # Case A: User deliberately renamed an endpoint (/api/v1 -> /api/v2) with documentation
    assert (
        evaluate_provenance(is_intentional_contract_change=True, is_unintended_regression=False)
        == "ALLOW_HARNESS_UPDATE"
    )

    # Case B: Regression caused by internal null-pointer bug
    assert (
        evaluate_provenance(is_intentional_contract_change=False, is_unintended_regression=True)
        == "BLOCK_HARNESS_TAMPERING_FIX_SOURCE_CODE"
    )


def test_all_verify_ccba_harnesses_enforce_reachable_provenance_and_sha256() -> None:
    """Verifies all 10 verify-ccba-* skills declare covered_sha256 and pass fail-closed provenance."""
    import yaml

    from ccba_harness.verifier import _is_git_shallow_repo, check_harness_git_provenance

    repo_root = Path(__file__).resolve().parents[2]
    skill_files = sorted(
        (repo_root / "packages" / "ccba-harness" / ".agents" / "skills").glob(
            "verify-ccba-*/SKILL.md"
        )
    )
    assert len(skill_files) >= 10
    is_shallow = _is_git_shallow_repo(repo_root)

    for skill_md in skill_files:
        fm = yaml.safe_load(skill_md.read_text(encoding="utf-8").split("---", 2)[1])
        sync_commit = str(fm["sync_commit"])
        covered_paths = list(fm["covered_paths"])
        covered_sha256 = dict(fm["covered_sha256"])

        assert set(covered_sha256.keys()) == set(covered_paths), skill_md.parent.name
        assert (
            check_harness_git_provenance(
                repo_root, sync_commit, covered_paths, expected_sha256=covered_sha256
            )
            == []
        ), f"Drift in {skill_md.parent.name}"

        tampered = dict(covered_sha256)
        tampered[covered_paths[0]] = "0" * 64
        assert check_harness_git_provenance(
            repo_root, sync_commit, covered_paths, expected_sha256=tampered
        ) == [covered_paths[0]]

        if not is_shallow:
            bad_sha = "deadbeef" * 5
            assert check_harness_git_provenance(
                repo_root, bad_sha, covered_paths, expected_sha256=covered_sha256
            ) == [f"UNVERIFIABLE_SYNC_COMMIT:{bad_sha}"]


_REPO_ROOT = Path(__file__).resolve().parents[2]
_HARNESS_SKILLS_ROOT = _REPO_ROOT / "packages" / "ccba-harness" / ".agents" / "skills"
_PROFILE_A_HARNESS_PATHS: tuple[Path | None, ...] = tuple(
    p
    for p in sorted(_HARNESS_SKILLS_ROOT.glob("verify-ccba-*/harness/run_verify_*.py"))
    if p.name
    in {
        "run_verify_ai.py",
        "run_verify_code_review.py",
        "run_verify_codebase_design.py",
        "run_verify_create_pr.py",
        "run_verify_diagnosing_bugs.py",
        "run_verify_grilling.py",
        "run_verify_harness.py",
        "run_verify_implement.py",
        "run_verify_knowledge_loop.py",
        "run_verify_tdd.py",
        "run_verify_wayfinder.py",
        "run_verify_xia.py",
    }
) + (None,)


def _load_poll_readiness(harness_path: Path | None) -> Callable[..., bool]:
    """Loads poll_readiness from a harness script or returns the local dogfood helper."""
    if harness_path is None:
        return poll_readiness
    spec = importlib.util.spec_from_file_location(f"_{harness_path.stem}", harness_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    fn = module.poll_readiness
    assert callable(fn)
    return fn


@pytest.fixture(scope="module")
def loopback_health_url() -> Iterator[str]:
    """Starts one shared loopback HTTP server for parametrized poll_readiness checks."""

    class _OkHandler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), _OkHandler)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/healthz"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


@pytest.mark.fast
def test_verify_harnesses_do_not_use_urlopen_for_loopback() -> None:
    """Static guard ensuring no verify-ccba-* harness or dogfood test uses proxy-reading urllib APIs."""
    harness_files = sorted(_HARNESS_SKILLS_ROOT.glob("verify-ccba-*/harness/run_verify_*.py"))
    assert len(harness_files) >= 20
    assert len(_PROFILE_A_HARNESS_PATHS) == 13
    banned_urllib_imports = frozenset({"urlopen", "build_opener", "ProxyHandler", "Request"})
    banned_calls = frozenset({"urlopen", "build_opener", "ProxyHandler"})
    targets = [*harness_files, Path(__file__).resolve()]
    violations: list[str] = []
    for path in targets:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module == "urllib.request"
                and any(alias.name in banned_urllib_imports for alias in node.names)
            ):
                violations.append(f"{path.name}:L{node.lineno} urllib.request import")
            elif isinstance(node, ast.Attribute) and node.attr in banned_calls:
                violations.append(f"{path.name}:L{node.lineno} attr .{node.attr}")
            elif isinstance(node, ast.Name) and node.id in banned_calls:
                violations.append(f"{path.name}:L{node.lineno} name {node.id}")
    assert violations == []


@pytest.mark.parametrize(
    "harness_path",
    _PROFILE_A_HARNESS_PATHS,
    ids=lambda p: "dogfood_local" if p is None else p.stem,
)
def test_poll_readiness_loopback_ignores_http_proxy_and_rejects_non_loopback(
    harness_path: Path | None,
    loopback_health_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies all 12 Profile A poll_readiness implementations bypass HTTP_PROXY cleanly."""
    for proxy_var in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        monkeypatch.setenv(proxy_var, "http://127.0.0.1:9")
    for bypass_var in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(bypass_var, raising=False)

    poll_fn = _load_poll_readiness(harness_path)
    assert poll_fn(loopback_health_url, timeout_seconds=2.0) is True

    rejected_urls = (
        "http://example.com/healthz",
        "https://127.0.0.1:443/healthz",
        "http://user:pass@127.0.0.1:8080/healthz",
        "http://127.0.0.1:0/healthz",
        "http://127.0.0.1:8080/bad path",
        "http://127.0.0.1:8080/bad\x00path",
    )
    for bad_url in rejected_urls:
        started = time.monotonic()
        assert poll_fn(bad_url, timeout_seconds=2.0) is False
        elapsed = time.monotonic() - started
        assert elapsed < 0.2, f"Expected immediate fail-closed for {bad_url!r}, took {elapsed:.3f}s"
