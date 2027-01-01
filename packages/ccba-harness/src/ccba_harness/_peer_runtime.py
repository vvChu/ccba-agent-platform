"""_peer_runtime.py - Detached sparse worktree runtime isolation for ccba-peer MCP."""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock

if sys.platform != "win32":
    import fcntl
else:  # pragma: no cover - Windows fallback uses FileMutexLock + in-process counter
    fcntl = None  # type: ignore[assignment]

_SPARSE_TARGET = "packages/ccba-harness"
_RUNTIME_SRC_REL = Path("packages") / "ccba-harness" / "src"
_DEFAULT_REF = "origin/main"


def _has_control_chars(raw: str) -> bool:
    return any(c in raw for c in ("\x00", "\r", "\n"))


def _clean_env_path(var_name: str) -> Path | None:
    raw = os.environ.get(var_name, "").strip()
    if not raw or _has_control_chars(raw):
        return None
    try:
        return Path(raw).expanduser().resolve()
    except (OSError, ValueError):
        return None


def _is_valid_harness_src(candidate: Path) -> bool:
    return (candidate / "ccba_harness" / "__init__.py").is_file()


def default_peer_runtime_dir() -> Path:
    """Return the XDG-compliant default runtime worktree directory (honoring CCBA_PEER_RUNTIME_DIR)."""
    if override := _clean_env_path("CCBA_PEER_RUNTIME_DIR"):
        return override
    if xdg := _clean_env_path("XDG_STATE_HOME"):
        base = xdg
    elif sys.platform == "win32" and (local_app := _clean_env_path("LOCALAPPDATA")):
        base = local_app
    else:
        base = Path.home() / ".local" / "state"
    return (base / "ccba-peer" / "runtime").resolve()


def _implicit_runtime_dir() -> Path | None:
    """Return active runtime dir, isolating pytest from the host's live runtime worktree."""
    if override := _clean_env_path("CCBA_PEER_RUNTIME_DIR"):
        return override
    if os.getenv("PYTEST_CURRENT_TEST") and _clean_env_path("XDG_STATE_HOME") is None:
        return None
    return default_peer_runtime_dir()


