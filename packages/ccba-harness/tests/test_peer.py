"""packages/ccba-harness/tests/test_peer.py - Unit tests for Structured Peer Exchange Protocol.

Validates Pydantic v2 schemas, YAML frontmatter extraction, and fail-safe handling (Issue #458).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from ccba_harness.peer import (
    PeerCondition,
    PeerPromptEnvelope,
    PeerVerdictBlock,
    atomic_write_text,
    extract_frontmatter,
    flush_pending_peer_triggers,
    invoke_grok_cli,
    load_cache,
    parse_envelope_from_md,
    parse_verdict_from_md,
    publish_peer_message,
    render_prompt_header,
    render_verdict_header,
    save_cache,
    scan_peer_exchange,
)


def test_roundtrip_prompt_envelope():
    envelope = PeerPromptEnvelope(
        request_id="test-req-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Test Code Review",
        timestamp="2026-10-04T16:00:00+07:00",
        source_documents=["docs/adr/0007.md"],
        output_path=".md/peer_exchange/grok_review.md",
        context="Additional notes",
    )
    rendered = render_prompt_header(envelope)
    body = "## Instruction\nPlease review the patch carefully.\n"
    full_content = rendered + body

    parsed = parse_envelope_from_md(full_content)
    assert parsed is not None
    assert parsed.request_id == "test-req-001"
    assert parsed.from_agent == "antigravity"
    assert parsed.to_agent == "grok"
    assert parsed.request_type == "review"
    assert parsed.source_documents == ["docs/adr/0007.md"]


def test_roundtrip_verdict_block():
    verdict = PeerVerdictBlock(
        request_id="test-req-001",
        verdict="GATE_PASS",
        conditions=[
            PeerCondition(id="C1", description="100% tests pass", blocking=True),
            PeerCondition(id="C2", description="Flake8 clean", blocking=False),
        ],
        risk_score=1,
        effort="S",
        summary="All automated checks passed cleanly.",
    )
    rendered = render_verdict_header(verdict)
    body = "### Verification Details\nEverything looks good."
    full_content = rendered + body

    parsed = parse_verdict_from_md(full_content)
    assert parsed is not None
    assert parsed.verdict == "GATE_PASS"
    assert len(parsed.conditions) == 2
    assert parsed.conditions[0].id == "C1"
    assert parsed.conditions[0].blocking is True
    assert parsed.risk_score == 1
    assert parsed.effort == "S"


def test_extra_forbidden_in_envelope():
    data = {
        "request_id": "req-1",
        "from_agent": "antigravity",
        "to_agent": "grok",
        "request_type": "review",
        "subject": "Test",
        "timestamp": "2026-10-04",
        "output_path": "out.md",
        "unknown_extra_field": "disallowed",
    }
    with pytest.raises(ValidationError):
        PeerPromptEnvelope.model_validate(data)


def test_invalid_and_missing_frontmatter_handled_gracefully():
    # 1. Plain markdown without frontmatter
    plain_md = "# Title\n\nJust normal prose text."
    assert parse_envelope_from_md(plain_md) is None
    assert parse_verdict_from_md(plain_md) is None

    data, body = extract_frontmatter(plain_md)
    assert data is None
    assert body == plain_md

    # 2. Malformed frontmatter (syntax error)
    bad_yaml = "---\n: bad: yaml: [}\n---\nBody here"
    assert parse_envelope_from_md(bad_yaml) is None
    assert parse_verdict_from_md(bad_yaml) is None

    # 3. Empty string
    assert parse_envelope_from_md("") is None
    assert parse_verdict_from_md("") is None


def test_parse_verdict_recovers_proven_llm_yaml_scanner_errors_and_stays_fail_closed():
    # 1. Unquoted ': ' inside single-line plain description (IBST wave7b 12f4dfd4 pattern)
    md_colon = (
        "---\n"
        "request_id: req-20261126-erp-wave7b-impl-audit-001\n"
        "verdict: APPROVE\n"
        "conditions:\n"
        "- id: W7B-IMPL-CSP-DEV-WS\n"
        "  description: frontend/next.config.ts:17 set connect-src 'self' and ' ws: wss:' dev\n"
        "  blocking: false\n"
        "risk_score: 2\n"
        "summary: Clean implementation.\n"
        "---\n\nBody\n"
    )
    v_colon = parse_verdict_from_md(md_colon)
    assert v_colon is not None
    assert v_colon.verdict == "APPROVE"
    assert len(v_colon.conditions) == 1
    assert v_colon.conditions[0].id == "W7B-IMPL-CSP-DEV-WS"
    assert "ws: wss:" in v_colon.conditions[0].description
    assert v_colon.conditions[0].blocking is False

    # 2. Unquoted ': ' inside one-key sequence condition (IBST deac9dd6 pattern)
    md_seq_map = (
        "---\n"
        "request_id: req-20261101-service-account\n"
        "verdict: APPROVE_WITH_CONDITIONS\n"
        "risk_score: 6.8\n"
        "conditions:\n"
        "  - COND-06: Duy tri phan dinh tai cong viec: toan bo tien trinh qua Python daemon\n"
        'summary: "Approved with condition."\n'
        "---\n\nDetails\n"
    )
    v_seq = parse_verdict_from_md(md_seq_map)
    assert v_seq is not None
    assert v_seq.verdict == "APPROVE_WITH_CONDITIONS"
    assert len(v_seq.conditions) == 1
    assert v_seq.conditions[0].id == "COND-06"
    assert "tai cong viec: toan bo" in v_seq.conditions[0].description

    # 3. Unknown backslash escapes inside double-quoted scalar (VvC_Notes c6d7e142 pattern)
    md_escape = (
        "---\n"
        'request_id: "req-20261018-vvc-wiki"\n'
        "verdict: APPROVE_WITH_CONDITIONS\n"
        "risk_score: 2\n"
        "conditions:\n"
        '  - "Condition 4: Use r\'\\[\\[\' regex and keep \\le 350 lines\\nwith \\"quotes\\" and \\x41"\n'
        'summary: "Valid summary."\n'
        "---\n\nBody\n"
    )
    v_esc = parse_verdict_from_md(md_escape)
    assert v_esc is not None
    assert len(v_esc.conditions) == 1
    assert v_esc.conditions[0].id == "COND-01"
    assert r"\[\[" in v_esc.conditions[0].description
    assert r"\le 350" in v_esc.conditions[0].description
    assert '\nwith "quotes" and A' in v_esc.conditions[0].description

    # 4. Block scalar literal/folded lines are NEVER rewritten even when another line needs repair
    md_block = (
        "---\n"
        "request_id: req-block-keep\n"
        "verdict: APPROVE\n"
        "conditions:\n"
        "- id: C1\n"
        "  description: plain scalar with foo: bar value\n"
        "  blocking: false\n"
        "summary: |\n"
        "  note: keep: this\n"
        "  second line\n"
        "risk_score: 2\n"
        "---\n\nBody\n"
    )
    v_block = parse_verdict_from_md(md_block)
    assert v_block is not None
    assert v_block.summary == "note: keep: this\nsecond line\n"

    # 5. Broken hex escape and truly malformed YAML remain fail-closed (return None)
    md_bad_hex = (
        '---\nrequest_id: req-bad-hex\nverdict: APPROVE\nsummary: "Broken hex \\xZZ"\n---\n'
    )
    assert parse_verdict_from_md(md_bad_hex) is None


def test_publish_peer_message_and_flush(tmp_path):
    envelope = PeerPromptEnvelope(
        request_id="req-pub-1",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Async Publish Test",
        timestamp="2026-10-04T22:00:00+07:00",
        output_path="grok_resp.md",
    )
    hook_called = []
    target = tmp_path / "prompt_grok_test.md"
    published = publish_peer_message(
        envelope, "Body content here", target, on_publish_hook=lambda p: hook_called.append(p)
    )
    assert published.exists()
    assert len(hook_called) == 1
    flush_pending_peer_triggers(timeout=2.0)
    parsed = parse_envelope_from_md(published.read_text(encoding="utf-8"))
    assert parsed is not None
    assert parsed.request_id == "req-pub-1"


def test_seam_mutex_integration(tmp_path):
    cache_file = tmp_path / ".bridge_cache.json"
    save_cache(cache_file, {"file_a.md": "hash123"})
    loaded = load_cache(cache_file)
    assert loaded == {"file_a.md": "hash123"}
    assert cache_file.exists()


def test_recursive_suppression_resilience(tmp_path):
    (tmp_path / "status.json").write_text("{}", encoding="utf-8")
    (tmp_path / "grok_live_summary.md").write_text("# Summary", encoding="utf-8")
    (tmp_path / ".bridge_cache.json").write_text("{}", encoding="utf-8")
    changes, _, _ = scan_peer_exchange(tmp_path, {})
    assert len(changes) == 0


def test_auto_grok_safe_invocation(tmp_path, monkeypatch):
    envelope = PeerPromptEnvelope(
        request_id="req-auto-1",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Auto Grok Invocation Test",
        timestamp="2026-10-04T22:00:00+07:00",
        output_path="grok_auto_resp.md",
    )
    prompt_file = tmp_path / "prompt_grok_auto.md"
    atomic_write_text(prompt_file, render_prompt_header(envelope) + "Please audit.")

    captured_cmds = []

    class MockPopen:
        def __init__(self, cmd, **kwargs):
            if not (len(cmd) > 1 and cmd[1] == "usage"):
                captured_cmds.append(cmd)
            verdict = PeerVerdictBlock(
                request_id="req-auto-1",
                verdict="APPROVE",
                summary="Auto-grok test passed.",
            )
            self._stdout = render_verdict_header(verdict) + "Review complete."
            self.returncode = 0
            self.pid = 12345

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return self._stdout, ""

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    import subprocess

    monkeypatch.setattr(subprocess, "Popen", MockPopen)
    success = invoke_grok_cli(prompt_file, model="gemini-4-neon-xhigh")
    assert success is True
    assert len(captured_cmds) == 1
    cmd = captured_cmds[0]
    assert "--always-approve" in cmd
    assert "--no-subagents" in cmd
    assert "--reasoning-effort" in cmd
    assert "xhigh" in cmd
    out_file = tmp_path / "grok_auto_resp.md"
    assert out_file.exists()


def test_publish_peer_message_auto_grok(tmp_path, monkeypatch):
    envelope = PeerPromptEnvelope(
        request_id="req-live-auto",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Auto Grok Async Test",
        timestamp="2026-10-04T22:00:00+07:00",
        output_path="grok_async_resp.md",
    )
    prompt_file = tmp_path / "prompt_grok_async.md"

    class MockPopenAsync:
        def __init__(self, cmd, **kwargs):
            verdict = PeerVerdictBlock(
                request_id="req-live-auto",
                verdict="APPROVE",
                summary="Async auto-grok completed successfully.",
            )
            self._stdout = render_verdict_header(verdict) + "Async review content."
            self.returncode = 0
            self.pid = 54321

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return self._stdout, ""

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    import subprocess

    monkeypatch.setattr(subprocess, "Popen", MockPopenAsync)

    publish_peer_message(
        envelope,
        body_text="### Prompt\nPlease review async.",
        target_path=prompt_file,
        auto_grok=True,
    )
    flush_pending_peer_triggers(timeout=5.0)

    out_file = tmp_path / "grok_async_resp.md"
    assert out_file.exists()
    status_file = tmp_path / "status.json"
    assert status_file.exists()
    import json

    data = json.loads(status_file.read_text(encoding="utf-8"))
    assert data["peers"]["grok"]["pending_requests"] == 0
    assert data["peers"]["grok"]["status"] == "idle"
    assert data["peers"]["antigravity"]["status"] == "idle"
    assert len(data["exchange_stats"]["pending_grok"]) == 0


def test_watchdog_ignores_stale_pre_existing_output_file(tmp_path, monkeypatch):
    import os
    import time

    from ccba_harness.peer import safe_read_and_hash

    envelope = PeerPromptEnvelope(
        request_id="req-fresh",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Stale File Watchdog Test",
        timestamp="2026-10-05T20:00:00+07:00",
        output_path="grok_stale_test.md",
    )
    prompt_file = tmp_path / "prompt_stale.md"
    atomic_write_text(prompt_file, render_prompt_header(envelope) + "Check fresh.")

    out_file = tmp_path / "grok_stale_test.md"
    stale_verdict = PeerVerdictBlock(
        request_id="req-stale-old",
        verdict="REVISE_PLAN",
        summary="Old stale verdict.",
    )
    atomic_write_text(out_file, render_verdict_header(stale_verdict) + "Old content.")
    old_time = time.time() - 3600
    os.utime(out_file, (old_time, old_time))

    class MockPopenFresh:
        def __init__(self, cmd, **kwargs):
            fresh_verdict = PeerVerdictBlock(
                request_id="req-fresh",
                verdict="APPROVE",
                summary="Fresh run verdict.",
            )
            self._stdout = render_verdict_header(fresh_verdict) + "Fresh content."
            self.returncode = 0
            self.pid = 77777

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return self._stdout, ""

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    import subprocess

    monkeypatch.setattr(subprocess, "Popen", MockPopenFresh)

    ok = invoke_grok_cli(prompt_file, model="gemini-4-neon-xhigh")
    assert ok is True
    fresh_content, _ = safe_read_and_hash(out_file)
    parsed = parse_verdict_from_md(fresh_content)
    assert parsed is not None
    assert parsed.request_id == "req-fresh"
    assert parsed.verdict == "APPROVE"


def test_layering_purity():
    import ast
    from pathlib import Path

    peer_py = Path(__file__).resolve().parent.parent / "src" / "ccba_harness" / "peer.py"
    tree = ast.parse(peer_py.read_text(encoding="utf-8"), filename=str(peer_py))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("scripts"), f"Forbidden import: {alias.name}"
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                assert not node.module.startswith("scripts"), f"Forbidden import: {node.module}"


def test_envelope_with_level2_profiles_and_max_turns():
    envelope = PeerPromptEnvelope(
        request_id="req-profile-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="implement",
        subject="Implement feature with Level-2 profile",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="resp.md",
        profile="agentic_code",
        max_turns=8,
        target_files=["packages/foo/src/bar.py"],
    )
    rendered = render_prompt_header(envelope)
    parsed = parse_envelope_from_md(rendered + "Body")
    assert parsed is not None
    assert parsed.profile == "agentic_code"
    assert parsed.max_turns == 8
    assert parsed.target_files == ["packages/foo/src/bar.py"]


def test_build_grok_cmd_mapping(tmp_path):
    from ccba_harness.peer import build_grok_cmd

    prompt = tmp_path / "prompt.md"
    prompt.write_text("Hello", encoding="utf-8")

    cmd = build_grok_cmd(
        prompt_path=prompt,
        model="qwen-local",
        max_turns=1,
        tools=None,
        disallowed_tools=["read_file", "search_replace"],
        reasoning_effort=None,
        worktree=True,
    )
    assert cmd == [
        "grok",
        "-m",
        "qwen-local",
        "--always-approve",
        "--no-subagents",
        "--no-memory",
        "--max-turns",
        "1",
        "--disallowed-tools",
        "read_file,search_replace",
        "--output-format",
        "plain",
        "--worktree",
        "--prompt-file",
        str(prompt),
    ]

    cmd_with_sys = build_grok_cmd(
        prompt_path=prompt,
        model="qwen-local",
        system_prompt="Custom system prompt override",
        deny=["*"],
    )
    assert "--system-prompt-override" in cmd_with_sys
    idx = cmd_with_sys.index("--system-prompt-override")
    assert cmd_with_sys[idx + 1] == "Custom system prompt override"
    assert "--deny" in cmd_with_sys
    deny_idx = cmd_with_sys.index("--deny")
    assert cmd_with_sys[deny_idx + 1] == "*"


def test_apply_anchor_patch_success(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    target_file = tmp_path / "sample.py"
    initial_content = "def hello():\n    return 'world'\n"
    target_file.write_text(initial_content, encoding="utf-8")
    initial_sha = hashlib.sha256(initial_content.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "sample.py",
                "blob_sha256": initial_sha,
                "replacements": [
                    {
                        "old": "    return 'world'",
                        "new": "    return 'antigravity'",
                    }
                ],
            }
        ]
    }

    modified = apply_anchor_patch(tmp_path, payload)
    assert len(modified) == 1
    assert target_file.read_text(encoding="utf-8") == "def hello():\n    return 'antigravity'\n"


def test_apply_anchor_patch_sha256_mismatch(tmp_path):
    from ccba_harness.peer import apply_anchor_patch

    target_file = tmp_path / "sample.py"
    target_file.write_text("def hello(): pass\n", encoding="utf-8")

    payload = {
        "files": [
            {
                "path": "sample.py",
                "blob_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
                "replacements": [{"old": "pass", "new": "return 1"}],
            }
        ]
    }

    with pytest.raises(ValueError, match="Anchor patch SHA-256 mismatch"):
        apply_anchor_patch(tmp_path, payload)


def test_apply_anchor_patch_duplicate_old_string(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    target_file = tmp_path / "sample.py"
    content = "item = 1\nitem = 1\n"
    target_file.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "sample.py",
                "blob_sha256": sha,
                "replacements": [{"old": "item = 1", "new": "item = 2"}],
            }
        ]
    }

    with pytest.raises(ValueError, match="Target old anchor text is not unique"):
        apply_anchor_patch(tmp_path, payload)


def test_apply_anchor_patch_path_traversal_prevention(tmp_path):
    from ccba_harness.peer import apply_anchor_patch

    payload = {
        "files": [
            {
                "path": "../../etc/passwd",
                "blob_sha256": "abcdef",
                "replacements": [{"old": "root", "new": "hacked"}],
            }
        ]
    }
    with pytest.raises(ValueError, match="Path traversal detected in patch"):
        apply_anchor_patch(tmp_path, payload)


def test_apply_anchor_patch_multi_file_atomicity(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    file1 = tmp_path / "file1.py"
    file2 = tmp_path / "file2.py"
    file1.write_text("var1 = 10\n", encoding="utf-8")
    file2.write_text("var2 = 20\n", encoding="utf-8")
    sha1 = hashlib.sha256(b"var1 = 10\n").hexdigest()

    # file 1 is valid, but file 2 has sha mismatch
    payload = {
        "files": [
            {
                "path": "file1.py",
                "blob_sha256": sha1,
                "replacements": [{"old": "var1 = 10", "new": "var1 = 99"}],
            },
            {
                "path": "file2.py",
                "blob_sha256": "wrong_sha256_hash_value_here",
                "replacements": [{"old": "var2 = 20", "new": "var2 = 99"}],
            },
        ]
    }

    with pytest.raises(ValueError, match="Anchor patch SHA-256 mismatch"):
        apply_anchor_patch(tmp_path, payload)

    # Invariant: file1 must remain unchanged because file2 failed in Phase 1
    assert file1.read_text(encoding="utf-8") == "var1 = 10\n"


def test_invoke_grok_cli_profile_and_tier_resolution(tmp_path, monkeypatch):
    from ccba_harness.peer import invoke_grok_cli

    prompt = tmp_path / "prompt.md"
    envelope = PeerPromptEnvelope(
        request_id="req-tier-test",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Tier Resolution Test",
        timestamp="2026-10-05T15:00:00+07:00",
        output_path="resp.md",
        profile="patch_fast",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    captured_cmds = []

    class MockPopenTier:
        def __init__(self, cmd, **kwargs):
            if not (len(cmd) > 1 and cmd[1] == "usage"):
                captured_cmds.append(cmd)
            verdict = PeerVerdictBlock(
                request_id="req-tier-test",
                verdict="GATE_PASS",
                summary="Pass",
            )
            self._stdout = render_verdict_header(verdict) + "OK"
            self.returncode = 0
            self.pid = 999

        def poll(self):
            return 0

        def communicate(self, timeout=None):
            return self._stdout, ""

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    import subprocess

    monkeypatch.setattr(subprocess, "Popen", MockPopenTier)

    # 1. Profile patch_fast defaults to model local-coder and deny *
    ok = invoke_grok_cli(prompt, profile="patch_fast")
    assert ok is True
    assert "-m" in captured_cmds[0]
    assert captured_cmds[0][captured_cmds[0].index("-m") + 1] == "local-coder"
    assert "--deny" in captured_cmds[0]
    assert captured_cmds[0][captured_cmds[0].index("--deny") + 1] == "*"

    # 2. Tier 'gateway' maps to gemini-4-neon-xhigh
    ok = invoke_grok_cli(prompt, tier="gateway")
    assert ok is True
    assert captured_cmds[1][captured_cmds[1].index("-m") + 1] == "gemini-4-neon-xhigh"


def test_extract_anchor_payload():
    from ccba_harness.peer import extract_anchor_payload

    # Valid payload in markdown code block
    md = """Here is the patch:
