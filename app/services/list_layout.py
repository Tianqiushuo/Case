"""案例正文列表结构检测与规范化（编号分点换行）。"""
from __future__ import annotations

import re

# 行首编号：1、 / 1. / 1．
LINE_NUMBERED_RE = re.compile(r"^\s*[1-9]\d?[、.．]\s*\S", re.M)
# 非行首嵌入编号（常见 PPT/MinerU 粘连）
INLINE_NUMBERED_RE = re.compile(
    r"(?<=[^\n\r])(?<![\d.])(?<![\d、.])([1-9]\d?[、.．](?=[\u4e00-\u9fff\*「【]))"
)
# 编号标题与子标签粘在同一行：1、用户身份识别：身份绑定：…
TITLE_SUBLABEL_SAME_LINE_RE = re.compile(
    r"^(\s*[1-9]\d?[、.．][^\n：:]{2,36}[：:])\s*([\u4e00-\u9fff]{2,14}[：:].+)$",
    re.M,
)
# 编号行后紧跟正文（无换行）：1、标题：正文首句…
TITLE_BODY_SAME_LINE_RE = re.compile(
    r"^(\s*[1-9]\d?[、.．][^\n：:]{2,36}[：:])\s*([^\n\d\s\*「【][^\n]{8,})$",
    re.M,
)
# 二级子标签粘在一行：身份绑定：正文… 2、保障 — 已在 INLINE 处理
SUB_LABEL_LINE_RE = re.compile(r"^([\u4e00-\u9fff]{2,14}[：:])\s*(.+)$", re.M)

SENTENCE_END = re.compile(r"[。；;!！?？]")
LIST_MARKER = re.compile(r"[1-9]\d?[、.．](?=[\u4e00-\u9fff\*「【])")


def count_line_numbered(text: str) -> int:
    return len(LINE_NUMBERED_RE.findall(text or ""))


def has_structured_numbered_list(text: str, *, min_items: int = 2) -> bool:
    return count_line_numbered(text) >= min_items


def detect_list_layout_issues(text: str | None) -> list[str]:
    """返回问题标签；空列表表示结构正常或无需处理。"""
    body = (text or "").strip()
    if len(body) < 12:
        return []

    issues: list[str] = []
    inline = INLINE_NUMBERED_RE.findall(body)
    if inline:
        issues.append("inline_numbered")

    line_count = count_line_numbered(body)
    if line_count >= 2:
        newline_count = body.count("\n")
        if newline_count < line_count - 1:
            issues.append("numbered_without_newlines")

    if TITLE_SUBLABEL_SAME_LINE_RE.search(body):
        issues.append("title_sublabel_same_line")

    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^[1-9]\d?[、.．]", stripped) and "：" in stripped and "：" in stripped[stripped.index("：") + 1 :]:
            inner = stripped.split("：", 2)
            if len(inner) >= 3 and len(inner[1]) <= 16:
                issues.append("title_sublabel_same_line")
                break

    return issues


def _insert_breaks_before_embedded_numbers(text: str) -> str:
    t = text
    t = re.sub(
        r"(?<=[。．!！?？；;])\s*([1-9]\d?[、.．](?=[\u4e00-\u9fff\*「【]))",
        r"\n\n\1",
        t,
    )
    t = re.sub(
        r"([；;])\s*([1-9]\d?[、.．](?=[\u4e00-\u9fff\*「【]))",
        r"\1\n\n\2",
        t,
    )
    t = INLINE_NUMBERED_RE.sub(r"\n\n\1", t)
    return t


def _split_numbered_title_lines(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            lines.append("")
            continue
        m = TITLE_SUBLABEL_SAME_LINE_RE.match(stripped)
        if m:
            lines.append(m.group(1).strip())
            lines.append(m.group(2).strip())
            continue
        m2 = TITLE_BODY_SAME_LINE_RE.match(stripped)
        if m2 and not re.match(r"^[\u4e00-\u9fff]{2,14}[：:]", m2.group(2)):
            lines.append(m2.group(1).strip())
            lines.append(m2.group(2).strip())
            continue
        sub = SUB_LABEL_LINE_RE.match(stripped)
        if sub and not re.match(r"^[1-9]\d?[、.．]", stripped):
            title, body = sub.group(1).strip(), sub.group(2).strip()
            if title and body and len(title) <= 14:
                lines.append(f"{title}{body}" if len(body) < 6 else f"{title}\n{body}")
                continue
        lines.append(line.rstrip())
    return "\n".join(lines)


def _normalize_paragraph_blocks(text: str) -> str:
    parts = re.split(r"\n{2,}", text)
    out: list[str] = []
    for part in parts:
        p = _insert_breaks_before_embedded_numbers(part.strip())
        p = _split_numbered_title_lines(p)
        p = re.sub(r"\n{3,}", "\n\n", p).strip()
        if p:
            out.append(p)
    return "\n\n".join(out)


def normalize_list_layout(text: str | None) -> str:
    """将粘连编号列表规范为「编号标题独占行 + 正文/子项换行」。"""
    body = (text or "").replace("\r\n", "\n").strip()
    if not body:
        return ""

    normalized = _normalize_paragraph_blocks(body)
    normalized = re.sub(r"[ \t]+\n", "\n", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def normalize_if_changed(text: str | None) -> tuple[str, bool, list[str]]:
    """返回 (结果, 是否变化, 原有问题标签)。"""
    original = (text or "").replace("\r\n", "\n").strip()
    issues = detect_list_layout_issues(original)
    if not original:
        return "", False, issues
    if not issues and not has_structured_numbered_list(original, min_items=1):
        return original, False, issues
    normalized = normalize_list_layout(original)
    changed = normalized != original
    return normalized, changed, issues
