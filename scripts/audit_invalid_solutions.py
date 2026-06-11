"""全量扫描无效方案介绍字段。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db.session import SessionLocal
from app.db.models import SalesCase
from app.services.case_content import is_invalid_solution, clean_solution_text
from app.services.case_mapper import map_sales_case


def main() -> None:
    db = SessionLocal()
    rows = db.scalars(select(SalesCase)).all()
    invalid = []
    for row in rows:
        mapped = map_sales_case(row)
        sol = mapped.solution or ""
        if not sol or is_invalid_solution(sol):
            invalid.append((row.id, row.customer_name[:30], repr((row.solution or "")[:40]), repr(sol[:40])))

    print(f"总案例 {len(rows)}，无效方案介绍 {len(invalid)}")
    for item in invalid[:50]:
        print(item)
    if len(invalid) > 50:
        print(f"... 另有 {len(invalid) - 50} 条")
    db.close()


if __name__ == "__main__":
    main()