```json
{
  "files": [
    {
      "path": "src/foo.py",
      "blob_sha256": "abcdef123456",
      "replacements": [{"old": "x", "new": "y"}]
    }
  ]
}
```
"""
    payload = extract_anchor_payload(md)
    assert payload is not None
    assert len(payload.files) == 1
    assert payload.files[0].path == "src/foo.py"

    # Invalid / empty
    assert extract_anchor_payload("") is None
    assert extract_anchor_payload("not json") is None


def test_extract_frontmatter_with_markdown_code_fence():
    md = """```markdown
---
request_id: test-fence-001
verdict: APPROVE
summary: "Wrapped frontmatter"
---
Body text here.
```
"""
    fm, body = extract_frontmatter(md)
    assert fm is not None
    assert fm["request_id"] == "test-fence-001"
    assert fm["verdict"] == "APPROVE"
    assert "Body text here." in body


def test_apply_anchor_patch_dry_run(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    f = tmp_path / "target.py"
    content = "x = 1\ny = 2\n"
    f.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "target.py",
                "blob_sha256": sha,
                "replacements": [{"old": "x = 1", "new": "x = 99"}],
            }
        ]
    }

    # dry_run returns modified paths but does not touch disk
    modified = apply_anchor_patch(tmp_path, payload, dry_run=True)
    assert len(modified) == 1
    assert modified[0] == f
    assert f.read_text(encoding="utf-8") == content  # unchanged on disk


def test_apply_anchor_patch_duplicate_target_file(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    f = tmp_path / "target.py"
    content = "x = 1\ny = 2\n"
    f.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "target.py",
                "blob_sha256": sha,
                "replacements": [{"old": "x = 1", "new": "x = 10"}],
            },
            {
                "path": "target.py",
                "blob_sha256": sha,
                "replacements": [{"old": "y = 2", "new": "y = 20"}],
            },
        ]
    }

    with pytest.raises(ValueError, match="duplicate target file"):
        apply_anchor_patch(tmp_path, payload)


def test_apply_anchor_patch_crlf_normalization(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    f = tmp_path / "crlf_file.py"
    # Write file with CRLF
    content = "def hello():\r\n    return 'world'\r\n"
    f.write_bytes(content.encode("utf-8"))
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    # Replacement payload with LF
    payload = {
        "files": [
            {
                "path": "crlf_file.py",
                "blob_sha256": sha,
                "replacements": [
                    {
                        "old": "def hello():\n    return 'world'",
                        "new": "def hello():\n    return 'vietnam'",
                    }
                ],
            }
        ]
    }

    apply_anchor_patch(tmp_path, payload)
    new_content = f.read_text(encoding="utf-8")
    assert "vietnam" in new_content


def test_apply_anchor_patch_transactional_rollback(tmp_path, monkeypatch):
    import hashlib

    import ccba_harness.peer
    from ccba_harness.peer import apply_anchor_patch

    f1 = tmp_path / "file1.txt"
    f2 = tmp_path / "file2.txt"

    c1 = "alpha = 10\n"
    c2 = "beta = 20\n"
    f1.write_text(c1, encoding="utf-8")
    f2.write_text(c2, encoding="utf-8")

    sha1 = hashlib.sha256(c1.encode("utf-8")).hexdigest()
    sha2 = hashlib.sha256(c2.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "file1.txt",
                "blob_sha256": sha1,
                "replacements": [{"old": "alpha = 10", "new": "alpha = 999"}],
            },
            {
                "path": "file2.txt",
                "blob_sha256": sha2,
                "replacements": [{"old": "beta = 20", "new": "beta = 888"}],
            },
        ]
    }

    original_atomic_write = ccba_harness.peer.atomic_write_text

    def mock_atomic_write(path, text):
        if str(path).endswith("file2.txt"):
            raise OSError("Disk write failed unexpectedly on file2")
        return original_atomic_write(path, text)

    monkeypatch.setattr(ccba_harness.peer, "atomic_write_text", mock_atomic_write)

    with pytest.raises(ValueError, match="Transaction aborted during write phase"):
        apply_anchor_patch(tmp_path, payload)

    # Rollback must restore file1 to original content
    assert f1.read_text(encoding="utf-8") == c1
    assert f2.read_text(encoding="utf-8") == c2


def test_apply_anchor_patch_backup(tmp_path):
    import hashlib

    from ccba_harness.peer import apply_anchor_patch

    f = tmp_path / "config.ini"
    content = "mode = test\n"
    f.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    payload = {
        "files": [
            {
                "path": "config.ini",
                "blob_sha256": sha,
                "replacements": [{"old": "mode = test", "new": "mode = prod"}],
            }
        ]
    }

    apply_anchor_patch(tmp_path, payload, backup=True)
    assert f.read_text(encoding="utf-8") == "mode = prod\n"

    bak = tmp_path / "config.ini.bak"
    assert bak.exists()
    assert bak.read_text(encoding="utf-8") == content


def test_run_apply_anchor_patch_cli_flows(tmp_path, capsys, monkeypatch):
    import hashlib
    import io
    import json

    from ccba_harness.cli import run_apply_anchor_patch_cli

    f = tmp_path / "app.py"
    content = "status = 'starting'\n"
    f.write_text(content, encoding="utf-8")
    sha = hashlib.sha256(content.encode("utf-8")).hexdigest()

    patch_dict = {
        "files": [
            {
                "path": "app.py",
                "blob_sha256": sha,
                "replacements": [{"old": "status = 'starting'", "new": "status = 'running'"}],
            }
        ]
    }
    patch_file = tmp_path / "patch.json"
    patch_file.write_text(json.dumps(patch_dict), encoding="utf-8")

    # 1. Test dry-run with json output
    exit_code = run_apply_anchor_patch_cli(
        [
            "--patch-file",
            str(patch_file),
            "--root",
            str(tmp_path),
            "--dry-run",
            "--json",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    res = json.loads(captured.out)
    assert res["status"] == "DRY_RUN_OK"
    assert res["files"] == ["app.py"]
    assert f.read_text(encoding="utf-8") == content  # unchanged

    # 2. Test apply with backup and quiet
    exit_code = run_apply_anchor_patch_cli(
        [
            "-f",
            str(patch_file),
            "-r",
            str(tmp_path),
            "--backup",
            "-q",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert captured.out == ""  # quiet mode
    assert f.read_text(encoding="utf-8") == "status = 'running'\n"
    assert (tmp_path / "app.py.bak").exists()

    # 3. Test reading from stdin (-)
    f2 = tmp_path / "server.py"
    c2 = "port = 8080\n"
    f2.write_text(c2, encoding="utf-8")
    sha2 = hashlib.sha256(c2.encode("utf-8")).hexdigest()
    stdin_patch = json.dumps(
        {
            "files": [
                {
                    "path": "server.py",
                    "blob_sha256": sha2,
                    "replacements": [{"old": "port = 8080", "new": "port = 9090"}],
                }
            ]
        }
    )

    monkeypatch.setattr("sys.stdin", io.StringIO(stdin_patch))
    exit_code = run_apply_anchor_patch_cli(
        [
            "-f",
            "-",
            "-r",
            str(tmp_path),
        ]
    )
    assert exit_code == 0
    assert f2.read_text(encoding="utf-8") == "port = 9090\n"
    capsys.readouterr()

    # 4. Error path: file not found
    exit_code = run_apply_anchor_patch_cli(["-f", "non_existent.json", "--json"])
    assert exit_code == 1
    captured = capsys.readouterr()
    res = json.loads(captured.out)
    assert res["status"] == "ERROR"


def test_new_peer_profiles_specs():
    from ccba_harness._peer_watchdog import AUDIT_BASE_SYSTEM_PROMPT, BOUNDED_TOOL_BUDGET_PROMPT
    from ccba_harness.peer import DEFAULT_GROK_SPEC, PROFILE_SPECS

    assert "audit_plan" in PROFILE_SPECS
    ap = PROFILE_SPECS["audit_plan"]
    assert ap["max_turns"] == 9
    assert ap["reasoning_effort"] == "high"
    assert ap["timeout"] == 900.0
    assert DEFAULT_GROK_SPEC["max_turns"] == 9

    assert "code_review" in PROFILE_SPECS
    cr = PROFILE_SPECS["code_review"]
    assert cr["model"] == "grok-4.7"
    assert cr["fallback_model"] == "claude-opus-5-5-high"
    assert cr["fallback_models"] == [
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-hydrogen-xhigh",
        "local-coder",
        "copilot-gpt-4-1",
    ]
    assert PROFILE_SPECS["audit_plan"]["fallback_models"] == [
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-carbon-high",
        "local-coder",
        "copilot-gpt-4-1",
    ]
    assert PROFILE_SPECS["deep_spec_audit"]["fallback_models"] == [
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-carbon-high",
    ]
    assert cr["max_turns"] == 8
    assert cr["reasoning_effort"] == "high"
    assert cr["timeout"] == 600.0
    assert "write_file" in cr["disallowed_tools"]
    assert "read_file" in cr["tools"]

    assert "Batch multiple parallel read_file/grep calls" in BOUNDED_TOOL_BUDGET_PROMPT
    assert "ONLY for 4 real defect classes" in AUDIT_BASE_SYSTEM_PROMPT
    assert "Within those 4 classes, keep prose and YAML consistent" in AUDIT_BASE_SYSTEM_PROMPT
    assert "Double-quote YAML string values" in AUDIT_BASE_SYSTEM_PROMPT

    assert "arch_audit" in PROFILE_SPECS
    aa = PROFILE_SPECS["arch_audit"]
    assert aa["max_turns"] == 8
    assert aa["reasoning_effort"] == "high"
    assert "write_file" in aa["disallowed_tools"]
    assert "copilot-gpt-4-1" not in aa["fallback_models"]
    assert "apikeyfun-claude-opus-5-5" in aa["fallback_models"]

    assert "audit_direct" in PROFILE_SPECS
    ad = PROFILE_SPECS["audit_direct"]
    assert ad["model"] == "local-coder"
    assert ad["fallback_model"] == "copilot-gpt-4-1"
    assert ad["fallback_models"] == [
        "copilot-gpt-4-1",
        "gemini-4-neon-xhigh",
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
    ]
    assert ad["max_turns"] == 3
    assert ad["tools"] is None
    assert "read_file" in ad["disallowed_tools"]
    assert ad["deny"] == ["*"]
    assert PROFILE_SPECS["agentic_code"]["model"] == "claude-sonnet-5-5-high"
    assert PROFILE_SPECS["agentic_code"]["fallback_models"] == [
        "claude-opus-5-5-high",
        "local-coder",
    ]
    assert PROFILE_SPECS["patch_fast"]["fallback_models"] == [
        "gemini-4-neon-xhigh",
        "claude-sonnet-5-5",
    ]


def test_parse_verdict_with_string_conditions_and_extra_fields():
    md = """---