def _run_git(
    args: list[str], cwd: Path, *, timeout: float = 20.0
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _git_common_repo_root(start_dir: Path) -> Path | None:
    if not start_dir.exists():
        return None
    proc = _run_git(["rev-parse", "--git-common-dir"], start_dir)
    if proc.returncode != 0:
        return None
    raw = proc.stdout.strip()
    if not raw:
        return None
    common = Path(raw)
    if not common.is_absolute():
        common = (start_dir / common).resolve()
    else:
        common = common.resolve()
    return common.parent if common.name == ".git" else common


def resolve_hub_repo_root(
    package_src_dir: Path, explicit_hub_root: Path | None = None
) -> Path | None:
    """Resolve the primary Hub git repository root, even from inside a detached worktree."""
    if explicit_hub_root is not None:
        return _git_common_repo_root(explicit_hub_root.expanduser().resolve())
    if env_hub := _clean_env_path("CCBA_HUB_PATH"):
        if root := _git_common_repo_root(env_hub):
            return root
    return _git_common_repo_root(package_src_dir.resolve())


def resolve_peer_runtime_src(package_src_dir: Path) -> Path:
    """Select the ccba_harness src directory to prepend to PYTHONPATH with fail-open fallback."""
    mode = os.environ.get("CCBA_PEER_RUNTIME_MODE", "").strip().lower()
    if mode == "workspace":
        return package_src_dir
    if explicit_src := _clean_env_path("CCBA_PEER_RUNTIME_SRC"):
        if _is_valid_harness_src(explicit_src):
            return explicit_src
    rt_dir = _implicit_runtime_dir()
    if rt_dir is not None and _is_valid_harness_src(runtime_src := rt_dir / _RUNTIME_SRC_REL):
        return runtime_src
    return package_src_dir


def _sibling_lock_path(runtime_dir: Path, suffix: str) -> Path:
    return runtime_dir.parent / f"{runtime_dir.name}.{suffix}"


def _ensure_private_parent(parent: Path) -> None:
    parent.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        with contextlib.suppress(OSError):
            os.chmod(parent, 0o700)


@contextlib.contextmanager
def acquire_runtime_active_lease(runtime_dir: Path | None = None) -> Iterator[None]:
    """Hold a cross-process shared lock (POSIX LOCK_SH) while a peer-mcp subprocess runs."""
    target = runtime_dir if runtime_dir is not None else _implicit_runtime_dir()
    if fcntl is None or target is None or not target.exists():
        yield
        return
    lock_path = _sibling_lock_path(target, "active.lock")
    _ensure_private_parent(lock_path.parent)
    fh = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def _try_acquire_exclusive_active_lock(runtime_dir: Path) -> Any:
    if fcntl is None:
        return True
    lock_path = _sibling_lock_path(runtime_dir, "active.lock")
    _ensure_private_parent(lock_path.parent)
    fh = lock_path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        return None
    except OSError:
        fh.close()
        return None
    return fh


def _release_exclusive_active_lock(handle: Any) -> None:
    if handle is None or handle is True:
        return
    try:
        if fcntl is not None:
            with contextlib.suppress(OSError):
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        with contextlib.suppress(OSError):
            handle.close()


def _resolve_target_commit(hub_root: Path, ref: str) -> tuple[str, str]:
    clean_ref = ref.strip() or _DEFAULT_REF
    proc = _run_git(["rev-parse", "--verify", f"{clean_ref}^{{commit}}"], hub_root)
    if proc.returncode == 0 and proc.stdout.strip():
        return clean_ref, proc.stdout.strip()
    if clean_ref == _DEFAULT_REF:
        remotes = _run_git(["remote"], hub_root)
        remote_names = {line.strip() for line in remotes.stdout.splitlines() if line.strip()}
        if "origin" in remote_names:
            raise RuntimeError(
                f"Remote 'origin' exists in {hub_root} but '{_DEFAULT_REF}' is missing; "
                "run `git fetch origin` first."
            )
        fb = _run_git(["rev-parse", "--verify", "main^{commit}"], hub_root)
        if fb.returncode == 0 and fb.stdout.strip():
            return "main", fb.stdout.strip()
    raise RuntimeError(f"Unable to resolve git ref '{clean_ref}' in {hub_root}.")


def _validate_existing_runtime_dir(runtime_dir: Path) -> None:
    dot_git = runtime_dir / ".git"
    has_gitdir = False
    if dot_git.is_file():
        with contextlib.suppress(OSError):
            has_gitdir = dot_git.read_text(encoding="utf-8", errors="replace").startswith("gitdir:")
    probe = _run_git(["rev-parse", "--is-inside-work-tree"], runtime_dir) if has_gitdir else None
    if not has_gitdir or probe is None or probe.returncode != 0 or probe.stdout.strip() != "true":
        raise RuntimeError(
            f"Refusing to overwrite non-worktree directory '{runtime_dir}'. "
            "Inspect and move/remove it manually (`mv` or `rm -rf`) or pass `--runtime-dir`."
        )


def _git_checked(args: list[str], cwd: Path, context: str) -> str:
    proc = _run_git(args, cwd)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"{context} failed: {detail}")
    return proc.stdout.strip()


def _apply_sparse_checkout(runtime_dir: Path, target_sha: str) -> None:
    _git_checked(["sparse-checkout", "init", "--cone"], runtime_dir, "git sparse-checkout init")
    _git_checked(["sparse-checkout", "set", _SPARSE_TARGET], runtime_dir, "git sparse-checkout set")
    _git_checked(
        ["checkout", "--detach", "--force", target_sha], runtime_dir, "git checkout --detach"
    )


