"""Strict duplicate audit: active non-standard that match standard cases."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text
from app.db.session import SessionLocal

JUNK_CREDITS = {"", "无", "未提供", "-", "其他", "未知", "null", "None", "暂无"}


def norm(s: str | None) -> str:
    return (s or "").strip().replace(" ", "").replace("（", "(").replace("）", ")")


def main() -> None:
    db = SessionLocal()
    try:
        ns = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    "SELECT id, customer_name, customer_query, registered_company_name, "
                    "registered_company_credit_code, status, matched_sales_case_id, "
                    "requirements, solution, order_api_source, order_raw_json "
                    "FROM non_standard_sales_cases WHERE status = 'active'"
                )
            ).fetchall()
        ]
        std = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    "SELECT id, case_key, customer_name, registered_company_name, "
                    "registered_company_credit_code, attachment_key FROM sales_cases"
                )
            ).fetchall()
        ]

        by_name: dict[str, list] = {}
        by_credit: dict[str, dict] = {}
        for s in std:
            for k in (s["customer_name"], s["registered_company_name"]):
                n = norm(k)
                if n:
                    by_name.setdefault(n, []).append(s)
            cc = (s["registered_company_credit_code"] or "").strip()
            if cc and cc not in JUNK_CREDITS:
                by_credit[cc] = s

        matches: list[tuple] = []
        for r in ns:
            if r.get("matched_sales_case_id"):
                continue
            hit = None
            reason = ""
            for probe in (
                r.get("registered_company_name"),
                r.get("customer_name"),
                r.get("customer_query"),
            ):
                n = norm(probe)
                if n and n in by_name:
                    hit = by_name[n][0]
                    reason = f"name:{probe}"
                    break
            cc = (r.get("registered_company_credit_code") or "").strip()
            if not hit and cc and cc not in JUNK_CREDITS and cc in by_credit:
                hit = by_credit[cc]
                reason = f"credit:{cc}"
            if hit:
                matches.append((r, hit, reason))

        print(f"active non-standard: {len(ns)}")
        print(f"standard cases: {len(std)}")
        superseded_cnt = db.execute(
            text("SELECT COUNT(*) FROM non_standard_sales_cases WHERE status='superseded'")
        ).scalar()
        print(f"superseded (already linked): {superseded_cnt}")
        print(f"\n=== Strict duplicates (should supersede): {len(matches)} ===")
        for r, h, reason in matches:
            raw = r.get("order_raw_json")
            if isinstance(raw, str):
                try:
                    raw = json.loads(raw)
                except json.JSONDecodeError:
                    raw = {}
            if not isinstance(raw, dict):
                raw = {}
            rich = len(r.get("requirements") or "") >= 80 or len(r.get("solution") or "") >= 80
            print(
                f"  ns#{r['id']} {r['customer_name']}"
                f" -> {h['case_key']} {h['customer_name']}"
                f" | {reason} att={bool(h['attachment_key'])} rich={rich}"
                f" src={r['order_api_source']}"
            )

        # Cases that look like standard (rich text) but NO standard match
        rich_no_std = []
        match_ids = {r["id"] for r, _, _ in matches}
        for r in ns:
            if r["id"] in match_ids:
                continue
            rich = len(r.get("requirements") or "") >= 80 or len(r.get("solution") or "") >= 80
            if rich:
                rich_no_std.append(r)
        print(f"\n=== Rich text but NO standard match: {len(rich_no_std)} ===")
        print("(These have detailed req/solution from order/phantom, not MinerU case pages)")

        # Short order-only
        short = [
            r
            for r in ns
            if r["id"] not in match_ids
            and len(r.get("requirements") or "") < 80
            and len(r.get("solution") or "") < 80
        ]
        print(f"\n=== Order-only (legitimate non-standard): {len(short)} ===")

    finally:
        db.close()


if __name__ == "__main__":
    main()
