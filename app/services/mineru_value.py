"""从 MinerU / plan JSON 提取案例「方案价值/价值收益」（方案效果源）。"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

PLAN_ROOT = Path(__file__).resolve().parents[4] / "dw_plan"
PLAN_CASES = PLAN_ROOT / "source" / "output" / "cases"
MINERU_ROOT = PLAN_ROOT / "source" / "work" / "mineru"
SEGMENTS_ROOT = PLAN_ROOT / "source" / "output" / "segments"

VALUE_TABLE_RE = re.compile(
    r"<table>[\s\S]*?<td>([^<]{2,32})</td>[\s\S]*?<td>([^<]{10,})</td>[\s\S]*?</table>",
    re.IGNORECASE,
)
VALUE_SECTION_RE = re.compile(r"\*\*[^*\n]{2,32}\*\*\s*[：:]")
VALUE_MARKER_RE = re.compile(
    r"\*{0,3}(?:价值收益|方案价值|方案亮点|功能价值|客户价值|用户证言|客户评价)\*{0,3}", re.I
)
MINERU_IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
PAIN_POLLUTION_RE = re.compile(
    r"\d{1,2}\s+[\u4e00-\u9fff]{2,20}(?:家居|案例|产业|设备)"
    r"|\*\*(?:用户|客户)背景\*\*"
    r"|###\s*\*\*(?:用户|客户)背景\*\*"
    r"|\n#+\s*<strong>",
    re.I,
)
NEXT_CASE_STOP_RE = re.compile(
    r"\n#+\s*<strong>"
    r"|\n\*\*[^*]{4,48}\*\*\s*\n+\*\*(?:用户|客户)背景\*\*"
    r"|\n(?:机电设备|智能现代化家居|现代纺织产业链|集成电路芯片)\s*\n"
    r"|信锐(?:网络)?(?:金融|医疗|商企|制造)?精选案例",
    re.I,
)
VALUE_SECTION_STOP_RE = re.compile(
    r"\n#+\s*\*\*(?:解决|方案拓扑)"
    r"|\n\*\*解决方案\*\*"
    r"|\n###\s*\*\*(?:解决|方案拓扑)",
    re.I,
)
BACKGROUND_EFFECT_RE = re.compile(
    r"始建于\d{4}年"
    r"|创建于\d{4}年"
    r"|项目背景"
    r"|占地面积\d+"
    r"|一般公共预算收入"
    r"|教职工\d+人"
    r"|在校生共计"
    r"|二级[甲乙]等"
    r"|绥远省省立医院"
    r"|准格尔旗教育局位于"
    r"|全旗总面积\d+"
)


def count_value_sections(text: str | None) -> int:
    body = _nfkc(text or "")
    if VALUE_SECTION_RE.search(body):
        bold = len(VALUE_SECTION_RE.findall(body))
        paras = [p.strip() for p in re.split(r"\n\n+", body) if len(p.strip()) > 12]
        return max(bold, len(paras)) if paras else bold
    numbered = len(re.findall(r"(?:^|\n)\s*\d+[.．、]\s+", body))
    if numbered >= 2:
        return numbered
    inline = len(re.findall(r"(?<=\s)\d+[.．、]\s+", body))
    if inline >= 2:
        return inline + 1
    paras = [p.strip() for p in re.split(r"\n\n+", body) if len(p.strip()) > 12]
    return len(paras) if len(paras) >= 2 else 0


def load_plan_case(case_key: str) -> dict | None:
    if not case_key or ":" not in case_key:
        return None
    region, idx_s = case_key.split(":", 1)
    try:
        idx = int(idx_s)
    except ValueError:
        return None
    for d in (PLAN_CASES / region / "json", PLAN_CASES / region.lower() / "json"):
        if not d.is_dir():
            continue
        for path in sorted(d.glob(f"{idx:03d}_*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if int(data.get("case_index", -1)) == idx:
                    return data
            except (json.JSONDecodeError, TypeError, ValueError):
                continue
    return None


def _nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").replace("戶", "户")


def strip_pain_points_pollution(text: str) -> str:
    body = _nfkc(text).strip()
    if not body:
        return ""
    m = PAIN_POLLUTION_RE.search(body)
    if m and m.start() > 40:
        body = body[: m.start()].strip()
    return body.rstrip("。；;，, ")


def _infer_value_item_title(chunk: str, index: int) -> tuple[str, str]:
    chunk = chunk.strip()
    title_m = re.match(r"^([^：:]{2,28})[：:]\s*(.+)", chunk, re.S)
    if title_m:
        return title_m.group(1).strip(), title_m.group(2).strip()
    comma_m = re.match(r"^(.{6,22}?)[，,]\s*(.+)", chunk, re.S)
    if comma_m and len(comma_m.group(2).strip()) >= 8:
        return comma_m.group(1).strip(), comma_m.group(2).strip()
    if len(chunk) >= 10:
        return f"价值要点{index}", chunk
    return "", chunk


def _format_numbered_value_body(text: str) -> str:
    body = strip_pain_points_pollution(text)
    body = re.sub(r"\s+", " ", body).strip()
    if not body:
        return ""
    parts = re.split(r"(?<=\s)(?=\d+[.．、]\s*)", body)
    if len(parts) < 2:
        parts = re.split(r"(?=\d+[.．、]\s*)", body)
    blocks: list[str] = []
    for part in parts:
        part = part.strip()
        m = re.match(r"(\d+)[.．、]\s*(.+)", part, re.S)
        if not m:
            continue
        chunk = re.sub(r"\s+", " ", m.group(2)).strip().rstrip("。；;")
        if len(chunk) < 10:
            continue
        title, desc = _infer_value_item_title(chunk, int(m.group(1)))
        if title:
            blocks.append(f"**{title}**：{desc}")
        else:
            blocks.append(chunk)
    result = "\n\n".join(blocks) if len(blocks) >= 2 else ""
    if result:
        result = re.sub(r"<u>[\s_]*</u>.*$", "", result, flags=re.S).strip()
        result = re.sub(r"\s+\d{1,2}\s*$", "", result).strip()
    return result


def extract_value_from_plan(plan: dict | None) -> str:
    if not plan:
        return ""
    pain = _nfkc(str(plan.get("pain_points") or "")).strip()
    if not pain or len(pain) < 40:
        return ""
    # 仅有编号列表、无「方案价值/价值收益」等段标题时，不得从 pain_points 生成效果（#4-7 青岛等 ~107 条）
    if not VALUE_SECTION_RE.search(pain):
        return ""
    formatted = _format_numbered_value_body(pain)
    if formatted:
        return formatted
    return strip_pain_points_pollution(pain)


def _trim_value_tail(tail: str) -> str:
    stop = NEXT_CASE_STOP_RE.search(tail)
    if stop and stop.start() > 40:
        tail = tail[: stop.start()]
    return tail


def _normalize_value_title(title: str) -> str:
    cleaned = re.sub(r"\s+", " ", title.strip())
    return re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", cleaned)


def looks_like_background_not_effect(text: str | None) -> bool:
    """方案效果误填为用户背景/地区简介/医院概况等。"""
    body = _nfkc(text or "").strip()
    if not body or len(body) < 20:
        return False
    if VALUE_SECTION_RE.search(body) and count_value_sections(body) >= 2:
        return False
    if BACKGROUND_EFFECT_RE.search(body):
        return True
    if re.search(r"(?:始建于|创建于)\d{4}年", body) and not re.search(r"部署|认证|控制器|AP|省电|预警", body):
        return True
    return False


def _parse_stacked_label_value(text: str) -> str:
    """制造业等：方案价值标题与正文分行堆叠（非 table/编号）。"""
    text = _nfkc(text)
    marker = VALUE_MARKER_RE.search(text)
    if not marker:
        return ""
    tail = text[marker.end() :]
    stop = VALUE_SECTION_STOP_RE.search(tail)
    if stop and stop.start() > 30:
        tail = tail[: stop.start()]
    tail = _trim_value_tail(tail)
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    blocks: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        bold_num = re.match(r"^\*\*(\d+)\*\*\s*(.+)", line)
        if bold_num:
            chunk = bold_num.group(2).strip()
            title_m = re.match(r"^([^：:]{2,20})[：:]\s*(.+)", chunk)
            if title_m:
                blocks.append(f"**{title_m.group(1).strip()}**：{title_m.group(2).strip()}")
            i += 1
            continue
        title_parts: list[str] = []
        while i < len(lines) and len(lines[i]) <= 14 and not re.search(r"[。；;：:]", lines[i]):
            title_parts.append(lines[i])
            i += 1
            if i >= len(lines):
                break
            if len(lines[i]) > 16:
                break
        if title_parts and i < len(lines) and len(lines[i]) >= 12:
            title = _normalize_value_title("".join(title_parts))
            body = re.sub(r"\s+", " ", lines[i]).strip().rstrip("。；;")
            i += 1
            if len(title) >= 4 and len(body) >= 10 and not re.fullmatch(r"\d+", title):
                blocks.append(f"**{title}**：{body}")
            continue
        i += 1
    result = "\n\n".join(blocks) if len(blocks) >= 2 else ""
    if result:
        result = re.sub(r"<u>[\s_]*</u>.*$", "", result, flags=re.S).strip()
    return result


def _parse_tables_after_value(text: str) -> str:
    text = _nfkc(text)
    marker = VALUE_MARKER_RE.search(text)
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 3500])
    blocks: list[str] = []
    for match in VALUE_TABLE_RE.finditer(tail):
        title = _normalize_value_title(match.group(1))
        desc = re.sub(r"\s+", " ", match.group(2)).strip()
        if len(title) < 2 or len(desc) < 10 or re.fullmatch(r"\d+", title):
            continue
        blocks.append(f"**{title}**：{desc}")
        if len(blocks) >= 8:
            break
    return "\n\n".join(blocks)


def _parse_numbered_after_value(text: str) -> str:
    text = _nfkc(text)
    marker = VALUE_MARKER_RE.search(text)
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 4500])
    if not re.search(r"\d+[.．、]\s*", tail):
        return ""
    return _format_numbered_value_body(tail)


def _parse_testimonial(text: str) -> str:
    """普教等：## 用户证言 + 引语正文。"""
    text = _nfkc(text)
    marker = re.search(r"(?:##\s*)?(?:\*\*)?用户证言(?:\*\*)?", text)
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 1200])
    stop = re.search(r"\n##\s+[^\n]+", tail)
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    tail = MINERU_IMAGE_MD_RE.sub("", tail)
    tail = re.sub(r"[^\S\n]+", " ", tail).strip()
    if len(tail) >= 16:
        return tail
    return ""


