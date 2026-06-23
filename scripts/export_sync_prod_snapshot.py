# -*- coding: utf-8 -*-
"""导出本次修复案例的完整 DB 快照，供线上手动同步。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text
from app.db.session import SessionLocal

CASES = ["总部:089", "新疆:019", "新疆:001"]
db = SessionLocal()
out = []
for ck in CASES:
    row = db.execute(
        text(
            """
            SELECT sc.id, sc.case_key, sc.customer_name, sc.project_scene, sc.requirements,
                   sc.solution, sc.pain_points, sc.industry_major, sc.industry_minor,
                   sc.attachment_key, sc.raw_json, sc.updated_at,
                   ca.oss_path, ca.storage_path, ca.file_size, ca.sha256,
                   ca.page_start, ca.page_end,
                   sc.segment_id
            FROM sales_cases sc
            LEFT JOIN case_attachments ca ON ca.attachment_key = sc.attachment_key
            WHERE sc.case_key = :ck
            """
        ),
        {"ck": ck},
    ).mappings().fetchone()
    item = dict(row)
    raw = item.pop("raw_json")
    if isinstance(raw, str):
        raw = json.loads(raw)
    item["raw_json_parsed"] = raw
    out.append(item)
db.close()

Path(__file__).with_name("sync_prod_snapshot.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
)
print("written", len(out), "cases")
