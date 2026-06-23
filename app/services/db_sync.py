"""本地 -> 远程 MySQL：DDL 探测与分批数据同步。"""
from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import pymysql
import pymysql.cursors

from app.config import settings
from app.services.db_tunnel import TunnelConfig, ssh_tunnel

SYNC_TABLE_ORDER = [
    "ingest_files",
    "prestige_taxonomy",
    "case_segments",
    "case_attachments",
    "sales_cases",
    "case_field_provenance",
    "case_prestige_tags",
    "non_standard_sales_cases",
]

DEFAULT_BATCH_SIZES = {
    "case_attachments": 200,
    "sales_cases": 50,
    "case_field_provenance": 200,
}

# OSS 迁移后附件只同步元数据，不同步过渡期 BLOB
SYNC_SKIP_COLUMNS: dict[str, set[str]] = {
    "case_attachments": {"file_data"},
}

DDL_FILES = [
    ("dw_plan/sql/schema.sql", Path(__file__).resolve().parents[4] / "dw_plan" / "sql" / "schema.sql"),
    (
        "dw_plan/sql/migrate_v3_non_standard_cases.sql",
        Path(__file__).resolve().parents[4] / "dw_plan" / "sql" / "migrate_v3_non_standard_cases.sql",
    ),
    (
        "dw_api/sql/001_add_product_affiliation.sql",
        Path(__file__).resolve().parents[2] / "sql" / "001_add_product_affiliation.sql",
    ),
    (
        "dw_api/sql/002_product_affiliation_major_minor.sql",
        Path(__file__).resolve().parents[2] / "sql" / "002_product_affiliation_major_minor.sql",
    ),
    (
        "dw_api/sql/003_product_model_catalog.sql",
        Path(__file__).resolve().parents[2] / "sql" / "003_product_model_catalog.sql",
    ),
    (
        "dw_api/sql/004_add_sales_owner.sql",
        Path(__file__).resolve().parents[2] / "sql" / "004_add_sales_owner.sql",
    ),
    (
        "dw_api/sql/migrate_v6_oss_path.sql",
        Path(__file__).resolve().parents[2] / "sql" / "migrate_v6_oss_path.sql",
    ),
]


def _conn_kwargs(host: str, port: int, user: str, password: str, database: str) -> dict[str, Any]:
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "charset": "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 15,
        "read_timeout": 600,
        "write_timeout": 600,
    }


@contextmanager
def open_connection(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    database: str,
    use_tunnel: bool,
) -> Iterator[pymysql.connections.Connection]:
    if use_tunnel and settings.ssh_jump_host:
        cfg = TunnelConfig(
            jump_host=settings.ssh_jump_host,
            jump_user=settings.ssh_jump_user,
            jump_port=settings.ssh_jump_port,
            jump_key_path=settings.ssh_jump_key_path or None,
            jump_password=settings.ssh_jump_password or None,
            remote_host=host,
            remote_port=port,
        )
        with ssh_tunnel(cfg) as local_port:
            conn = pymysql.connect(**_conn_kwargs("127.0.0.1", local_port, user, password, database))
            try:
                yield conn
            finally:
                conn.close()
    else:
        conn = pymysql.connect(**_conn_kwargs(host, port, user, password, database))
        try:
            yield conn
        finally:
            conn.close()


@contextmanager
def local_db() -> Iterator[pymysql.connections.Connection]:
    with open_connection(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        database=settings.mysql_database,
        use_tunnel=False,
    ) as conn:
        yield conn


@contextmanager
def remote_db(use_tunnel: bool = True) -> Iterator[pymysql.connections.Connection]:
    with open_connection(
        host=settings.remote_mysql_host,
        port=settings.remote_mysql_port,
        user=settings.remote_mysql_user,
        password=settings.remote_mysql_password,
        database=settings.remote_mysql_database,
        use_tunnel=use_tunnel,
    ) as conn:
        yield conn