def _init_or_update_worktree(
    hub_root: Path, runtime_dir: Path, target_sha: str, resolved_ref: str
) -> dict[str, Any]:
    runtime_src = runtime_dir / _RUNTIME_SRC_REL
    if runtime_dir.exists():
        _validate_existing_runtime_dir(runtime_dir)
        cur = _run_git(["rev-parse", "HEAD"], runtime_dir)
        if (
            cur.returncode == 0
            and cur.stdout.strip() == target_sha
            and _is_valid_harness_src(runtime_src)
        ):
            return {
                "status": "up_to_date",
                "updated": False,
                "resolved_ref": resolved_ref,
                "sha": target_sha,
                "runtime_dir": str(runtime_dir),
                "runtime_src": str(runtime_src),
            }
        _apply_sparse_checkout(runtime_dir, target_sha)
        status = "updated"
    else:
        _run_git(["worktree", "prune"], hub_root)
        _git_checked(
            ["worktree", "add", "--detach", "--no-checkout", str(runtime_dir), target_sha],
            hub_root,
            "git worktree add",
        )
        _apply_sparse_checkout(runtime_dir, target_sha)
        status = "initialized"
    if not _is_valid_harness_src(runtime_src):
        raise RuntimeError(f"Synced runtime worktree is missing '{runtime_src / 'ccba_harness'}'.")
    return {
        "status": status,
        "updated": True,
        "resolved_ref": resolved_ref,
        "sha": target_sha,
        "runtime_dir": str(runtime_dir),
        "runtime_src": str(runtime_src),
    }


def sync_peer_runtime(
    *,
    package_src_dir: Path | None = None,
    runtime_dir: Path | None = None,
    hub_root: Path | None = None,
    ref: str = _DEFAULT_REF,
    init_if_missing: bool = True,
    skip_if_busy: bool = False,
) -> dict[str, Any]:
    """Create or fast-update the detached sparse ccba-peer runtime worktree under cross-process locks."""
    target_dir = runtime_dir.expanduser().resolve() if runtime_dir else default_peer_runtime_dir()
    if not init_if_missing and not target_dir.exists():
        return {"status": "not_initialized", "updated": False, "runtime_dir": str(target_dir)}
    base_src = package_src_dir or Path(__file__).resolve().parents[1]
    resolved_hub = resolve_hub_repo_root(base_src, explicit_hub_root=hub_root)
    if resolved_hub is None:
        raise RuntimeError(
            "Unable to locate Hub git repository root; pass `--hub-root` or set CCBA_HUB_PATH."
        )
    _ensure_private_parent(target_dir.parent)
    lock = FileMutexLock(
        _sibling_lock_path(target_dir, "sync.lock"), timeout=10.0, expire_seconds=120.0
    )
    with lock:
        active_handle = _try_acquire_exclusive_active_lock(target_dir) if skip_if_busy else True
        if active_handle is None:
            return {"status": "skipped_busy", "updated": False, "runtime_dir": str(target_dir)}
        try:
            resolved_ref, target_sha = _resolve_target_commit(resolved_hub, ref)
            return _init_or_update_worktree(resolved_hub, target_dir, target_sha, resolved_ref)
        finally:
            _release_exclusive_active_lock(active_handle)


def maybe_auto_sync_runtime(package_src_dir: Path) -> bool:
    """Best-effort 0-network local sync when runtime worktree exists and no sibling reader is active."""
    mode = os.environ.get("CCBA_PEER_RUNTIME_MODE", "").strip().lower()
    if mode == "workspace" or _clean_env_path("CCBA_PEER_RUNTIME_SRC") is not None:
        return False
    runtime_dir = _implicit_runtime_dir()
    if runtime_dir is None or not runtime_dir.exists():
        return False
    try:
        res = sync_peer_runtime(
            package_src_dir=package_src_dir,
            runtime_dir=runtime_dir,
            init_if_missing=False,
            skip_if_busy=True,
        )
        return bool(res.get("updated"))
    except (OSError, RuntimeError, TimeoutError, subprocess.SubprocessError) as exc:
        sys.stderr.write(f"[WARN-PEER-RUNTIME-SYNC] Auto-sync skipped: {exc}\n")
        return False
