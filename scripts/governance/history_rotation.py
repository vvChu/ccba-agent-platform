"""history_rotation.py - Crash-safe Archive Rotation for session_learnings_history.md.

Moves oldest top-level ``## `` entries verbatim to frozen archive files when the hot
history file exceeds a byte threshold, maintaining a single-line index pointer,
duplicate-heading checks across hot + frozen archives, and zero-data-loss verification.
"""

from __future__ import annotations

import datetime
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ROTATE_THRESHOLD_KB = 200.0
DEFAULT_KEEP_RECENT = 20
FROZEN_ARCHIVE_PREFIX = "session_learnings_history_archive_"
ROTATED_INDEX_PREFIX = "> **Kho lưu trữ đóng băng (Rotated Archives):**"

_FENCE_OPEN_RE = re.compile(r"^([`~]{3,})")
_NUMBERED_HEADING_RE = re.compile(r"^##\s+(\d+)\.")
_ISO_DATE_RE = re.compile(r"\b(20\d{2})-(\d{2})-\d{2}\b")
_DMY_DATE_RE = re.compile(r"\b\d{1,2}/(\d{2})/(20\d{2})\b")


@dataclass(frozen=True)
class HistoryEntry:
    """Single top-level ``## `` entry preserving its exact raw text block."""

    heading: str
    block: str


def _read_preserve_eol(path: Path) -> tuple[str, str]:
    """Read UTF-8 text without newline translation and detect dominant line ending."""
    with path.open("r", encoding="utf-8", newline="") as fh:
        content = fh.read()
    return content, ("\r\n" if "\r\n" in content else "\n")