def _parse_customer_evaluation(text: str) -> str:
    """医疗等：五、客户评价 / 客户评价 + 院长/大包/分包引语。"""
    text = _nfkc(text)
    marker = re.search(
        r"(?:#{1,3}\s*)?(?:\*\*)?(?:[一二三四五六七八九十\d]+[、.．]\s*)?客户评价(?:\*\*)?",
        text,
    )
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 2000])
    stop = re.search(r"\n#+\s+[^\n]+", tail)
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    tail = MINERU_IMAGE_MD_RE.sub("", tail)
    lines: list[str] = []
    for raw_line in tail.splitlines():
        line = re.sub(r"[^\S\n]+", " ", raw_line).strip()
        if not line or len(line) < 6:
            continue
        role = re.match(r"^([^：:]{2,12})[：:]\s*(.+)", line)
        if role:
            lines.append(f"**{role.group(1).strip()}**：{role.group(2).strip()}")
        elif lines:
            lines[-1] = f"{lines[-1]}{line}"
    body = "\n\n".join(lines)
    return body if len(body) >= 16 else ""


def _parse_bold_numbered_value(text: str) -> str:
    """物联网等：**1** **环境可视化**，正文…"""
    text = _nfkc(text)
    marker = VALUE_MARKER_RE.search(text)
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 4500])
    blocks: list[str] = []
    for m in re.finditer(
        r"\*\*(\d+)\*\*\s*\*\*([^*]{2,24})\*\*[，,]\s*(.+?)(?=\*\*\d+\*\*|\Z)",
        tail,
        re.S,
    ):
        title = _normalize_value_title(m.group(2))
        body = re.sub(r"\s+", " ", m.group(3)).strip().rstrip("。；;")
        if len(title) >= 2 and len(body) >= 8:
            blocks.append(f"**{title}**：{body}")
    return "\n\n".join(blocks) if len(blocks) >= 2 else ""


