"""总部能源案例集：去除 MinerU 文档编号前缀（1.10 / 1.31 等）并回写简介/需求。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_CASES = Path(__file__).resolve().parents[3] / "dw_plan" / "source" / "output" / "cases"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import (  # noqa: E402
    requirements_subsumed_by_background,
    sanitize_display_text,
    strip_mineru_image_pollution,
    strip_requirements_intro_pollution,
)
from case_fix_sync import apply_case_fix  # noqa: E402

SOURCE = "fix:zongbu_energy_index_prefix"
OUT = ROOT / "output" / "full_table_monitor"
CASE_KEYS = (
    "总部:001",
    "总部:003",
    "总部:006",
    "总部:010",
    "总部:013",
    "总部:014",
    "总部:015",
    "总部:016",
    "总部:052",
)
# case_index 与 MinerU 文档内小节编号不一致时的映射（如 总部:016 → **1.35**）
SECTION_OVERRIDES: dict[str, str] = {"总部:016": "35"}
DOC_INDEX_PREFIX = re.compile(r"^\d+\.\d+\s+")
SECTION_INDEX_PREFIX = re.compile(r"^[\u4e00-\u9fff，,、\s]{0,48}?\d+\.\d+\.?\s*")
REQ_START_RE = re.compile(
    r"^(?:为了方便|单位成立后|本次建设|响应智能|随着(?:集团|智慧)|华电四川公司办公|"
    r"此次无线|弱电建设|无线建设|无线网络覆盖|网络安全建设|运维体系建设|"
    r"无线巡检|无线车间|无线办公|越来越多的|为了更好地响应|考虑到现有|随着集团规模)"
)
SOL_START_RE = re.compile(
    r"^(?:针对(?:神华|数据中心|风电机组)|在办公大楼中|建设方式|针对新业务大楼|"
    r"在现有数据中心|在办公生产大楼)"
)
VALUE_START_RE = re.compile(
    r"^(?:移动化学习|集约化运维|办公效率|生产更灵活|办公更安全|机房管理|巡检更灵活|"
    r"\*\*方案价值|\d+、统一管理)"
)
FIELDS = ("project_scene", "requirements", "solution", "pain_points")


def find_plan_md(case_key: str) -> Path | None:
    if ":" not in case_key:
        return None
    region, idx_s = case_key.split(":", 1)
    try:
        idx = int(idx_s)
    except ValueError:
        return None
    for d in (PLAN_CASES / region / "md",):
        if not d.is_dir():
            continue
        hits = sorted(d.glob(f"{idx:03d}_*.md"))
        if hits:
            return hits[0]
    return None


def _doc_section_id(md_path: Path, case_key: str = "") -> str | None:
    if case_key in SECTION_OVERRIDES:
        return f"1.{SECTION_OVERRIDES[case_key]}"
    m = re.match(r"\d+_(\d+)", md_path.name)
    return f"1.{m.group(1)}" if m else None


def extract_structured_md(md_path: Path) -> dict[str, str]:
    """读取 plan md 顶部结构化段落（## 项目场景 / 用户痛点 / 解决方案 等）。"""
    md = md_path.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for heading, key in (
        ("## 项目场景", "project_scene"),
        ("## 用户痛点", "pain_points"),
        ("## 客户需求", "requirements"),
        ("## 解决方案", "solution"),
    ):
        m = re.search(rf"{re.escape(heading)}\s*\n+(.*?)(?=\n## |\n---|\Z)", md, re.S)
        if not m:
            continue
        paras = _paragraphs(m.group(1))
        body = "\n".join(paras).strip() if paras else m.group(1).strip()
        if body and body not in ("见原文", "—", "-"):
            out[key] = body
    return out


def _strip_title_line(block: str) -> str:
    lines = block.splitlines()
    out: list[str] = []
    skipped_title = False
    for line in lines:
        t = line.strip()
        if not t:
            if out:
                out.append("")
            continue
        if not skipped_title and re.fullmatch(r"\*\*[^*]+\*\*", t):
            skipped_title = True
            continue
        out.append(t)
    return "\n".join(out).strip()


def _paragraphs(block: str) -> list[str]:
    body = strip_mineru_image_pollution(_strip_title_line(block))
    body = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", body)
    parts: list[str] = []
    for para in re.split(r"\n+", body):
        t = re.sub(r"\s+", " ", para).strip()
        if not t or t.startswith("**更多"):
            continue
        parts.append(t)
    return parts


