"""对仍为未标注（销量/产品）的案例：先调 FastGPT 工商 API 取标准注册名，再调深信服 getCustomerInfo。"""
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
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from backfill_sangfor_from_probe import backfill_case_file  # noqa: E402
from app.services.product_mapping_loader import load_model_to_affiliation_from_dir  # noqa: E402

from app.config import settings  # noqa: E402
from app.db.models import NonStandardSalesCase, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import resolve_registered_company_name  # noqa: E402
from app.services.case_mapper import extract_product  # noqa: E402
from sales_case_pipeline.enricher import _gongshang_lookup_candidates, _invalid_registered_name  # noqa: E402
from sales_case_pipeline.providers.fastgpt_company import (  # noqa: E402
    FastGPTCompanyProvider,
    extract_credit_code,
)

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


def build_sangfor_url(customer_name: str) -> str:
    return f"{sangfor_base_url()}?customerName={quote(customer_name)}"


def fetch_sangfor(client: httpx.Client, customer_name: str) -> dict[str, Any]:
    url = build_sangfor_url(customer_name)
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


def fetch_gongshang(
    fastgpt: FastGPTCompanyProvider,
    case_raw: dict[str, Any],
    customer_name: str,
) -> dict[str, Any]:
    attempts: list[dict[str, Any]] = []
    best: dict[str, Any] | None = None
    for lookup in _gongshang_lookup_candidates(case_raw, customer_name):
        try:
            result = fastgpt.resolve_full(lookup)
            reg = (result.registered_name or "").strip()
            detail = result.detail or {}
            credit = extract_credit_code(detail) if detail else None
            attempt = {
                "lookup_name": lookup,
                "registered_company_name": reg or None,
                "registered_company_credit_code": credit,
                "registered_company_detail": detail or None,
                "valid": not _invalid_registered_name(reg),
                "error": None,
            }
            attempts.append(attempt)
            if attempt["valid"] and best is None:
                best = attempt
        except Exception as exc:  # noqa: BLE001
            attempts.append(
                {
                    "lookup_name": lookup,
                    "registered_company_name": None,
                    "registered_company_credit_code": None,
                    "registered_company_detail": None,
                    "valid": False,
                    "error": str(exc),
                }
            )
    return {
        "attempts": attempts,
        "resolved_name": (best or {}).get("registered_company_name"),
        "resolved_credit_code": (best or {}).get("registered_company_credit_code"),
        "resolved_detail": (best or {}).get("registered_company_detail"),
        "gongshang_found": bool(best),
    }


def sangfor_lookup_names(
    customer_name: str,
    old_registered: str,
    gongshang_name: str | None,
) -> list[str]:
    names: list[str] = []
    for name in (gongshang_name, old_registered, customer_name):
        n = (name or "").strip()
        if n and not _invalid_registered_name(n) and n not in names:
            names.append(n)
    return names or [customer_name]


