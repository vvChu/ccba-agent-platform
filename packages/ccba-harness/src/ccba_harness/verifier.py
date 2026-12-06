"""verifier.py - Deterministic Verification Gate for Patches and Test Runners.

Provides machine-evaluated exit-code verification to eliminate AI Agent Premature
Completion and Self-Certification (ADR-0035, ADR-0057, P0.2 Wayfinder Milestone).

Supports:
- Sequential command execution with millisecond timing.
- Safe timeout handling and error snippet extraction.
- Cross-platform subprocess execution (Windows, Linux, macOS).
- Markdown & JSON reporting for CI/CD gates and Antigravity artifacts.
"""

from __future__ import annotations

import glob as glob_module
import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from http.client import HTTPConnection, HTTPException, InvalidURL
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SKILL_CONTRACT_TEST_PATHS: tuple[str, ...] = (
    "tests/governance/test_skills_docs_integrity.py",
    "tests/governance/test_statechart_anti_lie.py",
    "tests/governance/test_skill_scaffolding_and_gpi.py",
    "tests/governance/test_taxonomy_integrity.py",
    "tests/governance/test_orchestrator_parity.py",
    "tests/governance/test_skill_taxonomy_and_gates.py",
    "tests/governance/test_workflow_script_parity.py",
    "tests/governance/test_verification_harness_dogfood.py",
    "tests/test_upstream_workflows.py",
    "tests/test_create_pr_workflow.py",
    "tests/test_agent_execution_guardrails.py",
)

_GIT_ENV_STRIP_KEYS: tuple[str, ...] = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
)


@dataclass
class CommandResult:
    """Execution outcome for a single CLI command."""

    command: str
    exit_code: int
    passed: bool
    duration_ms: float
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    error_message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert result to JSON-serializable dictionary."""
        return asdict(self)


@dataclass
class PatchVerificationReport:
    """Aggregated verification report across multiple commands."""

    all_passed: bool
    total_commands: int
    passed_count: int
    failed_count: int
    total_duration_ms: float
    results: list[CommandResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert report to JSON-serializable dictionary."""
        return {
            "all_passed": self.all_passed,
            "total_commands": self.total_commands,
            "passed_count": self.passed_count,
            "failed_count": self.failed_count,
            "total_duration_ms": round(self.total_duration_ms, 2),
            "results": [r.to_dict() for r in self.results],
        }

    def to_markdown(self) -> str:
        """Render report as a clean GitHub-Flavored Markdown document."""
        status_badge = "✅ ALL PASSED" if self.all_passed else "❌ VERIFICATION FAILED"
        lines: list[str] = [
            f"# 🛡️ Deterministic Patch Verification Report: {status_badge}",
            "",
            f"- **Overall Status:** {'PASS' if self.all_passed else 'FAIL'}",
            f"- **Commands Executed:** {self.passed_count}/{self.total_commands} passed",
            f"- **Total Duration:** {self.total_duration_ms:.1f} ms",
            "",
            "## Command Execution Details",
            "",
            "| Status | Exit Code | Duration | Command |",
            "| :---: | :---: | :---: | :--- |",
        ]

        for r in self.results:
            st = "PASS" if r.passed else ("TIMEOUT" if r.timed_out else "FAIL")
            lines.append(f"| {st} | {r.exit_code} | {r.duration_ms:.1f}ms | `{r.command}` |")

        # Add error details if any failed
        failed_results = [r for r in self.results if not r.passed]
        if failed_results:
            lines.extend(["", "## Failure Diagnostics", ""])
            for f in failed_results:
                lines.append(f"### ❌ Command: `{f.command}`")
                lines.append(f"- **Exit Code:** {f.exit_code}")
                if f.timed_out:
                    lines.append(f"- **Timeout:** Command timed out after {f.duration_ms:.1f}ms")
                if f.error_message:
                    lines.append(f"- **Error:** {f.error_message}")
                if f.stderr.strip():
                    lines.extend(
                        [
                            "- **Stderr Snippet:**",
                            "```text",
                            f.stderr.strip()[:1000],
                            "```",
                        ]
                    )
                elif f.stdout.strip():
                    lines.extend(
                        [
                            "- **Stdout Snippet:**",
                            "```text",
                            f.stdout.strip()[:1000],
                            "```",
                        ]
                    )
                lines.append("")

        return "\n".join(lines).strip() + "\n"


