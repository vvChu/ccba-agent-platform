"""test_compact_session_learnings.py - Test suite for Session Learnings Compaction Engine.

Verifies:
1. Metric calculations, size checks, and exit codes.
2. Tiered memory model: Active working memory <= 10 KB, historical archive intact.
3. Invariant preservation across all platform domains (ADRs, Decrees, Commandments).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from scripts.governance.compact_session_learnings import (
    COMPACTED_WORKING_MEMORY_TEMPLATE,
    DEFAULT_ARCHIVE_DIR,
    DEFAULT_FILE,
    DEFAULT_MAX_SIZE_KB,
    DEFAULT_SPOKE_MAX_LINES,
    REQUIRED_INVARIANTS,
    SOFT_TARGET_SIZE_KB,
    SPOKE_COMPACTED_TEMPLATE,
    SPOKE_REQUIRED_INVARIANTS,
    backup_to_archive,
    find_dropped_rules,
    get_file_metrics,
    run_check,
    run_compact,
    verify_invariants,
)
from scripts.governance.compact_session_learnings import (
    main as compact_main,
)


def test_stats_calculation(tmp_path: Path) -> None:
    """Verify that file metrics and token estimation work correctly."""
    dummy_file = tmp_path / "dummy.md"
    content = "Hello world\nSecond line\n"
    dummy_file.write_text(content, encoding="utf-8")

    metrics = get_file_metrics(dummy_file)
    assert metrics["exists"] is True
    assert metrics["bytes"] == dummy_file.stat().st_size
    assert metrics["lines"] == 2
    assert int(metrics["tokens"]) > 0
    assert metrics["valid"] is True


def test_check_flag_gate_pass_and_fail(tmp_path: Path) -> None:
    """Verify run_check returns 0 for compliant files and 1 for violations."""
    dummy_file = tmp_path / "test.md"

    # 1. Missing file
    non_existent = tmp_path / "missing.md"
    assert run_check(non_existent, 10.0) == 1

    # 2. Large file exceeding budget
    large_content = "X" * 15_000
    dummy_file.write_text(large_content, encoding="utf-8")
    assert run_check(dummy_file, 10.0) == 1

    # 3. Small file but missing invariants
    small_content = "Small content without required invariants."
    dummy_file.write_text(small_content, encoding="utf-8")
    assert run_check(dummy_file, 10.0) == 1

    # 4. Compliant file with all invariants
    valid_content = " ".join(REQUIRED_INVARIANTS) + "\nCompliant content."
    dummy_file.write_text(valid_content, encoding="utf-8")
    assert run_check(dummy_file, 10.0) == 0

    # 5. Dual-tier: Warning when exceeding soft target but within hard ceiling
    soft_warn_content = ("X" * 11_000) + "\n" + " ".join(REQUIRED_INVARIANTS)
    dummy_file.write_text(soft_warn_content, encoding="utf-8")
    assert run_check(dummy_file, max_size_kb=15.0, soft_target_kb=10.0) == 0

    # 6. Dual-tier: Hard failure when exceeding hard ceiling
    hard_fail_content = ("X" * 16_000) + "\n" + " ".join(REQUIRED_INVARIANTS)
    dummy_file.write_text(hard_fail_content, encoding="utf-8")
    assert run_check(dummy_file, max_size_kb=15.0, soft_target_kb=10.0) == 1


def test_archive_creation_and_integrity(tmp_path: Path) -> None:
    """Verify backup_to_archive preserves identical byte content."""
    source_file = tmp_path / "source.md"
    archive_dir = tmp_path / "archive"
    original_content = "# Original Session Learnings Content\nLine 2\n"
    source_file.write_text(original_content, encoding="utf-8")

    ts_file, master_file = backup_to_archive(source_file, archive_dir)

    assert ts_file.exists()
    assert master_file.exists()
    assert ts_file.read_text(encoding="utf-8") == original_content
    assert master_file.read_text(encoding="utf-8") == original_content


def test_verify_invariants_logic() -> None:
    """Verify that verify_invariants correctly detects missing rules."""
    complete_text = " ".join(REQUIRED_INVARIANTS)
    assert verify_invariants(complete_text) == []

    partial_text = "ADR 0031 and ADR 0057 only"
    missing = verify_invariants(partial_text)
    assert "ADR 0053" in missing
    assert "217/2026/NĐ-CP" in missing


def test_active_session_learnings_conforms_to_budget() -> None:
    """Invariant test: Real session_learnings.md MUST conform to Dual-Tier Budget (<= 15 KB Hard, <= 10 KB Soft)."""
    assert DEFAULT_FILE.exists(), f"Missing active session learnings: {DEFAULT_FILE}"
    metrics = get_file_metrics(DEFAULT_FILE)

    assert float(metrics["kb"]) <= DEFAULT_MAX_SIZE_KB, (
        f"Active session learnings ({metrics['kb']} KB) exceeds {DEFAULT_MAX_SIZE_KB} KB hard ceiling!"
    )
    assert float(metrics["kb"]) <= SOFT_TARGET_SIZE_KB, (
        f"Active session learnings ({metrics['kb']} KB) exceeds {SOFT_TARGET_SIZE_KB} KB soft target!"
    )
    assert metrics["valid"] is True

    content = DEFAULT_FILE.read_text(encoding="utf-8")
    missing = verify_invariants(content)
    assert not missing, f"Active session learnings is missing required invariants: {missing}"


def test_active_session_learnings_has_archive_pointer() -> None:
    """Verify that active session learnings links to historical archive."""
    content = DEFAULT_FILE.read_text(encoding="utf-8")
    assert "archive/session_learnings_history.md" in content, (
        "Active session learnings must contain a relative link to historical archive."
    )


def test_master_history_exists_and_retains_uncompressed_learnings() -> None:
    """Verify that master historical archive exists and retains full uncompressed learnings."""
    history_file = DEFAULT_ARCHIVE_DIR / "session_learnings_history.md"
    assert history_file.exists(), f"Missing master history archive: {history_file}"

    history_bytes = history_file.stat().st_size
    assert history_bytes >= 30_000, (
        f"Master history archive ({history_bytes} bytes) is suspiciously small; expected >= 30,000 bytes."
    )


def test_spoke_profile_compaction_and_check(tmp_path: Path) -> None:
    """Verify that Spoke profile compaction and verification operate correctly in isolation."""
    spoke_file = tmp_path / "session_learnings.md"
    archive_dir = tmp_path / "archive"

    # 1. Verify that SPOKE_COMPACTED_TEMPLATE contains all SPOKE_REQUIRED_INVARIANTS
    missing = verify_invariants(SPOKE_COMPACTED_TEMPLATE, SPOKE_REQUIRED_INVARIANTS)
    assert not missing, f"Spoke template is missing required invariants: {missing}"

    # 2. Seed a mock bloated file and compact using Spoke profile
    bloated_initial = "# Bloated Spoke Learnings\n" + ("Extra details\n" * 1000)
    spoke_file.write_text(bloated_initial, encoding="utf-8")

    exit_code = run_compact(
        file_path=spoke_file,
        archive_dir=archive_dir,
        max_size_kb=10.0,
        template=SPOKE_COMPACTED_TEMPLATE,
        invariants=SPOKE_REQUIRED_INVARIANTS,
    )
    assert exit_code == 0
    assert spoke_file.stat().st_size <= 10.0 * 1024

    # 3. Verify run_check on compacted Spoke file
    check_exit = run_check(spoke_file, max_size_kb=10.0, invariants=SPOKE_REQUIRED_INVARIANTS)
    assert check_exit == 0

    # 4. Verify archive was created and contains original bloated text
    master_archive = archive_dir / "session_learnings_history.md"
    assert master_archive.exists()
    assert master_archive.read_text(encoding="utf-8") == bloated_initial


def test_backup_to_archive_rebases_sibling_relative_links(tmp_path: Path) -> None:
    """Verify backup_to_archive rewrites archive/ and wiki/ links so validate_docs passes."""
    kb_dir = tmp_path / ".md" / "knowledge"
    archive_dir = kb_dir / "archive"
    (kb_dir / "wiki").mkdir(parents=True)
    (kb_dir / "wiki" / "index.md").write_text("# Wiki\n", encoding="utf-8")
    (kb_dir / "CONTEXT.md").write_text("# Context\n", encoding="utf-8")

    source_file = kb_dir / "session_learnings.md"
    source_file.write_text(
        "> **Lịch sử:** [session_learnings_history.md](archive/session_learnings_history.md) "
        "| **Wiki:** [wiki/index.md](wiki/index.md) | [CONTEXT](CONTEXT.md)\n",
        encoding="utf-8",
    )

    ts_file, _ = backup_to_archive(source_file, archive_dir)
    archived = ts_file.read_text(encoding="utf-8")

    assert "(session_learnings_history.md)" in archived
    assert "(archive/session_learnings_history.md)" not in archived
    assert "(../wiki/index.md)" in archived
    assert "(../CONTEXT.md)" in archived


def test_run_compact_blocks_silent_active_rule_deletion(tmp_path: Path) -> None:
    """Verify run_compact refuses to overwrite active RULE-X.Y entries missing from template."""
    source_file = tmp_path / "session_learnings.md"
    archive_dir = tmp_path / "archive"
    original = (
        " ".join(REQUIRED_INVARIANTS)
        + "\n- **RULE-1.1 [ADR 0057]**: Base\n- **RULE-6.2 [4-Slice UCG]**: Active rule\n"
    )
    source_file.write_text(original, encoding="utf-8")
    stale_template = " ".join(REQUIRED_INVARIANTS) + "\n- **RULE-1.1 [ADR 0057]**: Base\n"

    assert find_dropped_rules(original, stale_template) == ["RULE-6.2"]
    assert run_compact(source_file, archive_dir, max_size_kb=10.0, template=stale_template) == 1
    assert source_file.read_text(encoding="utf-8") == original

    # Partial allowlist still refuses unapproved active rule drops
    assert (
        run_compact(
            source_file,
            archive_dir,
            max_size_kb=10.0,
            template=stale_template,
            allowed_rule_drops={"RULE-1.1"},
        )
        == 1
    )

    # Explicit per-rule allowlist permits reset when intentionally invoked
    assert (
        run_compact(
            source_file,
            archive_dir,
            max_size_kb=10.0,
            template=stale_template,
            allowed_rule_drops={"RULE-6.2"},
        )
        == 0
    )


def test_find_dropped_rules_bidirectional_deprecated_and_boundary() -> None:
    """Verify [DEPRECATED] works before or after RULE-X.Y without prefix-matching RULE-1.10."""
    original = (
        "- **RULE-1.1 [ADR 0057]**: Base\n"
        "- **RULE-1.2 [ADR 0053]**: Old\n"
        "- **RULE-1.3 [ADR 0035]**: Old2\n"
        "- **RULE-1.10 [Platform KISS]**: Active\n"
    )
    collapsed_target = (
        "- *([DEPRECATED] Lưu trữ tại Mục 23-38: RULE-1.2 [ADR 0053], RULE-1.3 [ADR 0035])*\n"
        "- **RULE-1.10 [Platform KISS]**: Active\n"
    )
    # RULE-1.2 & RULE-1.3 are recognized after [DEPRECATED], while missing RULE-1.1 is still caught!
    assert find_dropped_rules(original, collapsed_target) == ["RULE-1.1"]

    suffix_target = (
        "- **RULE-1.1 [ADR 0057]**: Base\n"
        "- *(RULE-1.2, RULE-1.3 [DEPRECATED])*\n"
        "- *(RULE-1.100 [DEPRECATED])*\n"
    )
    # RULE-1.100 [DEPRECATED] must NOT mask dropped RULE-1.10!
    assert find_dropped_rules(original, suffix_target) == ["RULE-1.10"]


def test_compacted_working_memory_template_six_domains() -> None:
    """Verify Hub COMPACTED_WORKING_MEMORY_TEMPLATE preserves 6 domains and <= 10 KB budget."""
    encoded = (COMPACTED_WORKING_MEMORY_TEMPLATE.strip() + "\n").encode("utf-8")
    assert len(encoded) <= 10 * 1024
    assert verify_invariants(COMPACTED_WORKING_MEMORY_TEMPLATE) == []
    assert "## Miền 6." in COMPACTED_WORKING_MEMORY_TEMPLATE
    assert "RULE-1.7" in COMPACTED_WORKING_MEMORY_TEMPLATE
    assert "RULE-2.22" in COMPACTED_WORKING_MEMORY_TEMPLATE
    assert "RULE-4.20" in COMPACTED_WORKING_MEMORY_TEMPLATE
    assert "RULE-4.21" in COMPACTED_WORKING_MEMORY_TEMPLATE


def test_run_check_generic_spoke_line_and_size_budgets(tmp_path: Path) -> None:
    """Verify generic-spoke size + line budgets pass without legal tokens and fail when exceeded."""
    learnings = tmp_path / "session_learnings.md"

    learnings.write_text("# ERP Learnings\n- **RULE-1.1**: Short rule.\n", encoding="utf-8")
    assert (
        run_check(learnings, max_size_kb=10.0, invariants=[], max_lines=DEFAULT_SPOKE_MAX_LINES)
        == 0
    )

    too_many_lines = "\n".join(f"- line {idx}" for idx in range(DEFAULT_SPOKE_MAX_LINES + 1)) + "\n"
    learnings.write_text(too_many_lines, encoding="utf-8")
    assert len(too_many_lines.encode("utf-8")) < 10 * 1024
    assert (
        run_check(learnings, max_size_kb=10.0, invariants=[], max_lines=DEFAULT_SPOKE_MAX_LINES)
        == 1
    )

    oversized = ("X" * 11_000) + "\n"
    learnings.write_text(oversized, encoding="utf-8")
    assert (
        run_check(learnings, max_size_kb=10.0, invariants=[], max_lines=DEFAULT_SPOKE_MAX_LINES)
        == 1
    )


def test_cli_generic_spoke_profile_and_spoke_backward_compat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify CLI --profile generic-spoke enforces KB + 115 lines while keeping --profile spoke legal checks."""
    learnings = tmp_path / "session_learnings.md"
    learnings.write_text("# Generic Spoke\n- Note A\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(learnings),
            "--max-size-kb",
            "10.0",
            "--check",
        ],
    )
    assert compact_main() == 0

    # Rejects --compact template overwrite under generic-spoke without touching file
    original = learnings.read_text(encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(learnings),
            "--compact",
        ],
    )
    assert compact_main() == 1
    assert learnings.read_text(encoding="utf-8") == original

    # Fails when lines > 115 even below 10 KB
    learnings.write_text(
        "\n".join(f"- line {idx}" for idx in range(DEFAULT_SPOKE_MAX_LINES + 1)) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(learnings),
            "--max-size-kb",
            "10.0",
            "--check",
        ],
    )
    assert compact_main() == 1

    # Fails when size > 10 KB even with <= 115 lines
    learnings.write_text(("X" * 11_000) + "\n", encoding="utf-8")
    assert compact_main() == 1

    # Backward compatibility: --profile spoke still enforces SPOKE_REQUIRED_INVARIANTS
    learnings.write_text("# Missing legal tokens\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "spoke",
            "--file",
            str(learnings),
            "--max-size-kb",
            "10.0",
            "--check",
        ],
    )
    assert compact_main() == 1
    learnings.write_text(SPOKE_COMPACTED_TEMPLATE, encoding="utf-8")
    assert compact_main() == 0