def fetch_schema(conn: pymysql.connections.Connection, database: str) -> dict[str, list[str]]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s
            ORDER BY TABLE_NAME, ORDINAL_POSITION
            """,
            (database,),
        )
        rows = cur.fetchall()
    schema: dict[str, list[str]] = {}
    for row in rows:
        schema.setdefault(row["TABLE_NAME"], []).append(row["COLUMN_NAME"])
    return schema


def probe_remote_schema(
    remote_conn: pymysql.connections.Connection,
    expected: dict[str, list[str]],
) -> tuple[list[str], list[dict[str, Any]]]:
    remote_schema = fetch_schema(remote_conn, settings.remote_mysql_database)
    missing_tables = sorted(set(expected) - set(remote_schema))
    table_results: list[dict[str, Any]] = []

    for table, columns in expected.items():
        if table in missing_tables:
            table_results.append(
                {"table": table, "ok": False, "error": "table missing", "missing_columns": columns}
            )
            continue

        remote_cols = set(remote_schema.get(table, []))
        missing_columns = [c for c in columns if c not in remote_cols]
        if missing_columns:
            table_results.append(
                {
                    "table": table,
                    "ok": False,
                    "error": "missing columns",
                    "missing_columns": missing_columns,
                }
            )
            continue

        cols_sql = ", ".join(f"`{c}`" for c in columns)
        sql = f"SELECT {cols_sql} FROM `{table}` LIMIT 1"
        try:
            with remote_conn.cursor() as cur:
                cur.execute(sql)
            table_results.append({"table": table, "ok": True, "error": None, "missing_columns": []})
        except Exception as exc:  # noqa: BLE001
            table_results.append(
                {
                    "table": table,
                    "ok": False,
                    "error": str(exc),
                    "missing_columns": missing_columns,
                }
            )
    return missing_tables, table_results


def check_schema(use_tunnel: bool = True) -> dict[str, Any]:
    with local_db() as local_conn:
        expected = fetch_schema(local_conn, settings.mysql_database)

    try:
        with remote_db(use_tunnel=use_tunnel) as remote_conn:
            missing_tables, tables = probe_remote_schema(remote_conn, expected)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "remote_reachable": False,
            "missing_tables": sorted(expected),
            "tables": [],
            "ddl_files_suggested": [name for name, _ in DDL_FILES],
            "message": f"远程库不可达: {exc}",
        }

    ok = not missing_tables and all(t["ok"] for t in tables)
    return {
        "ok": ok,
        "remote_reachable": True,
        "missing_tables": missing_tables,
        "tables": tables,
        "ddl_files_suggested": [] if ok else [name for name, _ in DDL_FILES],
        "message": "结构一致" if ok else "远程库缺少表或字段，请先执行 DDL 补全",
    }


def _split_sql_statements(text: str) -> list[str]:
    statements: list[str] = []
    for chunk in re.split(r";\s*\n", text):
        stmt = chunk.strip()
        if not stmt or stmt.startswith("--"):
            continue
        lines = [line for line in stmt.splitlines() if not line.strip().startswith("--")]
        cleaned = "\n".join(lines).strip()
        if cleaned:
            statements.append(cleaned)
    return statements


def _column_exists(conn: pymysql.connections.Connection, table: str, column: str) -> bool:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT 1
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s AND COLUMN_NAME=%s
            LIMIT 1
            """,
            (settings.remote_mysql_database, table, column),
        )
        return cur.fetchone() is not None


def apply_ddl(use_tunnel: bool = True, files: list[str] | None = None) -> dict[str, Any]:
    selected = DDL_FILES if not files else [(name, path) for name, path in DDL_FILES if name in files]
    applied: list[str] = []
    skipped: list[str] = []
    errors: list[str] = []

    with remote_db(use_tunnel=use_tunnel) as remote_conn:
        for name, path in selected:
            if not path.exists():
                skipped.append(f"{name} (file not found)")
                continue
            text = path.read_text(encoding="utf-8")
            statements = _split_sql_statements(text)
            file_ok = True
            for stmt in statements:
                upper = stmt.upper()
                if upper.startswith("ALTER TABLE") and "ADD COLUMN" in upper:
                    match = re.search(
                        r"ALTER TABLE\s+`?(\w+)`?\s+ADD COLUMN\s+`?(\w+)`?",
                        stmt,
                        re.IGNORECASE,
                    )
                    if match and _column_exists(remote_conn, match.group(1), match.group(2)):
                        skipped.append(f"{name}: column {match.group(1)}.{match.group(2)} exists")
                        continue
                try:
                    with remote_conn.cursor() as cur:
                        cur.execute(stmt)
                    remote_conn.commit()
                except Exception as exc:  # noqa: BLE001
                    file_ok = False
                    errors.append(f"{name}: {exc}")
            if file_ok:
                applied.append(name)
    return {
        "ok": not errors,
        "applied": applied,
        "skipped": skipped,
        "errors": errors,
    }