def _parse_bullet_list_after_value(text: str) -> str:
    """方案亮点等：Markdown 无序列表。"""
    text = _nfkc(text)
    marker = VALUE_MARKER_RE.search(text)
    if not marker:
        return ""
    tail = _trim_value_tail(text[marker.end() : marker.end() + 4500])
    tail = re.sub(r"^!\[.*?\]\(.*?\)\s*$", "", tail, flags=re.M)
    stop = re.search(
        r"\n-\s*\*\*|\n\*\*(?:项目背景|方案设计|解决方案|政府|央国企|医疗)\*\*",
        tail,
    )
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    bullets = [m.group(1).strip() for m in re.finditer(r"^\s*-\s*(.+)$", tail, re.M)]
    bullets = [b for b in bullets if len(b) >= 8]
    if len(bullets) >= 2:
        return "\n\n".join(f"- {b}" for b in bullets)
    return ""


PLAIN_SECTION_RE = re.compile(
    r"\n#*\s*(?:\*{0,2})?(?:用户简介|用户需求|解决方案|方案亮点|方案价值|需求分析|用户背景|客户需求|项目背景|方案设计|建设方案)(?:\*{0,2})?\s*(?:\n|$)"
)


def _first_section_pos(body: str, section_markers: tuple[str, ...]) -> int:
    positions = [body.find(m) for m in section_markers if body.find(m) >= 0]
    plain = PLAIN_SECTION_RE.search(body)
    if plain:
        positions.append(plain.start())
    return min(positions) if positions else -1


def _is_toc_title_hit(full: str, pos: int, needle: str) -> bool:
    """目录页「XX案例介绍……6」易与正文公司名误匹配。"""
    window = full[pos : pos + len(needle) + 120]
    return bool(re.search(r"案例介绍[.·…\s]{4,}\d", window))


def _segment_title_hint(case_key: str) -> str:
    if not case_key or ":" not in case_key:
        return ""
    region, idx_s = case_key.split(":", 1)
    try:
        idx = int(idx_s)
    except ValueError:
        return ""
    seg_dirs = list((SEGMENTS_ROOT / region).glob(f"{idx:03d}_*"))
    if not seg_dirs:
        return ""
    source = seg_dirs[0] / "source.md"
    if not source.is_file():
        return ""
    m = re.search(r"\*\*([^*\n]{4,48})\*\*", source.read_text(encoding="utf-8")[:800])
    title = m.group(1).strip() if m else ""
    if len(title) < 4 or re.search(r"[：:]$", title):
        return ""
    return title


def _case_title_hints(name: str) -> list[str]:
    hints = [name.strip()]
    short = re.sub(r"股份有限公司|有限责任公司|有限公司", "", name).strip()
    if short and short not in hints:
        hints.append(short)
    branch = re.match(r"^(.+?)(?:合肥|南京|上海|北京|深圳|广州|杭州|成都|武汉|西安|分行|支行)", short or name)
    if branch:
        core = branch.group(1).strip()
        if len(core) >= 4 and core not in hints:
            hints.append(core)
    m = re.search(r"（([^）]+)）", name)
    if m:
        hints.append(m.group(1))
    paren = re.search(r"\(([^)]+)\)", name)
    if paren:
        hints.append(paren.group(1))
    return [h for h in hints if len(h) >= 4]


def _hint_matches_text(hint: str, text: str) -> bool:
    t = re.sub(r"\*+", "", (text or "")).strip()
    h = (hint or "").strip()
    if not h or not t:
        return False
    if h == t:
        return True
    if len(h) >= 4 and h in t:
        return True
    if len(t) >= 4 and t in h:
        return True
    return False


def _mineru_title_hints(row: Any) -> list[str]:
    hints: list[str] = []
    plan = load_plan_case(getattr(row, "case_key", "") or "")
    for name in (row.customer_name or "", str(plan.get("customer_name") if plan else "") or ""):
        hints.extend(_case_title_hints(name))
    seg = _segment_title_hint(getattr(row, "case_key", "") or "")
    if seg:
        hints.append(seg)
    city = (getattr(row, "city", None) or (plan.get("city") if plan else "") or "").strip()
    city_short = re.sub(r"市$", "", city)
    cn = row.customer_name or ""
    if city_short and "农业银行" in cn:
        hints.append(f"中国农业银行（{city_short}）")
    if city_short and len(city_short) >= 2:
        hints.append(city_short)
    deduped: list[str] = []
    seen: set[str] = set()
    for hint in hints:
        h = hint.strip()
        if not h or h in seen or len(h) < 3:
            continue
        seen.add(h)
        deduped.append(h)
    return deduped


