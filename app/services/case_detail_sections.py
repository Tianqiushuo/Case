"""从 raw_json / MinerU 按文档原始标题解析详情分段（不按四段模块名映射/回填标题）。"""
from __future__ import annotations

import json
import re
from typing import Any, Literal

from app.db.models import SalesCase
from app.services.mineru_section_mapping import (
    classify_section_title,
    parse_original_sections_from_chunk,
)
from app.services.mineru_value import locate_bounded_case_chunk

ModuleClass = Literal["intro", "need", "solution", "effect"]

# 历史四段分拣字段（仅作回退读取）
FIELD_ORDER = ("project_scene", "requirements", "solution", "pain_points")
FIELD_TO_MODULE: dict[str, ModuleClass] = {
    "project_scene": "intro",
    "requirements": "need",
    "solution": "solution",
    "pain_points": "effect",
}
MODULE_FROM_FIELD = FIELD_TO_MODULE

NUMBERED_TITLE_RE = re.compile(
    r"(?:^|\n)\s*(\d+)[、.．]\s*([\u4e00-\u9fff]{2,24}?)[：:]\s*",
    re.MULTILINE,
)
DESIGN_TITLE_RE = re.compile(
    r"(?:^|[。；;]\s*)([\u4e00-\u9fff]{2,18}设计)[：:]\s*",
)
BRACKET_TITLE_RE = re.compile(r"(?:^|\n)【([^】]{2,24})】\s*(?:\n|$)")
MD_HEADING_RE = re.compile(r"(?:^|\n)(#{1,4})\s+(.+?)(?:\n|$)")
BOLD_LINE_RE = re.compile(
    r"(?:^|\n)\*\*([^*\n]{2,40})\*\*\s*(?:\n|$)",
)


def _parse_raw_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def _slice_markers(text: str, markers: list[re.Match[str]]) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for i, match in enumerate(markers):
        start = match.end()
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        body = text[start:end].strip()
        if match.lastindex and match.lastindex >= 2:
            num, label = match.group(1), match.group(2)
            title = f"{num}、{label.strip()}"
        else:
            title = (match.group(1) or "").strip()
        if title or body:
            items.append((title, body))
    return items


def _split_numbered_titles(text: str) -> list[tuple[str, str]] | None:
    markers = list(NUMBERED_TITLE_RE.finditer(text))
    if not markers:
        return None
    if len(markers) == 1:
        match = markers[0]
        title = f"{match.group(1)}、{match.group(2).strip()}"
        body = text[match.end() :].strip()
        return [(title, body)] if body else None
    return _slice_markers(text, markers)


def _split_design_colon_titles(text: str) -> list[tuple[str, str]] | None:
    markers = list(DESIGN_TITLE_RE.finditer(text))
    if len(markers) < 2:
        return None
    return _slice_markers(text, markers)


def _split_bracket_titles(text: str) -> list[tuple[str, str]] | None:
    markers = list(BRACKET_TITLE_RE.finditer(text))
    if len(markers) < 2:
        if len(markers) == 1:
            match = markers[0]
            title = match.group(1).strip()
            body = text[match.end() :].strip()
            return [(title, body)] if body else None
        return None
    return _slice_markers(text, markers)


def _split_md_headings(text: str) -> list[tuple[str, str]] | None:
    markers = list(MD_HEADING_RE.finditer(text))
    if len(markers) < 2:
        if len(markers) == 1:
            match = markers[0]
            title = re.sub(r"\*+", "", match.group(2)).strip()
            body = text[match.end() :].strip()
            return [(title, body)] if body else None
        return None
    items: list[tuple[str, str]] = []
    for i, match in enumerate(markers):
        title = re.sub(r"\*+", "", match.group(2)).strip()
        start = match.end()
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        body = text[start:end].strip()
        if title or body:
            items.append((title, body))
    return items


def _split_bold_line_titles(text: str) -> list[tuple[str, str]] | None:
    markers = list(BOLD_LINE_RE.finditer(text))
    if len(markers) < 2:
        return None
    items: list[tuple[str, str]] = []
    for i, match in enumerate(markers):
        title = match.group(1).strip()
        start = match.end()
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        body = text[start:end].strip()
        if title and body:
            items.append((title, body))
    return items if len(items) >= 2 else None


def _extract_leading_intro(text: str) -> tuple[str, str]:
    trimmed = text.strip()
    if re.match(r"^\d+[、.．]", trimmed):
        return "", trimmed
    match = re.match(r"^([\s\S]{20,}?)(?<=[。！？!?])\s+(\d+[、.．][\s\S]*)$", trimmed)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", trimmed


def split_content_by_original_titles(text: str) -> list[tuple[str, str]]:
    """仅按文档内可见标题切分，不映射四段模块名。"""
    body = (text or "").strip()
    if not body:
        return []

    intro, rest = _extract_leading_intro(body)
    split_target = rest or body

    for splitter in (
        _split_md_headings,
        _split_bracket_titles,
        _split_numbered_titles,
        _split_design_colon_titles,
        _split_bold_line_titles,
    ):
        parts = splitter(split_target)
        if parts:
            sections: list[tuple[str, str]] = []
            if intro:
                sections.append(("", intro))
            sections.extend(parts)
            return sections

    if intro:
        return [("", intro)]

    return [("", body)]


def title_to_module_class(title: str, fallback: ModuleClass = "intro") -> ModuleClass:
    """仅用于样式/方案图，不参与标题生成。"""
    field = classify_section_title(title)
    if field and field in FIELD_TO_MODULE:
        return FIELD_TO_MODULE[field]
    return fallback


