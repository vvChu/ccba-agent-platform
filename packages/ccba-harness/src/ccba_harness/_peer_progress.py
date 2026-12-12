"""_peer_progress.py - Leaf live-progress observability, process termination, and workspace-escape helpers."""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ._mutex import FileMutexLock

DEFAULT_PROGRESS_INTERVAL_SECONDS = 30.0
DEFAULT_LIVE_PROGRESS_MAX_LINES = 200
_CHAT_HISTORY_TAIL_BYTES = 512 * 1024
_ESCAPE_INSPECTED_TOOLS: frozenset[str] = frozenset({"read_file", "grep", "list_dir"})
_ESCAPE_ARG_KEYS: tuple[str, ...] = ("path", "target_file", "target_directory")
_FORBIDDEN_ESCAPE_SEGMENTS: frozenset[str] = frozenset(
    {".venv", "venv", "site-packages", "node_modules"}
)
_PROGRESS_LINE_PREFIXES: tuple[str, ...] = (
    "[PEER-PROGRESS]",
    "[PEER-FAILOVER]",
    "[PEER-COOLDOWN]",
    "[PEER-REFUSAL-COOLDOWN]",
    "[PEER-STICKY]",
    "[PEER-DEDUP]",
    "[WARN-",
)
_FAILOVER_TAIL_RE = re.compile(r"^(\[PEER-FAILOVER\]\s+\S+\s+failed\s*\([^)]*\)):\s*.*$")
_COOLDOWN_REASON_RE = re.compile(
    r"^(\[PEER-COOLDOWN\]\s+Skipping\s+\S+\s*\(\d+s\s+remaining),\s*reason:\s*[^)]*(\).*)$"
)
_LIVE_PROGRESS_THREAD_LOCK = threading.Lock()


def _safe_write_stderr(text: str) -> None:
    """Write a line to sys.stderr safely without raising on closed streams."""
    if sys.stderr is None:
        return
    with contextlib.suppress(OSError, ValueError):
        sys.stderr.write(text)
        sys.stderr.flush()


def _terminate_proc_tree(proc: subprocess.Popen[Any]) -> None:
    """Terminates a process and its child process group safely (COND-03 / ADR-0065)."""
    pid = proc.pid
    try:
        if sys.platform == "win32":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        elif hasattr(os, "killpg") and hasattr(os, "getpgid"):
            try:
                os.killpg(os.getpgid(pid), signal.SIGTERM)
            except OSError:
                proc.terminate()
        else:
            proc.terminate()
        proc.wait(timeout=2.0)
    except Exception:
        try:
            if sys.platform != "win32" and hasattr(os, "killpg") and hasattr(os, "getpgid"):
                try:
                    os.killpg(os.getpgid(pid), signal.SIGKILL)
                except OSError:
                    proc.kill()
            else:
                proc.kill()
            proc.wait(timeout=2.0)
        except Exception:
            pass


def _parse_event_timestamp(raw_ts: Any, fallback_mtime: float) -> float:
    """Parses ISO-8601 or numeric timestamp from an events.jsonl record."""
    if isinstance(raw_ts, (int, float)):
        return float(raw_ts) if raw_ts < 1e11 else float(raw_ts) / 1000.0
    if isinstance(raw_ts, str) and raw_ts.strip():
        try:
            return datetime.datetime.fromisoformat(
                raw_ts.strip().replace("Z", "+00:00")
            ).timestamp()
        except ValueError:
            pass
    return fallback_mtime


def is_progress_line(line: str) -> bool:
    """Return True when a stderr line carries a structured peer progress or warning tag."""
    return line.lstrip().startswith(_PROGRESS_LINE_PREFIXES)


def sanitize_progress_log_line(line: str) -> str:
    """Strip control characters and free-form error snippets before persisting metadata logs."""
    cleaned = " ".join(str(line or "").replace("\x00", " ").split())
    if m_fail := _FAILOVER_TAIL_RE.match(cleaned):
        cleaned = m_fail.group(1)
    elif m_cd := _COOLDOWN_REASON_RE.match(cleaned):
        cleaned = f"{m_cd.group(1)}{m_cd.group(2)}"
    return cleaned[:240]