def _locate_case_chunk(full: str, hints: list[str]) -> str:
    section_markers = (
        "**项目背景**",
        "**方案设计**",
        "**方案亮点**",
        "**价值收益**",
        "**客户价值**",
        "**客户需求**",
        "**用户需求**",
        "**用户背景**",
        "**需求分析**",
    )
    skip_hints = frozenset({"项目背景", "方案设计", "客户需求", "解决方案", "方案亮点", "客户价值"})
    other_case_re = re.compile(r"## \*\*[^*]{4,48}\*\*")
    for hint in hints:
        if hint in skip_hints:
            continue
        for needle in (
            f"## <strong><u>{hint}",
            f"<u>{hint}",
            f"## **{hint}**",
            f"## {hint}",
            f"**{hint}**",
            f"- **{hint}**",
            hint,
        ):
            start = 0
            while True:
                pos = full.find(needle, start)
                if pos < 0:
                    break
                if _is_toc_title_hit(full, pos, needle):
                    start = pos + max(len(needle), 1)
                    continue
                chunk = full[pos : pos + 9000]
                body = chunk[len(needle) : len(needle) + 2200]
                marker_pos = _first_section_pos(body, section_markers)
                if marker_pos < 0:
                    start = pos + max(len(needle), 1)
                    continue
                between = body[:marker_pos]
                foreign = [
                    m.group(0)
                    for m in other_case_re.finditer(between)
                    if hint not in m.group(0)
                ]
                if foreign:
                    start = pos + max(len(needle), 1)
                    continue
                if not re.search(r"用户需求|需求分析|用户背景|方案设计|解决方案", chunk):
                    start = pos + max(len(needle), 1)
                    continue
                return trim_chunk_at_next_case(chunk, skip_after=len(needle))
    return ""


NEXT_CASE_MD = re.compile(r"\n##\s*\*\*[^*]{4,60}\*\*")
NEXT_CASE_ORG_H2 = re.compile(
    r"\n##\s+([^\n#*]{4,40}(?:医院|人民医院|中医院|附属医院|妇幼保健院|眼科医院|"
    r"中心医院|总医院|大学|学院|中学|集团|有限公司|卫生院))\s*$",
    re.M,
)
NEXT_CASE_TABLE_RE = re.compile(r"\n<table\b", re.I)

CASE_SECTION_HEADERS = frozenset(
    {
        "用户背景",
        "客户背景",
        "需求分析",
        "用户需求",
        "方案拓扑",
        "价值收益",
        "方案价值",
        "方案设计",
        "解决方案",
        "方案亮点",
        "功能价值",
        "客户价值",
        "客户需求",
        "项目背景",
        "用户认可的价值",
        "网络拓扑",
        "拓扑图",
        "方案简介",
    }
)
NEXT_CASE_TITLE_LINE = re.compile(r"\n\*\*([^*]{2,48})\*\*\s*(?:\n|$)")

# IPSIP PPT 拓扑图注（勿当作下一案例标题）
_IPSIP_DIAGRAM_TITLE_RE = re.compile(
    r"^(?:动力|环境|安防)系统|IPSIP|采集主机|移动端|Web端|短信|告警系统|专网|内网|互联网|总部区域|配电|市电|UPS|蓄电池|烟雾|漏水|温湿度|监控|门禁|入侵"
)


def _is_ipsip_diagram_title(title: str) -> bool:
    t = (title or "").strip()
    if not t:
        return False
    if _IPSIP_DIAGRAM_TITLE_RE.search(t):
        return True
    if t.endswith("感知") and len(t) <= 20:
        return True
    if re.search(r"号库|弱电间", t):
        return True
    return False


def _is_subsection_bold_title(title: str) -> bool:
    """IPSIP 客户需求/方案段内的小标题，勿当作下一案例。"""
    t = (title or "").strip()
    if not t or t in CASE_SECTION_HEADERS:
        return True
    if re.fullmatch(r"\d{1,2}", t):
        return True
    if "信锐" in t and "案例" in t:
        return True
    if _is_ipsip_diagram_title(t):
        return True
    if re.search(r"[:：、,，]", t):
        return True
    if re.search(r"(?:需求|要求|运维|管理|覆盖|隔离|感知)$", t):
        return True
    if len(t) <= 16 and not re.search(
        r"(?:医院|学院|大学|集团|公司|局|中心|学校|中学|分行|人民政府)", t
    ):
        return True
    return False


def _is_next_case_org_h2(title: str) -> bool:
    t = (title or "").strip()
    if not t or t in CASE_SECTION_HEADERS:
        return False
    if "信锐" in t or "联接更安全" in t or "部分落地" in t:
        return False
    if re.search(
        r"组网|漫游|覆盖|感知|告警|运维|需求|收益|背景|方案|设计|改造|案例|落地|"
        r"隔离|扩展|管理|安全|精选|价值|效率|成本|医护|动环|改造",
        t,
    ):
        return False
    return True


def trim_chunk_at_next_case(chunk: str, *, skip_after: int = 0) -> str:
    """截断到本案例末尾，避免匹配到下一客户案例的段落。"""
    if not chunk:
        return ""
    start = max(skip_after, 1)
    for m in NEXT_CASE_MD.finditer(chunk, start):
        inner = re.search(r"##\s*\*\*([^*]+)\*\*", m.group(0))
        if not inner:
            continue
        title = inner.group(1).strip()
        if title in CASE_SECTION_HEADERS:
            continue
        if "信锐" in title or "联接更安全" in title or "深圳市" in title:
            continue
        return chunk[: m.start()].rstrip()
    for m in NEXT_CASE_ORG_H2.finditer(chunk, start):
        title = m.group(1).strip()
        if not _is_next_case_org_h2(title):
            continue
        return chunk[: m.start()].rstrip()
    tbl = NEXT_CASE_TABLE_RE.search(chunk, start)
    if tbl and tbl.start() > 200:
        return chunk[: tbl.start()].rstrip()
    for m in NEXT_CASE_TITLE_LINE.finditer(chunk, start):
        title = m.group(1).strip()
        if _is_subsection_bold_title(title):
            continue
        if len(title) < 2:
            continue
        return chunk[: m.start()].rstrip()
    return chunk.rstrip()


