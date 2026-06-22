"""将 probe_sangfor 探测结果（api_found=true）回写 sales_cases / non_standard_sales_cases。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import NonStandardSalesCase, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.product_mapping_loader import load_model_to_affiliation_from_dir  # noqa: E402
from sales_case_pipeline.providers.industry_utils import format_industry_trade, split_industry_trade  # noqa: E402
from sales_case_pipeline.providers.sangfor_customer import SangforCustomerProvider  # noqa: E402


def parse_raw_json(raw: Any) -> dict[str, Any]:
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


def affiliations_from_products(products: dict[str, Any], model_map: dict) -> list[dict[str, str]]:
    found: dict[tuple[str, str], dict[str, str]] = {}
    for item in products.get("product_models") or []:
        if not isinstance(item, dict):
            continue
        model = str(item.get("model", "")).strip()
        mapped = model_map.get(model)
        if not mapped:
            continue
        key = (mapped.major, mapped.minor)
        found[key] = {"major": mapped.major, "minor": mapped.minor}
    if found:
        return [found[key] for key in sorted(found)]

    # 型号未命中映射表时，用产品线名作为小类兜底，便于展示与筛选
    for item in products.get("product_lines") or []:
        if not isinstance(item, dict):
            continue
        line = str(item.get("product_line", "")).strip()
        if line:
            key = ("", line)
            found[key] = {"major": "", "minor": line}
    return [found[key] for key in sorted(found)]


def pick_successful_attempt(record: dict[str, Any]) -> dict[str, Any] | None:
    for attempt in record.get("attempts") or []:
        if attempt.get("found") and isinstance(attempt.get("response"), dict):
            return attempt
    return None


def parse_sangfor_response(response: dict[str, Any]) -> Any:
    return SangforCustomerProvider(base_url="http://local")._parse(response)


def merge_gongshang_into_raw(raw: dict[str, Any], record: dict[str, Any], *, now: str) -> dict[str, Any]:
    """将 probe 中的工商 API 结果写入 raw_json。"""
    gongshang = record.get("gongshang") or {}
    if not gongshang.get("gongshang_found"):
        return raw
    reg = (gongshang.get("resolved_name") or "").strip()
    credit = (gongshang.get("resolved_credit_code") or "").strip()
    detail = gongshang.get("resolved_detail")
    prov = raw.setdefault("field_provenance", {})
    if reg:
        raw["registered_company_name"] = reg
        prov["registered_company_name"] = {
            "source": "api:fastgpt",
            "value": reg,
            "at": now,
        }
    if credit:
        raw["registered_company_credit_code"] = credit
        prov["registered_company_credit_code"] = {
            "source": "api:fastgpt",
            "value": credit,
            "at": now,
        }
    if isinstance(detail, dict) and detail:
        raw["registered_company_detail"] = detail
    return raw


def merge_sangfor_into_raw(
    raw: dict[str, Any],
    result: Any,
    *,
    now: str,
    only_missing_scale: bool,
    only_missing_product: bool,
    current_device_count: int | None,
    model_map: dict,
    force_refresh: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """返回 (updated_raw, column_updates)。"""
    prov = raw.setdefault("field_provenance", {})
    updates: dict[str, Any] = {}

    if (
        result.device_count is not None
        and int(result.device_count) > 0
        and (
            force_refresh
            or not only_missing_scale
            or current_device_count is None
            or int(current_device_count) <= 0
        )
    ):
        updates["device_count"] = int(result.device_count)
        raw["device_count"] = updates["device_count"]
        prov["device_count"] = {
            "source": "api:sangfor_customer",
            "value": updates["device_count"],
            "at": now,
        }

    if result.total_amount is not None:
        updates["total_amount"] = float(result.total_amount)
        raw["total_amount"] = updates["total_amount"]
        prov["total_amount"] = {
            "source": "api:sangfor_customer",
            "value": updates["total_amount"],
            "at": now,
        }

    if result.project_time and (force_refresh or not raw.get("project_time")):
        updates["project_time"] = result.project_time
        raw["project_time"] = result.project_time
        prov["project_time"] = {
            "source": "api:sangfor_customer",
            "value": result.project_time,
            "at": now,
        }

    if result.sales_owner:
        updates["sales_owner"] = result.sales_owner
        raw["sales_owner"] = result.sales_owner
        prov["sales_owner"] = {
            "source": "api:sangfor_customer",
            "value": result.sales_owner,
            "at": now,
        }

    if result.industry_detail:
        updates["industry_detail"] = result.industry_detail
        if not raw.get("industry_detail"):
            raw["industry_detail"] = result.industry_detail
        prov["industry_detail"] = {
            "source": "api:sangfor_customer",
            "value": result.industry_detail,
            "at": now,
        }
    if result.industry_major:
        updates["industry_major"] = result.industry_major
        if not raw.get("industry_major"):
            raw["industry_major"] = result.industry_major
        prov["industry_major"] = {
            "source": "api:sangfor_customer",
            "value": result.industry_major,
            "at": now,
        }
    if result.industry_minor:
        updates["industry_minor"] = result.industry_minor
        if not raw.get("industry_minor"):
            raw["industry_minor"] = result.industry_minor
        prov["industry_minor"] = {
            "source": "api:sangfor_customer",
            "value": result.industry_minor,
            "at": now,
        }
    elif result.trade_raw:
        major, minor = split_industry_trade(result.trade_raw)
        formatted = format_industry_trade(result.trade_raw)
        if formatted and not raw.get("industry_detail"):
            raw["industry_detail"] = formatted
            updates["industry_detail"] = formatted
        if major and not raw.get("industry_major"):
            raw["industry_major"] = major
            updates["industry_major"] = major
        if minor and not raw.get("industry_minor"):
            raw["industry_minor"] = minor
            updates["industry_minor"] = minor

    if (result.product_lines or result.product_models) and (
        force_refresh
        or not only_missing_product
        or not isinstance(raw.get("products"), dict)
        or not raw.get("products")
    ):
        products = result.products
        raw["products"] = products
        prov["products"] = {"source": "api:sangfor_customer", "value": products, "at": now}
        updates["product_affiliation"] = affiliations_from_products(products, model_map) or None

    prov["sangfor_backfill"] = {
        "source": "backfill_sangfor_from_probe",
        "value": {"device_count": result.device_count, "order_money": result.total_amount},
        "at": now,
    }
    raw["enriched_at"] = now
    return raw, updates


def apply_standard_row(
    row: SalesCase,
    record: dict[str, Any],
    result: Any | None,
    *,
    now: str,
    model_map: dict,
    dry_run: bool,
) -> bool:
    raw = parse_raw_json(row.raw_json)
    raw = merge_gongshang_into_raw(raw, record, now=now)
    updates: dict[str, Any] = {}
    if result is not None:
        raw, updates = merge_sangfor_into_raw(
            raw,
            result,
            now=now,
            only_missing_scale=record.get("missing_scale", True),
            only_missing_product=record.get("missing_product", True),
            current_device_count=row.device_count,
            model_map=model_map,
        )
    gongshang_changed = bool((record.get("gongshang") or {}).get("gongshang_found"))
    if not updates and not gongshang_changed:
        return False
    if dry_run:
        return True

    for key, value in updates.items():
        setattr(row, key, value)
    if gongshang_changed:
        reg = (raw.get("registered_company_name") or "").strip()
        credit = (raw.get("registered_company_credit_code") or "").strip()
        if reg:
            row.registered_company_name = reg
        if credit:
            row.registered_company_credit_code = credit
    row.raw_json = raw
    return True


def apply_nonstandard_row(
    row: NonStandardSalesCase,
    record: dict[str, Any],
    result: Any | None,
    *,
    now: str,
    model_map: dict,
    dry_run: bool,
) -> bool:
    order_raw = parse_raw_json(row.order_raw_json)
    ai_raw = parse_raw_json(row.ai_raw_json)
    merged = {**order_raw, **ai_raw}
    merged = merge_gongshang_into_raw(merged, record, now=now)
    updates: dict[str, Any] = {}
    if result is not None:
        merged, updates = merge_sangfor_into_raw(
            merged,
            result,
            now=now,
            only_missing_scale=record.get("missing_scale", True),
            only_missing_product=record.get("missing_product", True),
            current_device_count=row.device_count,
            model_map=model_map,
        )
    gongshang_changed = bool((record.get("gongshang") or {}).get("gongshang_found"))
    if not updates and not gongshang_changed:
        return False
    if dry_run:
        return True

    for key, value in updates.items():
        if key in {
            "device_count",
            "total_amount",
            "project_time",
            "industry_detail",
            "industry_major",
            "industry_minor",
            "product_affiliation",
            "sales_owner",
        }:
            setattr(row, key, value)
    if gongshang_changed:
        reg = (merged.get("registered_company_name") or "").strip()
        credit = (merged.get("registered_company_credit_code") or "").strip()
        if reg:
            row.registered_company_name = reg
        if credit:
            row.registered_company_credit_code = credit
    row.order_raw_json = merged
    row.order_api_source = "api:sangfor_customer"
    return True


def parse_result_from_record(record: dict[str, Any]) -> Any | None:
    if not record.get("api_found"):
        return None
    attempt = pick_successful_attempt(record)
    if not attempt:
        return None
    return parse_sangfor_response(attempt["response"])


def backfill_probe_record(
    db: Any,
    record: dict[str, Any],
    *,
    model_map: dict,
    now: str | None = None,
    dry_run: bool = False,
) -> bool:
    """将单条 probe 记录回写数据库。工商或 CRM 任一命中即尝试写入。"""
    gongshang = record.get("gongshang") or {}
    if not record.get("api_found") and not gongshang.get("gongshang_found"):
        return False

    ts = now or datetime.now().isoformat(timespec="seconds")
    result = None
    if record.get("api_found"):
        try:
            result = parse_result_from_record(record)
        except Exception:
            return False

    case_type = record["case_type"]
    case_id = int(record["case_id"])
    if case_type == "standard":
        row = db.get(SalesCase, case_id)
        if not row:
            return False
        return apply_standard_row(
            row, record, result, now=ts, model_map=model_map, dry_run=dry_run
        )

    row = db.get(NonStandardSalesCase, case_id)
    if not row:
        return False
    return apply_nonstandard_row(
        row, record, result, now=ts, model_map=model_map, dry_run=dry_run
    )


def backfill_case_file(
    db: Any,
    case_path: Path,
    *,
    model_map: dict,
    dry_run: bool = False,
) -> tuple[dict[str, Any], bool]:
    """回写单个 cases/*.json；成功时写入 backfilled_to_db 标记。"""
    record = json.loads(case_path.read_text(encoding="utf-8"))
    if record.get("backfilled_to_db"):
        return record, False
    changed = backfill_probe_record(db, record, model_map=model_map, dry_run=dry_run)
    if changed and not dry_run:
        record["backfilled_to_db"] = True
        record["backfilled_at"] = datetime.now().isoformat(timespec="seconds")
        case_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record, changed


def find_latest_probe_dir(base: Path) -> Path:
    dirs = sorted(base.glob("*"), reverse=True)
    for path in dirs:
        if (path / "index.json").is_file():
            return path
    raise FileNotFoundError(f"未找到探测结果目录: {base}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--probe-dir",
        type=Path,
        default=ROOT / "output" / "sangfor_probe",
        help="探测输出根目录（自动取最新子目录）",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅统计，不写库")
    args = parser.parse_args()

    probe_dir = args.probe_dir
    if probe_dir.is_dir() and not (probe_dir / "index.json").exists():
        probe_dir = find_latest_probe_dir(probe_dir)

    index_path = probe_dir / "index.json"
    case_dir = probe_dir / "cases"
    if not index_path.is_file():
        raise FileNotFoundError(index_path)

    index_rows = json.loads(index_path.read_text(encoding="utf-8"))
    targets = [
        row
        for row in index_rows
        if row.get("api_found") or row.get("gongshang_found")
    ]
    model_map = load_model_to_affiliation_from_dir(ROOT / "data")
    now = datetime.now().isoformat(timespec="seconds")

    stats = {
        "total_targets": len(targets),
        "crm_hits": sum(1 for r in targets if r.get("api_found")),
        "gongshang_hits": sum(1 for r in targets if r.get("gongshang_found")),
        "updated": 0,
        "skipped": 0,
        "missing_row": 0,
        "errors": 0,
    }
    samples: list[dict[str, Any]] = []

    with SessionLocal() as db:
        for entry in targets:
            case_file = probe_dir / entry["file"]
            if not case_file.is_file():
                stats["missing_row"] += 1
                continue
            record = json.loads(case_file.read_text(encoding="utf-8"))
            result = None
            if entry.get("api_found"):
                attempt = pick_successful_attempt(record)
                if not attempt:
                    stats["skipped"] += 1
                    continue
                try:
                    result = parse_sangfor_response(attempt["response"])
                except Exception:
                    stats["errors"] += 1
                    continue

            case_type = entry["case_type"]
            case_id = int(entry["case_id"])
            try:
                if case_type == "standard":
                    row = db.get(SalesCase, case_id)
                    if not row:
                        stats["missing_row"] += 1
                        continue
                    changed = apply_standard_row(
                        row, record, result, now=now, model_map=model_map, dry_run=args.dry_run
                    )
                else:
                    row = db.get(NonStandardSalesCase, case_id)
                    if not row:
                        stats["missing_row"] += 1
                        continue
                    changed = apply_nonstandard_row(
                        row, record, result, now=now, model_map=model_map, dry_run=args.dry_run
                    )

                if changed:
                    stats["updated"] += 1
                    if len(samples) < 5:
                        samples.append(
                            {
                                "case_type": case_type,
                                "case_id": case_id,
                                "customer_name": entry.get("customer_name"),
                                "device_count": getattr(result, "device_count", None),
                                "total_amount": getattr(result, "total_amount", None),
                            }
                        )
                else:
                    stats["skipped"] += 1
            except Exception:
                stats["errors"] += 1

        if not args.dry_run:
            db.commit()

    report = {
        "probe_dir": str(probe_dir),
        "dry_run": args.dry_run,
        "stats": stats,
        "samples": samples,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
