"""生成 Navicat 可执行的 DDL + DML 部署脚本。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sql" / "export" / "navicat_deploy"

TABLES = [
    "ingest_files",
    "prestige_taxonomy",
    "case_segments",
    "case_attachments",
    "sales_cases",
    "case_field_provenance",
    "case_prestige_tags",
    "non_standard_sales_cases",
]

DML_DIR = OUT / "dml"

TABLE_DML = [
    ("01_ingest_files.sql", "ingest_files", None),
    ("02_prestige_taxonomy.sql", "prestige_taxonomy", None),
    ("03_case_segments.sql", "case_segments", None),
    ("04_case_attachments.sql", "case_attachments", ["file_data"]),
    ("05_sales_cases.sql", "sales_cases", None),
    ("06_case_field_provenance.sql", "case_field_provenance", None),
    ("07_case_prestige_tags.sql", "case_prestige_tags", None),
    ("08_non_standard_sales_cases.sql", "non_standard_sales_cases", None),
]

DDL_HEADER = """-- ============================================================
-- case_archiving Navicat 部署脚本 (1/2) DDL
-- 说明：DROP 后重建全部表（存在则覆盖）
-- 用法：Navicat 连接服务器 -> 查询 -> 打开/粘贴 -> 运行
-- ============================================================

CREATE DATABASE IF NOT EXISTS `case_archiving`
  DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `case_archiving`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
SET UNIQUE_CHECKS = 0;
SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';

"""

DDL_FOOTER = """
SET FOREIGN_KEY_CHECKS = 1;
SET UNIQUE_CHECKS = 1;

-- DDL 完成。请继续执行 02_dml.sql
"""

DML_TABLE_HEADER = """-- {filename}
-- 请先执行 01_ddl.sql，按序号依次运行 dml/ 下各文件

USE `case_archiving`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
SET UNIQUE_CHECKS = 0;
SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';

"""

DML_TABLE_FOOTER = """
SET FOREIGN_KEY_CHECKS = 1;
SET UNIQUE_CHECKS = 1;
"""

README = """# case_archiving Navicat 部署 SQL

## 文件

| 文件 | 说明 |
|------|------|
| `01_ddl.sql` | 建库 + DROP TABLE + CREATE TABLE（覆盖已有表结构） |
| `dml/01_*.sql` … `dml/08_*.sql` | **按表拆分**的全量 DML（Navicat 逐文件执行） |
| `02_dml.sql` | 合并版全量 DML（约 19MB，过大时可不用） |
| `02_incremental_ddl.sql` | 增量 DDL（不删表） |
| `03_incremental_case_attachments_oss.sql` | 总部区 OSS 路径增量 UPDATE |

## Navicat 操作步骤

1. 通过堡垒机 SSH 隧道连接 MySQL
2. **先运行** `01_ddl.sql`
3. **按序号运行** `dml/` 目录下 01 → 08 共 8 个文件
4. 验证：

```sql
SELECT 'ingest_files' t, COUNT(*) c FROM ingest_files
UNION ALL SELECT 'sales_cases', COUNT(*) FROM sales_cases
UNION ALL SELECT 'case_attachments', COUNT(*) FROM case_attachments;
```

## 注意

