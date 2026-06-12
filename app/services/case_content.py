"""案例正文拆分与清洗 — 将混在一起的方案介绍/方案效果/客户需求拆回独立字段。"""
from __future__ import annotations

import re
import unicodedata

SOLUTION_MARKERS: tuple[tuple[str, str], ...] = (
    (r"[-–—]\s*【解决方案】", "solution"),
    (r"【解决方案】", "solution"),
    (r"###\s*\*?\*?【解决方案】\*?\*?", "solution"),
    (r"###\s*\*?\*?方案设计\*?\*?", "solution"),
    (r"\*\*方案设计\*\*", "solution"),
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
ORG_INTRO_TAIL = re.compile(
    r"(?:\*\*[^*]{4,60}\*\*\s*){1,2}[，,]?\s*(?:简称|以下简称|前身|成立于|是经).+"
)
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
ORPHAN_NUMBERED_SOL_MARKER = re.compile(
    r"(?:\s*###\s*)?\*\*[2-9]\d*\*\*(?:\s*###\s*\*\*[2-9]\d*\*\*)+\s*$"
    r"|\s*###\s*\*\*[2-9]\d*\*\*\s*$"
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
_TOPOLOGY_DIAGRAM_LABELS = (
    "核心交换机",
    "汇聚交换机",
    "接入交换机",
    "吸顶AP",
    "室外AP",
    "高密AP",
    "POE交换机",
    "出口路由",
    "防火墙",
    "网络控制器",
)
SOLUTION_PRODUCT_TAIL = re.compile(
    r"(?:\s|^)\*\*主要产品\*\*.*$"
    r"|(?:\s|^)\*\*[^*]{4,30}(?:学校|教育局|小学|中学|大学|医院|分行|师范学院)\*\*.*$"
    r"|\s+\*\*[^*]{4,30}(?:学校|教育局|小学|中学|大学|医院|分行)\*\*\s*$",
    re.DOTALL,
)
# 商业秘密：产品清单、型号数量、PPT 色值/设备标签串
PRODUCT_LIST_SECRET_RE = re.compile(
    r"(?:\*\*)?产品清单(?:\*\*)?[：:\s【\[][\s\S]*$"
    r"|\s*【管理平台】[\s\S]*$"
    r"|\s*【传感器】[\s\S]*$"
    r"|\s*【采集主机】[\s\S]*$"
    r"|\s*产品[：:][^\n。；;]{0,200}(?:NAP-|NAC-|RS\d|XS\d|SIC-|SI-DAS|Turbo\s*Sense|接入汇聚|框式核心).*$"
    r"|\s*RGB\s+\d+-\d+-\d+[\s\S]*$"
    r"|\s*(?:多业务安全网关|安视交换机|网络控制器|无线){2,}[\s\S]*$"
    r"|\s*采集主机[^\n。]{0,120}(?:传感器|告警)[^\n。]{0,200}$"
    r"|\s*#\s*\*\*[^*]{2,12}体系案例\*\*[\s\S]*$"
    r"|\s*#\s*[\u4e00-\u9fa5]{2,12}体系案例\s*$",
    re.IGNORECASE,
)
# 「涉及产品」整节、HTML 设备表
PRODUCT_SECTION_HEADER_RE = re.compile(
    r"(?:#{1,4}\s*)?\*{0,2}"
    r"(?:涉及产品|主要产品|产品清单|设备选型|产品配置|部署设备|核心设备|选用设备|产品型号|设备清单|建设清单)"
    r"\*{0,2}[：:\s【\[<][\s\S]*$",
    re.IGNORECASE,
)
# 信锐/第三方硬件型号（禁止在正文展示）
PRODUCT_MODEL_TOKEN_RE = re.compile(
    r"(?:"
    r"NAP-\d[\w\-()（）海外]*"
    r"|NAC-\d+[\w\-]*"
    r"|RS\d{3,4}[\w\-()（）]*"
    r"|XS\d{4}[\w\-]*"
    r"|SIC-[\w\-]+"
    r"|SI-DAS-[\w\-]+"
    r"|S\d{3,4}X?\([^)]+\)"
    r"|CAP-\d+"
    r"|EAP-\d+"
    r"|RRU-\d+"
    r"|SW\d{4}"
    r"|S7\d{3}[\w\-]*"
    r")",
    re.IGNORECASE,
)
_CROSS_ORG_TAIL_RE = re.compile(
    r"([\u4e00-\u9fff（）()·\-]{4,48}"
    r"(?:股份有限公司|有限责任公司|有限公司|证券股份有限公司|财产保险股份有限公司|"
    r"银行[\u4e00-\u9fff]{0,16}(?:分行|支行)))"
)
_PPT_DIAGRAM_JUNK_RE = re.compile(
    r"\s+\*\*(?:总部|internet|AB类营业部|C类营业部|分行A|分行B)\*\*"
    r"|\s*(?:控制器隧道|服务器群|IPSec\s*VPN|Paas云平台|网络现状)"
    r"|\s*▶\s*营业网点[A-Z]?\s*$",
    re.IGNORECASE,
)
_GENERIC_EFFECT_RE = re.compile(
    r"^方案落地后[，,].{0,80}(?:NAP|NAC|POE).{0,40}(?:明显提升|显著|改善)"
)
_MARKETING_SEMICOLON_BULLETS_RE = re.compile(
    r"^[\u4e00-\u9fa5]{2,8}(?:[；;][\u4e00-\u9fa5]{2,8}){2,}$"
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


def extract_numbered_needs_block(text: str) -> str:
    """从 pain_points 等字段提取「1. 标题：… 2. …」类真实需求（位于项目背景/解决方案之前）。"""
    body = _normalize_text(text).strip()
    if not body:
        return ""
    section = re.search(
        r"\s*#{1,6}\s*\*\*(?:项目背景|解决方案)\*\*|\s+\*\*(?:项目背景|解决方案)\*\*",
        body,
    )
    prefix = body[: section.start()].strip() if section and section.start() > 24 else body
    markers = re.findall(r"\d+[.．、]\s*", prefix)
    if len(markers) < 2:
        return ""
    if not re.match(r"\d+[.．、]\s*[\u4e00-\u9fff]", prefix):
        return ""
    return _strip_footer(prefix.strip())


def extract_embedded_solution_block(text: str) -> str:
    """从 pain_points 等混排正文提取「### **解决方案**」之后的方案介绍。"""
    body = _normalize_text(text).strip()
    if not body:
        return ""
    match = re.search(r"(?:#{1,6}\s*)?\*\*解决方案\*\*", body)
    if not match:
        return ""
    rest = body[match.end() :].lstrip()
    end = re.search(
        r"\s*#{1,6}\s*\*\*(?:方案价值|项目背景|用户需求|客户简介)\*\*"
        r"|\s+\*\*(?:方案价值|项目背景|用户需求|客户简介)\*\*",
        rest,
    )
    chunk = rest[: end.start()].strip() if end else rest
    return _strip_footer(chunk)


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
PPT_PROTECTED_PHRASES = ("客户需求", "用户需求", "方案设计", "方案效果", "客户简介", "全框1:1")
PAGE_CITATION = re.compile(r"\s*\[\d{1,3}\]\s*")
_FOREIGN_MONK_FRAGMENT_RE = re.compile(
    r"为僧人在闲暇之时[^。]{0,80}。"
)


def strip_foreign_monk_fragment(text: str | None, company_name: str | None = None) -> str:
    """合集错分时剔除少林寺「僧人」方案价值段。"""
    body = (text or "").strip()
    if not body or not company_name:
        return body
    if "寺" in company_name or "少林" in company_name:
        return body
    if "僧人" not in body and "少林寺" not in body:
        return body
    body = _FOREIGN_MONK_FRAGMENT_RE.sub("", body)
    for marker in ("**1.2**", "**清明上河园", "## 1.2", "清明上河园景区"):
        pos = body.find(marker)
        if pos > 0 and ("僧人" in body[:pos] or "少林寺" in body[:pos]):
            body = body[pos:].lstrip("* ").strip()
            break
    return re.sub(r"\s{2,}", " ", body).strip()


PPT_POLLUTION_BOUNDARY = re.compile(
    r"\d{1,2}\s+[\u4e00-\u9fa5\s]{2,24}行业(?:精选)?案例集"
    r"|\*\*\d{1,2}\*\*"
    r"|\d+\.\d+\s+[\u4e00-\u9fa5]{2,16}(?:精选)?案例"
    r"|(?:—N—|―{2,})\s*\*\*"
    r"|\*\*(?:ABOUT|医院简介|精选案例)\*\*"
    r"|(?:##?\s*)?案例(?:十[一二三四五六七八九]|[一二三四五六七八九十百]+|\d+)[：:]\s*其他"
    r"|[一二三四五六七八九十百]+、[^#\n]{2,16}场景(?:全国)?案例"
    r"|#\s*案例(?:十[一二三四五六七八九]|[一二三四五六七八九十百]+|\d+)[：:]",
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
    r"^(?:见正文|见原文(?:需求段|方案段)?|见需求|见方案|暂无需求|暂无|无|项目需求|方案价值|项目背景|信锐解决方案)$"
)
_SEE_ORIGINAL_TOKEN_RE = re.compile(r"见原文(?:需求段|方案段)?|见正文|详见原文")
_TRAILING_SEE_ORIGINAL_RE = re.compile(
    r"[\s，,；;：:]*(?:\*\*)?(?:客户|用户)?(?:需求|痛点|方案)?(?:\*\*)?\s*"
    r"(?:见原文(?:需求段|方案段)?|见正文|见需求|见方案)\s*$",
    re.IGNORECASE,
)


def contains_see_original_reference(text: str | None) -> bool:
    return bool(_SEE_ORIGINAL_TOKEN_RE.search((text or "").strip()))


def strip_see_original_references(text: str | None) -> str:
    """去掉「见原文」类占位，保留可展示的正文。"""
    body = (text or "").strip()
    if not body:
        return ""
    if _SEE_ORIGINAL_TOKEN_RE.fullmatch(body) or PLACEHOLDER_REQUIREMENTS.match(body):
        return ""
    if body in {
        "见原文",
        "见原文方案段",
        "见原文需求段",
        "建设背景",
        "**",
        "##",
        "网络控制器",
    }:
        return ""

    prev = ""
    while prev != body:
        prev = body
        body = _TRAILING_SEE_ORIGINAL_RE.sub("", body).strip()
        body = re.sub(
            r"[\s，,；;]*(?:\*\*)?(?:客户|用户)需求(?:\*\*)?\s*$",
            "",
            body,
            flags=re.IGNORECASE,
        ).strip()

    kept: list[str] = []
    for line in body.split("\n"):
        line = _TRAILING_SEE_ORIGINAL_RE.sub("", line.strip()).strip()
        if not line:
            continue
        if _SEE_ORIGINAL_TOKEN_RE.fullmatch(line) or PLACEHOLDER_REQUIREMENTS.match(line):
            continue
        if _SEE_ORIGINAL_TOKEN_RE.search(line):
            line = _SEE_ORIGINAL_TOKEN_RE.sub("", line).strip(" ，,；;：:")
        if line:
            kept.append(line)
    body = "\n".join(kept).strip()
    if not body:
        return ""
    if contains_see_original_reference(body):
        stripped = _SEE_ORIGINAL_TOKEN_RE.sub("", body).strip(" ，,；;：:")
        if len(stripped) < 20:
            return ""
        body = stripped
    return body
PPT_CASE_LIST_FOOTER = re.compile(
    r"(?:部分产品|部分落地案例|更多落地案例|区域部分落地案例|"
    r"行业部分落地案例|全国其他区域部分落地案例|"
    r"信锐(?:服务|贵州|广西|广东|四川|云南|北京|上海)[^。]{0,48}(?:落地案例|客户)|"
    r"(?:注[：:]\s*)?排名不分先后|扫描关注\s*信锐技术(?:公众号|微信视频号))"
)
REQUIREMENTS_ONLY_HINTS = re.compile(
    r"需要有保障|要求[\u4e00-\u9fa5，,、\s]{0,24}(?:统\s*一|统一|能|支持|实现)|"
    r"减轻[\u4e00-\u9fa5，,、\s]{0,24}(?:压力|负担)|需满足|期望|希望能够|主要需求"
)
BID_SPEC_SOLUTION = re.compile(
    r"通过无线平台与能够有效的掌握|"
    r"要求无线网络(?:能|需在|应在|支持|在)|"
    r"通过(?:游客|学生).*?(?:实名认证|认证).*?要求无线网络"
)
REAL_SOLUTION_HINTS = re.compile(
    r"采用|部署|建设|实现|组网|方案设计|全光(?:网|方案)?|Wi-?Fi|"
    r"交换机|控制器|网关|NAP-|NAC-|信锐(?:提供|助力|方案)"
)
LIST_MARKER_LINE = re.compile(r"^\s*[-*+•]\s+")


_WLAN_CATALOG_RE = re.compile(r"(?:深圳办)?WLAN市场典型案例")
_CATALOG_SEGMENT_NAMES = frozenset(
    {
        "市/区/县政府中心",
        "智慧城市",
        "商场地产",
        "金融银行",
        "高教/普教",
        "大型企业",
    }
)


def is_catalog_requirements(text: str | None) -> bool:
    body = (text or "").strip()
    if not body or not _WLAN_CATALOG_RE.search(body):
        return False
    markers = ("智慧城市", "商场地产", "金融银行", "高教", "大型企业", "政府中心")
    return sum(1 for m in markers if m in body) >= 2


def is_phantom_catalog_case(
    customer_name: str | None,
    requirements: str | None = None,
    solution: str | None = None,
) -> bool:
    """合集目录页误识别为案例，无真实客户主体。"""
    name = (customer_name or "").strip()
    req = (requirements or "").strip()
    sol = (solution or "").strip()
    placeholders = {"", "见原文方案段", "见原文", "见正文", "—"}
    if name in _CATALOG_SEGMENT_NAMES and (sol in placeholders or is_catalog_requirements(req)):
        return True
    if is_catalog_requirements(req) and sol in placeholders:
        return True
    if "/" in name and re.fullmatch(r"[\u4e00-\u9fff/、]{4,32}", name):
        if sol in placeholders and not re.search(
            r"(?:公司|大学|学院|医院|银行|分行|支行)$", name
        ):
            return True
    return False


def is_placeholder_field(text: str | None) -> bool:
    body = (text or "").strip()
    if (
        not body
        or body in {", 。", "， 。", "，。", ",。"}
        or bool(PLACEHOLDER_REQUIREMENTS.match(body))
        or body in INVALID_SOLUTION_MARKERS
        or is_catalog_requirements(body)
        or is_scene_placeholder_customer_name(body)
    ):
        return True
    if contains_see_original_reference(body):
        return len(strip_see_original_references(body)) < 20
    return False


def strip_ppt_case_list_footer(text: str | None) -> str:
    """去掉 PPT 案例集页脚：部分产品/落地案例列表/扫码关注等。"""
    body = (text or "").strip()
    if not body:
        return ""
    cut: int | None = None
    for pat in (
        r"\s部分产品\s*",
        r"部分落地案例",
        r"更多落地案例",
        r"扫描关注\s*信锐",
        r"信锐(?:贵州|服务)[^。]{0,40}部分落地案例",
        r"\*\*信锐服务",
    ):
        m = re.search(pat, body)
        if m and m.start() > 20:
            cut = m.start() if cut is None else min(cut, m.start())
    if cut is not None:
        body = body[:cut].strip().rstrip("。，,；;")
    body = re.sub(
        r"\*\*信锐(?:贵州办)?[^*]*(?:落地案例|普教客户|职教客户|高/职教客户)[^*]*\*\*",
        "",
        body,
    ).strip()
    body = PPT_CASE_LIST_FOOTER.sub("", body).strip()
    return body


def looks_like_requirements_not_solution(text: str | None) -> bool:
    """方案字段实为需求描述（要求/需保障/减轻压力），且无建设/部署类表述。"""
    body = strip_ppt_case_list_footer(text)
    if not body or len(body) < 12:
        return False
    if BID_SPEC_SOLUTION.search(body):
        return True
    if REAL_SOLUTION_HINTS.search(body):
        return False
    need_hits = len(REQUIREMENTS_ONLY_HINTS.findall(body)) + body.count("要求")
    if need_hits >= 1:
        return True
    if PPT_CASE_LIST_FOOTER.search(text or ""):
        return True
    return False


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


def normalize_star_numbered_markers(text: str) -> str:
    """PPT 误解析 *1** / *2** → 可分段编号列表。"""

    def _star_repl(match: re.Match[str]) -> str:
        prefix = match.group(0)[0] if match.start() > 0 and not match.group(0)[0].isdigit() else ""
        return f"{prefix}\n\n{match.group(1)}. "

    body = re.sub(r"(?:^|[\s。；;!！?？])\*(\d{1,2})\*\*", _star_repl, text or "")
    body = re.sub(r"\*{2,3}[\u4e00-\u9fa5]{2,16}(?:拓扑|架构)[^*]*\*\*", "", body)
    return re.sub(r"\s*\*\d{1,2}\*\*\s*$", "", body).strip()


def fix_malformed_bold(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        before = text[: match.start()]
        if len(re.findall(r"\*\*", before)) % 2 == 1:
            return match.group(0)
        return f"**{match.group(1)}**"

    body = normalize_star_numbered_markers(text)
    body = MALFORMED_BOLD_TRAIL.sub(_repl, body)
    return re.sub(r"\*{4,}", "**", body)


_CHAPTER_CATALOG_PREFIX_RE = re.compile(
    r"^第[一二三四五六七八九十百\d]+章\s*(?:信锐)?[\u4e00-\u9fa5A-Za-z0-9\s]{2,48}精选案例\s*"
    r"|^第[一二三四五六七八九十百\d]+章信锐[\u4e00-\u9fa5]{2,40}精选案例"
)


def strip_chapter_catalog_prefix(text: str | None, company_name: str | None = None) -> str:
    body = (text or "").strip()
    if not body:
        return ""
    body = _CHAPTER_CATALOG_PREFIX_RE.sub("", body).strip()
    name = (company_name or "").strip()
    if name and len(name) >= 6:
        idx = body.find(name)
        if 0 < idx < 96 and re.search(r"精选案例|第.+章|信锐技术", body[:idx]):
            body = body[idx:]
        alias_m = re.match(
            rf"^([\u4e00-\u9fa5]{{2,12}})({re.escape(name)})",
            body,
        )
        if alias_m and alias_m.group(1) in name and alias_m.group(1) != name:
            body = name + body[alias_m.end() :]
    return body.strip()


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


def repair_mineru_ocr_garbage(text: str | None) -> str:
    """修复 MinerU/PPT 抽取常见 OCR 断行与字符丢失。"""
    body = (text or "").strip()
    if not body:
        return ""
    body = re.sub(
        r"((?:\*\*)?★\s*极致可靠\s*[,，]\s*业务不掉线\s*[：:](?:\*\*)?)\s*T\s*[,，]",
        r"\1 TS7900系列采用芯片级双重保障设计，",
        body,
    )
    body = re.sub(r"还支持DCIM接\s*", "还支持DCIM模块，", body)
    body = re.sub(
        r"支持各\s*[,，\s;；.．]*口\s*[,，\s;；.．]*个模块",
        "支持各光口、各个模块",
        body,
    )
    body = re.sub(
        r"支持热插拔系统无间断转发\s+线卡",
        "支持热插拔系统无间断转发，线卡",
        body,
    )
    cleaned_lines: list[str] = []
    for line in body.split("\n"):
        stripped = line.strip()
        if not stripped:
            cleaned_lines.append("")
            continue
        core = re.sub(r"[\s;；,，.．、：:\-]", "", stripped)
        if len(stripped) >= 20 and len(core) <= 3:
            continue
        if re.fullmatch(r"[\s;；,，.．、：:\-]+", stripped):
            continue
        cleaned_lines.append(line)
    body = "\n".join(cleaned_lines)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def sanitize_display_text(text: str | None, company_name: str | None = None) -> str:
    body = strip_see_original_references(text)
    body = repair_mineru_ocr_garbage(body)
    body = dedupe_repeated_block(body)
    if not body:
        return ""
    body = collapse_ppt_char_spacing(strip_page_citations(fix_malformed_bold(body)))
    body = strip_foreign_school_intro_blocks(body, company_name)
    body = strip_foreign_monk_fragment(body, company_name)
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
    r"^(?:\*\*案例介绍\*\*|案例介绍[\|｜\s]+|信锐标杆[\|｜\s]+|品牌标杆[\|｜\s]+|"
    r"机房(?:\+弱电间)?标杆[\|｜\s]+|典型案例[：:\s]*)"
)
_CUSTOMER_NAME_PREFIX_RE = re.compile(
    r"^(?:"
    r"品牌标杆[\|｜\s]*|"
    r"信锐标杆[\|｜\s]*|"
    r"机房(?:\+弱电间)?标杆[\|｜\s]*|"
    r"[\u4e00-\u9fff+·]{2,24}标杆[\|｜\s]*|"
    r"[\u4e00-\u9fff]{2,12}[：:]\s*|"
    r"复旦榜百强[-—–]+\s*|"
    r"(?:国能体系|中煤能源|华电体系|华能|大唐|国电投|中化体系|中石油|国网|电网|华电|中煤|国能|中化)\s*[\|｜|]\s*|"
    r"案例[一二三四五六七八九十\d]+[:：]?\s*|"
    r"\d{1,2}\s+\*{0,2}|"
    r"\d{1,2}(?=[\u4e00-\u9fa5（(])|"
    r"(?:官僚资\s*本经营的|官僚资本经营的|资本经营的|本经营的)"
    r")"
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


def _strip_scene_pipe_prefix(name: str) -> str:
    n = name.strip()
    m = re.match(r"^([^|｜]+)[\|｜](.+)$", n)
    if not m:
        return n
    left, right = m.group(1).strip(), m.group(2).strip()
    if not right or len(right) < 2:
        return n
    is_scene_tag = (
        "标杆" in left
        or "案例" in left
        or re.fullmatch(r"[\u4e00-\u9fff+·\d]{2,28}", left) is not None
    )
    if is_scene_tag and right != left:
        return right
    return n


_SCENE_ONLY_CUSTOMER_RE = re.compile(
    r"^(?:多分支)?机房(?:及数据中心|数据中心)$|^(?:物联网/?智慧场景)(?:建设)?$"
)
_NETWORK_SECTION_TITLE_RE = re.compile(
    r"^[\u4e00-\u9fff]{2,20}(?:网络改造|网络升级|网络建设|网络优化|网络方案|数据中心改造|机房改造)$"
)
_REQUIREMENT_FRAGMENT_NAME_RE = re.compile(
    r"^(?:认证对接|对接城市热点|行为管控|无线全覆盖|教学楼行政楼|城市热点对接)"
)
_REQUIREMENT_TAIL_NAME_RE = re.compile(
    r"(?:发布(?:学校|党政)信息|行为管控审计|城市热点对接)$"
)
_GENERIC_HOSPITAL_FRAGMENTS = frozenset(
    {
        "中心医院",
        "人民医院",
        "县医院",
        "区医院",
        "分院",
        "主院区",
        "医疗中心",
        "乡镇医院",
    }
)
_SCENE_PLACEHOLDER_NAMES = frozenset(
    {
        "数据中心",
        "总部数据中心",
        "总部网络中心",
        "北京总部数据中心",
        "机房数据中心",
        "多分支机房及数据中心",
        * _CATALOG_SEGMENT_NAMES,
    }
)


def is_scene_placeholder_customer_name(name: str | None) -> bool:
    n = (name or "").strip().strip("*")
    if not n:
        return False
    if n in _SCENE_PLACEHOLDER_NAMES:
        return True
    if n in _GENERIC_HOSPITAL_FRAGMENTS:
        return True
    if _NETWORK_SECTION_TITLE_RE.match(n):
        return True
    if _REQUIREMENT_FRAGMENT_NAME_RE.match(n):
        return True
    if _REQUIREMENT_TAIL_NAME_RE.search(n):
        return True
    return bool(_SCENE_ONLY_CUSTOMER_RE.match(n))


def resolve_registered_company_name(raw: dict | None) -> str:
    if not raw:
        return ""
    reg = (raw.get("registered_company_name") or "").strip()
    if reg and reg not in {"[]", "—", "-"}:
        return reg
    prov = raw.get("field_provenance") or {}
    block = prov.get("registered_company_name") or {}
    val = (block.get("value") or "").strip()
    if val and val not in {"[]", "—", "-"}:
        return val
    return ""


_ORG_BRANCH_TAIL_RE = re.compile(
    r"([\u4e00-\u9fff（）()·\-]{2,56}"
    r"(?:银行|有限公司|有限责任公司|股份有限公司|集团有限公司|集团)"
    r"[\u4e00-\u9fff]{0,16}(?:分行|支行|分公司|支公司))$"
)
_INTRO_PREFIX_HINT_RE = re.compile(
    r"(?:也是|作为|目前|已经|成立|第一家|区域性|全国性|是招商|是中国|设立的)"
)
_ORG_HEAD_SUFFIX_RE = re.compile(
    r"(?:大学|学院|学校|职业技术学院|职业学院|中学|小学|医院|"
    r"图书馆|新馆|博物院|博物馆|纪念馆|档案馆|"
    r"有限公司|有限责任公司|股份有限公司|集团有限公司|集团|"
    r"银行|分行|支行|分公司)$"
)
_INTRO_SENTENCE_TAIL_RE = re.compile(
    r"(?:人民政府|教育部|省政府|市政府|共建|设立|首批|重点|高水平|"
    r"股份制|商业银行|境内|国内|全国|我省|我市|省内|市内|重点高校)"
)


def _strip_intro_sentence_suffix(name: str) -> str:
    n = name.strip()
    if "是" not in n:
        return n
    idx = n.find("是")
    head = n[:idx].strip()
    tail = n[idx + 1 :].strip()
    if len(head) < 4 or len(tail) < 4:
        return n
    if not (
        re.search(
            r"(?:大学|学院|学校|医院|银行|有限公司|股份|集团|分行|支行|分公司|图书馆|新馆|博物院|博物馆|纪念馆|档案馆)$",
            head,
        )
    ):
        return n
    if _INTRO_SENTENCE_TAIL_RE.search(tail) or len(tail) >= 12:
        return head
    return n


_GENERIC_ORG_SUFFIX_ONLY_RE = re.compile(
    r"^(?:股份有限公司|有限责任公司|有限公司|集团有限公司|集团)$"
)
_INTRO_CUSTOMER_NAME_RE = re.compile(
    r"^([\u4e00-\u9fff（）()·\-]{4,56}"
    r"(?:股份有限公司|有限责任公司|有限公司|农村商业银行|商业银行|银行))"
)


def extract_intro_customer_name(text: str | None) -> str:
    body = re.sub(r"\s+", "", (text or "").strip())
    if not body:
        return ""
    match = _INTRO_CUSTOMER_NAME_RE.match(body)
    if not match:
        return ""
    name = match.group(1)
    if _GENERIC_ORG_SUFFIX_ONLY_RE.fullmatch(name):
        return ""
    return name


_COMPLETE_BANK_NAME_TAIL_RE = re.compile(
    r"(?:农村商业银行|农商银行|村镇银行|开发银行|发展银行|商业银行|银行)$"
)


def _strip_slogan_prefix_before_org(name: str) -> str:
    n = name.strip()
    if not n:
        return n
    n = re.sub(
        r"^价值创造能力突出的国际一流商业银行(?=[\u4e00-\u9fff])",
        "",
        n,
    ).strip()
    n = re.sub(r"^国际一流商业银行(?=[\u4e00-\u9fff])", "", n).strip()
    m = re.match(
        r"^[\u4e00-\u9fff、，,；;：:\s]{4,96}?"
        r"(?:商业银行|商业银行集团|银行集团|金融服务(?:提供商)?)"
        r"(?=[\u4e00-\u9fff]{2,}(?:银行|有限公司|股份|集团)"
        r"(?:[\u4e00-\u9fff]{0,12}(?:分行|支行|分公司))?)",
        n,
    )
    if m:
        rest = n[m.end() :].strip()
        head = n[: m.end()].strip()
        if _GENERIC_ORG_SUFFIX_ONLY_RE.fullmatch(rest) and _COMPLETE_BANK_NAME_TAIL_RE.search(
            head
        ):
            return n
        if len(rest) >= 6 and re.search(r"(?:银行|有限公司|分行|支行|分公司)$", rest):
            return rest
    tail_m = _ORG_BRANCH_TAIL_RE.search(n)
    if tail_m and tail_m.start() >= 8:
        tail = tail_m.group(1)
        prefix = n[: tail_m.start()]
        if _INTRO_PREFIX_HINT_RE.search(prefix) or len(prefix) >= 12:
            if re.search(r"(?:银行|有限公司|分行|支行|分公司)$", tail):
                return tail
    return n


def sanitize_customer_display_name(name: str | None) -> str:
    n = (name or "").strip().strip("*")
    if not n:
        return ""
    n = _strip_scene_pipe_prefix(n)
    n = _strip_slogan_prefix_before_org(n)
    n = _strip_intro_sentence_suffix(n)
    n = _CASE_INTRO_NAME_RE.sub("", n).strip()
    n = _CUSTOMER_NAME_PREFIX_RE.sub("", n).strip()
    n = re.sub(r"^典型案例[：:\s]*", "", n).strip()
    n = re.sub(r"^\*{1,2}", "", n).strip().strip("*")
    n = re.sub(r"(医院)\1+$", "医院", n)
    n = re.sub(r"\s+", "", n)
    n = re.sub(
        r"^(?:国家电网|国能体系|中煤能源|华电体系|国电投|中化体系|中石油)[\|｜|]*",
        "",
        n,
    ).strip()
    n = re.sub(
        r"^(?:国家电网|国能体系|中煤能源|华电体系|国电投|中化体系|中石油)"
        r"(?=[\u4e00-\u9fff]{4,})",
        "",
        n,
    ).strip()
    n = re.sub(
        r"[（(](?:政府|医疗|普教|高职校|高职教|高教|企业|商超|金融|动环[^）)]*)[）)]$",
        "",
        n,
    ).strip()
    n = re.sub(
        r"[（(](?:"
        r"中国500强[^）)]*|世界(?:百强|500强)[^）)]*|全国(?:同行业)?[^）)]*第一|"
        r"重卡[^）)]*|三甲|三乙|二甲|一甲|本科院校|"
        r"[^）)]*行业[^）)]*第一|[^）)]*龙头|全国网点"
        r")[）)]$",
        "",
        n,
    ).strip()
    original = re.sub(r"\s+", "", (name or "").strip())
    if _GENERIC_ORG_SUFFIX_ONLY_RE.fullmatch(n) and len(original) > len(n):
        if re.search(
            r"(?:农村商业银行|农商银行|商业银行|银行|大学|学院|医院|局|馆|中心|集团)",
            original,
        ):
            return original
    return n or (name or "").strip()


def strip_case_intro_pollution(text: str | None, company_name: str | None = None) -> str:
    body = (text or "").strip()
    if not body:
        return ""
    body = _CASE_INTRO_MARKER.sub("", body).strip()
    body = strip_chapter_catalog_prefix(body, company_name)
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
    foreign_org = re.match(
        r"^([\u4e00-\u9fff（）()·\-]{4,40}(?:大学|学院|学校|职业技术学院|职业学院|中学|小学|医院|图书馆))",
        head,
    )
    if foreign_org:
        other = foreign_org.group(1)
        other_compact = re.sub(r"[\s（）()]", "", other)
        if other not in name and name_compact not in other_compact and other_compact not in name_compact:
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
    body = re.sub(r"(\S)\s+(\*\*[^*]{2,16}[：:]\*\*)", r"\1\n\n\2", body)
    body = re.sub(r"(\*\*[^*]{2,16}[：:]\*\*)\s+([^*\n])", r"\1\n\n\2", body)
    body = re.sub(r"(?m)^\s*[-▶•]\s*$\n?", "", body)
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


def _strip_html_topology_placeholders(text: str) -> str:
    """PPT/MinerU 拓扑图占位：<s>____</s>、下划线空框。"""
    body = re.sub(r"<s>[^<]*</s>", "", text, flags=re.IGNORECASE)
    body = re.sub(r"<[^>]+>", "", body)
    body = re.sub(r"_{3,}", "", body)
    body = re.sub(r"\s*--\s*", " ", body)
    return re.sub(r"\s{2,}", " ", body).strip()


def _topology_label_hits(text: str) -> int:
    return sum(1 for lbl in _TOPOLOGY_DIAGRAM_LABELS if lbl in text)


def strip_topology_diagram_text(text: str) -> str:
    """拓扑图设备标签串误入正文：剔除或仅保留其后方案叙述。"""
    body = _strip_html_topology_placeholders(_normalize_text(text or "").strip())
    if not body:
        return ""
    hits = _topology_label_hits(body[:220])
    bold = re.search(r"\*\*[^*]{2,24}\*\*\s*[\u4e00-\u9fff]", body)
    if bold and bold.start() > 0:
        prefix = body[: bold.start()]
        if _topology_label_hits(prefix) >= 2 or (
            hits >= 3 and not re.search(r"[。；;!?！？]", prefix[:120])
        ):
            body = body[bold.start() :].strip()
    elif hits >= 4 and not re.search(r"[。；;!?！？]", body[:160]):
        return ""
    return body


def is_invalid_solution(text: str) -> bool:
    body = strip_topology_diagram_text(_normalize_text(text).strip())
    if not body or len(body) < 20:
        return True
    if looks_like_requirements_not_solution(body):
        return True
    if PPT_CASE_LIST_FOOTER.search(body) and not REAL_SOLUTION_HINTS.search(body):
        return True
    if re.fullmatch(r"[\d\s.．,，;；]+", body):
        return True
    if re.fullmatch(r"\d+\s+\d+", body):
        return True
    if body.startswith("见原文") or body in INVALID_SOLUTION_MARKERS:
        return True
    if _topology_label_hits(body) >= 4 and not re.search(
        r"[\u4e00-\u9fff]{8,}[。；;]", body
    ):
        return True
    return False


def strip_other_org_pollution(text: str | None, customer_name: str | None) -> str:
    """截断正文中混入的下一客户公司名 / 拓扑图标签。"""
    body = (text or "").strip()
    if not body or not customer_name:
        return body
    cust = re.sub(r"[\s：:（）()\-_\t·—]", "", customer_name)
    cut: int | None = None
    for m in _CROSS_ORG_TAIL_RE.finditer(body):
        other = re.sub(r"[\s：:（）()\-_\t·—]", "", m.group(1))
        if other and other != cust and cust not in other and other not in cust:
            if m.start() > 60:
                cut = m.start() if cut is None else min(cut, m.start())
    for marker in (
        " **总部** ",
        " 国泰君安证券",
        " 华泰证券",
        " 中国农业银行",
        " **方案价值**",
        " **产品清单**",
        " #空军体系案例",
    ):
        pos = body.find(marker)
        if pos > 60:
            cut = pos if cut is None else min(cut, pos)
    if cut is not None:
        body = body[:cut].strip().rstrip("；;。，,")
    return _PPT_DIAGRAM_JUNK_RE.sub("", body).strip()


def strip_secret_product_content(text: str | None) -> str:
    """去除方案/需求/效果中的产品清单与设备型号串（商业秘密）。"""
    body = (text or "").strip()
    if not body:
        return ""
    body = PRODUCT_SECTION_HEADER_RE.sub("", body).strip()
    body = re.sub(r"<table>[\s\S]*?</table>", "", body, flags=re.IGNORECASE).strip()
    body = PRODUCT_LIST_SECRET_RE.sub("", body).strip()
    body = re.sub(r"\*\*方案价值\*\*[\s\S]*?(?=\*\*产品清单\*\*|$)", "", body).strip()
    body = PRODUCT_MODEL_TOKEN_RE.sub("", body)
    body = re.sub(r"(?:[，,；;]\s*){2,}", "，", body)
    body = re.sub(r"\s{2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def clean_solution_text(text: str, company_name: str | None = None) -> str:
    """去掉方案介绍中的页码、拓扑图碎片、内嵌需求段与案例集页脚。"""
    body = normalize_star_numbered_markers(strip_topology_diagram_text(_normalize_text(text).strip()))
    body = strip_ppt_case_list_footer(body)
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
    body = strip_other_org_pollution(body, company_name)
    body = SOLUTION_PRODUCT_TAIL.sub("", body).strip()
    body = PRODUCT_LIST_SECRET_RE.sub("", body).strip()
    body = re.sub(r"(?:\s|^)信锐[\u4e00-\u9fa5]{0,12}(?:方案|产品).{0,120}$", "", body).strip()
    body = SOLUTION_PAGE_TAIL.sub("", body).strip()
    body = ORPHAN_NUMBERED_SOL_MARKER.sub("", body).strip()
    body = SOLUTION_STANDALONE_PAGE_LABEL.sub("", body).strip()
    body = re.sub(
        r"\s*\*[\u4e00-\u9fa5]{2,16}(?:拓扑|架构)[^*]*\*\*.*$",
        "",
        body,
        flags=re.S,
    ).strip()
    body = re.sub(r"\s*\*{1,3}\d{1,2}\*\*\s*$", "", body).strip()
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
        req_len = len(_normalize_similarity(requirements))
        sol_len = len(_normalize_similarity(solution))
        # 需求字段更长且包含方案正文：截断到方案段起始，而非整段清空
        if req_len > sol_len + 80:
            anchor = _normalize_similarity(solution[: min(50, len(solution))])
            req_norm = _normalize_similarity(requirements)
            if len(anchor) >= 24 and anchor in req_norm:
                index = req_norm.find(anchor)
                if index > 40:
                    return requirements[: len(requirements) * index // max(len(req_norm), 1)].strip()
        elif req_len <= sol_len + 80:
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
    req_text = strip_see_original_references(requirements_raw)
    sol_text = strip_see_original_references(solution_raw)

    req_bg, _ = split_requirements_background(req_text)
    if req_bg and len(req_bg) >= 40:
        return sanitize_display_text(_strip_footer(req_bg), company_name)

    sol_head, _ = split_solution_customer_needs(sol_text)
    org_tail = ORG_INTRO_TAIL.search(sol_head)
    if org_tail and len(org_tail.group()) >= 40:
        intro = org_tail.group().replace("**", " ").strip()
        intro = re.sub(r"\s{2,}", " ", intro)
        return sanitize_display_text(_strip_footer(intro), company_name)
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
    req_text = strip_see_original_references(strip_case_intro_pollution(requirements_raw))
    if is_placeholder_field(req_text):
        req_text = ""
    if _is_ipsip_shell_requirements(req_text):
        req_text = ""
    if is_foreign_customer_content(req_text, customer_name):
        req_text = ""
    req_text = extract_project_requirements(req_text, customer_name) or req_text
    sol_text = repair_mineru_ocr_garbage(strip_see_original_references((solution_raw or "").strip()))
    if is_placeholder_field(sol_text):
        sol_text = ""
    if is_foreign_customer_content(sol_text, customer_name):
        sol_text = ""

    if sol_text and looks_like_requirements_not_solution(sol_text):
        demoted = strip_ppt_case_list_footer(sol_text)
        req_text = pick_richer_requirements(req_text, demoted)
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
        pain_needs = extract_embedded_user_needs(pain_points_raw) or extract_numbered_needs_block(
            pain_points_raw
        )
        requirements = pick_richer_requirements(requirements or "", pain_needs)
    requirements = trim_requirements_effect_tail(requirements) if requirements else None
    if requirements:
        requirements = strip_other_org_pollution(requirements, customer_name)
        requirements = strip_secret_product_content(requirements)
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

    if not solution and pain_points_raw:
        pain_solution = extract_embedded_solution_block(pain_points_raw)
        if pain_solution:
            solution = clean_solution_text(pain_solution, customer_name) or None

    if value and solution and _is_duplicate(solution, value):
        solution = clean_solution_text(req_solution, customer_name) if req_solution else None

    if value and solution and _normalize_similarity(value) in _normalize_similarity(solution):
        value = ""

    if requirements and solution:
        requirements = trim_requirements_solution_tail(requirements, solution) or None

    if solution:
        solution = dedupe_repeated_block(solution)
        solution = strip_secret_product_content(solution)
        solution = normalize_display_markdown(solution, customer_name)
    if requirements and solution and _is_duplicate(requirements, solution):
        requirements = None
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
    cleaned = strip_secret_product_content(cleaned)
    cleaned = strip_ppt_effect_slogans(strip_orphan_number_bold(cleaned))
    if cleaned and _GENERIC_EFFECT_RE.search(cleaned):
        cleaned = ""
    if cleaned and re.search(r"(?:安视交换机|多业务安全网关|网络控制器){2,}", cleaned):
        cleaned = ""
    if cleaned and not _is_ipsip_footer_effect(cleaned):
        return cleaned

    pain = strip_see_original_references(
        strip_foreign_school_intro_blocks(
            strip_intro_from_effect(
                strip_non_effect_sections((pain_points or "").strip()),
                project_background,
            ),
            customer_name,
        )
    )
    if pain and customer_name:
        cust_key = re.sub(r"[\s：:（）()\-_\t·—]", "", customer_name)
        if len(cust_key) >= 4 and cust_key[: min(8, len(cust_key))] not in re.sub(
            r"[\s：:（）()\-_\t·—]", "", pain
        ):
            for other in _CROSS_ORG_TAIL_RE.finditer(pain):
                other_key = re.sub(r"[\s：:（）()\-_\t·—]", "", other.group(1))
                if other_key and other_key != cust_key and cust_key not in other_key:
                    pain = ""
                    break
    if _is_ipsip_footer_effect(pain):
        pain = ""
    pain = strip_secret_product_content(pain)
    pain = dedupe_repeated_block(pain)
    pain = strip_ppt_effect_slogans(strip_orphan_number_bold(pain))
    pain = normalize_display_markdown(pain, customer_name)
    if pain and re.search(r"(?:安视交换机|多业务安全网关|营业网点[A-Z]?)$", pain.strip()):
        pain = ""
    if not pain or is_placeholder_field(pain):
        return ""
    if _MARKETING_SEMICOLON_BULLETS_RE.match(re.sub(r"\s+", "", pain)):
        return ""
    if _GENERIC_EFFECT_RE.search(pain):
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
