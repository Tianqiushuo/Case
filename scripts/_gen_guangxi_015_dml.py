# -*- coding: utf-8 -*-
"""广西:015 桂林银行 服务器同步 DML。"""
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
CASE_KEY = "广西:015"
FIELDS = ("project_scene", "requirements", "solution", "pain_points")


def main() -> None:
    PATCH.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        row = db.scalar(select(SalesCase).where(SalesCase.case_key == CASE_KEY))
        if not row:
            raise SystemExit(f"{CASE_KEY} not found")
        raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
        for f in FIELDS:
            raw[f] = getattr(row, f, None)
        raw.setdefault("field_provenance", {})
        for f in FIELDS:
            raw["field_provenance"][f] = {"source": "fix:guangxi_015_guilin_bank", "at": TS}
        lite = [
            f"-- {CASE_KEY} 桂林银行 | 金融案例合集错挂 | {TS}",
            "USE `case_archiving`;",
            "UPDATE `sales_cases` SET",
            *[f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS],
            f"  `updated_at` = '{TS}'",
            f"WHERE `case_key` = '{CASE_KEY}';",
        ]
        full = lite[:-2] + [f"  `raw_json` = {esc(json.dumps(raw, ensure_ascii=False))},", f"  `updated_at` = '{TS}'", f"WHERE `case_key` = '{CASE_KEY}';"]
    (PATCH / "manual_sync_guangxi_015_lite.sql").write_text("\n".join(lite), encoding="utf-8")
    (PATCH / "manual_sync_guangxi_015_full.sql").write_text("\n".join(full), encoding="utf-8")
    print("DML written")


if __name__ == "__main__":
    main()
