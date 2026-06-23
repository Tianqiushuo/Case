#!/usr/bin/env python3
"""导出 SYNC_COMPLETE 之后本地改动的 sales_cases + 联动 provenance 补丁 SQL。"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.sql_deploy_snippet import AUDIT_SAFE_FOOTER, AUDIT_SAFE_HEADER  # noqa: E402

# SYNC_COMPLETE 后本地修正：6 条客户名 + 15 条正文/展示修正（2026-06-23 09:17）
DEFAULT_CASE_IDS = [
    1, 5, 7, 69, 70, 80, 231, 234, 242, 257, 684, 690, 691, 966, 969, 977, 988, 1158, 1259, 1341, 1344,
]


def mysql_args() -> list[str]:
    return [
        "mysqldump",
        f"--host={settings.mysql_host}",
        f"--port={settings.mysql_port}",
        f"--user={settings.mysql_user}",
        f"--password={settings.mysql_password}",
        "--no-create-info",
        "--complete-insert",
        "--skip-triggers",
        "--compact",
    ]


def strip_dump(text: str) -> str:
    skip = ("@saved_cs_client", "@OLD_", "LOCK TABLES", "UNLOCK TABLES", "-- Dump completed")
    out: list[str] = []
    for line in text.splitlines():
        if any(s in line for s in skip):
            continue
        if line.startswith("-- MySQL dump") or line.startswith("-- Host:"):
            continue
        out.append(line)
    return "\n".join(out).strip()


def replace_to_upsert(sql: str, table: str) -> str:
    """REPLACE -> INSERT ... ON DUPLICATE KEY UPDATE（避免 attachment FK 类问题）。"""
    pattern = re.compile(
        rf"REPLACE INTO `{table}` \((?P<cols>[^)]+)\) VALUES (?P<vals>.+?);",
        re.S,
    )

    def _one(m: re.Match) -> str:
        cols = m.group("cols")
        vals = m.group("vals").strip()
        names = [c.strip().strip("`") for c in cols.split(",")]
        updates = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in names if c != "id")
        return (
            f"INSERT INTO `{table}` ({cols}) VALUES {vals}\n"
            f"ON DUPLICATE KEY UPDATE {updates};"
        )

    return pattern.sub(_one, sql)


def dump_table_rows(table: str, ids: list[int]) -> str:
    if not ids:
        return ""
    id_sql = ",".join(map(str, ids))
    cmd = mysql_args() + [
        settings.mysql_database,
        table,
        f"--where=id IN ({id_sql})",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout)
    body = strip_dump(proc.stdout)
    return replace_to_upsert(body, table) if body else ""


def dump_provenance_for_cases(case_ids: list[int]) -> str:
    if not case_ids:
        return ""
    id_sql = ",".join(map(str, case_ids))
    db = SessionLocal()
    try:
        prov_ids = [
            int(x)
            for x in db.execute(
                text(f"SELECT id FROM case_field_provenance WHERE sales_case_id IN ({id_sql}) ORDER BY id")
            ).scalars().all()
        ]
    finally:
        db.close()
    if not prov_ids:
        return ""
    lines = [
        f"-- 联动 {len(case_ids)} 个 sales_cases，刷新 provenance {len(prov_ids)} 行",
        f"DELETE FROM `case_field_provenance` WHERE `sales_case_id` IN ({id_sql});",
        "",
    ]
    body = dump_table_rows("case_field_provenance", prov_ids)
    return "\n".join(lines) + body


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", type=int, nargs="*", default=DEFAULT_CASE_IDS)
    parser.add_argument(
        "--out",
        default=str(ROOT / "sql" / "export" / "patches" / "post_sync_local_updates_2026-06-23.sql"),
    )
    args = parser.parse_args()

    ids = sorted(set(args.ids))
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    parts = [
        f"-- case_archiving 本地补丁 | {ts}",
        f"-- sales_cases: {len(ids)} 条（客户名修正 + 正文 list_layout 等）",
        "-- PROD 执行前已 SYNC_COMPLETE；本文件仅增量 UPDATE",
        AUDIT_SAFE_HEADER,
        "SET FOREIGN_KEY_CHECKS=0;",
        "",
        f"-- ids: {','.join(map(str, ids))}",
        "",
        dump_table_rows("sales_cases", ids),
        "",
        dump_provenance_for_cases(ids),
        "",
        "SET FOREIGN_KEY_CHECKS=1;",
        AUDIT_SAFE_FOOTER,
    ]
    out.write_text("\n".join(p for p in parts if p is not None) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB, cases={len(ids)})")


if __name__ == "__main__":
    main()
