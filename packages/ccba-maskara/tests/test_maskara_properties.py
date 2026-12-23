"""Hypothesis Property-Based Tests for `ccba-maskara` invariants (Wave 3B-2 / #1124)."""

from __future__ import annotations

import os
import stat
import sys
import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ccba_maskara import (
    MaskaraScanner,
    apply_raw_redactions,
    backup_and_write,
    redact_secrets_and_pii,
)

pytestmark = [pytest.mark.fast, pytest.mark.unit]

_RAND_TAIL = st.text(
    alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-",
    min_size=24,
    max_size=36,
)
_SAFE_PAD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz ", min_size=1, max_size=12)
_BAD_BYTES = st.lists(st.integers(min_value=128, max_value=255), min_size=1, max_size=6).map(bytes)


@given(bad_prefix=_BAD_BYTES, rand_tail=_RAND_TAIL)
def test_scan_file_preserves_byte_offsets_with_invalid_utf8(
    bad_prefix: bytes, rand_tail: str
) -> None:
    """3B-MSK-1: Invalid UTF-8 bytes before a secret must not shift byte offsets or crash."""
    scanner = MaskaraScanner()
    sample_key = "sk-" + "ant-" + rand_tail
    raw = bad_prefix + b" key=" + sample_key.encode("ascii") + b"\n"
    with tempfile.TemporaryDirectory() as tmp_dir:
        target = Path(tmp_dir) / "session.log"
        target.write_bytes(raw)
        findings, scanned, skipped = scanner.scan_file("custom", target)
    assert scanned == 1 and skipped == 0
    assert len(findings) == 1
    rewritten, count = apply_raw_redactions(raw, findings)
    assert count == 1
    assert sample_key.encode("ascii") not in rewritten
    assert rewritten.startswith(bad_prefix)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX mode bits only")
