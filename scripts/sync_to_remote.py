"""本地 case_archiving -> 远程库：结构探测 + DDL 补全 + 分批同步。

用法：
  python scripts/sync_to_remote.py check
  python scripts/sync_to_remote.py apply-ddl
  python scripts/sync_to_remote.py sync
  python scripts/sync_to_remote.py all

环境变量见 .env.example（REMOTE_MYSQL_* / SSH_JUMP_*）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import db_sync  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync local MySQL to remote via SSH jump")
    parser.add_argument("action", choices=["check", "apply-ddl", "sync", "all"])
    parser.add_argument("--no-tunnel", action="store_true", help="直连远程，不经 SSH 跳板")
    parser.add_argument("--tables", nargs="*", help="仅同步指定表")
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--truncate", action="store_true", help="同步前清空远程表")
    args = parser.parse_args()

    use_tunnel = not args.no_tunnel

    if args.action in ("check", "all"):
        result = db_sync.check_schema(use_tunnel=use_tunnel)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["ok"] and args.action == "check":
            sys.exit(1)

    if args.action in ("apply-ddl", "all"):
        result = db_sync.apply_ddl(use_tunnel=use_tunnel)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["ok"]:
            sys.exit(1)
        recheck = db_sync.check_schema(use_tunnel=use_tunnel)
        print(json.dumps(recheck, ensure_ascii=False, indent=2))
        if not recheck["ok"]:
            sys.exit(1)

    if args.action in ("sync", "all"):
        result = db_sync.sync_data(
            use_tunnel=use_tunnel,
            tables=args.tables,
            batch_size=args.batch_size,
            truncate_remote=args.truncate,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["ok"]:
            sys.exit(1)


if __name__ == "__main__":
    main()
