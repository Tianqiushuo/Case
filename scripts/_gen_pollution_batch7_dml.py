# -*- coding: utf-8 -*-
"""批次7 服务器同步 DML。"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from scripts.sql_esc import esc  # noqa: E402

PATCH = ROOT / "sql" / "export" / "patches"
TS = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
CASE_KEYS = (
    "上海:039",
    "上海:080",
    "上海:027",
    "东北:022",
    "总部:005",
    "云南:014",
    "福建:060",
    "贵州:057",
    "重庆:003",
    "云南:007",
    "云南:004",
)
FIELDS = ("project_scene", "requirements", "solution", "pain_points", "customer_name")


def main() -> None:
    PATCH.mkdir(parents=True, exist_ok=True)
    lite = [f"-- pollution_batch7 | {TS}", "USE `case_archiving`;", ""]
    full = [f"-- pollution_batch7 FULL | {TS}", "USE `case_archiving`;", ""]
    with SessionLocal() as db:
        for ck in CASE_KEYS:
            row = db.scalar(select(SalesCase).where(SalesCase.case_key == ck))
            if not row:
                print("WARN missing", ck)
                continue
            raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
            for f in FIELDS:
                if hasattr(row, f):
                    raw[f] = getattr(row, f, None)
            raw.setdefault("field_provenance", {})
            for f in FIELDS:
                if hasattr(row, f):
                    raw["field_provenance"][f] = {"source": "fix:spot_check_pollution_batch7", "at": TS}
            lite += [
                f"-- {ck} {row.customer_name}",
                "UPDATE `sales_cases` SET",
                *[f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS if hasattr(row, f)],
                f"  `updated_at` = '{TS}'",
                f"WHERE `case_key` = '{ck}';",
                "",
            ]
            set_lines = [f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS if hasattr(row, f)]
            set_lines.append(f"  `raw_json` = {esc(json.dumps(raw, ensure_ascii=False))},")
            set_lines.append(f"  `updated_at` = '{TS}'")
            full += [f"-- {ck} {row.customer_name}", "UPDATE `sales_cases` SET", *set_lines, f"WHERE `case_key` = '{ck}';", ""]
    (PATCH / "manual_sync_spot_check_pollution_batch7_lite.sql").write_text("\n".join(lite), encoding="utf-8")
    (PATCH / "manual_sync_spot_check_pollution_batch7_full.sql").write_text("\n".join(full), encoding="utf-8")
    print(f"DML written for {len(CASE_KEYS)} cases")


if __name__ == "__main__":
    main()
