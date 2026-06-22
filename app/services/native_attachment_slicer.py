"""按源格式原生切片（PPT 按 slide、Word 按页/整份），不转 PDF。"""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass
class NativeSliceResult:
    ok: bool
    output_path: Path | None
    mime_type: str
    source_type: str
    page_range: list[int]
    error: str | None = None


def _ascii_temp_copy(src: Path) -> Path:
    suffix = src.suffix.lower() or ".bin"
    tmp = Path(tempfile.gettempdir()) / f"dw_native_{hashlib.sha256(str(src).encode()).hexdigest()[:12]}{suffix}"
    if not tmp.is_file() or tmp.stat().st_mtime < src.stat().st_mtime:
        shutil.copy2(src, tmp)
    return tmp


def _short_mime(ext: str) -> str:
    ext = ext.lower()
    if ext == ".pptx":
        return "application/pptx"
    if ext == ".ppt":
        return "application/vnd.ms-powerpoint"
    if ext == ".docx":
        return "application/docx"
    if ext == ".doc":
        return "application/msword"
    return "application/octet-stream"


def _normalize_range(page_range: list[int] | None) -> tuple[int, int] | None:
    if not page_range or len(page_range) < 2:
        return None
    start, end = int(page_range[0]), int(page_range[1])
    if start < 1 or end < start:
        return None
    return start, end


def slice_pptx_slides(src: Path, out_path: Path, page_start: int, page_end: int) -> None:
    try:
        import win32com.client  # type: ignore
    except ImportError as exc:
        raise RuntimeError("win32com 不可用，无法原生切 PPT") from exc

    src_use = _ascii_temp_copy(src) if any(ord(c) > 127 for c in str(src)) else src
    out_path.parent.mkdir(parents=True, exist_ok=True)
    app = win32com.client.DispatchEx("PowerPoint.Application")
    src_deck = None
    new_deck = None
    try:
        src_deck = app.Presentations.Open(str(src_use.resolve()), WithWindow=False, ReadOnly=True)
        total = src_deck.Slides.Count
        s = max(1, page_start)
        e = min(total, max(page_start, page_end))
        new_deck = app.Presentations.Add()
        for i, idx in enumerate(range(s, e + 1)):
            src_deck.Slides(idx).Copy()
            if i == 0:
                new_deck.Slides.Paste(1)
            else:
                new_deck.Slides.Paste(new_deck.Slides.Count)
        fmt = 24 if out_path.suffix.lower() == ".pptx" else 24
        new_deck.SaveAs(str(out_path.resolve()), fmt)
    finally:
        if new_deck is not None:
            new_deck.Close()
        if src_deck is not None:
            src_deck.Close()
        app.Quit()


def slice_docx_pages(src: Path, out_path: Path, page_start: int, page_end: int) -> None:
    try:
        import win32com.client  # type: ignore
    except ImportError as exc:
        raise RuntimeError("win32com 不可用，无法原生切 Word") from exc

    src_use = _ascii_temp_copy(src) if any(ord(c) > 127 for c in str(src)) else src
    out_path.parent.mkdir(parents=True, exist_ok=True)
    app = win32com.client.DispatchEx("Word.Application")
    doc = None
    new_doc = None
    try:
        doc = app.Documents.Open(str(src_use.resolve()), ReadOnly=True)
        total = int(doc.ComputeStatistics(2))
        s = max(1, page_start)
        e = min(total, max(page_start, page_end))
        if s <= 1 and e >= total:
            doc.SaveAs2(str(out_path.resolve()), FileFormat=16)
            return
        new_doc = app.Documents.Add()
        for pg in range(s, e + 1):
            doc.GoTo(What=1, Which=1, Count=pg)
            start = doc.Bookmarks("\\page").Range.Start
            if pg < e:
                doc.GoTo(What=1, Which=1, Count=pg + 1)
                end = doc.Bookmarks("\\page").Range.Start - 1
            else:
                end = doc.Content.End
            doc.Range(Start=start, End=end).Copy()
            new_doc.Content.InsertAfter("")
            new_doc.Content.Paste()
        new_doc.SaveAs2(str(out_path.resolve()), FileFormat=16)
    finally:
        if new_doc is not None:
            new_doc.Close(False)
        if doc is not None:
            doc.Close(False)
        app.Quit()


def slice_docx_full_copy(src: Path, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out_path)


def slice_native(
    src: Path,
    out_path: Path,
    page_range: list[int] | None,
    *,
    standalone: bool = False,
) -> NativeSliceResult:
    ext = src.suffix.lower()
    rng = _normalize_range(page_range)
    if ext in (".ppt", ".pptx"):
        if not rng:
            return NativeSliceResult(False, None, "", "native_pptx", [], "page_range_missing")
        try:
            if out_path.suffix.lower() not in (".ppt", ".pptx"):
                out_path = out_path.with_suffix(".pptx")
            slice_pptx_slides(src, out_path, rng[0], rng[1])
            mime = _short_mime(out_path.suffix)
            return NativeSliceResult(True, out_path, mime, "native_pptx", [rng[0], rng[1]])
        except Exception as exc:  # noqa: BLE001
            return NativeSliceResult(False, None, "", "native_pptx", list(rng), str(exc))

    if ext in (".doc", ".docx"):
        try:
            if out_path.suffix.lower() not in (".doc", ".docx"):
                out_path = out_path.with_suffix(".docx")
            if standalone or not rng:
                slice_docx_full_copy(src, out_path)
                pr = rng or [1, 1]
            else:
                slice_docx_pages(src, out_path, rng[0], rng[1])
                pr = [rng[0], rng[1]]
            mime = _short_mime(out_path.suffix)
            return NativeSliceResult(True, out_path, mime, "native_docx", pr)
        except Exception as exc:  # noqa: BLE001
            return NativeSliceResult(False, None, "", "native_docx", list(rng or []), str(exc))

    if ext == ".pdf":
        return NativeSliceResult(False, None, "application/pdf", "pdf_skip", list(rng or []), "pdf_native_skip")

    return NativeSliceResult(False, None, "", "unknown", list(rng or []), f"unsupported_ext:{ext}")