request_id: "req-test-conds-001"
verdict: APPROVE_WITH_CONDITIONS
conditions:
  - "Condition string item 1"
  - "Condition string item 2"
findings_count:
  critical: 0
  major: 1
reviewer: "grok"
summary: "Approved with string conditions"
---
Review body text.
"""
    vb = parse_verdict_from_md(md)
    assert vb is not None
    assert vb.verdict == "APPROVE_WITH_CONDITIONS"
    assert len(vb.conditions) == 2
    assert vb.conditions[0].id == "COND-01"
    assert vb.conditions[0].description == "Condition string item 1"
    assert vb.conditions[1].id == "COND-02"
    assert vb.conditions[1].description == "Condition string item 2"
    assert vb.summary == "Approved with string conditions"


def test_apply_anchor_patch_directory_rejection(tmp_path):
    from ccba_harness.peer import apply_anchor_patch

    sub_dir = tmp_path / "somedir"
    sub_dir.mkdir()

    payload = {
        "files": [
            {
                "path": "somedir",
                "blob_sha256": "dummy",
                "replacements": [],
            }
        ]
    }
    with pytest.raises(ValueError, match="Target patch path is not a regular file"):
        apply_anchor_patch(tmp_path, payload)


def test_atomic_write_text_preserves_executable_mode(tmp_path):
    from ccba_harness.peer import atomic_write_text

    script_file = tmp_path / "script.sh"
    script_file.write_text("#!/bin/bash\necho 1", encoding="utf-8")
    script_file.chmod(0o755)

    atomic_write_text(script_file, "#!/bin/bash\necho 2")
    current_mode = script_file.stat().st_mode & 0o777
    assert current_mode == 0o755
    assert script_file.read_text(encoding="utf-8") == "#!/bin/bash\necho 2"


def test_apply_anchor_patch_rollback_errors_collected(tmp_path, monkeypatch):
    import hashlib

    import ccba_harness.peer as peer_mod
    from ccba_harness.peer import apply_anchor_patch

    file1 = tmp_path / "f1.txt"
    file2 = tmp_path / "f2.txt"
    file1.write_text("file1 initial", encoding="utf-8")
    file2.write_text("file2 initial", encoding="utf-8")

    payload = {
        "files": [
            {
                "path": "f1.txt",
                "blob_sha256": hashlib.sha256(b"file1 initial").hexdigest(),
                "replacements": [{"old": "initial", "new": "updated"}],
            },
            {
                "path": "f2.txt",
                "blob_sha256": hashlib.sha256(b"file2 initial").hexdigest(),
                "replacements": [{"old": "initial", "new": "updated"}],
            },
        ]
    }

    real_atomic_write = peer_mod.atomic_write_text
    call_count = 0

    def mock_atomic_write(target, content):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            # Fail writing file 2 during forward commit
            raise OSError("Simulated disk error on forward write")
        if call_count == 3:
            # Fail during rollback of file 1
            raise OSError("Simulated disk error on rollback")
        return real_atomic_write(target, content)

    monkeypatch.setattr(peer_mod, "atomic_write_text", mock_atomic_write)

    with pytest.raises(
        ValueError, match=r"Rollback errors: f1\.txt: Simulated disk error on rollback"
    ):
        apply_anchor_patch(tmp_path, payload)


def test_verdict_synonym_normalization():
    """Verify PeerVerdictBlock normalizes LLM verdict synonyms like CONDITIONAL_APPROVAL."""
    md_cond = (
        "---\n"
        "request_id: req-argon-001\n"
        "verdict: CONDITIONAL_APPROVAL\n"
        "risk_score: 3\n"
        "conditions:\n"
        "  - Add TIER_FALLBACK_MATRIX\n"
        "summary: Conditional pass with 1 condition.\n"
        "---\n"
        "# Review Body\n"
    )
    parsed = parse_verdict_from_md(md_cond)
    assert parsed is not None
    assert parsed.verdict == "APPROVE_WITH_CONDITIONS"
    assert len(parsed.conditions) == 1
    assert parsed.conditions[0].id == "COND-01"

    assert (
        PeerVerdictBlock(request_id="r1", verdict="CONDITIONAL_APPROVE").verdict  # type: ignore[arg-type]
        == "APPROVE_WITH_CONDITIONS"
    )
    assert (
        PeerVerdictBlock(request_id="r2", verdict="APPROVED").verdict  # type: ignore[arg-type]
        == "APPROVE"
    )
    assert (
        PeerVerdictBlock(request_id="r3", verdict="REJECTED").verdict  # type: ignore[arg-type]
        == "REJECT"
    )
    assert (
        PeerVerdictBlock(request_id="r4", verdict="NEEDS_REVISION").verdict  # type: ignore[arg-type]
        == "REVISE_PLAN"
    )
    assert (
        PeerVerdictBlock(request_id="r5", verdict="APPROVE_CODE").verdict  # type: ignore[arg-type]
        == "FINAL_ACCEPT"
    )
    assert (
        PeerVerdictBlock(request_id="r6", verdict="CONDITIONAL_GO").verdict  # type: ignore[arg-type]
        == "APPROVE_WITH_CONDITIONS"
    )
    assert (
        PeerVerdictBlock(request_id="r7", verdict="APPROVE_WITH_CORRECTIONS").verdict  # type: ignore[arg-type]
        == "APPROVE_WITH_CONDITIONS"
    )


def test_3stage_protocol_profiles_and_session_resume(tmp_path):
    """Verify deep_spec_audit, signoff_diff profiles, session resume/fork, and JSON stdout unwrap."""
    import json

    from ccba_harness.peer import (
        PROFILE_SPECS,
        _unwrap_grok_json_stdout,
        build_grok_cmd,
    )

    assert "deep_spec_audit" in PROFILE_SPECS
    dsa = PROFILE_SPECS["deep_spec_audit"]
    assert dsa["max_turns"] == 25
    assert dsa["reasoning_effort"] == "xhigh"
    assert dsa["output_format"] == "json"
    assert dsa["verbatim"] is True
    assert dsa["disable_web_search"] is True
    assert dsa["deny"] == ["Bash", "Write", "Edit", "WebFetch"]

    assert "signoff_diff" in PROFILE_SPECS
    sd = PROFILE_SPECS["signoff_diff"]
    assert sd["model"] == "local-coder"
    assert sd["fallback_model"] == "copilot-gpt-4-1"
    assert sd["fallback_models"] == [
        "copilot-gpt-4-1",
        "claude-opus-5-5-high",
        "apikeyfun-claude-opus-5-5",
        "gemini-4-carbon-high",
        "gemini-4-hydrogen-xhigh",
        "grok-4.7",
    ]
    assert sd["max_turns"] == 4
    assert sd["reasoning_effort"] == "high"
    assert sd["output_format"] == "json"
    assert sd["fork_session"] is True
    assert dsa["system_prompt"] == sd["system_prompt"]

    prompt_file = tmp_path / "prompt.md"
    prompt_file.write_text("---\nrequest_id: r1\n---\nBody", encoding="utf-8")

    cmd = build_grok_cmd(
        prompt_path=prompt_file,
        model="grok-4.7",
        max_turns=8,
        tools=["read_file", "grep", "list_dir"],
        disallowed_tools=["Agent"],
        deny=["Bash", "Write", "Edit", "WebFetch"],
        reasoning_effort="high",
        output_format="json",
        verbatim=True,
        disable_web_search=True,
        resume_session_id="01a148d0-ac92-7ef2-a970-efb8c8fe1aed",
        fork_session=True,
    )
    assert "--resume" in cmd
    resume_idx = cmd.index("--resume")
    assert cmd[resume_idx + 1] == "01a148d0-ac92-7ef2-a970-efb8c8fe1aed"
    assert "--fork-session" in cmd
    assert "--verbatim" in cmd
    assert "--disable-web-search" in cmd
    assert "--output-format" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "json"

    # Verify _unwrap_grok_json_stdout when stopReason == "end_turn"
    valid_json_stdout = json.dumps(
        {
            "sessionId": "01a149dc-deae-7fa2-a32b-8f8584043687",
            "stopReason": "end_turn",
            "text": "---\nrequest_id: req-01\nverdict: APPROVE\nrisk_score: 1.5\n---\n# Signoff\n",
            "usage": {"inputTokens": 100, "cachedTokens": 90},
        }
    )
    text, sid, is_aborted = _unwrap_grok_json_stdout(valid_json_stdout)
    assert is_aborted is False
    assert sid == "01a149dc-deae-7fa2-a32b-8f8584043687"
    assert "verdict: APPROVE" in text

    # Verify float risk_score normalization in PeerVerdictBlock
    vb = parse_verdict_from_md(text)
    assert vb is not None
    assert vb.verdict == "APPROVE"
    assert vb.risk_score == 2

    # Verify _unwrap_grok_json_stdout fails closed when stopReason != "end_turn"
    max_turns_stdout = json.dumps(
        {
            "sessionId": "01a149dc-deae-7fa2-a32b-8f8584043687",
            "stopReason": "max_turns",
            "text": "Partial cut-off response",
        }
    )
    text2, sid2, is_aborted2 = _unwrap_grok_json_stdout(max_turns_stdout)
    assert text2 == ""
    assert sid2 == "01a149dc-deae-7fa2-a32b-8f8584043687"
    assert is_aborted2 is True


def test_classify_file_role_gate_exclusion_and_verdict_aliases(tmp_path):
    """Verify .gate.md is classified as AUXILIARY, verdict_*.md as GROK_RESPONSE, and new verdict aliases parse."""
    from ccba_harness.peer import classify_file_role, compute_pending_queues

    assert classify_file_role(tmp_path / "grok_implement_issue458.gate.md") == "AUXILIARY"
    assert classify_file_role(tmp_path / "grok_implement_issue458.md") == "GROK_IMPLEMENTATION"
    assert classify_file_role(tmp_path / "verdict_grok_arch_audit.md") == "GROK_RESPONSE"

    vb_ready = PeerVerdictBlock(request_id="r-ready", verdict="IMPLEMENTATION_READY")  # type: ignore[arg-type]
    assert vb_ready.verdict == "APPROVE"
    vb_plan = PeerVerdictBlock(request_id="r-plan", verdict="PLAN_SUBMITTED")  # type: ignore[arg-type]
    assert vb_plan.verdict == "APPROVE_PLAN"
    for alias, expected in (
        ("REQUEST_CHANGES", "REVISE_PLAN"),
        ("CHANGES_REQUESTED", "REVISE_PLAN"),
        ("CONDITIONAL", "APPROVE_WITH_CONDITIONS"),
        ("CONDITIONAL_PASS", "APPROVE_WITH_CONDITIONS"),
        ("ACCEPTED_WITH_REVISED_CONDITIONS", "APPROVE_WITH_CONDITIONS"),
    ):
        assert PeerVerdictBlock(request_id="r-al", verdict=alias).verdict == expected  # type: ignore[arg-type]

    env = PeerPromptEnvelope(
        request_id="r-plan-req",
        from_agent="grok",
        to_agent="antigravity",
        request_type="plan",
        subject="Test plan type",
        timestamp="2026-10-17T00:00:00Z",
        output_path="verdict_out.md",
    )
    assert env.request_type == "plan"

    # Verify compute_pending_queues output_path + mtime matching (COND-05)
    prompt_env = PeerPromptEnvelope(
        request_id="req-prompt-new",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Output path match",
        timestamp="2026-11-06T00:00:00Z",
        output_path=".md/peer_exchange/verdict_out.md",
    )
    verdict_DiffId = PeerVerdictBlock(
        request_id="req-mismatched-id",
        verdict="APPROVE",
        summary="Matched by fresher output_path",
    )
    reg_fresher = {
        "prompt_grok_1.md": {
            "role": "PROMPT_TO_GROK",
            "mtime": 100.0,
            "envelope": prompt_env,
            "verdict": None,
        },
        "verdict_out.md": {
            "role": "GROK_RESPONSE",
            "mtime": 105.0,
            "envelope": None,
            "verdict": verdict_DiffId,
        },
    }
    _, pending_grok_fresher = compute_pending_queues(reg_fresher)
    assert pending_grok_fresher == []

    # Stale output_path (mtime < prompt mtime) must NOT clear pending_grok
    reg_stale = {
        **reg_fresher,
        "verdict_out.md": {**reg_fresher["verdict_out.md"], "mtime": 90.0},
    }
    _, pending_grok_stale = compute_pending_queues(reg_stale)
    assert pending_grok_stale == ["prompt_grok_1.md"]


def test_inspect_session_liveness_and_chat_history_recovery(tmp_path):
    """Verify inspect_session_liveness on events.jsonl (including NUL-byte resilience) and _recover_verdict_from_chat_history."""
    import json

    from ccba_harness._peer_watchdog import (
        _recover_verdict_from_chat_history,
        inspect_session_liveness,
    )
    from ccba_harness.peer import NO_TOOLS_DISALLOW_LIST, PROFILE_SPECS

    for prof_name, spec in PROFILE_SPECS.items():
        assert spec.get("disable_web_search") is True, f"{prof_name} missing disable_web_search"
        assert spec.get("verbatim") is True, f"{prof_name} missing verbatim"

    for tool_name in (
        "write",
        "todo_write",
        "monitor",
        "search_tool",
        "use_tool",
        "web_fetch",
        "image_gen",
        "image_edit",
        "image_to_video",
        "reference_to_video",
    ):
        assert tool_name in NO_TOOLS_DISALLOW_LIST
        assert tool_name in PROFILE_SPECS["patch_fast"]["disallowed_tools"]

    for media_tool in ("image_gen", "image_edit", "image_to_video", "reference_to_video"):
        assert media_tool in PROFILE_SPECS["arch_audit"]["disallowed_tools"]
        assert media_tool in PROFILE_SPECS["agentic_code"]["disallowed_tools"]

    sid = "11111111-2222-3333-4444-555555555555"
    sess_dir = tmp_path / "proj" / sid
    sess_dir.mkdir(parents=True)
    events_file = sess_dir / "events.jsonl"
    # Trailing NUL bytes / partial JSON line must be skipped to read the valid streaming event (COND-07)
    events_file.write_text(
        json.dumps(
            {"ts": "2026-10-17T00:00:00Z", "type": "phase_changed", "phase": "streaming_text"}
        )
        + '\n\x00\x00{"type": "truncated_partial\n',
        encoding="utf-8",
    )
    state, age = inspect_session_liveness(sid, session_root=tmp_path)
    assert state == "phase_changed:streaming_text"
    assert age is not None and age >= 0.0
    # Prior-turn event (ts < min_timestamp) must be ignored during in-place Turn 2 boot
    assert inspect_session_liveness(sid, session_root=tmp_path, min_timestamp=1900000000.0) == (
        None,
        None,
    )

    chat_file = sess_dir / "chat_history.jsonl"
    valid_md = "---\nrequest_id: req-rec-01\nverdict: APPROVE\nrisk_score: 2\nsummary: Rescued\n---\n# Body\n"
    chat_file.write_text(
        json.dumps({"type": "assistant", "content": valid_md}) + "\n\x00\x00{bad_json\n",
        encoding="utf-8",
    )
    recovered = _recover_verdict_from_chat_history(
        sid, parse_verdict_from_md, session_root=tmp_path
    )
    assert "verdict: APPROVE" in recovered
    assert parse_verdict_from_md(recovered) is not None

    # Turn-boundary stop: Stage 1 assistant verdict before Stage 3 user prompt must NOT leak into Stage 3
    chat_file.write_text(
        json.dumps({"type": "assistant", "content": valid_md})
        + "\n"
        + json.dumps({"type": "user", "content": "Stage 3 signoff prompt"})
        + "\n"
        + json.dumps({"type": "tool_result", "content": "diff output"})
        + "\n",
        encoding="utf-8",
    )
    assert (
        _recover_verdict_from_chat_history(sid, parse_verdict_from_md, session_root=tmp_path) == ""
    )

    # turn_ended cancellation_context.reason surface (safe chars only)
    events_file.write_text(
        json.dumps(
            {
                "ts": "2026-12-14T01:39:12Z",
                "type": "turn_ended",
                "outcome": "cancelled",
                "cancellation_context": {"reason": "max_turns_reached", "limit": 8},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert inspect_session_liveness(sid, session_root=tmp_path)[0] == (
        "turn_ended:cancelled(max_turns_reached)"
    )
    events_file.write_text(
        json.dumps(
            {
                "ts": "2026-12-14T01:39:12Z",
                "type": "turn_ended",
                "outcome": "cancelled",
                "cancellation_context": {"reason": "bad reason!\nline2"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert inspect_session_liveness(sid, session_root=tmp_path)[0] == "turn_ended:cancelled"
    events_file.write_text(
        json.dumps({"ts": "2026-12-14T01:40:49Z", "type": "turn_ended", "outcome": "completed"})
        + "\n",
        encoding="utf-8",
    )
    assert inspect_session_liveness(sid, session_root=tmp_path)[0] == "turn_ended:completed"


def test_bounded_tool_budget_and_explore_then_synthesize_recovery(tmp_path, monkeypatch):
    """Verify AUDIT_BASE_SYSTEM_PROMPT across 5 read-only profiles and KV-cache-preserving synthesis on max_turns."""
    import json
    from pathlib import Path

    import ccba_harness.peer as peer_mod
    from ccba_harness._peer_watchdog import (
        AUDIT_BASE_SYSTEM_PROMPT,
        BOUNDED_TOOL_BUDGET_PROMPT,
        CODE_REVIEW_SYSTEM_PROMPT,
        SYNTHESIS_FALLBACK_PROMPT,
        is_max_turns_exhausted,
    )
    from ccba_harness.peer import PROFILE_SPECS, _spawn_and_poll_grok, invoke_grok_cli

    for prof in ("audit_plan", "arch_audit", "deep_spec_audit", "signoff_diff"):
        sys_prompt = PROFILE_SPECS[prof].get("system_prompt")
        assert sys_prompt == AUDIT_BASE_SYSTEM_PROMPT
        assert BOUNDED_TOOL_BUDGET_PROMPT in sys_prompt
    assert PROFILE_SPECS["code_review"].get("system_prompt") == CODE_REVIEW_SYSTEM_PROMPT
    assert BOUNDED_TOOL_BUDGET_PROMPT in CODE_REVIEW_SYSTEM_PROMPT
    assert "without another plan pass" not in CODE_REVIEW_SYSTEM_PROMPT
    assert "ANY unfixed Class 1-3 defect" in CODE_REVIEW_SYSTEM_PROMPT
    ad_prompt = str(PROFILE_SPECS["audit_direct"].get("system_prompt"))
    assert "All tools (including local read_file" in ad_prompt
    assert "ONLY for 4 real defect classes" in ad_prompt

    # Verify subprocess env isolation in _spawn_and_poll_grok (COND-08)
    captured_envs: list[dict[str, str]] = []

    class DummyProc:
        pid = 4242

        def poll(self):
            return 0

        def communicate(self):
            return "", ""

    monkeypatch.setattr(
        "subprocess.Popen",
        lambda cmd, **kw: (captured_envs.append(kw.get("env") or {}), DummyProc())[1],
    )
    _spawn_and_poll_grok(["grok"], tmp_path / "dummy.md", 0.0, 5.0, None)
    assert len(captured_envs) == 1
    assert captured_envs[0].get("GROK_BACKEND_SEARCH") == "0"
    assert captured_envs[0].get("GROK_CLAUDE_MCPS_ENABLED") == "0"
    assert captured_envs[0].get("GROK_CURSOR_MCPS_ENABLED") == "0"

    sid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    sess_dir = tmp_path / "sessions" / sid
    sess_dir.mkdir(parents=True)
    events_file = sess_dir / "events.jsonl"
    events_file.write_text(
        json.dumps(
            {
                "type": "turn_ended",
                "outcome": "cancelled",
                "cancellation_context": {"reason": "max_turns_reached", "limit": 8},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert is_max_turns_exhausted(sid, session_root=tmp_path / "sessions") is True
    assert is_max_turns_exhausted("nonexistent-id", session_root=tmp_path / "sessions") is False
    # After in-place synthesis Turn 2 appends a completed turn_ended, is_max_turns_exhausted must be False
    with events_file.open("a", encoding="utf-8") as ef:
        ef.write(json.dumps({"type": "turn_ended", "outcome": "completed"}) + "\n")
    assert is_max_turns_exhausted(sid, session_root=tmp_path / "sessions") is False

    # Single-turn preamble-only stop (outcome="completed" + chat_history.jsonl present, 1 turn_ended)
    sid_preamble = "11111111-2222-3333-4444-555555555555"
    sess_preamble = tmp_path / "sessions" / sid_preamble
    sess_preamble.mkdir(parents=True)
    (sess_preamble / "events.jsonl").write_text(
        json.dumps({"type": "turn_ended", "outcome": "completed"}) + "\n", encoding="utf-8"
    )
    (sess_preamble / "chat_history.jsonl").write_text(
        json.dumps({"type": "assistant", "content": "I am reading those modules."}) + "\n",
        encoding="utf-8",
    )
    assert is_max_turns_exhausted(sid_preamble, session_root=tmp_path / "sessions") is True

    pe_dir = tmp_path / "peer_exchange"
    pe_dir.mkdir(parents=True)
    prompt = pe_dir / "prompt_grok_synth.md"
    envelope = PeerPromptEnvelope(
        request_id="req-synth-01",
        from_agent="antigravity",
        to_agent="grok",
        request_type="review",
        subject="Explore then synthesize test",
        timestamp="2026-11-03T11:20:00+07:00",
        output_path="verdict_synth.md",
        profile="arch_audit",
    )
    prompt.write_text(render_prompt_header(envelope) + "Body", encoding="utf-8")

    calls: list[list[str]] = []
    synth_prompt_contents: list[str] = []
    synth_prompt_paths: list[Path] = []
    captured_kwargs: list[dict[str, object]] = []

    def fake_run_single(cmd, prompt_path, output_file, timeout, **kwargs):
        calls.append(cmd)
        captured_kwargs.append(kwargs)
        p_idx = cmd.index("--prompt-file") + 1
        cli_p = Path(cmd[p_idx])
        if "--resume" in cmd:
            synth_prompt_paths.append(cli_p)
            synth_prompt_contents.append(cli_p.read_text(encoding="utf-8"))
            assert prompt_path == prompt  # original prompt_path kept for fallback telemetry
            verdict = PeerVerdictBlock(
                request_id="req-synth-01", verdict="APPROVE", summary="Synthesized after max_turns"
            )
            output_file.write_text(render_verdict_header(verdict) + "\nBody", encoding="utf-8")
            return True
        return False

    monkeypatch.setattr(peer_mod, "_run_single_grok_attempt", fake_run_single)
    monkeypatch.setattr(peer_mod, "is_max_turns_exhausted", lambda s: True)

    assert invoke_grok_cli(prompt, profile="arch_audit") is True
    assert len(calls) == 2
    assert "--tools" in calls[0]
    assert "--tools" in calls[1]
    assert calls[0][calls[0].index("--system-prompt-override") + 1] == CODE_REVIEW_SYSTEM_PROMPT
    assert calls[1][calls[1].index("--system-prompt-override") + 1] == CODE_REVIEW_SYSTEM_PROMPT
    assert "--resume" in calls[1]
    assert "--fork-session" not in calls[1]
    assert calls[1][calls[1].index("--max-turns") + 1] == "2"
    assert SYNTHESIS_FALLBACK_PROMPT in synth_prompt_contents[0]
    assert "req-synth-01" in synth_prompt_contents[0]
    assert not synth_prompt_paths[0].exists()  # temp file deleted in finally
    assert captured_kwargs[1].get("synthesize_turns") == 2
    assert (pe_dir / "status.json").exists()
    assert (pe_dir / "grok_live_summary.md").exists()
    status_obj = json.loads((pe_dir / "status.json").read_text(encoding="utf-8"))
    assert status_obj["exchange_stats"]["pending_grok"] == []

    # Verify synthesis turn stops after 1 retry (no infinite recursion when synthesis also fails)
    calls_fail: list[list[str]] = []
    monkeypatch.setattr(
        peer_mod,
        "_run_single_grok_attempt",
        lambda cmd, *a, **kw: (calls_fail.append(cmd), False)[1],
    )
    assert invoke_grok_cli(prompt, profile="arch_audit", model="grok-4.7") is False
    assert len(calls_fail) == 2

    # Verify audit_direct (tools=None) also triggers in-place synthesis retry before failing/falling back
    calls_direct: list[list[str]] = []
    monkeypatch.setattr(
        peer_mod,
        "_run_single_grok_attempt",
        lambda cmd, *a, **kw: (calls_direct.append(cmd), "--resume" in cmd)[1],
    )
    assert invoke_grok_cli(prompt, profile="audit_direct", model="grok-4.7") is True
    assert len(calls_direct) == 2
    assert "--resume" in calls_direct[1]

    # Verify preamble-tolerant frontmatter, effort, fraction risk_score, and 1-key condition dicts (COND-03)
    v_norm = parse_verdict_from_md(
        "I have completed the repository audit and verified all seams.---\n"
        "request_id: req-norm-01\n"
        "verdict: APPROVE_WITH_CONDITIONS\n"
        "risk_score: '7.2/10'\n"
        "effort: 'S — ~65 LOC across 3 files'\n"
        "conditions:\n"
        "  - id: COND-01\n"
        "    text: Full condition text\n"
        "    summary: Short title\n"
        "  - statement: Statement alias without id\n"
        "  - observation: Observation alias item\n"
        "  - COND-99: Promoted single-key condition\n"
        "summary: Normalized verdict\n"
        "---\nBody\n"
    )
    assert v_norm is not None
    assert v_norm.risk_score == 4
    assert v_norm.effort == "S"
    assert v_norm.conditions[0].description == "Full condition text"
    assert v_norm.conditions[1].id == "COND-02"
    assert v_norm.conditions[1].description == "Statement alias without id"
    assert v_norm.conditions[2].description == "Observation alias item"
    assert v_norm.conditions[3].id == "COND-99"
    assert v_norm.conditions[3].description == "Promoted single-key condition"

    # Echoed prompt envelope before verdict block must still select the verdict block
    echoed_md = (
        "---\nrequest_id: req-e1\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: s\ntimestamp: '2026-11-06'\noutput_path: o.md\n---\n"
        "Preamble text\n---\nrequest_id: req-e1\nverdict: CONDITIONAL_PASS\nrisk_score: '3/10'\n"
        "effort: medium\nsummary: Selected second fence\n---\n# Findings\n"
    )
    v_echo = parse_verdict_from_md(echoed_md)
    assert v_echo is not None
    assert v_echo.verdict == "APPROVE_WITH_CONDITIONS"
    assert v_echo.risk_score == 2
    assert v_echo.effort == "M"

    assert PeerVerdictBlock(request_id="re1", verdict="APPROVE", effort="high").effort == "L"  # type: ignore[arg-type]
    assert PeerVerdictBlock(request_id="re2", verdict="APPROVE", effort="plan-audit").effort is None  # type: ignore[arg-type]
    assert PeerVerdictBlock(request_id="re3", verdict="APPROVE", effort="(M)").effort == "M"  # type: ignore[arg-type]

    # Preamble containing a markdown horizontal rule '---' and colon prose before YAML frontmatter
    hr_preamble_md = (
        "Loop 0 summary.\n---\nNote: emitting structured verdict below:\n---\n"
        "request_id: req-hr-1\nverdict: APPROVE\nrisk_score: '1.8/10'\nsummary: Clean\n---\n# Body\n"
    )
    v_hr = parse_verdict_from_md(hr_preamble_md)
    assert v_hr is not None
    assert v_hr.verdict == "APPROVE"
    assert v_hr.risk_score == 1  # '1.8/10' -> 0.9 on 5-pt scale -> 1 (no double-scaling to 4)

    # Plain markdown without frontmatter but with '---' rules around colon text must return (None, doc)
    plain_hr_doc = "# Heading\n---\nNote: not frontmatter\n---\nParagraph\n"
    fm_dict, fm_body = extract_frontmatter(plain_hr_doc)
    assert fm_dict is None
    assert fm_body == plain_hr_doc

    v_zero = parse_verdict_from_md("---\nrequest_id: r0\nverdict: APPROVE\nrisk_score: 0\n---\n")
    assert v_zero is not None and v_zero.risk_score == 1
    v_ten = parse_verdict_from_md("---\nrequest_id: r10\nverdict: APPROVE\nrisk_score: 6.5\n---\n")
    assert v_ten is not None and v_ten.risk_score == 3


def test_recommend_tests_stem_aliases_and_leading_underscore(tmp_path: Path) -> None:
    """Verify C5: Hub recommend_tests maps chatops_daemon, _chatops_*, and hermes_executive_mcp."""
    from ccba_harness.blast_radius import recommend_tests

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_chatops.py").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "test_executive_ops_mcp.py").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "test_foo_bar.py").write_text("", encoding="utf-8")
    (tmp_path / "tests" / "test_foo.py").write_text("", encoding="utf-8")

    assert recommend_tests(["scripts/chatops_daemon.py"], tmp_path) == ["tests/test_chatops.py"]
    assert recommend_tests(["scripts/_chatops_rag.py"], tmp_path) == ["tests/test_chatops.py"]
    assert recommend_tests(["scripts/hermes_executive_mcp.py"], tmp_path) == [
        "tests/test_executive_ops_mcp.py"
    ]
    # Full stem after stripping leading underscores is tried before first-token collapse
    assert recommend_tests(["scripts/_foo_bar.py"], tmp_path) == ["tests/test_foo_bar.py"]
    # __init__ and __main__ skip underscore stripping
    assert recommend_tests(["scripts/__init__.py"], tmp_path) == ["tests"]


def test_peer_gate_spoke_pytest_resolution_and_cli_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify C4: run_full_gate resolves Spoke tests from target_files, honors --pytest-target, and fails closed when empty."""
    from ccba_harness.cli.commands.peer import run_peer_gate_cli
    from ccba_harness.peer_gate import GateCheck, _resolve_gate_pytest_targets, run_full_gate

    # 1. Spoke workspace without packages/ccba-harness/tests/test_peer.py resolves via recommend_tests
    (tmp_path / "scripts").mkdir()
    (tmp_path / "tests").mkdir()
    src = tmp_path / "scripts" / "_chatops_telegram.py"
    tst = tmp_path / "tests" / "test_chatops.py"
    src.write_text("def ok() -> int:\n    return 1\n", encoding="utf-8")
    tst.write_text("def test_ok() -> None:\n    assert True\n", encoding="utf-8")

    resolved = _resolve_gate_pytest_targets(tmp_path, [str(src)], None)
    assert resolved == ["tests/test_chatops.py"]

    # 2. Explicit pytest_targets win when existing, and fail closed when missing
    assert _resolve_gate_pytest_targets(tmp_path, [str(src)], ["tests/test_chatops.py"]) == [
        "tests/test_chatops.py"
    ]
    assert _resolve_gate_pytest_targets(tmp_path, [str(src)], ["tests/nonexistent.py"]) == []

    res_empty = run_full_gate(
        workspace_dir=tmp_path,
        changed_files=["scripts/_chatops_telegram.py"],
        pytest_targets=["tests/nonexistent.py"],
    )
    pytest_chk = next(c for c in res_empty.checks if c.name == "pytest_suite")
    assert pytest_chk.passed is False
    assert "No existing pytest targets" in pytest_chk.stdout_tail

    # 3. CLI --pytest-target with action='extend' passes targets through to run_full_gate
    captured_targets: list[list[str] | None] = []

    def fake_run_full_gate(
        workspace_dir=None, branch=None, changed_files=None, pytest_targets=None
    ):
        captured_targets.append(pytest_targets)
        from ccba_harness.peer_gate import GateResult

        return GateResult(
            gate="PASS",
            timestamp="2026-11-07T00:00:00+07:00",
            branch=branch,
            checks=[
                GateCheck(
                    name="pytest_suite",
                    passed=True,
                    exit_code=0,
                    stdout_tail="OK",
                    duration_ms=1,
                )
            ],
        )

    monkeypatch.setattr("ccba_harness.peer_gate.run_full_gate", fake_run_full_gate)
    rc = run_peer_gate_cli(
        [
            "--root",
            str(tmp_path),
            "--pytest-target",
            "tests/test_chatops.py",
            "--pytest-target",
            "tests/test_smart_watchdog.py",
            "--json",
        ]
    )
    assert rc == 0
    assert captured_targets == [["tests/test_chatops.py", "tests/test_smart_watchdog.py"]]