def test_upsert_rule_live_format_prefix_deprecated_subbullets_and_byte_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verify --upsert-rule on live format (no '---'), prefix guard, [OLD M23-38], sub-bullets, and 10,240B exact cap."""
    live_text = (
        "# CCBA Active Invariants\n\n"
        "## Miền 1. Kiến Trúc\n"
        "- **RULE-1.1 [ADR 0057]**: Old base\n"
        "- *[OLD M23-38] RULE-1.2[ADR 0053 Single-Writer],RULE-1.3[ADR 0035]*\n"
        "- **RULE-1.10 [KISS]**: Must stay untouched\n\n"
        "## Miền 6. UCG\n"
        "- **RULE-6.1 [Aliases]**: " + " ".join(REQUIRED_INVARIANTS) + "\n"
    )
    target = tmp_path / "session_learnings.md"
    target.write_text(live_text, encoding="utf-8")

    # 1. Upsert RULE-1.1 does NOT touch RULE-1.10
    r1 = tmp_path / "r1.md"
    r1.write_text("- **RULE-1.1 [ADR 0057]**: Updated base\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-1.1",
            "--text-file",
            str(r1),
        ],
    )
    assert compact_main() == 0
    after_r1 = target.read_text(encoding="utf-8")
    assert "- **RULE-1.1 [ADR 0057]**: Updated base\n" in after_r1
    assert "- **RULE-1.10 [KISS]**: Must stay untouched" in after_r1

    # 2. Deprecated RULE-1.2 ([OLD M23-38]) is rejected unless --allow-deprecated-upsert
    r2 = tmp_path / "r2.md"
    r2.write_text("- **RULE-1.2 [ADR 0053]**: Revived\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-1.2",
            "--text-file",
            str(r2),
        ],
    )
    assert compact_main() == 1

    # 3. Mismatched first line in --text-file is rejected
    bad_tf = tmp_path / "bad.md"
    bad_tf.write_text("- **RULE-9.9**: Wrong ID\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-1.1",
            "--text-file",
            str(bad_tf),
        ],
    )
    assert compact_main() == 1

    # 4. Insert new RULE-6.2 into Domain 6 at EOF (no '---' present)
    r62 = tmp_path / "r62.md"
    r62.write_text("- **RULE-6.2 [UCG]**: Inserted at EOF\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-6.2",
            "--domain",
            "6",
            "--text-file",
            str(r62),
        ],
    )
    assert compact_main() == 0
    assert target.read_text(encoding="utf-8").endswith("- **RULE-6.2 [UCG]**: Inserted at EOF\n")

    # 5. Missing domain heading fails closed
    r51 = tmp_path / "r51.md"
    r51.write_text("- **RULE-5.1**: Missing domain\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-5.1",
            "--domain",
            "5",
            "--text-file",
            str(r51),
        ],
    )
    assert compact_main() == 1

    # 6. Exact 10,240-byte overflow check (10,241 bytes MUST fail with +1 bytes)
    pad_needed = 10241 - len(target.read_bytes()) - len(b"- **RULE-6.3**: \n")
    r63 = tmp_path / "r63.md"
    r63.write_text(f"- **RULE-6.3**: {'a' * pad_needed}\n", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-6.3",
            "--domain",
            "6",
            "--text-file",
            str(r63),
        ],
    )
    assert compact_main() == 1
    assert "+1 bytes" in capsys.readouterr().err

    # 7. Multi-line Spoke bullet block replaces contiguous indented sub-bullets cleanly
    spoke_f = tmp_path / "spoke.md"
    spoke_f.write_text(SPOKE_COMPACTED_TEMPLATE, encoding="utf-8")
    r_sub = tmp_path / "r_sub.md"
    r_sub.write_text(
        "- **RULE-1.1 [Updated — ADR 0031 & ADR 0035]**:\n  - *Single sub-bullet*\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "spoke",
            "--file",
            str(spoke_f),
            "--upsert-rule",
            "RULE-1.1",
            "--text-file",
            str(r_sub),
        ],
    )
    assert compact_main() == 0
    spoke_out = spoke_f.read_text(encoding="utf-8")
    assert "Tier 3" not in spoke_out
    assert "Single sub-bullet" in spoke_out


def test_append_entry_history_log_dedupe_and_crlf_preservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --append-entry --entry-target history|log, heading checks, dedupe, and CRLF preservation."""
    kb = tmp_path / ".md" / "knowledge"
    arch = kb / "archive"
    arch.mkdir(parents=True)
    learnings = kb / "session_learnings.md"
    learnings.write_text("# Active\n", encoding="utf-8")

    hist = arch / "session_learnings_history.md"
    with hist.open("w", encoding="utf-8", newline="") as fh:
        fh.write("# History\r\n\r\n## 1. Old Entry\r\n- Old\r\n")

    log_f = kb / "log.md"
    with log_f.open("w", encoding="utf-8", newline="") as fh:
        fh.write("# Log\r\n\r\n> Desc\r\n\r\n## [2026-11-29] [adr] | Earlier\r\n- Detail\r\n")

    new_hist = tmp_path / "h_entry.md"
    new_hist.write_text("## 2. New Entry\n- Added safely\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(learnings),
            "--archive-dir",
            str(arch),
            "--append-entry",
            "--entry-target",
            "history",
            "--text-file",
            str(new_hist),
        ],
    )
    assert compact_main() == 0
    with hist.open("r", encoding="utf-8", newline="") as fh:
        hist_raw = fh.read()
    assert "\r\n" in hist_raw and "\n" not in hist_raw.replace("\r\n", "")
    assert hist_raw.endswith("## 2. New Entry\r\n- Added safely\r\n")

    # Duplicate heading rejected
    assert compact_main() == 1

    # Missing '## ' heading rejected
    no_h = tmp_path / "no_heading.md"
    no_h.write_text("Not a heading\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(learnings),
            "--append-entry",
            "--entry-target",
            "log",
            "--text-file",
            str(no_h),
        ],
    )
    assert compact_main() == 1

    # Valid log prepend before first ## [YYYY-MM-DD], preserving CRLF
    new_log = tmp_path / "l_entry.md"
    new_log.write_text("## [2026-11-30] [adr] | Latest\n- Summary\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(learnings),
            "--append-entry",
            "--entry-target",
            "log",
            "--text-file",
            str(new_log),
        ],
    )
    assert compact_main() == 0
    with log_f.open("r", encoding="utf-8", newline="") as fh:
        log_raw = fh.read()
    assert "\r\n" in log_raw and "\n" not in log_raw.replace("\r\n", "")
    assert log_raw.index("## [2026-11-30] [adr] | Latest") < log_raw.index(
        "## [2026-11-29] [adr] | Earlier"
    )


