"""扫描 DB 案例正文字段污染，支持金标回归。"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

import yaml
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import resolve_case_content, resolve_effect_value, extract_project_background  # noqa: E402
from app.services.case_mapper import map_sales_case  # noqa: E402

PLAN_ROOT = Path(__file__).resolve().parents[3] / "dw_plan"
REGRESSION_YAML = PLAN_ROOT / "config" / "regression_cases.yaml"

PATTERNS = {
    "req_has_construction": (lambda r, s, p: "建设内容" in (r or ""), "requirements"),
    "req_has_value": (lambda r, s, p: bool(re.search(r"方案价值|用户收益", r or "")), "requirements"),
    "pain_has_intro": (lambda r, s, p: bool(re.search(r"客户背景|成立于|用户简介", p or "")), "pain_points"),
    "sol_has_promo": (
        lambda r, s, p: bool(re.search(r"办事处地址|www\.|大屏展示|信锐控制器自带", s or "")),
        "solution",
    ),
    "missing_name": (lambda r, s, p, name="": len((name or "").strip()) < 4, "customer_name"),
}


def scan_row(row: SalesCase) -> list[str]:
    flags: list[str] = []
    req = row.requirements or ""
    sol = row.solution or ""
    pain = row.pain_points or ""
    name = row.customer_name or ""

    if "建设内容" in req:
        flags.append("req_has_construction")
    if re.search(r"方案价值|用户收益", req):
        flags.append("req_has_value")
    if re.search(r"客户背景|成立于|用户简介", pain):
        flags.append("pain_has_intro")
    if re.search(r"办事处地址|www\.|大屏展示|信锐控制器自带", sol):
        flags.append("sol_has_promo")
    if len(name.strip()) < 4:
        flags.append("missing_name")

    item = map_sales_case(row)
    if item.project_background and item.value and item.project_background[:40] in item.value:
        flags.append("intro_duplicates_effect")
    return flags


def run_regression(db) -> list[dict]:
    if not REGRESSION_YAML.exists():
        return []
    spec = yaml.safe_load(REGRESSION_YAML.read_text(encoding="utf-8")) or {}
    cases = spec.get("cases") or []
    results: list[dict] = []
    rows = db.scalars(select(SalesCase)).all()
    for entry in cases:
        match_customer = entry.get("match_customer")
        match_collection = entry.get("match_collection")
        targets = rows
        if match_customer:
            targets = [r for r in rows if match_customer in (r.customer_name or "")]
        if match_collection:
            targets = [
                r
                for r in targets
                if match_collection in (r.source_collection or "") or match_collection in (r.industry_major or "")
            ]
        for row in targets[:3]:
            item = map_sales_case(row)
            failed: list[str] = []
            for check in entry.get("checks") or []:
                if "effect_must_not_contain" in check:
                    for token in check["effect_must_not_contain"]:
                        if token in (item.value or ""):
                            failed.append(f"effect_has:{token}")
                if check.get("requirements_must_not_contain"):
                    for token in check["requirements_must_not_contain"]:
                        if token in (item.requirements or ""):
                            failed.append(f"req_has:{token}")
                if check.get("solution_must_not_contain"):
                    for token in check["solution_must_not_contain"]:
                        if token in (item.solution or ""):
                            failed.append(f"sol_has:{token}")
            results.append(
                {
                    "id": entry.get("id"),
                    "case_id": row.id,
                    "customer_name": row.customer_name,
                    "passed": not failed,
                    "failed": failed,
                }
            )
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--regression", action="store_true")
    ap.add_argument("--csv", type=Path, default=ROOT / "data" / "content_pollution_audit.csv")
    args = ap.parse_args()

    if args.regression:
        with SessionLocal() as db:
            results = run_regression(db)
        failed = [r for r in results if not r["passed"]]
        print(f"regression_total={len(results)} failed={len(failed)}")
        for row in failed:
            print(f"  FAIL {row['id']} {row['customer_name']}: {row['failed']}")
        return

    with SessionLocal() as db:
        rows = db.scalars(select(SalesCase)).all()
        out_rows: list[dict] = []
        for row in rows:
            flags = scan_row(row)
            if flags:
                out_rows.append(
                    {
                        "id": row.id,
                        "customer_name": row.customer_name,
                        "source_collection": row.source_collection,
                        "flags": ";".join(flags),
                    }
                )
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "customer_name", "source_collection", "flags"])
        writer.writeheader()
        writer.writerows(out_rows)
    print(f"scanned={len(rows)} polluted={len(out_rows)} csv={args.csv}")


if __name__ == "__main__":
    main()
