"""Unit and regression tests for validate_docs archive exclusion and LinkAuditor O(F) indexing."""

from __future__ import annotations

import builtins
import os
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from scripts.governance.cli import run_docs_validation_cli
from scripts.governance.coordinator import DocumentAuditor
from scripts.governance.link_auditor import LinkAuditor

pytestmark = [pytest.mark.fast, pytest.mark.unit]


def _seed_workspace_with_archive(root: Path, *, archive_broken: bool = True) -> Path:
    (root / "docs").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "good.md").write_text("# Good\nClean doc.\n", encoding="utf-8")
    archive_dir = root / ".md" / "knowledge" / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    arch_file = archive_dir / "old.md"
    body = "# Archived\nSee [broken](missing.md).\n" if archive_broken else "# Archived\nClean.\n"
    arch_file.write_text(body, encoding="utf-8")
    return arch_file


def test_cli_excludes_archive_by_default_and_honors_include_archive_flag(tmp_path: Path) -> None:
    """Directory scans skip archive/ by default and include it when --include-archive is passed."""
    _seed_workspace_with_archive(tmp_path, archive_broken=True)
    auditor = DocumentAuditor(project_root=tmp_path)

    with patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
        rc_default = run_docs_validation_cli(auditor, [str(tmp_path), "--root", str(tmp_path)])
        assert rc_default == 0

        rc_included = run_docs_validation_cli(
            auditor, [str(tmp_path), "--root", str(tmp_path), "--include-archive"]
        )
        assert rc_included == 1


def test_cli_validates_explicit_file_inside_archive_without_flag(tmp_path: Path) -> None:
    """Explicit file path inside archive/ is still validated even without --include-archive."""
    arch_file = _seed_workspace_with_archive(tmp_path, archive_broken=True)
    auditor = DocumentAuditor(project_root=tmp_path)

    with patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
        rc_broken = run_docs_validation_cli(auditor, [str(arch_file), "--root", str(tmp_path)])
        assert rc_broken == 1

        arch_file.write_text("# Archived\nClean.\n", encoding="utf-8")
        rc_clean = run_docs_validation_cli(auditor, [str(arch_file), "--root", str(tmp_path)])
        assert rc_clean == 0


def test_link_auditor_indexes_once_and_matches_all_five_declaration_forms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LinkAuditor opens each source file at most once and preserves exact 5-pattern matching."""
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True)
    py_file = scripts_dir / "mod.py"
    py_file.write_text(
        "def my_py_func():\n    pass\n"
        "class MyPyClass:\n    pass\n"
        "def class OverlapClass:\n    pass\n"
        "def prefix_only_longer():\n    pass\n",
        encoding="utf-8",
    )
    ts_file = scripts_dir / "mod.ts"
    ts_file.write_text(
        "function myJsFunc() {}\n"
        "const MY_CONST = 1;\n"
        "let myLet = 2;\n"
        'const typedConst: string = "x";\n',
        encoding="utf-8",
    )

    open_counts: Counter[Path] = Counter()
    real_open = builtins.open

    def _counting_open(file, *args, **kwargs):
        try:
            p = Path(file).resolve()
            if p.is_relative_to(tmp_path.resolve()):
                open_counts[p] += 1
        except (OSError, TypeError, ValueError):
            pass
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", _counting_open)

    auditor = LinkAuditor(project_root=tmp_path)
    # Intentionally pass overlapping search_dirs to assert deduplication + single read
    search_dirs = [scripts_dir, tmp_path]

    expected_true = [
        "my_py_func()",
        "MyPyClass",
        "OverlapClass",
        "myJsFunc()",
        "MY_CONST",
        "myLet",
        "prefix_only_longer()",
    ]
    expected_false = [
        "typedConst",
        "prefix_only",
        *[f"MissingSymbol{i}" for i in range(11)],
    ]

    for sym in expected_true:
        assert auditor.search_codebase_for_symbol(sym, search_dirs=search_dirs) is True
    for sym in expected_false:
        assert auditor.search_codebase_for_symbol(sym, search_dirs=search_dirs) is False

    assert open_counts[py_file.resolve()] == 1
    assert open_counts[ts_file.resolve()] == 1


def test_link_auditor_reuses_file_symbol_cache_across_skill_scopes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shared codebase files are read once across distinct skill scopes while keeping isolation."""
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True)
    shared_core = scripts_dir / "core.py"
    shared_core.write_text("def shared_helper():\n    pass\n", encoding="utf-8")

    skill1_dir = tmp_path / ".agents" / "skills" / "s1"
    (skill1_dir / "scripts").mkdir(parents=True)
    (skill1_dir / "scripts" / "a.py").write_text(
        "def skill_one_fn():\n    pass\n", encoding="utf-8"
    )
    s1_md = skill1_dir / "SKILL.md"
    s1_md.write_text("# S1\nUse `shared_helper()` and `skill_one_fn()`.\n", encoding="utf-8")

    skill2_dir = tmp_path / ".agents" / "skills" / "s2"
    (skill2_dir / "scripts").mkdir(parents=True)
    (skill2_dir / "scripts" / "b.py").write_text(
        "def skill_two_fn():\n    pass\n", encoding="utf-8"
    )
    s2_md = skill2_dir / "SKILL.md"
    s2_md.write_text(
        "# S2\nUse `shared_helper()`, `skill_two_fn()`, and `skill_one_fn()`.\n", encoding="utf-8"
    )

    open_counts: Counter[Path] = Counter()
    real_open = builtins.open

    def _counting_open(file, *args, **kwargs):
        try:
            p = Path(file).resolve()
            if p.is_relative_to(tmp_path.resolve()):
                open_counts[p] += 1
        except (OSError, TypeError, ValueError):
            pass
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", _counting_open)

    auditor = LinkAuditor(project_root=tmp_path)
    issues1 = auditor.validate_markdown_file(s1_md, search_dirs=[scripts_dir])
    issues2 = auditor.validate_markdown_file(s2_md, search_dirs=[scripts_dir])

    assert issues1["code_refs"] == []
    assert len(issues2["code_refs"]) == 1
    assert issues2["code_refs"][0][1] == "skill_one_fn()"
    assert open_counts[shared_core.resolve()] == 1
