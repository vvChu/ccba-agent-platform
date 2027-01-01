"""peer_mcp.py - Pure-stdlib stdio MCP server for Level-2 peer coordination (ADR-0063..0067)."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import threading
from collections import deque
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any, TextIO

from ccba_harness._peer_progress import build_stderr_progress_handler, extract_progress_token
from ccba_harness._peer_runtime import (
    acquire_runtime_active_lease,
    maybe_auto_sync_runtime,
    resolve_peer_runtime_src,
    sync_peer_runtime,
)
from ccba_harness._peer_sync import infer_workspace_root_from_prompt

_PACKAGE_SRC_DIR = Path(__file__).resolve().parents[3]
_CALL_CTX = threading.local()
_RUNTIME_SYNC_LOCK = threading.Lock()
_ACTIVE_DISPATCHES = 0

_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
_PROFILES = [
    "audit_plan",
    "agentic_code",
    "patch_fast",
    "code_review",
    "arch_audit",
    "audit_direct",
    "deep_spec_audit",
    "signoff_diff",
]
_PRESETS = ["code", "doc", "skill", "adr", "telemetry", "ci", "eval", "lexicon"]
_TIERS = ["local", "gateway", "cloud"]
_ENUM_SETS: dict[str, list[str]] = {"profile": _PROFILES, "preset": _PRESETS, "tier": _TIERS}
_INSTRUCTIONS = (
    "CCBA Level-2 Peer Coordination MCP Server. Invoke peer_dispatch or peer_co_review "
    "for structured audit handshakes outside shell egress proxies. "
    "Place prompts in <root>/.md/peer_exchange/prompt_*.md (with canonical grok_*.md/verdict_*.md "
    "output_path), finish write_file(prompt_file) in a prior turn, and pass root for "
    "cross-repo or git-worktree runs so grok uses the target cwd."
)

FlagSpec = tuple[str, str, str, str]

_DISPATCH_SPECS: tuple[FlagSpec, ...] = (
    ("prompt_file", "--prompt-file", "str", "PeerPromptEnvelope markdown path."),
    ("output_file", "--output-file", "str", "Explicit verdict output path."),
    ("profile", "--profile", "profile", "Execution profile."),
    ("resume_session_id", "--resume", "str", "Parent session ID to resume."),
    ("fork_session", "--fork-session", "bool", "Fork session when resuming."),
    ("no_tools", "--no-tools", "bool", "Disallow peer read-only tools."),
    ("tier", "--tier", "tier", "Infrastructure tier filter."),
    ("model", "--model", "str", "Explicit model alias override."),
    ("max_turns", "--max-turns", "int", "Hard cap on agent turns."),
    ("timeout", "--timeout", "num", "Timeout in seconds."),
    ("worktree", "--worktree", "bool", "Run in isolated git worktree."),
    ("dry_run", "--dry-run", "bool", "Print resolved chain only."),
    ("auto_apply", "--auto-apply", "bool", "Auto-apply anchor patch."),
    ("verify_preset", "--verify-preset", "preset", "Verification preset."),
    ("keep_backups", "--keep-backups", "bool", "Keep transaction backups."),
    (
        "root",
        "--root",
        "str",
        "Workspace root directory (sets grok cwd and resolves relative paths).",
    ),
    (
        "force",
        "--force",
        "bool",
        "Bypass duplicate-dispatch receipt cache and force a fresh peer run.",
    ),
)

_CO_REVIEW_SPECS: tuple[FlagSpec, ...] = (
    ("prompt_file", "--prompt-file", "str", "PeerPromptEnvelope markdown path."),
    ("profiles", "--profiles", "profiles", "Parallel review profiles."),
    ("output_file", "--output-file", "str", "Consensus output path."),
    ("max_workers", "--max-workers", "int", "Max parallel workers."),
    ("timeout", "--timeout", "num", "Per-profile timeout seconds."),
    ("worktree", "--worktree", "bool", "Run in isolated git worktree."),
    ("dry_run", "--dry-run", "bool", "Preview co-review plan only."),
    ("json_output", "--json", "bool", "Emit JSON consensus report."),
    ("auto_apply", "--auto-apply", "bool", "Auto-apply anchor patch."),
    ("patch_file", "--patch-file", "str", "Explicit anchor patch path."),
    ("verify_preset", "--verify-preset", "preset", "Verification preset."),
    ("keep_backups", "--keep-backups", "bool", "Keep transaction backups."),
    (
        "root",
        "--root",
        "str",
        "Workspace root directory (sets grok cwd and resolves relative paths).",
    ),
)


def _schema_for(specs: tuple[FlagSpec, ...]) -> dict[str, Any]:
    props: dict[str, dict[str, Any]] = {}
    for key, _flag, kind, desc in specs:
        if kind == "bool":
            props[key] = {"type": "boolean", "description": desc}
        elif kind == "int":
            props[key] = {"type": "integer", "minimum": 1, "description": desc}
        elif kind == "num":
            props[key] = {"type": "number", "minimum": 1, "description": desc}
        elif kind == "profiles":
            items = {"type": "string", "enum": _PROFILES}
            props[key] = {"type": "array", "items": items, "description": desc}
        elif kind in _ENUM_SETS:
            props[key] = {"type": "string", "enum": _ENUM_SETS[kind], "description": desc}
        else:
            props[key] = {"type": "string", "description": desc}
    return {
        "type": "object",
        "properties": props,
        "required": ["prompt_file"],
        "additionalProperties": False,
    }


_TOOLS: list[dict[str, Any]] = [
    {
        "name": "peer_dispatch",
        "description": (
            "Level-2 Peer Agent Dispatcher (`ccba-harness peer-dispatch`). "
            "Place prompt_file in <root>/.md/peer_exchange/prompt_*.md, finish "
            "write_file(prompt_file) in a prior turn, and pass root for cross-repo/worktree cwd."
        ),
        "inputSchema": _schema_for(_DISPATCH_SPECS),
    },
    {
        "name": "peer_co_review",
        "description": (
            "Parallel multi-profile peer co-review (`ccba-harness peer-co-review`). "
            "Place prompt_file in <root>/.md/peer_exchange/prompt_*.md, finish "
            "write_file(prompt_file) in a prior turn, and pass root for cross-repo/worktree cwd."
        ),
        "inputSchema": _schema_for(_CO_REVIEW_SPECS),
    },
]


def _clean_str(key: str, val: Any) -> str:
    if not isinstance(val, str) or not val.strip() or any(c in val for c in ("\x00", "\r", "\n")):
        raise ValueError(f"Invalid string for '{key}'")
    return val.strip()


def _append_flag(argv: list[str], key: str, flag: str, kind: str, val: Any) -> None:
    if kind == "bool":
        if not isinstance(val, bool):
            raise ValueError(f"Expected boolean for '{key}'")
        if val:
            argv.append(flag)
    elif kind in ("str", "profile", "preset", "tier"):
        s = _clean_str(key, val)
        if kind in _ENUM_SETS and s not in _ENUM_SETS[kind]:
            raise ValueError(f"Unsupported {key}: '{s}'")
        argv.extend([flag, s])
    elif kind == "int":
        if isinstance(val, bool) or not isinstance(val, int) or val < 1:
            raise ValueError(f"Expected positive integer for '{key}'")
        argv.extend([flag, str(val)])
    elif kind == "num":
        if isinstance(val, bool) or not isinstance(val, (int, float)) or val <= 0:
            raise ValueError(f"Expected positive number for '{key}'")
        argv.extend([flag, str(val)])
    elif kind == "profiles":
        if not isinstance(val, list) or not val:
            raise ValueError("Expected non-empty list for 'profiles'")
        items = [_clean_str(key, item) for item in val]
        if any(i not in _PROFILES for i in items):
            raise ValueError("Unsupported profile in 'profiles'")
        argv.extend([flag, *items])


def _build_cli_argv(args: Any, specs: tuple[FlagSpec, ...]) -> list[str]:
    if not isinstance(args, dict):
        raise ValueError("Tool arguments must be a JSON object")
    unknown = sorted(set(args) - {k for k, _, _, _ in specs})
    if unknown:
        raise ValueError(f"Unknown argument(s): {', '.join(unknown)}")
    if "prompt_file" not in args:
        raise ValueError("Missing required argument 'prompt_file'")
    argv: list[str] = []
    for key, flag, kind, _desc in specs:
        if key in args and args[key] is not None:
            _append_flag(argv, key, flag, kind, args[key])
    return argv


def _build_subprocess_env() -> dict[str, str]:
    """Build subprocess environment preserving proxy settings and prioritizing runtime/workspace src."""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env["CCBA_PEER_MCP_MANAGED"] = "1"
    src_dir = resolve_peer_runtime_src(_PACKAGE_SRC_DIR)
    if (src_dir / "ccba_harness").is_dir():
        src_str = str(src_dir)
        parts = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
        if not parts or parts[0] != src_str:
            env["PYTHONPATH"] = os.pathsep.join([src_str, *parts])
    return env


def _is_trackable_id(req_id: Any) -> bool:
    return isinstance(req_id, (str, int)) and not isinstance(req_id, bool)


def _signal_proc_group(proc: subprocess.Popen[str], sig: int) -> None:
    if proc.poll() is not None:
        return
    if sys.platform != "win32" and hasattr(os, "killpg"):
        try:
            os.killpg(proc.pid, sig)
            return
        except (ProcessLookupError, PermissionError, OSError):
            pass
    with contextlib.suppress(OSError):
        proc.kill() if sig != signal.SIGTERM else proc.terminate()


def _popen(cmd: list[str], env: dict[str, str]) -> subprocess.Popen[str]:
    return subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        start_new_session=(sys.platform != "win32"),
    )


class _WorkspaceLocks:
    """FIFO per-workspace/per-worktree lock registry allowing distinct worktrees in parallel."""

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._queues: dict[Path, deque[int]] = {}
        self._next_ticket = 0

    def reserve(self, key: Path) -> int:
        with self._cond:
            self._next_ticket += 1
            self._queues.setdefault(key, deque()).append(self._next_ticket)
            return self._next_ticket

    def _drop_locked(self, key: Path, ticket: int) -> None:
        q = self._queues.get(key)
        if q and ticket in q:
            q.remove(ticket)
            if not q:
                self._queues.pop(key, None)
            self._cond.notify_all()

    def release(self, key: Path, ticket: int) -> None:
        with self._cond:
            self._drop_locked(key, ticket)

    def notify_cancel(self) -> None:
        with self._cond:
            self._cond.notify_all()

    @contextlib.contextmanager
    def hold(
        self,
        key: Path,
        ticket: int | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> Iterator[bool]:
        tkt = self.reserve(key) if ticket is None else ticket
        cancelled = False
        with self._cond:
            q = self._queues[key]
            while q[0] != tkt:
                if is_cancelled is not None and is_cancelled():
                    self._drop_locked(key, tkt)
                    cancelled = True
                    break
                self._cond.wait(timeout=0.05)
        if cancelled:
            yield False
            return
        try:
            yield not (is_cancelled is not None and is_cancelled())
        finally:
            self.release(key, tkt)


class _CancelRegistry:
    """Thread-safe registry tracking active child subprocesses and MCP cancellations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._active_procs: dict[Any, subprocess.Popen[str]] = {}
        self._timers: dict[Any, threading.Timer] = {}
        self._cancelled: deque[Any] = deque(maxlen=256)

    def spawn_or_aborted(
        self, req_id: Any, cmd: list[str], env: dict[str, str]
    ) -> subprocess.Popen[str] | None:
        with self._lock:
            if _is_trackable_id(req_id) and req_id in self._cancelled:
                return None
            proc = _popen(cmd, env)
            if _is_trackable_id(req_id):
                self._active_procs[req_id] = proc
            return proc

    def unregister(self, req_id: Any) -> None:
        if not _is_trackable_id(req_id):
            return
        with self._lock:
            self._active_procs.pop(req_id, None)
            timer = self._timers.pop(req_id, None)
        if timer is not None:
            timer.cancel()

    def cancel(self, req_id: Any) -> None:
        if not _is_trackable_id(req_id):
            return
        with self._lock:
            if req_id not in self._cancelled:
                self._cancelled.append(req_id)
            proc = self._active_procs.get(req_id)
            if proc is not None and proc.poll() is None and req_id not in self._timers:
                sigkill = int(getattr(signal, "SIGKILL", signal.SIGTERM))
                timer = threading.Timer(2.0, _signal_proc_group, args=(proc, sigkill))
                timer.daemon = True
                self._timers[req_id] = timer
                timer.start()
        if proc is not None:
            _signal_proc_group(proc, int(signal.SIGTERM))

    def is_cancelled(self, req_id: Any) -> bool:
        with self._lock:
            return _is_trackable_id(req_id) and req_id in self._cancelled

    def consume_cancelled(self, req_id: Any) -> bool:
        with self._lock:
            if _is_trackable_id(req_id) and req_id in self._cancelled:
                self._cancelled.remove(req_id)
                return True
            return False