- `04_case_attachments.sql` 不含 `file_data`，PDF 通过 `oss_path` 从 OSS 读取
- 服务器需能访问 OSS（itminio.atrust.sangfor.com）
"""


def _mysql_args() -> list[str]:
    from app.config import settings

    return [
        "mysqldump",
        f"--host={settings.mysql_host}",
        f"--port={settings.mysql_port}",
        f"--user={settings.mysql_user}",
        f"--password={settings.mysql_password}",
    ]


def strip_mysqldump_preamble(text: str) -> str:
    """Remove mysqldump session boilerplate that breaks Navicat (unset @OLD_* vars)."""
    skip_substrings = (
        "@saved_cs_client",
        "@OLD_TIME_ZONE",
        "@OLD_SQL_MODE",
        "@OLD_FOREIGN_KEY_CHECKS",
        "@OLD_UNIQUE_CHECKS",
        "@OLD_CHARACTER_SET_CLIENT",
        "@OLD_CHARACTER_SET_RESULTS",
        "@OLD_COLLATION_CONNECTION",
        "@OLD_SQL_NOTES",
    )
    lines: list[str] = []
    for line in text.splitlines():
        if any(s in line for s in skip_substrings):
            continue
        if line.startswith("/*!40") and "SET @" in line:
            continue
        if "character_set_client = utf8mb4" in line:
            continue
        if line.startswith("/*!50503 SET NAMES utf8mb4"):
            continue
        if line.startswith("/*!40103 SET TIME_ZONE"):
            continue
        if line.startswith("-- MySQL dump") or line.startswith("-- Host:"):
            continue
        if line.startswith("-- Server version") or line.startswith("-- Dump completed"):
            continue
        if line.startswith("-- Dumping data"):
            continue
        if line.strip() == "" and not lines:
            continue
        lines.append(line)
    return "\n".join(lines).strip() + "\n"


def build_ddl() -> None:
    out = OUT / "01_ddl.sql"
    tmp = OUT / "_ddl_body.sql"
    OUT.mkdir(parents=True, exist_ok=True)

    cmd = _mysql_args() + [
        "--add-drop-table",
        "--no-data",
        "--single-transaction",
        "--set-gtid-purged=OFF",
        "--default-character-set=utf8mb4",
        "--skip-comments",
        f"--result-file={tmp}",
        "case_archiving",
        *TABLES,
    ]
    subprocess.run(cmd, check=True)

    body = strip_mysqldump_preamble(tmp.read_text(encoding="utf-8"))
    tmp.unlink()
    out.write_text(DDL_HEADER + body + DDL_FOOTER, encoding="utf-8")
    print(f"written {out} ({out.stat().st_size / 1024:.1f} KB)")


def dump_table_data(table: str, ignore_columns: list[str] | None, tmp: Path) -> None:
    cmd = _mysql_args() + [
        "--no-create-info",
        "--complete-insert",
        "--single-transaction",
        "--set-gtid-purged=OFF",
        "--default-character-set=utf8mb4",
        "--skip-comments",
    ]
    if ignore_columns:
        for col in ignore_columns:
            cmd.append(f"--ignore-column={col}")
    cmd.extend([f"--result-file={tmp}", "case_archiving", table])
    subprocess.run(cmd, check=True)


def _sql_literal(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, bytes):
        return "0x" + val.hex()
    s = str(val)
    return "'" + s.replace("\\", "\\\\").replace("'", "''") + "'"


def dump_attachments_metadata(tmp: Path) -> None:
    """case_attachments 不含 file_data（mysqldump 无 ignore-columns 时用 Python 导出）。"""
    from sqlalchemy import text

    from app.config import settings
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        cols = db.execute(
            text(
                """
                SELECT COLUMN_NAME FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = :db AND TABLE_NAME = 'case_attachments'
                  AND COLUMN_NAME <> 'file_data'
                ORDER BY ORDINAL_POSITION
                """
            ),
            {"db": settings.mysql_database or "case_archiving"},
        ).scalars().all()
        col_sql = ", ".join(f"`{c}`" for c in cols)
        rows = db.execute(
            text(f"SELECT {col_sql} FROM case_attachments ORDER BY id")
        ).mappings().all()
    finally:
        db.close()

    if not rows:
        tmp.write_text("-- empty case_attachments\n", encoding="utf-8")
        return

    batch = 100
    parts: list[str] = []
    for i in range(0, len(rows), batch):
        chunk = rows[i : i + batch]
        vals = ",\n".join(
            "(" + ",".join(_sql_literal(r[c]) for c in cols) + ")" for r in chunk
        )
        parts.append(f"INSERT INTO `case_attachments` ({col_sql}) VALUES\n{vals};")
    tmp.write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def build_dml_by_table() -> None:
    DML_DIR.mkdir(parents=True, exist_ok=True)
    for filename, table, ignore_cols in TABLE_DML:
        tmp = DML_DIR / f"_tmp_{table}.sql"
        if table == "case_attachments" and ignore_cols:
            dump_attachments_metadata(tmp)
        else:
            dump_table_data(table, ignore_cols, tmp)
        body = strip_mysqldump_preamble(tmp.read_text(encoding="utf-8"))
        tmp.unlink()
        header = DML_TABLE_HEADER.format(filename=filename)
        out = DML_DIR / filename
        out.write_text(header + body + DML_TABLE_FOOTER + "\n", encoding="utf-8")
        kb = out.stat().st_size / 1024
        print(f"written {out} ({kb:.1f} KB)")


def build_dml_combined() -> None:
    out = OUT / "02_dml.sql"
    parts = [
        "-- 合并版全量 DML。建议改用 dml/ 下分表文件。\n\n",
        "USE `case_archiving`;\nSET NAMES utf8mb4;\n",
        "SET FOREIGN_KEY_CHECKS = 0;\nSET UNIQUE_CHECKS = 0;\n",
        "SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';\n\n",
    ]
    for filename, _, _ in TABLE_DML:
        path = DML_DIR / filename
        text = path.read_text(encoding="utf-8")
        # strip per-file USE/SET header, keep INSERT body only
        body = strip_mysqldump_preamble(text.split("SET SQL_MODE", 1)[-1].split("SET FOREIGN_KEY_CHECKS = 1")[0])
        parts.append(f"-- ========== {filename} ==========\n\n")
        parts.append(body)
    parts.append("\nSET FOREIGN_KEY_CHECKS = 1;\nSET UNIQUE_CHECKS = 1;\n")
    out.write_text("".join(parts), encoding="utf-8")
    print(f"written {out} ({out.stat().st_size / 1024 / 1024:.2f} MB)")


def build_dml() -> None:
    build_dml_by_table()
    build_dml_combined()


def main() -> None:
    sys.path.insert(0, str(ROOT))
    OUT.mkdir(parents=True, exist_ok=True)
    build_ddl()
    build_dml()
    (OUT / "README.md").write_text(README, encoding="utf-8")
    print(f"done -> {OUT}")


if __name__ == "__main__":
    main()