def test_verdict_lineage_propagation_and_env_fallback(tmp_path, monkeypatch):
    """Verifies COND-12: verdict inherits lineage without rewriting prompt_path on disk."""
    import json

    from ccba_harness.peer import _finalize_grok_verdict_and_telemetry

    repo_root = tmp_path / "ccba-legal-knowledge"
    (repo_root / ".git").mkdir(parents=True)
    pe_dir = repo_root / ".md" / "peer_exchange"
    pe_dir.mkdir(parents=True)

    prompt_file = pe_dir / "prompt_grok_test.md"
    prompt_raw = (
        "---\n"
        "request_id: req-v23-001\n"
        "from_agent: antigravity\n"
        "to_agent: grok\n"
        "request_type: plan\n"
        "subject: Test Lineage\n"
        "timestamp: '2026-11-11T13:00:00+07:00'\n"
        "output_path: .md/peer_exchange/grok_test.md\n"
        "task_id: task-777\n"
        "---\n# Body\n"
    )
    prompt_file.write_text(prompt_raw, encoding="utf-8")
    out_file = pe_dir / "grok_test.md"

    valid_uuid = "0cbb4d3f-ee28-4985-8f9c-8cdea58eb14c"
    monkeypatch.setenv(
        "ANTIGRAVITY_SOURCE_METADATA",
        json.dumps({"tool": {"conversationId": valid_uuid}}),
    )
    verdict_stdout = "---\nrequest_id: req-v23-001\nverdict: APPROVE_PLAN\nrisk_score: 2\nsummary: OK\n---\n# Audit\n"
    ok = _finalize_grok_verdict_and_telemetry(
        stdout_text=verdict_stdout,
        prompt_path=prompt_file,
        output_file=out_file,
        duration=1.2,
        session_id=None,
        candidate_model="grok-4.7",
        expected_reasoning_effort="xhigh",
    )
    assert ok is True
    assert prompt_file.read_text(encoding="utf-8") == prompt_raw
    out_text = out_file.read_text(encoding="utf-8")
    assert "tags:" not in out_text
    parsed = parse_verdict_from_md(out_text)
    assert parsed is not None
    assert parsed.conversation_id == valid_uuid
    assert parsed.task_id == "task-777"
    assert parsed.spoke_name == "ccba-legal-knowledge"


