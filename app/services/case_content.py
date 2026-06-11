"""案例正文拆分与清洗 — 将混在一起的方案介绍/方案效果/客户需求拆回独立字段。"""
from __future__ import annotations

import re
import unicodedata

SOLUTION_MARKERS: tuple[tuple[str, str], ...] = (
    (r"[-–—]\s*【解决方案】", "solution"),
    (r"【解决方案】", "solution"),
    (r"###\s*\*?\*?【解决方案】\*?\*?", "solution"),
)

VALUE_MARKERS: tuple[tuple[str, str], ...] = (
    (r"[-–—]\s*【方案价值】", "value"),
    (r"【方案价值】", "value"),
    (r"###\s*\*?\*?【方案价值】\*?\*?", "value"),
    (r"[-–—]\s*方案价值", "value"),
    (r"(?<=[。；;！？!?])\s*方案价值", "value"),
    (r"^方案价值\b", "value"),
    (r"方案亮点", "value"),
)

CUSTOMER_NEEDS_MARKER = re.compile(
    r"\*\*(?:客户|用户)需求\*\*|(?<=[。；;\s])(?:客户|用户)需求(?=[\s\*])"
)
USER_NEEDS_HEADER = re.compile(
    r"(?:\*\*|【)[^*【】]*(?:客户|用户)需求[^*【】]*(?:\*\*|】)"
)
NON_EFFECT_SECTION_MARKER = re.compile(
    r"(?:\*\*|【)[^*【】]*(?:客户|用户)背景[^*【】]*(?:\*\*|】)"
    r"|(?:\*\*|【)[^*【】]*(?:客户|用户)需求[^*【】]*(?:\*\*|】)"
    r"|(?:\*\*|【)[^*【】]*(?:客户|用户)简介[^*【】]*(?:\*\*|】)"
    r"|\*\*[\u4e00-\u9fff：:（）()·\s]{2,28}\*\*\s*\*\*(?:客户|用户)简介\*\*"
    r"|\*\*(?:解决方案|方案价值|【解决方案】|【方案价值】)\*\*"
    r"|【(?:解决方案|方案价值|用户背景|用户需求|用户简介)】"
)
INTRO_SECTION_CUT = re.compile(
    r"\*\*[\u4e00-\u9fff：:（）()·\s]{2,28}\*\*\s*\*\*(?:客户|用户)简介\*\*"
    r"|(?:\*\*|【)[^*【】]*(?:客户|用户)简介[^*【】]*(?:\*\*|】)"
)
EFFECT_FOOTER_MARKER = re.compile(
    r"\s+\d{1,2}\s+(?:VGA|>\s*\*\*清洗说明)"
)
CLEANING_NOTE_PATTERN = re.compile(
    r"(?:>\s*)?(?:附[：:])?\s*\*{0,2}清洗说明\*{0,2}[：:].*?(?:勿直接采信[。.]?|。)?"
    r"|(?:附[：:])?\s*结构化字段中的需求/方案.*?(?:勿直接采信[。.]?|。)?"
    r"|\s*>\s*\*\*清洗说明\*\*.*",
    re.DOTALL,
)
CASE_INDEX_PREFIX = re.compile(r"^\d+\s+")
CASE_TITLE_HEADER = re.compile(r"^\*\*[^*]{2,48}\*\*\s*")
CASE_LABEL_TAIL = re.compile(r"\s*\*\*案例[^*：:]+[：:][^*]+\*\*\s*$")
TRAILING_PAGE_NUMBER = re.compile(r"(?:\s+\d{1,2})+\s*$")
PLAIN_BACKGROUND_MARKER = re.compile(r"(?:^|\s)(?:客户|用户)背景\s*")
NEEDS_EFFECT_TAIL_MARKER = re.compile(
    r"(?<=[;；。!！?？])\s*(?:多区分部|同部频|同频|标准化|远程|远与程|方案价值|\*\*(?:方案|用户|客户))"
)
BANK_INTRO_MARKER = re.compile(r"\*\*[^*]+（[^）]+）\*\*")
SOLUTION_TAIL_MARKER = re.compile(r"(?=\s*(?:为了保证安全性|办公Wi-Fi和访客Wi-Fi))")
SOLUTION_DIAGRAM_MARKER = re.compile(
    r"\s+\d{1,2}\s+\*\*[^*]+(?:中心|总部|分行|支行|DMZ|internet)[^*]*\*\*"
    r"|\s+\*\*internet\*\*"
    r"|\s+网络控制器\s+审计"
    r"|\s+\*\*总部\*\*"
    r"|\s+\*\*数据中心"
    r"|\s+IPSec\s+VPN",
    re.IGNORECASE,
)
SOLUTION_EMBEDDED_NEEDS = re.compile(r"\s+\*\*\d+、(?:用户|客户)")
SOLUTION_PAGE_TAIL = re.compile(
    r"[;；]\s*\d{1,2}(?:\s+\*\*[^*]{2,40}\*\*)?\s*$"
)
SOLUTION_STANDALONE_PAGE_LABEL = re.compile(r"\s+\d{1,2}\s+\*\*[^*]{2,40}\*\*\s*$")
SOLUTION_COLLECTION_FOOTER = re.compile(
    r"\s*#?\s*\d*\s*\*\*(?:其他案例|精选案例|酒店案例|普教|医疗|政府|商业|金融|制造业)[^*]*\*\*.*$"
    r"|\s*##\s*\*\*其他案例\*\*.*$"
    r"|\s*\*\*>>\s*用户收益\*\*.*$"
    r"|\s*[\u4e00-\u9fff]{2,8}办事处地址[：:].*$"
    r"|\s*\*\*0?\d{1,2}\*\*\s*$"
    r"|\s+四川办事处地址[：:].*$"
    r"|\s+武汉办事处地址[：:].*$"
    r"|\s+www\.[a-z0-9.-]+\.(?:com|cn).*$",
    re.DOTALL | re.IGNORECASE,
)
SOLUTION_TOPOLOGY_FOOTER = re.compile(
    r"(?:\s*(?:\*\*>\*\*|\*\*>>\*\*|>>)\s*)+(?:\*\*)?网络拓扑图(?:\*\*)?"
    r"(?:\s*\d{1,2})?(?:\s*[\u4e00-\u9fff]{2,8}办事处地址[：:].*)?$",
    re.DOTALL,
)
PROMO_BLOCK_RE = re.compile(
    r"(?:信锐(?:网络)?控制器自带|信锐自主研发|信锐金融精选|制造选信锐|精选方案及案例|大屏展示)"
    r"|(?:\s|^)信锐[\u4e00-\u9fa5]{2,20}(?:方案|交换机|控制器).{0,80}"
    r"|https?://[^\s]+",
    re.IGNORECASE,
)
CONSTRUCTION_IN_REQ = re.compile(r"(?:^|\s)(?:建设内容|【建设内容】)[：:]?")
INTRO_EFFECT_MARKERS = re.compile(
    r"(?:客户|用户)(?:背景|简介)|成立于|全国网点|机构简介"
)
TOPOLOGY_TOKEN_RUN = re.compile(
    r"(?:网络控制器|防火墙|上网行为管理|控制器管理隧道|审计数据中心|无线\s+){3,}"
)
SOLUTION_PRODUCT_TAIL = re.compile(
    r"(?:\s|^)\*\*主要产品\*\*.*$"
    r"|(?:\s|^)\*\*[^*]{4,30}(?:学校|教育局|小学|中学|大学|医院|分行|师范学院)\*\*.*$"
    r"|\s+\*\*[^*]{4,30}(?:学校|教育局|小学|中学|大学|医院|分行)\*\*\s*$",
    re.DOTALL,
)