def test_file_infers_sibling_archive_without_leaking_hub_and_plain_domain_heading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --file infers sibling archive/, omits --file keeps profile root, and --domain matches '## <N>.'."""
    from argparse import Namespace

    from scripts.governance.compact_session_learnings import (
        HUB_ROOT,
        _resolve_profile_targets,
    )

    hub_hist = DEFAULT_ARCHIVE_DIR / "session_learnings_history.md"
    hub_hist_before = hub_hist.read_bytes() if hub_hist.exists() else None

    kb = tmp_path / "spoke" / ".md" / "knowledge"
    (kb / "archive").mkdir(parents=True)
    spoke_sl = kb / "session_learnings.md"
    spoke_sl.write_text(
        "# Active\n\n## 1.2 Nested\n- Keep\n\n## 3. SharePoint\n- Old rule\n",
        encoding="utf-8",
    )
    spoke_hist = kb / "archive" / "session_learnings_history.md"
    spoke_hist.write_text("# History\n", encoding="utf-8")

    # 1. --append-entry --entry-target history with --file only writes into sibling archive/
    entry = tmp_path / "hist_entry.md"
    entry.write_text("## 2026-12-02 Snapshot\n- No Hub leak\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(spoke_sl),
            "--append-entry",
            "--entry-target",
            "history",
            "--text-file",
            str(entry),
        ],
    )
    assert compact_main() == 0
    assert "## 2026-12-02 Snapshot" in spoke_hist.read_text(encoding="utf-8")
    assert (hub_hist.read_bytes() if hub_hist.exists() else None) == hub_hist_before

    # 2. Plain '## 3. SharePoint' matches --domain 3, while '## 1.2 Nested' does NOT match --domain 1
    r31 = tmp_path / "r31.md"
    r31.write_text("- **RULE-3.1 [SP]**: Plain domain heading works\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(spoke_sl),
            "--upsert-rule",
            "RULE-3.1",
            "--domain",
            "3",
            "--text-file",
            str(r31),
        ],
    )
    assert compact_main() == 0
    assert "- **RULE-3.1 [SP]**: Plain domain heading works\n" in spoke_sl.read_text(
        encoding="utf-8"
    )

    r11 = tmp_path / "r11.md"
    r11.write_text("- **RULE-1.1 [SP]**: Must not match 1.2\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(spoke_sl),
            "--upsert-rule",
            "RULE-1.1",
            "--domain",
            "1",
            "--text-file",
            str(r11),
        ],
    )
    assert compact_main() == 1

    # 3. Omitting --file preserves profile archive root; explicit --archive-dir always wins
    _, hub_arch, _, _ = _resolve_profile_targets(
        Namespace(profile="hub", target_dir=None, file=None, archive_dir=None)
    )
    _, spoke_arch, _, _ = _resolve_profile_targets(
        Namespace(profile="spoke", target_dir=None, file=None, archive_dir=None)
    )
    _, gen_arch, _, _ = _resolve_profile_targets(
        Namespace(profile="generic-spoke", target_dir=tmp_path, file=None, archive_dir=None)
    )
    explicit_arch = tmp_path / "custom_arch"
    _, win_arch, _, _ = _resolve_profile_targets(
        Namespace(profile="hub", target_dir=None, file=spoke_sl, archive_dir=explicit_arch)
    )
    assert hub_arch == HUB_ROOT / ".md" / "knowledge" / "archive"
    assert (
        spoke_arch
        == (HUB_ROOT.parent / "ccba-legal-knowledge").resolve() / ".md" / "knowledge" / "archive"
    )
    assert gen_arch == tmp_path.resolve() / ".md" / "knowledge" / "archive"
    assert win_arch == explicit_arch


def test_upsert_rule_and_drop_guard_support_backtick_rule_format(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --upsert-rule, --domain insert, and find_dropped_rules support '- `RULE-X.Y`:'."""
    target = tmp_path / "session_learnings.md"
    target.write_text(
        "# Spoke\n\n## 1. Domain One\n"
        "- `RULE-1.1`: Old backtick rule\n"
        "- **RULE-1.2 [Tag]**: Bold rule\n"
        "- `RULE-1.10`: Must stay untouched\n\n---\n",
        encoding="utf-8",
    )
    tf = tmp_path / "rule.md"

    def _run_upsert(rule_id: str, text: str, domain: str | None = None) -> int:
        tf.write_text(text, encoding="utf-8")
        argv = [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(target),
            "--upsert-rule",
            rule_id,
            "--text-file",
            str(tf),
        ]
        if domain is not None:
            argv.extend(["--domain", domain])
        monkeypatch.setattr(sys, "argv", argv)
        return compact_main()

    assert _run_upsert("RULE-1.1", "- `RULE-1.1`: Updated backtick\n") == 0
    assert "- `RULE-1.10`: Must stay untouched\n" in target.read_text(encoding="utf-8")
    assert _run_upsert("RULE-1.2", "- `RULE-1.2`: Converted to backtick\n") == 0
    assert _run_upsert("RULE-1.2", "- **RULE-1.2 [Tag]**: Converted back to bold\n") == 0
    assert _run_upsert("RULE-1.3", "- `RULE-1.3`: Inserted in domain\n", domain="1") == 0
    content = target.read_text(encoding="utf-8")
    assert content.index("- `RULE-1.3`: Inserted in domain") < content.index("\n---\n")
    assert _run_upsert("RULE-1.1", "- `RULE-1.1: Unclosed backtick\n") == 1
    assert find_dropped_rules(content, content.replace("- `RULE-1.1`: Updated backtick\n", "")) == [
        "RULE-1.1"
    ]
    assert find_dropped_rules(content, content) == []


