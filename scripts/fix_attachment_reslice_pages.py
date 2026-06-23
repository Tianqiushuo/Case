"""按 page_range 从 pdf_cache 重切案例附件并上传 OSS。"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pypdf import PdfReader, PdfWriter  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402

PDF_CACHE = Path(r"D:\Codes\dw_plan\source\work\pdf_cache")
OUT_DIR = ROOT / "output" / "attachment_scan"

# case_key -> (source_collection substring, page_range)
CASE_PAGES: dict[str, tuple[str, list[int]]] = {
    "重庆:034": ("重庆办案例集-原版", [46, 46]),
    "贵州:062": ("贵州办教育行业案例集", [39, 39]),
    "湖北:018": ("湖北案例集-1", [43, 44]),
    "湖北:024": ("湖北案例集-1", [56, 57]),
    "湖北:007": ("湖北案例集-1", [11, 12]),
    "浙江:013": ("拓普集团案例介绍", [1, 2]),
    "北京:002": ("北京区IPSIP案例集0213", [4, 4]),
    "东北:036": ("黑吉辽医疗案例", [3, 3]),
    "华北:018": ("信锐内蒙办高校行业案例集", [3, 3]),
    "四川:006": ("四川区制造业用户案例集", [9, 9]),
    "安徽:039": ("安徽教育案例", [8, 8]),
    "广西:011": ("广西部分案例", [15, 15]),
    "江苏:004": ("苏南办制造业案例集", [6, 6]),
    "江西:010": ("江西区案例集", [15, 15]),
    "河北:006": ("河北区医疗案例集", [9, 10]),
    "河南:078": ("案例汇总河南办-景区", [11, 13]),
    "湖南:020": ("湖南医疗案例", [3, 3]),
    "陕西:004": ("信锐陕西区案例集", [12, 12]),
    "山东:031": ("山东区域各行业案例集", [13, 13]),
    "西北:010": ("IPSIP案例集", [28, 28]),
    "云南:038": ("0-各行业案例介绍举例（云南办LZY）-2025(1)", [175, 175]),
    "云南:005": ("0-各行业案例介绍举例（云南办LZY）-2025(1)", [26, 28]),
    "云南:013": ("0-各行业案例介绍举例（云南办LZY）-2025(1)", [58, 60]),
    "河南:080": ("河南区医疗精美案例集2403", [5, 5]),
    "华北:046": ("山西普教案例集", [4, 5]),
    "华北:048": ("山西普教案例集", [8, 9]),
    "总部:116": ("教育局案例集-彩页版", [9, 9]),
    "总部:117": ("教育局案例集-彩页版", [10, 10]),
}


COLLECTION_ALIASES: dict[str, list[str]] = {
    "贵州办教育行业案例集": ["贵州办教育行业案例集", "贵州区域各行业案例集"],
    "拓普集团案例介绍": ["拓普集团案例介绍", "拓普集团", "宁波拓普"],
    "安徽教育案例": ["安徽教育案例", "安徽区域"],
    "江西区案例集": ["江西区案例集", "待更新】江西区案例集", "江西区"],
    "信锐陕西区案例集": ["信锐陕西区案例集", "陕西区案例集"],
    "案例汇总河南办-景区": ["案例汇总河南办-景区", "案例汇总河南办"],
    "0-各行业案例介绍举例（云南办LZY）-2025(1)": [
        "0-各行业案例介绍举例（云南办LZY）-2025(1)",
        "各行业案例介绍举例",
    ],
    "山东区域各行业案例集-2025": ["山东区域各行业案例集-2025", "山东区域各行业案例集"],
    "河南区医疗精美案例集2403": ["河南区医疗精美案例集2403", "医疗精美案例集2403"],
    "信锐内蒙办高校行业案例集": ["信锐内蒙办高校行业案例集", "内蒙办高校", "高校行业案例集"],
}


def find_pdf_cache(source_collection: str) -> Path | None:
    keys = COLLECTION_ALIASES.get(source_collection, [source_collection])
    for key in keys:
        hits = sorted(PDF_CACHE.glob(f"{key}*.pdf"))
        if hits:
            return hits[0]
    for key in keys:
        for p in PDF_CACHE.glob("*.pdf"):
            if key in p.stem:
                return p
    return None


def extract_pages(full_pdf: Path, page_range: list[int]) -> bytes:
    reader = PdfReader(str(full_pdf))
    start, end = int(page_range[0]), int(page_range[1] if len(page_range) > 1 else page_range[0])
    if start < 1 or end > len(reader.pages):
        raise ValueError(f"page_range [{start},{end}] out of bounds (pdf has {len(reader.pages)} pages)")
    writer = PdfWriter()
    for pn in range(start, end + 1):
        writer.add_page(reader.pages[pn - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def reslice_case(row: SalesCase, source_collection: str, page_range: list[int], *, dry_run: bool) -> dict:
    pdf = find_pdf_cache(source_collection)
    if not pdf:
        return {"case_key": row.case_key, "error": f"pdf_cache_miss:{source_collection}"}
    data = extract_pages(pdf, page_range)
    reader = PdfReader(io.BytesIO(data))
    change = {
        "case_key": row.case_key,
        "customer_name": row.customer_name,
        "source_pdf": str(pdf),
        "page_range": page_range,
        "pages_after": len(reader.pages),
        "size_after": len(data),
        "preview": (reader.pages[0].extract_text() or "")[:100].replace("\n", " "),
    }
    if dry_run:
        return change

    oss_path, storage_path = upload_pdf_bytes(data, f"{(row.case_key or 'case').replace(':', '_')}.pdf")
    sha = hashlib.sha256(data).hexdigest()
    db = SessionLocal()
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
            "pe": page_range[1] if len(page_range) > 1 else page_range[0],
            "at": datetime.now(),
            "key": row.attachment_key,
        },
    )
    db.commit()
    db.close()
    change["oss_path"] = oss_path
    return change


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--case-key", action="append", default=[])
    args = parser.parse_args()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    keys = set(args.case_key) or set(CASE_PAGES)
    applied: list[dict] = []
    db = SessionLocal()
    for case_key in sorted(keys):
        spec = CASE_PAGES.get(case_key)
        if not spec:
            continue
        collection, page_range = spec
        row = db.scalar(select(SalesCase).where(SalesCase.case_key == case_key))
        if not row:
            applied.append({"case_key": case_key, "error": "case_not_found"})
            continue
        try:
            applied.append(reslice_case(row, collection, page_range, dry_run=args.dry_run))
        except Exception as exc:
            applied.append({"case_key": case_key, "error": str(exc)})
    db.close()

    out = OUT_DIR / f"reslice_{'dry' if args.dry_run else 'applied'}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps(applied, ensure_ascii=False, indent=2), encoding="utf-8")
    mode = "dry-run" if args.dry_run else "applied"
    ok = [a for a in applied if not a.get("error")]
    print(f"[{mode}] resliced {len(ok)}/{len(applied)} -> {out}")
    for a in applied:
        if a.get("error"):
            print("ERR", a["case_key"], a["error"])
        else:
            print(a["case_key"], a.get("page_range"), a.get("preview", "")[:80])


if __name__ == "__main__":
    main()
