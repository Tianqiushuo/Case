"""Relink active non-standard cases that duplicate standard sales cases."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text
from app.db.session import SessionLocal

JUNK_CREDITS = {"", "无", "未提供", "-", "其他", "未知", "null", "None", "暂无"}

# Phantom migration copied 华润置地（南宁） credit code onto 建业地产 by mistake.
WRONG_CREDIT_FIXES: dict[int, str | None] = {
    391: None,
}


def norm(s: str | None) -> str:
    return (s or "").strip().replace(" ", "").replace("（", "(").replace("）", ")")


def find_match(ns: dict, by_name: dict, by_credit: dict) -> tuple[dict | None, str]:
    for probe in (
        ns.get("registered_company_name"),
        ns.get("customer_name"),
        ns.get("customer_query"),
    ):
        n = norm(probe)
        if n and n in by_name:
            return by_name[n][0], f"name:{probe}"
    cc = (ns.get("registered_company_credit_code") or "").strip()
    if cc and cc not in JUNK_CREDITS and cc in by_credit:
        std = by_credit[cc]
        ns_names = {
            norm(ns.get("registered_company_name")),
            norm(ns.get("customer_name")),
            norm(ns.get("customer_query")),
        } - {""}
        std_names = {
            norm(std.get("registered_company_name")),
            norm(std.get("customer_name")),
        } - {""}
        if ns_names & std_names:
            return std, f"credit:{cc}"
        if ns.get("order_api_source") == "migration:phantom_sales_case":
            return None, f"skip:wrong_credit:{cc}"
        return std, f"credit:{cc}"
    return None, ""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write updates to DB")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        ns_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    "SELECT id, customer_name, customer_query, registered_company_name, "
                    "registered_company_credit_code, status, matched_sales_case_id, "
                    "order_api_source FROM non_standard_sales_cases WHERE status = 'active'"
                )
            ).fetchall()
        ]
        std_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    "SELECT id, case_key, customer_name, registered_company_name, "
                    "registered_company_credit_code FROM sales_cases"
                )
            ).fetchall()
        ]

        by_name: dict[str, list] = {}
        by_credit: dict[str, dict] = {}
        for s in std_rows:
            for k in (s["customer_name"], s["registered_company_name"]):
                n = norm(k)
                if n:
                    by_name.setdefault(n, []).append(s)
            cc = (s["registered_company_credit_code"] or "").strip()
            if cc and cc not in JUNK_CREDITS:
                by_credit[cc] = s

        supersede: list[tuple[dict, dict, str]] = []
        credit_fixes: list[tuple[int, str | None, str]] = []

        for ns in ns_rows:
            if ns.get("matched_sales_case_id"):
                continue
            hit, reason = find_match(ns, by_name, by_credit)
            if hit:
                supersede.append((ns, hit, reason))
            elif reason.startswith("skip:wrong_credit:"):
                cc = reason.split(":", 2)[2]
                credit_fixes.append((ns["id"], None, f"clear wrong credit {cc}"))

        for ns_id, new_cc in WRONG_CREDIT_FIXES.items():
            if not any(r[0] == ns_id for r in credit_fixes):
                credit_fixes.append((ns_id, new_cc, "configured fix"))

        print(f"active non-standard: {len(ns_rows)}")
        print(f"to supersede: {len(supersede)}")
        for ns, std, reason in supersede:
            print(
                f"  ns#{ns['id']} {ns['customer_name']} -> "
                f"{std['case_key']} {std['customer_name']} ({reason})"
            )
        print(f"credit fixes: {len(credit_fixes)}")
        for ns_id, new_cc, note in credit_fixes:
            print(f"  ns#{ns_id} credit -> {new_cc!r} ({note})")

        if not args.apply:
            print("\nDry run. Pass --apply to write changes.")
            return

        for ns, std, reason in supersede:
            db.execute(
                text(
                    "UPDATE non_standard_sales_cases SET "
                    "status = 'superseded', "
                    "matched_sales_case_id = :std_id, "
                    "superseded_by_case_key = :case_key, "
                    "updated_at = NOW() "
                    "WHERE id = :ns_id AND status = 'active'"
                ),
                {"std_id": std["id"], "case_key": std["case_key"], "ns_id": ns["id"]},
            )
        for ns_id, new_cc, _ in credit_fixes:
            db.execute(
                text(
                    "UPDATE non_standard_sales_cases SET "
                    "registered_company_credit_code = :cc, updated_at = NOW() "
                    "WHERE id = :ns_id"
                ),
                {"cc": new_cc, "ns_id": ns_id},
            )
        db.commit()
        print(f"\nApplied: superseded={len(supersede)}, credit_fixes={len(credit_fixes)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
