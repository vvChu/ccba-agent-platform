"""Test Execution Speed Guard Hook for CCBA Lifecycle.

Monitors test execution speed of test files and warns if any unit test
exceeds 2.0s without @pytest.mark.slow or @pytest.mark.stress decorators.

Created by CCBA — Trung tâm Tư vấn và Ứng dụng BIM trong Xây dựng.
"""

from __future__ import annotations

import math
import os
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.eval.process_safety import get_venv_python

from .base import BaseHook, HookContext, HookResult

_CI_TRUTHY_VALUES: frozenset[str] = frozenset({"true", "1", "yes"})


def resolve_default_fast_threshold() -> float:
    """Return 3.0s on shared CI runners (matching conftest._is_truthy_ci_env) else 2.0s local."""
    try:
        from conftest import _is_truthy_ci_env

        is_ci = bool(_is_truthy_ci_env())
    except ImportError:
        ci_val = os.getenv("CI", "").strip().lower()
        gh_val = os.getenv("GITHUB_ACTIONS", "").strip().lower()
        is_ci = ci_val in _CI_TRUTHY_VALUES or gh_val in _CI_TRUTHY_VALUES
    return 3.0 if is_ci else 2.0


def parse_junit_slow_cases(
    junit_xml_path: Path, max_seconds: float
) -> tuple[int, list[tuple[str, float]]]:
    """Parse pytest JUnit XML testcase total durations (`junit_duration_report=total`)."""
    root = ET.parse(junit_xml_path).getroot()
    total = 0
    failed = 0
    slow: list[tuple[str, float]] = []
    for tc in root.iter("testcase"):
        total += 1
        cls = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        label = f"{cls}::{name}" if cls else name
        if tc.find("failure") is not None or tc.find("error") is not None:
            failed += 1
        raw_time = tc.attrib.get("time")
        if raw_time is None or not raw_time.strip():
            raise ValueError(f"Testcase '{label}' is missing required 'time' attribute.")
        duration = float(raw_time)
        if not math.isfinite(duration) or duration < 0.0:
            raise ValueError(f"Testcase '{label}' has invalid 'time' attribute: {raw_time!r}.")
        if duration > max_seconds:
            slow.append((label, duration))
    if total == 0:
        raise ValueError("JUnit XML contains 0 testcase entries.")
    if failed > 0:
        raise ValueError(f"JUnit XML contains {failed} failed/errored testcase(s).")
    slow.sort(key=lambda item: (-round(item[1], 4), item[0]))
    return total, slow


