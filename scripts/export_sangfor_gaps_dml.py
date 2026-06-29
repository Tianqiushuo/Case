#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出 Sangfor 补全后的 sales_cases DML（销量/产品/销售负责人相关列）。"""
from __future__ import annotations

import argparse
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
from app.services.sql_deploy_snippet import AUDIT_SAFE_FOOTER, AUDIT_SAFE_HEADER  # noqa: E402
from backfill_sangfor_from_probe import parse_raw_json  # noqa: E402
from sql_esc import esc  # noqa: E402

SOURCE = "export:sangfor_gaps_backfill"


def _touched_by_sangfor(raw: dict, since: str | None) -> bool:
    prov = raw.get("field_provenance") or {}
    enriched = raw.get("enriched_at") or ""
    if since and enriched and enriched < since:
        return False
    sangfor_keys = ("device_count", "total_amount", "products", "sales_owner", "sangfor_backfill")
    for key in sangfor_keys:
        entry = prov.get(key) or {}
        src = entry.get("source") or ""
        at = entry.get("at") or enriched
        if since and at and at < since:
            continue
        if src in ("api:sangfor_customer", "backfill_sangfor_from_probe", "backfill_sales_owner_gaps"):
            return True
    return False


def update_stmt(row: SalesCase) -> str:
    raw = parse_raw_json(row.raw_json)
    return (
        "UPDATE `sales_cases` SET\n"
        f"  `sales_owner` = {esc(row.sales_owner)},\n"
        f"  `device_count` = {row.device_count if row.device_count is not None else 'NULL'},\n"
        f"  `total_amount` = {row.total_amount if row.total_amount is not None else 'NULL'},\n"
        f"  `product_affiliation` = {esc(json.dumps(row.product_affiliation, ensure_ascii=False)) if row.product_affiliation else 'NULL'},\n"
        f"  `industry_major` = {esc(row.industry_major)},\n"
        f"  `industry_minor` = {esc(row.industry_minor)},\n"
        f"  `industry_detail` = {esc(row.industry_detail)},\n"
        f"  `raw_json` = {esc(json.dumps(raw, ensure_ascii=False))}\n"
        f"WHERE `case_key` = {esc(row.case_key)};"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--since",
        default="2026-06-26T13:20:00",
        help="仅导出 field_provenance 在该时间之后由 Sangfor 补全的案例",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "sql" / "export" / "patches" / "sync_sangfor_gaps_backfill_20260626.sql",
    )
    parser.add_argument("--min-id", type=int, default=0)
    args = parser.parse_args()

    statements: list[str] = []
    with SessionLocal() as db:
        for row in db.scalars(select(SalesCase).order_by(SalesCase.id)):
            if args.min_id and row.id < args.min_id:
                continue
            raw = parse_raw_json(row.raw_json)
            if not _touched_by_sangfor(raw, args.since):
                continue
            statements.append(update_stmt(row))

    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    header = (
        f"-- case_archiving 补丁 | Sangfor 销量/产品/销售负责人补全\n"
        f"-- source: {SOURCE}\n"
        f"-- generated: {ts}\n"
        f"-- since: {args.since}\n"
        + AUDIT_SAFE_HEADER
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(header + "\n\n".join(statements) + AUDIT_SAFE_FOOTER, encoding="utf-8")
    print(json.dumps({"updates": len(statements), "out": str(args.out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
