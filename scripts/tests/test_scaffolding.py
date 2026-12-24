"""Unit Tests for CCBA Scaffolding Tools (ADR-020).

Tests ArchStatsUpdater and RepomixPackager along with backward-compatible forwarding facades.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts.scaffolding import (
    ArchStatsUpdater,
    RepomixPackager,
    run_repomix_pack,
)
from scripts.security.repomix_pack import run_repomix


class TestArchStatsUpdater(unittest.TestCase):
    def test_get_counts_structure(self) -> None:
        updater = ArchStatsUpdater()
        counts = updater.get_counts()
        self.assertIn("SKILL_COUNT", counts)
        self.assertIn("WORKFLOW_COUNT", counts)
        self.assertIn("PACKAGE_COUNT", counts)
        self.assertTrue(counts["SKILL_COUNT"].isdigit())
        self.assertTrue(counts["WORKFLOW_COUNT"].isdigit())
        self.assertTrue(counts["PACKAGE_COUNT"].isdigit())

    def test_update_file_marker_replacement(self) -> None:
        updater = ArchStatsUpdater()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_doc = Path(tmpdir) / "README.md"
            tmp_doc.write_text(
                "Total Skills: <!-- SKILL_COUNT_START -->10<!-- SKILL_COUNT_END -->\n"
                "Total Workflows: <!-- WORKFLOW_COUNT_START -->5<!-- WORKFLOW_COUNT_END -->\n",
                encoding="utf-8",
            )

            counts = {"SKILL_COUNT": "42", "WORKFLOW_COUNT": "15", "PACKAGE_COUNT": "8"}
            changed = updater.update_file(tmp_doc, counts)
            self.assertTrue(changed)

            new_content = tmp_doc.read_text(encoding="utf-8")
            self.assertIn("<!-- SKILL_COUNT_START -->42<!-- SKILL_COUNT_END -->", new_content)
            self.assertIn("<!-- WORKFLOW_COUNT_START -->15<!-- WORKFLOW_COUNT_END -->", new_content)

            # Idempotent re-run with same counts returns False
            changed_again = updater.update_file(tmp_doc, counts)
            self.assertFalse(changed_again)

    def test_update_all_documents_with_mock_targets(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            updater = ArchStatsUpdater(project_root=tmp_path)

            doc1 = tmp_path / "PLATFORM.md"
            doc1.write_text(
                "Skills: <!-- SKILL_COUNT_START -->999<!-- SKILL_COUNT_END -->", encoding="utf-8"
            )

            counts, modified = updater.update_all_documents(docs=[doc1])
            self.assertEqual(len(modified), 1)
            self.assertIn("SKILL_COUNT", counts)

    def test_root_facade_cli_entry_point(self) -> None:
        """Verify scripts.update_arch_stats exposes a callable main entry point."""
        import scripts.update_arch_stats as root_shim

        self.assertTrue(callable(getattr(root_shim, "main", None)))

    def test_get_counts_includes_seam_card_count_when_present(self) -> None:
        """Verify SEAM_CARD_COUNT matches cards list length when seam-contracts.yaml exists."""
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            (tmp_path / "seam-contracts.yaml").write_text(
                "version: 1\ncards:\n  - id: a\n  - id: b\n",
                encoding="utf-8",
            )
            counts = ArchStatsUpdater(project_root=tmp_path).get_counts()
            self.assertEqual(counts["SEAM_CARD_COUNT"], "2")

    def test_get_counts_omits_seam_card_count_when_missing(self) -> None:
        """Verify Spokes/workspaces without seam-contracts.yaml omit SEAM_CARD_COUNT."""
        with tempfile.TemporaryDirectory() as tmpdir:
            counts = ArchStatsUpdater(project_root=Path(tmpdir)).get_counts()
            self.assertNotIn("SEAM_CARD_COUNT", counts)

    def test_get_counts_fails_closed_on_invalid_seam_contracts(self) -> None:
        """Verify malformed YAML or invalid schema raises ValueError instead of swallowing."""
        bad_payloads = [
            "cards: [unclosed",
            "- list-root",
            "version: 1\nother: []\n",
            "version: 1\ncards: not-a-list\n",
        ]
        for payload in bad_payloads:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_path = Path(tmpdir)
                (tmp_path / "seam-contracts.yaml").write_text(payload, encoding="utf-8")
                with self.assertRaises(ValueError):
                    ArchStatsUpdater(project_root=tmp_path).get_counts()


class TestRepomixPackager(unittest.TestCase):
    def setUp(self) -> None:
        self.packager = RepomixPackager()

    def test_build_config_schema(self) -> None:
        out_file = Path("dist/pack.xml")
        config = self.packager.build_config(out_file, exclude_patterns=["*.tmp", "custom_dir"])

        self.assertEqual(config["output"]["style"], "xml")
        self.assertTrue(config["output"]["parsable"])
        self.assertTrue(config["ignore"]["useGitignore"])

        patterns = config["ignore"]["customPatterns"]
        self.assertIn("node_modules", patterns)
        self.assertIn("*.tmp", patterns)
        self.assertIn("custom_dir", patterns)

    def test_check_npx_available_resilience(self) -> None:
        # Fast unit test with mocked subprocess
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            self.assertTrue(self.packager.check_npx_available())
            self.assertFalse(mock_run.call_args.kwargs.get("shell", True))

            mock_run.side_effect = FileNotFoundError()
            self.assertFalse(self.packager.check_npx_available())

    def test_windows_npx_resolution_and_pack_shell_false(self) -> None:
        from scripts.scaffolding.repomix import _resolve_npx_executable

        with (
            patch("scripts.scaffolding.repomix.sys.platform", "win32"),
            patch("scripts.scaffolding.repomix.shutil.which", side_effect=["C:/nodejs/npx.cmd"]),
        ):
            self.assertEqual(_resolve_npx_executable(), "C:/nodejs/npx.cmd")

        with tempfile.TemporaryDirectory() as tmpdir:
            src_dir = Path(tmpdir)
            out_file = src_dir / "out.xml"
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0)
                ok = self.packager.pack(src_dir, out_file)
                self.assertTrue(ok)
                self.assertFalse(mock_run.call_args.kwargs.get("shell", True))

    def test_security_facade_backward_compatibility(self) -> None:
        self.assertTrue(callable(run_repomix))
        self.assertTrue(callable(run_repomix_pack))


if __name__ == "__main__":
    unittest.main()
