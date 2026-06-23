"""独立案例源文件判定：文件名即客户名 / 行业子目录下单文件一案，附件应整份导出不切页。"""
from __future__ import annotations

import re
from pathlib import Path

PDF_CACHE = Path(r"D:\Codes\dw_plan\source\work\pdf_cache")

# WeDrive / inbox 下「一文件一案」目录（相对路径片段）
STANDALONE_DIR_MARKERS = (
    "/商业/",
    "/教育/",
    "/制造业/",
    "\\商业\\",
    "\\教育\\",
    "\\制造业\\",
)

_COMBO_SEP_RE = re.compile(r"[、,，;；]")


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _customer_core(customer: str) -> str:
    core = (customer or "").strip()
    for suffix in (
        "股份有限公司",
        "有限责任公司",
        "有限公司",
        "集团有限公司",
        "集团",
    ):
        if core.endswith(suffix):
            core = core[: -len(suffix)]
    return core.strip()


def is_combo_source_filename(source_file: str) -> bool:
    """源文件名含多家客户（如「吉林大学、吉林科技职业技术学院」）→ 不可整份切片。"""
    stem = Path(source_file.replace("\\", "/")).stem
    if not _COMBO_SEP_RE.search(stem):
        return False
    parts = [p.strip() for p in _COMBO_SEP_RE.split(stem) if len(p.strip()) >= 4]
    return len(parts) >= 2


_COLLECTION_STEM_RE = re.compile(r"案例集|合集|集锦|汇总|彩页|案例介绍举例")


def is_standalone_case_source(
    source_file: str | None,
    customer_name: str | None,
    *,
    source_collection: str | None = None,
) -> tuple[bool, str]:
    """返回 (是否独立案例文件, 判定依据)。"""
    sf = (source_file or "").strip()
    if not sf:
        return False, ""
    if is_combo_source_filename(sf):
        return False, "combo_filename"

    rel = sf.replace("\\", "/")
    low = rel.lower()
    stem = Path(rel).stem
    stem_n = _norm(stem)
    core = _norm(_customer_core(customer_name or ""))

    # 合集 ppt/pdf：按页切片，非独立文件
    if _COLLECTION_STEM_RE.search(stem) and not (len(core) >= 4 and core in stem_n):
        return False, "collection_compilation"

    for marker in STANDALONE_DIR_MARKERS:
        if marker.replace("\\", "/").lower() in low:
            return True, "standalone_folder"

    if len(core) >= 4 and core in stem_n:
        return True, "filename_match"

    if re.search(r"【案例[-—]", stem) and core and len(core) >= 4:
        if core[:4] in stem_n or (len(core) >= 6 and core[:6] in stem_n):
            return True, "filename_tagged_case"

    return False, ""


def find_pdf_cache_for_source(source_file: str, source_collection: str | None = None) -> Path | None:
    """按 source_file 文件名在 pdf_cache 定位转换后的全量 PDF。"""
    stem = Path(source_file.replace("\\", "/")).stem
    hits = sorted(PDF_CACHE.glob(f"{stem}*.pdf"))
    if hits:
        return hits[0]
    if source_collection:
        hits = sorted(PDF_CACHE.glob(f"{source_collection}*.pdf"))
        if hits:
            return hits[0]
    core = stem[: min(24, len(stem))]
    for p in PDF_CACHE.glob("*.pdf"):
        if core in p.stem:
            return p
    return None


def full_document_page_range(pdf_path: Path) -> list[int]:
    from pypdf import PdfReader

    total = len(PdfReader(str(pdf_path)).pages)
    return [1, total] if total > 0 else [1, 1]
