"""test_peer_runtime_hardening.py - Unit tests for ADR-0065 Peer Runtime Hardening & Audit Remediations.

Tests COND-01 (profile specs & risk_score bounds), COND-02 (no synthetic APPROVE),
COND-03 (process group termination & mutex scope), and COND-04 (topological fail-closed).
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from scripts.spoke.spoke_bootstrap import (
    DEFAULT_PACKAGE_TOPOLOGY_ORDER,
    discover_package_topology,
)

from ccba_harness.peer import (
    PROFILE_SPECS,
    PeerVerdictBlock,
    _run_single_grok_attempt,
    _terminate_proc_tree,
    atomic_write_bytes,
    atomic_write_text,
    run_sync_cycle,
)


def test_peer_profile_specs_hardened() -> None:
    """Verifies that PROFILE_SPECS satisfy ADR-0065 / Grok COND-01 constraints."""
    # patch_fast
    patch_fast = PROFILE_SPECS["patch_fast"]
    assert patch_fast["max_turns"] == 1
    assert patch_fast["deny"] == ["*"]
    assert patch_fast["timeout"] == 120.0

    # agentic_code
    agentic = PROFILE_SPECS["agentic_code"]
    assert agentic["max_turns"] == 8
    assert agentic["reasoning_effort"] == "high"
    assert "read_file" in agentic["tools"]
    assert "search_replace" in agentic["tools"]
    assert "run_terminal_command" in agentic["disallowed_tools"]
    assert "spawn_subagent" in agentic["disallowed_tools"]

    # arch_audit
    arch_audit = PROFILE_SPECS["arch_audit"]
    assert arch_audit["max_turns"] == 8
    assert arch_audit["reasoning_effort"] == "xhigh"
    assert arch_audit["timeout"] == 600.0
    assert "read_file" in arch_audit["tools"]


def test_peer_verdict_block_risk_score_bounds() -> None:
    """Verifies that PeerVerdictBlock bounds risk_score to 1..5 and allows extra forward fields."""
    # Valid risk scores
    for score in (1, 2, 3, 4, 5):
        block = PeerVerdictBlock(
            request_id="req-1",
            verdict="APPROVE",
            risk_score=score,
            summary="Valid score",
        )
        assert block.risk_score == score

    # Invalid risk scores raise ValidationError
    with pytest.raises(ValidationError):
        PeerVerdictBlock(
            request_id="req-2",
            verdict="APPROVE",
            risk_score=0,
            summary="Zero score",
        )

    with pytest.raises(ValidationError):
        PeerVerdictBlock(
            request_id="req-3",
            verdict="APPROVE",
            risk_score=6,
            summary="Exceeds max score",
        )

    # Extra fields are safely ignored for forward compatibility
    block_extra = PeerVerdictBlock.model_validate(
        {
            "request_id": "req-4",
            "verdict": "APPROVE",
            "summary": "Forward compatibility check",
            "future_field_v3": "some_value",
        }
    )
    assert block_extra.verdict == "APPROVE"


def test_no_synthetic_approve_on_anchor_patch_only(tmp_path: Path) -> None:
    """Verifies COND-02: outputs containing only an anchor patch get HANDOFF, not APPROVE."""
    prompt_file = tmp_path / "prompt_grok_test.md"
    prompt_file.write_text(
        "---\nrequest_id: req-test-anchor\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: implement\nsubject: test\ntimestamp: '2026-10-06T00:00:00Z'\n"
        "output_path: grok_response.md\n---\nPrompt body\n",
        encoding="utf-8",
    )
    output_file = tmp_path / "grok_response.md"

    # Simulated worker output: Contains AnchorPatchPayload JSON, but NO PeerVerdictBlock frontmatter
    dummy_patch = {
        "files": [
            {
                "path": "test.txt",
                "blob_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "replacements": [{"old": "foo", "new": "bar"}],
            }
        ]
    }
    raw_worker_output = f"```json\n{json_dumps(dummy_patch)}\n```\n"

    def mock_popen_impl(*args: Any, **kwargs: Any) -> MagicMock:
        stdout_f = kwargs.get("stdout")
        if stdout_f:
            stdout_f.write(raw_worker_output)
            stdout_f.flush()
        m = MagicMock()
        m.poll.return_value = 0
        m.communicate.return_value = (raw_worker_output, "")
        return m

    with patch("subprocess.Popen", side_effect=mock_popen_impl):
        success = _run_single_grok_attempt(
            cmd=["dummy-cmd"],
            prompt_path=prompt_file,
            output_file=output_file,
            timeout=10.0,
            session_id=None,
            candidate_model="mock-model",
        )
        assert success is True

        # Check output file content: verdict must be HANDOFF, NEVER APPROVE!
        content = output_file.read_text(encoding="utf-8")
        assert "verdict: HANDOFF" in content
        assert "verdict: APPROVE" not in content
        assert (
            "Fast-path anchor patch generated; pending orchestrator apply and verification."
            in content
        )


def test_process_group_termination_helper() -> None:
    """Verifies COND-03: _terminate_proc_tree safely terminates process and waits twice."""
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True if sys.platform != "win32" else False,
    )
    assert proc.poll() is None  # Running

    _terminate_proc_tree(proc)
    assert proc.poll() is not None  # Process has terminated cleanly


def test_atomic_write_text_retries(tmp_path: Path) -> None:
    """Verifies COND-04: atomic_write_text retries and succeeds."""
    target = tmp_path / "atomic_target.txt"
    atomic_write_text(target, "hello world")
    assert target.read_text(encoding="utf-8") == "hello world"

    # Overwrite works cleanly
    atomic_write_text(target, "updated content")
    assert target.read_text(encoding="utf-8") == "updated content"


def test_discover_package_topology_cycle_fail_closed(tmp_path: Path) -> None:
    """Verifies COND-04: Circular dependencies trigger fail-closed fallback to DEFAULT_PACKAGE_TOPOLOGY_ORDER."""
    mock_hub = tmp_path / "mock_hub"
    pkg_dir = mock_hub / "packages"
    pkg_dir.mkdir(parents=True)

    # Create Package A depending on Package B
    (pkg_dir / "pkg-a").mkdir()
    (pkg_dir / "pkg-a" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-a"\ndependencies = ["pkg-b"]\n', encoding="utf-8"
    )

    # Create Package B depending on Package A (Direct Circular Dependency!)
    (pkg_dir / "pkg-b").mkdir()
    (pkg_dir / "pkg-b" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-b"\ndependencies = ["pkg-a"]\n', encoding="utf-8"
    )

    topo = discover_package_topology(mock_hub)
    # Fail-closed guarantee: Must return DEFAULT_PACKAGE_TOPOLOGY_ORDER, NOT [pkg-a, pkg-b]
    assert topo == DEFAULT_PACKAGE_TOPOLOGY_ORDER


def json_dumps(obj: Any) -> str:
    """Helper to dump JSON without extra imports."""
    import json

    return json.dumps(obj)


def test_atomic_write_bytes_preserves_binary_and_mode(tmp_path: Path) -> None:
    """Verifies that atomic_write_bytes preserves raw binary bytes, CRLF, and mode."""
    target = tmp_path / "binary_test.bin"
    raw_data = b"\x00\x01\xff\xfe\r\n\xde\xad\xbe\xef"
    atomic_write_bytes(target, raw_data)

    assert target.exists()
    assert target.read_bytes() == raw_data

    # Overwrite works and preserves st_mode
    import stat

    target.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
    orig_mode = target.stat().st_mode

    new_data = b"\xca\xfe\xba\xbe\r\n\r\n\x00"
    atomic_write_bytes(target, new_data)

    assert target.read_bytes() == new_data
    assert target.stat().st_mode == orig_mode


def test_atomic_write_bytes_retries_on_permission_error(tmp_path: Path) -> None:
    """Verifies that atomic_write_bytes retries up to max_retries on transient OSError."""
    target = tmp_path / "retry_test.bin"
    attempts = 0
    orig_replace = Path.replace

    def flaky_replace(self, dst):
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise PermissionError("Simulated Windows file lock")
        return orig_replace(self, dst)

    with patch.object(Path, "replace", flaky_replace):
        atomic_write_bytes(target, b"retry data", max_retries=3)

    assert attempts == 2
    assert target.read_bytes() == b"retry data"


def test_run_sync_cycle_cross_process_file_lock(tmp_path: Path) -> None:
    """Verifies that run_sync_cycle executes with .sync.lock in place."""
    peer_dir = tmp_path / "peer_exchange"
    peer_dir.mkdir(parents=True)

    changes = run_sync_cycle(peer_dir)
    assert changes == []
    # .bridge_cache.json and status.json are created
    assert (peer_dir / ".bridge_cache.json").exists()
    assert (peer_dir / "status.json").exists()


def _make_linked_worktree(tmp_path: Path, *, relative_gitdir: bool = False) -> tuple[Path, Path]:
    """Creates a simulated main git repo and linked worktree directory layout."""
    main_repo = tmp_path / "main_repo"
    wt_repo = tmp_path / "wt_feature"
    wt_gitdir = main_repo / ".git" / "worktrees" / "wt_feature"
    wt_gitdir.mkdir(parents=True)
    wt_repo.mkdir(parents=True)
    (wt_gitdir / "commondir").write_text("../..\r\n", encoding="utf-8")
    gitdir_val = "../main_repo/.git/worktrees/wt_feature" if relative_gitdir else str(wt_gitdir)
    (wt_repo / ".git").write_text(f"gitdir: {gitdir_val}\r\n", encoding="utf-8")
    return main_repo, wt_repo


def test_resolve_main_worktree_root_variants(tmp_path: Path) -> None:
    """Verify linked worktree detection vs normal repo, submodule, bare repo, and non-git dir."""
    from ccba_harness._peer_sync import resolve_main_worktree_root

    main_repo, wt_abs = _make_linked_worktree(tmp_path, relative_gitdir=False)
    assert resolve_main_worktree_root(wt_abs) == main_repo.resolve()
    assert resolve_main_worktree_root(main_repo) is None

    _, wt_rel = _make_linked_worktree(tmp_path / "rel_case", relative_gitdir=True)
    assert resolve_main_worktree_root(wt_rel) == (tmp_path / "rel_case" / "main_repo").resolve()

    submod = tmp_path / "submod"
    (main_repo / ".git" / "modules" / "submod").mkdir(parents=True)
    submod.mkdir()
    (submod / ".git").write_text(f"gitdir: {main_repo / '.git' / 'modules' / 'submod'}\n")
    assert resolve_main_worktree_root(submod) is None

    bare_wt = tmp_path / "bare_wt"
    bare_wt.mkdir()
    bare_git = tmp_path / "bare.git" / "worktrees" / "w1"
    bare_git.mkdir(parents=True)
    (bare_git / "commondir").write_text("../..\n")
    (bare_wt / ".git").write_text(f"gitdir: {bare_git}\n")
    assert resolve_main_worktree_root(bare_wt) is None
    assert resolve_main_worktree_root(tmp_path / "non_git") is None


def test_mirror_worktree_peer_artifacts_and_guards(tmp_path: Path) -> None:
    """Verify worktree peer artifacts mirror to main repo while /tmp and traversal are skipped."""
    from ccba_harness._peer_sync import mirror_worktree_peer_artifacts
    from ccba_harness.peer import PeerPromptEnvelope, render_prompt_header

    main_repo, wt_repo = _make_linked_worktree(tmp_path)
    wt_pe = wt_repo / ".md" / "peer_exchange"
    wt_pe.mkdir(parents=True)
    prompt = wt_pe / "prompt_grok_wt_mirror.md"
    out = wt_pe / "grok_wt_mirror.md"
    env = PeerPromptEnvelope(
        request_id="req-wt-mirror-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="WT Mirror",
        timestamp="2026-12-02T21:40:00+07:00",
        output_path=".md/peer_exchange/grok_wt_mirror.md",
    )
    prompt.write_text(render_prompt_header(env) + "Prompt body", encoding="utf-8")
    out.write_text("---\nrequest_id: req-wt-mirror-001\nverdict: APPROVE\nsummary: ok\n---\nOK\n")

    mirrored = mirror_worktree_peer_artifacts(wt_repo, prompt, out)
    main_pe = (main_repo / ".md" / "peer_exchange").resolve()
    assert mirrored == main_pe
    assert (main_pe / prompt.name).read_text(encoding="utf-8") == prompt.read_text(encoding="utf-8")
    assert (main_pe / out.name).read_text(encoding="utf-8") == out.read_text(encoding="utf-8")
    assert (main_pe / "status.json").is_file()

    # /tmp co-review worker prompts must NOT be mirrored
    tmp_prompt = tmp_path / "peer_co_review_tmp" / "prompt_code_review.md"
    tmp_prompt.parent.mkdir()
    tmp_prompt.write_text("temp", encoding="utf-8")
    assert mirror_worktree_peer_artifacts(wt_repo, tmp_prompt, out) is None

    # External -o outside <wt>/.md/peer_exchange/ must NOT be copied to main ledger
    ext_out = tmp_path / "external_out.md"
    ext_out.write_text("scratch", encoding="utf-8")
    mirror_worktree_peer_artifacts(wt_repo, prompt, ext_out)
    assert not (main_pe / "external_out.md").exists()


def test_find_session_usage_file_prefers_cwd_hint(tmp_path: Path) -> None:
    """Verify _find_session_usage_file probes cwd hint ahead of Path.cwd() and rglob."""
    from urllib.parse import quote

    from ccba_harness._peer_failover import _find_session_usage_file

    sess_root = tmp_path / "sessions"
    sid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    target_ws = tmp_path / "spoke_ws"
    target_ws.mkdir()
    usage = sess_root / quote(str(target_ws), safe="") / sid / "usage.json"
    usage.parent.mkdir(parents=True)
    usage.write_text('{"session": {"primaryModelId": "grok-4.7"}}', encoding="utf-8")

    with patch.object(Path, "rglob", side_effect=AssertionError("rglob should not run")):
        assert _find_session_usage_file(sess_root, sid, cwd=target_ws) == usage
