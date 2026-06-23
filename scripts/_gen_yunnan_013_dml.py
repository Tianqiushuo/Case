# -*- coding: utf-8 -*-
"""云南:013 贵金属检测 服务器同步 DML。"""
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
CASE_KEY = "云南:013"
FIELDS = ("project_scene", "requirements", "solution", "pain_points")


def main() -> None:
    PATCH.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        row = db.scalar(select(SalesCase).where(SalesCase.case_key == CASE_KEY))
        if not row:
            raise SystemExit(f"{CASE_KEY} not found")
        raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
        for f in FIELDS:
            if hasattr(row, f):
                raw[f] = getattr(row, f, None)
        raw["page_range"] = [58, 60]
        raw.setdefault("field_provenance", {})
        for f in (*FIELDS, "page_range"):
            raw["field_provenance"][f] = {"source": "fix:yunnan_013_gold_detection_manual", "at": TS}
        lines = [
            f"-- {CASE_KEY} 云南黄金矿业集团贵金属检测有限公司 | {TS}",
            "USE `case_archiving`;",
            "",
            f"-- {CASE_KEY} {row.customer_name}",
            "UPDATE `sales_cases` SET",
            *[f"  `{f}` = {esc(getattr(row, f, None) or '')}," for f in FIELDS],
            f"  `raw_json` = {esc(json.dumps(raw, ensure_ascii=False))},",
            f"  `updated_at` = '{TS}'",
            f"WHERE `case_key` = '{CASE_KEY}';",
            "",
            "-- 附件页码需另行执行 reslice；或运行 fix_attachment_reslice_pages.py --case-key 云南:013",
            "SELECT attachment_key, page_start, page_end, file_size FROM case_attachments WHERE attachment_key = 'att:云南:013';",
        ]
        out = PATCH / "manual_sync_yunnan_013_gold_detection_full.sql"
        out.write_text("\n".join(lines), encoding="utf-8")
        print(f"DML written -> {out}")


if __name__ == "__main__":
    main()
