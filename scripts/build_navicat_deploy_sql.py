"""生成 Navicat 可执行的 DDL + DML 部署脚本。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sql" / "export" / "navicat_deploy"
SRC = ROOT / "sql" / "export" / "case_archiving_dml_2026-06-12"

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

DML_FILES = [
    "data_ingest_files.sql",
    "data_prestige_taxonomy.sql",
    "data_case_segments.sql",
    "data_case_attachments.sql",
    "data_sales_cases.sql",
    "data_case_field_provenance.sql",
    "data_case_prestige_tags.sql",
    "data_non_standard_sales_cases.sql",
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

DML_HEADER = """-- ============================================================
-- case_archiving Navicat 部署脚本 (2/2) DML 全量数据
-- 说明：请先执行 01_ddl.sql
-- case_attachments 仅含 oss_path 元数据，PDF 在 OSS
-- ============================================================

USE `case_archiving`;

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
SET UNIQUE_CHECKS = 0;
SET SQL_MODE = 'NO_AUTO_VALUE_ON_ZERO';

"""

DML_FOOTER = """
SET FOREIGN_KEY_CHECKS = 1;
SET UNIQUE_CHECKS = 1;

-- DML 完成
"""

README = """# case_archiving Navicat 部署 SQL

## 文件

| 文件 | 说明 |
|------|------|
| `01_ddl.sql` | 建库 + DROP TABLE + CREATE TABLE（覆盖已有表结构） |
| `02_dml.sql` | 全量 INSERT 数据（约 19MB） |

## Navicat 操作步骤

1. 通过堡垒机 SSH 隧道连接 MySQL（10.6.100.31:3306）
2. **先运行** `01_ddl.sql`（会删除并重建所有表，数据清空）
3. **再运行** `02_dml.sql`（导入全量数据）
4. 验证：

```sql
SELECT 'ingest_files' t, COUNT(*) c FROM ingest_files
UNION ALL SELECT 'sales_cases', COUNT(*) FROM sales_cases
UNION ALL SELECT 'case_attachments', COUNT(*) FROM case_attachments;
```

## 注意

- `case_attachments.file_data` 为空，附件 PDF 通过 `oss_path` 从 OSS 读取
- 服务器需能访问 OSS（itminio.atrust.sangfor.com）
- 若 `02_dml.sql` 过大，可在 Navicat 中调高 max_allowed_packet 或分批执行 `case_archiving_dml_2026-06-12/` 下各 `data_*.sql`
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


def build_dml() -> None:
    out = OUT / "02_dml.sql"
    parts = [DML_HEADER]
    for name in DML_FILES:
        path = SRC / name
        if not path.exists():
            raise FileNotFoundError(path)
        body = strip_mysqldump_preamble(path.read_text(encoding="utf-8"))
        parts.append(f"\n-- ========== {name} ==========\n\n")
        parts.append(body)
    parts.append(DML_FOOTER)
    out.write_text("".join(parts), encoding="utf-8")
    print(f"written {out} ({out.stat().st_size / 1024 / 1024:.2f} MB)")


def main() -> None:
    sys.path.insert(0, str(ROOT))
    OUT.mkdir(parents=True, exist_ok=True)
    build_ddl()
    build_dml()
    (OUT / "README.md").write_text(README, encoding="utf-8")
    print(f"done -> {OUT}")


if __name__ == "__main__":
    main()
