"""仅重切附件（不写正文）：总部:089、新疆:019。用于线上正文已同步、附件仍缺页的场景。"""
from __future__ import annotations

import hashlib
import io
import sys
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402
from standalone_attachment_rules import find_pdf_cache_for_source, full_document_page_range  # noqa: E402

JOBS = [
    {
        "case_key": "总部:089",
        "source_file": "inbox/总部区/【政府·机关】中共中央党校中央直属机关分校.doc",
        "source_collection": "【政府·机关】中共中央党校中央直属机关分校",
    },
    {
        "case_key": "新疆:019",
        "source_file": "inbox/新疆区/商业/【案例-景区】泽普金胡杨森林公园.docx",
        "source_collection": "【案例-景区】泽普金胡杨森林公园.docx",
    },
]


def _extract_pages(pdf: Path, page_range: list[int]) -> bytes:
    reader = PdfReader(str(pdf))
    start, end = int(page_range[0]), int(page_range[1])
    writer = PdfWriter()
    for pn in range(start, end + 1):
        writer.add_page(reader.pages[pn - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def reslice_one(case_key: str, source_file: str, source_collection: str) -> dict:
    pdf = find_pdf_cache_for_source(source_file, source_collection)
    if not pdf:
        raise RuntimeError(f"{case_key} pdf_cache_miss: {source_file}")
    page_range = full_document_page_range(pdf)
    data = _extract_pages(pdf, page_range)
    sha = hashlib.sha256(data).hexdigest()
    pages = len(PdfReader(io.BytesIO(data)).pages)

    db = SessionLocal()
    row = db.execute(
        text(
            "SELECT attachment_key, segment_id FROM sales_cases WHERE case_key=:ck"
        ),
        {"ck": case_key},
    ).fetchone()
    if not row or not row[0]:
        db.close()
        raise RuntimeError(f"{case_key} missing attachment_key")
    attachment_key, segment_id = row[0], row[1]

    oss_path, storage_path = upload_pdf_bytes(
        data, f"{case_key.replace(':', '_')}.pdf"
    )
    now = datetime.now()
    db.execute(
        text(
            """
            UPDATE case_attachments
            SET oss_path=:oss, storage_path=:sp, file_size=:sz, sha256=:sha,
                page_start=:ps, page_end=:pe, updated_at=:at
            WHERE attachment_key=:key
            """
        ),
        {
            "oss": oss_path,
            "sp": storage_path,
            "sz": len(data),
            "sha": sha,
            "ps": page_range[0],
            "pe": page_range[1],
            "at": now,
            "key": attachment_key,
        },
    )
    if segment_id:
        db.execute(
            text(
                "UPDATE case_segments SET page_start=:ps, page_end=:pe WHERE id=:sid"
            ),
            {"ps": page_range[0], "pe": page_range[1], "sid": segment_id},
        )
    # raw_json.page_range
    raw_row = db.execute(
        text("SELECT raw_json FROM sales_cases WHERE case_key=:ck"),
        {"ck": case_key},
    ).fetchone()
    if raw_row and raw_row[0]:
        import json

        raw = json.loads(raw_row[0]) if isinstance(raw_row[0], str) else dict(raw_row[0])
        raw["page_range"] = page_range
        db.execute(
            text("UPDATE sales_cases SET raw_json=:rj, updated_at=:at WHERE case_key=:ck"),
            {
                "rj": json.dumps(raw, ensure_ascii=False),
                "at": now,
                "ck": case_key,
            },
        )
    db.commit()
    db.close()

    result = {
        "case_key": case_key,
        "attachment_key": attachment_key,
        "page_range": page_range,
        "pages": pages,
        "file_size": len(data),
        "sha256": sha,
        "oss_path": oss_path,
        "storage_path": storage_path,
    }
    print(result)
    return result


def main() -> None:
    results = []
    for job in JOBS:
        results.append(reslice_one(**job))
    out = Path(__file__).with_name("reslice_prod_result.json")
    import json

    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"done -> {out}")


if __name__ == "__main__":
    main()