class TestSpeedHook(BaseHook):
    """Guards against test performance regressions in the fast daily loop (< 2.0s)."""

    __test__ = False
    name = "test_speed_guard"
    supported_events = ("post-tool", "pre-tool")

    def __init__(self, max_fast_seconds: float = 2.0, strict: bool = False):
        self.max_fast_seconds = max_fast_seconds
        self.strict = strict

    @staticmethod
    def has_slow_marker(file_path: Path) -> bool:
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            return "pytest.mark.slow" in content or "pytest.mark.stress" in content
        except Exception:
            return False

    def check_test_file_speed(self, test_file: Path, project_root: Path) -> tuple[bool, float, str]:
        if self.has_slow_marker(test_file):
            return True, 0.0, f"⏩ '{test_file.name}' is tagged slow/stress (Skipped speed check)"

        python_exe = get_venv_python(project_root)
        cmd = [python_exe, "-m", "pytest", str(test_file), "-q", "--maxfail=1"]

        start_time = time.perf_counter()
        try:
            res = subprocess.run(
                cmd,
                cwd=project_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=15.0,
            )
            duration = time.perf_counter() - start_time
            success = res.returncode == 0

            tagged_slow = self.has_slow_marker(test_file)
            if duration > self.max_fast_seconds and not tagged_slow:
                warning_msg = (
                    f"⚠️ [TestSpeedGuard Warning] '{test_file.name}' took {duration:.2f}s "
                    f"(> {self.max_fast_seconds}s threshold) but lacks @pytest.mark.slow decorator!"
                )
                return False, duration, warning_msg

            return success, duration, "OK"
        except subprocess.TimeoutExpired:
            duration = time.perf_counter() - start_time
            return (
                False,
                duration,
                f"⚠️ [TestSpeedGuard TIMEOUT] '{test_file.name}' timed out after {duration:.2f}s!",
            )
        except Exception as e:
            duration = time.perf_counter() - start_time
            return False, duration, f"❌ [TestSpeedGuard Error] '{test_file.name}': {e}"

    def check_all_fast_junit(
        self, project_root: Path, junit_path: Path | None = None
    ) -> tuple[bool, int, list[tuple[str, float]], str]:
        """Run one `pytest -m fast --junitxml=...` pass and enforce per-test duration SLA."""
        python_exe = get_venv_python(project_root)
        env = {k: v for k, v in os.environ.items() if k != "DATABASE_URL"}
        if junit_path is not None:
            return self._run_all_fast_to_xml(python_exe, project_root, junit_path, env)
        with tempfile.TemporaryDirectory(prefix="ccba_speed_guard_") as tmp_dir:
            return self._run_all_fast_to_xml(
                python_exe, project_root, Path(tmp_dir) / "junit_fast.xml", env
            )

    def _run_all_fast_to_xml(
        self,
        python_exe: str,
        project_root: Path,
        xml_path: Path,
        env: dict[str, str],
    ) -> tuple[bool, int, list[tuple[str, float]], str]:
        """Execute pytest fast suite into xml_path and evaluate slow test violations."""
        cmd = [
            python_exe,
            "-m",
            "pytest",
            "--allow-unscoped",
            "-m",
            "fast",
            "-o",
            "junit_duration_report=total",
            f"--junitxml={xml_path}",
            "-q",
        ]
        try:
            res = subprocess.run(
                cmd,
                cwd=project_root,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300.0,
            )
        except subprocess.TimeoutExpired:
            return False, 0, [], "pytest -m fast timed out after 300.0s."
        if res.returncode != 0 or not xml_path.is_file():
            tail = (res.stdout + "\n" + res.stderr).strip()[-800:]
            return False, 0, [], f"pytest -m fast failed (rc={res.returncode}): {tail}"
        try:
            total, slow = parse_junit_slow_cases(xml_path, self.max_fast_seconds)
        except (ET.ParseError, ValueError) as exc:
            return False, 0, [], f"Invalid JUnit XML '{xml_path}': {exc}"
        return len(slow) == 0, total, slow, ""

    @staticmethod
    def get_modified_test_files(project_root: Path) -> list[Path]:
        try:
            res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=project_root,
                capture_output=True,
                text=True,
                check=True,
            )
            modified: list[Path] = []
            for line in res.stdout.splitlines():
                parts = line.strip().split(maxsplit=1)
                if len(parts) == 2:
                    filepath = project_root / parts[1].strip()
                    if (
                        filepath.suffix == ".py"
                        and filepath.exists()
                        and filepath.name.startswith("test_")
                    ):
                        modified.append(filepath)
            return modified
        except Exception:
            return []

    def execute(self, context: HookContext) -> HookResult:
        project_root = Path(context.cwd or Path(__file__).resolve().parents[2])

        targets: list[Path] = []
        target_path = context.clean_path or context.path
        if target_path:
            p = Path(target_path)
            if not p.is_absolute():
                p = project_root / p
            if p.exists() and p.name.startswith("test_") and p.suffix == ".py":
                targets.append(p)
        else:
            targets = self.get_modified_test_files(project_root)

        if not targets:
            return HookResult(
                name=self.name,
                exit_code=0,
                message="No modified test files to check.",
            )

        warnings_count = 0
        results_list = []
        for tf in targets:
            ok, duration, msg = self.check_test_file_speed(tf, project_root)
            results_list.append({"file": str(tf.name), "duration": duration, "message": msg})
            if not ok:
                warnings_count += 1
                print(f"  {msg}")
            else:
                print(f"  ✅ '{tf.name}' passed speed check ({duration:.2f}s)")

        exit_code = 1 if (warnings_count > 0 and self.strict) else 0
        return HookResult(
            name=self.name,
            exit_code=exit_code,
            message=f"Checked {len(targets)} test file(s) ({warnings_count} warnings)",
            details={"results": results_list, "warnings_count": warnings_count},
        )
