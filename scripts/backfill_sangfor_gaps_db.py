#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补全缺失的销量/产品/销售负责人：缺字段案例重查 CRM；未命中时先工商 API 再重查。

用法:
  python scripts/backfill_sangfor_gaps_db.py --dry-run
  python scripts/backfill_sangfor_gaps_db.py --apply
  python scripts/backfill_sangfor_gaps_db.py --apply --min-id 860
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
PLAN_SRC = ROOT.parent / "dw_plan" / "src"
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import resolve_registered_company_name  # noqa: E402
from app.services.product_mapping_loader import load_model_to_affiliation_from_dir  # noqa: E402
from backfill_sangfor_from_probe import (  # noqa: E402
    affiliations_from_products,
    merge_gongshang_into_raw,
    merge_sangfor_into_raw,
    parse_raw_json,
)
from probe_gongshang_then_sangfor import (  # noqa: E402
    fetch_gongshang,
    load_extra_env,
    sangfor_lookup_names,
)
from rerun_sangfor_full_db import append_failure, export_failures_xlsx  # noqa: E402
from sales_case_pipeline.providers.fastgpt_company import FastGPTCompanyProvider  # noqa: E402
from sales_case_pipeline.providers.sangfor_customer import SangforCustomerProvider  # noqa: E402
from sales_case_pipeline.sangfor_lookup import (  # noqa: E402
    fetch_sangfor_with_candidates,
    merge_sangfor_results,
)


def has_scale(row: SalesCase) -> bool:
    if row.device_count is not None and int(row.device_count) > 0:
        return True
    if row.total_amount is not None and float(row.total_amount) > 0:
        return True
    raw = parse_raw_json(row.raw_json)
    products = raw.get("products") or {}
    if products.get("order_money") or products.get("device_count_total"):
        return True
    return False


def has_products(row: SalesCase) -> bool:
    raw = parse_raw_json(row.raw_json)
    products = raw.get("products") or {}
    if products.get("product_lines") or products.get("product_models"):
        return True
    return bool(row.product_affiliation)


def has_sales_owner(row: SalesCase) -> bool:
    return bool((row.sales_owner or "").strip())


def missing_fields(row: SalesCase) -> list[str]:
    miss: list[str] = []
    if not has_scale(row):
        miss.append("scale")
    if not has_products(row):
        miss.append("products")
    if not has_sales_owner(row):
        miss.append("sales_owner")
    return miss


def filter_updates(row: SalesCase, updates: dict[str, Any]) -> dict[str, Any]:
    """只回写仍缺失的列，避免覆盖已有数据。"""
    out: dict[str, Any] = {}
    if not has_scale(row):
        for key in ("device_count", "total_amount"):
            if key in updates:
                out[key] = updates[key]
    if not has_products(row):
        if "product_affiliation" in updates:
            out["product_affiliation"] = updates["product_affiliation"]
    if not has_sales_owner(row) and "sales_owner" in updates:
        out["sales_owner"] = updates["sales_owner"]
    for key in ("industry_detail", "industry_major", "industry_minor", "project_time"):
        if key in updates and getattr(row, key, None) in (None, ""):
            out[key] = updates[key]
    return out


def patch_raw_for_gaps(
    row: SalesCase,
    raw: dict[str, Any],
    result: Any,
    *,
    now: str,
    model_map: dict,
) -> dict[str, Any]:
    raw, updates = merge_sangfor_into_raw(
        raw,
        result,
        now=now,
        only_missing_scale=True,
        only_missing_product=True,
        current_device_count=row.device_count,
        model_map=model_map,
        force_refresh=False,
    )
    if not has_products(row) and raw.get("products"):
        aff = affiliations_from_products(raw["products"], model_map)
        if aff:
            updates["product_affiliation"] = aff
    if has_sales_owner(row):
        raw["sales_owner"] = row.sales_owner
        updates.pop("sales_owner", None)
    return raw, filter_updates(row, updates)


def would_fill_gaps(
    row: SalesCase, raw: dict[str, Any], result: Any, *, now: str, model_map: dict
) -> tuple[dict[str, Any], dict[str, Any]]:
    patched_raw, updates = patch_raw_for_gaps(row, dict(raw), result, now=now, model_map=model_map)
    has_product_raw = not has_products(row) and bool((patched_raw.get("products") or {}).get("product_lines"))
    return patched_raw, updates if updates or has_product_raw else {}