def test_verdict_env_lineage_rejects_malformed_or_non_uuid(monkeypatch):
    """Verifies COND-12: invalid JSON or non-UUID conversationId is ignored cleanly."""
    import json

    from ccba_harness._peer_models import extract_env_conversation_id

    monkeypatch.setenv("ANTIGRAVITY_SOURCE_METADATA", "{bad-json")
    assert extract_env_conversation_id() is None
    monkeypatch.setenv(
        "ANTIGRAVITY_SOURCE_METADATA",
        json.dumps({"tool": {"conversationId": "not-a-uuid-at-all"}}),
    )
    assert extract_env_conversation_id() is None

    clean_block = PeerVerdictBlock(request_id="req-clean", verdict="APPROVE", summary="Clean")
    header = render_verdict_header(clean_block)
    assert "conversation_id" not in header
    assert "spoke_name" not in header
    assert "tags" not in header


def test_normalize_conditions_title_alias_and_multikey_cardinality():
    """Verifies COND-13 [ADOPT_ADAPTED]: title alias and 1-to-1 multi-key condition dicts."""
    md = (
        "---\n"
        "request_id: req-vvc-notes\n"
        "verdict: APPROVED_WITH_CONDITIONS\n"
        "risk_score: 6/10\n"
        "conditions:\n"
        "  - id: COND-TITLE\n"
        "    title: Replace raw sleep with stability guard\n"
        "    blocking: true\n"
        "  - SHORT_TERM: Add allowlist in test_architectural_budgets.py\n"
        "    RATIONALE: Fixes Hub sync ratchet trap\n"
        "    EXECUTION: Exclude synced guardrail files\n"
        "  - MEDIUM_TERM: Move guardrails under scripts/_guardrails/\n"
        "    RATIONALE: Directory-level isolation\n"
        "---\n# Body\n"
    )
    verdict = parse_verdict_from_md(md)
    assert verdict is not None
    assert len(verdict.conditions) == 3
    assert verdict.conditions[0].description == "Replace raw sleep with stability guard"
    assert verdict.conditions[1].id == "SHORT_TERM-02"
    assert "Add allowlist in test_architectural_budgets.py" in verdict.conditions[1].description
    assert "RATIONALE: Fixes Hub sync ratchet trap" in verdict.conditions[1].description
    assert verdict.conditions[2].id == "MEDIUM_TERM-03"