def _safe_resolve_path(raw: Any) -> Path | None:
    if not isinstance(raw, str) or not raw.strip() or any(c in raw for c in ("\x00", "\r", "\n")):
        return None
    try:
        return Path(raw.strip()).expanduser().resolve()
    except (ValueError, OSError):
        return None


def _resolve_workspace_lock_key(arguments: Any) -> Path:
    eff: Path | None = None
    if isinstance(arguments, dict):
        eff = _safe_resolve_path(arguments.get("root"))
        if eff is None and (prompt_p := _safe_resolve_path(arguments.get("prompt_file"))):
            eff = infer_workspace_root_from_prompt(prompt_p)
    return (eff or Path.cwd()).resolve()


def _drain_proc_streams(
    proc: subprocess.Popen[str],
    on_stderr_line: Callable[[str], None] | None,
) -> tuple[int, str, str]:
    """Drain proc.stderr on a daemon thread while reading stdout to prevent 64KB pipe deadlocks."""
    err_chunks: list[str] = []

    def _drain_stderr() -> None:
        if proc.stderr is None:
            return
        for raw_line in iter(proc.stderr.readline, ""):
            err_chunks.append(raw_line)
            if on_stderr_line is not None:
                with contextlib.suppress(Exception):
                    on_stderr_line(raw_line)

    t_err = threading.Thread(target=_drain_stderr, daemon=True)
    t_err.start()
    try:
        out_text = proc.stdout.read() if proc.stdout is not None else ""
        rc = int(proc.wait() or 0)
        t_err.join(timeout=2.0)
        return rc, out_text, "".join(err_chunks)
    finally:
        t_err.join(timeout=0.5)
        if proc.stdout is not None:
            with contextlib.suppress(OSError, ValueError):
                proc.stdout.close()
        if proc.stderr is not None and not t_err.is_alive():
            with contextlib.suppress(OSError, ValueError):
                proc.stderr.close()


