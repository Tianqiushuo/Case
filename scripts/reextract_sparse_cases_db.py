"""从 MinerU 正文批量回填解析不足/占位的案例字段，直接写 sales_cases。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCRIPTS = Path(__file__).resolve().parents[3] / "dw_plan" / "source" / "scripts"
PLAN_SRC = Path(__file__).resolve().parents[3] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PLAN_SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import (  # noqa: E402
    contains_see_original_reference,
    strip_see_original_references,
)
from case_section_extractor import (  # noqa: E402
    _extract_preamble,
    extract_business_sections,
    is_placeholder,
    is_section_shell,
)
from reextract_case_sections import reextract_case, resolve_body  # noqa: E402

GENERIC_SCENES = frozenset(
    {
        "无线网络覆盖与安全管理",
        "物联网/智慧场景建设",
        "机房+弱电间动环监控",
        "机房动环监控",
        "多分支机房及数据中心",
    }
)
_SECTION_TAIL_RE = re.compile(
    r"\s*(?:#{1,3}\s*)?(?:\*\*)?(?:客户需求|用户痛点|解决方案|方案介绍)(?:\*\*)?.*$",
    re.I,
)
_INTRO_MARKERS_RE = re.compile(
    r"成立于|始建于|创建于|创办于|前身是|是一所|位于|秉承|办学理念|教育愿景|校史|医院|简介",
)
_REQ_DEMAND_RE = re.compile(
    r"需要|要求|须(?:支持|实现|部署|具备)|应具备|需要实现|要实现|"
    r"支持.{0,12}(?:认证|覆盖|漫游|组网)|满足.{0,12}需求|痛点|挑战|瓶颈|难点|"
    r"问题[:：]|保障.{0,8}安全|认证|覆盖|漫游|识别|带宽|审计|准入|部署|组网|Wi-?Fi",
    re.I,
)


def parse_raw_json(raw) -> dict:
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


def row_to_case(row: SalesCase) -> dict:
    raw = parse_raw_json(row.raw_json)
    return {
        **raw,
        "customer_name": row.customer_name,
        "requirements": row.requirements or "",
        "solution": row.solution or "",
        "pain_points": row.pain_points or "",
        "project_scene": row.project_scene or "",
        "case_index": raw.get("case_index") or row.case_index,
    }


def is_generic_scene(scene: str | None) -> bool:
    s = (scene or "").strip()
    return not s or s in GENERIC_SCENES or len(s) < 16


def clean_scene_text(text: str) -> str:
    body = (text or "").strip()
    body = re.sub(r"!\[[^\]]*\]\([^)]+\)", " ", body)
    body = re.sub(r"^#+\s*", "", body, flags=re.M)
    body = re.sub(r"\*\*([^*]+)\*\*", r"\1", body)
    return re.sub(r"\s+", " ", body).strip()[:800]


def _strip_section_tail(text: str) -> str:
    return _SECTION_TAIL_RE.sub("", (text or "").strip()).strip()


def _normalize_for_compare(text: str) -> str:
    body = clean_scene_text(_strip_section_tail(text))
    body = re.sub(r"^#+\s*", "", body, flags=re.M)
    return re.sub(r"[，,、；;：:\s#]+", "", body)


def requirements_matches_scene(requirements: str, scene: str) -> bool:
    req = _normalize_for_compare(requirements)
    sc = _normalize_for_compare(scene)
    if len(sc) < 40 or not req:
        return False
    if req == sc:
        return True
    if sc.startswith(req) and len(req) >= 40:
        tail = sc[len(req) :]
        if not _REQ_DEMAND_RE.search(tail):
            return True
    if req.startswith(sc) and len(sc) >= 40:
        tail = req[len(sc) :]
        if len(tail) < 80 and not _REQ_DEMAND_RE.search(tail):
            return True
    if req.startswith(sc) or sc.startswith(req):
        overlap = min(len(req), len(sc))
        longer = max(len(req), len(sc))
        remainder = req[overlap:] if req.startswith(sc) else sc[overlap:]
        if overlap / longer >= 0.5 and (
            len(remainder) < 30 or not _REQ_DEMAND_RE.search(remainder)
        ):
            return True
    shorter, longer = (req, sc) if len(req) <= len(sc) else (sc, req)
    return shorter in longer and len(shorter) / max(len(longer), 1) >= 0.5


def looks_like_intro_not_requirements(text: str) -> bool:
    t = _strip_section_tail(text)
    if len(t) < 60:
        return False
    if _INTRO_MARKERS_RE.search(t) and not _REQ_DEMAND_RE.search(t):
        return True
    if re.search(r"始建于|创建于|创办于|前身", t) and not _REQ_DEMAND_RE.search(t):
        return True
    return False


def needs_reextract(row: SalesCase) -> bool:
    req = (row.requirements or "").strip()
    sol = (row.solution or "").strip()
    pain = (row.pain_points or "").strip()
    scene = (row.project_scene or "").strip()

    for value in (req, sol, pain, scene):
        if contains_see_original_reference(value):
            return True

    if is_placeholder(req) or is_placeholder(sol) or is_placeholder(pain):
        return True
    if looks_like_intro_not_requirements(req) or requirements_matches_scene(req, scene):
        return True
    if is_section_shell(req) or is_section_shell(pain):
        return True
    if len(sol) < 20 and (is_placeholder(sol) or is_section_shell(sol) or not sol):
        return True
    if pain in {"### **解决方案**", "**", "##"}:
        return True
    if is_generic_scene(scene) and len(sol) < 40 and not is_placeholder(req):
        return looks_like_intro_not_requirements(req)
    if looks_like_intro_not_requirements(req) and len(sol) < 20:
        return True
    return False


def promote_solution_from_fields(case: dict, updates: dict[str, str]) -> None:
    cur_sol = (updates.get("solution") if "solution" in updates else case.get("solution")) or ""
    if not is_placeholder(cur_sol) and len(cur_sol) >= 20:
        return
    for field in ("pain_points", "requirements"):
        text = (case.get(field) or "").strip()
        if len(text) < 40 or is_placeholder(text) or is_section_shell(text):
            continue
        if field == "requirements" and looks_like_intro_not_requirements(text):
            continue
        if not re.search(
            r"部署|控制器|AP|认证|组网|交换机|Wi-?Fi|监测|物联网|漫游|NAC|网关|平台|识别|网络|无线|智控|交换机",
            text,
            re.I,
        ):
            continue
        updates["solution"] = text[:1500]
        if field == "pain_points":
            updates["pain_points"] = ""
        return


def supplement_updates(case: dict, body: str, updates: dict[str, str]) -> None:
    sections = extract_business_sections(body)
    scene = updates.get("project_scene") or case.get("project_scene") or ""
    if is_generic_scene(scene):
        preamble = sections.get("project_scene") or _extract_preamble(body)
        if preamble and len(preamble) >= 40:
            updates["project_scene"] = clean_scene_text(preamble)

    cur_req = case.get("requirements") or ""
    if looks_like_intro_not_requirements(cur_req):
        if is_generic_scene(updates.get("project_scene") or case.get("project_scene")):
            updates["project_scene"] = clean_scene_text(cur_req)
        extracted_req = sections.get("requirements") or updates.get("requirements") or ""
        if extracted_req and not looks_like_intro_not_requirements(extracted_req):
            updates["requirements"] = extracted_req
        else:
            updates["requirements"] = ""

    if updates.get("project_scene"):
        updates["project_scene"] = clean_scene_text(updates["project_scene"])

    promote_solution_from_fields(case, updates)

    cur_scene = (updates.get("project_scene") or case.get("project_scene") or "").strip()
    effective_req = (
        updates.get("requirements") if "requirements" in updates else case.get("requirements") or ""
    ).strip()

    def _req_is_polluted(text: str) -> bool:
        t = (text or "").strip()
        if not t:
            return False
        return (
            looks_like_intro_not_requirements(t)
            or is_placeholder(t)
            or requirements_matches_scene(t, cur_scene)
            or bool(_SECTION_TAIL_RE.search(t) and len(_strip_section_tail(t)) < 40)
        )

    if _req_is_polluted(effective_req):
        extracted_req = (sections.get("requirements") or "").strip()
        if extracted_req and not _req_is_polluted(extracted_req):
            updates["requirements"] = extracted_req
        else:
            updates["requirements"] = ""


def _field_score(field: str, text: str) -> int:
    body = (text or "").strip()
    if not body or is_placeholder(body) or is_section_shell(body):
        return 0
    if field == "solution" and looks_like_intro_not_requirements(body):
        return max(0, len(body) // 4)
    return len(body)


def sanitize_updates(case: dict, updates: dict[str, str]) -> None:
    """避免 force 重抽用更差内容覆盖已有字段。"""
    for field in ("solution", "requirements", "project_scene", "pain_points"):
        if field not in updates:
            continue
        old = (case.get(field) or "").strip()
        new = (updates.get(field) or "").strip()
        if field == "pain_points" and not new and old and _field_score("solution", case.get("solution") or "") == 0:
            updates.pop(field)
            continue
        if _field_score(field, new) < _field_score(field, old):
            updates.pop(field)


def apply_updates_to_row(row: SalesCase, updates: dict[str, str], *, now: str) -> None:
    raw = parse_raw_json(row.raw_json)
    prov = raw.setdefault("field_provenance", {})
    for field in ("project_scene", "requirements", "solution", "pain_points"):
        if field not in updates:
            continue
        value = updates[field]
        if getattr(row, field) != value:
            setattr(row, field, value)
        raw[field] = value
        prov[field] = {"source": "extract:reextract_db", "value": value, "at": now}
    row.raw_json = raw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--case-id", type=int, action="append", default=[])
    parser.add_argument(
        "--promote-only",
        action="store_true",
        help="仅从 pain_points/requirements 提升 solution，不做 MinerU 重抽",
    )
    args = parser.parse_args()

    now = datetime.now().isoformat(timespec="seconds")
    report: list[dict] = []
    updated = 0
    scanned = 0

    with SessionLocal() as db:
        rows = list(db.scalars(select(SalesCase).order_by(SalesCase.id)).all())
        for row in rows:
            if args.case_id and int(row.id) not in args.case_id:
                continue
            case = row_to_case(row)
            if args.promote_only:
                if not is_placeholder(case.get("solution")) and len((case.get("solution") or "").strip()) >= 20:
                    continue
            elif not needs_reextract(row):
                continue
            scanned += 1
            if args.limit and scanned > args.limit:
                break

            region = (row.region or case.get("region") or "").replace("区", "")
            body = resolve_body(case, region)
            entry = {
                "case_id": int(row.id),
                "customer_name": row.customer_name,
                "status": "skip_no_body",
                "body_len": len(body),
            }

            if args.promote_only:
                updates: dict[str, str] = {}
                promote_solution_from_fields(case, updates)
                sanitize_updates(case, updates)
            else:
                if len(body) < 30:
                    report.append(entry)
                    continue
                updates = reextract_case(case, body, force=True)
                supplement_updates(case, body, updates)
                if is_placeholder(case.get("solution")) and "solution" not in updates:
                    promote_solution_from_fields(case, updates)
                sanitize_updates(case, updates)
            if not updates:
                entry["status"] = "no_change"
                report.append(entry)
                continue

            entry["status"] = "updated"
            entry["fields"] = list(updates.keys())
            entry["preview"] = {k: (v[:72] + "…" if len(v) > 72 else v) for k, v in updates.items()}
            report.append(entry)
            updated += 1

            for field in ("project_scene", "requirements", "solution", "pain_points"):
                if field not in updates:
                    continue
                updates[field] = strip_see_original_references(updates[field])
                if is_placeholder(updates[field]):
                    updates[field] = ""

            if not args.dry_run:
                apply_updates_to_row(row, updates, now=now)

        if not args.dry_run and updated:
            db.commit()

    out_dir = ROOT / "output" / "reextract_sparse"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    summary = {
        "dry_run": args.dry_run,
        "scanned": scanned,
        "updated": updated,
        "skipped_no_body": sum(1 for r in report if r.get("status") == "skip_no_body"),
    }
    (out_dir / f"report_{stamp}.json").write_text(
        json.dumps({"summary": summary, "rows": report}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
