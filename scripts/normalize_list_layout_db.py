"""全库案例四段正文列表结构规范化（编号分点换行）。"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.list_layout import detect_list_layout_issues, normalize_if_changed  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

OUT = ROOT / "output" / "case_quality_scan"
TEXT_FIELDS = ("project_scene", "requirements", "solution", "pain_points")
SOURCE = "fix:list_layout_normalize"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--case-key", action="append", default=[])
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)

    rows_report: list[dict] = []
    applied = 0
    field_changes: dict[str, int] = {f: 0 for f in TEXT_FIELDS}

    with SessionLocal() as db:
        if args.case_key:
            targets = [
                db.scalar(select(SalesCase).where(SalesCase.case_key == k))
                for k in args.case_key
            ]
            targets = [r for r in targets if r]
        else:
            targets = list(db.scalars(select(SalesCase).order_by(SalesCase.case_key)))
        if args.limit > 0:
            targets = targets[: args.limit]

        for row in targets:
            payload: dict[str, str] = {}
            field_detail: dict[str, dict] = {}
            for field in TEXT_FIELDS:
                raw = getattr(row, field, None) or ""
                normalized, changed, issues = normalize_if_changed(raw)
                if not changed:
                    continue
                payload[field] = normalized
                field_detail[field] = {
                    "issues": issues,
                    "before_len": len(str(raw).strip()),
                    "after_len": len(normalized),
                }
                field_changes[field] += 1

            item = {
                "case_key": row.case_key,
                "customer_name": row.customer_name,
                "fields": field_detail,
            }
            if payload:
                rows_report.append(item)
                if args.apply:
                    apply_case_fix(
                        db,
                        row.case_key,
                        payload,
                        source=SOURCE,
                        via_map={k: "list_layout_normalize" for k in payload},
                    )
                    applied += 1

        if args.apply and applied:
            db.commit()

    suffix = "applied" if args.apply else "dry"
    out_path = OUT / f"list_layout_normalize_{suffix}_{ts}.json"
    report = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "apply": args.apply,
        "total_scanned": len(targets),
        "cases_with_changes": len(rows_report),
        "applied": applied if args.apply else 0,
        "field_changes": field_changes,
        "rows": rows_report,
    }
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"scanned={len(targets)} changes={len(rows_report)} "
        f"applied={applied if args.apply else 0} field_changes={field_changes}"
    )
    print(f"report -> {out_path}")


if __name__ == "__main__":
    main()
