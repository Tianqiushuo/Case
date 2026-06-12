"""对销量/产品未标注的案例批量调用深信服 getCustomerInfo，保存请求 URL 与响应。"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from sqlalchemy import or_, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import settings  # noqa: E402
from app.db.models import NonStandardSalesCase, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import resolve_registered_company_name  # noqa: E402
from app.services.case_mapper import extract_product  # noqa: E402

DEFAULT_SANGFOR_BASE = "http://200.200.0.76/sd/index.php/api/agent/getCustomerInfo"
PLAN_ENV = Path(__file__).resolve().parents[3] / "dw_plan" / "source" / ".env.local"


def load_extra_env() -> None:
    for path in (ROOT / ".env", PLAN_ENV):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def parse_raw_json(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def missing_scale(device_count: int | None) -> bool:
    return device_count is None or int(device_count) <= 0


def missing_product(raw: dict[str, Any]) -> bool:
    return extract_product(raw) == "未标注产品"


def safe_filename(text: str, max_len: int = 48) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\s]+', "_", text).strip("_")
    return (cleaned or "unknown")[:max_len]


def sangfor_base_url() -> str:
    return (os.environ.get("SANGFOR_CUSTOMER_API_BASE") or DEFAULT_SANGFOR_BASE).rstrip("/")


def build_request_url(customer_name: str) -> str:
    return f"{sangfor_base_url()}?customerName={quote(customer_name)}"


def fetch_sangfor(client: httpx.Client, customer_name: str) -> dict[str, Any]:
    url = build_request_url(customer_name)
    try:
        resp = client.get(url)
        body: Any
        try:
            body = resp.json()
        except Exception:
            body = {"_raw_text": resp.text[:8000]}
        return {
            "lookup_name": customer_name,
            "request_url": url,
            "http_status": resp.status_code,
            "response": body,
            "found": isinstance(body, dict) and body.get("code") != -1,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "lookup_name": customer_name,
            "request_url": url,
            "http_status": None,
            "response": None,
            "found": False,
            "error": str(exc),
        }


def lookup_names(customer_name: str, raw: dict[str, Any]) -> list[str]:
    names: list[str] = []
    reg = resolve_registered_company_name(raw)
    for name in (reg, customer_name):
        n = (name or "").strip()
        if n and n not in names:
            names.append(n)
    return names or [customer_name]


def collect_cases(limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with SessionLocal() as db:
        std_rows = db.scalars(select(SalesCase).order_by(SalesCase.id)).all()
        for row in std_rows:
            raw = parse_raw_json(row.raw_json)
            ms = missing_scale(row.device_count)
            mp = missing_product(raw)
            if not ms and not mp:
                continue
            rows.append(
                {
                    "case_type": "standard",
                    "case_id": int(row.id),
                    "customer_name": row.customer_name,
                    "registered_company_name": resolve_registered_company_name(raw),
                    "device_count": row.device_count,
                    "product_display": extract_product(raw),
                    "missing_scale": ms,
                    "missing_product": mp,
                    "raw": raw,
                }
            )

        ns_rows = db.scalars(
            select(NonStandardSalesCase).where(NonStandardSalesCase.status == "active").order_by(
                NonStandardSalesCase.id
            )
        ).all()
        for row in ns_rows:
            raw = {
                **parse_raw_json(row.order_raw_json),
                **parse_raw_json(row.ai_raw_json),
            }
            ms = missing_scale(row.device_count)
            mp = missing_product(raw)
            if not ms and not mp:
                continue
            rows.append(
                {
                    "case_type": "nonstandard",
                    "case_id": int(row.id),
                    "customer_name": row.customer_name or row.customer_query,
                    "registered_company_name": resolve_registered_company_name(raw),
                    "device_count": row.device_count,
                    "product_display": extract_product(raw),
                    "missing_scale": ms,
                    "missing_product": mp,
                    "raw": raw,
                }
            )

    if limit is not None:
        rows = rows[:limit]
    return rows


def main() -> None:
    load_extra_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None, help="仅处理前 N 条（调试用）")
    parser.add_argument("--sleep", type=float, default=0.8, help="两次请求间隔秒数")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "output" / "sangfor_probe",
        help="输出根目录",
    )
    args = parser.parse_args()

    cases = collect_cases(limit=args.limit)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.output / stamp
    case_dir = out_dir / "cases"
    case_dir.mkdir(parents=True, exist_ok=True)

    index_rows: list[dict[str, Any]] = []
    print(f"待探测案例: {len(cases)} 条")
    print(f"深信服 API: {sangfor_base_url()}")
    print(f"输出目录: {out_dir}")

    with httpx.Client(timeout=30.0) as client:
        for idx, case in enumerate(cases, start=1):
            names = lookup_names(case["customer_name"], case["raw"])
            attempts: list[dict[str, Any]] = []
            found_attempt: dict[str, Any] | None = None

            for name in names:
                attempt = fetch_sangfor(client, name)
                attempts.append(attempt)
                if attempt.get("found"):
                    found_attempt = attempt
                    break
                if args.sleep > 0:
                    time.sleep(args.sleep)

            record = {
                "case_type": case["case_type"],
                "case_id": case["case_id"],
                "customer_name": case["customer_name"],
                "registered_company_name": case["registered_company_name"],
                "missing_scale": case["missing_scale"],
                "missing_product": case["missing_product"],
                "current_device_count": case["device_count"],
                "current_product_display": case["product_display"],
                "lookup_names": names,
                "attempts": attempts,
                "api_found": bool(found_attempt),
            }

            fname = f"{case['case_type']}_{case['case_id']}_{safe_filename(case['customer_name'])}.json"
            (case_dir / fname).write_text(
                json.dumps(record, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            first = attempts[0] if attempts else {}
            index_rows.append(
                {
                    "case_type": case["case_type"],
                    "case_id": case["case_id"],
                    "customer_name": case["customer_name"],
                    "registered_company_name": case["registered_company_name"],
                    "missing_scale": case["missing_scale"],
                    "missing_product": case["missing_product"],
                    "current_device_count": case["device_count"],
                    "current_product_display": case["product_display"],
                    "request_url": first.get("request_url", ""),
                    "http_status": first.get("http_status"),
                    "api_found": record["api_found"],
                    "response_code": (
                        (first.get("response") or {}).get("code")
                        if isinstance(first.get("response"), dict)
                        else None
                    ),
                    "response_msg": (
                        (first.get("response") or {}).get("msg")
                        if isinstance(first.get("response"), dict)
                        else first.get("error")
                    ),
                    "file": f"cases/{fname}",
                }
            )

            if idx % 20 == 0 or idx == len(cases):
                print(f"  进度 {idx}/{len(cases)}")

            if args.sleep > 0 and idx < len(cases):
                time.sleep(args.sleep)

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "database": settings.mysql_database,
        "sangfor_api_base": sangfor_base_url(),
        "total_cases": len(cases),
        "api_found_count": sum(1 for r in index_rows if r["api_found"]),
        "missing_scale_count": sum(1 for r in index_rows if r["missing_scale"]),
        "missing_product_count": sum(1 for r in index_rows if r["missing_product"]),
        "output_dir": str(out_dir),
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "index.json").write_text(
        json.dumps(index_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if index_rows:
        with (out_dir / "index.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(index_rows[0].keys()))
            writer.writeheader()
            writer.writerows(index_rows)

    print("\n完成")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
