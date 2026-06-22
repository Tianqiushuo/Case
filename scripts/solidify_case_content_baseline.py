"""迁移前：将案例四段正文与附件指针固化到 raw_json（content_baseline + attachment_migration）。"""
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
from app.services.attachment_migration import (  # noqa: E402
    build_attachment_migration_state,
    build_content_baseline,
    parse_raw_json,
)

OUT = ROOT / "output" / "attachment_migration"
SOURCE = "solidify:pre_native_attachment_migration"


def solidify_row(row: SalesCase) -> dict:
    raw = parse_raw_json(row.raw_json)
    baseline = build_content_baseline(row)
    mig = build_attachment_migration_state(row, baseline_at=baseline["snapshot_at"])
    raw["content_baseline"] = baseline
    raw["attachment_migration"] = mig
    prov = raw.setdefault("field_provenance", {})
    ts = baseline["snapshot_at"]
    for key in ("content_baseline", "attachment_migration"):
        prov[key] = {"source": SOURCE, "via": key, "at": ts}
    return raw


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--case-key", action="append", default=[])
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    rows_out: list[dict] = []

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

        updated = 0
        for row in targets:
            before = parse_raw_json(row.raw_json)
            had_baseline = bool(before.get("content_baseline"))
            new_raw = solidify_row(row)
            item = {
                "case_key": row.case_key,
                "had_baseline": had_baseline,
                "legacy_attachment_key": new_raw["attachment_migration"]["legacy_attachment_key"],
                "content_fields": {
                    f: len(str(new_raw["content_baseline"].get(f) or ""))
                    for f in ("project_scene", "requirements", "solution", "pain_points")
                },
            }
            rows_out.append(item)
            if args.apply:
                row.raw_json = json.dumps(new_raw, ensure_ascii=False)
                updated += 1
        if args.apply and updated:
            db.commit()

    suffix = "applied" if args.apply else "dry"
    report_path = OUT / f"content_baseline_solidify_{suffix}_{ts}.json"
    report = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "apply": args.apply,
        "total": len(rows_out),
        "updated": updated if args.apply else 0,
        "rows": rows_out,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"total={len(rows_out)} updated={report['updated']} report -> {report_path}")


if __name__ == "__main__":
    main()