def _normalize_stored_sections(raw_sections: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in raw_sections:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        content = str(item.get("content") or item.get("body") or "").strip()
        module = str(item.get("module_class") or item.get("moduleClass") or "")
        if module not in FIELD_TO_MODULE.values():
            module = title_to_module_class(title)
        if not title and not content:
            continue
        out.append({"title": title, "content": content, "module_class": module})
    return out


def _field_text(raw: dict[str, Any], field: str, row: SalesCase | None) -> str:
    legacy = raw.get("legacy_sorted_fields")
    if isinstance(legacy, dict) and legacy.get(field) not in (None, ""):
        return str(legacy[field]).strip()
    raw_val = raw.get(field)
    if raw_val not in (None, ""):
        return str(raw_val).strip()
    if row is None:
        return ""
    from_row = {
        "project_scene": row.project_scene,
        "requirements": row.requirements,
        "solution": row.solution,
        "pain_points": row.pain_points,
    }.get(field)
    return str(from_row or "").strip()


def _sections_from_legacy_fields(
    raw: dict[str, Any],
    row: SalesCase | None = None,
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for field in FIELD_ORDER:
        text = _field_text(raw, field, row)
        if not text:
            continue
        fallback = FIELD_TO_MODULE[field]
        for title, content in split_content_by_original_titles(text):
            if not content.strip() and not title.strip():
                continue
            sections.append(
                {
                    "title": title.strip(),
                    "content": content.strip(),
                    "module_class": title_to_module_class(title, fallback),
                }
            )
    return sections


def _sections_from_mineru_row(row: SalesCase) -> list[dict[str, Any]]:
    chunk = locate_bounded_case_chunk(row)
    if not chunk or len(chunk.strip()) < 20:
        return []
    parsed = parse_original_sections_from_chunk(chunk)
    if len(parsed) < 1:
        return []
    if len(parsed) == 1 and not parsed[0]["title"] and len(parsed[0]["content"]) < 40:
        return []
    sections: list[dict[str, Any]] = []
    for item in parsed:
        title = item["title"].strip()
        content = item["content"].strip()
        if not title and not content:
            continue
        sections.append(
            {
                "title": title,
                "content": content,
                "module_class": title_to_module_class(title),
            }
        )
    return sections


def summary_text_from_sections(sections: list[dict[str, Any]], limit: int = 500) -> str:
    for item in sections:
        content = str(item.get("content") or "").strip()
        if content:
            return content[:limit]
    return ""


def search_blob_from_sections(sections: list[dict[str, Any]], limit: int = 60000) -> str:
    blocks: list[str] = []
    for item in sections:
        title = str(item.get("title") or "").strip()
        content = str(item.get("content") or "").strip()
        if not content and not title:
            continue
        blocks.append(f"{title}\n{content}".strip() if title else content)
    return "\n\n".join(blocks)[:limit]


def build_detail_sections_from_raw(row: SalesCase) -> list[dict[str, Any]]:
    raw = _parse_raw_json(row.raw_json)
    return build_detail_sections_from_case_data(raw, row)


def build_detail_sections_from_case_data(
    raw: dict[str, Any],
    row: SalesCase | None = None,
    *,
    force_rebuild: bool = False,
) -> list[dict[str, Any]]:
    if not force_rebuild:
        stored = raw.get("detail_sections")
        if (
            isinstance(stored, list)
            and stored
            and raw.get("content_format") == "original_sections"
        ):
            return _normalize_stored_sections(stored)

    if row is not None:
        mineru_sections = _sections_from_mineru_row(row)
        if mineru_sections:
            return mineru_sections

    return _sections_from_legacy_fields(raw, row)


def apply_original_sections_storage(
    case: dict[str, Any],
    sections: list[dict[str, Any]],
) -> dict[str, Any]:
    """将案例正文改为 original_sections 存储：detail_sections 为正文主结构。"""
    if not sections:
        return case

    if "legacy_sorted_fields" not in case:
        case["legacy_sorted_fields"] = {
            field: case.get(field) for field in FIELD_ORDER
        }

    case["detail_sections"] = [
        {
            "title": s["title"],
            "content": s["content"],
            "module_class": s.get("module_class") or title_to_module_class(s["title"]),
        }
        for s in sections
    ]
    case["content_format"] = "original_sections"

    # 列表摘要 + 全文检索索引（不再按四段分拣存正文）
    summary = summary_text_from_sections(case["detail_sections"])
    search_blob = search_blob_from_sections(case["detail_sections"])
    case["project_scene"] = summary
    case["requirements"] = search_blob
    case["solution"] = ""
    case["pain_points"] = ""
    return case


def attach_detail_sections_to_case_dict(case: dict[str, Any]) -> dict[str, Any]:
    """导入/落库前写入 detail_sections 并切换为 original_sections 存储。"""
    sections = build_detail_sections_from_case_data(case)
    if sections:
        apply_original_sections_storage(case, sections)
    return case


def sync_row_columns_from_original_sections(
    row: SalesCase,
    case: dict[str, Any],
) -> None:
    """同步 ORM 四列：摘要 + 检索 blob，不再存四段分拣正文。"""
    sections = case.get("detail_sections") or []
    row.project_scene = summary_text_from_sections(sections)
    row.requirements = search_blob_from_sections(sections)
    row.solution = ""
    row.pain_points = ""