def _run_cli_subprocess(subcmd: str, argv: list[str]) -> tuple[int, str, str]:
    """Run `python -m ccba_harness <subcmd>` in a fresh subprocess so disk code edits take effect."""
    global _ACTIVE_DISPATCHES
    with contextlib.ExitStack() as stack:
        with _RUNTIME_SYNC_LOCK:
            if _ACTIVE_DISPATCHES == 0:
                maybe_auto_sync_runtime(_PACKAGE_SRC_DIR)
            stack.enter_context(acquire_runtime_active_lease())
            _ACTIVE_DISPATCHES += 1
            cmd = [sys.executable, "-m", "ccba_harness", subcmd, *argv]
            env = _build_subprocess_env()
        try:
            req_id = getattr(_CALL_CTX, "req_id", None)
            cancel_reg: _CancelRegistry | None = getattr(_CALL_CTX, "cancel_reg", None)
            on_stderr_line: Callable[[str], None] | None = getattr(
                _CALL_CTX, "on_stderr_line", None
            )
            if cancel_reg is None:
                return _drain_proc_streams(_popen(cmd, env), on_stderr_line)

            proc_or_none = cancel_reg.spawn_or_aborted(req_id, cmd, env)
            if proc_or_none is None:
                return 130, "", "[CANCELLED] Request cancelled before subprocess launch."
            try:
                return _drain_proc_streams(proc_or_none, on_stderr_line)
            finally:
                cancel_reg.unregister(req_id)
        finally:
            with _RUNTIME_SYNC_LOCK:
                _ACTIVE_DISPATCHES = max(0, _ACTIVE_DISPATCHES - 1)


