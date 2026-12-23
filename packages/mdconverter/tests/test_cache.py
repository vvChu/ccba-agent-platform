"""Tests for ConversionCache."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mdconverter.core.cache import ConversionCache


class TestConversionCache:
    """Test ConversionCache class."""

    def test_cache_miss_for_new_file(self, tmp_path: Path) -> None:
        """Test cache returns None for files not yet cached."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        result = cache.get(test_file)
        assert result is None

    def test_cache_hit_after_set(self, tmp_path: Path) -> None:
        """Test cache returns content after set."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        content = "# Converted Markdown\n\nTest content."
        cache.set(test_file, content, "test-tool")

        result = cache.get(test_file)
        assert result == content

    def test_cache_miss_after_file_change(self, tmp_path: Path) -> None:
        """Test cache misses when source file changes."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 original content")

        content = "# Original Conversion"
        cache.set(test_file, content, "test-tool")

        # Modify the source file
        test_file.write_bytes(b"%PDF-1.4 modified content")

        result = cache.get(test_file)
        assert result is None  # Cache miss due to content change

    def test_invalidate_removes_entry(self, tmp_path: Path) -> None:
        """Test invalidate removes cached entry."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        cache.set(test_file, "# Content", "test-tool")
        assert cache.get(test_file) is not None

        removed = cache.invalidate(test_file)
        assert removed is True
        assert cache.get(test_file) is None

    def test_invalidate_returns_false_for_missing(self, tmp_path: Path) -> None:
        """Test invalidate returns False for uncached file."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        removed = cache.invalidate(test_file)
        assert removed is False

    def test_clear_removes_all_entries(self, tmp_path: Path) -> None:
        """Test clear removes all cached conversions."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")

        # Add multiple entries
        for i in range(3):
            test_file = tmp_path / f"test{i}.pdf"
            test_file.write_bytes(f"PDF content {i}".encode())
            cache.set(test_file, f"# Content {i}", "test-tool")

        count = cache.clear()
        assert count == 3

        # Verify all cleared
        for i in range(3):
            test_file = tmp_path / f"test{i}.pdf"
            assert cache.get(test_file) is None

    def test_stats_returns_info(self, tmp_path: Path) -> None:
        """Test stats returns cache information."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        cache.set(test_file, "# Content", "test-tool")

        stats = cache.stats()
        assert stats["entries"] == 1
        assert stats["total_size_bytes"] > 0
        assert ".cache" in stats["cache_dir"]

    def test_get_file_hash_is_consistent(self, tmp_path: Path) -> None:
        """Test file hash is consistent for same content."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        hash1 = cache.get_file_hash(test_file)
        hash2 = cache.get_file_hash(test_file)

        assert hash1 == hash2
        assert len(hash1) == 32  # 32 chars (128 bits) is sufficient for this use case

    def test_get_returns_none_for_nonexistent_file(self, tmp_path: Path) -> None:
        """Test get returns None for file that doesn't exist."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")

        result = cache.get(tmp_path / "nonexistent.pdf")
        assert result is None

    def test_hit_miss_counters(self, tmp_path: Path) -> None:
        """Test cache hit/miss counters are tracked correctly."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        test_file = tmp_path / "test.pdf"
        test_file.write_bytes(b"%PDF-1.4 test content")

        # First get: miss (not cached yet)
        cache.get(test_file)
        assert cache._misses == 1
        assert cache._hits == 0

        # Set content
        cache.set(test_file, "# Cached Content", "test-tool")

        # Second get: hit
        cache.get(test_file)
        assert cache._hits == 1
        assert cache._misses == 1

        # Third get with different file: miss
        other_file = tmp_path / "other.pdf"
        other_file.write_bytes(b"%PDF-1.4 other")
        cache.get(other_file)
        assert cache._misses == 2

        # Check stats include hit/miss info
        stats = cache.stats()
        assert stats["hits"] == 1
        assert stats["misses"] == 2
        assert stats["hit_ratio"] == round(1 / 3, 3)

    def test_concurrent_set_and_get_thread_safety(self, tmp_path: Path) -> None:
        """Test concurrent set/get across threads preserves all entries in index.json."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        sources = []
        for idx in range(16):
            src = tmp_path / f"doc_{idx}.pdf"
            src.write_bytes(f"%PDF-1.4 payload {idx}".encode())
            sources.append((idx, src))

        def _write_and_read(item: tuple[int, Path]) -> tuple[int, str | None]:
            idx, path = item
            expected = f"# Document {idx}\n\nBody {idx}"
            cache.set(path, expected, "concurrent-tool")
            return idx, cache.get(path)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_write_and_read, sources))

        for idx, got in results:
            assert got == f"# Document {idx}\n\nBody {idx}"

        reloaded = ConversionCache(cache_dir=tmp_path / ".cache")
        assert reloaded.stats()["entries"] == 16
        for idx, path in sources:
            assert reloaded.get(path) == f"# Document {idx}\n\nBody {idx}"

    def test_multi_instance_shared_cache_dir_merges_index(self, tmp_path: Path) -> None:
        """Test two independent ConversionCache instances merge index entries without lost updates."""
        cache_dir = tmp_path / ".shared_cache"
        cache_a = ConversionCache(cache_dir=cache_dir)
        cache_b = ConversionCache(cache_dir=cache_dir)

        file_a = tmp_path / "a.pdf"
        file_b = tmp_path / "b.pdf"
        file_a.write_bytes(b"content-a")
        file_b.write_bytes(b"content-b")

        cache_a.set(file_a, "# Alpha", "tool-a")
        cache_b.set(file_b, "# Beta", "tool-b")

        assert cache_a.get(file_b) == "# Beta"
        assert cache_b.get(file_a) == "# Alpha"
        assert cache_b.stats()["entries"] == 2

    def test_multi_instance_invalidation_and_clear_do_not_resurrect_entries(
        self, tmp_path: Path
    ) -> None:
        """Invalidate/clear on instance B must not be resurrected by instance A's stale memory."""
        cache_dir = tmp_path / ".shared_cache"
        cache_a = ConversionCache(cache_dir=cache_dir)
        cache_b = ConversionCache(cache_dir=cache_dir)

        file_a = tmp_path / "a.pdf"
        file_b = tmp_path / "b.pdf"
        file_c = tmp_path / "c.pdf"
        file_a.write_bytes(b"payload-a")
        file_b.write_bytes(b"payload-b")
        file_c.write_bytes(b"payload-c")

        cache_a.set(file_a, "# Alpha", "tool-a")
        cache_b.set(file_b, "# Beta", "tool-b")

        assert cache_b.invalidate(file_a) is True
        # Instance A writing a new file must NOT resurrect invalidated file_a
        cache_a.set(file_c, "# Gamma", "tool-a")
        assert cache_a.stats()["entries"] == 2
        assert str(file_a.resolve()) not in ConversionCache(cache_dir=cache_dir)._index

        # Clear on instance B must be visible to instance A's stats()
        assert cache_b.clear() == 2
        assert cache_a.stats()["entries"] == 0

    def test_acquire_lock_fails_closed_on_timeout_and_supports_reentrancy(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """TimeoutError from FileMutexLock must raise (fail-closed), while same-thread nesting works."""
        import pytest

        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        # Nested _acquire_lock on the same thread must not deadlock or re-acquire FileMutexLock
        with cache._acquire_lock():
            with cache._acquire_lock():
                assert cache.stats()["entries"] == 0

        class _TimeoutMutex:
            def __init__(self, *args, **kwargs) -> None:
                pass

            def acquire(self) -> None:
                raise TimeoutError("lock busy")

            def release(self) -> None:
                pass

        monkeypatch.setattr("ccba_harness.FileMutexLock", _TimeoutMutex)
        with pytest.raises(TimeoutError, match="lock busy"):
            with cache._acquire_lock():
                pass

    def test_save_index_failure_rolls_back_cache_file_and_index(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """Failed _save_index must not leave new .md paired with old index hash (cache poisoning)."""
        cache = ConversionCache(cache_dir=tmp_path / ".cache")
        src = tmp_path / "doc.pdf"
        src.write_bytes(b"version-1")
        cache.set(src, "# Version 1", "tool")
        assert cache.get(src) == "# Version 1"

        src.write_bytes(b"version-2")
        monkeypatch.setattr(cache, "_save_index", lambda: False)
        cache.set(src, "# Version 2", "tool")

        # Revert source back to version-1: cache must still hold "# Version 1" (not poisoned "# Version 2")
        src.write_bytes(b"version-1")
        assert cache.get(src) == "# Version 1"

    def test_corrupt_index_entry_and_legacy_hash_key_handled_safely(self, tmp_path: Path) -> None:
        """Non-dict index entries must be ignored and legacy hash-only entries must still resolve."""
        import json

        cache_dir = tmp_path / ".cache"
        cache = ConversionCache(cache_dir=cache_dir)
        src = tmp_path / "legacy.pdf"
        src.write_bytes(b"legacy-payload")
        f_hash = cache.get_file_hash(src)
        (cache_dir / f"{f_hash}.md").write_text("# Legacy Content", encoding="utf-8")
        cache.index_path.write_text(
            json.dumps({str(src.resolve()): {"hash": f_hash}, "corrupt_key": "not-a-dict"}),
            encoding="utf-8",
        )

        assert cache.get(src) == "# Legacy Content"
        assert cache.stats()["entries"] == 1

    def test_index_cache_key_path_traversal_and_corrupt_utf8_handled_safely(
        self, tmp_path: Path
    ) -> None:
        """Malicious cache_key in index.json must NOT read/unlink outside cache_dir; bad UTF-8 must not crash."""
        import json

        outside_md = tmp_path / "outside.md"
        outside_md.write_text("# TOP SECRET OUTSIDE", encoding="utf-8")

        cache_dir = tmp_path / ".cache"
        cache = ConversionCache(cache_dir=cache_dir)
        src = tmp_path / "doc.pdf"
        src.write_bytes(b"doc-payload")
        f_hash = cache.get_file_hash(src)

        cache.index_path.write_text(
            json.dumps({str(src.resolve()): {"hash": f_hash, "cache_key": "../outside"}}),
            encoding="utf-8",
        )

        # CWE-22: get() must NOT read outside.md; invalidate() and clear() must NOT unlink outside.md
        assert cache.get(src) is None
        cache.invalidate(src)
        assert outside_md.exists(), "invalidate() deleted a file outside cache_dir!"

        cache.index_path.write_text(
            json.dumps({str(src.resolve()): {"hash": f_hash, "cache_key": "../outside"}}),
            encoding="utf-8",
        )
        cache.clear()
        assert outside_md.exists(), "clear() deleted a file outside cache_dir!"

        # Corrupt non-UTF8 cache file must treat get() as miss and allow set() to overwrite cleanly
        cache.set(src, "# Valid", "tool")
        cache_file = cache_dir / f"{cache._get_cache_key(src)}.md"
        cache_file.write_bytes(b"\xff\xfe\x80\x81")
        assert cache.get(src) is None
        cache.set(src, "# Recovered", "tool")
        assert cache.get(src) == "# Recovered"

    def test_multiprocessing_concurrent_writes_preserve_all_entries(self, tmp_path: Path) -> None:
        """Real multi-process writers sharing cache_dir must serialize via FileMutexLock without losing entries."""
        import os
        import subprocess
        import sys

        cache_dir = tmp_path / ".mp_cache"
        files = []
        for idx in range(4):
            f = tmp_path / f"doc_{idx}.pdf"
            f.write_bytes(f"mp-payload-{idx}".encode())
            files.append((str(cache_dir), str(f), f"# MP Doc {idx}"))

        pkg_root = Path(__file__).resolve().parents[1]
        repo_root = pkg_root.parents[1]
        worker_env = dict(os.environ)
        worker_paths = [
            str(pkg_root / "src"),
            str(repo_root / "packages" / "ccba-harness" / "src"),
        ]
        existing = worker_env.get("PYTHONPATH", "")
        worker_env["PYTHONPATH"] = os.pathsep.join(
            [*worker_paths, existing] if existing else worker_paths
        )
        worker_code = (
            "import sys; from pathlib import Path; "
            "from mdconverter.core.cache import ConversionCache; "
            "ConversionCache(cache_dir=Path(sys.argv[1])).set(Path(sys.argv[2]), sys.argv[3], 'mp-worker')"
        )
        procs = [
            subprocess.Popen([sys.executable, "-c", worker_code, *args], env=worker_env)
            for args in files
        ]
        for p in procs:
            assert p.wait(timeout=15) == 0

        verifier = ConversionCache(cache_dir=cache_dir)
        assert verifier.stats()["entries"] == 4
        for _, f_str, expected in files:
            assert verifier.get(Path(f_str)) == expected
