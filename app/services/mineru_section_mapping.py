"""MinerU 段落标题 → 案例四段字段映射与解析。"""
from __future__ import annotations

import re
from typing import Iterable

from app.services.ipsip_case_sections import parse_ipsip_sections

FIELD_LABELS = {
    "project_scene": "客户简介",
    "requirements": "客户需求",
    "solution": "方案介绍",
    "pain_points": "方案价值",
}

# 人工指引 + 完整案例反查归纳的标题映射（子串匹配，按优先级）
SECTION_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "project_scene",
        (
            "客户简介",
            "用户简介",
            "用户介绍",
            "背景介绍",
            "背景概述",
            "【背景介绍】",
            "【用户背景】",
            "【客户背景】",
            "用户背景",
            "客户背景",
            "项目背景",
            "建设背景",
            "建设范围",
            "【建设范围】",
        ),
    ),
    (
        "requirements",
        (
            "客户需求",
            "用户需求",
            "需求分析",
            "建设需求",
            "业务需求",
            "用户痛点",
            "【用户需求】",
            "【建设需求】",
            "【客户需求】",
        ),
    ),
    (
        "solution",
        (
            "解决方案",
            "方案设计",
            "建设方案",
            "部署方案",
            "建设内容",
            "【解决方案】",
            "【建设内容】",
            "方案拓扑",
        ),
    ),
    (
        "pain_points",
        (
            "方案价值",
            "价值收益",
            "方案效果",
            "方案亮点",
            "方案优势",
            "用户价值",
            "功能价值",
            "客户价值",
            "用户收益",
            "用户认可的价值",
            "【方案价值】",
            "核心价值",
            "收益",
            "安全保障",
            "广告效益",
        ),
    ),
)

SKIP_LINE_RE = re.compile(
    r"^(?:SUNDRAY|信锐技术|第\s*\d+\s*页|www\.|https?://)",
    re.I,
)
BOLD_TITLE_RE = re.compile(r"^\*{1,3}([^*]{2,40})\*{1,3}\s*$")
MD_TITLE_RE = re.compile(r"^#{1,4}\s+\*{0,2}([^*#]{2,40})\*{0,2}\s*$")
BRACKET_TITLE_RE = re.compile(r"^【([^】]{2,24})】\s*$")
BODY_LINE_RE = re.compile(r"^[\d一二三四五六七八九十]+[、.．)）]\s+|^[-•·]\s+")
NUMBERED_TITLE_LINE_RE = re.compile(
    r"^(\d+)[、.．]\s*([\u4e00-\u9fff]{2,24}?)[：:]\s*$",
)


def mapping_reference() -> list[dict]:
    """供人工核对的映射表。"""
    rows: list[dict] = []
    for field, titles in SECTION_RULES:
        rows.append(
            {
                "target_field": field,
                "target_label": FIELD_LABELS[field],
                "title_patterns": list(titles),
            }
        )
    return rows


def normalize_title(text: str) -> str:
    t = re.sub(r"\*+", "", (text or "")).strip()
    t = re.sub(r"^[#>\s]+", "", t)
    t = re.sub(r"[:：\s]+$", "", t)
    return t


def _compact_title(text: str) -> str:
    """OCR 断字：「用户 介」「解 方」→ 连续汉字便于子串匹配。"""
    return re.sub(r"[\s　]+", "", normalize_title(text))


def classify_section_title(title: str) -> str | None:
    t = normalize_title(title)
    compact = _compact_title(title)
    if not t or len(compact) < 2:
        return None
    if "需求" in compact and any(x in compact for x in ("方案价值", "价值收益", "方案效果")):
        return None
    for field, patterns in SECTION_RULES:
        for pat in patterns:
            pat_compact = re.sub(r"[\s　]+", "", pat)
            if pat in t or t == pat or pat_compact in compact or compact == pat_compact:
                return field
    if "需求" in compact and "方案" not in compact:
        return "requirements"
    if "简介" in compact or "背景" in compact or compact in ("用户介", "客户介"):
        return "project_scene"
    if compact in ("解方", "解决方案") or ("方案" in compact and "价值" not in compact and "需求" not in compact):
        return "solution"
    if "方案" in compact and any(x in compact for x in ("价值", "效果", "亮点", "优势", "收益")):
        return "pain_points"
    if compact in ("收益", "安全保障", "广告效益"):
        return "pain_points"
    if "方案" in compact or "解决" in compact:
        return "solution"
    return None


