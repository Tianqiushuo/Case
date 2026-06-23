#!/usr/bin/env python3
"""将 case_attachments 的 REPLACE INTO 转为 FK 安全的 INSERT ... ON DUPLICATE KEY UPDATE。"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

COLS = (
    "`id`, `attachment_key`, `mime_type`, `file_size`, `sha256`, "
    "`oss_path`, `storage_path`, `source_type`, `page_start`, `page_end`, "
    "`created_at`, `updated_at`"
)
UPDATE_CLAUSE = (
    "`attachment_key`=VALUES(`attachment_key`), "
    "`mime_type`=VALUES(`mime_type`), "
    "`file_size`=VALUES(`file_size`), "
    "`sha256`=VALUES(`sha256`), "
    "`oss_path`=VALUES(`oss_path`), "
    "`storage_path`=VALUES(`storage_path`), "
    "`source_type`=VALUES(`source_type`), "
    "`page_start`=VALUES(`page_start`), "
    "`page_end`=VALUES(`page_end`), "
    "`created_at`=VALUES(`created_at`), "
    "`updated_at`=VALUES(`updated_at`)"
)


def convert(text: str) -> str:
    pattern = re.compile(
        r"REPLACE INTO `case_attachments` \([^)]+\) VALUES\s*(.*?);",
        re.S,
    )
    batches = pattern.findall(text)
    if not batches:
        raise SystemExit("未找到 REPLACE INTO case_attachments 语句")

    lines = [
        "-- case_attachments UPSERT | FK-safe",
        "-- sales_cases.attachment_key 引用 case_attachments，REPLACE 会先 DELETE 触发 1451",
        "USE `case_archiving`;",
        "SET NAMES utf8mb4;",
        "SET FOREIGN_KEY_CHECKS=0;",
        "",
    ]
    for vals in batches:
        lines.append(f"INSERT INTO `case_attachments` ({COLS}) VALUES\n{vals.strip()}")
        lines.append(f"ON DUPLICATE KEY UPDATE {UPDATE_CLAUSE};")
        lines.append("")

    lines.append("SET FOREIGN_KEY_CHECKS=1;")
    lines.append(f"-- batches: {len(batches)}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--src",
        default=r"C:\Users\User\Desktop\case_archiving_incremental_dml\01_case_attachments.sql",
    )
    parser.add_argument(
        "--dst",
        default=r"C:\Users\User\Desktop\case_archiving_incremental_dml\01_case_attachments_fk_safe.sql",
    )
    args = parser.parse_args()
    src = Path(args.src)
    dst = Path(args.dst)
    out = convert(src.read_text(encoding="utf-8"))
    dst.write_text(out, encoding="utf-8")
    print(f"Wrote {dst} ({len(out)//1024} KB, batches={out.count('ON DUPLICATE KEY UPDATE')})")


if __name__ == "__main__":
    main()