def extract_from_md(md_path: Path, case_key: str = "") -> tuple[str, str]:
    section_id = _doc_section_id(md_path, case_key)
    if not section_id:
        return "", ""
    md = md_path.read_text(encoding="utf-8")
    m = re.search(
        rf"\*\*{re.escape(section_id)}\*\*\s*\n+(.*?)(?=\n\*\*1\.\d+\*\*|\Z)",
        md,
        re.S,
    )
    if not m:
        return "", ""
    paras = _paragraphs(m.group(1))
    intro_parts: list[str] = []
    req_parts: list[str] = []
    phase = "intro"
    for p in paras:
        if phase == "intro" and REQ_START_RE.search(p):
            phase = "req"
        elif phase == "req" and SOL_START_RE.search(p):
            break
        elif phase == "req" and VALUE_START_RE.search(p):
            break
        if phase == "intro":
            intro_parts.append(p)
        else:
            req_parts.append(p)
    return "\n".join(intro_parts).strip(), "\n".join(req_parts).strip()


def strip_exact_company_prefix(text: str, company_name: str | None) -> str:
    body = (text or "").strip()
    if not body or not company_name:
        return body
    name = company_name.strip()
    doubled = re.compile(rf"^{re.escape(name)}\s+{re.escape(name)}")
    if doubled.search(body):
        return doubled.sub(name, body).strip()
    if body.startswith(name + " "):
        rest = body[len(name) :].strip()
        if (
            rest
            and len(rest) >= 12
            and not rest.startswith(name)
            and not re.match(r"^(?:成立于|创立于|是|（)", rest)
        ):
            return rest
    return body


def clean_scene(text: str | None, company_name: str | None) -> str:
    body = DOC_INDEX_PREFIX.sub("", (text or "").strip())
    body = strip_exact_company_prefix(body, company_name)
    body = sanitize_display_text(body, company_name)
    return body


def clean_requirements(
    text: str | None,
    scene: str,
    company_name: str | None,
    md_req: str,
) -> str:
    if md_req:
        body = sanitize_display_text(md_req, company_name)
    else:
        body = SECTION_INDEX_PREFIX.sub("", (text or "").strip())
        body = re.sub(r"^[^，,]{0,40}?(?:在[^，,]{2,20}体系下)?[——\-]\s*", "", body)
        body = strip_exact_company_prefix(body, company_name)
        body = strip_requirements_intro_pollution(body, scene, company_name)
        body = sanitize_display_text(body, company_name)
    if requirements_subsumed_by_background(body, scene, scene, company_name):
        return ""
    return body


def build_fields(row: SalesCase) -> dict[str, str]:
    name = row.customer_name or ""
    case_key = row.case_key or ""
    md_path = find_plan_md(case_key)
    structured = extract_structured_md(md_path) if md_path else {}
    md_intro, md_req = extract_from_md(md_path, case_key) if md_path else ("", "")

    scene = clean_scene(structured.get("project_scene") or md_intro or row.project_scene, name)
    req = clean_requirements(
        row.requirements,
        scene,
        name,
        structured.get("requirements") or md_req,
    )
    solution = sanitize_display_text(
        structured.get("solution") or row.solution or "",
        name,
    )
    pain_points = sanitize_display_text(
        structured.get("pain_points") or row.pain_points or "",
        name,
    )

    return {
        "project_scene": scene,
        "requirements": req,
        "solution": solution,
        "pain_points": pain_points,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    applied: list[str] = []
    with SessionLocal() as db:
        for case_key in CASE_KEYS:
            row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
            if not row:
                print("WARN missing", case_key)
                continue
            fields = build_fields(row)
            if args.dry_run:
                print(case_key, fields["project_scene"][:60])
                applied.append(case_key)
                continue
            apply_case_fix(
                db,
                case_key,
                fields,
                source=SOURCE,
                via_map={f: f"{SOURCE}:{f}" for f in FIELDS},
                verify=True,
            )
            applied.append(case_key)
        if args.dry_run:
            db.rollback()
        else:
            db.commit()

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"zongbu_energy_index_prefix_{'dry' if args.dry_run else 'applied'}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"cases": applied}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{'Would apply' if args.dry_run else 'Applied'} {len(applied)} cases: {', '.join(applied)}")


if __name__ == "__main__":
    main()