def test_backup_and_write_enforces_0700_0600_and_preserves_target_mode(tmp_path: Path) -> None:
    """3B-MSK-2: Backup dir is 0o700, .bak and registry.json are 0o600, target keeps st_mode."""
    label = "TOK" + "EN="
    orig_bytes = (label + "rawval12345678\n").encode("ascii")
    redacted_bytes = (label + "[MASKARA_REDACTED:env-secret]\n").encode("ascii")
    target = tmp_path / "sample.env"
    target.write_bytes(orig_bytes)
    target.chmod(0o600)
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir(mode=0o775)

    bak_path = Path(
        backup_and_write(
            target,
            orig_bytes,
            redacted_bytes,
            backup_dir=backup_dir,
        )
    )
    assert stat.S_IMODE(backup_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(bak_path.stat().st_mode) == 0o600
    assert stat.S_IMODE((backup_dir / "registry.json").stat().st_mode) == 0o600
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


@given(rand_val=_RAND_TAIL)
def test_leading_bracket_value_never_bypasses_env_secret_scan(rand_val: str) -> None:
    """3B-MSK-3: Bare `[` prefix no longer suppresses `env-secret` detection (#1105)."""
    scanner = MaskaraScanner()
    line = "API_" + "SECRET=[" + rand_val + "]"
    findings = scanner.scan_text(line)
    assert findings, f"Missed bracket-prefixed secret: {line}"
    redacted = scanner.redact_text(line)
    assert rand_val not in redacted


@given(
    pad=_SAFE_PAD,
    env_pad=st.text(alphabet="ABCDEF0123456789", min_size=10, max_size=16),
    body_b64=st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/=", min_size=24, max_size=48),
)
def test_overlapping_pem_key_after_env_secret_is_fully_redacted(
    pad: str, env_pad: str, body_b64: str
) -> None:
    """3B-MSK-4: Covering-span union prevents shorter env-secret from exposing RSA key body."""
    scanner = MaskaraScanner()
    pem_head = "-----BEGIN " + "RSA PRIVATE KEY-----"
    pem_tail = "-----END " + "RSA PRIVATE KEY-----"
    pem = f"{pem_head}\n{body_b64}\n{pem_tail}"
    text = pad + "API_" + "KEY=" + env_pad + pem + "\n"
    redacted = scanner.redact_text(text)
    assert body_b64 not in redacted
    assert "BEGIN RSA PRIVATE KEY" not in redacted
    assert "END RSA PRIVATE KEY" not in redacted
    assert "[MASKARA_REDACTED:private-key]" in redacted


def test_install_guardrails_is_idempotent_with_markdown_sentinel(tmp_path: Path) -> None:
    """3B-MSK-4: Second `install_guardrails` run does not duplicate `# Maskara Privacy Guardrails`."""
    scanner = MaskaraScanner(project_root=tmp_path)
    doc = tmp_path / "CLAUDE.md"
    plans = scanner._build_guardrail_plans("claude", tmp_path)
    assert plans[0]["content"].startswith("# Maskara Privacy Guardrails")
    doc.write_text("# Existing\n", encoding="utf-8")
    from unittest.mock import patch

    with patch.object(scanner, "get_default_roots", return_value=[tmp_path]):
        scanner.install_guardrails("claude")
        first = doc.read_text(encoding="utf-8")
        scanner.install_guardrails("claude")
        second = doc.read_text(encoding="utf-8")
    assert first.count("# Maskara Privacy Guardrails") == 1
    assert second == first


@given(dialect=st.sampled_from(["maskara", "bracket_suffix", "bracket_prefix"]))
def test_explicit_three_dialect_pii_contract_matrix(dialect: str) -> None:
    """Q3 Explicit PBT Invariant: preserve intentional 3-dialect PII redaction contract."""
    sample = (
        "Email user@example.vn Phone +84912345678 CCCD 001090123456 CMND 123456789 IP 100.64.1.2"
    )
    out = redact_secrets_and_pii(sample, dialect=dialect)  # type: ignore[arg-type]
    # Idempotency check across all 3 dialects
    assert redact_secrets_and_pii(out, dialect=dialect) == out  # type: ignore[arg-type]
    assert "user@example.vn" not in out
    assert "+84912345678" not in out
    if dialect == "maskara":
        assert "001090123456" not in out and "123456789" not in out and "100.64.1.2" not in out
    elif dialect == "bracket_suffix":
        assert "001090123456" in out and "123456789" in out and "100.64.1.2" not in out
    else:
        assert "001090123456" not in out and "123456789" not in out and "100.64.1.2" in out


def test_backup_and_write_quarantines_bad_registry_and_rejects_symlinks(tmp_path: Path) -> None:
    """COND-BAK-MODE / COND-REGISTRY / COND-PATH-ENCODE hardening regressions."""
    import json

    backup_dir = tmp_path / "backups"
    backup_dir.mkdir(mode=0o700)
    reg = backup_dir / "registry.json"

    seen_quarantined = 0
    for bad_payload in (b"{corrupt", b'["not-a-dict"]', b"\xff\xfe\x00"):
        reg.write_bytes(bad_payload)
        target = tmp_path / "cfg.env"
        target.write_bytes(b"old\n")
        backup_and_write(target, b"old\n", b"new\n", backup_dir=backup_dir)
        quarantined = list(backup_dir.glob("registry.json.corrupt.*"))
        assert len(quarantined) == seen_quarantined + 1
        seen_quarantined = len(quarantined)
        assert isinstance(json.loads(reg.read_text(encoding="utf-8")), dict)

    if sys.platform != "win32":
        real_bak_dir = tmp_path / "victim_dir"
        real_bak_dir.mkdir(mode=0o755)
        symlink_bak_dir = tmp_path / "symlink_backups"
        symlink_bak_dir.symlink_to(real_bak_dir)
        cfg_dir = tmp_path / "cfg_dir.env"
        cfg_dir.write_bytes(b"old\n")
        with pytest.raises(OSError, match="symlink"):
            backup_and_write(cfg_dir, b"old\n", b"new\n", backup_dir=symlink_bak_dir)
        assert stat.S_IMODE(real_bak_dir.stat().st_mode) == 0o755
        assert list(real_bak_dir.iterdir()) == []

        real_dst = tmp_path / "victim.txt"
        real_dst.write_bytes(b"untouched")
        symlink_tmp = tmp_path / "cfg2.env.maskara-temp"
        symlink_tmp.symlink_to(real_dst)
        cfg2 = tmp_path / "cfg2.env"
        cfg2.write_bytes(b"old\n")
        with pytest.raises(OSError, match="symlink"):
            backup_and_write(cfg2, b"old\n", b"new\n", backup_dir=backup_dir)
        assert real_dst.read_bytes() == b"untouched"

        surrogate_file = tmp_path / os.fsdecode(b"bad_\xff_name.env")
        surrogate_file.write_bytes(b"old\n")
        bp = backup_and_write(surrogate_file, b"old\n", b"new\n", backup_dir=backup_dir)
        assert Path(bp).is_file()
