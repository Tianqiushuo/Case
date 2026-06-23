#!/usr/bin/env python3
"""导出 SYNC_COMPLETE 之后本地改动的 sales_cases + 联动 provenance 补丁 SQL。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402
from app.services.sql_deploy_snippet import AUDIT_SAFE_FOOTER, AUDIT_SAFE_HEADER  # noqa: E402

# SYNC_COMPLETE 后本地修正：6 条客户名 + 15 条正文/展示修正（2026-06-23 09:17）
DEFAULT_CASE_IDS = [
    1, 5, 7, 69, 70, 80, 231, 234, 242, 257, 684, 690, 691, 966, 969, 977, 988, 1158, 1259, 1341, 1344,
]


def sql_literal(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float, Decimal)):
        return str(val)
    if isinstance(val, bytes):
        return "0x" + val.hex()
    if isinstance(val, (dict, list)):
        val = json.dumps(val, ensure_ascii=False, separators=(",", ":"))
    elif isinstance(val, (datetime, date, time)):
        val = val.strftime("%Y-%m-%d %H:%M:%S") if isinstance(val, datetime) else str(val)
    s = str(val).replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")
    return "'" + s.replace("'", "''") + "'"


def table_columns(db, table: str) -> list[str]:
    return list(
        db.execute(
            text(
                """
                SELECT COLUMN_NAME FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA='case_archiving' AND TABLE_NAME=:t
                ORDER BY ORDINAL_POSITION
                """
            ),
            {"t": table},
        ).scalars()
    )


def upsert_row(table: str, columns: list[str], row: dict) -> str:
    col_sql = ", ".join(f"`{c}`" for c in columns)
    vals = ", ".join(sql_literal(row[c]) for c in columns)
    updates = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in columns if c != "id")
    return (
        f"INSERT INTO `{table}` ({col_sql}) VALUES ({vals}) "
        f"ON DUPLICATE KEY UPDATE {updates};"
    )


def dump_rows_upsert(db, table: str, ids: list[int]) -> str:
    if not ids:
        return ""
    columns = table_columns(db, table)
    id_sql = ",".join(map(str, ids))
    rows = db.execute(
        text(f"SELECT {', '.join('`' + c + '`' for c in columns)} FROM `{table}` WHERE id IN ({id_sql}) ORDER BY id")
    ).mappings().all()
    parts: list[str] = []
    for row in rows:
        parts.append(upsert_row(table, columns, dict(row)))
    return "\n\n".join(parts)


def dump_provenance_for_cases(db, case_ids: list[int]) -> str:
    if not case_ids:
        return ""
    id_sql = ",".join(map(str, case_ids))
    prov_ids = [
        int(x)
        for x in db.execute(
            text(f"SELECT id FROM case_field_provenance WHERE sales_case_id IN ({id_sql}) ORDER BY id")
        ).scalars().all()
    ]
    if not prov_ids:
        return ""
    lines = [
        f"-- 联动 {len(case_ids)} 个 sales_cases，刷新 provenance {len(prov_ids)} 行",
        f"DELETE FROM `case_field_provenance` WHERE `sales_case_id` IN ({id_sql});",
        "",
    ]
    return "\n".join(lines) + dump_rows_upsert(db, "case_field_provenance", prov_ids)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", type=int, nargs="*", default=DEFAULT_CASE_IDS)
    parser.add_argument(
        "--out",
        default=str(ROOT / "sql" / "export" / "patches" / "post_sync_local_updates_2026-06-23.sql"),
    )
    parser.add_argument(
        "--split-dir",
        default="",
        help="若指定，额外按 case id 拆成单文件（Navicat 逐条执行）",
    )
    args = parser.parse_args()

    ids = sorted(set(args.ids))
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    db = SessionLocal()
    try:
        sales_sql = dump_rows_upsert(db, "sales_cases", ids)
        prov_sql = dump_provenance_for_cases(db, ids)
        parts = [
            f"-- case_archiving 本地补丁 | {ts}",
            f"-- sales_cases: {len(ids)} 条（客户名修正 + 正文 list_layout 等）",
            "-- 每条 sales_cases 为单行 INSERT ... ON DUPLICATE KEY UPDATE",
            AUDIT_SAFE_HEADER,
            "SET FOREIGN_KEY_CHECKS=0;",
            "",
            f"-- ids: {','.join(map(str, ids))}",
            "",
            sales_sql,
            "",
            prov_sql,
            "",
            "SET FOREIGN_KEY_CHECKS=1;",
            AUDIT_SAFE_FOOTER,
        ]
        if args.split_dir:
            split = Path(args.split_dir)
            split.mkdir(parents=True, exist_ok=True)
            columns = table_columns(db, "sales_cases")
            id_sql = ",".join(map(str, ids))
            rows = db.execute(
                text(
                    f"SELECT {', '.join('`' + c + '`' for c in columns)} "
                    f"FROM `sales_cases` WHERE id IN ({id_sql}) ORDER BY id"
                )
            ).mappings().all()
            header = AUDIT_SAFE_HEADER + "SET FOREIGN_KEY_CHECKS=0;\n\n"
            footer = "\nSET FOREIGN_KEY_CHECKS=1;\n"
            for row in rows:
                cid = int(row["id"])
                case_key = row.get("case_key", cid)
                body = upsert_row("sales_cases", columns, dict(row))
                (split / f"sales_case_{cid:04d}_{case_key.replace(':', '_')}.sql").write_text(
                    header + body + footer,
                    encoding="utf-8",
                )
            print(f"Split {len(rows)} files -> {split}")
    finally:
        db.close()

    out.write_text("\n".join(p for p in parts if p is not None) + "\n", encoding="utf-8")
    upsert_n = out.read_text(encoding="utf-8").count("ON DUPLICATE KEY UPDATE")
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB, cases={len(ids)}, upserts={upsert_n})")


if __name__ == "__main__":
    main()