def extract_original_title_from_line(line: str) -> str | None:
    """识别 MinerU 行级标题，返回原始标题文本（不映射四段字段）。"""
    stripped = line.strip()
    if not stripped or SKIP_LINE_RE.match(stripped):
        return None
    num_match = NUMBERED_TITLE_LINE_RE.match(stripped)
    if num_match:
        return f"{num_match.group(1)}、{num_match.group(2).strip()}"
    for regex in (BOLD_TITLE_RE, MD_TITLE_RE, BRACKET_TITLE_RE):
        m = regex.match(stripped)
        if m:
            title = normalize_title(m.group(1))
            return title or None
    if BODY_LINE_RE.match(stripped):
        return None
    if len(stripped) <= 20 and not re.search(r"[，。；：、]", stripped):
        return normalize_title(stripped) or None
    return None


def parse_original_sections_from_chunk(chunk: str) -> list[dict[str, str]]:
    """按 MinerU 可见标题切分，保留原始标题，不映射四段模块名。"""
    sections: list[dict[str, str]] = []
    current_title: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_title, current_lines
        body = "\n".join(current_lines).strip()
        title = (current_title or "").strip()
        if title or body:
            sections.append({"title": title, "content": body})
        current_title = None
        current_lines = []

    for raw in (chunk or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            if current_lines:
                current_lines.append("")
            continue
        title = extract_original_title_from_line(line)
        if title:
            flush()
            current_title = title
            continue
        current_lines.append(line)

    flush()
    return [s for s in sections if s["title"] or s["content"]]


def _line_is_title(line: str) -> str | None:
    stripped = line.strip()
    if not stripped or BODY_LINE_RE.match(stripped):
        return None
    for regex in (BOLD_TITLE_RE, MD_TITLE_RE, BRACKET_TITLE_RE):
        m = regex.match(stripped)
        if m:
            return classify_section_title(m.group(1))
    if len(stripped) <= 20 and not re.search(r"[，。；：、]", stripped):
        return classify_section_title(stripped)
    return None


def parse_sections_line_based(text: str) -> tuple[dict[str, str], list[dict]]:
    """按行扫描标题切分，返回字段内容与命中标题日志。"""
    buckets: dict[str, list[str]] = {k: [] for k in FIELD_LABELS}
    hits: list[dict] = []
    current: str | None = None

    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or SKIP_LINE_RE.match(line.strip()):
            continue
        field = _line_is_title(line)
        if field:
            hits.append({"line": line.strip(), "mapped_to": field, "label": FIELD_LABELS[field]})
            current = field
            continue
        if current:
            buckets[current].append(line)

    out = {k: "\n".join(v).strip() for k, v in buckets.items()}
    return out, hits


def parse_sections_from_chunk(chunk: str) -> tuple[dict[str, str], str, list[dict]]:
    """优先 IPSIP/标准解析，不足时用行扫描补全。"""
    structured = parse_ipsip_sections(chunk)
    line_based, hits = parse_sections_line_based(chunk)
    method = "ipsip"
    out = {k: (structured.get(k) or "").strip() for k in FIELD_LABELS}
    if sum(1 for v in out.values() if v) < 2:
        method = "line_scan"
        for k, v in line_based.items():
            if v and not out.get(k):
                out[k] = v
    else:
        for k, v in line_based.items():
            if v and not out.get(k):
                out[k] = v
                hits.append({"line": f"[fallback]{k}", "mapped_to": k, "label": FIELD_LABELS[k]})
    return out, method, hits


def merge_nonempty(*parts: Iterable[str]) -> str:
    seen: set[str] = set()
    blocks: list[str] = []
    for part in parts:
        text = (part or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        blocks.append(text)
    return "\n\n".join(blocks)
