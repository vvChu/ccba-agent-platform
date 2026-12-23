"""Spoke lifecycle command handlers for `ccba-platform`."""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

_ROOT_DIR = Path(__file__).resolve().parents[2]


def _resolve_spoke_status(sp_path: str, last_sync_str: str, now: datetime) -> str:
    """Evaluate health badge for a single registered Spoke entry."""
    if not os.path.exists(sp_path):
        return "❌ MISSING"
    try:
        sync_dt = datetime.fromisoformat(last_sync_str)
        if (now - sync_dt).days > 30:
            return "⚠️ OUTDATED"
    except Exception:
        pass
    return "🟢 ACTIVE"


def display_spoke_health_dashboard(hub_root: Path | None = None) -> int:
    """Display health and sync status of all registered CCBA Spokes."""
    from scripts.spoke.decrypt_spoke_registry import get_registered_spokes

    spokes = get_registered_spokes(hub_root=hub_root or _ROOT_DIR)
    banner = "=" * 90
    print(f"{banner}\n                      🏛️  CCBA SPOKE HEALTH & DRIFT DASHBOARD\n{banner}")
    if not spokes:
        print("  Không tìm thấy Spoke nào được đăng ký trong Hub Registry.")
        print("  Gợi ý: Dùng '/ccba-init-spoke' hoặc '/ccba-spoke-adopter' để kết nối Spoke mới.")
        print(banner)
        return 0

    print(
        f"{'Tên Spoke':<22} | {'Loại Nghiệp Vụ':<16} | {'Lần Đồng Bộ Cuối':<20} | {'Trạng Thái':<12} | {'Đường Dẫn Vật Lý'}"
    )
    print("-" * 105)
    now = datetime.now()
    for sp in spokes:
        sp_name = sp.get("name", "Unknown")
        sp_type = sp.get("archetype") or sp.get("project_type", "Unknown")
        sp_path = sp.get("path", "")
        last_sync_str = sp.get("last_sync", "")
        status = _resolve_spoke_status(sp_path, last_sync_str, now)
        display_sync = last_sync_str[:19].replace("T", " ") if last_sync_str else "Chưa rõ"
        print(f"{sp_name:<22} | {sp_type:<16} | {display_sync:<20} | {status:<12} | {sp_path}")

    print("=" * 105)
    print(f"Tổng số: {len(spokes)} Spoke(s) đăng ký trong hệ sinh thái.")
    print("Gợi ý: Chạy 'ccba-platform sync-spoke --all' để đồng bộ toàn bộ Spoke.")
    return 0


def handle_init_spoke(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Dispatch `init-spoke` subcommand."""
    from scripts.spoke.spoke_initializer import init_project

    if (
        args.path_opt
        and args.spoke_path
        and Path(args.path_opt).resolve() != Path(args.spoke_path).resolve()
    ):
        print(
            f"❌ Error: Conflicting spoke paths specified: '{args.spoke_path}' (positional) vs '{args.path_opt}' (-p/--path).\n"
            "   Please specify only one destination path.",
            file=sys.stderr,
        )
        return 1
    target = args.path_opt or args.spoke_path or "."
    return init_project(
        target,
        hub_root,
        args.name,
        args.archetype,
        args.project_type,
        args.mode,
        args.sub_type,
        args.dry_run,
        args.force,
        args.sync,
        args.bootstrap,
        args.init_git,
    )


def handle_adopt_spoke(args: argparse.Namespace) -> int:
    """Dispatch `adopt-spoke` subcommand."""
    from scripts.spoke.spoke_adopter import adopt_project

    return adopt_project(
        args.spoke_path, args.dry_run, args.project_type, args.mode, args.archetype, args.force
    )


def build_sync_spoke_argv(args: argparse.Namespace) -> tuple[list[str] | None, int]:
    """Translate `ccba-platform sync-spoke` args into `run_spoke_sync_cli` argv."""
    spoke_opt = getattr(args, "spoke", None)
    spoke_pos = getattr(args, "spoke_path", None)
    if spoke_opt and spoke_pos and Path(spoke_opt).resolve() != Path(spoke_pos).resolve():
        print(
            f"❌ Error: Conflicting spoke paths specified: '{spoke_pos}' (positional) vs '{spoke_opt}' (--spoke).\n"
            "   Please specify only one destination path.",
            file=sys.stderr,
        )
        return None, 1

    target = spoke_opt or spoke_pos or "."
    argv = ["--spoke", str(target)]
    if getattr(args, "sync_item", None):
        argv.extend(["--sync-item", str(args.sync_item)])
    if getattr(args, "verify_timeout", None) is not None:
        argv.extend(["--verify-timeout", str(args.verify_timeout)])
    for attr, flag in (
        ("all", "--all"),
        ("include_sandboxes", "--include-sandboxes"),
        ("dry_run", "--dry-run"),
        ("apply", "--apply"),
        ("force", "--force"),
        ("bootstrap", "--bootstrap"),
        ("verify", "--verify"),
        ("no_backup", "--no-backup"),
        ("rollback", "--rollback"),
        ("list_backups", "--list-backups"),
        ("pull_assets", "--pull-assets"),
        ("allow_stale_catalog", "--allow-stale-catalog"),
        ("prune_unscoped", "--prune-unscoped"),
    ):
        if getattr(args, attr, False):
            argv.append(flag)
    return argv, 0


def handle_sync_spoke(args: argparse.Namespace) -> int:
    """Delegate `sync-spoke` subcommand directly to `scripts.spoke.sync.cli.run_spoke_sync_cli`."""
    argv, err_code = build_sync_spoke_argv(args)
    if argv is None:
        return err_code
    from scripts.spoke.sync.cli import run_spoke_sync_cli

    return int(run_spoke_sync_cli(argv))


def handle_bootstrap_spoke(args: argparse.Namespace, *, hub_root: Path = _ROOT_DIR) -> int:
    """Dispatch `bootstrap-spoke` subcommand."""
    from scripts.spoke.spoke_bootstrap import SpokeBootstrapper

    bs = SpokeBootstrapper(spoke_path=args.spoke_path, hub_path=hub_root)
    return bs.bootstrap(args.create_venv, args.dry_run, args.check_only, args.force)
