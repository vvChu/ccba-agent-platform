"""Fast unit tests for TestSpeedHook JUnit XML SLA parsing and CI threshold scaling."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.hooks.speed import (
    TestSpeedHook,
    parse_junit_slow_cases,
    resolve_default_fast_threshold,
)

pytestmark = [pytest.mark.fast, pytest.mark.unit]


def test_resolve_default_fast_threshold_local_vs_ci(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return 2.0s locally and 3.0s on shared CI runners (CI / GITHUB_ACTIONS)."""
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert resolve_default_fast_threshold() == 2.0

    monkeypatch.setenv("CI", "true")
    assert resolve_default_fast_threshold() == 3.0

    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("GITHUB_ACTIONS", "1")
    assert resolve_default_fast_threshold() == 3.0


def test_parse_junit_slow_cases_deterministic_sort(tmp_path: Path) -> None:
    """Flag testcases exceeding threshold with deterministic (-round(time, 4), label) sorting."""
    xml_path = tmp_path / "junit.xml"
    xml_path.write_text(
        '<?xml version="1.0" encoding="utf-8"?>'
        '<testsuite name="pytest" tests="4">'
        '<testcase classname="pkg.test_a" name="test_fast" time="0.250" />'
        '<testcase classname="pkg.test_b" name="test_slow_z" time="2.500" />'
        '<testcase classname="pkg.test_a" name="test_slow_a" time="2.500" />'
        '<testcase classname="pkg.test_c" name="test_slow_top" time="3.100" />'
        "</testsuite>",
        encoding="utf-8",
    )
    total, slow = parse_junit_slow_cases(xml_path, max_seconds=2.0)
    assert total == 4
    assert slow == [
        ("pkg.test_c::test_slow_top", 3.1),
        ("pkg.test_a::test_slow_a", 2.5),
        ("pkg.test_b::test_slow_z", 2.5),
    ]


def test_parse_junit_slow_cases_rejects_empty_missing_time_and_failure(tmp_path: Path) -> None:
    """Reject empty XML, missing/invalid time attributes, and failed/errored testcases."""
    empty_xml = tmp_path / "empty.xml"
    empty_xml.write_text('<testsuite tests="0" />', encoding="utf-8")
    with pytest.raises(ValueError, match="0 testcase"):
        parse_junit_slow_cases(empty_xml, max_seconds=2.0)

    no_time_xml = tmp_path / "no_time.xml"
    no_time_xml.write_text(
        '<testsuite><testcase classname="x" name="t_notime" /></testsuite>', encoding="utf-8"
    )
    with pytest.raises(ValueError, match="missing required 'time'"):
        parse_junit_slow_cases(no_time_xml, max_seconds=2.0)

    failed_xml = tmp_path / "failed.xml"
    failed_xml.write_text(
        '<testsuite><testcase classname="x" name="t_fail" time="0.1"><failure /></testcase></testsuite>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="1 failed/errored"):
        parse_junit_slow_cases(failed_xml, max_seconds=2.0)


def test_check_all_fast_junit_fails_on_pytest_error_or_slow_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fail closed on rc!=0, missing duration-report flag, empty XML, or slow testcase."""
    import subprocess

    xml_path = tmp_path / "junit_fast.xml"
    hook = TestSpeedHook(max_fast_seconds=2.0, strict=True)
    seen_cmds: list[list[str]] = []

    def _fake_fail(
        cmd: list[str], *_args: object, **_kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(list(cmd))
        return subprocess.CompletedProcess(args=[], returncode=2, stdout="", stderr="boom")

    monkeypatch.setattr(subprocess, "run", _fake_fail)
    ok, total, slow, err = hook.check_all_fast_junit(tmp_path, junit_path=xml_path)
    assert not ok and total == 0 and slow == [] and "rc=2" in err
    assert "-o" in seen_cmds[0] and "junit_duration_report=total" in seen_cmds[0]

    def _fake_slow(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        xml_path.write_text(
            '<testsuite><testcase classname="x" name="t_slow" time="2.75" /></testsuite>',
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="1 passed", stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_slow)
    ok2, total2, slow2, err2 = hook.check_all_fast_junit(tmp_path, junit_path=xml_path)
    assert not ok2 and total2 == 1 and slow2 == [("x::t_slow", 2.75)] and err2 == ""

    def _fake_empty(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        xml_path.write_text('<testsuite tests="0" />', encoding="utf-8")
        return subprocess.CompletedProcess(args=[], returncode=0, stdout="0 ran", stderr="")

    monkeypatch.setattr(subprocess, "run", _fake_empty)
    ok3, total3, slow3, err3 = hook.check_all_fast_junit(tmp_path, junit_path=xml_path)
    assert not ok3 and total3 == 0 and slow3 == [] and "0 testcase" in err3
