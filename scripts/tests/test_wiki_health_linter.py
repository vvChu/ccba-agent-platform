"""test_wiki_health_linter.py - Scoped Fast Unit Tests for WikiHealthLinter.

Tests LLM-Wiki index catalog verification, append-only log schema validation,
orphan knowledge note detection, and broken link resolution.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.governance.coordinator import DocumentAuditor
from scripts.governance.wiki_health_linter import WikiHealthLinter, main

pytestmark = [pytest.mark.fast, pytest.mark.unit]


def test_wiki_health_linter_real_workspace():
    """Verify tracked repository LLM-Wiki passes 100% while ignoring untracked local notes."""
    import subprocess

    linter = WikiHealthLinter()
    issues = linter.audit()
    untracked: set[str] = set()
    res = subprocess.run(
        ["git", "-c", "core.quotepath=false", "status", "--porcelain", "--", ".md/knowledge"],
        cwd=linter.project_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            if line.startswith("?? "):
                untracked.add(Path(line[3:].strip().strip('"')).as_posix())
    tracked_issues = [
        issue
        for issue in issues
        if not (
            issue.category == "orphan_knowledge" and Path(issue.file_path).as_posix() in untracked
        )
    ]
    assert len(tracked_issues) == 0, f"Tracked LLM-Wiki issues: {tracked_issues}"


def test_wiki_health_linter_missing_index(tmp_path: Path):
    """Verify detection when index.md is missing."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n- Note\n", encoding="utf-8")

    linter = WikiHealthLinter(project_root=tmp_path)
    issues = linter.check_index_integrity()
    assert len(issues) == 1
    assert issues[0].subject == "Missing LLM-Wiki Index"


def test_wiki_health_linter_invalid_log_header(tmp_path: Path):
    """Verify detection when log.md header does not match schema."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "index.md").write_text("# Index\n- [Test](test.md)\n" * 10, encoding="utf-8")
    (kb / "log.md").write_text("## Invalid Header Format\n- Note\n", encoding="utf-8")

    linter = WikiHealthLinter(project_root=tmp_path)
    issues = linter.check_log_schema()
    assert len(issues) == 1
    assert issues[0].subject == "Invalid Wiki Log Header"


def test_wiki_health_linter_orphan_note_detection(tmp_path: Path):
    """Verify detection of orphan notes that are not cataloged in index.md."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "index.md").write_text("# Index\n- [Cataloged](cataloged.md)\n" * 5, encoding="utf-8")
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n", encoding="utf-8")
    (kb / "cataloged.md").write_text("# Cataloged\n", encoding="utf-8")
    (kb / "orphan_note.md").write_text("# Orphan\n", encoding="utf-8")

    linter = WikiHealthLinter(project_root=tmp_path)
    issues = linter.check_orphan_knowledge_files()
    assert len(issues) == 1
    assert issues[0].subject == "Orphan Knowledge Note"
    assert "orphan_note.md" in issues[0].message


def test_wiki_health_linter_broken_link_detection(tmp_path: Path):
    """Verify detection of broken links in active knowledge documents."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "index.md").write_text("# Index\n- [Broken](non_existent_target.md)\n", encoding="utf-8")
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n", encoding="utf-8")

    linter = WikiHealthLinter(project_root=tmp_path)
    issues = linter.check_broken_knowledge_links()
    assert len(issues) == 1
    assert issues[0].subject == "Broken Knowledge Link"
    assert "non_existent_target.md" in issues[0].message


def test_wiki_health_linter_cli_explicit_root(tmp_path: Path) -> None:
    """Verify CLI --root targets the specified Spoke directory for both error and pass cases."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n- Note\n", encoding="utf-8")

    # Missing index.md -> exit 1
    assert main(["--root", str(tmp_path)]) == 1

    # Valid index.md + target -> exit 0
    (kb / "note.md").write_text("# Note\n", encoding="utf-8")
    (kb / "index.md").write_text(
        "# Spoke Wiki Index\n" + "\n".join(f"- [Note {i}](note.md)" for i in range(5)) + "\n",
        encoding="utf-8",
    )
    assert main(["--root", str(tmp_path)]) == 0


def test_wiki_health_linter_cli_defaults_to_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify CLI without --root audits the current working directory instead of Hub."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n- Note\n", encoding="utf-8")
    # Missing index.md in tmp_path should trigger exit 1 even though Hub is healthy
    monkeypatch.chdir(tmp_path)
    assert main([]) == 1


def test_wiki_health_linter_cli_nonexistent_root_returns_error(tmp_path: Path) -> None:
    """Verify CLI --root pointing to a nonexistent directory fails with exit code 1."""
    missing_root = tmp_path / "does_not_exist"
    assert main(["--root", str(missing_root)]) == 1


def test_document_auditor_project_root_setter_refreshes_wiki_linter(tmp_path: Path) -> None:
    """Verify DocumentAuditor.project_root setter refreshes WikiHealthLinter derived paths."""
    kb = tmp_path / ".md" / "knowledge"
    kb.mkdir(parents=True)
    (kb / "index.md").write_text(
        "# Spoke LLM-Wiki Master Knowledge Catalog\n- [Broken](missing_spoke_doc.md)\n",
        encoding="utf-8",
    )
    (kb / "log.md").write_text("## [2026-08-16] [ingest] | Title\n", encoding="utf-8")

    auditor = DocumentAuditor()
    auditor.project_root = tmp_path

    assert auditor.wiki_linter.project_root == tmp_path
    assert auditor.wiki_linter.knowledge_dir == kb
    assert auditor.wiki_linter.index_file == kb / "index.md"
    assert auditor.wiki_linter.log_file == kb / "log.md"

    issues = auditor.wiki_linter.audit()
    assert len(issues) == 1
    assert issues[0].subject == "Broken Knowledge Link"
    assert issues[0].file_path == ".md/knowledge/index.md"
    assert "missing_spoke_doc.md" in issues[0].message
