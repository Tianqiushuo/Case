"""指定区域附件强制重传 OSS（切片/页码修正后更新 oss_path）。"""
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
    parser.add_argument("--region", required=True, help="区域短名，如 西北")
    parser.add_argument("--attachment-key", action="append", help="仅重传指定 att:区域:序号")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    prefix = f"att:{args.region}:"
    db = SessionLocal()
    ok = err = 0
    try:
        rows = db.scalars(
            select(CaseAttachment).where(
                CaseAttachment.attachment_key.like(f"{prefix}%"),
                CaseAttachment.file_data.isnot(None),
            )
        ).all()
        if args.attachment_key:
            keys = set(args.attachment_key)
            rows = [r for r in rows if r.attachment_key in keys]
        print(f"region={args.region} attachments={len(rows)}")
        for row in rows:
            filename = f"{row.attachment_key.replace(':', '_')}.pdf"
            if args.dry_run:
                print(f"[dry-run] {row.attachment_key} ({row.file_size} bytes)")
                continue
            try:
                prev_oss = row.oss_path
                oss_path, storage_path = upload_pdf_bytes(bytes(row.file_data), filename)
                if prev_oss and prev_oss != oss_path:
                    print(f"NOTE superseded OSS (DB updated, object may remain on bucket): {prev_oss}")
                row.oss_path = oss_path
                row.storage_path = storage_path
                ok += 1
                print(f"OK {row.attachment_key} pages={row.page_start}-{row.page_end} -> {oss_path}")
            except Exception as exc:
                err += 1
                print(f"ERR {row.attachment_key}: {exc}")
        if not args.dry_run:
            db.commit()
    finally:
        db.close()
    print(f"done ok={ok} err={err}")


if __name__ == "__main__":
    main()