IMAGE_LINE_RE = re.compile(r"^!\[.*?\]\(.*?\)\s*$", re.M)


def extract_markdown_h2_solution(chunk: str) -> str:
    """## 解决方案 下接多个 ## 小标题段落（浙江医疗等）。"""
    body_chunk = trim_chunk_at_next_case(chunk)
    m = re.search(r"(?:^|\n)#{1,3}\s*解决方案\s*\n", body_chunk)
    if not m:
        return ""
    tail = body_chunk[m.end() :]
    stop = re.search(
        r"\n#{1,3}\s*(?:方案价值|部分落地案例|浙江落地案例)\b",
        tail,
    )
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    stop_org = NEXT_CASE_ORG_H2.search(tail)
    if stop_org and stop_org.start() > 40:
        tail = tail[: stop_org.start()]
    blocks: list[str] = []
    skip_titles = frozenset({"组网设计", "拓扑", "方案拓扑"})
    for sm in re.finditer(
        r"#{1,3}\s+([^\n#]+)\n+([^\n#]+(?:\n(?!\s*#{1,3}\s)[^\n]+)*)",
        tail,
        re.M,
    ):
        title = sm.group(1).strip()
        if any(s in title for s in skip_titles) or title.endswith("设计"):
            if "零漫游" not in title and "安全" not in title and "网络" not in title:
                continue
        text = IMAGE_LINE_RE.sub("", sm.group(2))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) >= 15:
            blocks.append(f"**{title}** {text}")
    return "\n\n".join(blocks) if blocks else ""


def extract_table_th_solution(chunk: str) -> str:
    """表格 <th> 中的方案描述（贵州教育等）。"""
    texts: list[str] = []
    for m in re.finditer(r"<th[^>]*>([^<]{24,320})</th>", chunk, re.I):
        text = re.sub(r"\s+", " ", m.group(1)).strip()
        if len(text) < 24 or "成立于" in text and "中学" in text:
            continue
        if re.search(r"方案|无线|AP|运维|覆盖|交换机|网络", text):
            texts.append(text)
    if not texts:
        return ""
    if len(texts) == 1:
        return texts[0]
    return "\n\n".join(f"**{i}** {t}" for i, t in enumerate(texts[:6], 1))


def extract_plain_header_solution(chunk: str) -> str:
    """无 # 前缀的「解决方案」段（山西医疗拼图页等）。"""
    body = trim_chunk_at_next_case(chunk)
    m = re.search(
        r"(?:^|\n)解决方案\s*\n+([\s\S]+?)(?=\n(?:方案亮点|方案价值|价值收益|用户简介|"
        r"[^\n#]{3,20}(?:医院|中医院|总医院))\s*(?:\n|$))",
        body,
        re.I,
    )
    if not m:
        return ""
    tail = IMAGE_LINE_RE.sub("", m.group(1))
    tail = re.sub(r"\s+", " ", tail).strip()
    if len(tail) < 20:
        return ""
    return tail[:1200]


def extract_post_requirements_solution(chunk: str) -> str:
    """用户需求/需求分析 之后的编号方案段（无独立方案标题）。"""
    body = trim_chunk_at_next_case(chunk)
    m = re.search(r"(?:用户需求|需求分析)\*?\*?\s*\n+", body, re.I)
    if not m:
        return ""
    tail = body[m.end() :]
    stop = re.search(
        r"\n#{1,3}\s*\*?\*?(?:方案设计|解决方案|方案价值|价值收益|客户价值)\*?\*?",
        tail,
        re.I,
    )
    if stop and stop.start() > 40:
        tail = tail[: stop.start()]
    numbered = re.findall(r"(?:^|\n)\d+[、.)]\s*([^\n]{20,400})", tail)
    if len(numbered) >= 2:
        return "\n\n".join(f"**{i}** {t.strip()}" for i, t in enumerate(numbered[:8], 1))
    plain = re.sub(r"\s+", " ", tail).strip()
    if len(plain) >= 40 and not plain.startswith("![]"):
        return plain[:1200]
    return ""


def extract_plain_section_solution(chunk: str) -> str:
    """## 方案设计 / ## 解决方案 等无加粗小节。"""
    body_chunk = trim_chunk_at_next_case(chunk)
    m = re.search(
        r"(?:^|\n)#{1,3}\s*(?:方案设计|解决方案|建设方案)\s*\n+([\s\S]+?)(?=\n#{1,3}\s|\Z)",
        body_chunk,
        re.I,
    )
    if not m:
        return ""
    tail = m.group(1).strip()
    tail = IMAGE_LINE_RE.sub("", tail).strip()
    tail = re.sub(r"<table>[\s\S]*?</table>", " ", tail, flags=re.I)
    blocks: list[str] = []
    for sm in re.finditer(
        r"#{1,3}\s*\*\*([^*]+)\*\*\s*\n+([^\n#]+(?:\n(?!\s*#{1,3})[^\n]+)*)",
        tail,
        re.M,
    ):
        title = sm.group(1).strip()
        text = re.sub(r"\s+", " ", sm.group(2)).strip()
        if len(text) >= 8:
            blocks.append(f"**{title}** {text}")
    if blocks:
        return "\n\n".join(blocks)
    plain = re.sub(r"\s+", " ", tail).strip()
    return plain if len(plain) >= 20 else ""


