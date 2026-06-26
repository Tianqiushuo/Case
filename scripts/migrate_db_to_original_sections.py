#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将案例正文从四段分拣结构迁移为 MinerU 原始分段结构。

- raw_json.detail_sections 为正文主结构
- 原 project_scene/requirements/solution/pain_points 备份到 legacy_sorted_fields
- 有 MinerU full.md 时优先从原文切块解析；否则从 legacy 字段按原始标题切分
- DB 四列：project_scene=摘要，requirements=全文检索 blob，solution/pain_points 清空

用法:
  python scripts/migrate_db_to_original_sections.py --dry-run
  python scripts/migrate_db_to_original_sections.py --apply
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_detail_sections import (  # noqa: E402
    apply_original_sections_storage,
    build_detail_sections_from_case_data,
    sync_row_columns_from_original_sections,
)
from app.services.case_mapper import parse_raw_json  # noqa: E402


def migrate_row(row: SalesCase, *, apply: bool) -> dict:
    raw = parse_raw_json(row.raw_json) or {}
    if raw.get("content_format") == "original_sections" and raw.get("detail_sections"):
        return {"case_key": row.case_key, "skipped": True, "sections": len(raw["detail_sections"])}

    sections = build_detail_sections_from_case_data(raw, row, force_rebuild=True)
    if not sections:
        return {"case_key": row.case_key, "skipped": True, "sections": 0, "reason": "no_sections"}

    case = dict(raw)
    apply_original_sections_storage(case, sections)

    preview = {
        "case_key": row.case_key,
        "skipped": False,
        "sections": len(sections),
        "titles": [s["title"] or "(无标题)" for s in sections[:8]],
        "content_format": case.get("content_format"),
    }

    if apply:
        row.raw_json = json.dumps(case, ensure_ascii=False)
        sync_row_columns_from_original_sections(row, case)

    return preview


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate case content to original_sections storage")
    parser.add_argument("--dry-run", action="store_true", help="只统计，不写库")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    parser.add_argument("--limit", type=int, default=0, help="仅处理前 N 条（调试用）")
    args = parser.parse_args()

    if not args.apply and not args.dry_run:
        args.dry_run = True

    updated = 0
    skipped = 0
    samples: list[dict] = []

    with SessionLocal() as db:
        rows = db.scalars(select(SalesCase).order_by(SalesCase.id)).all()
        if args.limit:
            rows = rows[: args.limit]

        for row in rows:
            result = migrate_row(row, apply=args.apply)
            if result.get("skipped"):
                skipped += 1
            else:
                updated += 1
                if len(samples) < 5:
                    samples.append(result)

        if args.apply:
            db.commit()

    mode = "APPLY" if args.apply else "DRY-RUN"
    print(f"[{mode}] total={len(rows)} updated={updated} skipped={skipped}")
    for sample in samples:
        print(
            f"  {sample['case_key']}: {sample['sections']} sections, "
            f"titles={sample.get('titles')}"
        )


if __name__ == "__main__":
    main()