def test_upsert_rule_rejects_unclosed_backtick_with_later_code_and_non_ascii_digits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject unclosed backtick even when inline code follows, reject non-ASCII digits, allow active prose mentioning [DEPRECATED]."""
    target = tmp_path / "session_learnings.md"
    target.write_text(
        "# Spoke\n\n## 1. Domain One\n"
        "- `RULE-1.1`: Base rule\n"
        "- **RULE-1.10 [Guard]**: Detects [DEPRECATED] legacy markers in docs\n\n---\n",
        encoding="utf-8",
    )
    tf = tmp_path / "rule.md"

    def _run_upsert(rule_id: str, text: str) -> int:
        tf.write_text(text, encoding="utf-8")
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "compact_session_learnings.py",
                "--profile",
                "generic-spoke",
                "--file",
                str(target),
                "--upsert-rule",
                rule_id,
                "--text-file",
                str(tf),
            ],
        )
        return compact_main()

    # 1. Unclosed backtick with another inline code span later on the same line MUST be rejected
    assert _run_upsert("RULE-1.1", "- `RULE-1.1: Unclosed backtick touching `foo.py`\n") == 1

    # 2. Non-ASCII Unicode digits in RULE-X.Y MUST be rejected
    assert _run_upsert("RULE-١.٢", "- **RULE-١.٢**: Non-ASCII digits\n") == 1

    # 3. Active rule mentioning [DEPRECATED] in its body text MUST still be upsertable
    assert (
        _run_upsert(
            "RULE-1.10",
            "- **RULE-1.10 [Guard]**: Detects [DEPRECATED] legacy markers cleanly\n",
        )
        == 0
    )
    assert "cleanly" in target.read_text(encoding="utf-8")

    # 4. Unclosed bold '**' heading MUST be rejected symmetrically with unclosed backtick
    assert _run_upsert("RULE-1.1", "- **RULE-1.1: Unclosed bold heading\n") == 1

    # 5. In-place deprecated bullet rules MUST still be blocked unless --allow-deprecated-upsert
    target.write_text(
        "# Spoke\n\n## 1. Domain One\n"
        "- **RULE-1.2 [DEPRECATED]**: Superseded by RULE-1.5\n"
        "- `RULE-1.3`: [DEPRECATED] Old rule\n"
        "- **RULE-1.4 [OLD M40]**: Archived rule\n\n---\n",
        encoding="utf-8",
    )
    assert _run_upsert("RULE-1.2", "- **RULE-1.2**: Attempting silent overwrite\n") == 1
    assert _run_upsert("RULE-1.3", "- `RULE-1.3`: Attempting silent overwrite\n") == 1
    assert _run_upsert("RULE-1.4", "- **RULE-1.4**: Attempting silent overwrite\n") == 1


def test_upsert_rule_blocks_tagged_deprecated_rules_after_colon(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Block silent overwrite of tagged rules marked [DEPRECATED]/[OLD ...] after the colon."""
    target = tmp_path / "session_learnings.md"
    initial = (
        "# Spoke\n\n## 1. Domain One\n"
        "- **RULE-1.7 [ADR57]**: [DEPRECATED] Replaced by RULE-1.9\n"
        "- **RULE-1.8 [ADR 0057]**:[DEPRECATED] Compact colon marker\n"
        "- `RULE-1.9 [ADR57]`: [OLD M40] Archived\n"
        "- **RULE-1.10 [Guard]**: Detects [DEPRECATED] legacy markers in docs\n\n---\n"
    )
    target.write_text(initial, encoding="utf-8")
    tf = tmp_path / "rule.md"

    def _run(rule_id: str, text: str, *, allow_deprecated: bool = False) -> int:
        tf.write_text(text, encoding="utf-8")
        argv = [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(target),
            "--upsert-rule",
            rule_id,
            "--text-file",
            str(tf),
        ]
        if allow_deprecated:
            argv.append("--allow-deprecated-upsert")
        monkeypatch.setattr(sys, "argv", argv)
        return compact_main()

    assert _run("RULE-1.7", "- **RULE-1.7 [ADR57]**: Silent overwrite\n") == 1
    assert _run("RULE-1.8", "- **RULE-1.8 [ADR 0057]**: Silent overwrite\n") == 1
    assert _run("RULE-1.9", "- `RULE-1.9 [ADR57]`: Silent overwrite\n") == 1
    assert target.read_text(encoding="utf-8") == initial

    # Explicit override still allows intentional update
    assert (
        _run("RULE-1.7", "- **RULE-1.7 [ADR57]**: Intentionally revived\n", allow_deprecated=True)
        == 0
    )
    assert "Intentionally revived" in target.read_text(encoding="utf-8")

    # Active tagged rule mentioning [DEPRECATED] later in prose remains upsertable
    assert _run("RULE-1.10", "- **RULE-1.10 [Guard]**: Detects [DEPRECATED] cleanly\n") == 0


