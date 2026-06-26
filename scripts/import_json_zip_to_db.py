#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""将桌面 json.zip 解压目录中的案例 JSON 写入本地 case_archiving 库。

用法:
  python scripts/import_json_zip_to_db.py --dir "D:\\Users\\User\\Desktop\\json_extracted\\json" --dry-run
  python scripts/import_json_zip_to_db.py --dir "D:\\Users\\User\\Desktop\\json_extracted\\json" --apply
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
PLAN_SRC = ROOT.parents[1] / "dw_plan" / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_detail_sections import attach_detail_sections_to_case_dict  # noqa: E402
from sales_case_pipeline.db.case_repository import CaseRepository, make_case_key  # noqa: E402

SOURCE = "import:desktop_json_zip_20260612"


def load_cases(json_dir: Path) -> list[dict]:
    cases: list[dict] = []
    for path in sorted(json_dir.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if "case_index" not in case:
            raise SystemExit(f"{path.name} 缺少 case_index")
        case_key = case.get("case_key") or make_case_key(case.get("region"), int(case["case_index"]))
        case["case_key"] = case_key
        prov = case.setdefault("field_provenance", {})
        ts = datetime.now().isoformat(timespec="seconds")
        for field in ("project_scene", "requirements", "solution", "pain_points"):
            if field in case and case.get(field) not in (None, ""):
                prov[field] = {
                    "source": SOURCE,
                    "via": "json_zip_import",
                    "at": ts,
                }
        cases.append(attach_detail_sections_to_case_dict(case))
    cases.sort(key=lambda c: c["case_key"])
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description="Import desktop json.zip cases into local MySQL")
    parser.add_argument(
        "--dir",
        default=r"D:\Users\User\Desktop\json_extracted\json",
        help="解压后的 json 目录",
    )
    parser.add_argument("--dry-run", action="store_true", help="只匹配统计，不写库")
    parser.add_argument("--apply", action="store_true", help="写入本地数据库")
    args = parser.parse_args()

    json_dir = Path(args.dir)
    if not json_dir.is_dir():
        raise SystemExit(f"目录不存在: {json_dir}")

    cases = load_cases(json_dir)
    print(f"loaded {len(cases)} json files from {json_dir}")

    with SessionLocal() as db:
        missing: list[str] = []
        preview: list[tuple[str, str, bool, bool, bool, bool]] = []
        for case in cases:
            key = case["case_key"]
            row = db.scalar(select(SalesCase).where(SalesCase.case_key == key))
            if not row:
                missing.append(key)
            preview.append(
                (
                    key,
                    case.get("customer_name") or "",
                    bool((case.get("project_scene") or "").strip()),
                    bool((case.get("requirements") or "").strip()),
                    bool((case.get("solution") or "").strip()),
                    bool((case.get("pain_points") or "").strip()),
                )
            )

        for key, name, scene, req, sol, pp in preview:
            print(f"  {key}  {name[:28]:28s}  scene={int(scene)} req={int(req)} sol={int(sol)} pp={int(pp)}")

        if missing:
            print(f"\nWARNING: {len(missing)} case_key not in DB (will insert if --apply):")
            for key in missing:
                print(f"  - {key}")

        if args.dry_run or not args.apply:
            print("\ndry-run only, no DB changes")
            return

        repo = CaseRepository(db)
        result = repo.persist_cases(cases, commit=True)
        print(
            f"\ndone: inserted={result.inserted} updated={result.updated} "
            f"provenance_rows={result.provenance_rows}"
        )


if __name__ == "__main__":
    main()