def extract_ipsip_plain_design_solution(chunk: str) -> str:
    """PPT 版式：无加粗的「方案设计」后接 ### **小标题** 段落。"""
    body_chunk = trim_chunk_at_next_case(chunk)
    m = re.search(r"(?:^|\n)方案设计\s*\n", body_chunk)
    if not m:
        return ""
    tail = body_chunk[m.end() :]
    stop = re.search(
        r"\n##\s*\*\*|\n\*\*[^*]{6,40}(?:集团|公司|银行|医院|学院|局|中心)[^*]{0,20}\*\*\s*$",
        tail,
        re.M,
    )
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    blocks: list[str] = []
    for sm in re.finditer(
        r"###\s*\*\*([^*]+)\*\*\s*\n+([^\n#]+(?:\n(?!\s*###)[^\n]+)*)",
        tail,
        re.M,
    ):
        title = sm.group(1).strip()
        text = re.sub(r"\s+", " ", sm.group(2)).strip().rstrip("。；;")
        if len(title) >= 2 and len(text) >= 8:
            blocks.append(f"**{title}** {text}")
    return "\n\n".join(blocks) if blocks else ""


def extract_plain_fangan_youshi_solution(chunk: str) -> str:
    """PPT 版式：无加粗「方案优势:」后接编号段落（广西教育等）。"""
    body_chunk = trim_chunk_at_next_case(chunk)
    m = re.search(r"(?:^|\n)方案优势[：:]\s*\n", body_chunk, re.I)
    if not m:
        return ""
    tail = body_chunk[m.end() :]
    stop = re.search(
        r"\n(?:##\s*)?\*\*[^*]{4,48}\*\*",
        tail,
    )
    if not stop:
        stop = re.search(
            r"\n{1,2}[^\n#*]{2,30}(?:学院|大学|中学|医院|公司|集团)(?:是|为|位于|，)",
            tail,
        )
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    blocks: list[str] = []
    for sm in re.finditer(
        r"(?:^|\n)\s*\d+\s*[、.)]\s*(?:\*\*([^*]+)\*\*\s*)?([^\n]+(?:\n(?!\s*\d+\s*[、.)])[^\n]+)*)",
        tail,
        re.M,
    ):
        title = (sm.group(1) or "").strip()
        text = re.sub(r"\s+", " ", sm.group(2)).strip().rstrip("。；;")
        if len(text) >= 8:
            blocks.append(f"**{title}** {text}" if title else text)
    if blocks:
        return "\n\n".join(blocks)
    plain = IMAGE_LINE_RE.sub("", tail)
    plain = re.sub(r"\s+", " ", plain).strip()
    return plain if len(plain) >= 20 else ""


def extract_solution_from_chunk(chunk: str) -> str:
    """从已限定在本案例内的 MinerU 文本块提取方案设计/解决方案。"""
    body_chunk = trim_chunk_at_next_case(chunk)
    sol = re.search(
        r"\*\*(?:解决方案|方案设计)\*\*\s*(.+?)(?=\s*\*\*(?:方案拓扑|价值收益|方案亮点|功能价值|政府|央国企|医疗)\*\*)",
        body_chunk,
        re.S,
    )
    if sol:
        body = re.sub(r"\s+", " ", sol.group(1)).strip()
        body = re.sub(r"\s+\d{1,2}\s*$", "", body).strip()
        if len(body) >= 20:
            return body
    ipsip = extract_ipsip_plain_design_solution(chunk)
    if ipsip:
        return ipsip
    youshi = extract_plain_fangan_youshi_solution(chunk)
    if youshi:
        return youshi
    plain = extract_plain_section_solution(chunk)
    if plain:
        return plain
    h2 = extract_markdown_h2_solution(chunk)
    if h2:
        return h2
    table = extract_table_th_solution(chunk)
    if table:
        return table
    plain_hdr = extract_plain_header_solution(chunk)
    if plain_hdr:
        return plain_hdr
    return ""


def locate_bounded_case_chunk(row: Any) -> str:
    """定位当前案例在 MinerU full.md 中的文本块（不含下一案例）。"""
    collection = (getattr(row, "source_collection", None) or "").strip()
    if not collection:
        return ""
    full_path = MINERU_ROOT / collection / "full.md"
    if not full_path.is_file():
        return ""
    full = _nfkc(full_path.read_text(encoding="utf-8"))
    chunk = _locate_case_chunk(full, _mineru_title_hints(row))
    if not chunk:
        return ""
    return trim_chunk_at_next_case(chunk)


def extract_solution_from_mineru_row(row: Any) -> str:
    return extract_solution_from_chunk(locate_bounded_case_chunk(row))


def extract_solution_from_segment(case_key: str) -> str:
    if not case_key or ":" not in case_key:
        return ""
    region, idx_s = case_key.split(":", 1)
    try:
        idx = int(idx_s)
    except ValueError:
        return ""
    seg_dirs = list((SEGMENTS_ROOT / region).glob(f"{idx:03d}_*"))
    if not seg_dirs:
        return ""
    source = seg_dirs[0] / "source.md"
    if not source.is_file():
        return ""
    text = source.read_text(encoding="utf-8")
    m = re.search(r"\*\*解决方案\*\*\s*(.+?)\s*\*\*方案拓扑\*\*", text, re.S)
    if not m:
        return ""
    body = re.sub(r"\s+\d{1,2}\s*$", "", m.group(1).strip(), flags=re.M)
    return body.strip()