def test_upsert_rule_handles_backtick_in_bold_tag_and_multi_tag_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Block deprecated bold rules with inline code in tag and preserve multi-tag active/deprecated rules."""
    target = tmp_path / "session_learnings.md"
    initial = (
        "# Spoke\n\n## 1. Domain One\n"
        "- **RULE-6.1 [Danh Xưng & `LEGACY_NATURAL_KEY_ALIASES`]**: [DEPRECATED] Replaced by RULE-6.3\n"
        "- **RULE-1.11 [ADR57] [2026]**: [DEPRECATED] Multi-tag post-colon deprecated\n"
        "- **RULE-1.12 [ADR57] [DEPRECATED]**: Multi-tag inline deprecated\n"
        "- **RULE-1.13 [ADR57] [Hardened]**: Active multi-tag rule mentioning [DEPRECATED] in prose\n\n---\n"
    )
    target.write_text(initial, encoding="utf-8")
    tf = tmp_path / "rule.md"

    def _run(
        rule_id: str, text: str, *, allow_deprecated: bool = False, domain: str | None = None
    ) -> int:
        tf.write_text(text, encoding="utf-8")
        argv = [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(target),
            "--upsert-rule",
            rule_id,
            "--text-file",
            str(tf),
        ]
        if domain is not None:
            argv.extend(["--domain", domain])
        if allow_deprecated:
            argv.append("--allow-deprecated-upsert")
        monkeypatch.setattr(sys, "argv", argv)
        return compact_main()

    # 1. Bold tag containing inline backticks (real template format) marked deprecated MUST be blocked
    assert (
        _run("RULE-6.1", "- **RULE-6.1 [Danh Xưng & `LEGACY_NATURAL_KEY_ALIASES`]**: Silent\n") == 1
    )
    assert _run("RULE-1.11", "- **RULE-1.11 [ADR57]**: Silent\n") == 1
    assert _run("RULE-1.12", "- **RULE-1.12 [ADR57]**: Silent\n") == 1
    assert target.read_text(encoding="utf-8") == initial

    # 2. Multi-tag active rule MUST be tracked by find_dropped_rules and remain upsertable
    assert "RULE-1.13" in find_dropped_rules(initial, "# Spoke\n")
    assert _run("RULE-1.13", "- **RULE-1.13 [ADR57] [Hardened]**: Updated cleanly\n") == 0

    # 3. Overriding a multi-tag deprecated rule with --allow-deprecated-upsert MUST replace in-place (no duplicate)
    assert (
        _run(
            "RULE-1.11",
            "- **RULE-1.11 [ADR57]**: Revived cleanly\n",
            allow_deprecated=True,
            domain="1",
        )
        == 0
    )
    updated = target.read_text(encoding="utf-8")
    assert updated.count("RULE-1.11") == 1
    assert "Revived cleanly" in updated


def test_upsert_rule_inserts_into_colon_domain_heading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --upsert-rule --domain <N> matches colon domain headings such as '## Miền 2: ...'."""
    target = tmp_path / "session_learnings.md"
    target.write_text(
        "# Spoke Learnings\n\n"
        "## Miền 1: Kiến trúc\n"
        "- **RULE-1.1 [Arch]**: Base rule.\n\n"
        "## Miền 2: Quality & Tests\n"
        "- **RULE-2.10 [CI]**: Existing quality rule.\n\n"
        "---\n",
        encoding="utf-8",
    )
    tf = tmp_path / "new_rule.md"
    tf.write_text("- **RULE-2.41 [Guard]**: Colon domain heading rule.\n", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(target),
            "--upsert-rule",
            "RULE-2.41",
            "--domain",
            "2",
            "--text-file",
            str(tf),
        ],
    )
    assert compact_main() == 0
    content = target.read_text(encoding="utf-8")
    assert "## Miền 2: Quality & Tests" in content
    assert "- **RULE-2.41 [Guard]**: Colon domain heading rule." in content
    assert content.index("RULE-2.10") < content.index("RULE-2.41") < content.index("---")


