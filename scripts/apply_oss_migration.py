"""执行 migrate_v6_oss_path.sql（幂等）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text

from app.config import settings
from app.db.session import SessionLocal
from sqlalchemy import create_engine


def main() -> None:
    engine = create_engine(settings.database_url)
    insp = inspect(engine)
    cols = {c["name"] for c in insp.get_columns("case_attachments")}
    db = SessionLocal()
    try:
        if "oss_path" not in cols:
            db.execute(
                text(
                    "ALTER TABLE case_attachments "
                    "ADD COLUMN oss_path VARCHAR(512) NULL COMMENT 'OSS完整URL' AFTER sha256"
                )
            )
            db.commit()
            print("added oss_path")
        else:
            print("oss_path exists")

        if "storage_path" not in cols:
            db.execute(
                text(
                    "ALTER TABLE case_attachments "
                    "ADD COLUMN storage_path VARCHAR(256) NULL COMMENT 'bucket/key' AFTER oss_path"
                )
            )
            db.commit()
            print("added storage_path")
        else:
            print("storage_path exists")

        # file_data 改可空（大表可能较慢，失败不阻断 OSS 回填）
        try:
            db.execute(
                text(
                    "ALTER TABLE case_attachments "
                    "MODIFY COLUMN file_data LONGBLOB NULL COMMENT '过渡期BLOB'"
                )
            )
            db.commit()
            print("file_data nullable OK")
        except Exception as exc:
            db.rollback()
            print(f"file_data modify skipped: {exc}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