def test_classify_file_role_prompt_suffix_precedes_peer_review():
    """Verifies COND-13: *_prompt.md routes to PROMPT_TO_GROK before peer_review_* verdict rule."""
    from pathlib import Path

    from ccba_harness.peer import classify_file_role

    assert classify_file_role(Path("peer_review_terumo_4_questions_prompt.md")) == "PROMPT_TO_GROK"
    assert classify_file_role(Path("peer_review_terumo_4_questions.md")) == "GROK_RESPONSE"
    assert classify_file_role(Path("peer_consultation_summary.md")) == "GROK_RESPONSE"


def test_resolve_spoke_slug_git_worktree_and_submodule(tmp_path: Path) -> None:
    """Verifies v2.4 Fix A: worktree .git file unwrapping (abs, rel, bare) and submodule slug."""
    from ccba_harness._peer_models import resolve_spoke_slug_from_path
    from ccba_harness.peer import _finalize_grok_verdict_and_telemetry

    wt_abs = tmp_path / "wt_grok_signoff"
    peer_dir = wt_abs / ".md" / "peer_exchange"
    peer_dir.mkdir(parents=True)
    (wt_abs / ".git").write_text(
        "gitdir: /srv/repos/ccba-agent-platform/.git/worktrees/wt_grok_signoff\n",
        encoding="utf-8",
    )
    prompt = peer_dir / "prompt_to_grok_v24.md"
    prompt.write_text(
        "---\nrequest_id: req-wt\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: WT\ntimestamp: '2026-11-11T20:00:00+07:00'\n"
        "output_path: .md/peer_exchange/grok_out.md\n---\nBody\n",
        encoding="utf-8",
    )
    out = peer_dir / "grok_out.md"
    assert _finalize_grok_verdict_and_telemetry(
        "---\nrequest_id: req-wt\nverdict: APPROVE\nsummary: OK\n---\nDone\n",
        prompt,
        out,
        1.0,
        None,
        "grok-4.7",
        "xhigh",
    )
    parsed = parse_verdict_from_md(out.read_text(encoding="utf-8"))
    assert parsed is not None and parsed.spoke_name == "ccba-agent-platform"

    wt_rel = tmp_path / "scratch" / "wt_rel"
    (wt_rel / ".md" / "peer_exchange").mkdir(parents=True)
    (wt_rel / ".git").write_text(
        "gitdir: ../../nonexistent-hub/.git/worktrees/wt_rel\n", encoding="utf-8"
    )
    assert (
        resolve_spoke_slug_from_path(wt_rel / ".md" / "peer_exchange" / "p.md") == "nonexistent-hub"
    )

    wt_bare = tmp_path / "wt_bare"
    wt_bare.mkdir()
    (wt_bare / ".git").write_text("gitdir: /srv/custom-repo.git/worktrees/wt1\n", encoding="utf-8")
    assert resolve_spoke_slug_from_path(wt_bare / "p.md", allow_ancestor_walk=True) == "custom-repo"

    sub_dir = tmp_path / "my-sub"
    sub_dir.mkdir()
    (sub_dir / ".git").write_text("gitdir: ../.git/modules/my-sub\n", encoding="utf-8")
    assert resolve_spoke_slug_from_path(sub_dir / "p.md", allow_ancestor_walk=True) == "my-sub"


