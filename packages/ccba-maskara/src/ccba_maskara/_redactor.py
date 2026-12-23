"""Byte-level redaction, backup management, and file rewriting logic for Maskara."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

BACKUP_DIR = Path(".md/scratch/backups")
_SEVERITY_RANK: dict[str, int] = {"critical": 4, "high": 3, "medium": 2, "low": 1}


def _harden_mode(target: Path, mode: int) -> None:
    """Apply strict POSIX permissions; no-op on win32 where ACLs govern access."""
    if sys.platform != "win32":
        os.chmod(target, mode)


def _merge_byte_spans(
    original_len: int, findings: list[dict[str, Any]]
) -> list[tuple[int, int, int, bytes]]:
    """Filter valid byte spans and union overlaps using `(greatest_end, severity)` priority."""
    valid: list[tuple[int, int, int, bytes]] = []
    for f in findings:
        start = int(f.get("byte_start", f["start"]))
        end = int(f.get("byte_end", f["end"]))
        if start < 0 or end > original_len or start >= end:
            continue
        rank = _SEVERITY_RANK.get(str(f.get("severity", "")), 0)
        valid.append((start, end, rank, str(f["redaction"]).encode("utf-8")))
    valid.sort(key=lambda item: (item[0], -item[1], -item[2]))

    merged: list[tuple[int, int, int, bytes]] = []
    for start, end, rank, repl in valid:
        if merged and start < merged[-1][1]:
            cur_s, cur_e, cur_r, cur_repl = merged[-1]
            win_repl = repl if (end, rank) > (cur_e, cur_r) else cur_repl
            win_rank = rank if (end, rank) > (cur_e, cur_r) else cur_r
            merged[-1] = (min(cur_s, start), max(cur_e, end), win_rank, win_repl)
        else:
            merged.append((start, end, rank, repl))
    return merged


def apply_raw_redactions(original: bytes, findings: list[dict[str, Any]]) -> tuple[bytes, int]:
    """Substitute merged secret byte spans with redaction tokens in bytearray."""
    rewritten = bytearray(original)
    merged = _merge_byte_spans(len(original), findings)
    for start, end, _rank, replacement in reversed(merged):
        rewritten[start:end] = replacement
    return bytes(rewritten), len(merged)


def backup_and_write(
    path: Path, original: bytes, rewritten: bytes, backup_dir: Path = BACKUP_DIR
) -> str:
    """Save backup with strict POSIX permissions (0700/0600) and atomically replace target."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    _harden_mode(backup_dir, 0o700)
    abs_path_str = str(path.resolve())
    hash_id = hashlib.sha256(abs_path_str.encode("utf-8")).hexdigest()[:12]
    backup_filename = f"{path.name}.{hash_id}.bak"
    backup_path = backup_dir / backup_filename

    registry_file = backup_dir / "registry.json"
    registry: dict[str, str] = {}
    if registry_file.exists():
        try:
            registry = json.loads(registry_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass

    registry[backup_filename] = abs_path_str
    registry_file.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    _harden_mode(registry_file, 0o600)

    backup_path.write_bytes(original)
    _harden_mode(backup_path, 0o600)

    orig_mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    temp_path = path.with_name(f"{path.name}.maskara-temp")
    temp_path.write_bytes(rewritten)
    if orig_mode is not None:
        _harden_mode(temp_path, orig_mode)
    if sys.platform == "win32" and path.exists():
        os.chmod(path, stat.S_IWRITE)
    temp_path.replace(path)
    return str(backup_path)


def redact_findings(scan_result: dict[str, Any], backup_dir: Path = BACKUP_DIR) -> dict[str, Any]:
    """Execute redaction on findings grouped by file."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for f in scan_result.get("findings", []):
        grouped.setdefault(f["file"], []).append(f)

    files_summary = []
    total_replaced = 0
    total_skipped = 0

    for file_str, findings in grouped.items():
        path = Path(file_str)
        if not path.exists() or path.is_symlink():
            total_skipped += 1
            continue

        try:
            original = path.read_bytes()
            rewritten, replaced = apply_raw_redactions(original, findings)

            if replaced == 0 or original == rewritten:
                total_skipped += 1
                continue

            backup_path = backup_and_write(path, original, rewritten, backup_dir)
            total_replaced += replaced
            files_summary.append(
                {
                    "file": file_str,
                    "replaced": replaced,
                    "backup": backup_path,
                }
            )
        except OSError:
            total_skipped += 1

    return {
        "files_redacted": len(files_summary),
        "total_replaced": total_replaced,
        "total_skipped": total_skipped,
        "details": files_summary,
    }