def _batch_size_for(table: str, override: int | None) -> int:
    if override is not None:
        return max(1, override)
    return DEFAULT_BATCH_SIZES.get(table, 100)


def _sync_columns(table: str, columns: list[str]) -> list[str]:
    skip = SYNC_SKIP_COLUMNS.get(table, set())
    return [c for c in columns if c not in skip]


def _sync_table(
    local_conn: pymysql.connections.Connection,
    remote_conn: pymysql.connections.Connection,
    table: str,
    columns: list[str],
    batch_size: int,
    truncate_remote: bool,
) -> dict[str, Any]:
    if truncate_remote:
        with remote_conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            cur.execute(f"TRUNCATE TABLE `{table}`")
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
        remote_conn.commit()

    col_sql = ", ".join(f"`{c}`" for c in columns)
    placeholders = ", ".join(["%s"] * len(columns))
    update_sql = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in columns if c != "id")
    insert_sql = (
        f"INSERT INTO `{table}` ({col_sql}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {update_sql}"
    )

    last_id = 0
    rows_synced = 0
    batches = 0

    while True:
        with local_conn.cursor() as cur:
            cur.execute(
                f"SELECT {col_sql} FROM `{table}` WHERE `id` > %s ORDER BY `id` ASC LIMIT %s",
                (last_id, batch_size),
            )
            rows = cur.fetchall()
        if not rows:
            break

        values = [tuple(row[c] for c in columns) for row in rows]
        with remote_conn.cursor() as cur:
            cur.executemany(insert_sql, values)
        remote_conn.commit()

        batches += 1
        rows_synced += len(rows)
        last_id = int(rows[-1]["id"])

    return {"table": table, "rows_synced": rows_synced, "batches": batches, "ok": True, "error": None}


def sync_data(
    use_tunnel: bool = True,
    tables: list[str] | None = None,
    batch_size: int | None = None,
    truncate_remote: bool = False,
) -> dict[str, Any]:
    schema_check = check_schema(use_tunnel=use_tunnel)
    if not schema_check["ok"]:
        return {
            "ok": False,
            "tables": [],
            "total_rows": 0,
            "message": "结构校验未通过，请先执行 /api/sync/schema-check 与 /api/sync/apply-ddl",
        }

    selected_tables = tables or SYNC_TABLE_ORDER
    unknown = [t for t in selected_tables if t not in SYNC_TABLE_ORDER]
    if unknown:
        return {
            "ok": False,
            "tables": [],
            "total_rows": 0,
            "message": f"未知表: {', '.join(unknown)}",
        }

    ordered = [t for t in SYNC_TABLE_ORDER if t in selected_tables]
    results: list[dict[str, Any]] = []
    total_rows = 0

    with local_db() as local_conn, remote_db(use_tunnel=use_tunnel) as remote_conn:
        expected = fetch_schema(local_conn, settings.mysql_database)
        with remote_conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            cur.execute("SET UNIQUE_CHECKS=0")
        remote_conn.commit()

        for table in ordered:
            columns = _sync_columns(table, expected[table])
            size = _batch_size_for(table, batch_size)
            try:
                result = _sync_table(
                    local_conn,
                    remote_conn,
                    table,
                    columns,
                    size,
                    truncate_remote,
                )
            except Exception as exc:  # noqa: BLE001
                result = {
                    "table": table,
                    "rows_synced": 0,
                    "batches": 0,
                    "ok": False,
                    "error": str(exc),
                }
            results.append(result)
            total_rows += result["rows_synced"]
            if not result["ok"]:
                break

        with remote_conn.cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
            cur.execute("SET UNIQUE_CHECKS=1")
        remote_conn.commit()

    ok = all(r["ok"] for r in results)
    return {
        "ok": ok,
        "tables": results,
        "total_rows": total_rows,
        "message": "同步完成" if ok else "同步中断，请查看表级错误",
    }