def _seed_rotatable_history(
    root: Path, count: int = 25, *, eol: str = "\r\n", pad_bytes: int = 450
) -> tuple[Path, Path]:
    kb = root / ".md" / "knowledge"
    arch = kb / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    sl = kb / "session_learnings.md"
    sl.write_text("# Active\n", encoding="utf-8")
    hist = arch / "session_learnings_history.md"

    parts = ["# History\n\n> **Scope:** Spoke\n\n---\n\n"]
    for idx in range(1, count + 1):
        extra = ""
        if idx == 5:
            extra = "```markdown\n## fenced fake heading inside entry 5\n```\n"
        filler = f"- Detail {'x' * pad_bytes} item {idx}\n"
        parts.append(f"## {idx}. Phiên {idx:02d}/12/2026 — Mục {idx}\n\n{extra}{filler}\n")

    raw = "".join(parts).replace("\n", eol)
    with hist.open("w", encoding="utf-8", newline="") as fh:
        fh.write(raw)
    return sl, hist


def test_rotate_history_dry_run_execute_zero_data_loss_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify dry-run, verbatim fenced-aware rotation, CRLF preservation, and idempotency."""
    from scripts.governance.history_rotation import split_history_entries

    sl, hist = _seed_rotatable_history(tmp_path, count=25, eol="\r\n")
    original_bytes = hist.read_bytes()

    # 1. Dry-run makes zero disk changes
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(sl),
            "--rotate-history",
            "--rotate-threshold-kb",
            "10.0",
            "--keep-recent",
            "5",
            "--dry-run",
        ],
    )
    assert compact_main() == 0
    assert hist.read_bytes() == original_bytes
    assert not list((hist.parent).glob("session_learnings_history_archive_*.md"))

    # 2. Execute rotation
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--profile",
            "generic-spoke",
            "--file",
            str(sl),
            "--rotate-history",
            "--rotate-threshold-kb",
            "10.0",
            "--keep-recent",
            "5",
        ],
    )
    assert compact_main() == 0

    frozen_files = sorted(hist.parent.glob("session_learnings_history_archive_*.md"))
    assert len(frozen_files) == 1
    assert frozen_files[0].name == "session_learnings_history_archive_entries_001_020.md"

    with frozen_files[0].open("r", encoding="utf-8", newline="") as fh:
        frozen_raw = fh.read()
    with hist.open("r", encoding="utf-8", newline="") as fh:
        hot_raw = fh.read()

    assert "\r\n" in frozen_raw and "\n" not in frozen_raw.replace("\r\n", "")
    assert "\r\n" in hot_raw and "\n" not in hot_raw.replace("\r\n", "")
    assert "## fenced fake heading inside entry 5" in frozen_raw
    assert frozen_files[0].name in hot_raw

    _, archived_entries = split_history_entries(frozen_raw.replace("\r\n", "\n"))
    _, kept_entries = split_history_entries(hot_raw.replace("\r\n", "\n"))
    assert len(archived_entries) == 20
    assert len(kept_entries) == 5
    assert archived_entries[0].heading.startswith("## 1. ")
    assert archived_entries[-1].heading.startswith("## 20. ")
    assert kept_entries[0].heading.startswith("## 21. ")
    assert kept_entries[-1].heading.startswith("## 25. ")

    # 3. Second invocation is idempotent no-op when hot file <= threshold
    hot_after_first = hist.read_bytes()
    assert compact_main() == 0
    assert hist.read_bytes() == hot_after_first
    assert len(list(hist.parent.glob("session_learnings_history_archive_*.md"))) == 1


def test_rotate_history_second_rotation_updates_single_index_line_and_collision_suffix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Second rotation updates the single index pointer in-place and avoids filename collisions."""
    from scripts.governance.history_rotation import ROTATED_INDEX_PREFIX, run_rotate_history

    sl, hist = _seed_rotatable_history(tmp_path, count=10, eol="\n", pad_bytes=500)
    assert run_rotate_history(hist, threshold_kb=4.0, keep_recent=6) == 0

    # Pre-create collision file for next expected stem (entries_005_006)
    (hist.parent / "session_learnings_history_archive_entries_005_006.md").write_text(
        "# Preexisting Collision\n\n## 999. Unrelated\n- Keep\n", encoding="utf-8"
    )
    assert run_rotate_history(hist, threshold_kb=2.0, keep_recent=4) == 0

    assert (hist.parent / "session_learnings_history_archive_entries_005_006_p02.md").is_file()
    hot_text = hist.read_text(encoding="utf-8")
    index_lines = [ln for ln in hot_text.splitlines() if ln.startswith(ROTATED_INDEX_PREFIX)]
    assert len(index_lines) == 1
    assert "session_learnings_history_archive_entries_001_004.md" in index_lines[0]
    assert "session_learnings_history_archive_entries_005_006_p02.md" in index_lines[0]