def shell_command_to_argv(command: str, cwd: Path | str | None = None) -> list[str]:
    """Split a command string into argv and expand shell-style globs without shell=True.

    Preset commands historically relied on the shell to expand patterns like
    ``test_tuner*.py``. With ``shell=False`` we must expand those ourselves relative
    to ``cwd`` (or the process cwd when unset).
    """
    is_win = sys.platform == "win32"
    raw_argv = shlex.split(command, posix=(not is_win))
    argv = (
        [
            arg[1:-1] if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in ('"', "'") else arg
            for arg in raw_argv
        ]
        if is_win
        else raw_argv
    )
    base = Path(cwd) if cwd else Path.cwd()
    expanded: list[str] = []
    for idx, arg in enumerate(argv):
        prev = argv[idx - 1] if idx > 0 else ""
        if prev not in ("-c", "-k", "-m") and any(ch in arg for ch in "*?"):
            matches = sorted(glob_module.glob(arg, root_dir=str(base)))
            expanded.extend(matches if matches else [arg])
        else:
            expanded.append(arg)
    return expanded


def _execute_single_command(
    command: str,
    cwd: Path | str | None,
    timeout: float,
) -> CommandResult:
    """Execute a single shell command and return its structured CommandResult."""
    start_time = time.perf_counter()
    try:
        # Prefer argv + shell=False to avoid shell metacharacter injection.
        argv = shell_command_to_argv(command, cwd=cwd)
        proc = subprocess.run(
            argv,
            shell=False,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return CommandResult(
            command=command,
            exit_code=proc.returncode,
            passed=(proc.returncode == 0),
            duration_ms=round(duration_ms, 2),
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
    except subprocess.TimeoutExpired as exc:
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        stdout_text = (
            exc.stdout
            if isinstance(exc.stdout, str)
            else (exc.stdout or b"").decode("utf-8", errors="replace")
        )
        stderr_text = (
            exc.stderr
            if isinstance(exc.stderr, str)
            else (exc.stderr or b"").decode("utf-8", errors="replace")
        )
        return CommandResult(
            command=command,
            exit_code=124,
            passed=False,
            duration_ms=round(duration_ms, 2),
            stdout=stdout_text,
            stderr=stderr_text,
            timed_out=True,
            error_message=f"Command exceeded timeout limit of {timeout}s",
        )
    except Exception as err:
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return CommandResult(
            command=command,
            exit_code=1,
            passed=False,
            duration_ms=round(duration_ms, 2),
            error_message=str(err),
        )


def verify_document_artifact(
    target_path: Path | str,
    min_bytes: int = 100,
    required_headings: Sequence[str] | None = None,
    cwd: Path | str | None = None,
) -> CommandResult:
    """Deterministically verify a document artifact's presence, size, and headings.

    Args:
        target_path: Path to the document (.md, .docx, .pdf, etc.).
        min_bytes: Minimum expected file size in bytes (default 100).
        required_headings: Optional list of heading strings that must appear.
        cwd: Base directory to resolve relative paths against.

    Returns:
        CommandResult with exit_code 0 if valid, 1 otherwise.
    """
    start_time = time.perf_counter()
    path_obj = Path(target_path)
    if not path_obj.is_absolute() and cwd:
        path_obj = (Path(cwd) / path_obj).resolve()
    else:
        path_obj = path_obj.resolve()

    cmd_display = f"verify-doc --target {target_path} --min-bytes {min_bytes}"
    if required_headings:
        cmd_display += f" --required-headings '{','.join(required_headings)}'"

    if not path_obj.exists():
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return CommandResult(
            command=cmd_display,
            exit_code=1,
            passed=False,
            duration_ms=round(duration_ms, 2),
            error_message=f"Artifact not found: {path_obj}",
        )

    if not path_obj.is_file():
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return CommandResult(
            command=cmd_display,
            exit_code=1,
            passed=False,
            duration_ms=round(duration_ms, 2),
            error_message=f"Artifact path is a directory, not a file: {path_obj}",
        )

    file_size = path_obj.stat().st_size
    if file_size < min_bytes:
        duration_ms = (time.perf_counter() - start_time) * 1000.0
        return CommandResult(
            command=cmd_display,
            exit_code=1,
            passed=False,
            duration_ms=round(duration_ms, 2),
            error_message=f"Artifact size ({file_size} bytes) is below minimum threshold of {min_bytes} bytes",
        )

    if required_headings and path_obj.suffix.lower() == ".md":
        try:
            content = path_obj.read_text(encoding="utf-8", errors="replace").lower()
            missing_headings: list[str] = []
            for h in required_headings:
                h_clean = h.strip().lower()
                if h_clean and h_clean not in content:
                    missing_headings.append(h)
            if missing_headings:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                return CommandResult(
                    command=cmd_display,
                    exit_code=1,
                    passed=False,
                    duration_ms=round(duration_ms, 2),
                    error_message=f"Artifact is missing required heading(s): {', '.join(missing_headings)}",
                )
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            return CommandResult(
                command=cmd_display,
                exit_code=1,
                passed=False,
                duration_ms=round(duration_ms, 2),
                error_message=f"Failed to read artifact content: {exc}",
            )

    duration_ms = (time.perf_counter() - start_time) * 1000.0
    return CommandResult(
        command=cmd_display,
        exit_code=0,
        passed=True,
        duration_ms=round(duration_ms, 2),
        stdout=f"Artifact verified: {path_obj.name} ({file_size} bytes)",
    )


def _resolve_code_preset_commands(
    target_str: str,
    python_exec: str,
    cwd: Path | str | None = None,
) -> list[str]:
    """Resolves the 'code' verification preset into ruff, mypy, and pytest commands."""
    if not target_str:
        return [
            f"{python_exec} -m ruff check .",
            f"{python_exec} -m ruff format --check .",
            f"{python_exec} -m pytest tests/ -q",
        ]
    ws_root = Path(cwd).resolve() if cwd else Path.cwd().resolve()
    t_path = Path(target_str)
    resolved_target = t_path.resolve() if t_path.is_absolute() else (ws_root / t_path).resolve()
    q_target = shlex.quote(t_path.as_posix())
    src_raw = (
        (t_path / "src").as_posix() + "/"
        if (resolved_target / "src").exists()
        else t_path.as_posix()
    )
    src_str = shlex.quote(src_raw)
    if resolved_target.is_file() and not resolved_target.name.startswith("test_"):
        from ccba_harness.blast_radius import recommend_tests

        try:
            rel_target = resolved_target.relative_to(ws_root).as_posix()
        except ValueError:
            rel_target = t_path.as_posix()
        rec_paths = [p for p in recommend_tests([rel_target], ws_root) if (ws_root / p).exists()]
        tests_str = " ".join(shlex.quote(p) for p in rec_paths) if rec_paths else q_target
    else:
        raw_tests = (
            (t_path / "tests").as_posix()
            if (resolved_target / "tests").exists()
            else t_path.as_posix()
        )
        tests_str = shlex.quote(raw_tests)
    return [
        f"{python_exec} -m ruff check {q_target}",
        f"{python_exec} -m ruff format --check {q_target}",
        f"{python_exec} -m mypy {src_str} --follow-imports=silent",
        f"{python_exec} -m pytest {tests_str} -q",
    ]


def _git_clean_env() -> dict[str, str]:
    """Return environment copy stripped of hook git variables for cwd isolation."""
    return {k: v for k, v in os.environ.items() if k not in _GIT_ENV_STRIP_KEYS}


def resolve_workspace_toplevel_and_hub(cwd: Path | str | None = None) -> tuple[Path, bool]:
    """Resolve git toplevel root and detect whether the origin remote is the Hub repo."""
    raw = Path(cwd).resolve() if cwd else Path.cwd().resolve()
    probe_dir = raw if raw.is_dir() else raw.parent
    if not probe_dir.is_dir():
        return probe_dir, False

    env = _git_clean_env()
    try:
        top_res = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(probe_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return probe_dir, False

    if top_res.returncode != 0 or not top_res.stdout.strip():
        return probe_dir, False

    ws_root = Path(top_res.stdout.strip()).resolve()
    try:
        remote_res = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=str(ws_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        is_hub = (remote_res.returncode == 0) and ("ccba-agent-platform" in remote_res.stdout)
    except (OSError, subprocess.SubprocessError):
        is_hub = False
    return ws_root, is_hub


def _resolve_skill_contract_targets(
    ws_root: Path,
    is_hub: bool,
    paths: Sequence[str] = SKILL_CONTRACT_TEST_PATHS,
) -> list[str]:
    """Filter SSOT skill contract test paths, failing closed on Hub if any are absent."""
    existing = [p for p in paths if (ws_root / p).is_file()]
    missing = [p for p in paths if not (ws_root / p).is_file()]
    if is_hub and missing:
        raise ValueError(
            f"Missing required Hub skill contract test path(s) at {ws_root}: {', '.join(missing)}"
        )
    if missing:
        print(
            f"[verify-patch] Skipping absent skill contract test path(s) under {ws_root}: {', '.join(missing)}",
            file=sys.stderr,
        )
    return existing


def _build_pytest_command(python_exec: str, ws_root: Path, targets: Sequence[str]) -> str:
    """Build deterministic pytest command anchored to ws_root/pyproject.toml when present."""
    pyproject = ws_root / "pyproject.toml"
    cfg_part = f"-c {shlex.quote(pyproject.as_posix())} " if pyproject.is_file() else ""
    target_args = " ".join(shlex.quote(t) for t in targets)
    return f"{python_exec} -m pytest {cfg_part}{target_args} -q"


def _resolve_ci_preset_commands(
    python_exec: str,
    cwd: Path | str | None = None,
) -> list[str]:
    """Resolve the 'ci' verification preset including monorepo strict mypy and SSOT tests."""
    ws_root, is_hub = resolve_workspace_toplevel_and_hub(cwd)
    verified_paths = _resolve_skill_contract_targets(ws_root, is_hub, SKILL_CONTRACT_TEST_PATHS)
    root_skill_targets = [p for p in verified_paths if not p.startswith("tests/governance/")]
    pytest_targets = [
        "packages/ccba-harness/tests/test_telemetry.py",
        "packages/ccba-harness/tests/test_verify_patch.py",
        "tests/governance/",
        *root_skill_targets,
    ]
    return [
        f"{python_exec} -m ruff check packages/ scripts/governance/ tests/governance/",
        f"{python_exec} -m ruff format --check packages/ scripts/governance/ tests/governance/",
        f"{python_exec} -m mypy packages/*/src --follow-imports=silent",
        _build_pytest_command(python_exec, ws_root, pytest_targets),
        f"{python_exec} scripts/validate_skills.py --enforce-gpi",
        f"{python_exec} scripts/governance/compile_catalog.py --check",
        f"{python_exec} scripts/sync_hub_adr_matrix.py --check",
    ]


def _resolve_skill_preset_commands(
    target_str: str,
    python_exec: str,
    cwd: Path | str | None = None,
) -> list[str]:
    """Resolve the 'skill' verification preset into static checks and SSOT pytest contracts."""
    if target_str:
        t_path = Path(target_str)
        skill_file = (t_path / "SKILL.md").as_posix() if t_path.is_dir() else t_path.as_posix()
        validate_cmd = f"{python_exec} scripts/validate_skills.py --file {skill_file} --enforce-gpi"
    else:
        validate_cmd = f"{python_exec} scripts/validate_skills.py --enforce-gpi"
    cmds = [
        validate_cmd,
        f"{python_exec} scripts/governance/compile_catalog.py --check",
        f"{python_exec} scripts/sync_hub_adr_matrix.py --check",
    ]
    ws_root, is_hub = resolve_workspace_toplevel_and_hub(cwd)
    contract_targets = _resolve_skill_contract_targets(ws_root, is_hub, SKILL_CONTRACT_TEST_PATHS)
    if contract_targets:
        cmds.append(_build_pytest_command(python_exec, ws_root, contract_targets))
    return cmds


def _resolve_domain_preset_commands(p: str, target_str: str, python_exec: str) -> list[str] | None:
    """Resolve adr, telemetry, eval, or lexicon verification preset commands."""
    if p == "adr":
        return [
            f"{python_exec} -m pytest tests/governance/test_adr.py tests/governance/test_sync_adr_matrix.py -q",
        ]
    if p == "telemetry":
        cmds = [
            f"{python_exec} -m pytest packages/ccba-harness/tests/test_telemetry.py tests/governance/test_subagent_telemetry.py -q",
        ]
        if target_str:
            cmds.append(
                f"{python_exec} scripts/governance/subagent_telemetry.py budget-check {Path(target_str).as_posix()} --max-tokens 5000000"
            )
        return cmds
    if p == "eval":
        cmds = [
            f"{python_exec} -m pytest packages/ccba-harness/tests/test_evals_engine.py packages/ccba-harness/tests/test_tuner*.py packages/ccba-harness/tests/test_slicing.py packages/ccba-harness/tests/test_legal_index.py packages/ccba-harness/tests/test_uniclass.py packages/ccba-harness/tests/test_sandbox.py packages/ccba-harness/tests/test_miner.py packages/ccba-harness/tests/test_simulators_modular.py -q",
        ]
        if target_str:
            flag = (
                "--dataset"
                if target_str.endswith(".json") or Path(target_str).is_file()
                else "--skill"
            )
            cmds.append(f"{python_exec} -m ccba_harness eval {flag} {target_str}")
        return cmds
    if p == "lexicon":
        target_path = target_str if target_str else ".agents/proposals"
        return [
            f"{python_exec} scripts/lint_construction_terminology.py --path {target_path} --check",
        ]
    return None


def resolve_preset_commands(
    preset: str,
    target: Path | str | None = None,
    min_bytes: int = 100,
    required_headings: Sequence[str] | None = None,
    python_exec: str = "python",
    cwd: Path | str | None = None,
) -> list[str]:
    """Resolve a verification preset into deterministic command strings.

    Args:
        preset: Preset identifier ('code', 'doc', 'skill', 'adr', 'telemetry', 'ci', 'eval', 'lexicon').
        target: Target file or directory path.
        min_bytes: Minimum bytes for 'doc' preset.
        required_headings: List of headings required for 'doc' preset.
        python_exec: Python executable name or path.
        cwd: Optional workspace root directory used to resolve single-file test targets.

    Returns:
        List of executable command strings.
    """
    p = preset.strip().lower()
    target_str = str(target).strip() if target else ""

    if (not python_exec or python_exec == "python") and (
        sys.prefix != getattr(sys, "base_prefix", sys.prefix) or shutil.which("python") is None
    ):
        python_exec = sys.executable

    if p == "code":
        return _resolve_code_preset_commands(target_str, python_exec, cwd=cwd)
    if p == "doc":
        if not target_str:
            raise ValueError("Preset 'doc' requires a target file path (--target <file>).")
        target_posix = Path(target_str).as_posix()
        doc_cmd = f"{python_exec} -m ccba_harness verify-doc --target {target_posix} --min-bytes {min_bytes}"
        if required_headings:
            doc_cmd += f' --required-headings "{",".join(required_headings)}"'
        return [doc_cmd]
    if p == "skill":
        return _resolve_skill_preset_commands(target_str, python_exec, cwd=cwd)
    if p == "ci":
        return _resolve_ci_preset_commands(python_exec, cwd=cwd)
    if (domain_cmds := _resolve_domain_preset_commands(p, target_str, python_exec)) is not None:
        return domain_cmds

    raise ValueError(
        f"Unknown verification preset: '{preset}'. Supported presets: 'code', 'doc', 'skill', 'adr', 'telemetry', 'ci', 'eval', 'lexicon'."
    )


def _collect_scheduled_commands(
    commands: Sequence[str] | None,
    preset: str | None,
    target: Path | str | None,
    min_bytes: int,
    required_headings: Sequence[str] | None,
    cwd: Path | str | None,
) -> list[tuple[str, Path | str | None]]:
    """Pair caller and preset commands with their appropriate execution working directories."""
    scheduled: list[tuple[str, Path | str | None]] = [(cmd, cwd) for cmd in (commands or ())]
    if not preset:
        return scheduled
    preset_cmds = resolve_preset_commands(
        preset=preset,
        target=target,
        min_bytes=min_bytes,
        required_headings=required_headings,
        cwd=cwd,
    )
    preset_cwd: Path | str | None = (
        resolve_workspace_toplevel_and_hub(cwd)[0]
        if preset.strip().lower() in ("skill", "ci")
        else cwd
    )
    scheduled.extend((cmd, preset_cwd) for cmd in preset_cmds)
    return scheduled


def verify_patch_execution(
    commands: Sequence[str] | None = None,
    preset: str | None = None,
    target: Path | str | None = None,
    min_bytes: int = 100,
    required_headings: Sequence[str] | None = None,
    cwd: Path | str | None = None,
    timeout: float = 180.0,
    fail_fast: bool = False,
) -> PatchVerificationReport:
    """Execute verification commands and aggregate into a deterministic report."""
    scheduled = _collect_scheduled_commands(
        commands=commands,
        preset=preset,
        target=target,
        min_bytes=min_bytes,
        required_headings=required_headings,
        cwd=cwd,
    )
    results: list[CommandResult] = []
    total_duration_ms = 0.0

    for cmd, cmd_cwd in scheduled:
        cleaned_cmd = cmd.strip()
        if not cleaned_cmd:
            continue
        res = _execute_single_command(cleaned_cmd, cwd=cmd_cwd, timeout=timeout)
        results.append(res)
        total_duration_ms += res.duration_ms
        if fail_fast and not res.passed:
            break

    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count
    all_passed = (failed_count == 0) and (len(results) > 0)

    return PatchVerificationReport(
        all_passed=all_passed,
        total_commands=len(results),
        passed_count=passed_count,
        failed_count=failed_count,
        total_duration_ms=round(total_duration_ms, 2),
        results=results,
    )


def compute_file_lf_sha256(path: Path) -> str:
    """Compute LF-normalized SHA-256 hex digest of a file for cross-OS parity."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _is_git_shallow_repo(repo_root: Path) -> bool:
    """Return True when repo_root is a shallow git clone (e.g., CI fetch-depth: 1)."""
    res = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and res.stdout.strip().lower() == "true"


def check_harness_git_provenance(
    repo_root: Path,
    sync_commit: str,
    covered_paths: Sequence[str],
    expected_sha256: Mapping[str, str] | None = None,
) -> list[str]:
    """Verify covered_paths via LF SHA-256 and reachable sync_commit (fail-closed)."""
    drifted: list[str] = []
    sha_map = expected_sha256 or {}
    has_full_sha_map = bool(sha_map) and all(p in sha_map for p in covered_paths)

    if sha_map:
        for rel_path in covered_paths:
            exp_hash = sha_map.get(rel_path)
            full_path = repo_root / rel_path
            if exp_hash is None or not full_path.is_file():
                drifted.append(rel_path)
            elif compute_file_lf_sha256(full_path) != exp_hash:
                drifted.append(rel_path)

    probe = subprocess.run(
        ["git", "cat-file", "-e", f"{sync_commit}^{{commit}}"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        if not (_is_git_shallow_repo(repo_root) and has_full_sha_map):
            drifted.append(f"UNVERIFIABLE_SYNC_COMMIT:{sync_commit}")
        return list(dict.fromkeys(drifted))

    if has_full_sha_map:
        return list(dict.fromkeys(drifted))

    cmd = ["git", "diff", "--name-only", f"{sync_commit}..HEAD", "--", *covered_paths]
    proc = subprocess.run(cmd, cwd=str(repo_root), capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        drifted.append(f"GIT_DIFF_ERROR:{sync_commit}")
        return list(dict.fromkeys(drifted))
    drifted.extend(line.strip() for line in proc.stdout.splitlines() if line.strip())
    return list(dict.fromkeys(drifted))


_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


def _parse_loopback_http_target(url: str) -> tuple[str, int, str] | None:
    """Validate loopback HTTP readiness URL and extract (host, port, request_target)."""
    try:
        parsed = urlsplit(url)
        parsed_port = parsed.port
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    port = 80 if parsed_port is None else parsed_port
    if (
        parsed.scheme != "http"
        or host not in _LOOPBACK_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or port <= 0
    ):
        return None
    target = parsed.path or "/"
    if parsed.query:
        target = f"{target}?{parsed.query}"
    if not target.isascii():
        return None
    return host, port, target


def poll_loopback_readiness(
    url: str,
    timeout_seconds: float = 10.0,
    interval: float = 0.05,
) -> bool:
    """Poll a loopback HTTP readiness URL until HTTP 200 or bounded timeout.

    Uses direct ``http.client.HTTPConnection`` restricted to ``http://`` loopback
    hosts (``127.0.0.1``, ``localhost``, ``::1``) without userinfo and ``port > 0``,
    bypassing ``HTTP_PROXY``/``HTTPS_PROXY``/``NO_PROXY`` and failing closed immediately
    on non-loopback, malformed/non-ASCII URLs, or ``InvalidURL``.

    Note:
        Because the deadline is checked at the start of each loop iteration and each
        probe uses a ``0.5s`` per-operation socket timeout plus ``time.sleep(interval)``,
        slow response headers in ``getresponse()`` can extend a probe beyond
        ``timeout_seconds + 0.5s + interval``.

    Args:
        url: Loopback HTTP readiness endpoint URL.
        timeout_seconds: Maximum polling budget in seconds before bounding wait.
        interval: Sleep interval between failed probes in seconds.

    Returns:
        ``True`` if loopback endpoint returns HTTP 200 within budget, else ``False``.
    """
    parsed_target = _parse_loopback_http_target(url)
    if parsed_target is None:
        return False
    host, port, target = parsed_target
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        conn = HTTPConnection(host, port, timeout=0.5)
        try:
            conn.request("GET", target)
            response = conn.getresponse()
            if response.status == 200:
                return True
        except InvalidURL:
            return False
        except (OSError, HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(interval)
    return False
