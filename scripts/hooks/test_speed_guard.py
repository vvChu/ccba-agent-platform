"""Thin Backward-Compatible Facade for Test Speed Guard Hook.

Delegates execution to the deep ``TestSpeedHook`` class in ``scripts.hooks.speed``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

# Resilient Import for standalone vs package invocation
try:
    from .base import HookContext
    from .speed import TestSpeedHook, parse_junit_slow_cases, resolve_default_fast_threshold
except (ImportError, ValueError):
    _PROJECT_ROOT = Path(__file__).resolve().parents[2]
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))
    from scripts.hooks.base import HookContext
    from scripts.hooks.speed import (
        TestSpeedHook,
        parse_junit_slow_cases,
        resolve_default_fast_threshold,
    )

has_slow_marker = TestSpeedHook.has_slow_marker
get_modified_test_files = TestSpeedHook.get_modified_test_files


def check_test_file_speed(
    test_file: Path, project_root: Path, max_fast_seconds: float = 2.0
) -> tuple[bool, float, str]:
    hook = TestSpeedHook(max_fast_seconds=max_fast_seconds)
    return hook.check_test_file_speed(test_file, project_root)


__all__ = [
    "TestSpeedHook",
    "has_slow_marker",
    "get_modified_test_files",
    "check_test_file_speed",
    "parse_junit_slow_cases",
    "resolve_default_fast_threshold",
    "main",
]


def _parse_cli_args() -> argparse.Namespace:
    """Parse CLI arguments for the Test Speed Guard linter/hook."""
    parser = argparse.ArgumentParser(description="CCBA Test Execution Speed Guard Linter/Hook.")
    parser.add_argument("files", nargs="*", help="Specific test file(s) to check.")
    parser.add_argument(
        "--all-fast",
        action="store_true",
        help="Run the entire `-m fast` suite once via --junitxml and enforce per-test SLA.",
    )
    parser.add_argument(
        "--junitxml",
        type=Path,
        default=None,
        help="Optional JUnit XML path to evaluate (skips running pytest when combined with --all-fast).",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=None,
        help="Max allowed duration (seconds) per fast test (default: 3.0s in CI, 2.0s local).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any test exceeds threshold without @pytest.mark.slow.",
    )
    return parser.parse_args()


def _run_all_fast_cli(args: argparse.Namespace, hook: TestSpeedHook, project_root: Path) -> int:
    """Execute or evaluate `--all-fast` JUnit XML SLA check."""
    if args.junitxml is not None and args.junitxml.is_file():
        import xml.etree.ElementTree as ET

        try:
            total, slow = parse_junit_slow_cases(args.junitxml, hook.max_fast_seconds)
            ok, err_msg = len(slow) == 0, ""
        except (ET.ParseError, ValueError) as exc:
            ok, total, slow, err_msg = False, 0, [], f"Invalid JUnit XML '{args.junitxml}': {exc}"
    else:
        ok, total, slow, err_msg = hook.check_all_fast_junit(project_root, args.junitxml)

    if err_msg:
        print(f"❌ [TestSpeedGuard] {err_msg}", file=sys.stderr)
        return 1
    if not ok:
        print(
            f"⚠️ [TestSpeedGuard] {len(slow)}/{total} fast test(s) exceeded "
            f"{hook.max_fast_seconds:.1f}s (setup+call+teardown):"
        )
        for label, dur in slow:
            print(f"  - {dur:.3f}s  {label}")
        return 1 if args.strict else 0
    print(
        f"✅ [TestSpeedGuard] {total}/{total} fast tests passed SLA <= {hook.max_fast_seconds:.1f}s."
    )
    return 0


def _run_file_targets_cli(args: argparse.Namespace, hook: TestSpeedHook, project_root: Path) -> int:
    """Run file-scoped speed guard checks against explicit or git-modified test files."""
    targets: list[Path] = []
    if args.files:
        for f in args.files:
            p = Path(f) if Path(f).is_absolute() else project_root / f
            if p.exists() and p.name.startswith("test_"):
                targets.append(p)
    else:
        targets = get_modified_test_files(project_root)

    if not targets:
        print("🛡️ [TestSpeedGuard] No modified test files to check.")
        return 0

    print(f"🛡️ [TestSpeedGuard] Checking {len(targets)} test file(s) for speed compliance...")
    warnings_count = 0
    for tf in targets:
        ok, duration, msg = hook.check_test_file_speed(tf, project_root)
        if not ok:
            warnings_count += 1
            print(f"  {msg}")
        else:
            print(f"  ✅ '{tf.name}' passed speed check ({duration:.2f}s)")

    if warnings_count > 0 and args.strict:
        print(f"\n❌ [TestSpeedGuard Strict] {warnings_count} test file(s) failed speed check.")
        return 1
    return 0


def main(event: str = "post-tool", payload: dict[str, Any] | None = None) -> int:
    """CLI or hook entry point for test speed checks."""
    if sys.platform == "win32":
        import io

        for stream in (sys.stdout, sys.stderr):
            try:
                if isinstance(stream, io.TextIOWrapper):
                    stream.reconfigure(encoding="utf-8")
            except Exception:
                pass

    if sys.argv and len(sys.argv) > 1 and not payload:
        args = _parse_cli_args()
        threshold = (
            args.threshold if args.threshold is not None else resolve_default_fast_threshold()
        )
        hook = TestSpeedHook(max_fast_seconds=threshold, strict=args.strict)
        project_root = Path(__file__).resolve().parents[2]
        if args.all_fast:
            return _run_all_fast_cli(args, hook, project_root)
        return _run_file_targets_cli(args, hook, project_root)

    hook = TestSpeedHook(max_fast_seconds=resolve_default_fast_threshold())
    context = HookContext.from_payload(event, payload)
    return hook.execute(context).exit_code


if __name__ == "__main__":
    sys.exit(main())