def _atomic_write_text(path: Path, text: str) -> None:
    """Atomically write UTF-8 text preserving exact line endings via same-dir temp file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as fh:
            fh.write(text)
            tmp_path = Path(fh.name)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def split_history_entries(norm_text: str) -> tuple[str, list[HistoryEntry]]:
    """Split normalized LF text into (preamble, HistoryEntry list) outside code fences."""
    lines = norm_text.splitlines(keepends=True)
    starts: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        fence_m = _FENCE_OPEN_RE.match(stripped)
        if fence_m:
            marker = fence_m.group(1)
            if not in_fence:
                in_fence, fence_char, fence_len = True, marker[0], len(marker)
            elif (
                marker[0] == fence_char
                and len(marker) >= fence_len
                and stripped[len(marker) :].strip() == ""
            ):
                in_fence = False
            continue
        if not in_fence and line.startswith("## "):
            starts.append((idx, line.strip()))

    if not starts:
        return norm_text, []

    preamble = "".join(lines[: starts[0][0]])
    entries: list[HistoryEntry] = []
    for pos, (start_idx, heading) in enumerate(starts):
        end_idx = starts[pos + 1][0] if pos + 1 < len(starts) else len(lines)
        entries.append(HistoryEntry(heading=heading, block="".join(lines[start_idx:end_idx])))
    return preamble, entries


def collect_archived_history_headings(archive_dir: Path) -> dict[str, str]:
    """Return mapping of ``heading -> frozen_filename`` across all rotated archives."""
    if not archive_dir.is_dir():
        return {}
    headings: dict[str, str] = {}
    for arch_file in sorted(archive_dir.glob(f"{FROZEN_ARCHIVE_PREFIX}*.md"), key=lambda p: p.name):
        if not arch_file.is_file():
            continue
        raw, _ = _read_preserve_eol(arch_file)
        _, entries = split_history_entries(raw.replace("\r\n", "\n"))
        for entry in entries:
            headings.setdefault(entry.heading, arch_file.name)
    return headings


def _derive_archive_stem(archived_entries: list[HistoryEntry]) -> tuple[str, str]:
    """Derive deterministic frozen archive filename stem and human-readable label."""
    first_m = _NUMBERED_HEADING_RE.match(archived_entries[0].heading)
    last_m = _NUMBERED_HEADING_RE.match(archived_entries[-1].heading)
    if first_m and last_m:
        start_n, end_n = int(first_m.group(1)), int(last_m.group(1))
        if start_n <= end_n:
            return (
                f"{FROZEN_ARCHIVE_PREFIX}entries_{start_n:03d}_{end_n:03d}",
                f"Entries {start_n}..{end_n}",
            )

    dates: list[tuple[int, int]] = []
    for entry in archived_entries:
        for yr_s, mo_s in _ISO_DATE_RE.findall(entry.heading):
            mo = int(mo_s)
            if 1 <= mo <= 12:
                dates.append((int(yr_s), mo))
        for mo_s, yr_s in _DMY_DATE_RE.findall(entry.heading):
            mo = int(mo_s)
            if 1 <= mo <= 12:
                dates.append((int(yr_s), mo))

    if dates:
        year, month = max(dates)
    else:
        today = datetime.date.today()
        year, month = today.year, today.month
    quarter = (month - 1) // 3 + 1
    return f"{FROZEN_ARCHIVE_PREFIX}{year}_Q{quarter}", f"{year}-Q{quarter}"


def _allocate_archive_path(archive_dir: Path, stem: str) -> Path | None:
    """Allocate a non-colliding frozen archive path without overwriting existing files."""
    primary = archive_dir / f"{stem}.md"
    if not primary.exists():
        return primary
    for part in range(2, 100):
        candidate = archive_dir / f"{stem}_p{part:02d}.md"
        if not candidate.exists():
            return candidate
    return None


def _update_preamble_index(preamble: str, archive_filename: str, archived_count: int) -> str:
    """Insert or append a single-line archive pointer inside the hot history preamble."""
    entry_link = f"[{archive_filename}]({archive_filename}) ({archived_count} mục)"
    lines = preamble.splitlines(keepends=True)
    for idx, line in enumerate(lines):
        if line.startswith(ROTATED_INDEX_PREFIX):
            if archive_filename in line:
                return preamble
            eol = "\n" if line.endswith("\n") else ""
            lines[idx] = f"{line.rstrip(chr(10))} | {entry_link}{eol}"
            return "".join(lines)

    pointer_line = f"{ROTATED_INDEX_PREFIX} {entry_link}\n"
    for idx, line in enumerate(lines):
        if line.strip() == "---":
            prefix = "".join(lines[:idx])
            if prefix and not prefix.endswith("\n\n"):
                prefix = prefix.rstrip("\n") + "\n\n"
            return prefix + pointer_line + "\n" + "".join(lines[idx:])
    sep = "\n" if preamble and not preamble.endswith("\n") else ""
    return f"{preamble}{sep}{pointer_line}"


def _build_frozen_archive_text(label: str, archived_entries: list[HistoryEntry]) -> str:
    """Format frozen archive document while preserving every archived entry verbatim."""
    header = (
        f"# Session Learnings History — Frozen Archive ({label})\n\n"
        f"> **Trạng thái:** Đóng băng nguyên bản (Read-Only Archive) | "
        f"**Số mục:** {len(archived_entries)} | "
        f"**Nguồn:** [session_learnings_history.md](session_learnings_history.md)\n\n"
        "---\n\n"
    )
    body = "".join(entry.block for entry in archived_entries).rstrip("\n") + "\n"
    return header + body


def _verify_zero_data_loss(
    all_entries: list[HistoryEntry], frozen_norm: str, hot_norm: str
) -> str | None:
    """Verify exact entry count, heading sequence, and body parity across frozen and hot outputs."""
    _, parsed_frozen = split_history_entries(frozen_norm)
    _, parsed_hot = split_history_entries(hot_norm)
    combined = parsed_frozen + parsed_hot
    if len(combined) != len(all_entries):
        return (
            f"Entry count mismatch: before={len(all_entries)} vs "
            f"archived={len(parsed_frozen)} + kept={len(parsed_hot)}."
        )
    if [e.heading for e in combined] != [e.heading for e in all_entries]:
        return "Heading sequence mismatch after split verification."
    if [e.block.rstrip("\n") for e in combined] != [e.block.rstrip("\n") for e in all_entries]:
        return "Entry body parity mismatch after split verification."
    return None


def _validate_rotation_preconditions(
    history_path: Path, threshold_kb: float, keep_recent: int
) -> tuple[bool, int]:
    """Validate flags, file existence, and size threshold; return (should_rotate, exit_code)."""
    if threshold_kb <= 0 or keep_recent < 1:
        print(
            "[Error] --rotate-threshold-kb must be > 0 and --keep-recent must be >= 1.",
            file=sys.stderr,
        )
        return False, 1
    if not history_path.is_file():
        print(f"[Error] History file not found: {history_path}", file=sys.stderr)
        return False, 1

    raw_bytes = history_path.stat().st_size
    kb = round(raw_bytes / 1024, 2)
    if raw_bytes <= int(round(threshold_kb * 1024)):
        print(
            f"[OK] History file {history_path.name} ({kb} KB) <= {threshold_kb} KB threshold; no rotation needed."
        )
        return False, 0
    return True, 0


def _check_rotation_duplicates(
    entries: list[HistoryEntry], to_archive: list[HistoryEntry], archive_dir: Path
) -> str | None:
    """Check for duplicate headings within hot history or against existing frozen archives."""
    seen: set[str] = set()
    for entry in entries:
        if entry.heading in seen:
            return f"Duplicate heading inside history file: {entry.heading}"
        seen.add(entry.heading)

    archived_map = collect_archived_history_headings(archive_dir)
    for entry in entries:
        if entry.heading in archived_map:
            return (
                f"Duplicate heading already exists in frozen archive "
                f"{archived_map[entry.heading]}: {entry.heading}"
            )
    return None


def _write_rotation_outputs(
    history_path: Path,
    frozen_path: Path,
    frozen_norm: str,
    hot_norm: str,
    eol: str,
    stats: tuple[int, int, float],
) -> int:
    """Persist frozen archive first, verify non-empty, then atomically replace hot history."""
    archived_count, kept_count, proj_kb = stats
    _atomic_write_text(frozen_path, frozen_norm.replace("\n", eol))
    if not frozen_path.is_file() or frozen_path.stat().st_size == 0:
        print(f"[Error] Frozen archive verification failed: {frozen_path}", file=sys.stderr)
        return 1
    _atomic_write_text(history_path, hot_norm.replace("\n", eol))
    print(
        f"[OK] Rotated {archived_count} entries -> {frozen_path.name}; "
        f"kept {kept_count} entries in {history_path.name} ({proj_kb} KB)."
    )
    return 0


def _prepare_rotation_plan(
    history_path: Path, threshold_kb: float, keep_recent: int
) -> tuple[str, Path, str, str, list[HistoryEntry], list[HistoryEntry], float] | int:
    """Parse history, enforce fail-closed guards, and build verified frozen/hot payloads."""
    raw_text, eol = _read_preserve_eol(history_path)
    preamble, entries = split_history_entries(raw_text.replace("\r\n", "\n"))
    if len(entries) <= keep_recent:
        kb = round(history_path.stat().st_size / 1024, 2)
        print(
            f"[Error] History exceeds threshold ({kb} KB > {threshold_kb} KB) but only has "
            f"{len(entries)} entries (<= --keep-recent {keep_recent}); pass a smaller --keep-recent.",
            file=sys.stderr,
        )
        return 1

    to_archive, to_keep = entries[:-keep_recent], entries[-keep_recent:]
    if dup_err := _check_rotation_duplicates(entries, to_archive, history_path.parent):
        print(f"[Error] {dup_err}", file=sys.stderr)
        return 1

    stem, label = _derive_archive_stem(to_archive)
    frozen_path = _allocate_archive_path(history_path.parent, stem)
    if frozen_path is None:
        print(f"[Error] Exhausted archive collision slots for stem '{stem}'.", file=sys.stderr)
        return 1

    frozen_norm = _build_frozen_archive_text(label, to_archive)
    hot_norm = (
        _update_preamble_index(preamble, frozen_path.name, len(to_archive))
        + "".join(entry.block for entry in to_keep).rstrip("\n")
        + "\n"
    )
    if loss_err := _verify_zero_data_loss(entries, frozen_norm, hot_norm):
        print(f"[Error] Zero-Data-Loss verification failed: {loss_err}", file=sys.stderr)
        return 1

    proj_kb = round(len(hot_norm.replace("\n", eol).encode("utf-8")) / 1024, 2)
    return eol, frozen_path, frozen_norm, hot_norm, to_archive, to_keep, proj_kb


def run_rotate_history(
    history_path: Path,
    *,
    threshold_kb: float = DEFAULT_ROTATE_THRESHOLD_KB,
    keep_recent: int = DEFAULT_KEEP_RECENT,
    dry_run: bool = False,
) -> int:
    """Rotate oldest history entries verbatim to a frozen archive file safely."""
    should_rotate, pre_rc = _validate_rotation_preconditions(
        history_path, threshold_kb, keep_recent
    )
    if not should_rotate:
        return pre_rc

    plan = _prepare_rotation_plan(history_path, threshold_kb, keep_recent)
    if isinstance(plan, int):
        return plan

    eol, frozen_path, frozen_norm, hot_norm, to_archive, to_keep, proj_kb = plan
    if dry_run:
        old_kb = round(history_path.stat().st_size / 1024, 2)
        total = len(to_archive) + len(to_keep)
        print(
            f"[DRY-RUN] Would rotate {len(to_archive)}/{total} entries "
            f"({old_kb} KB -> ~{proj_kb} KB) into {frozen_path.name}; keeping {len(to_keep)} entries."
        )
        return 0
    return _write_rotation_outputs(
        history_path,
        frozen_path,
        frozen_norm,
        hot_norm,
        eol,
        (len(to_archive), len(to_keep), proj_kb),
    )


def run_append_entry(entry_target: str, text_file: Path, target_path: Path) -> int:
    """Append to session_learnings_history.md or prepend newest-first into log.md safely."""
    if not text_file.is_file():
        print(f"[Error] --text-file not found: {text_file}", file=sys.stderr)
        return 1
    entry_norm = text_file.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
    if not entry_norm or not entry_norm.splitlines()[0].startswith("## "):
        print(
            "[Error] Entry --text-file must start with a '## ' markdown heading.",
            file=sys.stderr,
        )
        return 1
    heading = entry_norm.splitlines()[0].strip()
    if entry_target == "history":
        archived = collect_archived_history_headings(target_path.parent)
        if heading in archived:
            print(
                f"[Error] Duplicate heading already exists in frozen archive {archived[heading]}: {heading}",
                file=sys.stderr,
            )
            return 1
    if target_path.is_file():
        src, eol = _read_preserve_eol(target_path)
        norm = src.replace("\r\n", "\n")
        if any(ln.strip() == heading for ln in norm.splitlines()):
            print(
                f"[Error] Duplicate heading already exists in {target_path.name}: {heading}",
                file=sys.stderr,
            )
            return 1
    else:
        norm, eol = "", "\n"

    if entry_target == "log":
        anchor = re.search(r"(?m)^## \[\d{4}-\d{2}-\d{2}\]", norm)
        if anchor is not None:
            updated = norm[: anchor.start()] + entry_norm + "\n\n" + norm[anchor.start() :]
        else:
            updated = (norm.rstrip("\n") + "\n\n" if norm.strip() else "") + entry_norm + "\n"
    else:
        updated = (norm.rstrip("\n") + "\n\n" if norm.strip() else "") + entry_norm + "\n"

    _atomic_write_text(target_path, (updated.rstrip("\n") + "\n").replace("\n", eol))
    print(f"[OK] Recorded entry '{heading}' into {target_path.name}.")
    return 0