def resolve_live_progress_log_path() -> Path | None:
    """Resolve XDG state log path, isolated under pytest unless CCBA_PEER_PROGRESS_LOG is set."""
    if override := os.getenv("CCBA_PEER_PROGRESS_LOG", "").strip():
        return Path(override)
    if os.getenv("PYTEST_CURRENT_TEST"):
        return None
    xdg = os.getenv("XDG_STATE_HOME", "").strip()
    base = Path(xdg) if (xdg and Path(xdg).is_absolute()) else (Path.home() / ".local" / "state")
    return base / "ccba-peer" / "live_progress.log"


def _ensure_secure_parent_dir(parent: Path) -> bool:
    """Ensure parent exists (chmod 0o700 only if newly created) and reject symlinks/world-writable."""
    if parent.is_symlink():
        return False
    created = not parent.exists()
    if created:
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if parent.is_symlink() or not parent.is_dir():
        return False
    if os.name != "nt":
        if created:
            with contextlib.suppress(OSError):
                os.chmod(parent, 0o700)
        else:
            with contextlib.suppress(OSError):
                st_mode = parent.stat().st_mode
                if (st_mode & 0o002) and not (st_mode & 0o1000):
                    return False
    return True


def _write_bounded_progress_file(target: Path, entry: str, max_lines: int) -> None:
    """Read, append, bound to max_lines, and atomically replace target progress log."""
    if target.is_symlink():
        return
    existing = (
        target.read_text(encoding="utf-8", errors="replace").splitlines()
        if target.is_file()
        else []
    )
    cap = max(1, int(max_lines))
    updated = [*existing, entry][-cap:]
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(updated) + "\n")
        if os.name != "nt":
            with contextlib.suppress(OSError):
                os.chmod(tmp_path, 0o600)
        tmp_path.replace(target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def append_live_progress_line(
    line: str,
    *,
    log_path: Path | None = None,
    max_lines: int = DEFAULT_LIVE_PROGRESS_MAX_LINES,
) -> None:
    """Append sanitized metadata line to bounded XDG live_progress.log (always fail-open)."""
    try:
        target = log_path or resolve_live_progress_log_path()
        if target is None or target.is_symlink():
            return
        sanitized = sanitize_progress_log_line(line)
        if not sanitized or not _ensure_secure_parent_dir(target.parent):
            return
        lock_path = target.with_name(f"{target.name}.lock")
        if lock_path.is_symlink():
            return
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with _LIVE_PROGRESS_THREAD_LOCK, FileMutexLock(lock_path, timeout=2.0):
            _write_bounded_progress_file(target, f"{ts} {sanitized}", max_lines)
    except Exception:
        return


def _resolve_session_root_isolated(session_root: Path | None = None) -> Path | None:
    """Resolve Grok session root, returning None under pytest unless overridden."""
    if session_root is not None:
        return session_root
    if override := os.getenv("CCBA_PEER_SESSION_ROOT", "").strip():
        return Path(override)
    return None if os.getenv("PYTEST_CURRENT_TEST") else (Path.home() / ".grok" / "sessions")


def _resolve_progress_interval(interval_seconds: float | None) -> float:
    """Parse heartbeat interval seconds, treating <= 0 as disabled periodic heartbeats."""
    if interval_seconds is not None:
        return max(0.0, float(interval_seconds))
    raw = os.getenv("CCBA_PEER_PROGRESS_INTERVAL", "").strip()
    if not raw:
        return DEFAULT_PROGRESS_INTERVAL_SECONDS
    try:
        return max(0.0, float(raw))
    except ValueError:
        return DEFAULT_PROGRESS_INTERVAL_SECONDS


class PeerProgressTracker:
    """Tracks Grok session liveness phases, caches events.jsonl path, and emits progress."""

    def __init__(
        self,
        session_id: str | None,
        candidate_model: str = "unknown",
        start_time: float | None = None,
        *,
        session_root: Path | None = None,
        interval_seconds: float | None = None,
        log_path: Path | None = None,
    ) -> None:
        self.session_id = str(session_id or "").strip()
        self.candidate_model = str(candidate_model or "unknown").strip() or "unknown"
        self.start_time = time.time() if start_time is None else float(start_time)
        self.session_root = session_root
        self.interval_seconds = _resolve_progress_interval(interval_seconds)
        self.log_path = log_path
        self._events_path: Path | None = None
        self._last_state: str | None = None
        self._last_emit_ts: float = self.start_time

    def resolve_events_path(self) -> Path | None:
        """Return cached events.jsonl Path for session_id, probing session root only until found."""
        if self._events_path is not None and self._events_path.is_file():
            return self._events_path
        if not self.session_id:
            return None
        root = _resolve_session_root_isolated(self.session_root)
        if root is None or not root.is_dir():
            return None
        try:
            for p in sorted(root.rglob(f"{self.session_id}/events.jsonl")):
                if p.is_file():
                    self._events_path = p
                    return p
        except OSError:
            return None
        return None

    def _emit(self, state: str, age_s: float | None, now_ts: float) -> str:
        sid8 = self.session_id[:8] if self.session_id else "unknown"
        elapsed = max(0, int(now_ts - self.start_time))
        age_int = max(0, int(age_s)) if age_s is not None else 0
        line = (
            f"[PEER-PROGRESS] model={self.candidate_model} sid={sid8} "
            f"elapsed={elapsed}s state={state} age={age_int}s"
        )
        _safe_write_stderr(f"{line}\n")
        append_live_progress_line(line, log_path=self.log_path)
        self._last_emit_ts = now_ts
        return line

    def poll(
        self, last_state: str | None, age_s: float | None, *, now: float | None = None
    ) -> str | None:
        """Emit progress on phase change or periodic heartbeat; dedup repeated streaming states."""
        now_ts = time.time() if now is None else float(now)
        if last_state:
            if last_state != self._last_state:
                self._last_state = last_state
                return self._emit(last_state, age_s, now_ts)
            if self.interval_seconds > 0 and (now_ts - self._last_emit_ts) >= self.interval_seconds:
                return self._emit(last_state, age_s, now_ts)
            return None
        if self.interval_seconds > 0 and (now_ts - self._last_emit_ts) >= self.interval_seconds:
            return self._emit("starting", None, now_ts)
        return None


def _parse_tool_args(raw_args: Any) -> dict[str, Any]:
    """Decode assistant tool_call arguments dict from dict or JSON string."""
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def _is_escaped_target(raw_target: str, eff_ws: Path) -> bool:
    """Return True when raw_target resolves outside eff_ws or enters forbidden dependency dirs."""
    cand = raw_target.strip()
    if not cand:
        return False
    p = Path(cand).expanduser() if cand.startswith("~") else Path(cand)
    if any(part in _FORBIDDEN_ESCAPE_SEGMENTS for part in p.parts):
        return True
    try:
        resolved = (p if p.is_absolute() else (eff_ws / p)).resolve()
    except OSError:
        return True
    if not resolved.is_relative_to(eff_ws):
        return True
    rel_parts = resolved.relative_to(eff_ws).parts
    return any(part in _FORBIDDEN_ESCAPE_SEGMENTS for part in rel_parts)


def _extract_user_text(content: Any) -> str:
    """Extract plain text from string or block-list user content in chat_history.jsonl."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(item.get("text") or "")
            for item in content
            if isinstance(item, dict) and item.get("text")
        )
    return ""


def _read_current_turn_tool_targets(chat_file: Path) -> list[str]:
    """Read bounded tail of chat_history.jsonl and collect current-turn RO tool target paths."""
    with chat_file.open("rb") as fh:
        if (sz := chat_file.stat().st_size) > _CHAT_HISTORY_TAIL_BYTES:
            fh.seek(sz - _CHAT_HISTORY_TAIL_BYTES)
            fh.readline()
        lines = fh.read().decode("utf-8", errors="replace").splitlines()
    records: list[dict[str, Any]] = []
    for raw in lines:
        if cleaned := raw.strip(" \t\r\n\x00"):
            with contextlib.suppress(ValueError):
                if isinstance(obj := json.loads(cleaned), dict):
                    records.append(obj)
    user_indices = [i for i, r in enumerate(records) if r.get("type") == "user"]
    if not user_indices:
        return []
    last_user = user_indices[-1]
    if len(user_indices) >= 2:
        if _extract_user_text(records[last_user].get("content")).startswith(
            "You are synthesizing the final peer audit verdict"
        ):
            last_user = user_indices[-2]
    targets: list[str] = []
    for rec in records[last_user + 1 :]:
        if rec.get("type") != "assistant":
            continue
        for tc in rec.get("tool_calls") or ():
            if not isinstance(tc, dict) or tc.get("name") not in _ESCAPE_INSPECTED_TOOLS:
                continue
            args = _parse_tool_args(tc.get("arguments"))
            targets.extend(
                val.strip()
                for key in _ESCAPE_ARG_KEYS
                if isinstance(val := args.get(key), str) and val.strip()
            )
    return targets


def detect_workspace_escape_paths(
    session_id: str | None,
    cwd: Path | None,
    *,
    session_root: Path | None = None,
) -> list[str]:
    """Detect structured tool-call paths escaping workspace root or hitting venv/site-packages."""
    sid = str(session_id or "").strip()
    root = _resolve_session_root_isolated(session_root)
    if not sid or root is None or not root.is_dir():
        return []
    eff_ws = (cwd or Path.cwd()).resolve()
    try:
        chat_file = next(
            (p for p in sorted(root.rglob(f"{sid}/chat_history.jsonl")) if p.is_file()),
            None,
        )
    except OSError:
        return []
    if chat_file is None:
        return []
    try:
        targets = _read_current_turn_tool_targets(chat_file)
    except OSError:
        return []
    seen: list[str] = []
    for target in targets:
        if _is_escaped_target(target, eff_ws) and target not in seen:
            seen.append(target)
    return seen


def warn_if_workspace_escaped(
    session_id: str | None,
    cwd: Path | None,
    *,
    session_root: Path | None = None,
) -> list[str]:
    """Emit non-blocking [WARN-WORKSPACE-ESCAPE] stderr warning if session accessed outside paths."""
    hits = detect_workspace_escape_paths(session_id, cwd, session_root=session_root)
    if hits:
        sid8 = str(session_id or "")[:8] or "unknown"
        msg = (
            f"[WARN-WORKSPACE-ESCAPE] Session {sid8} accessed {len(hits)} "
            f"out-of-workspace/dependency path(s): {', '.join(hits[:3])}"
        )
        _safe_write_stderr(f"{msg}\n")
        append_live_progress_line(msg)
    return hits


def extract_cmd_model(cmd: list[str]) -> str:
    """Extract the -m/--model slug from a grok CLI argv list, returning 'unknown' if absent."""
    for idx, arg in enumerate(cmd):
        if arg in ("-m", "--model") and idx + 1 < len(cmd):
            return str(cmd[idx + 1] or "unknown")
        if arg.startswith("--model="):
            return str(arg.split("=", 1)[1] or "unknown")
    return "unknown"


def extract_progress_token(params: dict[str, Any]) -> str | int | None:
    """Extract a valid MCP progressToken (non-boolean int or non-empty str) from params._meta."""
    meta = params.get("_meta")
    if not isinstance(meta, dict):
        return None
    tok = meta.get("progressToken")
    if isinstance(tok, bool) or not isinstance(tok, (str, int)):
        return None
    if isinstance(tok, str) and not tok:
        return None
    return tok


def build_stderr_progress_handler(
    tool_name: str,
    progress_token: str | int | None,
    send_notification: Callable[[dict[str, Any]], None],
    is_cancelled: Callable[[], bool],
) -> Callable[[str], None]:
    """Create 3-channel progress callback (MCP notification, server stderr, XDG state log)."""
    step_lock = threading.Lock()
    step_count = 0

    def _on_stderr_line(raw_line: str) -> None:
        nonlocal step_count
        if not is_progress_line(raw_line):
            return
        cleaned = " ".join(raw_line.split())
        _safe_write_stderr(f"[ccba-peer] {cleaned[:240]}\n")
        append_live_progress_line(f"[mcp:{tool_name}] {sanitize_progress_log_line(cleaned)}")
        if progress_token is None or is_cancelled():
            return
        with step_lock:
            step_count += 1
            prog = step_count
        send_notification(
            {
                "jsonrpc": "2.0",
                "method": "notifications/progress",
                "params": {
                    "progressToken": progress_token,
                    "progress": prog,
                    "message": cleaned[:300],
                },
            }
        )

    return _on_stderr_line