def _execute_tool(
    name: str,
    arguments: Any,
    lock_source: _WorkspaceLocks | threading.Lock,
    req_id: Any = None,
    cancel_reg: _CancelRegistry | None = None,
    lock_ticket: tuple[Path, int] | None = None,
    on_stderr_line: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    try:
        if name == "peer_dispatch":
            subcmd, argv = "peer-dispatch", _build_cli_argv(arguments, _DISPATCH_SPECS)
        elif name == "peer_co_review":
            subcmd, argv = "peer-co-review", _build_cli_argv(arguments, _CO_REVIEW_SPECS)
        else:
            raise ValueError(f"Unknown tool '{name}'")
    except ValueError as exc:
        if isinstance(lock_source, _WorkspaceLocks) and lock_ticket is not None:
            lock_source.release(lock_ticket[0], lock_ticket[1])
        return {"content": [{"type": "text", "text": f"[INVALID_ARGS] {exc}"}], "isError": True}

    def _run_guarded() -> tuple[int, str, str]:
        _CALL_CTX.req_id = req_id
        _CALL_CTX.cancel_reg = cancel_reg
        _CALL_CTX.on_stderr_line = on_stderr_line
        try:
            return _run_cli_subprocess(subcmd, argv)
        except Exception as exc:
            return 1, "", f"[ERROR] {type(exc).__name__}: {exc}"
        finally:
            _CALL_CTX.req_id = None
            _CALL_CTX.cancel_reg = None
            _CALL_CTX.on_stderr_line = None

    if isinstance(lock_source, _WorkspaceLocks):
        key, tkt = lock_ticket or (_resolve_workspace_lock_key(arguments), None)
        is_cxl = (lambda: cancel_reg.is_cancelled(req_id)) if cancel_reg is not None else None
        with lock_source.hold(key, tkt, is_cxl) as acquired:
            rc, out_text, err_text = (
                _run_guarded() if acquired else (130, "", "[CANCELLED] Cancelled while queued.")
            )
    else:
        with lock_source:
            rc, out_text, err_text = _run_guarded()

    combined = "\n".join(s.strip() for s in (out_text, err_text) if s.strip())
    return {"content": [{"type": "text", "text": combined or f"[EXIT {rc}]"}], "isError": rc != 0}


@contextlib.contextmanager
def _claim_stdio_wire(
    stdin: TextIO | None, stdout: TextIO | None
) -> Iterator[tuple[TextIO, TextIO]]:
    if stdin is not None and stdout is not None:
        yield stdin, stdout
        return
    in_fd, out_fd = os.dup(0), os.dup(1)
    devnull_fd = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(devnull_fd, 0)
        os.dup2(2, 1)
        with (
            os.fdopen(in_fd, "r", encoding="utf-8", errors="replace", closefd=False) as r_wire,
            os.fdopen(out_fd, "w", encoding="utf-8", closefd=False) as w_wire,
        ):
            yield stdin or r_wire, stdout or w_wire
    finally:
        with contextlib.suppress(OSError):
            os.dup2(in_fd, 0)
            os.dup2(out_fd, 1)
        for fd in (devnull_fd, in_fd, out_fd):
            with contextlib.suppress(OSError):
                os.close(fd)


def _send_jsonrpc(out: TextIO, lock: threading.Lock, payload: dict[str, Any]) -> None:
    line = json.dumps(payload, ensure_ascii=False) + "\n"
    with lock:
        out.write(line)
        out.flush()


def _handle_sync_request(req_id: Any, method: str, params: Any) -> dict[str, Any] | None:
    if method == "initialize":
        p_ver = str(params.get("protocolVersion") or "") if isinstance(params, dict) else ""
        ver = p_ver if p_ver in _PROTOCOLS else "2025-03-26"
        res = {
            "protocolVersion": ver,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "ccba-peer", "version": "1.0.0"},
            "instructions": _INSTRUCTIONS,
        }
        return {"jsonrpc": "2.0", "id": req_id, "result": res}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _TOOLS}}
    return None