def _content_list_path(collection: str) -> Path | None:
    folder = MINERU_ROOT / collection
    if not folder.is_dir():
        return None
    matches = sorted(folder.glob("*_content_list.json"))
    return matches[0] if matches else None


def _mineru_page_span_for_case(collection: str, hints: list[str]) -> tuple[int, int] | None:
    """返回案例在 MinerU content_list 中的 page_idx 起止（含，0-based）。"""
    path = _content_list_path(collection)
    if not path:
        return None
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(items, list):
        return None

    def norm(text: str) -> str:
        return re.sub(r"\*+", "", (text or "")).strip()

    start_idx: int | None = None
    end_idx = len(items)
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        text = norm(str(item.get("text") or ""))
        if start_idx is None:
            for hint in hints:
                h = norm(hint)
                if h and (_hint_matches_text(h, text) or h in text) and len(h) >= 3:
                    start_idx = i
                    break
            continue
        if not text or text in CASE_SECTION_HEADERS:
            continue
        if re.fullmatch(r"\d{1,2}", text):
            continue
        if "信锐" in text and "案例" in text:
            continue
        if len(text) >= 2 and not any(_hint_matches_text(h, text) or h in text for h in hints if len(h) >= 3):
            end_idx = i
            break
    if start_idx is None:
        return None
    pages = [
        int(items[j].get("page_idx", 0))
        for j in range(start_idx, min(end_idx, len(items)))
        if isinstance(items[j], dict)
    ]
    if not pages:
        return None
    return min(pages), max(pages)


def section_on_attachment_pages(
    collection: str,
    hints: list[str],
    section_titles: set[str],
    *,
    att_start: int | None,
    att_end: int | None,
) -> bool:
    """判断指定小节是否落在附件 PDF 页码范围内（附件为 1-based PPT 页码）。"""
    if att_start is None or att_end is None:
        return True
    path = _content_list_path(collection)
    if not path:
        return True
    span = _mineru_page_span_for_case(collection, hints)
    if not span:
        return True
    case_start, case_end = span
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return True
    allowed_mineru = set(range(att_start - 1, att_end))
    case_page_min, case_page_max = span
    in_case = False
    for item in items:
        if not isinstance(item, dict):
            continue
        text = re.sub(r"\*+", "", str(item.get("text") or "")).strip()
        page = int(item.get("page_idx", 0))
        if not in_case:
            for hint in hints:
                if _hint_matches_text(hint, text):
                    in_case = True
                    break
            if not in_case:
                continue
        if page > case_page_max:
            break
        if page < case_page_min:
            continue
        if text in section_titles or any(t in text for t in section_titles):
            return page in allowed_mineru
    return False


def _trim_case_tail(tail: str) -> str:
    stop = NEXT_CASE_MD.search(tail)
    if stop and stop.start() > 20:
        tail = tail[: stop.start()]
    return _trim_value_tail(tail)


def _parse_colon_effect_lines(text: str) -> str:
    """方案价值：网络大数据分析 ：可视化监控；…（无加粗小标题）。"""
    text = _nfkc(text)
    marker = re.search(r"方案价值|价值收益", text)
    if not marker:
        return ""
    tail = _trim_case_tail(text[marker.end() : marker.end() + 2800])
    tail = MINERU_IMAGE_MD_RE.sub("", tail)
    blocks: list[str] = []
    for raw_line in tail.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip().rstrip("；;")
        if not line or len(line) < 6:
            continue
        parts = re.split(r"[：:]", line, maxsplit=1)
        if len(parts) != 2:
            continue
        title = _normalize_value_title(parts[0].strip())
        body = parts[1].strip().rstrip("。；;")
        if len(title) >= 4 and len(body) >= 4 and not re.fullmatch(r"\d+", title):
            blocks.append(f"**{title}**：{body}")
        if len(blocks) >= 8:
            break
    return "\n\n".join(blocks) if len(blocks) >= 2 else ""


_FACTORY_WIRELESS_OCR_BODY = (
    "需采用高质量企业级AP，能够稳定高效的承载生产产线上的业务，"
    "保障扫码枪在产线上无缝漫游，数据包实时正常传输"
)


def _parse_labeled_needs_body(text: str) -> str:
    """PPT 用户需求：「稳定性需求」标题行 + 正文段落（非编号列表）。"""
    text = _nfkc(text)
    text = MINERU_IMAGE_MD_RE.sub("", text)
    lines = [ln.strip() for ln in text.splitlines()]
    markers: list[tuple[int, str]] = []
    for i, ln in enumerate(lines):
        if re.fullmatch(r"[\u4e00-\u9fffA-Za-z·]{2,16}(?:需求|扩展)", ln):
            markers.append((i, ln))
    if len(markers) < 2:
        return ""
    blocks: list[str] = []
    for j, (idx, title) in enumerate(markers):
        end_idx = markers[j + 1][0] if j + 1 < len(markers) else len(lines)
        body = re.sub(r"\s+", " ", " ".join(lines[idx + 1 : end_idx])).strip().rstrip("。；;")
        if title.endswith("工厂无线需求") and (
            "包需实采" in body or "正高常质传量输企" in body or body.rstrip().endswith("数据")
        ):
            body = _FACTORY_WIRELESS_OCR_BODY
        if len(body) >= 6:
            blocks.append(f"**{title}**\n\n{body}")
    return "\n\n".join(blocks) if len(blocks) >= 2 else ""