def collect_cases(limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with SessionLocal() as db:
        for row in db.scalars(select(SalesCase).order_by(SalesCase.id)).all():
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

        for row in db.scalars(
            select(NonStandardSalesCase)
            .where(NonStandardSalesCase.status == "active")
            .order_by(NonStandardSalesCase.id)
        ).all():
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


def case_key(case_type: str, case_id: int) -> tuple[str, int]:
    return case_type, int(case_id)


def load_done_keys(case_dir: Path) -> set[tuple[str, int]]:
    done: set[tuple[str, int]] = set()
    for path in case_dir.glob("*.json"):
        parts = path.stem.split("_", 2)
        if len(parts) >= 2 and parts[1].isdigit():
            done.add((parts[0], int(parts[1])))
    return done


def record_to_index_row(record: dict[str, Any], fname: str) -> dict[str, Any]:
    attempts = record.get("attempts") or []
    found_attempt = next((a for a in attempts if a.get("found")), None)
    first_sangfor = attempts[0] if attempts else {}
    ref = found_attempt or first_sangfor
    gongshang = record.get("gongshang") or {}
    return {
        "case_type": record["case_type"],
        "case_id": record["case_id"],
        "customer_name": record["customer_name"],
        "registered_company_name_before": record.get("registered_company_name_before"),
        "gongshang_found": gongshang.get("gongshang_found"),
        "registered_company_name_after": gongshang.get("resolved_name"),
        "missing_scale": record.get("missing_scale"),
        "missing_product": record.get("missing_product"),
        "sangfor_lookup_name": ref.get("lookup_name"),
        "request_url": ref.get("request_url", ""),
        "http_status": ref.get("http_status"),
        "api_found": record.get("api_found"),
        "response_code": (
            (ref.get("response") or {}).get("code")
            if isinstance(ref.get("response"), dict)
            else None
        ),
        "response_msg": (
            (ref.get("response") or {}).get("msg")
            if isinstance(ref.get("response"), dict)
            else ref.get("error")
        ),
        "file": f"cases/{fname}",
    }


def write_outputs(
    out_dir: Path,
    index_rows: list[dict[str, Any]],
    *,
    fastgpt: FastGPTCompanyProvider,
    total_cases: int,
) -> dict[str, Any]:
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "database": settings.mysql_database,
        "fastgpt_api_url": fastgpt.api_url,
        "sangfor_api_base": sangfor_base_url(),
        "total_cases": total_cases,
        "processed_cases": len(index_rows),
        "gongshang_found_count": sum(1 for r in index_rows if r.get("gongshang_found")),
        "api_found_count": sum(1 for r in index_rows if r.get("api_found")),
        "missing_scale_count": sum(1 for r in index_rows if r.get("missing_scale")),
        "missing_product_count": sum(1 for r in index_rows if r.get("missing_product")),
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
    return summary


def rebuild_index(out_dir: Path, *, fastgpt: FastGPTCompanyProvider, total_cases: int) -> dict[str, Any]:
    case_dir = out_dir / "cases"
    index_rows: list[dict[str, Any]] = []
    for path in sorted(case_dir.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        index_rows.append(record_to_index_row(record, path.name))
    index_rows.sort(key=lambda r: (r["case_type"], r["case_id"]))
    return write_outputs(out_dir, index_rows, fastgpt=fastgpt, total_cases=total_cases)


def main() -> None:
    load_extra_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=None, help="仅处理前 N 条（调试用）")
    parser.add_argument("--sleep", type=float, default=1.0, help="每条案例之间的间隔秒数")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "output" / "gongshang_sangfor_probe",
        help="输出根目录",
    )
    parser.add_argument(
        "--resume-dir",
        type=Path,
        default=None,
        help="续跑已有输出目录（跳过已写入 cases/*.json 的案例）",
    )
    parser.add_argument(
        "--rebuild-index-only",
        action="store_true",
        help="仅根据 cases/*.json 重建 index/summary，不调用 API",
    )
    parser.add_argument(
        "--no-live-backfill",
        action="store_true",
        help="探测完成后批量回写；默认每条探测后立即回写数据库",
    )
    args = parser.parse_args()
    live_backfill = not args.no_live_backfill

    fastgpt = FastGPTCompanyProvider.from_env()
    if not fastgpt:
        raise SystemExit("未配置 FASTGPT_API_URL / FASTGPT_API_KEY，无法调用工商 API")

    all_cases = collect_cases(limit=None)
    if args.resume_dir:
        out_dir = args.resume_dir.resolve()
        case_dir = out_dir / "cases"
        if not case_dir.is_dir():
            raise SystemExit(f"续跑目录不存在: {case_dir}")
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = args.output / stamp
        case_dir = out_dir / "cases"
        case_dir.mkdir(parents=True, exist_ok=True)

    done = load_done_keys(case_dir)
    cases = [
        c
        for c in all_cases
        if case_key(c["case_type"], c["case_id"]) not in done
    ]
    if args.limit is not None:
        cases = cases[: args.limit]

    if args.rebuild_index_only:
        summary = rebuild_index(out_dir, fastgpt=fastgpt, total_cases=len(all_cases))
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    index_rows = [
        record_to_index_row(
            json.loads(path.read_text(encoding="utf-8")),
            path.name,
        )
        for path in sorted(case_dir.glob("*.json"))
    ]
    print(f"总待补案例: {len(all_cases)} 条，已完成 {len(done)}，本次续跑 {len(cases)} 条")
    print(f"工商 API: {fastgpt.api_url} (chatId={fastgpt.chat_id})")
    print(f"深信服 API: {sangfor_base_url()}")
    print(f"输出目录: {out_dir}")
    print(f"实时回写: {'开启' if live_backfill else '关闭'}")

    model_map = load_model_to_affiliation_from_dir(ROOT / "data") if live_backfill else {}
    backfill_stats = {"updated": 0, "skipped": 0, "errors": 0, "pending_flushed": 0}

    def flush_backfill(db: Any, case_path: Path) -> None:
        try:
            _, changed = backfill_case_file(db, case_path, model_map=model_map)
            if changed:
                backfill_stats["updated"] += 1
                db.commit()
            else:
                backfill_stats["skipped"] += 1
        except Exception:
            backfill_stats["errors"] += 1
            db.rollback()

    with SessionLocal() as db, httpx.Client(timeout=30.0) as sangfor_client:
        if live_backfill:
            for path in sorted(case_dir.glob("*.json")):
                record = json.loads(path.read_text(encoding="utf-8"))
                if record.get("backfilled_to_db"):
                    continue
                before = backfill_stats["updated"]
                flush_backfill(db, path)
                if backfill_stats["updated"] > before:
                    backfill_stats["pending_flushed"] += 1
            if backfill_stats["pending_flushed"]:
                print(f"续跑前补回写: {backfill_stats['pending_flushed']} 条")

        for idx, case in enumerate(cases, start=1):
            gongshang = fetch_gongshang(fastgpt, case["raw"], case["customer_name"])
            if args.sleep > 0:
                time.sleep(args.sleep)

            names = sangfor_lookup_names(
                case["customer_name"],
                case["registered_company_name"],
                gongshang.get("resolved_name"),
            )
            sangfor_attempts: list[dict[str, Any]] = []
            found_attempt: dict[str, Any] | None = None
            for name in names:
                attempt = fetch_sangfor(sangfor_client, name)
                sangfor_attempts.append(attempt)
                if attempt.get("found"):
                    found_attempt = attempt
                    break
                if args.sleep > 0:
                    time.sleep(args.sleep)

            record = {
                "case_type": case["case_type"],
                "case_id": case["case_id"],
                "customer_name": case["customer_name"],
                "registered_company_name_before": case["registered_company_name"],
                "missing_scale": case["missing_scale"],
                "missing_product": case["missing_product"],
                "current_device_count": case["device_count"],
                "current_product_display": case["product_display"],
                "gongshang": gongshang,
                "sangfor_lookup_names": names,
                "attempts": sangfor_attempts,
                "api_found": bool(found_attempt),
                "gongshang_found": gongshang.get("gongshang_found"),
            }

            fname = f"{case['case_type']}_{case['case_id']}_{safe_filename(case['customer_name'])}.json"
            case_path = case_dir / fname
            case_path.write_text(
                json.dumps(record, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            if live_backfill:
                flush_backfill(db, case_path)

            index_rows.append(record_to_index_row(record, fname))
            write_outputs(out_dir, index_rows, fastgpt=fastgpt, total_cases=len(all_cases))

            if idx % 10 == 0 or idx == len(cases):
                hits = sum(1 for r in index_rows if r["api_found"])
                gs = sum(1 for r in index_rows if r["gongshang_found"])
                bf = backfill_stats["updated"]
                print(
                    f"  进度 {len(done) + idx}/{len(all_cases)}  "
                    f"本次 {idx}/{len(cases)}  工商 {gs}  CRM {hits}  回写 {bf}"
                )

            if args.sleep > 0 and idx < len(cases):
                time.sleep(args.sleep)

    summary = rebuild_index(out_dir, fastgpt=fastgpt, total_cases=len(all_cases))
    if live_backfill:
        summary["backfill"] = backfill_stats
    print("\n完成")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
