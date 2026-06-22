"""批量：MinerU 解析缺失案例四段正文（仅补缺失字段）。

流程：
1. 优先从合集 MinerU full.md 定位案例块；若无则可选上传单案例附件 PDF 到 MinerU
2. 按段落标题映射解析四段
3. 仅填充 DB/plan 中缺失或占位的字段

先 dry-run 查看 mapping_hits，确认后再 --apply。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

import requests
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
PLAN_ROOT = Path(__file__).resolve().parents[3] / "dw_plan"
PLAN_SRC = PLAN_ROOT / "src"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(PLAN_SRC))

from app.db.models import CaseAttachment, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import (  # noqa: E402
    is_foreign_customer_content,
    strip_other_org_pollution,
)
from app.services.mineru_section_mapping import (  # noqa: E402
    FIELD_LABELS,
    mapping_reference,
    parse_sections_from_chunk,
)
from app.services.mineru_value import (  # noqa: E402
    MINERU_ROOT,
    _content_list_path,
    _mineru_title_hints,
    locate_bounded_case_chunk,
)
from case_fix_sync import apply_case_fix  # noqa: E402
from mineru_case_reextract import reextract_case_fields  # noqa: E402
from sales_case_pipeline.case_dedup import is_placeholder_text  # noqa: E402

OUT = ROOT / "output" / "source_fidelity"
GUIDANCE_JSON = OUT / "manual_guidance_parsed.json"
WORK_DIR = PLAN_ROOT / "source" / "work" / "mineru_pdf_parse"
ATTACH_CACHE = WORK_DIR / "attachment_cache"
TEXT_FIELDS = ("project_scene", "requirements", "solution", "pain_points")
SOURCE_ROOT = Path(
    r"D:\Users\User\My Document\WXWork\1688856813781545\WeDrive\深信服科技股份有限公司\无线MPP\26区域案例合集"
)

for env_path in [PLAN_ROOT / "source/.env.local", PLAN_ROOT / ".env.local", ROOT / ".env"]:
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def field_filled(value: str | None) -> bool:
    text = (value or "").strip()
    return bool(text) and not is_placeholder_text(text)


def load_skip_keys() -> set[str]:
    keys = {
        "安徽:036",
        "华北:046",
        "华北:048",
        "总部:116",
        "浙江:030",
    }
    if GUIDANCE_JSON.is_file():
        for row in json.loads(GUIDANCE_JSON.read_text(encoding="utf-8")):
            key = str(row.get("case_key") or "").strip()
            note = str(row.get("备注") or "").strip()
            if key and note and "跳过" in note:
                keys.add(key)
    return keys


def resolve_attachment_pdf(row: SalesCase, db=None) -> Path | None:
    if not row.case_key or ":" not in row.case_key:
        return None
    region, idx_s = row.case_key.split(":", 1)
    try:
        idx = int(idx_s)
    except ValueError:
        return None
    name = f"{region}_{idx:03d}.pdf"
    for base in (
        PLAN_ROOT / "source" / "output" / "attachments" / region,
        PLAN_ROOT / "source" / "work" / "pdf_cache" / region,
        PLAN_ROOT / "source" / "work" / "pdf_cache",
        ATTACH_CACHE,
    ):
        hit = base / name
        if hit.is_file() and hit.stat().st_size > 0:
            return hit

    if db and row.attachment_key:
        att = db.scalar(
            select(CaseAttachment).where(CaseAttachment.attachment_key == row.attachment_key)
        )
        if att:
            ATTACH_CACHE.mkdir(parents=True, exist_ok=True)
            out = ATTACH_CACHE / name
            if att.file_data:
                out.write_bytes(att.file_data)
                return out
            url = (att.oss_path or "").strip()
            if url.startswith("http"):
                resp = requests.get(url, timeout=120)
                resp.raise_for_status()
                out.write_bytes(resp.content)
                return out
    return None


def trace_source_collection(row: SalesCase) -> dict:
    """在源案例合集目录中反查 docx/pdf 是否存在。"""
    collection = (row.source_collection or "").strip()
    customer = (row.customer_name or "").strip()
    hits: list[str] = []
    if SOURCE_ROOT.is_dir():
        for stem in {collection, customer, Path(collection).stem}:
            stem = (stem or "").strip()
            if len(stem) < 2:
                continue
            for path in SOURCE_ROOT.rglob("*"):
                if not path.is_file():
                    continue
                if stem in path.name or (customer and customer[:4] in path.name):
                    hits.append(str(path))
                    if len(hits) >= 5:
                        break
            if hits:
                break
    return {
        "source_collection": collection,
        "source_hits": hits[:5],
        "source_exists": bool(hits),
    }


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def load_cached_upload_text(case_key: str) -> str | None:
    if not case_key or ":" not in case_key:
        return None
    region, idx_s = case_key.split(":", 1)
    prefix = f"{region}_{idx_s}_"
    if not WORK_DIR.is_dir():
        return None
    for d in sorted(WORK_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not d.is_dir() or not d.name.startswith(prefix):
            continue
        full_md = d / "full.md"
        if full_md.is_file():
            return full_md.read_text(encoding="utf-8")
        for f in d.iterdir():
            if "content_list" in f.name and f.suffix == ".json" and "v2" not in f.name:
                raw = json.loads(f.read_text(encoding="utf-8"))
                texts = [str(b.get("text")) for b in raw if isinstance(b, dict) and b.get("text")]
                if texts:
                    return "\n".join(texts)
    return None


def upload_pdf_to_mineru(pdf_path: Path, case_key: str, customer_name: str) -> str | None:
    token = os.environ.get("MINERU_API_TOKEN", "").strip()
    base = os.environ.get("MINERU_API_BASE", "https://mineru.net/api/v4").rstrip("/")
    if not token:
        return None

    stem = re.sub(r"[^\w\-]+", "_", f"{case_key}_{customer_name}")[:80]
    payload = {
        "files": [{"name": f"{stem}.pdf", "data_id": stem}],
        "model_version": "pipeline",
        "enable_formula": True,
        "enable_table": True,
        "language": "ch",
    }
    resp = requests.post(f"{base}/file-urls/batch", headers=_headers(token), json=payload, timeout=120)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(data)
    batch_id = data["data"]["batch_id"]
    upload_url = data["data"]["file_urls"][0]
    put = requests.put(upload_url, data=pdf_path.read_bytes(), timeout=600)
    if put.status_code != 200:
        return None

    deadline = time.time() + 1800
    item = None
    while time.time() < deadline:
        poll = requests.get(
            f"{base}/extract-results/batch/{batch_id}",
            headers=_headers(token),
            timeout=120,
        ).json()
        results = poll.get("data", {}).get("extract_result") or []
        if results and all(r.get("state") in ("done", "failed") for r in results):
            item = results[0]
            break
        time.sleep(10)
    if not item or item.get("state") != "done":
        return None

    out_dir = WORK_DIR / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / "result.zip"
    urllib.request.urlretrieve(item["full_zip_url"], zip_path)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(out_dir)

    texts: list[str] = []
    for f in out_dir.iterdir():
        if "content_list" in f.name and f.suffix == ".json" and "v2" not in f.name:
            raw = json.loads(f.read_text(encoding="utf-8"))
            for block in raw:
                if isinstance(block, dict) and block.get("text"):
                    texts.append(str(block["text"]))
    if texts:
        return "\n".join(texts)
    full_md = out_dir / "full.md"
    if full_md.is_file():
        return full_md.read_text(encoding="utf-8")
    return None


def chunk_from_content_list(row: SalesCase) -> str:
    collection = (row.source_collection or "").strip()
    path = _content_list_path(collection)
    if not path:
        return ""
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return ""
    hints = _mineru_title_hints(row)
    pages: dict[int, list[str]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        idx = int(item.get("page_idx", 0))
        pages.setdefault(idx, []).append(text)

    for page_idx in sorted(pages):
        blob = "\n".join(pages[page_idx])
        for hint in hints:
            if hint and hint in blob:
                return blob
    short = (row.customer_name or "")[:4]
    if short:
        for page_idx in sorted(pages):
            blob = "\n".join(pages[page_idx])
            if short in blob:
                return blob
    return ""


def clean_extracted_field(field: str, text: str, customer: str) -> str:
    body = strip_other_org_pollution(text, customer)
    if not body or is_foreign_customer_content(body, customer):
        return ""
    if field == "solution" and len(body) < 20:
        return ""
    return body.strip()


def build_fill_payload(row: SalesCase, extracted: dict[str, str]) -> dict[str, str]:
    customer = row.customer_name or ""
    payload: dict[str, str] = {}
    for field in TEXT_FIELDS:
        if field_filled(getattr(row, field, None)):
            continue
        raw = (extracted.get(field) or "").strip()
        if not raw:
            continue
        cleaned = clean_extracted_field(field, raw, customer)
        if cleaned:
            payload[field] = cleaned
    return payload


def extract_for_case(row: SalesCase, *, allow_upload: bool, db=None) -> dict:
    collection = (row.source_collection or "").strip()
    result = {
        "case_key": row.case_key,
        "customer_name": row.customer_name,
        "source_collection": collection,
        "source": "",
        "source_trace": trace_source_collection(row),
        "attachment_pdf": "",
        "mapping_hits": [],
        "parse_method": "",
        "extracted_lengths": {},
        "payload_preview": {},
    }

    chunk = locate_bounded_case_chunk(row)
    if chunk:
        result["source"] = "mineru_full"
    else:
        chunk = chunk_from_content_list(row)
        if chunk:
            result["source"] = "mineru_content_list"

    if not chunk and allow_upload:
        chunk = load_cached_upload_text(row.case_key or "")
        if chunk:
            result["source"] = "mineru_upload_cached"
    if not chunk and allow_upload:
        pdf = resolve_attachment_pdf(row, db=db)
        if pdf:
            result["attachment_pdf"] = str(pdf)
            uploaded = upload_pdf_to_mineru(pdf, row.case_key, row.customer_name or "")
            if uploaded:
                chunk = uploaded
                result["source"] = "mineru_upload_pdf"

    if not chunk:
        legacy = reextract_case_fields(row)
        if legacy:
            result["source"] = "reextract_legacy"
            result["extracted_lengths"] = {k: len(v) for k, v in legacy.items()}
            result["payload_preview"] = {k: len(v) for k, v in build_fill_payload(row, legacy).items()}
            return result
        result["source"] = "not_found"
        return result

    sections, method, hits = parse_sections_from_chunk(chunk)
    result["parse_method"] = method
    result["mapping_hits"] = hits[:20]
    result["extracted_lengths"] = {FIELD_LABELS[k]: len(v) for k, v in sections.items() if v}
    payload = build_fill_payload(row, sections)
    result["payload_preview"] = {k: len(v) for k, v in payload.items()}
    result["_payload"] = payload
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--upload-pdf", action="store_true", help="合集 MinerU 未命中时上传附件 PDF")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--min-filled", type=int, default=4, help="仅处理有效块数低于此值的案例")
    parser.add_argument("--case-key", action="append", default=[], help="仅处理指定 case_key，可重复")
    parser.add_argument("--show-mapping", action="store_true", help="输出段落标题映射表并退出")
    args = parser.parse_args()

    if args.show_mapping:
        print(json.dumps(mapping_reference(), ensure_ascii=False, indent=2))
        return

    skip_keys = load_skip_keys()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)

    targets: list[SalesCase] = []
    with SessionLocal() as db:
        if args.case_key:
            for key in args.case_key:
                row = db.scalar(select(SalesCase).where(SalesCase.case_key == key))
                if row:
                    targets.append(row)
        else:
            for row in db.scalars(select(SalesCase).order_by(SalesCase.case_key)):
                if row.case_key in skip_keys:
                    continue
                count = sum(1 for f in TEXT_FIELDS if field_filled(getattr(row, f, None)))
                if count >= args.min_filled:
                    continue
                targets.append(row)
        if args.limit > 0:
            targets = targets[: args.limit]

        report_rows: list[dict] = []
        applied = 0
        for row in targets:
            item = extract_for_case(row, allow_upload=args.upload_pdf, db=db)
            payload = item.pop("_payload", {})
            report_rows.append(item)
            if args.apply and payload:
                apply_case_fix(
                    db,
                    row.case_key,
                    payload,
                    source="fix:mineru_batch_fill_missing",
                    via_map={k: "mineru_section_map" for k in payload},
                )
                applied += 1
        if args.apply and applied:
            db.commit()

    suffix = "applied" if args.apply else "dry"
    out = OUT / f"mineru_batch_fill_missing_{suffix}_{ts}.json"
    report = {
        "at": datetime.now().isoformat(timespec="seconds"),
        "mapping_reference": mapping_reference(),
        "apply": args.apply,
        "upload_pdf": args.upload_pdf,
        "min_filled": args.min_filled,
        "skipped_keys": sorted(skip_keys),
        "total_targets": len(report_rows),
        "would_apply": sum(1 for r in report_rows if r.get("payload_preview")),
        "applied": applied if args.apply else 0,
        "by_source": {},
        "rows": report_rows,
    }
    for r in report_rows:
        src = r.get("source") or "unknown"
        report["by_source"][src] = report["by_source"].get(src, 0) + 1
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"targets={len(report_rows)} would_apply={report['would_apply']} applied={report['applied']}")
    print(f"by_source={report['by_source']}")
    print(f"report -> {out}")


if __name__ == "__main__":
    main()