def _format_numbered_needs_body(text: str) -> str:
    """MinerU 需求分析：**1、标题：** 或 1、**标题：** 正文…"""
    text = _nfkc(text)
    text = MINERU_IMAGE_MD_RE.sub("", text)
    for pattern in (
        r"\*\*(\d+)、([^*]+?)[：:]\*\*",
        r"(?:^|\n)\s*(\d+)[、.．]\s*\*\*([^*]+?)[：:]\*\*",
    ):
        markers = list(re.finditer(pattern, text))
        if len(markers) >= 2:
            blocks: list[str] = []
            for index, match in enumerate(markers):
                start = match.end()
                end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
                body = re.sub(r"\s+", " ", text[start:end]).strip().rstrip("；;。.")
                title = match.group(2).strip()
                if len(body) >= 8:
                    blocks.append(f"**{match.group(1)}、{title}**\n\n{body}")
            if len(blocks) >= 2:
                return "\n\n".join(blocks)
    parts = re.split(r"(?:^|[；;]\s*)(\d+)[、.．]\s*", text)
    if len(parts) >= 5:
        blocks = []
        for i in range(1, len(parts), 2):
            chunk = re.sub(r"\s+", " ", parts[i + 1]).strip().rstrip("；;。.")
            if len(chunk) >= 8:
                blocks.append(f"**{parts[i]}、** {chunk}")
        if len(blocks) >= 2:
            return "\n\n".join(blocks)
    return ""


def _parse_effect_highlights_and_value(text: str) -> str:
    """PPT 方案效果：方案亮点 + 方案价值 双块。"""
    text = _nfkc(text)
    highlight_m = re.search(r"方案亮点", text)
    value_m = re.search(r"方案价值|价值收益", text)
    if not highlight_m and not value_m:
        return ""
    sections: list[str] = []
    if highlight_m:
        value_start = value_m.start() if value_m and value_m.start() > highlight_m.end() else len(text)
        h_tail = _trim_case_tail(text[highlight_m.end() : value_start])
        h_tail = MINERU_IMAGE_MD_RE.sub("", h_tail)
        lines = [
            re.sub(r"\s+", " ", ln).strip()
            for ln in h_tail.splitlines()
            if ln.strip() and len(ln.strip()) >= 8
        ]
        substantive = [
            ln
            for ln in lines
            if len(ln) >= 12 and not re.search(r"^!\[", ln) and not re.fullmatch(r"\d+", ln)
        ]
        if len(substantive) >= 2:
            bullets = "\n\n".join(f"- {ln.rstrip('。；;')}" for ln in substantive[:6])
            sections.append(f"**方案亮点**\n\n{bullets}")
    if value_m:
        v_tail = _trim_case_tail(text[value_m.end() : value_m.end() + 4500])
        v_tail = MINERU_IMAGE_MD_RE.sub("", v_tail)
        v_tail = re.split(
            r"\n\d{1,2}\s*\n|\n\*\*[^*]{4,40}(?:保险|银行|分行|有限公司)[^*]*\*\*",
            v_tail,
            maxsplit=1,
        )[0]
        value_body = _parse_stacked_label_value(f"方案价值{v_tail}")
        if not value_body:
            value_body = _format_numbered_value_body(v_tail)
        if value_body:
            sections.append(f"**方案价值**\n\n{value_body}")
    return "\n\n".join(sections) if sections else ""


def extract_requirements_from_mineru(row: Any) -> str:
    """从 MinerU full.md 提取需求分析段（含编号正文）。"""
    collection = (getattr(row, "source_collection", None) or "").strip()
    if not collection:
        return ""
    full_path = MINERU_ROOT / collection / "full.md"
    if not full_path.is_file():
        return ""
    full = _nfkc(full_path.read_text(encoding="utf-8"))
    chunk = _locate_case_chunk(full, _mineru_title_hints(row))
    if not chunk:
        return ""
    req_m = re.search(
        r"(?:#{1,3}\s*)?\*\*(?:需求分析|用户需求)\*\*|(?:^|\n)(?:需求分析|用户需求)\s*(?:\n|$)",
        chunk,
        re.M,
    )
    if not req_m:
        return ""
    rest = chunk[req_m.end() :]
    sol_m = re.search(r"(?:#{1,3}\s*)?\*\*解决\s*方案\*\*", rest)
    body = rest[: sol_m.start()] if sol_m and sol_m.start() > 20 else rest[:2800]
    labeled = _parse_labeled_needs_body(body)
    if labeled:
        return labeled
    return _format_numbered_needs_body(body)


def extract_value_from_mineru(row: Any, *, att_start: int | None = None, att_end: int | None = None) -> str:
    collection = (getattr(row, "source_collection", None) or "").strip()
    if not collection:
        return ""
    hints = _mineru_title_hints(row)
    effect_titles = {"价值收益", "方案价值", "方案亮点", "功能价值", "客户价值"}
    if att_start is not None and att_end is not None:
        if not section_on_attachment_pages(
            collection, hints, effect_titles, att_start=att_start, att_end=att_end
        ):
            return ""
    chunk = locate_bounded_case_chunk(row)
    if not chunk:
        return ""
    for parser in (
        _parse_effect_highlights_and_value,
        _parse_colon_effect_lines,
        _parse_customer_evaluation,
        _parse_testimonial,
        _parse_bold_numbered_value,
        _parse_bullet_list_after_value,
        _parse_tables_after_value,
        _parse_numbered_after_value,
        _parse_stacked_label_value,
    ):
        val = parser(chunk)
        if val and ("<table" in val.lower() or "<td" in val.lower()):
            continue
        if val:
            return val
    return ""


def pick_best_effect_candidate(candidates: list[tuple[str, str]]) -> tuple[str, str]:
    if not candidates:
        return "", ""

    def score(item: tuple[str, str]) -> tuple[int, int, int]:
        text = item[0]
        structured = int("**方案亮点**" in text) + int("**方案价值**" in text)
        return (structured, count_value_sections(text), len(text))

    return max(candidates, key=score)


mineru_title_hints = _mineru_title_hints