def test_resolve_spoke_slug_git_file_fail_closed(tmp_path: Path) -> None:
    """Verifies v2.4 Fix A: unreadable or malformed .git file fails closed to None at boundary."""
    from ccba_harness._peer_models import resolve_spoke_slug_from_path

    parent_repo = tmp_path / "outer-repo"
    bad_wt = parent_repo / "bad_wt"
    (parent_repo / ".git").mkdir(parents=True)
    bad_wt.mkdir(parents=True)
    (bad_wt / ".git").write_bytes(b"\xff\xfeinvalid")
    assert resolve_spoke_slug_from_path(bad_wt / "p.md", allow_ancestor_walk=True) is None
    (bad_wt / ".git").write_text("not-a-gitdir-header\n", encoding="utf-8")
    assert resolve_spoke_slug_from_path(bad_wt / "p.md", allow_ancestor_walk=True) is None
    (bad_wt / ".git").write_text("gitdir:   \n", encoding="utf-8")
    assert resolve_spoke_slug_from_path(bad_wt / "p.md", allow_ancestor_walk=True) is None


def test_verdict_tags_propagation_and_empty_omission(tmp_path: Path) -> None:
    """Verifies v2.4 Fix B: non-empty prompt tags propagate; empty tags omit 'tags:' cleanly."""
    from ccba_harness.peer import _finalize_grok_verdict_and_telemetry

    peer_dir = tmp_path / "hub-repo" / ".md" / "peer_exchange"
    (tmp_path / "hub-repo" / ".git").mkdir(parents=True)
    peer_dir.mkdir(parents=True)
    tagged_prompt = peer_dir / "prompt_to_grok_tagged.md"
    tagged_prompt.write_text(
        "---\nrequest_id: req-tags\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: Tags\ntimestamp: '2026-11-11T20:00:00+07:00'\n"
        "tags: [p8-17, audit]\noutput_path: .md/peer_exchange/grok_tagged.md\n---\nBody\n",
        encoding="utf-8",
    )
    tagged_out = peer_dir / "grok_tagged.md"
    assert _finalize_grok_verdict_and_telemetry(
        "---\nrequest_id: req-tags\nverdict: APPROVE\nsummary: Tagged\n---\nBody\n",
        tagged_prompt,
        tagged_out,
        0.8,
        None,
        "grok-4.7",
        "high",
    )
    parsed = parse_verdict_from_md(tagged_out.read_text(encoding="utf-8"))
    assert parsed is not None and parsed.tags == ["p8-17", "audit"]

    empty_block = PeerVerdictBlock(
        request_id="req-empty-tags", verdict="APPROVE", tags=[], summary="S"
    )
    assert empty_block.tags is None
    assert "tags:" not in render_verdict_header(empty_block)


