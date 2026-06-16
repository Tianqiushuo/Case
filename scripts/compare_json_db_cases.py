"""对比 plan JSON 与 MySQL sales_cases，输出漂移报告并可同步落库。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
PLAN_CASES = Path(__file__).resolve().parents[3] / "dw_plan" / "source" / "output" / "cases"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import align_plan_json_from_db, diff_json_db, persist_plan_to_db  # noqa: E402
from sales_case_pipeline.case_dedup import make_case_key, normalize_region  # noqa: E402

PLAN_ROOT = Path(__file__).resolve().parents[3] / "dw_plan"
PLAN_CASES_ROOT = PLAN_ROOT / "source" / "output" / "cases"


def region_folder(region: str) -> str | None:
    norm = normalize_region(region)
    for name in (norm, norm.lower()):
        if (PLAN_CASES_ROOT / name / "json").is_dir():
            return name
    return None


def load_region_case_keys(regions: list[str]) -> list[str]:
    keys: list[str] = []
    for region in regions:
        folder = region_folder(region)
        if not folder:
            continue
        json_dir = PLAN_CASES_ROOT / folder / "json"
        for path in sorted(json_dir.glob("*.json")):
            plan = json.loads(path.read_text(encoding="utf-8"))
            keys.append(make_case_key(plan.get("region"), int(plan["case_index"])))
    return keys


def iter_plan_cases() -> list[tuple[str, dict]]:
    items: list[tuple[str, dict]] = []
    for path in sorted(PLAN_CASES.rglob("json/*.json")):
        plan = json.loads(path.read_text(encoding="utf-8"))
        key = make_case_key(plan.get("region"), int(plan["case_index"]))
        items.append((key, plan))
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description="对比 JSON 与 DB 案例正文")
    ap.add_argument("--case-keys", nargs="*", help="仅检查指定 case_key")
    ap.add_argument("--regions", nargs="*", help="区域名，如 深圳 浙江 江西")
    ap.add_argument("--sync", action="store_true", help="将 JSON 同步落库（不一致项）")
    ap.add_argument(
        "--sync-json-from-db",
        action="store_true",
        help="将 DB 列值回写 plan JSON（metadata 漂移）",
    )
    ap.add_argument("--dry-run", action="store_true", help="仅报告，不写库")
    ap.add_argument(
        "--output",
        default=str(ROOT / "output" / "json_db_drift" / "report.json"),
    )
    args = ap.parse_args()

    plan_items = iter_plan_cases()
    plan_by_key = {k: p for k, p in plan_items}

    region_keys: list[str] = []
    if args.regions:
        region_keys = load_region_case_keys(list(args.regions))

    with SessionLocal() as db:
        if args.case_keys or region_keys:
            keys = sorted(set(args.case_keys or []) | set(region_keys))
            db_rows = {
                r.case_key: r
                for r in db.scalars(
                    select(SalesCase).where(SalesCase.case_key.in_(keys))
                ).all()
            }
        else:
            db_rows = {r.case_key: r for r in db.scalars(select(SalesCase)).all()}
            keys = sorted(set(plan_by_key) | set(db_rows))

        mismatches: list[dict] = []
        json_only: list[str] = []
        db_only: list[str] = []

        for key in keys:
            row = db_rows.get(key)
            plan = plan_by_key.get(key)
            if row and not plan:
                db_only.append(key)
                continue
            if plan and not row:
                json_only.append(key)
                mismatches.append({"case_key": key, "fields": ["__missing_db__"]})
                continue
            if not row or not plan:
                continue
            fields = diff_json_db(key, row=row, plan=plan)
            if fields:
                mismatches.append(
                    {
                        "case_key": key,
                        "customer_name": row.customer_name,
                        "fields": fields,
                    }
                )

    report = {
        "total_keys": len(keys),
        "mismatch_count": len(mismatches),
        "json_only_count": len(json_only),
        "db_only_count": len(db_only),
        "mismatches": mismatches,
        "json_only": json_only[:200],
        "db_only": db_only[:200],
    }

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"keys={report['total_keys']} mismatch={report['mismatch_count']} "
        f"json_only={report['json_only_count']} db_only={report['db_only_count']}"
    )
    print(f"report={out}")

    if args.sync_json_from_db and not args.dry_run and mismatches:
        with SessionLocal() as db:
            for m in mismatches:
                key = m["case_key"]
                fields = [f for f in m["fields"] if not f.startswith("__")]
                if fields:
                    align_plan_json_from_db(db, key, fields=tuple(fields))
            db.commit()
        print(f"synced DB→JSON: {len(mismatches)} cases")

    if args.sync and not args.dry_run and mismatches:
        sync_keys = [
            m["case_key"]
            for m in mismatches
            if m["fields"] != ["__missing_db__"] and plan_by_key.get(m["case_key"])
        ]
        if sync_keys:
            stats = persist_plan_to_db(sync_keys)
            print(f"synced JSON→DB: keys={len(sync_keys)} {stats}")

    if mismatches[:10]:
        print("\nSample mismatches:")
        for m in mismatches[:10]:
            print(f"  {m['case_key']}: {m.get('fields')}")


if __name__ == "__main__":
    main()