def _dispatch_jsonrpc_line(
    line: str,
    out_s: TextIO,
    write_lock: threading.Lock,
    spawn_call: Callable[[Any, str, Any, str | int | None], None],
    on_cancel: Callable[[Any], None] | None = None,
) -> None:
    try:
        msg = json.loads(line)
    except ValueError:
        err = {"code": -32700, "message": "Parse error"}
        _send_jsonrpc(out_s, write_lock, {"jsonrpc": "2.0", "id": None, "error": err})
        return
    if not isinstance(msg, dict) or not isinstance(msg.get("method"), str):
        rid = msg.get("id") if isinstance(msg, dict) else None
        err = {"code": -32600, "message": "Invalid Request"}
        _send_jsonrpc(out_s, write_lock, {"jsonrpc": "2.0", "id": rid, "error": err})
        return
    if "id" not in msg:
        params = msg.get("params")
        if msg["method"] == "notifications/cancelled" and on_cancel and isinstance(params, dict):
            on_cancel(params.get("requestId"))
        return
    req_id, method, params = msg["id"], msg["method"], msg.get("params")
    if sync_resp := _handle_sync_request(req_id, method, params):
        _send_jsonrpc(out_s, write_lock, sync_resp)
    elif (
        method == "tools/call" and isinstance(params, dict) and isinstance(params.get("name"), str)
    ):
        spawn_call(
            req_id, params["name"], params.get("arguments", {}), extract_progress_token(params)
        )
    else:
        code = -32602 if method == "tools/call" else -32601
        text = "Invalid params" if code == -32602 else f"Method not found: {method}"
        _send_jsonrpc(
            out_s,
            write_lock,
            {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": text}},
        )


def serve_peer_mcp(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Serves newline-delimited JSON-RPC 2.0 MCP requests over stdio."""
    write_lock = threading.Lock()
    workspace_locks, cancel_reg = _WorkspaceLocks(), _CancelRegistry()
    workers: list[threading.Thread] = []

    with _claim_stdio_wire(stdin, stdout) as (in_s, out_s):

        def _spawn(
            req_id: Any, name: str, args: Any, progress_token: str | int | None = None
        ) -> None:
            lock_key = _resolve_workspace_lock_key(args)
            lock_ticket = (lock_key, workspace_locks.reserve(lock_key))
            done_event = threading.Event()
            on_line = build_stderr_progress_handler(
                name,
                progress_token,
                lambda payload: _send_jsonrpc(out_s, write_lock, payload),
                lambda: cancel_reg.is_cancelled(req_id) or done_event.is_set(),
            )

            def _worker() -> None:
                res = _execute_tool(
                    name, args, workspace_locks, req_id, cancel_reg, lock_ticket, on_line
                )
                done_event.set()
                if cancel_reg.consume_cancelled(req_id):
                    return
                _send_jsonrpc(out_s, write_lock, {"jsonrpc": "2.0", "id": req_id, "result": res})

            workers[:] = [w for w in workers if w.is_alive()]
            t = threading.Thread(target=_worker, daemon=True)
            workers.append(t)
            t.start()

        def _on_cancel(req_id: Any) -> None:
            cancel_reg.cancel(req_id)
            workspace_locks.notify_cancel()

        for raw_line in in_s:
            if line := raw_line.strip():
                _dispatch_jsonrpc_line(line, out_s, write_lock, _spawn, _on_cancel)
        for worker in list(workers):
            worker.join()
    return 0


def run_peer_mcp_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point launching the stdio MCP server (`ccba-harness peer-mcp`)."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-mcp",
        description="Stdio Model Context Protocol (MCP) server for Level-2 peer dispatch and co-review.",
    )
    parser.add_argument(
        "--sync-runtime",
        action="store_true",
        help="Initialize or fast-update the detached sparse ccba-peer runtime worktree and exit.",
    )
    parser.add_argument(
        "--runtime-dir",
        type=Path,
        default=None,
        help="Override target runtime worktree directory (default: XDG state dir).",
    )
    parser.add_argument(
        "--hub-root",
        type=Path,
        default=None,
        help="Override Hub git repository root for --sync-runtime.",
    )
    parser.add_argument(
        "--ref",
        type=str,
        default="origin/main",
        help="Target git ref to detach-checkout during --sync-runtime (default: origin/main).",
    )
    try:
        ns = parser.parse_args(args_list)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 0
    if ns.sync_runtime:
        try:
            result = sync_peer_runtime(
                package_src_dir=_PACKAGE_SRC_DIR,
                runtime_dir=ns.runtime_dir,
                hub_root=ns.hub_root,
                ref=ns.ref,
                init_if_missing=True,
                skip_if_busy=False,
            )
        except (OSError, RuntimeError, TimeoutError, subprocess.SubprocessError) as exc:
            sys.stderr.write(f"[PEER-RUNTIME-ERROR] {exc}\n")
            return 1
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
        return 0
    return serve_peer_mcp()
