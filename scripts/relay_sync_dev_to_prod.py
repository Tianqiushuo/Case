#!/usr/bin/env python3
"""
两阶段中继同步：测试服务器从开发机读库 → 落盘中转 → 再写入线上库。

部署在测试服务器上执行（测试机能直连线上 10.6.100.31）。

阶段一 pull  开发机 MySQL（数据源）→ 测试机本地中转目录
阶段二 push  中转目录 → 线上 MySQL

用法（在 dw_api 根目录或 scripts 目录）:
  python scripts/relay_sync_dev_to_prod.py pull          # 仅阶段一
  python scripts/relay_sync_dev_to_prod.py push          # 仅阶段二
  python scripts/relay_sync_dev_to_prod.py run           # 一+二
  python scripts/relay_sync_dev_to_prod.py status        # 查看中转目录摘要
  python scripts/relay_sync_dev_to_prod.py pull --table sales_cases

环境变量（测试服务器 .env）:

  # 阶段一：开发机数据库（数据源）
  DEV_MYSQL_HOST=127.0.0.1          # 若 MySQL 仅监听开发机本机，配 SSH 隧道后填 127.0.0.1
  DEV_MYSQL_PORT=3306
  DEV_MYSQL_USER=root
  DEV_MYSQL_PASSWORD=...
  DEV_MYSQL_DATABASE=case_archiving

  # 开发机 SSH（MySQL 未对测试机开放时，从测试机 SSH 到开发机做端口转发）
  DEV_SSH_JUMP_HOST=192.168.x.x
  DEV_SSH_JUMP_USER=your_user
  DEV_SSH_JUMP_PORT=22
  DEV_SSH_JUMP_KEY_PATH=              # 密钥或密码二选一
  DEV_SSH_JUMP_PASSWORD=

  # 阶段二：线上库（测试机直连，勿开隧道）
  REMOTE_MYSQL_HOST=10.6.100.31
  REMOTE_MYSQL_PORT=3306
  REMOTE_MYSQL_USER=sdkb
  REMOTE_MYSQL_PASSWORD=...
  REMOTE_MYSQL_DATABASE=case_archiving

  # 中转目录（测试服务器本地磁盘）
  RELAY_STAGING_DIR=./relay_staging/case_archiving

依赖: pymysql, python-dotenv；SSH 隧道需 sshtunnel 或系统 ssh 客户端。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import pymysql
from dotenv import load_dotenv
from pymysql.cursors import DictCursor

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.services.db_tunnel import TunnelConfig, ssh_tunnel  # noqa: E402

# 与 db_sync 一致的外键顺序；含 product_model_catalog
TABLE_SPECS: list[tuple[str, str | None, list[str] | None]] = [
    ("ingest_files", "id", None),
    ("prestige_taxonomy", "id", None),
    ("case_segments", "id", None),
    ("case_attachments", "id", ["file_data"]),
    ("sales_cases", "id", None),
    ("case_field_provenance", "id", None),
    ("case_prestige_tags", "id", None),
    ("non_standard_sales_cases", "id", None),
    ("product_model_catalog", "id", None),
]

DEFAULT_BATCH = 50
MANIFEST = "manifest.json"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (datetime, date, time)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return str(obj)
    if isinstance(obj, bytes):
        return {"__bytes_b64__": True, "data": obj.hex()}
    raise TypeError(f"不可 JSON 序列化: {type(obj)}")


def _json_object_hook(d: dict) -> Any:
    if d.get("__bytes_b64__"):
        return bytes.fromhex(d["data"])
    return d


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _staging_dir() -> Path:
    raw = _env("RELAY_STAGING_DIR", "./relay_staging/case_archiving")
    p = Path(raw)
    if not p.is_absolute():
        p = _ROOT / p
    return p


def _dev_mysql_cfg(host: str, port: int) -> dict[str, Any]:
    return {
        "host": host,
        "port": port,
        "user": _env("DEV_MYSQL_USER", "root"),
        "password": _env("DEV_MYSQL_PASSWORD"),
        "database": _env("DEV_MYSQL_DATABASE", "case_archiving"),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "connect_timeout": 30,
        "read_timeout": 600,
        "write_timeout": 600,
    }


def _prod_mysql_cfg() -> dict[str, Any]:
    return {
        "host": _env("REMOTE_MYSQL_HOST"),
        "port": int(_env("REMOTE_MYSQL_PORT", "3306")),
        "user": _env("REMOTE_MYSQL_USER"),
        "password": _env("REMOTE_MYSQL_PASSWORD"),
        "database": _env("REMOTE_MYSQL_DATABASE", "case_archiving"),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "connect_timeout": 30,
        "read_timeout": 600,
        "write_timeout": 600,
    }


@contextmanager
def dev_connection() -> Iterator[pymysql.Connection]:
    """连接开发机 MySQL；必要时经 SSH 隧道。"""
    jump = _env("DEV_SSH_JUMP_HOST")
    if jump:
        cfg = TunnelConfig(
            jump_host=jump,
            jump_user=_env("DEV_SSH_JUMP_USER"),
            jump_port=int(_env("DEV_SSH_JUMP_PORT", "22")),
            jump_key_path=_env("DEV_SSH_JUMP_KEY_PATH") or None,
            jump_password=_env("DEV_SSH_JUMP_PASSWORD") or None,
            remote_host=_env("DEV_MYSQL_HOST", "127.0.0.1"),
            remote_port=int(_env("DEV_MYSQL_PORT", "3306")),
        )
        with ssh_tunnel(cfg) as local_port:
            conn = pymysql.connect(**_dev_mysql_cfg("127.0.0.1", local_port))
            try:
                yield conn
            finally:
                conn.close()
    else:
        conn = pymysql.connect(
            **_dev_mysql_cfg(
                _env("DEV_MYSQL_HOST", "127.0.0.1"),
                int(_env("DEV_MYSQL_PORT", "3306")),
            )
        )
        try:
            yield conn
        finally:
            conn.close()


@contextmanager
def prod_connection() -> Iterator[pymysql.Connection]:
    conn = pymysql.connect(**_prod_mysql_cfg())
    try:
        yield conn
    finally:
        conn.close()


def _table_columns(conn: pymysql.Connection, table: str, skip: list[str] | None) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(f"SHOW COLUMNS FROM `{table}`")
        cols = [r["Field"] for r in cur.fetchall()]
    if skip:
        cols = [c for c in cols if c not in skip]
    return cols


def _fetch_batch(
    conn: pymysql.Connection,
    table: str,
    columns: list[str],
    pk: str,
    last_id: int,
    limit: int,
) -> list[dict]:
    col_sql = ", ".join(f"`{c}`" for c in columns)
    sql = f"SELECT {col_sql} FROM `{table}` WHERE `{pk}` > %s ORDER BY `{pk}` ASC LIMIT %s"
    with conn.cursor() as cur:
        cur.execute(sql, (last_id, limit))
        return list(cur.fetchall())


def _batch_path(staging: Path, table: str, batch_no: int) -> Path:
    return staging / table / f"batch_{batch_no:05d}.json"


def cmd_pull(tables: list[str] | None, batch_size: int) -> int:
    staging = _staging_dir()
    staging.mkdir(parents=True, exist_ok=True)

    manifest: dict[str, Any] = {
        "pulled_at": datetime.now().isoformat(),
        "batch_size": batch_size,
        "tables": {},
    }

    specs = [s for s in TABLE_SPECS if not tables or s[0] in tables]
    if not specs:
        print("未匹配到表名", file=sys.stderr)
        return 1

    print(f"阶段一 pull：开发机 → {staging}")
    with dev_connection() as src:
        for table, pk, skip_cols in specs:
            if pk is None:
                print(f"  跳过 {table}（无主键分批）")
                continue
            columns = _table_columns(src, table, skip_cols)
            (staging / table).mkdir(parents=True, exist_ok=True)

            last_id = 0
            batch_no = 0
            total = 0
            batch_files: list[str] = []

            while True:
                rows = _fetch_batch(src, table, columns, pk, last_id, batch_size)
                if not rows:
                    break
                batch_no += 1
                path = _batch_path(staging, table, batch_no)
                payload = {
                    "table": table,
                    "pk": pk,
                    "columns": columns,
                    "batch": batch_no,
                    "rows": rows,
                }
                path.write_text(
                    json.dumps(payload, ensure_ascii=False, default=_json_default),
                    encoding="utf-8",
                )
                batch_files.append(path.name)
                total += len(rows)
                last_id = int(rows[-1][pk])
                print(f"  {table} batch {batch_no}: {len(rows)} 行 (last {pk}={last_id})")

            manifest["tables"][table] = {
                "pk": pk,
                "columns": columns,
                "batches": batch_no,
                "rows": total,
                "files": batch_files,
            }
            print(f"  {table} 合计 {total} 行，{batch_no} 个批次")

    (staging / MANIFEST).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"manifest 已写入 {staging / MANIFEST}")
    return 0


def _upsert_batch(
    conn: pymysql.Connection,
    table: str,
    columns: list[str],
    rows: list[dict],
) -> None:
    if not rows:
        return
    col_sql = ", ".join(f"`{c}`" for c in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    updates = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in columns if c != "id")
    sql = (
        f"INSERT INTO `{table}` ({col_sql}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    values = [tuple(row[c] for c in columns) for row in rows]
    with conn.cursor() as cur:
        cur.executemany(sql, values)
    conn.commit()


def _delete_orphans(
    conn: pymysql.Connection,
    table: str,
    pk: str,
    keep_ids: set[int],
) -> int:
    with conn.cursor() as cur:
        cur.execute(f"SELECT `{pk}` FROM `{table}`")
        remote_ids = {int(r[pk]) for r in cur.fetchall()}
    to_delete = remote_ids - keep_ids
    if not to_delete:
        return 0
    id_list = sorted(to_delete)
    deleted = 0
    chunk = 500
    with conn.cursor() as cur:
        for i in range(0, len(id_list), chunk):
            part = id_list[i : i + chunk]
            ph = ", ".join(["%s"] * len(part))
            cur.execute(f"DELETE FROM `{table}` WHERE `{pk}` IN ({ph})", part)
            deleted += cur.rowcount
    conn.commit()
    return deleted


def cmd_push(delete_orphans: bool, tables: list[str] | None) -> int:
    staging = _staging_dir()
    manifest_path = staging / MANIFEST
    if not manifest_path.is_file():
        print(f"未找到 {manifest_path}，请先执行 pull", file=sys.stderr)
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    table_names = list(manifest.get("tables", {}).keys())
    if tables:
        table_names = [t for t in table_names if t in tables]
        # 保持外键顺序
        order = [s[0] for s in TABLE_SPECS]
        table_names.sort(key=lambda t: order.index(t) if t in order else 999)

    print(f"阶段二 push：{staging} → 线上 {_env('REMOTE_MYSQL_HOST')}")
    ids_by_table: dict[str, set[int]] = {}

    with prod_connection() as dst:
        for table in table_names:
            info = manifest["tables"][table]
            pk = info["pk"]
            columns = info["columns"]
            files = info.get("files") or []
            total_pushed = 0
            all_ids: set[int] = set()

            for fname in files:
                path = staging / table / fname
                if not path.is_file():
                    print(f"  警告：缺失 {path}", file=sys.stderr)
                    continue
                payload = json.loads(path.read_text(encoding="utf-8"), object_hook=_json_object_hook)
                rows = payload["rows"]
                _upsert_batch(dst, table, columns, rows)
                for r in rows:
                    all_ids.add(int(r[pk]))
                total_pushed += len(rows)
                print(f"  {table} {fname}: {len(rows)} 行已写入")

            ids_by_table[table] = all_ids
            print(f"  {table} 合计写入 {total_pushed} 行")

        if delete_orphans:
            for table in reversed([t for t in table_names if t in ids_by_table]):
                info = manifest["tables"][table]
                n = _delete_orphans(dst, table, info["pk"], ids_by_table[table])
                if n:
                    print(f"  {table} 删除线上多余 {n} 行")

    print("push 完成")
    return 0


def cmd_status() -> int:
    staging = _staging_dir()
    manifest_path = staging / MANIFEST
    if not manifest_path.is_file():
        print(f"中转目录 {staging} 尚无 manifest（未 pull）")
        return 0
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    print(f"中转目录: {staging}")
    print(f"pull 时间: {manifest.get('pulled_at')}")
    print(f"batch_size: {manifest.get('batch_size')}")
    for table, info in manifest.get("tables", {}).items():
        print(f"  {table}: {info.get('rows')} 行, {info.get('batches')} 批次")
    return 0


def main() -> int:
    load_dotenv(_ROOT / ".env")

    parser = argparse.ArgumentParser(description="两阶段：开发机读库 → 中转 → 线上写入")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_pull = sub.add_parser("pull", help="阶段一：从开发机读到中转目录")
    p_pull.add_argument("--table", action="append", dest="tables", help="仅同步指定表，可重复")
    p_pull.add_argument("--batch-size", type=int, default=DEFAULT_BATCH)

    p_push = sub.add_parser("push", help="阶段二：从中转目录写入线上")
    p_push.add_argument("--table", action="append", dest="tables")
    p_push.add_argument(
        "--delete-orphans",
        action="store_true",
        help="删除线上存在但本次中转未包含的主键（与开发机完全一致时用）",
    )

    p_run = sub.add_parser("run", help="pull 后立即 push")
    p_run.add_argument("--table", action="append", dest="tables")
    p_run.add_argument("--batch-size", type=int, default=DEFAULT_BATCH)
    p_run.add_argument("--delete-orphans", action="store_true")

    sub.add_parser("status", help="查看中转目录摘要")

    args = parser.parse_args()

    if args.cmd == "pull":
        return cmd_pull(args.tables, args.batch_size)
    if args.cmd == "push":
        return cmd_push(args.delete_orphans, args.tables)
    if args.cmd == "run":
        rc = cmd_pull(args.tables, args.batch_size)
        if rc != 0:
            return rc
        return cmd_push(args.delete_orphans, args.tables)
    if args.cmd == "status":
        return cmd_status()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