def _write_ttl_fixture_file(path: Path, body: str, mtime: float) -> None:
    """Helper to write a peer fixture file with deterministic mtime."""
    import os

    path.write_text(body, encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_compute_pending_queues_ttl_checkout_mtime_and_stale_dropped(tmp_path: Path) -> None:
    """Verifies v2.7 symmetric 24h TTL on both pending_grok and GROK_REQUEST (reversing v2.4 Fix C asymmetry)."""
    import datetime
    import json
    import time

    from ccba_harness.peer import compute_pending_queues, run_sync_cycle

    peer_dir = tmp_path / ".md" / "peer_exchange"
    peer_dir.mkdir(parents=True)
    now = time.time()
    fresh_iso = datetime.datetime.fromtimestamp(now - 600, tz=datetime.timezone.utc).isoformat()

    _write_ttl_fixture_file(
        peer_dir / "prompt_to_grok_old_checkout.md",
        "---\nrequest_id: req-stale\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: Old\ntimestamp: '2026-10-01T10:00:00+07:00'\n"
        "output_path: .md/peer_exchange/grok_missing.md\n---\nOld\n",
        now,
    )
    _write_ttl_fixture_file(
        peer_dir / "prompt_to_grok_fresh.md",
        f"---\nrequest_id: req-fresh\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nsubject: Fresh\ntimestamp: '{fresh_iso}'\n"
        "output_path: .md/peer_exchange/grok_fresh.md\n---\nFresh\n",
        now,
    )
    _write_ttl_fixture_file(
        peer_dir / "grok_request_antigravity_old.md",
        "---\nrequest_id: req-anti-old\nfrom_agent: grok\nto_agent: antigravity\n"
        "request_type: audit\nsubject: Keep\ntimestamp: '2026-10-01T10:00:00+07:00'\n"
        "output_path: .md/peer_exchange/anti_resp.md\n---\nKeep\n",
        now - 200_000,
    )
    _write_ttl_fixture_file(
        peer_dir / "grok_review_hist.md",
        "---\nrequest_id: req-hist\nverdict: APPROVE\nsummary: Answered long ago\n---\nBody\n",
        now - 500_000,
    )
    _write_ttl_fixture_file(
        peer_dir / "prompt_to_grok_hist.md",
        f"---\nrequest_id: req-hist\nfrom_agent: antigravity\nto_agent: grok\n"
        f"request_type: review\nsubject: Hist\ntimestamp: '{fresh_iso}'\n"
        "output_path: .md/peer_exchange/grok_review_hist.md\n---\nHist\n",
        now,
    )

    _write_ttl_fixture_file(
        peer_dir / "grok_request_antigravity_fresh.md",
        f"---\nrequest_id: req-anti-fresh\nfrom_agent: grok\nto_agent: antigravity\n"
        f"request_type: audit\nsubject: FreshAnti\ntimestamp: '{fresh_iso}'\n"
        "output_path: .md/peer_exchange/anti_fresh_resp.md\n---\nFreshAnti\n",
        now,
    )

    _, _, reg = scan_peer_exchange(peer_dir, {})
    dropped: list[str] = []
    p_anti, p_grok = compute_pending_queues(reg, now_ts=now, stale_dropped_out=dropped)
    assert p_grok == ["prompt_to_grok_fresh.md"]
    assert sorted(dropped) == [
        "grok_request_antigravity_old.md",
        "prompt_to_grok_old_checkout.md",
    ]
    assert p_anti == ["grok_request_antigravity_fresh.md"]

    run_sync_cycle(peer_dir, auto_grok=False)
    status = json.loads((peer_dir / "status.json").read_text(encoding="utf-8"))
    assert status["exchange_stats"]["stale_prompts_dropped"] == 2
    assert status["exchange_stats"]["pending_grok"] == ["prompt_to_grok_fresh.md"]
    assert status["exchange_stats"]["pending_antigravity"] == ["grok_request_antigravity_fresh.md"]


def test_invoke_grok_cli_syncs_cross_dir_output_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifies v2.4 Fix A: cross-directory -o output_file also refreshes target_out.parent status.json."""
    import json

    import ccba_harness.peer as peer_mod

    wt_peer = tmp_path / "wt_worktree" / ".md" / "peer_exchange"
    main_peer = tmp_path / "main_repo" / ".md" / "peer_exchange"
    wt_peer.mkdir(parents=True)
    main_peer.mkdir(parents=True)

    prompt = wt_peer / "prompt_to_grok_cross.md"
    prompt.write_text(
        "---\nrequest_id: req-cross\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: Cross\ntimestamp: '2026-11-11T20:00:00+07:00'\n"
        "output_path: .md/peer_exchange/grok_cross.md\n---\nBody\n",
        encoding="utf-8",
    )
    target_out = main_peer / "grok_cross.md"

    def _fake_dispatch(_p: Path, out: Path, *_a: object, **_kw: object) -> bool:
        out.write_text(
            "---\nrequest_id: req-cross\nverdict: APPROVE_PLAN\nsummary: Cross synced\n---\nOK\n",
            encoding="utf-8",
        )
        return True

    monkeypatch.setattr(peer_mod, "_dispatch_grok_candidate", _fake_dispatch)
    assert invoke_grok_cli(prompt, model="grok-4.7", output_file=target_out) is True
    assert (wt_peer / "status.json").exists()
    main_status = json.loads((main_peer / "status.json").read_text(encoding="utf-8"))
    assert main_status["peers"]["grok"]["latest_verdict"]["request_id"] == "req-cross"


def test_revise_aliases_and_readonly_prompt_directives() -> None:
    """Verify REVISE_IMPL/REVISE_CODE aliases and read-only/REJECT_PLAN prompt directives (COND-09)."""
    from ccba_harness._peer_watchdog import AUDIT_BASE_SYSTEM_PROMPT, SYNTHESIS_FALLBACK_PROMPT

    for raw_verdict in ("REVISE_IMPL", "REVISE_CODE"):
        md = (
            "---\n"
            "request_id: req-alias-001\n"
            f"verdict: {raw_verdict}\n"
            "summary: Needs fixes\n"
            "---\n"
            "Details\n"
        )
        vb = parse_verdict_from_md(md)
        assert vb is not None
        assert vb.verdict == "REVISE_PLAN"

    for prompt_text in (AUDIT_BASE_SYSTEM_PROMPT, SYNTHESIS_FALLBACK_PROMPT):
        assert "telemetry.session_id" in prompt_text
        assert "output_path" in prompt_text
    assert "REJECT_PLAN" in SYNTHESIS_FALLBACK_PROMPT


def test_sanitize_spoke_slug_lowercase_and_windows_paths(tmp_path: Path) -> None:
    """Verify spoke_name normalizes to lowercase slug across POSIX/Windows paths and fails closed."""
    from ccba_harness._peer_models import _sanitize_spoke_slug, resolve_spoke_slug_from_path

    assert _sanitize_spoke_slug("IDOP-CCBA-WAY") == "idop-ccba-way"
    assert _sanitize_spoke_slug("My_Spoke") == "my_spoke"
    assert _sanitize_spoke_slug(r"D:\dev\IDOP-CCBA-WAY\\") == "idop-ccba-way"
    assert _sanitize_spoke_slug("/home/vvc/ccba/IDOP-CCBA-WAY/") == "idop-ccba-way"

    for invalid in (None, "", "   ", r"C:\\", "C:", "///", ".."):
        assert _sanitize_spoke_slug(invalid) is None

    env = PeerPromptEnvelope(
        request_id="req-slug-001",
        from_agent="antigravity",
        to_agent="grok",
        request_type="plan",
        subject="Slug test",
        timestamp="2026-11-29T17:48:00+07:00",
        output_path=".md/peer_exchange/grok_slug.md",
        spoke_name="IDOP-CCBA-WAY",
    )
    assert env.spoke_name == "idop-ccba-way"

    vb = PeerVerdictBlock(
        request_id="req-slug-001",
        verdict="APPROVE_PLAN",
        spoke_name=r"C:\dev\My_Spoke\\",
    )
    assert vb.spoke_name == "my_spoke"

    parsed = parse_envelope_from_md(
        "---\n"
        "request_id: req-slug-002\n"
        "spoke_name: IDOP-CCBA-WAY\n"
        "request_type: plan\n"
        "subject: Slug parse\n"
        "---\nBody\n"
    )
    assert parsed is not None and parsed.spoke_name == "idop-ccba-way"

    upper_repo = tmp_path / "IDOP-CCBA-WAY"
    (upper_repo / ".git").mkdir(parents=True)
    prompt_path = upper_repo / ".md" / "peer_exchange" / "prompt_grok_slug.md"
    prompt_path.parent.mkdir(parents=True)
    assert resolve_spoke_slug_from_path(prompt_path) == "idop-ccba-way"


def test_timestamp_parsing_and_publish_stamping(tmp_path):
    """Undated prompts stay None on read; YAML dates normalize; publish_peer_message stamps UTC."""
    import datetime

    undated_direct = (
        "---\nrequest_id: req-u1\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: U1\noutput_path: grok_u1.md\n---\nBody\n"
    )
    undated_alias = "---\nauthor: antigravity\ntarget: grok\nwave: U2\n---\nBody\n"
    assert parse_envelope_from_md(undated_direct).timestamp is None
    assert (
        parse_envelope_from_md(undated_alias, prompt_path=tmp_path / "prompt_u2.md").timestamp
        is None
    )

    unquoted_yaml = (
        "---\nrequest_id: req-unq\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: Unq\ntimestamp: 2026-12-08T11:28:00+07:00\n"
        "output_path: grok_unq.md\n---\nBody\n"
    )
    assert parse_envelope_from_md(unquoted_yaml).timestamp == "2026-12-08T11:28:00+07:00"
    assert (
        PeerPromptEnvelope(
            request_id="r",
            from_agent="antigravity",
            to_agent="grok",
            request_type="review",
            subject="S",
            timestamp="   ",
            output_path="o.md",
        ).timestamp
        is None
    )
    assert PeerVerdictBlock(request_id="rv", verdict="APPROVE", timestamp="  ").timestamp is None

    pub_path = publish_peer_message(
        PeerPromptEnvelope(
            request_id="req-pub-ts",
            from_agent="antigravity",
            to_agent="grok",
            request_type="review",
            subject="Pub",
            output_path="grok_pub.md",
        ),
        "Body",
        tmp_path / "prompt_pub.md",
    )
    flush_pending_peer_triggers(timeout=2.0)
    pub_env = parse_envelope_from_md(pub_path.read_text(encoding="utf-8"))
    assert pub_env is not None and pub_env.timestamp is not None
    assert datetime.datetime.fromisoformat(pub_env.timestamp).tzinfo is not None


def test_verdict_lineage_and_gate_write_stamping(tmp_path):
    """_attach_verdict_lineage overwrites bad/missing timestamps; peer_gate stamps result.timestamp."""
    import datetime

    from ccba_harness._peer_telemetry import _attach_verdict_lineage
    from ccba_harness.peer_gate import GateCheck, GateResult, write_verdict_file

    prompt_file = tmp_path / "prompt_lin.md"
    prompt_file.write_text(
        "---\nrequest_id: req-lin\nfrom_agent: antigravity\nto_agent: grok\n"
        "request_type: review\nsubject: Lin\noutput_path: grok_lin.md\n---\nBody\n",
        encoding="utf-8",
    )
    vb = PeerVerdictBlock(request_id="req-lin", verdict="APPROVE", timestamp="2099-01-01T00:00:00Z")
    _attach_verdict_lineage(vb, prompt_file, None)
    assert vb.timestamp is not None and not vb.timestamp.startswith("2099")
    assert datetime.datetime.fromisoformat(vb.timestamp).tzinfo is not None

    gate_res = GateResult(
        gate="PASS",
        timestamp="2026-12-08T11:40:00+07:00",
        branch="main",
        checks=[
            GateCheck(
                name="pytest_suite", passed=True, exit_code=0, stdout_tail="ok", duration_ms=10
            )
        ],
    )
    gate_file = write_verdict_file(gate_res, tmp_path / "pe_gate")
    gate_parsed = parse_verdict_from_md(gate_file.read_text(encoding="utf-8"))
    assert gate_parsed is not None and gate_parsed.timestamp == "2026-12-08T11:40:00+07:00"


def test_verdict_lineage_pins_envelope_request_id_against_llm_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pins verdict.request_id to the prompt envelope (explicit or stem fallback) to block LLM drift."""
    from ccba_harness import peer as peer_mod
    from ccba_harness._peer_models import PeerVerdictTelemetry
    from ccba_harness._peer_telemetry import _attach_verdict_lineage
    from ccba_harness.door_policy import verify_post_impl_review_evidence

    monkeypatch.setattr(
        peer_mod,
        "extract_grok_session_telemetry",
        lambda **kw: PeerVerdictTelemetry(
            session_id=kw["session_id"],
            primary_model=kw["fallback_model"],
            duration_seconds=kw["duration_seconds"],
        ),
    )

    # 1. Explicit request_id in prompt overrides drifted request_id emitted by peer LLM
    explicit_dir = tmp_path / "explicit"
    explicit_dir.mkdir()
    prompt_explicit = explicit_dir / "prompt_grok_explicit.md"
    prompt_explicit.write_text(
        "---\nrequest_id: req-explicit-01\nrequest_type: review\n"
        'profile: code_review\nresume_session_id: "new"\n---\nBody\n',
        encoding="utf-8",
    )
    out_explicit = explicit_dir / "grok_explicit.md"
    ok_exp = peer_mod._finalize_grok_verdict_and_telemetry(
        stdout_text="---\nrequest_id: invented-by-llm\nverdict: APPROVE\nrisk_score: 1\nsummary: OK\n---\n# Review\n",
        prompt_path=prompt_explicit,
        output_file=out_explicit,
        duration=1.0,
        session_id="sess-explicit-01",
        candidate_model="grok-4.7",
        expected_reasoning_effort=None,
    )
    assert ok_exp is True
    parsed_exp = parse_verdict_from_md(out_explicit.read_text(encoding="utf-8"))
    assert parsed_exp is not None and parsed_exp.request_id == "req-explicit-01"

    # 2. Omitted request_id (stem fallback) pins verdict and satisfies door_policy end-to-end
    stem_dir = tmp_path / "stem_fallback"
    stem_dir.mkdir()
    prompt_stem = stem_dir / "prompt_grok_review_waiver.md"
    prompt_stem.write_text(
        '---\nrequest_type: review\nprofile: code_review\nresume_session_id: "new"\n---\nBody\n',
        encoding="utf-8",
    )
    out_stem = stem_dir / "grok_review_waiver.md"
    ok_stem = peer_mod._finalize_grok_verdict_and_telemetry(
        stdout_text="---\nrequest_id: branch@deadbeef\nverdict: APPROVE\nrisk_score: 1\nsummary: OK\n---\n# Review\n",
        prompt_path=prompt_stem,
        output_file=out_stem,
        duration=1.0,
        session_id="sess-stem-01",
        candidate_model="grok-4.7",
        expected_reasoning_effort=None,
    )
    assert ok_stem is True
    parsed_stem = parse_verdict_from_md(out_stem.read_text(encoding="utf-8"))
    assert parsed_stem is not None and parsed_stem.request_id == "prompt_grok_review_waiver"
    evidence = verify_post_impl_review_evidence(stem_dir)
    assert evidence["valid"] is True
    assert evidence["matched_file"] == "grok_review_waiver.md"
    assert evidence["request_id"] == "prompt_grok_review_waiver"

    # 3. Prompt without YAML frontmatter (envelope is None) preserves raw verdict.request_id
    raw_prompt = tmp_path / "plain_prompt.md"
    raw_prompt.write_text("Just review this\n", encoding="utf-8")
    vb_raw = PeerVerdictBlock(request_id="peer-raw", verdict="APPROVE")
    _attach_verdict_lineage(vb_raw, raw_prompt, None)
    assert vb_raw.request_id == "peer-raw"


def test_prepare_effective_prompt_file_and_execute_candidate_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify ephemeral [TURN BUDGET] prompt injection, static system prompt, and finally cleanup."""
    from ccba_harness import peer as peer_mod
    from ccba_harness._peer_profiles import AUDIT_BASE_SYSTEM_PROMPT
    from ccba_harness._peer_watchdog import prepare_effective_prompt_file

    prompt = tmp_path / "prompt_grok_budget.md"
    prompt.write_text("---\nrequest_id: req-b\n---\n\nCheck diff.\n", encoding="utf-8")

    # Disabled / agentic / low-turn paths skip trailer
    assert prepare_effective_prompt_file(
        prompt, {"tools": [], "system_prompt": AUDIT_BASE_SYSTEM_PROMPT, "max_turns": 8}
    ) == (prompt, None)
    assert prepare_effective_prompt_file(
        prompt, {"tools": ["read_file"], "system_prompt": None, "max_turns": 8}
    ) == (prompt, None)
    assert prepare_effective_prompt_file(
        prompt, {"tools": ["read_file"], "system_prompt": AUDIT_BASE_SYSTEM_PROMPT, "max_turns": 2}
    ) == (prompt, None)

    seen: list[tuple[Path, str, Path]] = []

    def fake_attempt(cmd, orig_prompt, *_a, **_kw):
        p_idx = cmd.index("--prompt-file") + 1
        eff = Path(cmd[p_idx])
        seen.append((eff, eff.read_text(encoding="utf-8"), orig_prompt))
        assert cmd[cmd.index("--system-prompt-override") + 1] == AUDIT_BASE_SYSTEM_PROMPT
        raise RuntimeError("boom")

    monkeypatch.setattr(peer_mod, "_run_single_grok_attempt", fake_attempt)
    opts = {
        "tools": ["read_file", "grep", "list_dir"],
        "system_prompt": AUDIT_BASE_SYSTEM_PROMPT,
        "max_turns": 8,
        "timeout": 120.0,
        "reasoning_effort": "high",
    }
    with pytest.raises(RuntimeError, match="boom"):
        peer_mod._execute_candidate_once(
            prompt,
            tmp_path / "out.md",
            "grok-4.7",
            opts,
            False,
            "sid-1",
            diag_out=None,
            is_fallback=False,
        )
    assert len(seen) == 1
    assert seen[0][0] != prompt and seen[0][2] == prompt
    assert "[TURN BUDGET]" in seen[0][1] and "<= 15 total tool calls" in seen[0][1]
    assert not seen[0][0].exists()


def test_prepare_effective_prompt_file_unlinks_temp_on_write_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify temp prompt file is unlinked if fdopen/write fails."""
    import os as os_mod
    import tempfile

    from ccba_harness._peer_profiles import AUDIT_BASE_SYSTEM_PROMPT
    from ccba_harness._peer_watchdog import prepare_effective_prompt_file

    prompt = tmp_path / "prompt_grok_err.md"
    prompt.write_text("---\nrequest_id: req-e\n---\n\nBody\n", encoding="utf-8")
    created_tmp = tmp_path / "grok_budget_leak.md"

    def fake_mkstemp(prefix: str = "", suffix: str = ""):
        fd = os_mod.open(created_tmp, os_mod.O_RDWR | os_mod.O_CREAT, 0o600)
        return fd, str(created_tmp)

    def fail_fdopen(fd: int, *_args, **_kw):
        os_mod.close(fd)
        raise OSError("disk full")

    monkeypatch.setattr(tempfile, "mkstemp", fake_mkstemp)
    monkeypatch.setattr(os_mod, "fdopen", fail_fdopen)
    with pytest.raises(OSError, match="disk full"):
        prepare_effective_prompt_file(
            prompt,
            {"tools": ["read_file"], "system_prompt": AUDIT_BASE_SYSTEM_PROMPT, "max_turns": 8},
        )
    assert not created_tmp.exists()
