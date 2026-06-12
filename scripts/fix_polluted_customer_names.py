"""修复拓扑标签污染、仅公司后缀等错误客户名，回写 sales_cases。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from sales_case_pipeline.customer_name_policy import (  # noqa: E402
    _looks_like_company,
    canonical_customer_name,
    extract_customer_name_from_case,
    is_invalid_fragment_name,
    is_polluted_customer_name,
    reconcile_customer_name,
)


def parse_raw_json(raw) -> dict:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def row_to_case(row: SalesCase) -> dict:
    raw = parse_raw_json(row.raw_json)
    return {
        **raw,
        "customer_name": row.customer_name,
        "requirements": row.requirements or "",
        "solution": row.solution or "",
        "pain_points": row.pain_points or "",
        "project_scene": row.project_scene or "",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    now = datetime.now().isoformat(timespec="seconds")
    updates: list[dict] = []

    with SessionLocal() as db:
        for row in db.scalars(select(SalesCase).order_by(SalesCase.id)).all():
            old = (row.customer_name or "").strip()
            if not old:
                continue
            if not is_polluted_customer_name(old):
                continue

            case = row_to_case(row)
            reconcile_customer_name(case)
            reg = (case.get("registered_company_name") or "").strip()
            new = ""
            if reg and _looks_like_company(reg):
                new = reg
            if not new:
                new = (canonical_customer_name(case) or "").strip()
            if not new:
                extracted = extract_customer_name_from_case(case)
                if extracted:
                    new = extracted.strip()
            if not new or new == old:
                continue

            updates.append({"id": int(row.id), "before": old, "after": new})
            if args.dry_run:
                continue

            row.customer_name = new
            raw = parse_raw_json(row.raw_json)
            raw["customer_name"] = new
            raw["customer_name_legacy"] = old
            prov = raw.setdefault("field_provenance", {})
            prov["customer_name_pollution_fix"] = {
                "source": "fix_polluted_customer_names",
                "from": old,
                "value": new,
                "at": now,
            }
            row.raw_json = raw

        if not args.dry_run and updates:
            db.commit()

    out = ROOT / "output" / "polluted_name_fix"
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = {"dry_run": args.dry_run, "updated": len(updates), "rows": updates}
    (out / f"report_{stamp}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
