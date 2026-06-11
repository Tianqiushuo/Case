"""将 case_attachments 中已有 PDF 回写到 sales_cases.attachment_key。"""
from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.db.session import SessionLocal  # noqa: E402


def main() -> None:
    with SessionLocal() as db:
        rows = db.execute(
            text(
                """
                SELECT sc.id, sc.case_key, ca.attachment_key
                FROM sales_cases sc
                INNER JOIN case_attachments ca ON ca.attachment_key = CONCAT('att:', sc.case_key)
                WHERE sc.attachment_key IS NULL
                """
            )
        ).fetchall()
        for row in rows:
            db.execute(
                text("UPDATE sales_cases SET attachment_key = :ak WHERE id = :id"),
                {"ak": row.attachment_key, "id": row.id},
            )
        db.commit()
        print(f"linked={len(rows)}")


if __name__ == "__main__":
    main()
