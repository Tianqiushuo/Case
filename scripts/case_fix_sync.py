"""案例修复双写：DB + plan JSON 同步，并校验一致性。

所有 fix_*_db.py 脚本应在写库后调用 verify_json_db_match 或 apply_case_fix。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from sales_case_pipeline.case_dedup import find_case_json  # noqa: E402

CONTENT_FIELDS = (
    "project_scene",
    "requirements",
    "solution",
    "pain_points",
    "customer_name",
    "city",
    "province",
    "industry_detail",
    "industry_major",
    "industry_minor",
    "industry_prestige",
    "attachment_key",
    "page_range",
)


def normalize_field(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    else:
        text = str(value)
    text = text.replace("\r\n", "\n").strip()
    text = re.sub(r"\s+", "", text)
    text = text.replace("，", ",").replace("：", ":").replace("；", ";")
    return text


def fields_differ(left: Any, right: Any) -> bool:
    return normalize_field(left) != normalize_field(right)


def load_plan_case(case_key: str) -> dict[str, Any] | None:
    path = find_case_json(case_key)
    if not path or not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def db_row_as_compare_dict(row: SalesCase) -> dict[str, Any]:
    raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
    out: dict[str, Any] = {}
    for field in CONTENT_FIELDS:
        col = getattr(row, field, None) if hasattr(row, field) else None
        if col is not None and str(col).strip():
            out[field] = col
        else:
            out[field] = raw.get(field)
    return out


def plan_as_compare_dict(plan: dict[str, Any]) -> dict[str, Any]:
    return {field: plan.get(field) for field in CONTENT_FIELDS}


def diff_json_db(case_key: str, row: SalesCase | None = None, plan: dict | None = None) -> list[str]:
    """返回不一致字段名列表；空列表表示一致。"""
    if plan is None:
        plan = load_plan_case(case_key)
    if row is None:
        return ["__missing_db__"] if plan else ["__missing_json__", "__missing_db__"]
    if not plan:
        return ["__missing_json__"]
    db_map = db_row_as_compare_dict(row)
    plan_map = plan_as_compare_dict(plan)
    return [
        field
        for field in CONTENT_FIELDS
        if fields_differ(db_map.get(field), plan_map.get(field))
    ]


def write_db_fields(
    row: SalesCase,
    fields: dict[str, Any],
    *,
    source: str,
    via_map: dict[str, str] | None = None,
    now: str | None = None,
) -> None:
    """写 sales_cases 列 + raw_json + field_provenance。"""
    ts = now or datetime.now().isoformat(timespec="seconds")
    raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else dict(row.raw_json or {})
    prov = raw.setdefault("field_provenance", {})
    via_map = via_map or {}

    for field, value in fields.items():
        if hasattr(row, field):
            setattr(row, field, value)
        raw[field] = value
        prov[field] = {
            "source": source,
            "via": via_map.get(field, field),
            "at": ts,
        }

    row.raw_json = json.dumps(raw, ensure_ascii=False)
    row.updated_at = datetime.fromisoformat(ts)


def sync_plan_json(
    case_key: str,
    fields: dict[str, Any],
    *,
    source: str,
    via_map: dict[str, str] | None = None,
    now: str | None = None,
) -> Path | None:
    path = find_case_json(case_key)
    if not path or not path.is_file():
        return None
    ts = now or datetime.now().isoformat(timespec="seconds")
    plan = json.loads(path.read_text(encoding="utf-8"))
    prov = plan.setdefault("field_provenance", {})
    via_map = via_map or {}
    for field, value in fields.items():
        plan[field] = value
        prov[field] = {
            "source": source,
            "via": via_map.get(field, field),
            "at": ts,
        }
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def verify_json_db_match(
    case_key: str,
    db: Session,
    *,
    fields: tuple[str, ...] | None = None,
    raise_on_mismatch: bool = False,
) -> list[str]:
    row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
    plan = load_plan_case(case_key)
    all_mismatches = diff_json_db(case_key, row=row, plan=plan)
    if fields:
        all_mismatches = [f for f in all_mismatches if f in fields]
    if all_mismatches and raise_on_mismatch:
        raise RuntimeError(f"{case_key} JSON/DB 不一致: {', '.join(all_mismatches)}")
    return all_mismatches


def apply_case_fix(
    db: Session,
    case_key: str,
    fields: dict[str, Any],
    *,
    source: str,
    via_map: dict[str, str] | None = None,
    verify: bool = True,
) -> SalesCase:
    """标准修复：写 DB → 同步 JSON → 校验。"""
    now = datetime.now().isoformat(timespec="seconds")
    row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
    if not row:
        raise SystemExit(f"{case_key} not found in DB")

    write_db_fields(row, fields, source=source, via_map=via_map, now=now)
    db.flush()
    sync_plan_json(case_key, fields, source=source, via_map=via_map, now=now)

    if verify:
        mismatches = verify_json_db_match(case_key, db, fields=tuple(fields.keys()))
        if mismatches:
            raise RuntimeError(f"{case_key} 双写后仍不一致: {', '.join(mismatches)}")
    return row


def align_plan_json_from_db(
    db: Session,
    case_key: str,
    *,
    fields: tuple[str, ...] | None = None,
    source: str = "sync:db_to_json",
) -> Path | None:
    """将 DB 列值回写 plan JSON（用于 metadata 漂移，正文以 apply_case_fix 为准）。"""
    row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
    if not row:
        raise SystemExit(f"{case_key} not found in DB")
    db_map = db_row_as_compare_dict(row)
    use_fields = fields or CONTENT_FIELDS
    updates = {f: db_map[f] for f in use_fields if db_map.get(f) not in (None, "")}
    if not updates:
        return None
    return sync_plan_json(case_key, updates, source=source)


def align_db_from_plan_json(
    db: Session,
    case_key: str,
    *,
    fields: tuple[str, ...] | None = None,
    source: str = "sync:json_to_db",
) -> SalesCase:
    """将 plan JSON 回写 DB（批量 dedup 后补同步）。"""
    row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
    plan = load_plan_case(case_key)
    if not row or not plan:
        raise SystemExit(f"{case_key} missing row or plan json")
    use_fields = fields or CONTENT_FIELDS
    updates = {f: plan.get(f) for f in use_fields if plan.get(f) not in (None, "")}
    write_db_fields(row, updates, source=source)
    return row

def persist_plan_to_db(case_keys: list[str]) -> dict[str, int]:
    """将 plan JSON 落库（调用 dw_plan CaseRepository）。"""
    from sales_case_pipeline.db.case_repository import CaseRepository  # noqa: E402
    from sales_case_pipeline.db.session import get_session  # noqa: E402

    session = get_session()
    if session is None:
        raise SystemExit("MySQL 未配置，无法 persist")
    plans: list[dict] = []
    for key in case_keys:
        plan = load_plan_case(key)
        if plan:
            plans.append(plan)
    if not plans:
        return {"updated": 0, "inserted": 0}
    repo = CaseRepository(session)
    result = repo.persist_cases(plans)
    return {"updated": result.updated, "inserted": result.inserted}
