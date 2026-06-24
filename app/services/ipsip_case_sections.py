"""IPSIP / 标准案例页 MinerU 段落切分：项目背景、客户需求、解决方案、方案亮点。"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.services.case_content import strip_mineru_markdown_artifacts
from app.services.mineru_value import (
    MINERU_ROOT,
    _locate_case_chunk,
    _nfkc,
    mineru_title_hints,
)

REQ_SECTION = r"(?:客户需求|需求分析|用户需求)"
SOL_SECTION = r"(?:解决方案|方案设计)"
SECTION_HDR = r"(?:#{1,3}\s*)?\*\*"
ICON_PLACEHOLDER_RE = re.compile(r"/这个位置贴图标/")
CASE_BOUNDARY_RE = re.compile(
    r"\n(?:##\s*)?\*\*[^*]{4,48}(?:（[^）]+）|\([^)]+\))[^*]*\*\*"
)
SOL_TAIL_STOP_RE = re.compile(
    rf"(?:{SECTION_HDR}方案(?:优势|亮点)|{SECTION_HDR}(?:价值收益|功能价值|客户价值))",
    re.I,
)

NEXT_CASE_RE = re.compile(
    r"\n\*\*(?:政府|央国企|医疗|高职教|制造业|金融|轨道交通|能源|全国标杆|IPSIP)[^*\n]{0,48}\*\*"
    r"|\n-\s*\*\*[^*]+\*\*"
)
IMAGE_LINE_RE = re.compile(r"^!\[.*?\]\(.*?\)\s*$", re.M)


def _strip_images(text: str) -> str:
    return IMAGE_LINE_RE.sub("", text).strip()


def _clean_section_text(text: str) -> str:
    body = ICON_PLACEHOLDER_RE.sub("", text or "")
    body = _strip_images(body)
    body = strip_mineru_markdown_artifacts(body)
    return re.sub(r"\s+", " ", body).strip() if "\n" not in body else body.strip()


def _trim_at_next_case(chunk: str, hints: list[str]) -> str:
    """多案同页：在下一客户标题处截断 MinerU 块。"""
    from app.services.mineru_value import NEXT_CASE_MD

    hint_set = {_nfkc(h) for h in hints if h and len(h) > 3}
    skip_hints = frozenset({"项目背景", "方案设计", "客户需求", "用户需求", "解决方案"})
    start = 120
    for m in NEXT_CASE_MD.finditer(chunk, start):
        inner = re.search(r"##\s*\*\*([^*]+)\*\*", m.group(0))
        if not inner:
            continue
        title = inner.group(1).strip()
        if title in skip_hints or "信锐" in title or "联接更安全" in title:
            continue
        if any(h in title for h in hint_set if h not in skip_hints):
            continue
        return chunk[: m.start()].strip()
    org = _NEXT_ORG_INTRO_RE.search(chunk, start)
    if org:
        return chunk[: org.start()].strip()
    for pos in (m.start() for m in CASE_BOUNDARY_RE.finditer(chunk)):
        if pos < 120:
            continue
        title = _nfkc(chunk[pos : pos + 80])
        if any(h in title for h in hint_set if h not in skip_hints):
            continue
        return chunk[:pos].strip()
    return chunk.strip()


def _trim_solution_body(body: str) -> str:
    stop = SOL_TAIL_STOP_RE.search(body)
    if stop and stop.start() > 40:
        body = body[: stop.start()]
    stop = NEXT_CASE_HDR_RE.search(body)
    if stop and stop.start() > 40:
        body = body[: stop.start()]
    return body.strip()


NEXT_CASE_HDR_RE = re.compile(
    r"(?:##\s*)?\*\*[^*]{4,48}(?:（医疗）|（金融）|（政府）|（教育）|（企业）)[^*]*\*\*"
)


def _format_requirements_block(body: str) -> str:
    """IPSIP 客户需求：子标题 + 正文，可能仅首条带 **。"""
    body = ICON_PLACEHOLDER_RE.sub("", body or "")
    body = _strip_images(body)
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    lines = [ln for ln in lines if ln not in {"**>**", ">", "**>"}]
    if not lines:
        return ""
    blocks: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        bold = re.match(r"^\*\*(.+?)\*\*\s*(.*)", line)
        if bold:
            title = bold.group(1).strip()
            rest = bold.group(2).strip()
            if rest:
                blocks.append(f"**{title}**：{rest}")
            elif i + 1 < len(lines) and not lines[i + 1].startswith("**"):
                blocks.append(f"**{title}**：{lines[i + 1]}")
                i += 1
            i += 1
            continue
        if i + 1 < len(lines) and len(line) <= 20 and not re.search(r"[。；;]", line):
            blocks.append(f"**{line}**：{lines[i + 1]}")
            i += 2
            continue
        colon = re.match(r"^([^：:]{2,20})[：:]\s*(.+)", line)
        if colon and len(colon.group(2)) >= 8:
            blocks.append(f"**{colon.group(1).strip()}**：{colon.group(2).strip()}")
            i += 1
            continue
        if line:
            blocks.append(line)
        i += 1
    return "\n\n".join(blocks)


def _peel_requirement_lines_from_solution(sol_body: str) -> tuple[str, str]:
    """方案设计段首短「统一运维/无线安全」句归入需求分析。"""
    lines = [ln.strip() for ln in sol_body.splitlines() if ln.strip()]
    req_parts: list[str] = []
    sol_lines: list[str] = []
    for line in lines:
        if re.match(r"^(?:统一运维|无线安全|无线全覆盖)[：:]", line) and len(line) < 160:
            req_parts.append(line)
        else:
            sol_lines.append(line)
    req_extra = _format_requirements_block("\n".join(req_parts)) if req_parts else ""
    return req_extra, "\n".join(sol_lines).strip()


def _format_solution_design_block(body: str) -> str:
    """医疗 PPT：方案设计 → 东西向流量安全 / 极简运维 / 高速率无线全覆盖。"""
    body = _trim_solution_body(_strip_images(body))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if len(paragraphs) >= 2 and all(len(p) >= 20 for p in paragraphs[:3]):
        return "\n\n".join(paragraphs[:6])
    body = re.sub(r"\s+", " ", body).strip()
    if not body:
        return ""

    markers = [
        (
            "东西向流量安全",
            r"信锐安视交换机结合网络控制器[^。]+(?:传播|管理)[。]?",
        ),
        (
            "极简运维",
            r"信锐安视交换机与无线接入点结合网络控制器[^。]+(?:运维)[。]?",
        ),
        (
            "高速率无线全覆盖",
            r"全病区采用最新一代\s*wifi6[^。]+(?:需求|漫游)[。]?",
        ),
    ]
    items: list[str] = []
    used: set[str] = set()
    for title, pat in markers:
        m = re.search(pat, body, re.I)
        if m:
            text = m.group(0).strip().rstrip("。；;")
            items.append(f"**{title}**：{text}。")
            used.add(m.group(0)[:24])
    if len(items) >= 2:
        return "\n\n".join(items)

    return _format_solution_block(body)


def _format_solution_block(body: str) -> str:
    body = _strip_images(body)
    stop = NEXT_CASE_RE.search(body)
    if stop:
        body = body[: stop.start()]
    body = re.sub(r"\s+-\s*\*\*[^*]+\*\*.*$", "", body, flags=re.S)
    body = body.strip()
    parts = re.split(r"(?<=\s)(?=\d+[.．、]\s*)", body)
    if len(parts) >= 2:
        intro = re.sub(r"\s+", " ", parts[0]).strip()
        items: list[str] = []
        for part in parts[1:]:
            part = part.strip()
            m = re.match(r"(\d+)[.．、]\s*(.+)", part, re.S)
            if m:
                chunk = re.sub(r"\s+", " ", m.group(2)).strip().rstrip("。；;")
                if len(chunk) >= 12:
                    title_m = re.match(r"^([^：:]{2,24})[：:]\s*(.+)", chunk)
                    if title_m:
                        items.append(f"**{title_m.group(1).strip()}**：{title_m.group(2).strip()}")
                    else:
                        items.append(f"{m.group(1)}. {chunk}")
        if len(items) >= 2:
            formatted = "\n\n".join(items)
            if intro and len(intro) >= 20:
                return f"{intro}\n\n{formatted}"
            return formatted
    return re.sub(r"\s+", " ", body).strip()


_NEXT_ORG_INTRO_RE = re.compile(
    r"\n{1,2}[^\n#*]{2,30}(?:学院|大学|中学|医院|公司|集团)(?:是|为|位于|，)"
)


def _is_garbage_solution(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 20:
        return True
    if "www.sundray.com" in t or ("电子半导体" in t and len(t) < 120):
        return True
    if re.search(r"\*\*\d{1,2}\*\*", t) and ("images/" in t or len(t) < 150):
        return True
    if t.startswith("![](") and len(t) < 200:
        return True
    return False


def _extract_highlights_as_solution(chunk: str) -> str:
    """解决方案段仅有配图时，用后文 **方案亮点** 小标题段落作为方案介绍。"""
    start = re.search(rf"{SECTION_HDR}{SOL_SECTION}\*\*", chunk, re.I)
    if not start:
        return ""
    tail = chunk[start.end() :]
    blocks: list[str] = []
    seen: set[str] = set()
    for sm in re.finditer(
        r"\*\*([^*]{2,32})\*\*\s*\n+([^\n*]+(?:\n(?!\s*\*\*)[^\n]+)*)",
        tail,
        re.M,
    ):
        title = sm.group(1).strip()
        if title in {"方案亮点", "方案设计", "解决方案", "客户需求"}:
            continue
        text = re.sub(r"\s+", " ", sm.group(2)).strip()
        if len(text) < 12:
            continue
        key = f"{title}:{text[:40]}"
        if key in seen:
            continue
        seen.add(key)
        blocks.append(f"**{title}** {text}")
    return "\n\n".join(blocks) if blocks else ""


def _format_highlights_block(body: str) -> str:
    body = _strip_images(body)
    stop = re.search(r"\n-\s*\*\*|\n\*\*(?:项目背景|方案设计|解决方案)\*\*", body)
    if stop:
        body = body[: stop.start()]
    bullets = [m.group(1).strip() for m in re.finditer(r"^\s*-\s*(.+)$", body, re.M)]
    bullets = [b for b in bullets if len(b) >= 8]
    if len(bullets) >= 2:
        return "\n\n".join(f"- {b}" for b in bullets)
    return ""


_BENCHMARK_HDR = r"###\s*\*\*"
_BENCHMARK_FOOTER_RE = re.compile(
    r"\*\*信锐IPSIP已成为|构建全联接的未来",
    re.I,
)


def _benchmark_list_items(body: str) -> list[str]:
    bullets = [m.group(1).strip() for m in re.finditer(r"^\s*-\s*(.+)$", body, re.M)]
    if bullets:
        return [b for b in bullets if len(b) >= 4]
    text = _clean_section_text(body)
    return [text] if text else []


def _format_benchmark_value_bullet(line: str) -> str:
    line = line.strip().rstrip("；;")
    colon = re.match(r"^([^：:]{2,16})[：:]\s*(.+)", line)
    if colon:
        return f"- **{colon.group(1).strip()}**：{colon.group(2).strip()}"
    if line.startswith("通过多种方式告警"):
        return f"- **多种方式告警**：{line}"
    if line.startswith("自动化巡检"):
        parts = re.split(r"[,，]", line, maxsplit=1)
        if len(parts) == 2:
            return f"- **{parts[0].strip()}**：{parts[1].strip().rstrip('；;')}"
    return f"- {line}"


def _format_benchmark_value_block(body: str) -> str:
    bullets = _benchmark_list_items(body)
    if not bullets:
        return ""
    if len(bullets) == 1:
        return _format_benchmark_value_bullet(bullets[0])
    return "\n\n".join(_format_benchmark_value_bullet(b) for b in bullets)


def _parse_ipsip_benchmark_chunk(chunk: str) -> dict[str, str]:
    """信锐标杆|客户名：用户痛点 / 解决方案 / 用户认可的价值 三段式 PPT。"""
    out: dict[str, str] = {
        "project_scene": "",
        "requirements": "",
        "solution": "",
        "pain_points": "",
    }
    req = re.search(
        rf"{_BENCHMARK_HDR}用户痛点[：:]*\*\*\s*(.+?)(?={_BENCHMARK_HDR}解决方案)",
        chunk,
        re.S | re.I,
    )
    sol = re.search(
        rf"{_BENCHMARK_HDR}解决方案[：:]*\*\*\s*(.+?)(?={_BENCHMARK_HDR}用户认可的价值)",
        chunk,
        re.S | re.I,
    )
    val = re.search(
        rf"{_BENCHMARK_HDR}用户认可的价值[：:]*\*\*\s*(.+?)(?={_BENCHMARK_FOOTER_RE.pattern}|\Z)",
        chunk,
        re.S | re.I,
    )
    if req:
        items = _benchmark_list_items(req.group(1))
        out["requirements"] = re.sub(r"\s+", " ", items[0]).strip() if items else ""
    if sol:
        items = _benchmark_list_items(sol.group(1))
        out["solution"] = re.sub(r"\s+", " ", items[0]).strip() if items else ""
    if val:
        out["pain_points"] = _format_benchmark_value_block(val.group(1))
    for key in out:
        if out[key]:
            out[key] = strip_mineru_markdown_artifacts(out[key])
    return out


def parse_ipsip_sections(chunk: str) -> dict[str, str]:
    """从 MinerU 案例块解析标准四段（缺失段返回空串）。"""
    chunk = _nfkc(chunk)
    if re.search(r"信锐标杆\|", chunk) and re.search(r"用户认可的价值", chunk):
        return _parse_ipsip_benchmark_chunk(chunk)
    out: dict[str, str] = {
        "project_scene": "",
        "requirements": "",
        "solution": "",
        "pain_points": "",
    }
    bg = re.search(
        rf"{SECTION_HDR}项目背景\*\*\s*(.+?)(?={SECTION_HDR}{REQ_SECTION}\*\*)",
        chunk,
        re.S | re.I,
    )
    if bg:
        out["project_scene"] = _clean_section_text(bg.group(1))
    req = re.search(
        rf"{SECTION_HDR}{REQ_SECTION}\*\*\s*(.+?)(?={SECTION_HDR}{SOL_SECTION}\*\*)",
        chunk,
        re.S | re.I,
    )
    req_extra = ""
    sol = re.search(
        rf"{SECTION_HDR}{SOL_SECTION}\*\*\s*(.+)",
        chunk,
        re.S | re.I,
    )
    if req:
        out["requirements"] = _format_requirements_block(req.group(1))
    if sol:
        sol_body = _trim_solution_body(sol.group(1))
        req_extra, sol_body = _peel_requirement_lines_from_solution(sol_body)
        if req_extra:
            out["requirements"] = (
                f"{out['requirements']}\n\n{req_extra}".strip()
                if out["requirements"]
                else req_extra
            )
        if re.search(r"方案设计|东西向流量安全|极简运维", sol_body, re.I):
            out["solution"] = _format_solution_design_block(sol_body)
        else:
            out["solution"] = _format_solution_block(sol_body)
    req_legacy = re.search(
        rf"{SECTION_HDR}客户需求\*\*\s*(.+?)(?={SECTION_HDR}解决方案\*\*)",
        chunk,
        re.S | re.I,
    )
    if req_legacy and not out["requirements"]:
        out["requirements"] = _format_requirements_block(req_legacy.group(1))
    sol_legacy = re.search(
        rf"{SECTION_HDR}解决方案\*\*\s*(.+?)(?=\n{SECTION_HDR}(?:方案亮点|价值收益|方案价值|功能价值|政府|央国企|医疗|高职教|制造业|金融|轨道交通|能源)[^*\n]*\*\*|\n-\s*\*\*)",
        chunk,
        re.S | re.I,
    )
    if sol_legacy and not out["solution"]:
        out["solution"] = _format_solution_block(sol_legacy.group(1))
    if not out["solution"]:
        adv_plain = re.search(r"(?:^|\n)方案优势[：:]\s*\n", chunk, re.I)
        if adv_plain:
            tail = chunk[adv_plain.end() :]
            stop = _NEXT_ORG_INTRO_RE.search(tail) or re.search(
                r"\n(?:##\s*)?\*\*[^*]{4,48}\*\*", tail
            )
            if stop and stop.start() > 20:
                tail = tail[: stop.start()]
            out["solution"] = _format_solution_block(tail)
    hl = re.search(
        r"\*\*(?:方案亮点|价值收益|方案价值|功能价值|客户价值)\*\*\s*(.+?)(?=\n-\s*\*\*|\n\*\*(?:项目背景|方案设计|解决方案|政府|央国企)\*\*)",
        chunk,
        re.S,
    )
    if hl:
        out["pain_points"] = _format_highlights_block(hl.group(1))
    adv = re.search(
        rf"{SECTION_HDR}方案优势[^*]*\*\*\s*(.+?)(?=\n(?:##\s*)?\*\*[^*]{{4,48}}(?:（|\()|{SECTION_HDR}(?:项目背景|{REQ_SECTION}|{SOL_SECTION})\*\*|\Z)",
        chunk,
        re.S | re.I,
    )
    if adv and not out["pain_points"]:
        adv_body = strip_mineru_markdown_artifacts(_strip_images(adv.group(1)))
        prose = re.sub(r"\*\*[^*]+\*\*", "", adv_body or "")
        prose = re.sub(r"[-\s\n]", "", prose)
        if adv_body and len(prose) >= 24:
            out["pain_points"] = adv_body
    stripped_sol = _strip_images(out.get("solution") or "")
    if _is_garbage_solution(out.get("solution") or "") or len(
        re.sub(r"\s", "", stripped_sol)
    ) < 20:
        out["solution"] = ""
        alt = _extract_highlights_as_solution(chunk)
        if alt:
            out["solution"] = alt
    for key in out:
        if out[key]:
            out[key] = strip_mineru_markdown_artifacts(out[key])
    return out


_BENCHMARK_TITLE_RE = re.compile(r"## \*\*信锐标杆\|([^*]+)\*\*")


def _benchmark_hint_keys(hints: list[str]) -> list[str]:
    keys: list[str] = []
    skip = frozenset({"项目背景", "方案设计", "客户需求", "解决方案", "方案亮点", "客户价值"})
    for hint in hints:
        h = _nfkc(hint or "").strip()
        if not h or h in skip:
            continue
        for part in re.split(r"[|｜]", h):
            part = part.strip()
            if len(part) >= 4:
                keys.append(part)
        if len(h) >= 4:
            keys.append(h)
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        if k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _locate_ipsip_benchmark_chunk(full: str, hints: list[str]) -> str:
    keys = _benchmark_hint_keys(hints)
    if not keys:
        return ""
    for m in _BENCHMARK_TITLE_RE.finditer(full):
        title = _nfkc(m.group(1))
        if not any(k in title or title in k for k in keys if len(k) >= 4):
            continue
        chunk = full[m.start() :]
        nxt = _BENCHMARK_TITLE_RE.search(chunk, 80)
        if nxt:
            chunk = chunk[: nxt.start()].strip()
        footer = _BENCHMARK_FOOTER_RE.search(chunk)
        if footer:
            chunk = chunk[: footer.start()].strip()
        return chunk
    return ""


def _locate_ipsip_chunk(full: str, hints: list[str]) -> str:
    chunk = _locate_ipsip_benchmark_chunk(full, hints)
    if not chunk:
        chunk = _locate_case_chunk(full, hints)
    if not chunk:
        return ""
    return _trim_at_next_case(chunk, hints)


def extract_ipsip_sections_from_mineru(row: Any) -> dict[str, str]:
    collection = (getattr(row, "source_collection", None) or "").strip()
    if not collection:
        return {}
    full_path = MINERU_ROOT / collection / "full.md"
    if not full_path.is_file():
        return {}
    full = _nfkc(full_path.read_text(encoding="utf-8"))
    chunk = _locate_ipsip_chunk(full, mineru_title_hints(row))
    if not chunk:
        return {}
    return parse_ipsip_sections(chunk)
