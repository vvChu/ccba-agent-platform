"""ccba_harness.cli.commands.peer_cooldown - Inspect or clear peer quota and refusal cooldowns."""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Sequence
from typing import Any

from ccba_harness._peer_failover import load_active_cooldowns, resolve_cooldown_path
from ccba_harness._peer_refusal_guard import clear_peer_cooldowns, resolve_refusal_strikes_path


def _build_cooldown_status_payload() -> dict[str, Any]:
    """Collect active quota cooldowns and current store paths for CLI display."""
    now_ts = time.time()
    active = load_active_cooldowns(now=now_ts)
    items: list[dict[str, Any]] = []
    for model, rec in sorted(active.items()):
        exp = float(rec.get("expires_at", 0.0) or 0.0)
        items.append(
            {
                "model": model,
                "remaining_seconds": max(0, int(exp - now_ts)),
                "expires_at": exp,
                "reason": str(rec.get("reason") or ""),
            }
        )
    cd_path = resolve_cooldown_path()
    st_path = resolve_refusal_strikes_path()
    return {
        "active_cooldowns": items,
        "cooldown_path": str(cd_path) if cd_path is not None else None,
        "strikes_path": str(st_path) if st_path is not None else None,
    }


def _print_cooldown_status(payload: dict[str, Any], *, as_json: bool) -> None:
    """Print active cooldown status as JSON or concise human-readable lines."""
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    items = payload.get("active_cooldowns") or []
    if not items:
        print("No active peer cooldowns.")
        return
    for item in items:
        print(f"{item['model']}: {item['remaining_seconds']}s remaining ({item['reason']})")


def run_peer_cooldown_cli(args_list: Sequence[str] | None = None) -> int:
    """CLI entry point for inspecting or clearing peer quota/refusal cooldowns."""
    parser = argparse.ArgumentParser(
        prog="ccba-harness peer-cooldown",
        description="Inspect or clear peer model quota and refusal cooldowns.",
    )
    parser.add_argument("--json", action="store_true", help="Print structured JSON output.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--clear",
        type=str,
        default=None,
        metavar="MODEL",
        help="Clear cooldown and refusal strike entries for a specific model.",
    )
    group.add_argument(
        "--clear-all",
        action="store_true",
        help="Clear all cooldown and refusal strike entries.",
    )
    args = parser.parse_args(args_list)

    if args.clear is not None or args.clear_all:
        res = clear_peer_cooldowns(model=args.clear, clear_all=bool(args.clear_all))
        if args.json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            cd_cnt = len(res["cleared_cooldowns"])
            st_cnt = len(res["cleared_strikes"])
            print(f"[OK] Cleared {cd_cnt} cooldown(s) and {st_cnt} refusal strike key(s).")
        return 0

    payload = _build_cooldown_status_payload()
    _print_cooldown_status(payload, as_json=bool(args.json))
    return 0
