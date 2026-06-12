"""将 case_attachments.file_data 批量上传 OSS 并写入 oss_path。

用法（需先执行 sql/migrate_v6_oss_path.sql 并配置 OSS_UPLOAD_URL）:
  python scripts/backfill_attachments_to_oss.py [--limit 10] [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.db.models import CaseAttachment
from app.db.session import SessionLocal
from app.services.oss_client import upload_pdf_bytes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    db = SessionLocal()
    batch_size = max(1, args.batch_size)
    total_ok = 0
    total_err = 0

    while True:
        rows = db.scalars(
            select(CaseAttachment)
            .where(
                CaseAttachment.file_data.isnot(None),
                CaseAttachment.oss_path.is_(None),
            )
            .limit(batch_size if not args.limit else min(batch_size, args.limit - total_ok - total_err))
        ).all()
        if not rows:
            break
        if args.limit and total_ok + total_err >= args.limit:
            break

        print(f"本批 {len(rows)} 条（已完成 ok={total_ok} err={total_err}）")
        for row in rows:
            filename = f"{row.attachment_key.replace(':', '_')}.pdf"
            if args.dry_run:
                print(f"[dry-run] {row.attachment_key} ({row.file_size} bytes)")
                continue
            try:
                oss_path, storage_path = upload_pdf_bytes(bytes(row.file_data), filename)
                row.oss_path = oss_path
                row.storage_path = storage_path
                row.file_data = None
                total_ok += 1
                print(f"OK {row.attachment_key} -> {oss_path}")
            except Exception as exc:
                total_err += 1
                print(f"ERR {row.attachment_key}: {exc}")

        if not args.dry_run:
            db.commit()
        if args.limit:
            break

    print(f"done ok={total_ok} err={total_err}")
    db.close()


if __name__ == "__main__":
    main()
