"""对比 case_archiving_dml_YYYY-MM-DD 全量导出包与当前库，生成增量同步 DML。"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.sql_deploy_snippet import AUDIT_SAFE_FOOTER, AUDIT_SAFE_HEADER, strip_audit_blocked_sql

ROOT = Path(__file__).resolve().parents[1]

TABLES: list[tuple[str, str]] = [
    ("ingest_files", "data_ingest_files.sql"),
    ("prestige_taxonomy", "data_prestige_taxonomy.sql"),
    ("case_segments", "data_case_segments.sql"),
    ("case_attachments", "data_case_attachments.sql"),
    ("sales_cases", "data_sales_cases.sql"),
    ("case_field_provenance", "data_case_field_provenance.sql"),
    ("case_prestige_tags", "data_case_prestige_tags.sql"),
    ("non_standard_sales_cases", "data_non_standard_sales_cases.sql"),
]


def sql_literal(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, bytes):
        return "0x" + val.hex()
    s = str(val)
    return "'" + s.replace("\\", "\\\\").replace("'", "''") + "'"


def file_header(ts: str, baseline: Path) -> str:
    return f"""-- case_archiving 增量 DML | {ts}
-- 基线: {baseline.as_posix()}
""" + AUDIT_SAFE_HEADER


FOOTER = AUDIT_SAFE_FOOTER


def mysql_args() -> list[str]:
    from app.config import settings

    return [
        "mysqldump",
        f"--host={settings.mysql_host}",
        f"--port={settings.mysql_port}",
        f"--user={settings.mysql_user}",
        f"--password={settings.mysql_password}",
    ]


def strip_dump(text: str) -> str:
    skip = ("@saved_cs_client", "@OLD_", "character_set_client = utf8mb4", "/*!50503 SET NAMES", "/*!40103 SET TIME_ZONE")
    out: list[str] = []
    for line in text.splitlines():
        if any(s in line for s in skip):
            continue
        if line.startswith("/*!40") and "SET @" in line:
            continue
        if line.startswith("-- MySQL dump") or line.startswith("-- Host:"):
            continue
        if line.startswith("-- Server version") or line.startswith("-- Dump completed"):
            continue
        if line.startswith("LOCK TABLES") or line.startswith("UNLOCK TABLES"):
            continue
        if "ALTER TABLE" in line and "DISABLE KEYS" in line:
            continue
        if "ALTER TABLE" in line and "ENABLE KEYS" in line:
            continue
        out.append(line)
    return "\n".join(out).strip() + "\n"


def baseline_ids(path: Path) -> set[int]:
    if not path.exists():
        return set()
    return {int(x) for x in re.findall(r"\((\d+),", path.read_text(encoding="utf-8", errors="replace"))}


def table_has_updated_at(db, table: str) -> bool:
    return bool(
        db.execute(
            text(
                """
                SELECT 1 FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA='case_archiving' AND TABLE_NAME=:t AND COLUMN_NAME='updated_at'
                LIMIT 1
                """
            ),
            {"t": table},
        ).first()
    )


def dump_replace(table: str, ids: list[int], tmp: Path) -> str:
    if not ids:
        return ""
    chunks: list[str] = []
    for i in range(0, len(ids), 100):
        part = ids[i : i + 100]
        where = ",".join(str(x) for x in part)
        cmd = mysql_args() + [
            "--no-create-info",
            "--complete-insert",
            "--single-transaction",
            "--set-gtid-purged=OFF",
            "--default-character-set=utf8mb4",
            "--skip-comments",
            f"--result-file={tmp}",
            "--where",
            f"id IN ({where})",
            "case_archiving",
            table,
        ]
        subprocess.run(cmd, check=True)
        body = strip_dump(tmp.read_text(encoding="utf-8")).replace("INSERT INTO", "REPLACE INTO")
        chunks.append(body)
    tmp.unlink(missing_ok=True)
    return "\n".join(chunks)


def dump_attachments_replace(db, ids: list[int]) -> str:
    if not ids:
        return ""
    cols = db.execute(
        text(
            """
            SELECT COLUMN_NAME FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA='case_archiving' AND TABLE_NAME='case_attachments'
              AND COLUMN_NAME <> 'file_data'
            ORDER BY ORDINAL_POSITION
            """
        )
    ).scalars().all()
    col_sql = ", ".join(f"`{c}`" for c in cols)
    id_sql = ",".join(str(i) for i in ids)
    rows = db.execute(
        text(f"SELECT {col_sql} FROM case_attachments WHERE id IN ({id_sql}) ORDER BY id")
    ).mappings().all()
    parts: list[str] = []
    for i in range(0, len(rows), 50):
        chunk = rows[i : i + 50]
        vals = ",\n".join("(" + ",".join(sql_literal(r[c]) for c in cols) + ")" for r in chunk)
        updates = ", ".join(f"`{c}`=VALUES(`{c}`)" for c in cols if c != "id")
        parts.append(
            f"INSERT INTO `case_attachments` ({col_sql}) VALUES\n{vals}\n"
            f"ON DUPLICATE KEY UPDATE {updates};"
        )
    return "\n\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--baseline-dir",
        default=str(ROOT / "sql" / "export" / "case_archiving_dml_2026-06-12"),
        help="全量 DML 导出目录",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="输出目录（默认 baseline-dir/incremental）",
    )
    args = parser.parse_args()

    baseline_dir = Path(args.baseline_dir)
    out_dir = Path(args.out_dir) if args.out_dir else baseline_dir / "incremental"
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db = SessionLocal()
    tmp = out_dir / "_tmp.sql"
    summary: list[str] = [f"增量对比报告 ({ts})", f"基线目录: {baseline_dir}", ""]

    try:
        stats: dict[str, dict] = {}
        for table, fname in TABLES:
            base = baseline_ids(baseline_dir / fname)
            cur = {int(x) for x in db.execute(text(f"SELECT id FROM `{table}`")).scalars().all()}
            added = sorted(cur - base)
            removed = sorted(base - cur)
            common = base & cur
            changed: list[int] = []
            base_path = baseline_dir / fname
            if common and table_has_updated_at(db, table) and base_path.exists():
                mtime = datetime.fromtimestamp(base_path.stat().st_mtime)
                changed = [
                    int(x)
                    for x in db.execute(
                        text(
                            f"SELECT id FROM `{table}` WHERE id IN ({','.join(map(str, sorted(common)))}) AND updated_at > :t"
                        ),
                        {"t": mtime},
                    ).scalars().all()
                ]
            upsert = sorted(set(added) | set(changed))
            stats[table] = {
                "fname": fname,
                "base": len(base),
                "cur": len(cur),
                "added": added,
                "removed": removed,
                "changed": changed,
                "upsert": upsert,
            }
            summary.append(
                f"{table}: 基线{len(base)} 当前{len(cur)} | +{len(added)} -{len(removed)} ~{len(changed)}"
            )

        del_lines = [file_header(ts, baseline_dir), "-- 删除：基线有、当前无\n"]
        any_del = False
        for table, _ in reversed(TABLES):
            removed = stats[table]["removed"]
            if not removed:
                continue
            any_del = True
            del_lines.append(f"\n-- {table}: {len(removed)} rows\n")
            for i in range(0, len(removed), 200):
                chunk = removed[i : i + 200]
                del_lines.append(f"DELETE FROM `{table}` WHERE `id` IN ({','.join(map(str, chunk))});")
        del_path = out_dir / "00_delete_removed.sql"
        del_path.write_text("".join(del_lines) + FOOTER + "\n" if any_del else "-- 无删除\n", encoding="utf-8")

        idx = 1
        all_upsert = [file_header(ts, baseline_dir), "-- UPSERT 新增+更新\n"]
        updated_case_ids = stats["sales_cases"]["upsert"]

        for table, _ in TABLES:
            upsert = stats[table]["upsert"]
            extra_body = ""

            if table == "case_field_provenance" and updated_case_ids:
                id_sql = ",".join(map(str, updated_case_ids))
                cur_prov = [
                    int(x)
                    for x in db.execute(
                        text(f"SELECT id FROM case_field_provenance WHERE sales_case_id IN ({id_sql})")
                    ).scalars().all()
                ]
                upsert = sorted(set(upsert) | set(cur_prov))
                extra_body = (
                    f"-- 联动 sales_cases 更新: 先删 {len(updated_case_ids)} 个案例的旧 provenance\n"
                    f"DELETE FROM `case_field_provenance` WHERE `sales_case_id` IN ({id_sql});\n\n"
                )
            elif table == "case_prestige_tags" and updated_case_ids:
                id_sql = ",".join(map(str, updated_case_ids))
                cur_tags = [
                    int(x)
                    for x in db.execute(
                        text(f"SELECT id FROM case_prestige_tags WHERE sales_case_id IN ({id_sql})")
                    ).scalars().all()
                ]
                upsert = sorted(set(upsert) | set(cur_tags))
                extra_body = (
                    f"-- 联动 sales_cases 更新: 先删相关 prestige_tags\n"
                    f"DELETE FROM `case_prestige_tags` WHERE `sales_case_id` IN ({id_sql});\n\n"
                )

            if not upsert and not extra_body:
                continue
            if table == "case_attachments":
                body = dump_attachments_replace(db, upsert) if upsert else ""
            elif upsert:
                body = dump_replace(table, upsert, tmp)
            else:
                body = ""
            note = (
                f"-- {table}: 新增 {len(stats[table]['added'])}, "
                f"更新 {len(stats[table]['changed'])}, 共 UPSERT {len(upsert)}\n"
            )
            out = out_dir / f"{idx:02d}_upsert_{table}.sql"
            out.write_text(file_header(ts, baseline_dir) + note + extra_body + body + FOOTER, encoding="utf-8")
            kb = out.stat().st_size / 1024
            summary.append(f"  生成 {out.name} ({kb:.1f} KB)")
            all_upsert.append(note + extra_body + body)
            idx += 1

        (out_dir / "99_upsert_all.sql").write_text("".join(all_upsert) + FOOTER, encoding="utf-8")
        (out_dir / "README_delta.txt").write_text(
            "\n".join(summary) + "\n\n顺序: 00_delete_removed.sql -> 01.. upsert\n",
            encoding="utf-8",
        )
        print("\n".join(summary))
        print(f"\noutput: {out_dir}")
    finally:
        db.close()
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
