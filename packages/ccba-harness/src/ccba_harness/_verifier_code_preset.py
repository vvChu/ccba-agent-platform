"""_verifier_code_preset.py - Code preset command resolution for ccba_harness.verifier.

Resolves the ``code`` verification preset into Hub/ruff+mypy+pytest commands or
Spoke legacy flake8+pytest commands when a non-Hub workspace has ``.flake8``
without ``.ruff.toml``, ``ruff.toml``, or ``pyproject.toml`` along its ancestors.
"""

from __future__ import annotations

import shlex
from pathlib import Path

_RUFF_CONFIG_FILENAMES: tuple[str, ...] = (".ruff.toml", "ruff.toml", "pyproject.toml")


def _find_ancestor_flake8_config(resolved_target: Path, ws_root: Path) -> Path | None:
    """Walk target ancestors up to ws_root for `.flake8`, failing closed if ruff config exists."""
    resolved_root = ws_root.resolve()
    start_dir = resolved_target if resolved_target.is_dir() else resolved_target.parent
    if not start_dir.is_relative_to(resolved_root):
        return None
    flake8_cfg: Path | None = None
    cur = start_dir
    while True:
        if any((cur / cfg).is_file() for cfg in _RUFF_CONFIG_FILENAMES):
            return None
        cand = cur / ".flake8"
        if flake8_cfg is None and cand.is_file():
            flake8_cfg = cand
        if cur == resolved_root or cur.parent == cur:
            break
        cur = cur.parent
    return flake8_cfg


def _resolve_code_test_target(
    t_path: Path,
    resolved_target: Path,
    base_dir: Path,
    q_target: str,
) -> str:
    """Resolve pytest target argument for a file or directory target."""
    if resolved_target.is_file() and not resolved_target.name.startswith("test_"):
        from ccba_harness.blast_radius import recommend_tests

        try:
            rel_target = resolved_target.relative_to(base_dir).as_posix()
        except ValueError:
            rel_target = t_path.as_posix()
        rec_paths = [p for p in recommend_tests([rel_target], base_dir) if (base_dir / p).exists()]
        return " ".join(shlex.quote(p) for p in rec_paths) if rec_paths else q_target
    raw_tests = (
        (t_path / "tests").as_posix() if (resolved_target / "tests").exists() else t_path.as_posix()
    )
    return shlex.quote(raw_tests)


def resolve_code_preset_commands(
    target_str: str,
    python_exec: str,
    *,
    base_dir: Path,
    ws_root: Path,
    is_hub: bool,
) -> list[str]:
    """Resolve the 'code' verification preset into deterministic lint/type/test commands.

    Args:
        target_str: Target file or directory path string (may be empty).
        python_exec: Python executable path or command name.
        base_dir: Base directory for resolving relative target paths.
        ws_root: Git workspace toplevel root.
        is_hub: True if the workspace origin remote is the Hub repository.

    Returns:
        List of command strings to execute for the 'code' preset.
    """
    if not target_str:
        return [
            f"{python_exec} -m ruff check .",
            f"{python_exec} -m ruff format --check .",
            f"{python_exec} -m pytest tests/ -q",
        ]
    t_path = Path(target_str)
    resolved_target = t_path.resolve() if t_path.is_absolute() else (base_dir / t_path).resolve()
    q_target = shlex.quote(t_path.as_posix())
    src_raw = (
        (t_path / "src").as_posix() + "/"
        if (resolved_target / "src").exists()
        else t_path.as_posix()
    )
    src_str = shlex.quote(src_raw)
    tests_str = _resolve_code_test_target(t_path, resolved_target, base_dir, q_target)
    if not is_hub:
        flake8_cfg = _find_ancestor_flake8_config(resolved_target, ws_root)
        if flake8_cfg is not None:
            try:
                flake8_rel = flake8_cfg.relative_to(base_dir).as_posix()
            except ValueError:
                flake8_rel = flake8_cfg.as_posix()
            return [
                f"{python_exec} -m flake8 {q_target} --config={shlex.quote(flake8_rel)}",
                f"{python_exec} -m pytest {tests_str} -q",
            ]
    return [
        f"{python_exec} -m ruff check {q_target}",
        f"{python_exec} -m ruff format --check {q_target}",
        f"{python_exec} -m mypy {src_str} --follow-imports=silent",
        f"{python_exec} -m pytest {tests_str} -q",
    ]
