"""附件原生格式迁移清单：按源文件格式分类，排除 PDF 源（无需迁移）。"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_ROOT = Path(__file__).resolve().parents[3] / "dw_plan"
PLAN_SRC = PLAN_ROOT / "src"
SOURCE_ROOT = PLAN_ROOT / "source"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import CaseAttachment, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.attachment_migration import parse_raw_json  # noqa: E402
from sales_case_pipeline.attachment_slicer import (  # noqa: E402
    effective_attachment_target,
    is_standalone_case_source,
)
from sales_case_pipeline.source_resolver import resolve_source  # noqa: E402

OUT = ROOT / "output" / "attachment_migration"
WEDRIVE_ROOT = Path(
    r"D:\Users\User\My Document\WXWork\1688856813781545\WeDrive\深信服科技股份有限公司\无线MPP\26区域案例合集"
)

OFFICE_EXT = {".doc", ".docx", ".ppt", ".pptx"}
PDF_EXT = {".pdf"}


def infer_ext_from_text(path_or_name: str) -> str | None:
    if not path_or_name:
        return None
    low = path_or_name.lower().replace("\\", "/")
    for ext in (".docx", ".pptx", ".pdf", ".doc", ".ppt"):
        if low.endswith(ext):
            return ext
    return None


def classify_source_ext(case: dict, raw: dict) -> tuple[str, str, str]:
    """返回 (source_class, ext, origin)。"""
    target = effective_attachment_target(case) if case.get("source_file") or case.get("source_collection") else None
    source_file = (target or {}).get("source_file") or case.get("source_file") or raw.get("source_file") or ""
    collection = (target or {}).get("source_collection") or case.get("source_collection") or raw.get("source_collection") or ""

    resolved = None
    if source_file and collection:
        resolved = resolve_source(SOURCE_ROOT, source_file=source_file, source_collection=collection)

    if resolved and resolved.physical_path.is_file():
        ext = resolved.physical_path.suffix.lower()
        if ext in PDF_EXT:
            return "pdf_native", ext, resolved.origin
        if ext in OFFICE_EXT:
            return "office_native", ext, resolved.origin
        return "other_native", ext, resolved.origin

    ext = infer_ext_from_text(source_file) or infer_ext_from_text(collection)
    if ext in PDF_EXT:
        return "pdf_inferred", ext, "inferred"
    if ext in OFFICE_EXT:
        return "office_inferred", ext, "inferred"

    att = raw.get("attachment_source") or {}
    if isinstance(att, dict):
        ext2 = infer_ext_from_text(str(att.get("source_file") or ""))
        if ext2 in PDF_EXT:
            return "pdf_attachment_source", ext2, "attachment_source"
        if ext2 in OFFICE_EXT:
            return "office_attachment_source", ext2, "attachment_source"

    return "unknown", ext or "", "unknown"


def migration_target_format(ext: str) -> str:
    ext = (ext or "").lower()
    if ext == ".pdf":
        return "skip_pdf"
    if ext in (".ppt", ".pptx"):
        return "native_pptx"
    if ext in (".doc", ".docx"):
        return "native_docx"
    return "review"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    by_collection: dict[str, Counter] = defaultdict(Counter)
    by_class = Counter()

    with SessionLocal() as db:
        targets = list(db.scalars(select(SalesCase).order_by(SalesCase.case_key)))
        if args.limit > 0:
            targets = targets[: args.limit]

        for row in targets:
            raw = parse_raw_json(row.raw_json)
            case = {
                "case_key": row.case_key,
                "customer_name": row.customer_name,
                "region": row.region,
                "source_collection": row.source_collection,
                "source_file": raw.get("source_file"),
                "attachment_source": raw.get("attachment_source"),
            }
            source_class, ext, origin = classify_source_ext(case, raw)
            target_fmt = migration_target_format(ext)
            standalone = is_standalone_case_source(
                case.get("source_file") or raw.get("source_file"),
                row.customer_name,
            )
            att = None
            att_source_type = None
            if row.attachment_key:
                att = db.scalar(
                    select(CaseAttachment).where(CaseAttachment.attachment_key == row.attachment_key)
                )
                if att:
                    att_source_type = att.source_type
            migrate = target_fmt not in ("skip_pdf",) and source_class not in (
                "pdf_native",
                "pdf_inferred",
                "pdf_attachment_source",
            )
            item = {
                "case_key": row.case_key,
                "customer_name": row.customer_name,
                "source_collection": row.source_collection,
                "source_class": source_class,
                "source_ext": ext,
                "source_origin": origin,
                "standalone": standalone,
                "migration_target": target_fmt,
                "needs_native_migration": migrate,
                "attachment_key": row.attachment_key,
                "attachment_source_type": att_source_type,
                "page_range": raw.get("page_range") or (
                    [att.page_start, att.page_end]
                    if att and att.page_start and att.page_end
                    else None
                ),
                "current_mime": att.mime_type if att else None,
            }
            rows.append(item)
            by_class[source_class] += 1
            coll = (row.source_collection or "未知合集").strip()
            by_collection[coll][source_class] += 1

    needs = [r for r in rows if r["needs_native_migration"]]
    skip_pdf = [r for r in rows if not r["needs_native_migration"]]

    coll_stats: dict[str, dict] = defaultdict(
        lambda: {"total": 0, "pdf_skip": 0, "office_migrate": 0, "unknown": 0}
    )
    for r in rows:
        coll = (r["source_collection"] or "未知合集").strip()
        coll_stats[coll]["total"] += 1
        if r["needs_native_migration"]:
            if r["source_ext"] in (".doc", ".docx"):
                coll_stats[coll]["office_migrate"] += 1
            elif r["source_ext"] in (".ppt", ".pptx"):
                coll_stats[coll]["office_migrate"] += 1
            else:
                coll_stats[coll]["unknown"] += 1
        else:
            coll_stats[coll]["pdf_skip"] += 1

    pdf_only_collections = [
        name
        for name, st in coll_stats.items()
        if st["total"] >= 3 and st["pdf_skip"] == st["total"]
    ]

    report = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "source_root": str(SOURCE_ROOT),
        "total_cases": len(rows),
        "skip_pdf_or_native_pdf": len(skip_pdf),
        "needs_native_migration": len(needs),
        "reduction_pct": round(100 * len(skip_pdf) / max(len(rows), 1), 1),
        "pdf_only_collections": pdf_only_collections,
        "collection_stats": {
            k: v
            for k, v in sorted(coll_stats.items(), key=lambda x: -x[1]["total"])[:50]
        },
        "by_source_class": dict(by_class),
        "by_collection_top": {
            k: dict(v)
            for k, v in sorted(by_collection.items(), key=lambda x: -sum(x[1].values()))[:40]
        },
        "migration_queue": needs,
        "skip_queue_sample": skip_pdf[:30],
    }

    out_path = OUT / f"native_attachment_migration_inventory_{ts}.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"total={len(rows)} skip_pdf={len(skip_pdf)} "
        f"needs_migration={len(needs)} reduction={report['reduction_pct']}%"
    )
    print(f"by_class={dict(by_class)}")
    print(f"report -> {out_path}")


if __name__ == "__main__":
    main()