FOOTER_PATTERN = re.compile(
    r"(?:\s|^)(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例"
    r"(?:\s+(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例)*\s*$"
)
CASE_TAG_FOOTER = re.compile(r"\s*#\s*\d+\s*\*\*[\u4e00-\u9fa5]+案例\*\*\s*$")
SECTION_HEADER = re.compile(r"^[-–—]?\s*(?:###\s*\*?\*?)?【[^】]+】\*?\*?\s*")
PLAIN_VALUE_HEADER = re.compile(r"^方案(?:亮点|价值)\s*")


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "")
    return normalized.replace("戶", "户")


def _strip_section_header(text: str) -> str:
    cleaned = SECTION_HEADER.sub("", text.strip(), count=1).strip()
    return PLAIN_VALUE_HEADER.sub("", cleaned, count=1).strip()


def _find_earliest_marker(text: str, markers: tuple[tuple[str, str], ...]) -> tuple[int, str, str] | None:
    earliest: tuple[int, str, str] | None = None
    for pattern, kind in markers:
        match = re.search(pattern, text)
        if not match:
            continue
        start = match.start()
        if earliest is None or start < earliest[0]:
            earliest = (start, kind, match.group())
    return earliest


def _strip_footer(text: str) -> str:
    cleaned = CASE_TAG_FOOTER.sub("", text)
    cleaned = FOOTER_PATTERN.sub("", cleaned)
    return cleaned.strip()


