"""按合集分批：原生 Office 切片 + MinerU QA → 更新 attachment_migration（不改四段正文）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_ROOT = Path(__file__).resolve().parents[3] / "dw_plan"
PLAN_SRC = PLAN_ROOT / "src"
SOURCE_ROOT = PLAN_ROOT / "source"
WORK_NATIVE = SOURCE_ROOT / "work" / "native_attachments"
OUT = ROOT / "output" / "attachment_migration"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import CaseAttachment, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.attachment_migration import (  # noqa: E402
    mark_native_qa_result,
    parse_raw_json,
)
from app.services.attachment_qa import qa_native_attachment  # noqa: E402
from app.services.native_attachment_slicer import slice_native  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402
from sales_case_pipeline.attachment_slicer import (  # noqa: E402
    effective_attachment_target,
    is_standalone_case_source,
    normalize_page_range,
)
from sales_case_pipeline.source_resolver import resolve_source  # noqa: E402

for env_path in [PLAN_ROOT / "source/.env.local", PLAN_ROOT / ".env.local", ROOT / ".env"]:
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def native_attachment_key(case_key: str) -> str:
    return f"att:{case_key}:native"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_inventory(path: Path | None) -> list[dict]:
    if path and path.is_file():
        inv_path = path
    else:
        hits = sorted(OUT.glob("native_attachment_migration_inventory_*.json"))
        if not hits:
            raise FileNotFoundError("未找到 inventory 报告，请先运行 inventory_native_attachment_migration.py")
        inv_path = hits[-1]
    data = json.loads(inv_path.read_text(encoding="utf-8"))
    return data.get("migration_queue") or [], inv_path


def upsert_native_attachment(
    db,
    *,
    attachment_key: str,
    file_bytes: bytes,
    mime_type: str,
    source_type: str,
    page_start: int | None,
    page_end: int | None,
    oss_path: str | None = None,
    storage_path: str | None = None,
) -> CaseAttachment:
    digest = sha256_bytes(file_bytes)
    row = db.scalar(select(CaseAttachment).where(CaseAttachment.attachment_key == attachment_key))
    if row:
        row.file_data = file_bytes
        row.file_size = len(file_bytes)
        row.sha256 = digest
        row.mime_type = mime_type
        row.source_type = source_type
        row.page_start = page_start
        row.page_end = page_end
        if oss_path:
            row.oss_path = oss_path
        if storage_path:
            row.storage_path = storage_path
        db.flush()
        return row
    row = CaseAttachment(
        attachment_key=attachment_key,
        mime_type=mime_type,
        file_data=file_bytes,
        file_size=len(file_bytes),
        sha256=digest,
        source_type=source_type,
        page_start=page_start,
        page_end=page_end,
        oss_path=oss_path,
        storage_path=storage_path,
    )
    db.add(row)
    db.flush()
    return row


def resolve_case_source(row: SalesCase, raw: dict) -> tuple[Path | None, dict | None, str | None]:
    case = {
        "case_key": row.case_key,
        "customer_name": row.customer_name,
        "source_collection": row.source_collection,
        "source_file": raw.get("source_file"),
        "page_range": raw.get("page_range"),
        "attachment_source": raw.get("attachment_source"),
        "attachment_status": raw.get("attachment_status"),
    }
    target = effective_attachment_target(case)
    if not target:
        return None, None, "attachment_target_unresolved"
    resolved = resolve_source(
        SOURCE_ROOT,
        source_file=target["source_file"],
        source_collection=target["source_collection"],
    )
    if not resolved or not resolved.physical_path.is_file():
        return None, target, "source_not_found"
    return resolved.physical_path, target, None


def process_one(
    db,
    item: dict,
    *,
    apply: bool,
    skip_qa: bool,
    threshold: float,
    force: bool = False,
) -> dict:
    case_key = item["case_key"]
    row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
    if not row:
        return {"case_key": case_key, "status": "skip", "reason": "case_not_in_db"}

    raw = parse_raw_json(row.raw_json)
    mig = raw.get("attachment_migration") or {}
    if mig.get("native_qa_passed") and mig.get("display_mode") == "native":
        return {"case_key": case_key, "status": "skip", "reason": "already_native"}
    if mig.get("native_qa_at") and not force and not skip_qa:
        return {"case_key": case_key, "status": "skip", "reason": "already_processed"}

    baseline = raw.get("content_baseline") or {}
    if not baseline:
        baseline = {
            f: getattr(row, f, None) or raw.get(f)
            for f in ("project_scene", "requirements", "solution", "pain_points")
        }

    src_path, target, err = resolve_case_source(row, raw)
    if err or not src_path:
        return {"case_key": case_key, "status": "fail", "stage": "resolve", "error": err}

    page_range = normalize_page_range(
        item.get("page_range") or target.get("page_range") or baseline.get("page_range")
    )
    standalone = is_standalone_case_source(
        target.get("source_file"),
        row.customer_name,
    )
    ext = src_path.suffix.lower()
    region = row.region or case_key.split(":", 1)[0]
    idx = case_key.split(":", 1)[1] if ":" in case_key else "000"
    out_dir = WORK_NATIVE / region
    out_path = out_dir / f"{region}_{idx}{ext}"

    slice_result = slice_native(
        src_path,
        out_path,
        page_range,
        standalone=standalone,
    )
    if not slice_result.ok or not slice_result.output_path:
        return {
            "case_key": case_key,
            "status": "fail",
            "stage": "slice",
            "error": slice_result.error,
            "page_range": page_range,
        }

    qa_result: dict = {"skipped": True}
    if not skip_qa:
        qa_result = qa_native_attachment(
            slice_result.output_path,
            case_key,
            row.customer_name or "",
            baseline,
            threshold=threshold,
        )
        qa_result.pop("parsed", None)

    passed = bool(qa_result.get("passed")) if not skip_qa else False
    overall = float(qa_result.get("overall") or 0.0)

    result = {
        "case_key": case_key,
        "customer_name": row.customer_name,
        "collection": row.source_collection,
        "status": "ok" if (skip_qa or qa_result.get("ok")) else "fail",
        "stage": "qa" if not skip_qa and not qa_result.get("ok") else "done",
        "slice_path": str(slice_result.output_path),
        "source_type": slice_result.source_type,
        "page_range": slice_result.page_range,
        "qa": qa_result,
        "display_mode": "native" if passed else "legacy",
    }

    if not apply:
        return result

    nat_key = native_attachment_key(case_key)
    file_bytes = slice_result.output_path.read_bytes()
    oss_path = None
    storage_path = None
    try:
        fname = slice_result.output_path.name
        oss_path, storage_path = upload_pdf_bytes(
            file_bytes,
            fname,
            folder_prefix="agent/case_native",
        )
    except Exception as exc:  # noqa: BLE001
        result["oss_error"] = str(exc)

    ps = slice_result.page_range[0] if len(slice_result.page_range) >= 1 else None
    pe = slice_result.page_range[1] if len(slice_result.page_range) >= 2 else None
    upsert_native_attachment(
        db,
        attachment_key=nat_key,
        file_bytes=file_bytes,
        mime_type=slice_result.mime_type,
        source_type=slice_result.source_type,
        page_start=ps,
        page_end=pe,
        oss_path=oss_path,
        storage_path=storage_path,
    )

    if not skip_qa:
        raw = mark_native_qa_result(
            raw,
            native_attachment_key=nat_key,
            native_mime_type=slice_result.mime_type,
            score=overall,
            passed=passed,
            threshold=threshold,
        )
    else:
        mig = dict(raw.get("attachment_migration") or {})
        mig["native_attachment_key"] = nat_key
        mig["native_mime_type"] = slice_result.mime_type
        mig["native_slice_at"] = datetime.now().isoformat(timespec="seconds")
        raw["attachment_migration"] = mig

    row.raw_json = raw
    db.flush()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=None)
    parser.add_argument("--collection", action="append", default=[], help="合集名，可重复")
    parser.add_argument("--case-key", action="append", default=[])
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--skip-qa", action="store_true", help="仅切片，不调 MinerU")
    parser.add_argument("--force", action="store_true", help="重跑已有 native_qa_at 的案例")
    parser.add_argument("--threshold", type=float, default=0.9)
    args = parser.parse_args()

    queue, inv_path = load_inventory(args.inventory)
    if args.collection:
        cols = {c.strip() for c in args.collection}
        queue = [q for q in queue if (q.get("source_collection") or "").strip() in cols]
    if args.case_key:
        keys = {k.strip() for k in args.case_key}
        queue = [q for q in queue if q.get("case_key") in keys]
    if args.limit > 0:
        queue = queue[: args.limit]

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / f"native_migration_batch_{ts}.json"
    results: list[dict] = []

    print(f"inventory={inv_path.name} queue={len(queue)} apply={args.apply} skip_qa={args.skip_qa}")

    with SessionLocal() as db:
        for i, item in enumerate(queue, 1):
            print(f"[{i}/{len(queue)}] {item.get('case_key')} ...", flush=True)
            try:
                r = process_one(
                    db,
                    item,
                    apply=args.apply,
                    skip_qa=args.skip_qa,
                    threshold=args.threshold,
                    force=args.force,
                )
            except Exception as exc:  # noqa: BLE001
                r = {"case_key": item.get("case_key"), "status": "fail", "stage": "exception", "error": str(exc)}
            results.append(r)
            if args.apply:
                try:
                    db.commit()
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    r["status"] = "fail"
                    r["stage"] = "commit"
                    r["error"] = str(exc)
                    results[-1] = r
            print(f"  -> {r.get('status')} {r.get('stage', '')} {r.get('display_mode', '')}")

    passed = sum(1 for r in results if r.get("display_mode") == "native")
    failed = sum(1 for r in results if r.get("status") == "fail")
    skipped = sum(1 for r in results if r.get("status") == "skip")

    summary = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "inventory": str(inv_path),
        "collection_filter": args.collection,
        "total": len(results),
        "passed_native": passed,
        "failed": failed,
        "skipped": skipped,
        "apply": args.apply,
        "skip_qa": args.skip_qa,
        "results": results,
    }
    report_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"done total={len(results)} native={passed} fail={failed} skip={skipped}")
    print(f"report -> {report_path}")


if __name__ == "__main__":
    main()
