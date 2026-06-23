"""广西:017 华润万象城·南宁：从合集 PPT 切第26页上传 OSS 并挂 att:广西:017。"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from sqlalchemy import select, text

ROOT = Path(__file__).resolve().parents[1]
PLAN_SRC = ROOT.parents[1] / "dw_plan" / "src"
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "广西:017"
SOURCE = "fix:guangxi_017_att"
SOURCE_FILE = "inbox/广西区/广西部分案例（教育、医疗、金融）.pptx"
SOURCE_COLLECTION = "广西部分案例（教育、医疗、金融）"
PAGE_RANGE = [26, 26]
ATTACHMENT_KEY = "att:广西:017"

MINERU_DIR = Path(r"D:\Codes\dw_plan\source\work\mineru") / SOURCE_COLLECTION
PDF_CACHE = Path(r"D:\Codes\dw_plan\source\work\pdf_cache")

_OFFICE = (
    Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
    Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
)


def _find_origin_pptx() -> Path:
    hits = sorted(MINERU_DIR.glob("*_origin.pptx"))
    if not hits:
        raise FileNotFoundError(f"mineru origin pptx missing under {MINERU_DIR}")
    return hits[0]


def _ascii_copy(src: Path) -> Path:
    if not re.search(r"[^\x00-\x7f]", str(src)):
        return src
    tmp = Path(tempfile.gettempdir()) / f"gx017_{hashlib.sha256(str(src).encode()).hexdigest()[:10]}.pptx"
    shutil.copy2(src, tmp)
    return tmp


def _convert_pptx_to_pdf(pptx: Path, out_pdf: Path) -> Path:
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    if out_pdf.is_file():
        return out_pdf

    try:
        import win32com.client  # type: ignore

        app = win32com.client.Dispatch("PowerPoint.Application")
        app.Visible = 0
        deck = app.Presentations.Open(str(pptx.resolve()), WithWindow=False)
        deck.SaveAs(str(out_pdf.resolve()), 32)
        deck.Close()
        app.Quit()
        if out_pdf.is_file():
            return out_pdf
    except Exception:
        pass

    soffice = next((p for p in _OFFICE if p.is_file()), None)
    if not soffice:
        raise RuntimeError("需要 PowerPoint 或 LibreOffice 将 pptx 转为 pdf")
    src = _ascii_copy(pptx)
    out_dir = out_pdf.parent
    subprocess.run(
        [str(soffice), "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(src)],
        check=True,
        capture_output=True,
        timeout=300,
    )
    produced = out_dir / f"{src.stem}.pdf"
    if not produced.is_file():
        raise RuntimeError(f"LibreOffice 未生成 PDF: {produced}")
    if produced != out_pdf:
        if out_pdf.exists():
            out_pdf.unlink()
        produced.rename(out_pdf)
    return out_pdf


def _collection_pdf_cache_key() -> str:
    digest = hashlib.sha256(f"{SOURCE_COLLECTION}|{SOURCE_FILE}".encode()).hexdigest()[:16]
    safe = re.sub(r'[<>:"/\\|?*]', "_", SOURCE_COLLECTION)[:80]
    return f"{safe}_{digest}"


def resolve_full_pdf() -> Path:
    cached = PDF_CACHE / f"{_collection_pdf_cache_key()}.pdf"
    if cached.is_file():
        return cached
    PDF_CACHE.mkdir(parents=True, exist_ok=True)
    pptx = _find_origin_pptx()
    return _convert_pptx_to_pdf(pptx, cached)


def extract_pages(pdf: Path, page_range: list[int]) -> bytes:
    reader = PdfReader(str(pdf))
    start, end = int(page_range[0]), int(page_range[1])
    if start < 1 or end > len(reader.pages):
        raise ValueError(f"page_range [{start},{end}] out of bounds (pdf has {len(reader.pages)} pages)")
    writer = PdfWriter()
    for pn in range(start, end + 1):
        writer.add_page(reader.pages[pn - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def upsert_attachment(db, *, oss_path: str, storage_path: str, data: bytes, page_range: list[int], now: str) -> None:
    sha = hashlib.sha256(data).hexdigest()
    ps, pe = int(page_range[0]), int(page_range[1])
    existing = db.execute(
        text("SELECT attachment_key FROM case_attachments WHERE attachment_key=:key"),
        {"key": ATTACHMENT_KEY},
    ).first()
    if existing:
        db.execute(
            text(
                """
                UPDATE case_attachments
                SET mime_type='application/pdf', file_size=:sz, sha256=:sha, source_type='mineru_sliced',
                    page_start=:ps, page_end=:pe, oss_path=:oss, storage_path=:sp,
                    updated_at=:at
                WHERE attachment_key=:key
                """
            ),
            {
                "key": ATTACHMENT_KEY,
                "sz": len(data),
                "sha": sha,
                "ps": ps,
                "pe": pe,
                "oss": oss_path,
                "sp": storage_path,
                "at": datetime.fromisoformat(now),
            },
        )
    else:
        db.execute(
            text(
                """
                INSERT INTO case_attachments
                (attachment_key, mime_type, file_size, sha256, source_type, page_start, page_end,
                 oss_path, storage_path, created_at, updated_at)
                VALUES (:key, 'application/pdf', :sz, :sha, 'mineru_sliced', :ps, :pe, :oss, :sp, :at, :at)
                """
            ),
            {
                "key": ATTACHMENT_KEY,
                "sz": len(data),
                "sha": sha,
                "ps": ps,
                "pe": pe,
                "oss": oss_path,
                "sp": storage_path,
                "at": datetime.fromisoformat(now),
            },
        )


def main() -> None:
    now = datetime.now().isoformat(timespec="seconds")
    full_pdf = resolve_full_pdf()
    data = extract_pages(full_pdf, PAGE_RANGE)
    pages = len(PdfReader(io.BytesIO(data)).pages)
    print(f"source_pdf={full_pdf} page_range={PAGE_RANGE} sliced_pages={pages} bytes={len(data)}")

    oss_path, storage_path = upload_pdf_bytes(data, "广西_017.pdf")
    print(f"oss_path={oss_path}")
    print(f"storage_path={storage_path}")

    with SessionLocal() as db:
        row = db.scalar(select(SalesCase).where(SalesCase.case_key == CASE_KEY))
        if not row:
            raise SystemExit(f"{CASE_KEY} not found")

        upsert_attachment(
            db,
            oss_path=oss_path,
            storage_path=storage_path,
            data=data,
            page_range=PAGE_RANGE,
            now=now,
        )
        apply_case_fix(
            db,
            CASE_KEY,
            {
                "attachment_key": ATTACHMENT_KEY,
                "page_range": PAGE_RANGE,
            },
            source=SOURCE,
            via_map={
                "attachment_key": "attachment_reslice",
                "page_range": "attachment_reslice",
            },
        )
        seg_row = db.execute(
            text("SELECT segment_id FROM sales_cases WHERE case_key=:ck"),
            {"ck": CASE_KEY},
        ).fetchone()
        segment_id = int(seg_row[0]) if seg_row and seg_row[0] else None
        if segment_id:
            db.execute(
                text("UPDATE case_segments SET page_start=:ps, page_end=:pe WHERE id=:sid"),
                {"ps": PAGE_RANGE[0], "pe": PAGE_RANGE[1], "sid": segment_id},
            )
        db.commit()
        print(f"fixed {CASE_KEY} ({row.customer_name}) attachment_key={ATTACHMENT_KEY}")


if __name__ == "__main__":
    main()