def test_rotate_history_duplicate_heading_checks_and_fail_closed_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reject duplicate headings across hot & frozen archives, small counts, and invalid flags."""
    from scripts.governance.history_rotation import run_rotate_history

    sl, hist = _seed_rotatable_history(tmp_path, count=8, eol="\n", pad_bytes=600)
    assert run_rotate_history(hist, threshold_kb=2.0, keep_recent=4) == 0

    # 1. --append-entry rejects heading already rotated to frozen archive
    dup_entry = tmp_path / "dup.md"
    dup_entry.write_text("## 1. Phiên 01/12/2026 — Mục 1\n- Duplicate\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(sl),
            "--append-entry",
            "--entry-target",
            "history",
            "--text-file",
            str(dup_entry),
        ],
    )
    assert compact_main() == 1

    # 2. Brand-new heading appends cleanly after rotation
    fresh_entry = tmp_path / "fresh.md"
    fresh_entry.write_text("## 9. Phiên 09/12/2026 — Mục 9\n- Fresh\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "compact_session_learnings.py",
            "--file",
            str(sl),
            "--append-entry",
            "--entry-target",
            "history",
            "--text-file",
            str(fresh_entry),
        ],
    )
    assert compact_main() == 0
    assert "## 9. Phiên 09/12/2026 — Mục 9" in hist.read_text(encoding="utf-8")

    # 3. Over threshold with len(entries) <= keep_recent fails closed
    before_bytes = hist.read_bytes()
    assert run_rotate_history(hist, threshold_kb=1.0, keep_recent=10) == 1
    assert hist.read_bytes() == before_bytes

    # 4. Duplicate heading inside hot history itself fails closed
    hist.write_text(
        "# H\n\n## 10. Same\n- A " + ("x" * 1200) + "\n\n## 10. Same\n- B\n\n## 11. Next\n- C\n",
        encoding="utf-8",
    )
    assert run_rotate_history(hist, threshold_kb=0.5, keep_recent=1) == 1

    # 4b. Heading kept in hot window (to_keep) colliding with frozen archive also fails closed
    hist.write_text(
        "# H\n\n## 90. Brand New\n- A "
        + ("x" * 1200)
        + "\n\n## 1. Phiên 01/12/2026 — Mục 1\n- Kept dup\n",
        encoding="utf-8",
    )
    assert run_rotate_history(hist, threshold_kb=0.5, keep_recent=1) == 1

    # 5. Invalid args & missing file fail closed
    assert run_rotate_history(hist, threshold_kb=0.0, keep_recent=2) == 1
    assert run_rotate_history(hist, threshold_kb=1.0, keep_recent=0) == 1
    assert run_rotate_history(tmp_path / "missing.md", threshold_kb=1.0, keep_recent=2) == 1


def test_rotate_history_supports_all_three_profiles_and_direct_script_invocation(
    tmp_path: Path,
) -> None:
    """Verify --profile hub/spoke/generic-spoke target resolution and Spoke-cwd direct execution."""
    import subprocess
    from argparse import Namespace

    from scripts.governance.compact_session_learnings import _resolve_profile_targets

    for prof in ("hub", "spoke", "generic-spoke"):
        root = tmp_path / f"ws_{prof}"
        _, arch, _, _ = _resolve_profile_targets(
            Namespace(profile=prof, target_dir=root, file=None, archive_dir=None)
        )
        assert arch == root.resolve() / ".md" / "knowledge" / "archive"

    spoke_root = tmp_path / "external_spoke"
    sl, _ = _seed_rotatable_history(spoke_root, count=6, eol="\n", pad_bytes=500)
    script_path = (
        Path(__file__).resolve().parent.parent.parent
        / "scripts"
        / "governance"
        / "compact_session_learnings.py"
    )
    res = subprocess.run(
        [
            sys.executable,
            str(script_path),
            "--profile",
            "generic-spoke",
            "--file",
            str(sl),
            "--rotate-history",
            "--rotate-threshold-kb",
            "1.0",
            "--keep-recent",
            "2",
            "--dry-run",
        ],
        cwd=spoke_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "[DRY-RUN] Would rotate 4/6 entries" in res.stdout


def test_compact_session_learnings_respects_800_loc_budget() -> None:
    """Enforce <= 800 LOC module budget on compact_session_learnings.py."""
    script_path = (
        Path(__file__).resolve().parent.parent.parent
        / "scripts"
        / "governance"
        / "compact_session_learnings.py"
    )
    loc = len(script_path.read_text(encoding="utf-8").splitlines())
    assert loc <= 800, f"compact_session_learnings.py exceeded 800 LOC budget: {loc}"