def resolve_sangfor_for_gaps(
    *,
    sangfor: SangforCustomerProvider,
    fastgpt: FastGPTCompanyProvider | None,
    row: SalesCase,
    raw: dict[str, Any],
    customer: str,
    reg: str | None,
    now: str,
    model_map: dict,
    miss_before: list[str],
) -> tuple[Any, str | None, dict[str, Any], bool]:
    """返回 (result, lookup, raw, gongshang_used)。"""
    result, lookup = fetch_sangfor_with_candidates(
        sangfor, customer, registered_company_name=reg
    )
    _, updates = would_fill_gaps(row, raw, result, now=now, model_map=model_map)
    if updates:
        return result, lookup, raw, False

    need_gongshang = "scale" in miss_before or "products" in miss_before
    if not need_gongshang or not fastgpt:
        return result, lookup, raw, False

    gongshang = fetch_gongshang(fastgpt, raw, customer)
    if not gongshang.get("gongshang_found"):
        return result, lookup, raw, False

    raw = merge_gongshang_into_raw(raw, {"gongshang": gongshang}, now=now)
    merged = result
    lookup_best = lookup
    for name in sangfor_lookup_names(customer, reg, gongshang.get("resolved_name")):
        try:
            attempt = sangfor.fetch(name)
        except Exception:
            continue
        if attempt.raw.get("not_found"):
            continue
        merged = (
            merge_sangfor_results(merged, attempt)
            if not merged.raw.get("not_found")
            else attempt
        )
        lookup_best = name
        _, updates = would_fill_gaps(row, raw, merged, now=now, model_map=model_map)
        if updates:
            break
    return merged, lookup_best, raw, True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--sleep", type=float, default=0.12)
    parser.add_argument("--min-id", type=int, default=0)
    parser.add_argument("--max-id", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--owner-only",
        action="store_true",
        help="仅处理只缺销售负责人的案例（跳过工商，较快）",
    )
    args = parser.parse_args()
    if not args.dry_run and not args.apply:
        parser.error("请指定 --dry-run 或 --apply")

    load_extra_env()
    model_map = load_model_to_affiliation_from_dir(ROOT / "data")
    sangfor = SangforCustomerProvider.from_env()
    fastgpt = FastGPTCompanyProvider.from_env()
    now = datetime.now().isoformat(timespec="seconds")
    stats = {"queued": 0, "ok": 0, "partial": 0, "miss": 0, "error": 0, "gongshang_retry": 0, "last_case_key": ""}
    failures: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []

    out = ROOT / "output" / "sangfor_gaps_backfill"
    out.mkdir(parents=True, exist_ok=True)
    progress_path = out / "progress.json"

    def write_progress() -> None:
        payload = {
            "at": datetime.now().isoformat(timespec="seconds"),
            "dry_run": args.dry_run,
            **stats,
        }
        progress_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    db = SessionLocal()
    try:
        rows = db.scalars(select(SalesCase).order_by(SalesCase.id)).all()
        queue = []
        for row in rows:
            if args.min_id and row.id < args.min_id:
                continue
            if args.max_id and row.id > args.max_id:
                continue
            miss = missing_fields(row)
            if not miss:
                continue
            if args.owner_only and miss != ["sales_owner"]:
                continue
            if miss:
                queue.append((row, miss))
        if args.limit:
            queue = queue[: args.limit]
        stats["queued"] = len(queue)

        for row, miss_before in queue:
            stats["last_case_key"] = row.case_key or ""
            raw = parse_raw_json(row.raw_json)
            customer = (row.customer_name or "").strip()
            reg = resolve_registered_company_name(raw)
            try:
                result, lookup, raw, used_gs = resolve_sangfor_for_gaps(
                    sangfor=sangfor,
                    fastgpt=fastgpt,
                    row=row,
                    raw=raw,
                    customer=customer,
                    reg=reg,
                    now=now,
                    model_map=model_map,
                    miss_before=miss_before,
                )
            except Exception as exc:
                stats["error"] += 1
                append_failure(
                    failures,
                    case_kind="standard",
                    case_id=row.id,
                    case_key=row.case_key,
                    customer_name=customer,
                    lookup_name=reg or customer,
                    status="http_error",
                    error_detail=str(exc),
                    attempted_at=now,
                )
                time.sleep(args.sleep)
                continue

            if used_gs:
                stats["gongshang_retry"] += 1

            raw, updates = patch_raw_for_gaps(row, raw, result, now=now, model_map=model_map)
            if not updates and not (not has_products(row) and raw.get("products")):
                stats["miss"] += 1
                append_failure(
                    failures,
                    case_kind="standard",
                    case_id=row.id,
                    case_key=row.case_key,
                    customer_name=customer,
                    lookup_name=lookup,
                    status="not_found" if result.raw.get("not_found") else "empty",
                    api_msg=str(result.raw.get("msg") or ""),
                    attempted_at=now,
                )
                time.sleep(args.sleep)
                continue

            if not args.dry_run:
                for key, value in updates.items():
                    setattr(row, key, value)
                row.raw_json = raw
                row.updated_at = datetime.fromisoformat(now)
                miss_after = missing_fields(row)
            else:
                tmp = SalesCase(
                    id=row.id,
                    customer_name=row.customer_name,
                    device_count=updates.get("device_count", row.device_count),
                    total_amount=updates.get("total_amount", row.total_amount),
                    sales_owner=updates.get("sales_owner", row.sales_owner),
                    product_affiliation=updates.get("product_affiliation", row.product_affiliation),
                    raw_json=json.dumps(raw, ensure_ascii=False),
                )
                miss_after = missing_fields(tmp)

            if miss_after:
                stats["partial"] += 1
            else:
                stats["ok"] += 1

            if len(samples) < 25:
                samples.append(
                    {
                        "id": row.id,
                        "case_key": row.case_key,
                        "customer_name": customer,
                        "missing_before": miss_before,
                        "missing_after": miss_after,
                        "filled": sorted(set(updates.keys()) | ({"products"} if raw.get("products") and "products" in miss_before else set())),
                    }
                )

            if not args.dry_run and (stats["ok"] + stats["partial"] + stats["miss"]) % 50 == 0:
                db.commit()
            done = stats["ok"] + stats["partial"] + stats["miss"] + stats["error"]
            if done % 5 == 0 or used_gs:
                print(f"progress {done}/{stats['queued']} {row.case_key} {stats}", flush=True)
                write_progress()
            time.sleep(args.sleep)

        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    finally:
        db.close()

    summary = {
        "at": now,
        "dry_run": args.dry_run,
        "min_id": args.min_id,
        "max_id": args.max_id,
        **stats,
        "failure_count": len(failures),
        "samples": samples,
    }
    summary_path = out / f"summary_{now.replace(':', '')}.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    write_progress()
    if failures and not args.dry_run:
        summary["failure_xlsx"] = str(export_failures_xlsx(failures, run_at=now) or "")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