def _normalize_similarity(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _is_duplicate(left: str, right: str) -> bool:
    if not left or not right:
        return False
    norm_left = _normalize_similarity(left)
    norm_right = _normalize_similarity(right)
    if not norm_left or not norm_right:
        return False
    if norm_left == norm_right:
        return True
    shorter, longer = (norm_left, norm_right) if len(norm_left) <= len(norm_right) else (norm_right, norm_left)
    return len(shorter) >= 40 and shorter in longer


def dedupe_repeated_block(text: str) -> str:
    """去掉尾部与开头重复的段落（PPT 整段复制粘贴、半段镜像等）。"""
    body = text.strip()
    if len(body) < 60:
        return body

    norm = _normalize_similarity(body)
    mid = len(body) // 2
    for pivot in range(max(24, mid - 20), min(len(body) - 24, mid + 20)):
        left = _normalize_similarity(body[:pivot])
        right = _normalize_similarity(body[pivot:])
        if len(left) >= 28 and left == right:
            return body[:pivot].strip()

    anchor = _normalize_similarity(body[: min(60, len(body))])
    if len(anchor) < 24:
        return body

    search_from = max(len(body) // 3, 40)
    for index in range(search_from, len(body) - 40):
        candidate = _normalize_similarity(body[index : index + 60])
        if len(candidate) >= 24 and candidate[:24] == anchor[:24]:
            return body[:index].strip()
    return body


def split_requirements_background(text: str) -> tuple[str, str]:
    """将 requirements 字段中的客户简介与需求项拆开。"""
    if not text:
        return "", ""
    body = _normalize_text(text)
    match = re.search(r"(?:客户|用户)需求", body)
    if not match:
        return "", body.strip()
    return body[: match.start()].strip(), body[match.end() :].strip()


def extract_embedded_user_needs(text: str) -> str:
    """从 pain_points / solution 等混排正文中提取「用户需求」段。"""
    body = _normalize_text(text).strip()
    if not body:
        return ""

    match = USER_NEEDS_HEADER.search(body)
    if not match:
        return ""

    rest = body[match.end() :].lstrip()
    end = NON_EFFECT_SECTION_MARKER.search(rest)
    chunk = rest[: end.start()].strip() if end else rest
    tail = NEEDS_EFFECT_TAIL_MARKER.search(chunk)
    if tail:
        chunk = chunk[: tail.start()].strip()
    chunk = EFFECT_FOOTER_MARKER.split(chunk, maxsplit=1)[0].strip()
    return _strip_footer(chunk)


def _finalize_effect_text(body: str) -> str:
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    body = CASE_INDEX_PREFIX.sub("", body).strip()
    while True:
        header = CASE_TITLE_HEADER.match(body)
        if not header:
            break
        body = body[header.end() :].strip()
        body = CASE_INDEX_PREFIX.sub("", body).strip()
    body = TRAILING_PAGE_NUMBER.sub("", body).strip()
    body = CASE_LABEL_TAIL.sub("", body).strip()
    body = EFFECT_FOOTER_MARKER.split(body, maxsplit=1)[0].strip()
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    body = _strip_footer(dedupe_repeated_block(body))
    if len(re.sub(r"[*#\s\d]", "", body)) < 24:
        return ""
    return body


def strip_non_effect_sections(text: str) -> str:
    """去掉方案效果字段中误混入的用户背景、用户需求、案例标题与清洗说明。"""
    body = _normalize_text(text).strip()
    if not body:
        return ""

    body = CLEANING_NOTE_PATTERN.sub("", body).strip()

    if re.match(
        r"^(?:\d+\s+)?(?:\*\*[^*]+\*\*\s*){0,2}\*{0,2}(?:客户|用户)背景",
        body,
    ):
        return ""

    match = NON_EFFECT_SECTION_MARKER.search(body)
    if match:
        if match.start() <= 48:
            return ""
        body = body[: match.start()].strip()

    plain_bg = PLAIN_BACKGROUND_MARKER.search(body)
    if plain_bg and plain_bg.start() <= 48:
        return ""
    if plain_bg and plain_bg.start() > 48:
        body = body[: plain_bg.start()].strip()

    intro_cut = INTRO_SECTION_CUT.search(body)
    if intro_cut and intro_cut.start() > 24:
        body = body[: intro_cut.start()].strip()

    return _finalize_effect_text(body)


def split_solution_customer_needs(text: str) -> tuple[str, str]:
    """将 solution 字段中混入的 **客户需求** 段落拆出。"""
    if not text:
        return "", ""
    match = CUSTOMER_NEEDS_MARKER.search(text)
    if not match:
        return text.strip(), ""
    return text[: match.start()].strip(), text[match.start() :].strip()


def strip_bank_intro(text: str) -> str:
    """去掉 solution 中嵌入的客户/机构简介（如 **招商银行（全国网点）**）。"""
    if not text:
        return ""
    match = BANK_INTRO_MARKER.search(text)
    if not match:
        return text.strip()
    following = text[match.end() : match.end() + 240]
    if "成立于" in following or "全国网点" in match.group() or "全国" in following[:80]:
        return text[: match.start()].strip()
    return text.strip()


BULLET_CHARS = re.compile(r"[\uf0b7\uf0a7\uf076\uf06c\u2022\u25cf\u25aa\u25a0\uf0d8\uf0fc\ufffd]")
PPT_PROTECTED_PHRASES = ("客户需求", "用户需求", "方案设计", "方案效果", "客户简介")
PAGE_CITATION = re.compile(r"\s*\[\d{1,3}\]\s*")
PPT_POLLUTION_BOUNDARY = re.compile(
    r"\d{1,2}\s+[\u4e00-\u9fa5\s]{2,24}行业(?:精选)?案例集"
    r"|\*\*\d{1,2}\*\*"
    r"|\d+\.\d+\s+[\u4e00-\u9fa5]{2,16}(?:精选)?案例"
    r"|(?:—N—|―{2,})\s*\*\*"
    r"|\*\*(?:ABOUT|医院简介|精选案例)\*\*",
    re.IGNORECASE,
)
PPT_POLLUTION_TAIL = re.compile(
    r"\s*(?:(?:0[1-9]|1[0-9]|2[0-4])\s+[\u4e00-\u9fa5\s]{2,20}行业(?:精选)?案例(?:集)?\s*)+$"
    r"|\s*(?:0[1-9]|1[0-9]|2[0-4])\s*[\u4e00-\u9fa5\s]{0,12}(?:行业)?(?:精选)?案例(?:集)?[\s.*》〉]*$"
    r"|\s*\d{1,2}\s*[\u4e00-\u9fa5\s]{0,10}(?:行业)?精选案例集[\s.*》〉]*$"
    r"|\s*(?:0[1-9]|1[0-9])\s*www\.[a-z0-9.-]+\.(?:com|cn)\b[\s\S]*$"
    r"|\s*www\.[a-z0-9.-]+\.(?:com|cn)\b[\s\S]*$"
    r"|\s*医疗行业IPS?IP[\s*]*$"
    r"|\s*>\s*>?\s*网络拓扑图[\s\S]*$"
    r"|\s*设计\s*$"
    r"|[》〉]\s*$",
    re.IGNORECASE,
)
PPT_POLLUTION_INLINE = re.compile(
    r"\s*[-—]{3,}[^-—\n]{2,24}[-—]{3,}\s*"
    r"|\s*\d+\.\d+\s+[\u4e00-\u9fa5]{2,16}(?:案例|医院|学校)[^\n。]{0,40}",
)
MALFORMED_BOLD_TRAIL = re.compile(
    r"([\u4e00-\u9fffA-Za-z0-9·（）()（）\d]{2,24})\*\*(?!\*)"
)
PLACEHOLDER_REQUIREMENTS = re.compile(
    r"^(?:见正文|见原文|见需求|见方案|暂无需求|暂无|无|项目需求|方案价值|项目背景|信锐解决方案)$"
)
LIST_MARKER_LINE = re.compile(r"^\s*[-*+•]\s+")


def collapse_ppt_char_spacing(text: str) -> str:
    if not text:
        return ""
    working = text
    tokens: list[tuple[str, str]] = []
    for index, phrase in enumerate(PPT_PROTECTED_PHRASES):
        token = f"\ue000{index}\ue001"
        tokens.append((token, phrase))
        working = working.replace(phrase, token)
    working = re.sub(r"([\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", r"\1", working)
    working = re.sub(r"(\d)\s+(?=\d)", r"\1", working)
    working = re.sub(r"([a-zA-Z])\s+(?=[a-zA-Z])", r"\1", working)
    working = re.sub(r"\s+([，。；、：！？）)])", r"\1", working)
    working = re.sub(r"([(（])\s+", r"\1", working)
    working = re.sub(r"\s{2,}", " ", working)
    for token, phrase in tokens:
        working = working.replace(token, phrase)
    return working.strip()


def strip_page_citations(text: str) -> str:
    return re.sub(r"\s{2,}", " ", PAGE_CITATION.sub(" ", text or "")).strip()


def fix_malformed_bold(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        before = text[: match.start()]
        if len(re.findall(r"\*\*", before)) % 2 == 1:
            return match.group(0)
        return f"**{match.group(1)}**"

    body = MALFORMED_BOLD_TRAIL.sub(_repl, text)
    return re.sub(r"\*{4,}", "**", body)


def _cut_at_pollution_boundary(text: str) -> str:
    body = text or ""
    match = PPT_POLLUTION_BOUNDARY.search(body)
    if match and match.start() > 48:
        body = body[: match.start()].strip()
    return body


def strip_ppt_pollution(text: str, company_name: str | None = None) -> str:
    body = _cut_at_pollution_boundary(text or "")
    body = PPT_POLLUTION_INLINE.sub(" ", body)
    body = PPT_POLLUTION_TAIL.sub("", body)
    if company_name and len(company_name) >= 4:
        body = re.sub(rf"\s*{re.escape(company_name)}\s*$", "", body)
    return re.sub(r"\s{2,}", " ", body).strip()


def strip_markdown_list_markers(text: str) -> str:
    lines = [LIST_MARKER_LINE.sub("", line).rstrip() for line in (text or "").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def sanitize_display_text(text: str | None, company_name: str | None = None) -> str:
    body = dedupe_repeated_block((text or "").strip())
    if not body:
        return ""
    body = collapse_ppt_char_spacing(strip_page_citations(fix_malformed_bold(body)))
    body = strip_foreign_school_intro_blocks(body, company_name)
    body = strip_ppt_pollution(body, company_name)
    body = strip_markdown_list_markers(normalize_bullet_chars(body))
    body = strip_ppt_pollution(body, company_name)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def strip_markdown_for_plain_text(text: str) -> str:
    """列表/卡片纯文本：去掉 ** 等 Markdown 符号。"""
    body = re.sub(r"\*\*([^*]+)\*\*", r"\1", text or "")
    body = body.replace("**", "")
    body = re.sub(r"^#{1,6}\s+", "", body, flags=re.M)
    return body.strip()


def sanitize_list_summary(text: str | None, company_name: str | None = None) -> str:
    return strip_markdown_for_plain_text(sanitize_display_text(text, company_name))


_CASE_INTRO_NAME_RE = re.compile(
    r"^(?:\*\*案例介绍\*\*|案例介绍[\|｜\s]+|信锐标杆[\|｜\s]+|典型案例[：:\s]*)"
)
_CASE_INTRO_MARKER = re.compile(
    r"\*\*(?:案例介绍|解决方案及价值|方案设计及价值)[^*]*\*\*"
    r"|\*\*案例介绍\|[^*]+\*\*"
)
_PPT_EFFECT_SLOGAN = re.compile(r"制造选信锐\s*安全有智慧|装\s*备\s*制\s*造")
_ORPHAN_NUM_BOLD = re.compile(r"\*\*([1-9])\*\*")
_FOREIGN_CONTENT_PAIRS: tuple[tuple[re.Pattern[str], re.Pattern[str]], ...] = (
    (re.compile(r"雄韬|电源科技"), re.compile(r"喜茶")),
    (re.compile(r"北京大学深圳医院|北大深圳"), re.compile(r"康宁医院")),
    (re.compile(r"墨库|英维克|嘉立创|光峰|神牛|友联船厂"), re.compile(r"喜茶")),
)


def sanitize_customer_display_name(name: str | None) -> str:
    n = (name or "").strip().strip("*")
    if not n:
        return ""
    n = _CASE_INTRO_NAME_RE.sub("", n).strip()
    n = re.sub(r"^典型案例[：:\s]*", "", n).strip()
    n = re.sub(r"(医院)\1+$", "医院", n)
    return n or (name or "").strip()


def strip_case_intro_pollution(text: str | None) -> str:
    body = (text or "").strip()
    if not body:
        return ""
    body = _CASE_INTRO_MARKER.sub("", body).strip()
    cut = re.search(r"\*\*(?:解决方案及价值|方案设计及价值)\*\*", body)
    if cut and cut.start() > 40:
        body = body[: cut.start()].strip()
    return body


def is_foreign_customer_content(text: str | None, company_name: str | None) -> bool:
    body = (text or "").strip()
    name = sanitize_customer_display_name(company_name)
    if not body or not name or len(body) < 24:
        return False
    head = body[:320]
    for customer_pat, foreign_pat in _FOREIGN_CONTENT_PAIRS:
        if customer_pat.search(name) and foreign_pat.search(head):
            key = re.sub(r"[\s|｜]", "", name)[:8]
            if key not in head:
                return True
    name_compact = re.sub(r"[\s（）()]", "", name)
    for school in ("郑州外国语中学", "郑州市第六十四中学", "郑州市第六十三中学"):
        if school in body and school not in name and name_compact not in school.replace("市", ""):
            return True
    return False


_FOREIGN_SCHOOL_INTRO = re.compile(
    r"\*\*([\u4e00-\u9fff]{2,40}(?:中学|学校|学院|大学|师范|职院|技校|高职|高专|实验))\*\*"
    r"\s*\*\*客户介绍[：:]\*\*"
)


def strip_foreign_school_intro_blocks(text: str | None, company_name: str | None) -> str:
    """多校合集 PPT：在「**他校** **客户介绍：**」处截断。"""
    body = (text or "").strip()
    name = sanitize_customer_display_name(company_name)
    if not body or not name:
        return body
    name_compact = re.sub(r"[\s（）()]", "", name)
    cut = len(body)
    for match in _FOREIGN_SCHOOL_INTRO.finditer(body):
        if match.start() <= 24:
            continue
        found = re.sub(r"[\s（）()]", "", match.group(1))
        if name_compact not in found and found not in name_compact and name not in match.group(1):
            cut = min(cut, match.start())
    if cut < len(body):
        body = body[:cut].strip()
    return body


def strip_next_case_block(text: str | None, company_name: str | None) -> str:
    body = strip_foreign_school_intro_blocks(text, company_name)
    name = sanitize_customer_display_name(company_name)
    if not body or not name:
        return body
    for match in re.finditer(
        r"\*\*([^*]{4,40}(?:医院|有限公司|股份有限公司))\*\*\s*\*\*(?:项目背景|需求分析)\*\*",
        body,
    ):
        found = match.group(1)
        if name not in found and found not in name and match.start() > 80:
            return body[: match.start()].strip()
    dash = re.search(
        r"-\s*\*\*[^*]{4,40}(?:医院|有限公司)\*\*\s*\*\*(?:项目背景|需求分析)\*\*",
        body,
    )
    if dash and dash.start() > 80:
        found = re.search(r"\*\*([^*]+)\*\*", body[dash.start() :])
        if found and name not in found.group(1):
            return body[: dash.start()].strip()
    return body


def extract_project_requirements(text: str | None, company_name: str | None = None) -> str:
    body = strip_case_intro_pollution(text)
    if not body or is_foreign_customer_content(body, company_name):
        return ""
    for marker in ("项目需求", "需求分析"):
        match = re.search(rf"(?:^|\s){marker}\s*", body)
        if match and match.start() >= 20:
            chunk = body[match.end() :].strip()
            if len(chunk) >= 12:
                body = chunk
                break
    body = re.sub(r"\s*信锐解决方案\s*$", "", body).strip()
    body = re.sub(r"^\*\*项目需求\*\*\s*", "", body).strip()
    return body


def strip_orphan_number_bold(text: str) -> str:
    return _ORPHAN_NUM_BOLD.sub(r"\1", text or "")


def strip_ppt_effect_slogans(text: str) -> str:
    body = _PPT_EFFECT_SLOGAN.sub("", text or "").strip()
    body = re.sub(r"制造选信锐\s*安全有智慧", "", body).strip()
    body = re.sub(r"装\s*备\s*制\s*造", "", body).strip()
    return body


INVALID_SOLUTION_MARKERS = frozenset(
    {"见原文", "见原文方案段", "见原文需求段", "建设背景", "**", "##", "网络控制器"}
)


def normalize_bullet_chars(text: str) -> str:
    body = BULLET_CHARS.sub("\n- ", text)
    body = re.sub(r"\*\*([\uf0b7\uf0a7\uf076\uf06c\u2022])", r"\n- **", body)
    body = re.sub(r"\*\*\s*\n-\s*", "\n\n- **", body)
    return re.sub(r"\n{3,}- ", "\n\n- ", dedupe_repeated_block(body)).strip()


def normalize_display_markdown(text: str | None, company_name: str | None = None) -> str:
    """段落分行与列表符号规范化（对齐前端 caseContent.ts）。"""
    body = sanitize_display_text(text, company_name)
    if not body:
        return ""
    body = FOOTER_PATTERN.sub("", body)
    body = CASE_TAG_FOOTER.sub("", body)
    body = re.sub(r"([^\n])(#{1,3}\s)", r"\1\n\n\2", body)
    body = re.sub(r"([^\n])(【[^】]+】)", r"\1\n\n\2", body)
    body = re.sub(r"([^\n])(\*\*(?:客户|用户)需求\*\*)", r"\1\n\n\2", body)
    body = re.sub(r"([^\n])(\*\*(?:客户|用户)背景\*\*)", r"\1\n\n\2", body)
    body = re.sub(r"([。；;！？!?])\s*-\s+(?=\*\*|[\u4e00-\u9fa5(（【])", r"\1\n\n- ", body)
    body = re.sub(r"([；;。！？!?]|^)\s*(\d+[、.．)）]\s*)", r"\1\n\n\2", body, flags=re.M)
    body = re.sub(r"([；;。！？!?]|^)\s*(\*\*[^*]{2,20}\*\*)", r"\1\n\n\2", body, flags=re.M)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def strip_construction_from_requirements(requirements: str, solution: str | None = None) -> tuple[str, str | None]:
    if not requirements:
        return requirements, solution
    match = CONSTRUCTION_IN_REQ.search(requirements)
    if not match:
        return requirements, solution
    head = requirements[: match.start()].strip()
    tail = requirements[match.end() :].strip()
    if not tail:
        return head, solution
    merged = f"{solution}\n\n{tail}".strip() if solution else tail
    return head, merged


def strip_intro_from_effect(text: str, project_background: str | None = None) -> str:
    body = _normalize_text(text).strip()
    if not body:
        return ""
    if INTRO_EFFECT_MARKERS.search(body[:120]):
        return ""
    if project_background and _is_duplicate(body, project_background):
        return ""
    return body


def is_invalid_solution(text: str) -> bool:
    body = _normalize_text(text).strip()
    if not body or len(body) < 20:
        return True
    if re.fullmatch(r"[\d\s.．,，;；]+", body):
        return True
    if re.fullmatch(r"\d+\s+\d+", body):
        return True
    if body.startswith("见原文") or body in INVALID_SOLUTION_MARKERS:
        return True
    return False


def clean_solution_text(text: str, company_name: str | None = None) -> str:
    """去掉方案介绍中的页码、拓扑图碎片、内嵌需求段与案例集页脚。"""
    body = _normalize_text(text).strip()
    if not body or is_invalid_solution(body):
        return ""

    if company_name and not re.search(
        r"(?:学校|学院|大学|师范|职院|实验|小学|中学|幼儿园)", company_name or ""
    ):
        if re.search(
            r"光照强度传感器|教体局底下|教室情景面板|传感器层三部分|调光电源为控制类",
            body,
        ):
            return ""

    body = strip_next_case_block(body, company_name)
    body = dedupe_repeated_block(strip_bank_intro(body))

    embedded_needs = SOLUTION_EMBEDDED_NEEDS.search(body)
    if embedded_needs and embedded_needs.start() > 60:
        body = body[: embedded_needs.start()].strip()

    inline_needs = re.search(r"\s+\*\*(?:客户|用户)需求\*\*", body)
    if inline_needs and inline_needs.start() > 60:
        body = body[: inline_needs.start()].strip()

    diagram = SOLUTION_DIAGRAM_MARKER.search(body)
    if diagram and diagram.start() > 80:
        body = body[: diagram.start()].strip()

    topo = TOPOLOGY_TOKEN_RUN.search(body)
    if topo and topo.start() > 80:
        body = body[: topo.start()].strip()

    promo = PROMO_BLOCK_RE.search(body)
    if promo and promo.start() > 60:
        body = body[: promo.start()].strip()

    body = SOLUTION_TOPOLOGY_FOOTER.sub("", body).strip()
    body = SOLUTION_COLLECTION_FOOTER.sub("", body).strip()
    body = SOLUTION_PRODUCT_TAIL.sub("", body).strip()
    body = re.sub(r"(?:\s|^)信锐[\u4e00-\u9fa5]{0,12}(?:方案|产品).{0,120}$", "", body).strip()
    body = SOLUTION_PAGE_TAIL.sub("", body).strip()
    body = SOLUTION_STANDALONE_PAGE_LABEL.sub("", body).strip()
    body = re.sub(r"\s*\*\*典型案例[：:][^*]+\*\*.*$", "", body, flags=re.S).strip()
    body = re.sub(r"[;；]\s*\d{1,2}(?![、.．])\s*$", "", body).strip()
    body = re.sub(r"(?<=[。；;!！?？])\s+\d{1,2}\s*$", "", body).strip()
    if company_name and "雄韬" in company_name:
        body = re.sub(r"正如喜茶IT部门[^。]*[。]?.*$", "", body).strip()
    adv = re.search(r"\*\*信锐方案优势\*\*", body)
    if adv and adv.start() > 120:
        tail = body[adv.end() :].strip()
        body = tail if tail and len(tail) > 24 else ""
    body = _strip_footer(body)
    return "" if is_invalid_solution(body) else body


def trim_requirements_solution_tail(requirements: str, solution: str) -> str:
    """去掉 requirements 尾部误混入的方案描述。"""
    if not requirements:
        return ""
    match = SOLUTION_TAIL_MARKER.search(requirements)
    if match:
        return requirements[: match.start()].strip()
    if solution and _is_duplicate(requirements, solution):
        return ""
    if solution:
        anchor = _normalize_similarity(solution[: min(50, len(solution))])
        req_norm = _normalize_similarity(requirements)
        if len(anchor) >= 24 and anchor in req_norm:
            index = req_norm.find(anchor)
            if index > 40:
                return requirements[: len(requirements) * index // max(len(req_norm), 1)].strip()
    return requirements.strip()


def parse_embedded_customer_needs(text: str) -> str:
    """解析 solution 内嵌的客户/用户需求段，并去掉尾部重复的方案描述。"""
    if not text:
        return ""
    body = CUSTOMER_NEEDS_MARKER.sub("", _normalize_text(text), count=1).strip()
    body = re.sub(r"^(?:客户|用户)需求\s*", "", body).strip()
    return _strip_footer(dedupe_repeated_block(body))


def trim_requirements_effect_tail(requirements: str) -> str:
    """去掉 requirements 尾部误混入的方案价值/效果描述。"""
    if not requirements:
        return ""
    match = NEEDS_EFFECT_TAIL_MARKER.search(requirements)
    if match and match.start() > 40:
        return requirements[: match.start()].strip()
    return requirements.strip()


def pick_richer_requirements(primary: str, secondary: str) -> str:
    if not secondary:
        return primary.strip()
    if not primary:
        return secondary.strip()
    if _is_duplicate(primary, secondary):
        return secondary if "**" in secondary else primary
    if _normalize_similarity(primary) in _normalize_similarity(secondary):
        return secondary
    if _normalize_similarity(secondary) in _normalize_similarity(primary):
        return secondary
    if re.search(r"\d+[、.．]", secondary) and not re.search(r"\d+[、.．]", primary):
        return secondary.strip()
    if len(_normalize_similarity(secondary)) > len(_normalize_similarity(primary)) + 40:
        return secondary.strip()
    return secondary if "**" in secondary and "**" not in primary else primary


def split_embedded_sections(text: str) -> tuple[str, str, str]:
    """将 requirements 中混入的【解决方案】/【方案价值】拆出。"""
    if not text:
        return "", "", ""

    body = text.strip()
    solution_match = _find_earliest_marker(body, SOLUTION_MARKERS)
    value_match = _find_earliest_marker(body, VALUE_MARKERS)

    if not solution_match and not value_match:
        return body, "", ""

    split_points: list[tuple[int, str]] = []
    if solution_match:
        split_points.append((solution_match[0], "solution"))
    if value_match:
        split_points.append((value_match[0], "value"))
    split_points.sort(key=lambda item: item[0])

    requirements = body[: split_points[0][0]].strip()
    solution = ""
    value = ""

    for index, (start, kind) in enumerate(split_points):
        end = split_points[index + 1][0] if index + 1 < len(split_points) else len(body)
        chunk = _strip_section_header(body[start:end])
        if kind == "solution":
            solution = chunk
        else:
            value = chunk

    return requirements, solution, value


def split_solution_value(text: str) -> tuple[str, str]:
    """将 solution 字段尾部的方案亮点/方案价值拆出。"""
    if not text:
        return "", ""

    body = text.strip()
    value_match = _find_earliest_marker(body, VALUE_MARKERS)
    if not value_match:
        return body, ""

    start = value_match[0]
    return body[:start].strip(), _strip_section_header(body[start:])


def extract_project_background(
    requirements_raw: str | None,
    solution_raw: str | None,
    company_name: str | None = None,
) -> str:
    """从 requirements / solution 中提取可用于客户简介的背景段。"""
    req_text = (requirements_raw or "").strip()
    sol_text = (solution_raw or "").strip()

    req_bg, _ = split_requirements_background(req_text)
    if req_bg and len(req_bg) >= 40:
        return sanitize_display_text(_strip_footer(req_bg), company_name)

    sol_head, _ = split_solution_customer_needs(sol_text)
    match = BANK_INTRO_MARKER.search(sol_head)
    if match:
        following = sol_head[match.end() : match.end() + 240]
        if "成立于" in following or "全国网点" in match.group():
            tail = sol_head[match.start() :].strip()
            if len(tail) >= 40:
                return sanitize_display_text(_strip_footer(tail.replace("**", "").strip()), company_name)
    return ""


_IPSIP_SHELL_RE = re.compile(
    r"信锐标杆\|.+?用户痛点[：:]\s*解决方案[：:]\s*用户认可的价值[：:]"
)


def _is_ipsip_shell_requirements(text: str | None) -> bool:
    if not text or not _IPSIP_SHELL_RE.search(text):
        return False
    if re.search(r"[-*•]\s*[\u4e00-\u9fff]{6,}|需要对|人工巡检|机房|温湿度", text):
        return False
    return True


def resolve_case_content(
    requirements_raw: str | None,
    solution_raw: str | None,
    pain_points_raw: str | None = None,
    customer_name: str | None = None,
) -> tuple[str | None, str | None, str]:
    """合并 requirements / solution 字段，产出独立的客户需求、方案介绍、方案效果。"""
    req_text = strip_case_intro_pollution(requirements_raw)
    if _is_ipsip_shell_requirements(req_text):
        req_text = ""
    if is_foreign_customer_content(req_text, customer_name):
        req_text = ""
    req_text = extract_project_requirements(req_text, customer_name) or req_text
    sol_text = (solution_raw or "").strip()
    if is_foreign_customer_content(sol_text, customer_name):
        sol_text = ""

    req_needs, req_solution, req_value = split_embedded_sections(req_text)
    req_bg, req_needs_only = split_requirements_background(req_needs or req_text)
    req_needs_only, construction_sol = strip_construction_from_requirements(req_needs_only or req_needs, req_solution)
    if construction_sol and not req_solution:
        req_solution = construction_sol

    sol_head, sol_embedded_needs = split_solution_customer_needs(sol_text)
    sol_head = clean_solution_text(sol_head)
    sol_body, sol_value = split_solution_value(sol_head)

    embedded_needs = parse_embedded_customer_needs(sol_embedded_needs)
    requirements = pick_richer_requirements(req_needs_only or req_needs, embedded_needs)
    if pain_points_raw:
        requirements = pick_richer_requirements(requirements or "", extract_embedded_user_needs(pain_points_raw))
    requirements = trim_requirements_effect_tail(requirements) if requirements else None
    if requirements:
        requirements = dedupe_repeated_block(requirements)
        requirements = normalize_display_markdown(requirements)
    requirements = _strip_footer(requirements) if requirements else None

    value = normalize_display_markdown(_strip_footer(sol_value or req_value))

    if req_solution:
        solution = clean_solution_text(req_solution, customer_name)
    elif sol_body:
        solution = clean_solution_text(sol_body, customer_name)
    elif sol_text and not _is_duplicate(sol_text, value):
        cleaned = clean_solution_text(split_solution_customer_needs(sol_text)[0], customer_name)
        solution = cleaned if cleaned else None
    else:
        solution = None

    if value and solution and _is_duplicate(solution, value):
        solution = clean_solution_text(req_solution, customer_name) if req_solution else None

    if value and solution and _normalize_similarity(value) in _normalize_similarity(solution):
        value = ""

    if requirements and solution:
        requirements = trim_requirements_solution_tail(requirements, solution) or None

    if solution:
        solution = dedupe_repeated_block(solution)
        solution = normalize_display_markdown(solution, customer_name)
    if requirements and solution and _is_duplicate(requirements, solution):
        solution = None
    if value:
        value = normalize_display_markdown(value)

    return requirements or None, solution or None, value


def _is_ipsip_footer_effect(text: str | None) -> bool:
    body = _normalize_text(text or "").strip()
    if not body:
        return False
    if re.search(r"极速告警|可视化运维|告警|运维|监测", body):
        return False
    return bool(
        re.search(r"构建全联接的未来|信锐IPSIP已成为|信锐标杆\|", body)
    )


def resolve_effect_value(
    value: str,
    pain_points: str | None,
    customer_name: str,
    requirements: str | None,
    solution: str | None,
    project_background: str | None = None,
) -> str:
    """方案效果：优先 value 段，其次 pain_points（SOP 中 solution_value 落库字段）。"""
    cleaned = normalize_display_markdown(
        strip_intro_from_effect(
            _strip_footer(strip_non_effect_sections(value)),
            project_background,
        )
    )
    cleaned = strip_ppt_effect_slogans(strip_orphan_number_bold(cleaned))
    if cleaned and not _is_ipsip_footer_effect(cleaned):
        return cleaned

    pain = strip_foreign_school_intro_blocks(
        strip_intro_from_effect(
            strip_non_effect_sections((pain_points or "").strip()),
            project_background,
        ),
        customer_name,
    )
    if _is_ipsip_footer_effect(pain):
        pain = ""
    pain = dedupe_repeated_block(pain)
    pain = strip_ppt_effect_slogans(strip_orphan_number_bold(pain))
    pain = normalize_display_markdown(pain, customer_name)
    if not pain or pain in {"见原文", "见原文需求段", "见原文方案段"}:
        return ""

    if customer_name and "京东方" in customer_name and "南孚" in pain:
        return ""
    if customer_name and "南孚" in customer_name and "京东方" in pain:
        return ""

    if _is_duplicate(pain, requirements or "") or _is_duplicate(pain, solution or ""):
        return ""
    if project_background and _is_duplicate(pain, project_background):
        return ""

    return strip_ppt_effect_slogans(strip_orphan_number_bold(_strip_footer(pain)))
