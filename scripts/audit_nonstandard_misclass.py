"""Audit non-standard cases that likely should be standard (or superseded)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import text

from app.db.session import SessionLocal


def load_env() -> None:
    for path in (ROOT / ".env", ROOT.parent / "dw_plan" / ".env.local"):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def norm_name(s: str | None) -> str:
    return (s or "").strip().replace(" ", "").replace("（", "(").replace("）", ")")


def parse_json(val) -> dict:
    if isinstance(val, dict):
        return val
    if isinstance(val, str) and val:
        try:
            return json.loads(val)
        except json.JSONDecodeError:
            return {}
    return {}


def has_rich_case_text(row: dict) -> bool:
    req = (row.get("requirements") or "").strip()
    sol = (row.get("solution") or "").strip()
    scene = (row.get("project_scene") or "").strip()
    if len(req) >= 80 or len(sol) >= 80:
        return True
    if len(scene) >= 120 and ("需求" in scene or "方案" in scene or "**" in scene):
        return True
    return False


def main() -> None:
    load_env()
    db = SessionLocal()
    try:
        ns_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    """
                    SELECT id, adhoc_key, customer_query, customer_name,
                           registered_company_name, registered_company_credit_code,
                           requirements, solution, project_scene, order_raw_json,
                           order_api_source, status, matched_sales_case_id,
                           superseded_by_case_key, region
                    FROM non_standard_sales_cases
                    """
                )
            ).fetchall()
        ]
        std_rows = [
            dict(r._mapping)
            for r in db.execute(
                text(
                    """
                    SELECT id, case_key, customer_name, registered_company_name,
                           registered_company_credit_code, attachment_key, region
                    FROM sales_cases
                    """
                )
            ).fetchall()
        ]

        active = [r for r in ns_rows if r["status"] == "active"]
        print("=== overview ===")
        print(f"non_standard total={len(ns_rows)} active={len(active)}")
        print(f"superseded={sum(1 for r in ns_rows if r['status'] == 'superseded')}")
        print(f"standard cases={len(std_rows)}")

        std_by_name: dict[str, list] = {}
        std_by_credit: dict[str, dict] = {}
        std_by_id = {m["id"]: m for m in std_rows}
        for m in std_rows:
            for key in (m["customer_name"], m["registered_company_name"]):
                n = norm_name(key)
                if n:
                    std_by_name.setdefault(n, []).append(m)
            cc = (m["registered_company_credit_code"] or "").strip()
            if cc:
                std_by_credit[cc] = m

        linked_active = [
            r
            for r in active
            if r.get("matched_sales_case_id") or r.get("superseded_by_case_key")
        ]
        print(f"\n=== A. active but has matched/superseded link: {len(linked_active)} ===")
        for r in linked_active[:15]:
            std = std_by_id.get(r["matched_sales_case_id"])
            print(
                f"  ns#{r['id']} {r['customer_name']!r} matched_id={r['matched_sales_case_id']} "
                f"superseded={r['superseded_by_case_key']!r} "
                f"std={std['customer_name'] if std else '?'}"
            )

        name_matches: list[tuple] = []
        for r in active:
            if r.get("matched_sales_case_id"):
                continue
            matched = None
            reason = ""
            for probe in (
                r.get("registered_company_name"),
                r.get("customer_name"),
                r.get("customer_query"),
            ):
                n = norm_name(probe)
                if n and n in std_by_name:
                    matched = std_by_name[n][0]
                    reason = f"name:{probe}"
                    break
            cc = (r.get("registered_company_credit_code") or "").strip()
            if not matched and cc and cc in std_by_credit:
                matched = std_by_credit[cc]
                reason = f"credit:{cc}"
            if matched:
                name_matches.append((r, matched, reason))

        print(f"\n=== B. active but matches standard by name/credit: {len(name_matches)} ===")
        for r, std, reason in name_matches[:30]:
            print(
                f"  ns#{r['id']} {r['customer_name']!r} -> std#{std['id']} {std['case_key']} "
                f"{std['customer_name']!r} ({reason}) att={bool(std['attachment_key'])}"
            )

        phantom_active = []
        for r in active:
            raw = parse_json(r.get("order_raw_json"))
            if raw.get("migrated_from") == "sales_cases_phantom":
                phantom_active.append(r)
        print(f"\n=== C. active phantom-migrated: {len(phantom_active)} ===")
        for r in phantom_active[:20]:
            raw = parse_json(r.get("order_raw_json"))
            std_hit = None
            for probe in (r.get("customer_name"), r.get("registered_company_name")):
                n = norm_name(probe)
                if n and n in std_by_name:
                    std_hit = std_by_name[n][0]
                    break
            print(
                f"  ns#{r['id']} {r['customer_name']!r} former={raw.get('former_case_key')!r} "
                f"rich={has_rich_case_text(r)} std_now={std_hit['case_key'] if std_hit else None}"
            )

        rich_active = [r for r in active if has_rich_case_text(r)]
        rich_with_std = 0
        for r in rich_active:
            for probe in (
                r.get("registered_company_name"),
                r.get("customer_name"),
                r.get("customer_query"),
            ):
                n = norm_name(probe)
                if n and n in std_by_name:
                    rich_with_std += 1
                    break
        print(f"\n=== D. active with rich case text: {len(rich_active)} ===")
        print(f"  of which also have standard match: {rich_with_std}")

        # Order-only (no case doc) — legitimate non-standard
        order_only = [
            r
            for r in active
            if r.get("order_api_source") == "api:sangfor_customer"
            and not has_rich_case_text(r)
            and r["id"] not in {x["id"] for x, _, _ in name_matches}
        ]
        print(f"\n=== E. likely legitimate non-standard (order-only, no std match): {len(order_only)} ===")

        mis_ids = {r["id"] for r in linked_active} | {r["id"] for r, _, _ in name_matches}
        print(f"\n=== SUMMARY: should supersede/hide (A+B) ≈ {len(mis_ids)} ===")

        src_stats = db.execute(
            text(
                """
                SELECT order_api_source, status, COUNT(*) cnt
                FROM non_standard_sales_cases
                GROUP BY order_api_source, status
                ORDER BY cnt DESC
                """
            )
        ).fetchall()
        print("\n=== by source/status ===")
        for row in src_stats:
            print(dict(row._mapping))

    finally:
        db.close()


if __name__ == "__main__":
    main()
