# -*- coding: utf-8 -*-
"""总部能源编号前缀污染 服务器同步 DML。"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from sql_esc import esc  # noqa: E402

PATCH = ROOT / "sql" / "export" / "patches"
TS = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
FIELDS = ("project_scene", "requirements", "solution", "pain_points")
CASE_KEYS = (
    "总部:001",
    "总部:003",
    "总部:006",
    "总部:010",
    "总部:013",
    "总部:014",
    "总部:015",
    "总部:016",
    "总部:052",
)


def main() -> None:
    PATCH.mkdir(parents=True, exist_ok=True)
    lite = [f"-- 总部能源案例 1.XX 编号前缀污染 | {TS}", "USE `case_archiving`;", ""]
    full = [f"-- 总部能源案例 1.XX 编号前缀污染 FULL | {TS}", "USE `case_archiving`;", ""]
    keys: list[str] = []
    with SessionLocal() as db:
        for case_key in CASE_KEYS:
            row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
            if not row:
                print("WARN missing", case_key)
                continue
            keys.append(case_key)
            raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
            for f in FIELDS:
                raw[f] = getattr(row, f, None)
            raw.setdefault("field_provenance", {})
            for f in FIELDS:
                raw["field_provenance"][f] = {"source": "fix:zongbu_energy_index_prefix", "at": TS}
            lite += [
                f"-- {row.case_key} {row.customer_name}",
                "UPDATE `sales_cases` SET",
                *[f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS],
                f"  `updated_at` = '{TS}'",
                f"WHERE `case_key` = '{row.case_key}';",
                "",
            ]
            full += [
                f"-- {row.case_key} {row.customer_name}",
                "UPDATE `sales_cases` SET",
                *[f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS[:-1]],
                f"  `{FIELDS[-1]}` = {esc(getattr(row, FIELDS[-1], None) or '')},",
                f"  `raw_json` = {esc(json.dumps(raw, ensure_ascii=False))},",
                f"  `updated_at` = '{TS}'",
                f"WHERE `case_key` = '{row.case_key}';",
                "",
            ]
    (PATCH / "manual_sync_zongbu_energy_index_prefix_lite.sql").write_text("\n".join(lite), encoding="utf-8")
    (PATCH / "manual_sync_zongbu_energy_index_prefix_full.sql").write_text("\n".join(full), encoding="utf-8")
    print(f"DML written for {len(keys)} cases")


if __name__ == "__main__":
    main()
