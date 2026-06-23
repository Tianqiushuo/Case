"""案例正文拆分与清洗 — 将混在一起的方案介绍/方案效果/客户需求拆回独立字段。"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.services.mineru_value import strip_pain_points_pollution, looks_like_background_not_effect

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
    (r"[-–—]\s*【价值收益】", "value"),
    (r"【价值收益】", "value"),
    (r"###\s*\*?\*?【方案价值】\*?\*?", "value"),
    (r"###\s*\*?\*?【价值收益】\*?\*?", "value"),
    (r"[-–—]\s*方案价值", "value"),
    (r"[-–—]\s*价值收益", "value"),
    (r"(?<=[。；;！？!?])\s*方案价值", "value"),
    (r"(?<=[。；;！？!?])\s*价值收益", "value"),
    (r"^方案价值\b", "value"),
    (r"^价值收益\b", "value"),
    (r"\*{1,3}价值收益\*{1,3}", "value"),
    (r"\*\*价值收益\*\*", "value"),
    (r"方案亮点", "value"),
    (r"\*\*客户价值\*\*", "value"),
    (r"客户价值", "value"),
    (r"\*\*方案价值\*\*", "value"),
    (r"方案价值", "value"),
    (r"\*\*用户证言\*\*", "value"),
    (r"用户证言", "value"),
    (r"\*\*客户评价\*\*", "value"),
    (r"客户评价", "value"),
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
VALUE_SECTION_HEADER = re.compile(r"\*\*[^*\n]{2,32}\*\*\s*[：:]")
VALUE_SECTION_TITLE_HINT = re.compile(r"管理系统|价值收益|方案效果|方案价值|立体安全|无源供电|用户证言")
MINERU_IMAGE_MD_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_MINERU_SOURCE_TRUNCATE_RE = re.compile(
    r"(?:##\s*#*\s*原文\s*[（(]?\s*MinerU|##\s*原文\s*[（(]MinerU)",
    re.I,
)
_INLINE_MINERU_PAGE_RE = re.compile(r"\(MinerU\s*第\s*\d+\s*页\)", re.I)
_MINERU_PAGE_INLINE_TAIL_RE = re.compile(
    r"(?<=[\u4e00-\u9fff。；;!！?？）)])\s*(?:##\s*#*\s*原文\s*[（(]?\s*MinerU|MinerU\s*第\s*\d+\s*页|\(MinerU)",
    re.I,
)
_MISPLACED_BG_OR_NEEDS_IN_SOLUTION_RE = re.compile(
    r"(?:\*\*(?:项目背景|需求分析)\*\*|##\s*(?:项目背景|需求分析))",
    re.I,
)
_SOLUTION_LEAK_IN_REQUIREMENTS_RE = re.compile(
    r"(?:\*\*(?:智造合理的网络|网络安全的门神|智简运维更省心|解决方案)\*\*|##\s*方案设计)",
    re.I,
)
MINERU_SOURCE_PAGE_POLLUTION_RE = re.compile(
    r"MinerU\s*第\s*\d+\s*页|##\s*#*\s*原文\s*[（(]?\s*MinerU|!\[[^\]]*\]\(segments/",
    re.I,
)
VALUE_POINT_GARBAGE_RE = re.compile(
    r"\*\*价值要点\d*\*\*[：:]?\s*(?:png|jpe?g|svg)\)\s*"
    r"|\*\*(?:png|jpe?g|svg)\)\s*\*\*\s*"
    r"|\*\*(?:png|jpe?g|svg)\)\s*"
    r"|(?<![\u4e00-\u9fff])价值要点\d*[：:]\s*(?:png|jpe?g|svg)\)\s*",
    re.I,
)
CASE_LABEL_TAIL = re.compile(r"\s*\*\*案例[^*：:]+[：:][^*]+\*\*\s*$")
TRAILING_PAGE_NUMBER = re.compile(
    r"(?:\s+\d{1,2})+\s*$"
    r"|\s*\*\*0?\d{1,2}\*\*\s*(?:\*\*[^*]{2,48}\*\*)?\s*$"
)
_PPT_PAGE_MARKER_INLINE_RE = re.compile(r"\s*\*\*0?\d{1,2}\*\*\s*(?:\*\*[^*]{2,48}\*\*)?")
_ORPHAN_TRAILING_STAR_RE = re.compile(r"\s+\*+\s*$")
PLAIN_BACKGROUND_MARKER = re.compile(r"(?:^|\s)(?:客户|用户)背景\s*")
NEEDS_EFFECT_TAIL_MARKER = re.compile(
    r"(?<=[;；。!！?？])\s*(?:多区分部|同部频|同频|标准化|远程|远与程|方案价值|\*\*(?:方案|用户|客户))"
)
BANK_INTRO_MARKER = re.compile(
    r"[-—\s]*\*\*[^*]+[(（][^）)]+[)）]\*\*"
)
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
SOLUTION_TOPOLOGY_SECTION = re.compile(
    r"\s+\d{0,2}\s*\*{1,3}方案拓扑\*{1,3}"
    r"|\s+\*{1,3}价值收益\*{1,3}",
    re.IGNORECASE,
)
# 纪律：疑似 AI 捏造 / 邻栏串案（正文无法在 MinerU 本客户块锚定时视为无效）
FABRICATION_ZHILIANXING_RE = re.compile(
    r"智联星零漫游方案|双向信号放大器|最多可接64个天线"
    r"|用多余的资金.*双机灾备|AGV运行容易趴窝"
)
FABRICATION_PROVENANCE_SOURCES = frozenset({"extract:reextract", "extract:cursor", "llm:reextract"})
SOLUTION_EMBEDDED_NEEDS = re.compile(r"\s+\*\*\d+、(?:用户|客户)需求")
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
    r"(?:信锐(?:网络)?控制器自带(?:大屏展示)?|信锐自主研发|信锐金融精选|制造选信锐|精选方案及案例)"
    r"|(?:\s|^)信锐[\u4e00-\u9fa5]{2,20}(?:方案|交换机).{0,80}"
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
    r"|(?:见原文方案段\s*)?(?:#{1,4}\s*)?\*{0,2}产品与订单[^*\n]*(?:\*\*)?[\s\S]*$"
    r"|\*\*设备总台数\*\*[\s\S]*$"
    r"|\*\*产品线聚类\*\*[\s\S]*$"
    r"|(?:#{1,4}\s*)?\*{0,2}型号明细\*{0,2}[\s\S]*$"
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
    r"(?:涉及产品|主要产品|产品清单|产品与订单|设备选型|产品配置|部署设备|核心设备|选用设备|产品型号|设备清单|建设清单|型号明细|产品线聚类)"
    r"\*{0,2}[：:\s【\[<][\s\S]*$",
    re.IGNORECASE,
)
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
# PPT「建设方案」设备枚举段：与附件一致，保留型号展示
_EQUIPMENT_LIST_SOLUTION_RE = re.compile(
    r"^[（(]?\d+[）).、]?\s*信锐设备[：:].*(?:交换机|控制器|AP)",
    re.I,
)
_MARKDOWN_EFFECT_BULLETS_RE = re.compile(r"(?:^|\n)\s*-\s*\*\*[^*]{2,24}\*\*", re.M)
_CROSS_ORG_TAIL_RE = re.compile(
    r"([\u4e00-\u9fff（）()·\-]{4,48}"
    r"(?:股份有限公司|有限责任公司|有限公司|证券股份有限公司|财产保险股份有限公司|"
    r"教育局|教育科技|人民医院|中医院|"
    r"银行[\u4e00-\u9fff]{0,16}(?:分行|支行)))"
)
_LEADING_PUNCT_RE = re.compile(r"^[;；,，:：\s点)）]+")
_FOREIGN_ORG_LEAD_RE = re.compile(
    r"^[\u4e00-\u9fff（）()·]{4,48}"
    r"(?:教育局|教育科技|人民医院|中医院|有限公司|股份有限公司)"
)
_SOLUTION_SECTION_SALVAGE_RE = re.compile(
    r"(?:\*\*满足[\s\S]{40,}|\*\*[^*\n]{2,20}\*\*\s*[：:][\s\S]{40,})"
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
_REQUIREMENTS_EFFECT_CONFUSION_RE = re.compile(
    r"^(?:需|要求|必须|需要|应当)"
    r"|(?:无缝漫游|多级冗余|单点故障|身份确定|免责声明|健康上网|带宽体验|上网用户身份|身份绑定)"
    r"|\d+个(?:分支)?(?:网点|支行|分行).{0,12}需"
)
_VALUE_EFFECT_HINTS = re.compile(
    r"(?:统一管控|价值收益|广告营销|82号令|网监|认证管理|上网行为审计|客流分析|方案价值|收益"
    r"|网络管理|无线认证|融合管理|价值要点|portal认证|东西向流量)"
)
_VALUE_HTML_TABLE_RE = re.compile(
    r"<table>[\s\S]*?<td>([^<]{2,32})</td>[\s\S]*?<td>([^<]{10,})</td>[\s\S]*?</table>",
    re.IGNORECASE,
)

FOOTER_PATTERN = re.compile(
    r"(?:\s|^)(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例"
    r"(?:\s+(?:0[1-9]|1[0-9])\s+[\u4e00-\u9fa5]+行业案例)*\s*$"
)
CASE_TAG_FOOTER = re.compile(r"\s*#\s*\d+\s*\*\*[\u4e00-\u9fa5]+案例\*\*\s*$")
SECTION_HEADER = re.compile(r"^[-–—]?\s*(?:###\s*\*?\*?)?【[^】]+】\*?\*?\s*")
PLAIN_VALUE_HEADER = re.compile(r"^方案(?:亮点|价值)\s*")
CROSS_CASE_REQ_TAIL_RE = re.compile(
    r"[●•]\s*移动化需求：.*"
    r"|高带宽应用要求：.*政府办公.*"
    r"|\*\*(?:04|05|06|07|08|09|10)\*\*\s*\*\*[^*]{4,32}\*\*"
    r"|\*\*(?:中共)?天津市委党校\*\*"
    r"|\*\*中共天津市委党校\*\*",
    re.S,
)
CROSS_CASE_SOLUTION_TAIL_RE = re.compile(
    r"\*\*(?:04|05|06|07|08|09|10)\*\*.*$"
    r"|\*\*(?:中共)?天津市委党校\*\*.*$"
    r"|\*\*中共天津市委党校\*\*.*$"
    r"|\*\*农村商业银行股份有限公司[（(]金融[）)]\*\*.*$"
    r"|\*\*[^*]{4,40}(?:股份有限公司|有限公司)[（(][^）)]{2,12}[）)]\*\*\s*[\u4e00-\u9fff].*$",
    re.S,
)
MINERU_BOLD_QUOTE_RE = re.compile(r"\*\*>\*\*|\*\*>\s*|\s*>\*\*")
PPT_BOLD_TAG_RUN_RE = re.compile(r"(?:\*\*[^*：:]{2,28}\*\*\s*){2,}")
SOLUTION_FUNCTION_VALUE_RE = re.compile(r"功能价值[：:]\s*", re.I)


def strip_cross_case_requirements_tail(text: str) -> str:
    body = (text or "").strip()
    if not body:
        return ""
    m = CROSS_CASE_REQ_TAIL_RE.search(body)
    if m and m.start() > 40:
        body = body[: m.start()].strip()
    return body.rstrip("。；;，, ")


def strip_cross_case_solution_tail(text: str) -> str:
    body = (text or "").strip()
    if not body:
        return ""
    m = CROSS_CASE_SOLUTION_TAIL_RE.search(body)
    if m and m.start() > 40:
        body = body[: m.start()].strip()
    return body


def strip_leading_punctuation_artifacts(text: str | None) -> str:
    body = _LEADING_PUNCT_RE.sub("", (text or "").strip())
    body = re.sub(r"^项目背景\s*", "", body, count=1)
    # MinerU 产品线标签误粘在段首（如「无线 陆家嘴国泰人寿…」）
    body = re.sub(
        r"^(?:无线|NAC|交换机|防火墙|物联网|上网行为管理|IPSIP)\s+(?=[\u4e00-\u9fff（(])",
        "",
        body,
        count=1,
    )
    return body


def strip_foreign_org_lead_pollution(text: str | None, company_name: str | None) -> str:
    """拼图页误把下一教育局/机构简介写入方案段时，去掉段首外来机构或 salvage 方案小节。"""
    body = strip_leading_punctuation_artifacts(text)
    if not body or not company_name:
        return body
    cust = re.sub(r"[\s（）()·—]", "", company_name)
    match = _FOREIGN_ORG_LEAD_RE.match(body)
    if not match:
        return body
    other = re.sub(r"[\s（）()·—]", "", match.group(0))
    if not other or other == cust or cust in other or other in cust:
        return body
    salvaged = _SOLUTION_SECTION_SALVAGE_RE.search(body)
    if salvaged and salvaged.start() > 12:
        return body[salvaged.start() :].strip()
    return ""


def split_solution_and_function_value(text: str) -> tuple[str, str]:
    """能源等区域案例：solution 混入「功能价值」时拆分。"""
    body = (text or "").strip()
    if not body or not SOLUTION_FUNCTION_VALUE_RE.search(body):
        return body, ""
    parts = SOLUTION_FUNCTION_VALUE_RE.split(body, maxsplit=1)
    sol = parts[0].strip().rstrip("。；;，, ")
    val = parts[1].strip() if len(parts) > 1 else ""
    if sol.startswith("建设内容"):
        sol = re.sub(r"^建设内容[：:]\s*", "", sol).strip()
    value_blocks: list[str] = []
    if val:
        chunks = re.split(r"(?=\d+[.．、]\s*)", re.sub(r"\s+", " ", val))
        for chunk in chunks:
            m = re.match(r"(\d+)[.．、]\s*(.+)", chunk.strip())
            if not m:
                continue
            piece = m.group(2).strip().rstrip("。；;")
            tm = re.match(r"^([^：:]{2,28})[：:]\s*(.+)", piece)
            if tm:
                value_blocks.append(f"**{tm.group(1).strip()}**：{tm.group(2).strip()}")
            elif len(piece) >= 10:
                value_blocks.append(piece)
    return sol, "\n\n".join(value_blocks)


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


ORG_INTRO_SIGNALS = re.compile(
    r"创立于\d{4}年|成立于\d{4}年|是一家.{0,12}(?:专业|从事)|"
    r"国家级高新技术企业|领域的龙头企业|制造企业\d+强|"
    r"体外诊断|精耕细作|用心灌溉|创国际一流|全国网点"
)


def strip_doubled_company_name_prefix(text: str, company_name: str | None = None) -> str:
    """去掉「公司名公司名」重复前缀（双栏/混排抽取常见）。"""
    body = (text or "").strip()
    if not body or not company_name:
        return body
    name = company_name.strip()
    if len(name) < 4:
        return body
    doubled = re.compile(rf"^{re.escape(name)}\s*{re.escape(name)}")
    body = doubled.sub(name, body)
    return body.strip()


def looks_like_org_intro_not_needs(text: str | None) -> bool:
    """正文像企业简介而非编号/列表类客户需求。"""
    body = _normalize_text(text or "").strip()
    if len(body) < 36:
        return False
    if len(re.findall(r"\d+[.．、]\s*", body)) >= 2 and re.search(r"\d+[.．、]\s*[\u4e00-\u9fff]", body):
        return False
    if re.search(r"[-*•]\s*[\u4e00-\u9fff]{6,}", body):
        return False
    if re.search(r"需要对|需要可以|希望能够|保障.{0,6}稳定|无线覆盖|厂区|分支|无死角", body):
        return False
    return bool(ORG_INTRO_SIGNALS.search(body))


def requirements_subsumed_by_background(
    requirements: str | None,
    background: str | None,
    project_scene: str | None = None,
    company_name: str | None = None,
) -> bool:
    """客户需求不得与客户简介/项目场景重复。"""
    req = _normalize_text(requirements or "").strip()
    if not req:
        return False
    if company_name:
        req = strip_doubled_company_name_prefix(req, company_name)
    for ref in (background, project_scene):
        if ref and _is_duplicate(req, ref):
            return True
    if looks_like_org_intro_not_needs(req):
        for ref in (background, project_scene):
            if ref and len(ref) >= 40 and _is_duplicate(req, ref):
                return True
        bg_norm = _normalize_similarity(background or "")
        if bg_norm and len(bg_norm) >= 40:
            req_norm = _normalize_similarity(req)
            if len(req_norm) >= 40 and req_norm[: min(80, len(req_norm))] in bg_norm:
                return True
    return False


def clean_requirements_storage_text(
    requirements: str | None,
    company_name: str | None = None,
) -> str:
    """持久化清洗：去掉「客户需求」后重复的企业简介，保留简介前缀供背景提取。"""
    body = (requirements or "").strip()
    if not body:
        return ""
    bg, needs = split_requirements_background(body)
    if not needs:
        return body
    needs = strip_doubled_company_name_prefix(needs, company_name)
    if bg and (_is_duplicate(needs, bg) or looks_like_org_intro_not_needs(needs)):
        return bg.strip()
    if looks_like_org_intro_not_needs(needs) and not bg:
        return ""
    if bg:
        return f"{bg.strip()}\n\n客户需求\n\n{needs.strip()}".strip()
    return needs.strip()


PPT_REQ_SECTION_RE = re.compile(
    r"\*\*(?:需求分析|客户需求|用户需求|项目需求|建设需求)\*\*",
    re.I,
)
PPT_SOL_SECTION_RE = re.compile(r"\*\*解决方案\*\*")
PPT_REQ_SOL_BLOCK_RE = re.compile(
    r"\*\*(?:需求分析|客户需求|用户需求|项目需求|建设需求)\*\*\s*(.+?)\s*\*\*解决方案\*\*\s*(.+)",
    re.S,
)
PPT_MINERU_ARROW_RE = re.compile(r"\*\*>\*\*|\s*###\s*\*\*>\*\*")
PLAIN_TITLE_SUFFIX = (
    r"(?:网络|管理|系统|方案|认证|安全|覆盖|接入|运维|组网|建设|部署|可视|平台|体验|信息网|体系|设计|环境|效果|展示)"
)
PLAIN_TITLE_SECTION_MARKER = re.compile(
    rf"(?:^|[。；;!！?？]\s+)([\u4e00-\u9fff]{{2,18}}{PLAIN_TITLE_SUFFIX})\s+",
)


def split_ppt_plain_title_sections(text: str | None) -> list[tuple[str, str]]:
    """PPT 解决方案页：无加粗小标题 + 正文粘连（整体网络 … 高速可靠…）。"""
    body = re.sub(r"\s+", " ", (text or "").strip())
    if not body or body.count("**") >= 4:
        return []
    markers = list(PLAIN_TITLE_SECTION_MARKER.finditer(body))
    if len(markers) < 2:
        return []
    sections: list[tuple[str, str]] = []
    for index, match in enumerate(markers):
        title = match.group(1).strip()
        start = match.end()
        end = markers[index + 1].start() if index + 1 < len(markers) else len(body)
        section_body = body[start:end].strip().rstrip(";；")
        if len(section_body) < 8:
            return []
        sections.append((title, section_body))
    return sections


def looks_like_plain_title_solution_mash(text: str | None) -> bool:
    return len(split_ppt_plain_title_sections(text)) >= 2


def format_ppt_plain_title_sections(text: str | None) -> str:
    sections = split_ppt_plain_title_sections(text)
    if len(sections) < 2:
        return (text or "").strip()
    lines: list[str] = []
    for title, section_body in sections:
        body = section_body.strip().lstrip(":：")
        if body.startswith(title):
            body = body[len(title) :].lstrip(":： ").strip()
        if body and not re.search(r"[。！？!?；;]$", body):
            body = f"{body}。"
        lines.append(f"**{title}**：{body}")
    formatted = "\n\n".join(lines)
    return _expand_inline_bold_title_sections(formatted)


INLINE_BOLD_TITLE = re.compile(
    r"(?<=[。；;!！?？])\s+\*\*([\u4e00-\u9fff]{2,18})\*\*\s+"
)


def _expand_inline_bold_title_sections(text: str) -> str:
    """段内粘连的 **小标题** 拆成独立分节（如 主动运维 … **东西向流量安全** …）。"""
    blocks = [part.strip() for part in re.split(r"\n\n+", text or "") if part.strip()]
    if not blocks:
        return text or ""
    expanded: list[str] = []
    for block in blocks:
        head = re.match(r"\*\*([^*]+)\*\*：(.*)", block, re.S)
        if not head:
            expanded.append(block)
            continue
        title, body = head.group(1).strip(), head.group(2).strip()
        markers = list(INLINE_BOLD_TITLE.finditer(body))
        if not markers:
            expanded.append(block)
            continue
        cursor = 0
        first_body = body[: markers[0].start()].strip()
        if first_body:
            expanded.append(f"**{title}**：{first_body}")
        for index, marker in enumerate(markers):
            sub_title = marker.group(1).strip()
            start = marker.end()
            end = markers[index + 1].start() if index + 1 < len(markers) else len(body)
            sub_body = body[start:end].strip()
            if sub_body and not re.search(r"[。！？!?；;]$", sub_body):
                sub_body = f"{sub_body}。"
            expanded.append(f"**{sub_title}**：{sub_body}")
    return "\n\n".join(expanded)


def clean_ppt_section_bullets(text: str | None) -> str:
    """清理 MinerU 需求段箭头/页码碎片。"""
    body = PPT_MINERU_ARROW_RE.sub(" ", text or "")
    body = re.sub(r"\s{2,}", " ", body).strip()
    body = re.sub(r"\s*#{1,6}\s*$", "", body).strip()
    body = re.sub(r"\s*●\s*", "\n● ", body).strip()
    return body.strip()


def extract_ppt_req_sol_sections(text: str | None) -> tuple[str, str]:
    """按 PPT「需求分析」「解决方案」标题拆段（需求分析→客户需求，解决方案→方案介绍）。"""
    body = strip_mineru_markdown_artifacts(text or "").strip()
    if not body:
        return "", ""
    match = PPT_REQ_SOL_BLOCK_RE.search(body)
    if not match:
        return "", ""
    req = clean_ppt_section_bullets(match.group(1))
    sol = re.sub(r"\s+", " ", match.group(2)).strip()
    sol = strip_solution_customer_intro_tail(sol)
    return req.strip(), sol.strip()


def strip_solution_customer_intro_tail(text: str | None, company_name: str | None = None) -> str:
    """方案段尾部误入下一客户/景区简介块。"""
    body = (text or "").strip()
    if not body:
        return ""
    for pattern in (
        r"\s*\*\*(?:用户简介|案例介绍)\*\*",
        r"\s*\*\*(?:教育|医疗|金融|政府|文旅|商企)[:：][^*]{4,48}\*\*",
        r"\s*\*\*[\u4e00-\u9fff]{4,40}(?:景区|有限公司|股份有限公司|医院|学院|大学|学校|集团)\*\*",
    ):
        cut = re.search(pattern, body)
        if cut and cut.start() > 80:
            body = body[: cut.start()].strip()
            break
    if company_name:
        esc = re.escape(company_name.strip())
        body = re.sub(rf"\s*\*\*{esc}\*\*[\s\S]*$", "", body).strip()
    return body.strip()


CASE_INDEX_HTML_START = re.compile(
    r"##\s*\*\*[^*]*(?:重点案例|落地案例|精选案例|更多[^*]*案例)[^*]*\*\*"
    r"|\s*广西重点案例\s*"
    r"|<table\b"
    r"|<tr\b"
    r"|<td\b",
    re.I,
)
COMMON_OCR_TYPOS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"拜托了传统繁琐运维"), "摆脱了传统繁琐运维"),
    (re.compile(r"拜托了传统繁琐"), "摆脱了传统繁琐"),
)


def apply_common_ocr_typos(text: str | None) -> str:
    body = text or ""
    for pattern, repl in COMMON_OCR_TYPOS:
        body = pattern.sub(repl, body)
    return body


def strip_case_index_html_pollution(text: str | None) -> str:
    """去掉 PPT 尾页案例索引表（广西重点案例 <tr><td>…）。"""
    body = (text or "").strip()
    if not body:
        return ""
    match = CASE_INDEX_HTML_START.search(body)
    if match and match.start() > 48:
        body = body[: match.start()].strip()
    body = re.sub(r"</?(?:table|tr|td|th)\b[^>]*>", "", body, flags=re.I)
    body = re.sub(r"；?\s*广西重点案例\s*$", "", body).strip()
    return body.rstrip("；;，,")


def _effect_subsumed_by_solution(effect: str, solution: str) -> bool:
    """方案效果与方案介绍大量重叠（含编号价值点重复）。"""
    if not effect or not solution:
        return False
    eff = _normalize_similarity(strip_case_index_html_pollution(effect))
    sol = _normalize_similarity(solution)
    if len(eff) >= 40 and eff in sol:
        return True
    bullets = re.findall(r"[（(]\s*\d+\s*[）)][^（(]{12,}", effect)
    if len(bullets) >= 2:
        hits = sum(1 for b in bullets if _normalize_similarity(b) in sol)
        if hits >= 2:
            return True
    return _is_duplicate(effect, solution)


HOSPITAL_HEADING_IN_TEXT_RE = re.compile(
    r"[\u4e00-\u9fffA-Za-z0-9·（）()]{3,32}"
    r"(?:人民医院|中医医院|中医院|附属医院|妇幼保健院|眼科医院|传染病医院|儿童医院|卫生服务中心|中心医院|总医院)"
)
SCHOOL_ORG_HEADING_IN_TEXT_RE = re.compile(
    r"[\u4e00-\u9fffA-Za-z0-9·（）()]{2,28}"
    r"(?:师范大学|职业技术学院|职业学院|大学|学院|中学|小学)"
)
# 简介正文中「…为一体的三级甲等妇幼保健院」等描述句，非拼图页客户标题
_HOSPITAL_HEADING_DESC_FRAGMENT_RE = re.compile(
    r"为一体的|等级的|满意的|建设的|位于|是我市|致力于|始终坚持|保健临床|大专科"
)
_SCHOOL_HEADING_DESC_FRAGMENT_RE = re.compile(
    r"智慧教室|无线覆盖|数据中心|物理环境|节能减排|智能环境|人来等开|人走灯关|"
    r"管理界面|智能巡检|稳定承载|上网权限|ALL\s*IN\s*ONE"
)


def _collage_org_headings_in_text(text: str) -> list[tuple[int, str]]:
    body = re.sub(r"\s+", " ", _normalize_text(text or "")).strip()
    seen: set[str] = set()
    hits: list[tuple[int, str]] = []
    for pattern, desc_frag in (
        (HOSPITAL_HEADING_IN_TEXT_RE, _HOSPITAL_HEADING_DESC_FRAGMENT_RE),
        (SCHOOL_ORG_HEADING_IN_TEXT_RE, _SCHOOL_HEADING_DESC_FRAGMENT_RE),
    ):
        for m in pattern.finditer(body):
            name = re.sub(r"\s+", "", m.group(0))
            if desc_frag.search(name):
                continue
            if pattern is SCHOOL_ORG_HEADING_IN_TEXT_RE and re.search(
                r"覆盖|巡检|安全|用电|节能|环境|管理界面|无线|组网|认证|能耗|追溯",
                name,
            ):
                continue
            if re.search(r"挂牌|附属|前身为|始建于|成立于|位于|是一所|是一家", name):
                continue
            if name in seen:
                continue
            seen.add(name)
            hits.append((m.start(), name))
    hits.sort(key=lambda x: x[0])
    return hits


def _hospital_headings_in_text(text: str) -> list[tuple[int, str]]:
    return _collage_org_headings_in_text(text)


def detect_collage_hospital_pollution(text: str | None, customer_name: str | None) -> tuple[bool, list[str]]:
    """PPT 拼图页：正文中出现多家医院/学校/机构标题。"""
    body = (text or "").strip()
    name = sanitize_customer_display_name(customer_name) or (customer_name or "").strip()
    if not body or not name:
        return False, []
    headings = _collage_org_headings_in_text(body)
    if len(headings) < 2:
        return False, []
    name_compact = re.sub(r"[\s（）()]", "", name)
    foreign: list[str] = []
    for _, h in headings:
        hc = re.sub(r"[\s（）()]", "", h)
        if name in h or h in name or (len(name) >= 4 and name[:4] in h):
            continue
        if name_compact in hc or hc in name_compact:
            continue
        foreign.append(h)
    if len(foreign) >= 2:
        return True, foreign
    if len(headings) >= 3 and foreign:
        return True, foreign
    if foreign and headings[0][0] <= 12 and headings[0][1] in foreign:
        return True, foreign
    return False, []


_PLAIN_NEXT_CASE_RE = re.compile(
    r"\n([^\n#\d]{3,28}(?:医院|中医院|人民医院|总医院|卫生院|大学|学院|中学|集团))\s*\n+\s*(?:用户简介|用户背景|###\s*\*\*用户)",
    re.M,
)


def extract_collage_customer_block(text: str | None, customer_name: str | None) -> str:
    """拼图页 OCR 混排：截取当前客户名至下一客户标题之间的正文。"""
    body = (text or "").strip()
    name = sanitize_customer_display_name(customer_name) or (customer_name or "").strip()
    if not body or not name:
        return body
    for pat in (
        rf"(?:^|\n)##\s*\*\*{re.escape(name)}\*\*",
        rf"(?:^|\n)##\s+{re.escape(name)}\s*$",
        rf"(?:^|\n)##\s*\*\*[^*]*{re.escape(name[:6])}[^*]*\*\*",
        rf"\*\*{re.escape(name)}\*\*",
        rf"\*\*[^*]*{re.escape(name[:6])}[^*]*\*\*",
    ):
        m = re.search(pat, body, re.M)
        if m:
            from app.services.mineru_value import trim_chunk_at_next_case

            return trim_chunk_at_next_case(body[m.start() :]).strip()
    plain_start = re.search(rf"(?:^|\n){re.escape(name)}\s*\n", body)
    if plain_start:
        tail = body[plain_start.start() :]
        for nm in _PLAIN_NEXT_CASE_RE.finditer(tail, 40):
            other = nm.group(1).strip()
            if name in other or other in name or (len(name) >= 4 and name[:4] in other):
                continue
            return tail[: nm.start()].strip()
        from app.services.mineru_value import trim_chunk_at_next_case

        return trim_chunk_at_next_case(tail).strip()
    flat = re.sub(r"\s+", " ", _normalize_text(body)).strip()
    headings = _hospital_headings_in_text(flat)
    if not headings:
        return body
    my_idx: int | None = None
    for i, (_, h) in enumerate(headings):
        if name in h or h in name or (len(name) >= 4 and name[:4] in h):
            my_idx = i
            break
    if my_idx is None:
        return body
    start = headings[my_idx][0]
    if my_idx + 1 < len(headings):
        end = headings[my_idx + 1][0]
        return flat[start:end].strip()
    return flat[start:].strip()


def split_collage_block_to_fields(block: str, customer_name: str | None) -> tuple[str, str]:
    """拼图块拆为客户简介 + 方案介绍（标题/亮点）。"""
    body = re.sub(r"\s+", " ", (block or "").strip())
    name = sanitize_customer_display_name(customer_name) or (customer_name or "").strip()
    if not body:
        return "", ""
    body = re.sub(rf"^{re.escape(name)}\s*", "", body).strip()
    theme = ""
    highlights: list[str] = []
    chunk = body
    if name in chunk:
        chunk = chunk.replace(name, "", 1).strip()
    segs = [s.strip() for s in re.split(r"\s+", chunk) if s.strip()]
    if segs:
        theme = segs[0]
        highlights = segs[1:]
    else:
        theme = ""
        highlights = []
    scene = f"{name}，{theme.rstrip('。')}。" if theme else name
    if highlights:
        solution = "；".join(h.rstrip("。；;") for h in highlights) + "。"
    else:
        solution = ""
    return scene, solution


_BOLD_COLLAGE_NEXT_ORG_RE = re.compile(
    r"\*\*([^*]{2,40}(?:师范大学|职业技术学院|职业学院|大学|学院|中学|小学|医院|有限公司))\*\*"
)


def extract_education_bold_collage_fields(
    chunk: str | None,
    customer_name: str | None,
) -> dict[str, str] | None:
    """教育拼图页：**校名** + 若干 **要点**；无客户简介/需求段则对应字段留空。"""
    body = (chunk or "").strip()
    name = sanitize_customer_display_name(customer_name) or (customer_name or "").strip()
    if not body or not name:
        return None
    start = None
    for pat in (
        rf"\*\*{re.escape(name)}\*\*",
        rf"\*\*[^*]*{re.escape(name[:6])}[^*]*\*\*",
    ):
        m = re.search(pat, body)
        if m:
            start = m.end()
            break
    if start is None:
        return None
    tail = body[start:]
    name_compact = re.sub(r"[\s（）()]", "", name)
    nxt = None
    for m in _BOLD_COLLAGE_NEXT_ORG_RE.finditer(tail):
        found = re.sub(r"[\s（）()]", "", m.group(1))
        if found == name_compact or name_compact in found or found in name_compact:
            continue
        nxt = m
        break
    section = tail[: nxt.start()] if nxt else tail
    section = MINERU_IMAGE_MD_RE.sub("", section)
    bullets = [
        b.strip()
        for b in re.findall(r"\*\*([^*]+)\*\*", section)
        if b.strip() and len(b.strip()) >= 2
    ]
    if not bullets:
        return None
    solution = "；".join(b.rstrip("。；;") for b in bullets) + "。"
    return {
        "project_scene": "",
        "requirements": "",
        "solution": solution,
        "pain_points": "",
    }


def _locate_education_bold_collage_chunk(row: Any) -> str:
    """教育拼图页无「客户需求」段时，按 **校名** 锚定 MinerU 块。"""
    from app.services.mineru_value import MINERU_ROOT, trim_chunk_at_next_case

    collection = (getattr(row, "source_collection", None) or "").strip()
    name = sanitize_customer_display_name(row.customer_name) or (row.customer_name or "").strip()
    if not collection or not name:
        return ""
    full_path = MINERU_ROOT / collection / "full.md"
    if not full_path.is_file():
        return ""
    full = full_path.read_text(encoding="utf-8")
    m = re.search(rf"\*\*{re.escape(name)}\*\*", full)
    if not m and len(name) >= 6:
        m = re.search(rf"\*\*[^*]*{re.escape(name[:6])}[^*]*\*\*", full)
    if not m:
        return ""
    return trim_chunk_at_next_case(full[m.start() : m.start() + 4000])


def try_resolve_collage_case_fields(row: Any) -> dict[str, str] | None:
    """多案拼图：仅从 MinerU 锚定块提取；失败返回 None（调用方应清空并列入人工补全）。"""
    from app.services.mineru_value import locate_bounded_case_chunk

    chunk = locate_bounded_case_chunk(row) or _locate_education_bold_collage_chunk(row)
    if not chunk:
        return None
    bold = extract_education_bold_collage_fields(chunk, row.customer_name)
    if bold:
        return bold
    block = extract_collage_customer_block(chunk, row.customer_name)
    if not block or block == chunk:
        polluted, _ = detect_collage_hospital_pollution(chunk, row.customer_name)
        if polluted:
            return None
        return None
    scene, sol = split_collage_block_to_fields(block, row.customer_name)
    if is_foreign_customer_content(scene, row.customer_name):
        scene = ""
    if not scene and not sol:
        return None
    return {
        "project_scene": scene if scene and scene != (row.customer_name or "") else "",
        "requirements": "",
        "solution": sol,
        "pain_points": "",
    }


def strip_collage_pollution_from_fields(
    project_scene: str | None,
    solution: str | None,
    customer_name: str | None,
) -> tuple[str, str]:
    merged = dedupe_repeated_block(project_scene or solution or "")
    polluted, _ = detect_collage_hospital_pollution(merged, customer_name)
    if not polluted:
        scene = dedupe_repeated_block((project_scene or "").strip())
        sol = dedupe_repeated_block((solution or "").strip())
        return scene, sol
    block = extract_collage_customer_block(merged, customer_name)
    return split_collage_block_to_fields(block, customer_name)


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


PROJECT_PROCESS_CUT_RE = re.compile(
    r"(?:\*\*)?[一二三四五六七八九十\d]+[、.．]\s*项目过程(?:\*\*)?"
    r"|(?:#{1,3}\s*)?(?:\*\*)?三、项目过程(?:\*\*)?"
    r"|\s*三、项目过程\b"
)
PROJECT_BACKGROUND_HEADER_RE = re.compile(
    r"^(?:#{1,3}\s*)?(?:\*\*)?[一二三四五六七八九十\d]+[、.．]\s*项目背景(?:\*\*)?\s*"
)


def strip_project_scene_to_background(text: str | None) -> str:
    """客户简介仅保留「项目背景」段，截掉项目过程/竞争复盘等。"""
    body = _normalize_text(text or "").strip()
    if not body:
        return ""
    cut = PROJECT_PROCESS_CUT_RE.search(body)
    if cut and cut.start() > 16:
        body = body[: cut.start()].strip()
    body = PROJECT_BACKGROUND_HEADER_RE.sub("", body).strip()
    body = re.sub(r"^——[^。；;]{4,48}项目\s*$", "", body, flags=re.M).strip()
    return body


def strip_requirements_intro_pollution(
    text: str,
    project_scene: str | None = None,
    company_name: str | None = None,
) -> str:
    """requirements 误入客户简介前缀或「客户需求」标题。"""
    body = strip_mineru_markdown_artifacts(text).strip()
    if not body:
        return ""
    body = strip_doubled_company_name_prefix(body, company_name)
    match = re.search(r"(?:\*\*)?(?:客户|用户)需求(?:\*\*)?", body)
    if match and match.start() > 0:
        body = body[match.end() :].strip()
    elif match and match.start() == 0:
        body = body[match.end() :].strip()
    body = strip_doubled_company_name_prefix(body, company_name)
    intro_match = re.match(
        r"^[\u4e00-\u9fff（）()·，,、\s]{8,200}?(?:决定无线覆盖|决定.{2,12}覆盖|提升自身的服务水平).{0,80}。",
        body,
    )
    if intro_match and (not project_scene or _is_duplicate(intro_match.group(0), project_scene)):
        body = body[intro_match.end() :].strip()
    org_intro = re.match(
        rf"^(?:{re.escape(company_name.strip())}\s*)?"
        r"[\u4e00-\u9fff（）()·，,、\s]{8,240}?"
        r"(?:创立于|成立于)\d{{4}}年.+?(?:奋斗|发展|使命|愿景)。",
        body,
    ) if company_name and len(company_name.strip()) >= 4 else None
    if org_intro and (not project_scene or _is_duplicate(org_intro.group(0), project_scene)):
        body = body[org_intro.end() :].strip()
    if looks_like_org_intro_not_needs(body) and project_scene and _is_duplicate(body, project_scene):
        return ""
    if looks_like_org_intro_not_needs(body) and not re.search(r"\d+[.．、]\s*[\u4e00-\u9fff]", body):
        return ""
    return strip_cross_case_requirements_tail(body)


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


EFFECT_BLOCK_MARKER = re.compile(
    r"(?:#{1,3}\s*)?(?:\*\*)?(?:方案价值|价值收益|方案效果)(?:\*\*)?(?!\s*[：:])",
    re.I,
)


def extract_embedded_effect_block(text: str) -> str:
    """从 pain_points 等混排正文提取「方案价值/价值收益」段（PPT 方案效果源）。"""
    body = _normalize_text(text).strip()
    if not body:
        return ""
    match = EFFECT_BLOCK_MARKER.search(body)
    if not match:
        return ""
    rest = body[match.end() :].lstrip()
    end = re.search(
        r"\s*#{1,6}\s*\*\*(?:项目背景|解决方案|客户需求|用户背景|方案亮点)\*\*"
        r"|\s+\*\*(?:项目背景|解决方案|客户需求|用户背景|方案亮点)\*\*"
        r"|\n##\s*\*\*[^*]{4,48}\*\*",
        rest,
    )
    chunk = rest[: end.start()].strip() if end and end.start() > 12 else rest
    chunk = EFFECT_FOOTER_MARKER.split(chunk, maxsplit=1)[0].strip()
    chunk = re.sub(r"^#{1,6}\s+", "", chunk).strip()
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


def strip_mineru_image_pollution(text: str | None) -> str:
    """去除 MinerU 图片占位/价值要点编号与扩展名粘连（png)![](images/...)）。"""
    body = (text or "").strip()
    if not body:
        return ""
    body = MINERU_IMAGE_MD_RE.sub("", body)
    body = re.sub(r"!\[[^\]]*\]\(segments/[^\s)]+\)?", "", body, flags=re.I)
    body = re.sub(
        r"segments/[^\s\)\n]+\.(?:png|jpe?g|gif|webp|svg)\)?",
        "",
        body,
        flags=re.I,
    )
    body = re.sub(r"!\[\]\(images/[^\s)]+\)?", "", body, flags=re.I)
    body = re.sub(r"!\[[^\]]*\]\(images/[^\s)]+\)?", "", body, flags=re.I)
    body = VALUE_POINT_GARBAGE_RE.sub("", body)
    body = re.sub(r"\(\s*images/[^)]+\)", "", body, flags=re.I)
    body = re.sub(r"(?<=\()([^）)]*?)\*\*([：:])", r"\1\2", body)
    body = re.sub(
        r"\*\*([^*：:\n]{2,24})\*\*(?![：:])\s*(?=[\u4e00-\u9fff（(])",
        r"**\1**：",
        body,
    )
    body = re.sub(r"\*{3,}", "**", body)
    body = re.sub(r"[^\S\n]+", " ", body)
    body = re.sub(r" *\n *", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def repair_orphan_value_header(text: str) -> str:
    """修复方案效果首段标题被误剥后残留的「:正文」。"""
    body = (text or "").strip()
    if "**方案亮点**" in body or "**方案价值**" in body:
        return body
    if not body or re.match(r"^\*\*[^*\n]{2,32}\*\*\s*[：:]", body):
        return body
    split = re.search(r"\n+\*\*[^*\n]{2,32}\*\*\s*[：:]", body)
    if not split or split.start() < 8:
        return body
    lead = body[: split.start()].strip().lstrip("：:").strip()
    if len(lead) < 8:
        return body
    if re.search(r"认证|实名", lead):
        title = "网络认证管理系统"
    elif re.search(r"限速|流控|带宽", lead):
        title = "网络流量管理系统"
    elif re.search(r"应用|非法网站|82号令", lead):
        title = "网络应用管理系统"
    else:
        return body
    tail = body[split.start() :].lstrip("\n")
    return f"**{title}**：{lead}\n\n{tail}"


def _finalize_effect_text(body: str) -> str:
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    if "**方案亮点**" in body or "**方案价值**" in body:
        body = TRAILING_PAGE_NUMBER.sub("", body).strip()
        body = CASE_LABEL_TAIL.sub("", body).strip()
        body = EFFECT_FOOTER_MARKER.split(body, maxsplit=1)[0].strip()
        body = _strip_footer(dedupe_repeated_block(body))
        if len(re.sub(r"[*#\s\d]", "", body)) < 24:
            return ""
        return body
    body = CASE_INDEX_PREFIX.sub("", body).strip()
    body = repair_orphan_value_header(body)
    if not VALUE_SECTION_HEADER.search(body):
        while True:
            header = CASE_TITLE_HEADER.match(body)
            if not header:
                break
            if VALUE_SECTION_TITLE_HINT.search(header.group(0)) or "方案亮点" in header.group(0):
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

    if "**方案亮点**" in body or "**方案价值**" in body:
        return _finalize_effect_text(body)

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
    if match:
        following = text[match.end() : match.end() + 280]
        if (
            "成立于" in following
            or "全国网点" in match.group()
            or "全国" in following[:80]
            or re.search(r"\*\*[^*]+Bank", following[:40], re.I)
        ):
            return text[: match.start()].strip().rstrip("-— ")
    # 无 ** 包裹的「成立于」简介尾缀（MinerU 线性读出）
    founded = re.search(
        r"[-—\s]*\*\*[^*]{2,24}(?:Bank|银行)[^*]*\*\*[^。]{0,40}成立于",
        text,
    )
    if founded and founded.start() > 80:
        return text[: founded.start()].strip().rstrip("-— ")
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


ARCHIVAL_META_MARKER_RE = re.compile(
    r"(?:^|[\s\-—#])(?:\*\*)?(?:序号|来源合集|源文件|工商信息|业界知名度|设备台数|建设时间)(?:\*\*)?[：:【\]]"
    r"|inbox/[^/\s]+/"
    r"|\{'tags':\s*\["
)
ARCHIVAL_SCENE_SECTION_RE = re.compile(
    r"##\s*项目场景\s*(.+?)(?=\n##|\Z)",
    re.S,
)


def is_archival_metadata_blob(text: str | None) -> bool:
    """入库/抽取流水线目录头（序号、来源合集、源文件等），非面向用户的正文。"""
    body = (text or "").strip()
    if not body:
        return False
    markers = len(ARCHIVAL_META_MARKER_RE.findall(body))
    if markers >= 2:
        return True
    if markers >= 1 and re.search(r"(?:来源合集|源文件|序号)", body):
        return True
    if body.startswith("# ") and "**序号**" in body:
        return True
    return False


def strip_archival_metadata_blob(text: str | None) -> str:
    """去掉归档目录元数据；若仅剩项目场景标签则返回该标签。"""
    body = (text or "").strip()
    if not body or not is_archival_metadata_blob(body):
        return body
    scene_match = ARCHIVAL_SCENE_SECTION_RE.search(body)
    if scene_match:
        scene = scene_match.group(1).strip()
        if scene and not is_archival_metadata_blob(scene):
            return scene
    tail = re.sub(
        r"^[\s\S]*?业界知名度[：:][^#\n]+",
        "",
        body,
    ).strip()
    tail = re.sub(r"^##\s*项目场景\s*", "", tail).strip()
    if tail and not is_archival_metadata_blob(tail) and len(tail) >= 8:
        return tail
    return ""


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
    r"交换机|控制器|网关|NAP-|NAC-|信锐技术|无线网络解决方案|信锐(?:提供|助力|方案)"
)
LIST_MARKER_LINE = re.compile(r"^\s*[-*+•]\s+")


_WLAN_CATALOG_RE = re.compile(r"(?:深圳办)?WLAN市场典型案例")
_CONTENTS_CATALOG_RE = re.compile(
    r"CONTENTS|(?:^|\s)目录\s*(?:\d{2}\s*){3,}",
    re.I | re.M,
)
_CONTENTS_CATALOG_NAMES_RE = re.compile(
    r"(?:银行|景区|火锅|学院|大学|分行|支行)",
)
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


def is_contents_catalog_requirements(text: str | None) -> bool:
    """PPT 目录页 OCR：CONTENTS / 目录 + 多客户名录误入 requirements。"""
    body = re.sub(r"\s+", " ", (text or "").strip())
    if not body:
        return False
    if _CONTENTS_CATALOG_RE.search(body):
        return True
    if re.search(r"目录", body) and len(re.findall(r"\d{2}", body)) >= 4:
        if _CONTENTS_CATALOG_NAMES_RE.search(body) and body.count("金融") + body.count("文旅") >= 2:
            return True
    return False


def strip_contents_catalog_pollution(text: str | None) -> str:
    if is_contents_catalog_requirements(text):
        return ""
    return (text or "").strip()


def is_catalog_requirements(text: str | None) -> bool:
    body = (text or "").strip()
    if is_contents_catalog_requirements(body):
        return True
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
        or is_archival_metadata_blob(body)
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


def looks_like_numbered_solution_value(text: str | None) -> bool:
    """单页版「方案价值」或 PPT 编号方案段，勿从 pain_points 提取为客户需求。"""
    body = (text or "").strip()
    numbered_lines = len(re.findall(r"^\d+[.．、]\s*", body, re.M))
    if numbered_lines < 2:
        colon_items = re.findall(r"\d+[.．、]\s*[\u4e00-\u9fff]{2,10}[：:]", body)
        if len(colon_items) < 2:
            return False
    if re.search(
        r"信锐|保障和限制|大数据分析|提升.{0,8}安全|等保|可视化|零漫游|运维|识别业务应用",
        body,
    ):
        return True
    # PPT 方案项：1、短标题：正文（含部署/实现/采用等建设表述）
    colon_items = re.findall(r"\d+[.．、]\s*[\u4e00-\u9fff]{2,10}[：:]", body)
    if len(colon_items) >= 2 and REAL_SOLUTION_HINTS.search(body):
        return True
    return False


def looks_like_requirements_not_effect(text: str | None) -> bool:
    """方案效果误填为需求/痛点摘要（需…、无缝漫游等），而非价值收益。"""
    body = _normalize_text(text or "").strip()
    if not body or len(body) < 12:
        return False
    if len(re.findall(r"\*\*[^*\n]{2,32}\*\*\s*[：:]", body)) >= 2:
        return False
    if _VALUE_EFFECT_HINTS.search(body):
        return False
    if _REQUIREMENTS_EFFECT_CONFUSION_RE.search(body):
        return True
    if body.startswith("需") and ("；" in body or ";" in body):
        return True
    if re.search(r"(?:^|[；;。\n])需(?:求|要)", body) and (";" in body or "；" in body):
        return True
    return False


def extract_value_benefits_from_html(text: str) -> str:
    """从 MinerU HTML 表格提取价值收益（方案效果）。"""
    body = text or ""
    marker = re.search(r"\*{0,3}价值收益\*{0,3}", body)
    if not marker:
        return ""
    tail = body[marker.end() : marker.end() + 3500]
    stop = re.search(
        r"信锐金融精选方案及案例"
        r"|\n\*\*[^*]{4,48}\*\*\s*\n+\*\*用户背景\*\*"
        r"|\n\*\*方案拓扑\*\*",
        tail,
    )
    if stop and stop.start() > 40:
        tail = tail[: stop.start()]
    blocks: list[str] = []
    for match in _VALUE_HTML_TABLE_RE.finditer(tail):
        title = re.sub(r"\s+", " ", match.group(1).strip())
        title = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", title)
        desc = re.sub(r"\s+", " ", match.group(2).strip())
        if len(title) < 2 or len(desc) < 10:
            continue
        if re.fullmatch(r"\d+", title):
            continue
        blocks.append(f"**{title}**：{desc}")
        if len(blocks) >= 6:
            break
    return "\n\n".join(blocks)


def clean_effect_text(text: str, company_name: str | None = None) -> str:
    """清洗方案效果/价值收益正文。"""
    body = strip_case_index_html_pollution(text)
    body = apply_common_ocr_typos(body)
    body = strip_mineru_image_pollution(body)
    body = strip_pain_points_pollution(extract_value_benefits_from_html(body) or body.strip())
    next_case = re.search(r"\n##\s*\*\*[^*]{4,48}(?:学校|学院|大学)[^*]*\*\*", body)
    if next_case:
        title = body[next_case.start() : next_case.end()]
        if not company_name or company_name not in title:
            body = body[: next_case.start()].strip()
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    body = strip_non_effect_sections(body)
    body = strip_secret_product_content(body)
    body = _strip_footer(dedupe_repeated_block(body))
    if "**方案亮点**" not in body and "**方案价值**" not in body:
        body = _finalize_effect_text(body)
    if company_name and ("农行" in company_name or "农业银行" in company_name):
        body = body.replace("招行APP", "农行APP").replace("招行办公", "农行办公").replace("招行理财", "农行理财")
    if "**方案亮点**" in body and "**方案价值**" in body:
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
    else:
        body = normalize_display_markdown(body, company_name)
    if not body or is_placeholder_field(body) or looks_like_requirements_not_effect(body):
        return ""
    if looks_like_background_not_effect(body):
        return ""
    body = strip_trailing_symbol_artifacts(body)
    return body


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


_PPT_HTML_UNDERLINE_RE = re.compile(r"<u>[_\s\t]*</u>", re.I)
_PPT_FOOTER_TAIL_RE = re.compile(
    r"(?:"
    r"[\s。；;!！?？]"
    r"(?:\d{1,3}\s*_\s*)+"
    r"(?:_\s*)?"
    r"(?:\d{1,3}\s+)?"
    r"(?:案例集\s*)?"
    r"(?:[\u4e00-\u9fffA-Za-z0-9]{4,32}产业链\s*)?"
    r"|"
    r"[\s。；;!！?？][\u4e00-\u9fffA-Za-z0-9]{4,32}产业链\s*"
    r"|"
    r"[\s。；;!！?？]第\d{1,3}页"
    r"|"
    r"[\s。；;!！?？]\d{1,2}\s*$"
    r"|"
    r"案例集\s*"
    r")"
    r"#{0,6}\s*$"
)
_BROKEN_SIMULATION_WORD_RE = re.compile(r"模拟\s+实\s+(?=\d)")
_ORPHAN_TRAILING_HASH_RE = re.compile(r"(?<=[\u4e00-\u9fff。；;!！?？\d])\s+#{1,6}\s*$")
_TEXT_LAYOUT_ARTIFACT_CHECKS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("page_footer_pollution", _PPT_FOOTER_TAIL_RE),
    ("catalog_industry_chain_tail", re.compile(r"[\u4e00-\u9fffA-Za-z0-9]{4,28}产业链\s*(?:#{1,6}\s*)?$")),
    ("trailing_markdown_hashes", _ORPHAN_TRAILING_HASH_RE),
    ("orphan_page_number_end", re.compile(r"(?<=[\u4e00-\u9fff。；;!！?？])\s+\d{1,2}\s*$")),
    ("case_set_catalog_tail", re.compile(r"案例集\s*#{0,6}\s*$")),
    ("broken_truncated_word", _BROKEN_SIMULATION_WORD_RE),
    ("html_u_underscore", _PPT_HTML_UNDERLINE_RE),
    ("mineru_source_page_pollution", MINERU_SOURCE_PAGE_POLLUTION_RE),
    ("ppt_bold_page_marker", re.compile(r"\*\*0?\d{1,2}\*\*(?:\s*\*\*[^*]{2,32}\*\*)?")),
    ("orphan_trailing_star", _ORPHAN_TRAILING_STAR_RE),
    ("punctuation_redundancy", re.compile(r"、{2,}|，{2,}|、\s*、|、\s*\+")),
)
_IMG_PATH_GUARD_RE = re.compile(r"segments/|images/|!\[|\.jpg|\.png", re.I)
_INCOMPLETE_PHRASE_TAIL_RE = re.compile(
    r"(?:在运维方式上,需要|需要采用|需要实现|需要确保|需要可以|需要能够|需要进行|"
    r"在运维|在部署|在建设|在覆盖|在管理|在认证|在接入)$"
)
_TRUNCATION_COMMA_TAIL_RE = re.compile(r"[,，;；]\s*$")
_UNCLOSED_BOLD_TAIL_RE = re.compile(r"\*\*[^*\n]{2,32}$")
_SENTENCE_END_RE = re.compile(r"[\u3002\uff01\uff1f\uff1b!?]$")


def detect_text_truncation(text: str | None) -> list[dict[str, str]]:
    """检测正文异常截断（句末无闭合并以需要/进行等悬尾）。"""
    body = (text or "").strip()
    if len(body) < 20 or _SENTENCE_END_RE.search(body):
        return []
    hits: list[dict[str, str]] = []
    if _INCOMPLETE_PHRASE_TAIL_RE.search(body):
        hits.append({"pattern": "incomplete_phrase_tail", "match": body[-28:]})
    elif _TRUNCATION_COMMA_TAIL_RE.search(body) and len(body) > 40:
        hits.append({"pattern": "trailing_comma", "match": body[-16:]})
    elif _UNCLOSED_BOLD_TAIL_RE.search(body):
        hits.append({"pattern": "unclosed_bold_tail", "match": body[-24:]})
    return hits


def text_ends_with_sentence(text: str | None) -> bool:
    return bool(_SENTENCE_END_RE.search((text or "").strip()))


def strip_ppt_layout_artifacts(text: str | None) -> str:
    """去掉 PPT 页脚页码、<u>_</u> 下划线、目录产业链标题等 MinerU 版式残留。"""
    body = (text or "").strip()
    if not body:
        return ""
    body = _PPT_HTML_UNDERLINE_RE.sub("", body)
    body = _BROKEN_SIMULATION_WORD_RE.sub("模拟。", body)

    def _footer_repl(match: re.Match[str]) -> str:
        frag = match.group(0)
        return frag[0] if frag and frag[0] in "。；;!！?？" else ""

    body = _PPT_FOOTER_TAIL_RE.sub(_footer_repl, body)
    body = _ORPHAN_TRAILING_HASH_RE.sub("", body)
    body = re.sub(r"第\d{1,3}页\s*#{0,6}\s*$", "", body)
    body = re.sub(r"案例集\s*#{0,6}\s*$", "", body)
    return body.strip()


def detect_text_layout_artifacts(text: str | None) -> list[dict[str, str]]:
    """扫描正文字段中的 PPT/MinerU 版式残留，供全库审计脚本复用。"""
    body = text or ""
    if not body:
        return []
    hits: list[dict[str, str]] = []
    for name, pattern in _TEXT_LAYOUT_ARTIFACT_CHECKS:
        match = pattern.search(body)
        if not match:
            continue
        frag = match.group(0)
        if _IMG_PATH_GUARD_RE.search(frag):
            continue
        hits.append({"pattern": name, "match": frag.strip()})
    return hits


def strip_mineru_markdown_artifacts(text: str | None) -> str:
    """去掉 MinerU/PPT 误导出的 **>**、孤立 > 及不成对 **。"""
    body = (text or "").strip()
    if not body:
        return ""
    body = MINERU_BOLD_QUOTE_RE.sub("\n\n", body)
    body = re.sub(r"(?m)^>\s*", "", body)
    body = re.sub(r"\s*>\s*(?=[\u4e00-\u9fff])", "\n\n", body)
    body = format_ppt_bold_tag_runs(body)
    body = fix_malformed_bold(body)
    body = re.sub(r"\*\*：([^*]+)\*\*", r"**\1**", body)
    body = re.sub(r"-\s*\*\*：", "- **", body)
    open_count = body.count("**")
    if open_count % 2 == 1:
        body = re.sub(r"\*\*([^*]{2,32})$", r"\1", body.strip())
        if body.count("**") % 2 == 1:
            body = body.replace("**", "")
    body = strip_ppt_layout_artifacts(body)
    body = re.sub(r"\s*#{1,6}\s*$", "", body).strip()
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def format_ppt_bold_tag_runs(text: str) -> str:
    """PPT 图标标签串 **定位攻击源账号** **阻断威胁** → 分行列表。"""
    body = text or ""

    def _repl(match: re.Match[str]) -> str:
        tags = re.findall(r"\*\*([^*]+)\*\*", match.group(0))
        if len(tags) < 2:
            return match.group(0)
        if any("：" in t or ":" in t for t in tags):
            return match.group(0)
        if any(len(t) > 28 for t in tags):
            return match.group(0)
        return "\n\n".join(f"- **{t.strip()}**" for t in tags)

    return PPT_BOLD_TAG_RUN_RE.sub(_repl, body)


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
    body = strip_leading_punctuation_artifacts(strip_see_original_references(text))
    body = strip_mineru_image_pollution(body)
    body = strip_mineru_markdown_artifacts(body)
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
    body = strip_trailing_symbol_artifacts(body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def strip_markdown_for_plain_text(text: str) -> str:
    """列表/卡片纯文本：去掉 ** 等 Markdown 符号。"""
    body = re.sub(r"\*\*([^*]+)\*\*", r"\1", text or "")
    body = body.replace("**", "")
    body = re.sub(r"^#{1,6}\s+", "", body, flags=re.M)
    return body.strip()


def strip_mineru_source_page_pollution(
    text: str | None,
    *,
    truncate_misplaced_sections: bool = False,
    truncate_solution_leak: bool = False,
) -> str:
    """去掉 MinerU 页码/原文页眉污染，并可截断误混入的背景、需求或方案段。"""
    body = (text or "").strip()
    if not body:
        return ""
    match = _MINERU_SOURCE_TRUNCATE_RE.search(body)
    if match and match.start() > 24:
        body = body[: match.start()].strip()
    tail = _MINERU_PAGE_INLINE_TAIL_RE.search(body)
    if tail and tail.start() > 40:
        body = body[: tail.start()].strip()
    body = _INLINE_MINERU_PAGE_RE.sub("", body)
    body = re.sub(r"##\s*#*\s*原文\s*[（(]?\s*MinerU[^\n]*", "", body, flags=re.I)
    if truncate_misplaced_sections:
        misplaced = _MISPLACED_BG_OR_NEEDS_IN_SOLUTION_RE.search(body)
        if misplaced and misplaced.start() > 60:
            body = body[: misplaced.start()].strip()
    if truncate_solution_leak:
        leak = _SOLUTION_LEAK_IN_REQUIREMENTS_RE.search(body)
        if leak and leak.start() > 40:
            body = body[: leak.start()].strip()
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def has_mineru_source_page_pollution(text: str | None) -> bool:
    return bool(MINERU_SOURCE_PAGE_POLLUTION_RE.search(text or ""))


def clean_requirements_mineru_pollution(
    text: str | None,
    company_name: str | None = None,
    solution: str | None = None,
) -> str:
    """清洗需求字段中的 MinerU 页眉、图片占位与误混入的方案段。"""
    body = strip_mineru_source_page_pollution(text, truncate_solution_leak=True)
    body = strip_mineru_image_pollution(body)
    body = clean_requirements_storage_text(body, company_name)
    if solution:
        body = trim_requirements_solution_tail(body, solution)
    return body.strip()


def strip_mineru_segment_header(text: str | None) -> str:
    """去掉 segment/source.md 页眉「## 原文（MinerU 第 N 页）」污染。"""
    body = strip_mineru_source_page_pollution(text)
    body = re.sub(r"^##\s*原文[^\n]*\s*", "", body)
    body = re.sub(r"^(?:原文[（(]MinerU[^\n]*|MinerU\s*第\s*\d+\s*页)", "", body).strip()
    return body


def sanitize_list_summary(text: str | None, company_name: str | None = None) -> str:
    cleaned = strip_archival_metadata_blob(
        sanitize_display_text(strip_mineru_segment_header(text), company_name)
    )
    return strip_markdown_for_plain_text(cleaned)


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
    return strip_archival_metadata_blob(body)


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
            city = re.match(r"^([\u4e00-\u9fff]{2,8}(?:市|县|区|州))", name)
            if city and city.group(1) in other and (
                ("健康" in name and "医院" in other)
                or ("医院" in name and "医院" in other)
            ):
                return False
            abbr = re.search(
                r"为([\u4e00-\u9fff]{2,16}(?:学院|大学|学校|中学|职业技术学院|职业学院))",
                head,
            )
            if abbr and abbr.group(1) in name:
                return False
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


def normalize_punctuation_redundancy(text: str | None) -> str:
    """去除连续顿号/逗号、冒号后空枚举、脱敏残留「、+」等符号冗余。"""
    body = (text or "").strip()
    if not body:
        return ""
    t = body
    # 脱敏后常见残留：、+、 / 、/
    t = re.sub(r"、\s*\+\s*、", "、", t)
    t = re.sub(r"、\s*\+", "", t)
    t = re.sub(r"、\s*/\s*(?=[\u4e00-\u9fffA-Za-z0-9])", "、", t)
    # 冒号后空枚举项：信锐设备:、、无线 -> 信锐设备：无线
    t = re.sub(r"([：:])、+", r"\1", t)
    # 连续同类标点
    t = re.sub(r"(?:\s*、\s*){2,}", "、", t)
    t = re.sub(r"、{2,}", "、", t)
    t = re.sub(r"，{2,}", "，", t)
    t = re.sub(r"。{2,}", "。", t)
    # 顿号紧邻逗号
    t = re.sub(r"、+，", "，", t)
    t = re.sub(r"，+、", "，", t)
    # 句读符前的空枚举尾项
    t = re.sub(r"、+(?=[，,；;。！？!?])", "", t)
    t = re.sub(r"、+(?=[)）])", "", t)
    return t.strip()


def strip_trailing_symbol_artifacts(text: str | None) -> str:
    """句末/段末 PPT 页码、孤立 *、不成对 **、### 等符号冗余。"""
    body = (text or "").strip()
    if not body:
        return ""
    for _ in range(4):
        prev = body
        body = _PPT_PAGE_MARKER_INLINE_RE.sub("", body).strip()
        body = TRAILING_PAGE_NUMBER.sub("", body).strip()
        body = _ORPHAN_TRAILING_HASH_RE.sub("", body).strip()
        body = _ORPHAN_TRAILING_STAR_RE.sub("", body).strip()
        body = re.sub(r"\s*\*\d{1,2}\*\*\s*$", "", body).strip()
        if body.count("**") % 2 == 1:
            body = re.sub(r"\*\*([^*\n]{1,32})$", r"\1", body).strip()
            if body.count("**") % 2 == 1:
                body = body.rstrip("*").strip()
        if body == prev:
            break
    return normalize_punctuation_redundancy(body)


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
    body = re.sub(r"([；;])\s*(\*\*\s*[（(])", r"\1\n\n\2", body)
    body = re.sub(r"(\*\*[^*]+?\*\*)\s*(\*\*\s*[（(])", r"\1\n\n\2", body)
    body = re.sub(r"([；;。！？!?]|^)\s*(\*\*\s*[（(])", r"\1\n\n\2", body, flags=re.M)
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


def _cut_solution_pollution_tail(body: str) -> str:
    """截掉方案正文尾部误混入的拓扑图标签、价值收益段与清洗说明。"""
    if not body:
        return ""
    for marker in (
        CLEANING_NOTE_PATTERN,
        SOLUTION_TOPOLOGY_SECTION,
        SOLUTION_DIAGRAM_MARKER,
        TOPOLOGY_TOKEN_RUN,
    ):
        match = marker.search(body)
        if match and match.start() > 60:
            body = body[: match.start()].strip()
            break
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    body = re.sub(r"\s+\d{1,2}\s*$", "", body).strip()
    body = re.sub(
        r"(?:集成电路芯片|杭州士兰|士兰集成电路).*$",
        "",
        body,
        flags=re.S,
    ).strip()
    body = strip_cross_case_solution_tail(body)
    return body


def strip_topology_diagram_text(text: str) -> str:
    """拓扑图设备标签串误入正文：剔除或仅保留其后方案叙述。"""
    body = _strip_html_topology_placeholders(_normalize_text(text or "").strip())
    if not body:
        return ""
    body = _cut_solution_pollution_tail(body)
    hits = _topology_label_hits(body[:220])
    bold = re.search(r"\*\*[^*]{2,24}\*\*\s*[\u4e00-\u9fff]", body)
    if bold and bold.start() > 0:
        bold_text = bold.group()
        if CLEANING_NOTE_PATTERN.search(bold_text) or re.match(r"\*\*\s*\d", bold_text):
            bold = None
    if bold and bold.start() > 0:
        prefix = body[: bold.start()]
        if _topology_label_hits(prefix) >= 2 or (
            hits >= 3 and not re.search(r"[。；;!?！？]", prefix[:120])
        ):
            if re.match(r"\*\*\d+[、.．]", bold.group()):
                body = body[bold.start() :].strip()
            else:
                topo = re.search(
                    r"(?:网络控制器|防火墙|上网行为管理|控制器管理隧道|审计数据中心|IPSec\s+VPN)",
                    prefix,
                )
                if topo and topo.start() > 80:
                    body = prefix[: topo.start()].strip()
                elif len(prefix) > 80:
                    body = prefix.strip()
    elif hits >= 4 and not re.search(r"[。；;!?！？]", body[:160]):
        return ""
    return body


def is_invalid_solution(text: str) -> bool:
    body = strip_topology_diagram_text(_normalize_text(text).strip())
    if not body or len(body) < 20:
        return True
    if CLEANING_NOTE_PATTERN.search(body):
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
            if m.start() > 24:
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
    if _EQUIPMENT_LIST_SOLUTION_RE.search(body) and len(body) <= 480:
        return re.sub(r"(?:[，,；;]\s*){2,}", "，", body).strip()
    body = PRODUCT_SECTION_HEADER_RE.sub("", body).strip()
    body = re.sub(r"<table>[\s\S]*?</table>", "", body, flags=re.IGNORECASE).strip()
    body = PRODUCT_LIST_SECRET_RE.sub("", body).strip()
    structured_effect = "**方案亮点**" in body and "**方案价值**" in body
    if not structured_effect and "**产品清单**" in body:
        body = re.sub(
            r"\*\*方案价值\*\*[\s\S]*?(?=\*\*产品清单\*\*)",
            "",
            body,
        ).strip()
    body = re.sub(r"\*\*产品清单\*\*[\s\S]*$", "", body).strip()
    body = PRODUCT_MODEL_TOKEN_RE.sub("", body)
    body = re.sub(r"(?:[，,；;]\s*){2,}", "，", body)
    if structured_effect:
        lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in body.splitlines()]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if _MARKDOWN_EFFECT_BULLETS_RE.search(body):
        lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in body.splitlines()]
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
        return body
    body = re.sub(r"\s{2,}", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def looks_like_fabricated_solution(
    text: str | None,
    *,
    products: dict | None = None,
) -> bool:
    """智联星/零漫游等表述出现在非智联星产品案例 → 视为邻栏串案或 AI 捏造，绝对禁止展示。"""
    body = (text or "").strip()
    if not body or not FABRICATION_ZHILIANXING_RE.search(body):
        return False
    if not products:
        return True
    lines = products.get("product_lines") or []
    names = "".join(str(x.get("product_line", "")) for x in lines if isinstance(x, dict))
    models = "".join(str(x.get("model", "")) for x in (products.get("product_models") or []) if isinstance(x, dict))
    catalog = names + models
    has_zhilianxing = any(
        token in catalog for token in ("CAP", "RRU", "EAP", "智联星", "功分", "中心基站")
    )
    return not has_zhilianxing


def clean_solution_text(text: str, company_name: str | None = None) -> str:
    """去掉方案介绍中的页码、拓扑图碎片、内嵌需求段与案例集页脚。"""
    body = apply_common_ocr_typos(strip_case_index_html_pollution(text))
    body = strip_foreign_org_lead_pollution(body, company_name)
    body = strip_mineru_markdown_artifacts(body)
    body = strip_mineru_source_page_pollution(body, truncate_misplaced_sections=True)
    body = normalize_star_numbered_markers(strip_topology_diagram_text(_normalize_text(body).strip()))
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
    body = _cut_solution_pollution_tail(body)
    body = strip_cross_case_solution_tail(body)
    body = strip_solution_customer_intro_tail(body, company_name)
    body = CLEANING_NOTE_PATTERN.sub("", body).strip()
    body = _strip_footer(body)
    formatted = format_ppt_plain_title_sections(body)
    if formatted != body:
        body = formatted
    body = re.sub(r"\s+-\s*$", "", body).strip()
    body = strip_trailing_symbol_artifacts(body)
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
    if looks_like_numbered_solution_value(secondary):
        return primary.strip()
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
    if req_bg and is_archival_metadata_blob(req_bg):
        req_bg = ""
    if req_bg and len(req_bg) >= 40:
        return sanitize_display_text(_strip_footer(req_bg), company_name)
    _, req_tail = split_requirements_background(req_text)
    if req_tail and looks_like_org_intro_not_needs(req_tail) and len(req_tail) >= 40:
        return sanitize_display_text(_strip_footer(req_tail), company_name)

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


def _has_valid_numbered_requirements(text: str | None) -> bool:
    """DB 已落库的编号客户需求（含满足/要求/接入等），勿被 pain_points 方案段覆盖。"""
    body = (text or "").strip()
    if len(re.findall(r"^\d+[.．、]\s*", body, re.M)) < 2:
        return False
    return bool(re.search(r"满足|要求|需要|保障|接入|承载|管控", body))


def is_locked_requirements_field(field_provenance: dict[str, Any] | None) -> bool:
    prov = field_provenance or {}
    source = str(prov.get("source") or "")
    via = str(prov.get("via") or "")
    return (
        source.startswith("fix:")
        or via
        in (
            "requirements",
            "manual_requirements",
            "section:用户需求",
            "section:客户需求",
        )
    )


def restore_locked_requirements(
    raw_requirements: str | None,
    company_name: str | None = None,
    project_scene: str | None = None,
) -> str | None:
    """人工修复/锁定的 requirements 字段，绕过 resolve 误清空。"""
    body = strip_see_original_references(strip_case_intro_pollution(raw_requirements)).strip()
    if not body or is_placeholder_field(body):
        return None
    body = extract_project_requirements(body, company_name) or body
    _, req_only = split_requirements_background(body)
    body = (req_only or body).strip()
    body = strip_requirements_intro_pollution(body, project_scene, company_name)
    body = strip_other_org_pollution(body, company_name)
    body = strip_secret_product_content(body)
    body = dedupe_repeated_block(body)
    return normalize_display_markdown(body, company_name) or None


def resolve_case_content(
    requirements_raw: str | None,
    solution_raw: str | None,
    pain_points_raw: str | None = None,
    customer_name: str | None = None,
) -> tuple[str | None, str | None, str]:
    """合并 requirements / solution 字段，产出独立的客户需求、方案介绍、方案效果。"""
    req_text = strip_contents_catalog_pollution(
        strip_see_original_references(strip_case_intro_pollution(requirements_raw))
    )
    if is_placeholder_field(req_text):
        req_text = ""
    if _is_ipsip_shell_requirements(req_text):
        req_text = ""
    if is_foreign_customer_content(req_text, customer_name):
        req_text = ""
    req_text = extract_project_requirements(req_text, customer_name) or req_text
    sol_text = repair_mineru_ocr_garbage(strip_see_original_references((solution_raw or "").strip()))
    mixed_blob = "\n\n".join(
        x.strip() for x in (requirements_raw, pain_points_raw, solution_raw) if (x or "").strip()
    )
    ppt_req, ppt_sol = extract_ppt_req_sol_sections(mixed_blob)
    if ppt_req and (not req_text or PPT_SOL_SECTION_RE.search(req_text or "")):
        req_text = clean_ppt_section_bullets(ppt_req)
    if ppt_sol and (not sol_text or len(sol_text) < len(ppt_sol) - 20):
        sol_text = ppt_sol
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
    if req_bg and req_needs_only and _is_duplicate(req_needs_only, req_bg):
        req_needs_only = ""
    elif not req_bg and req_needs_only and looks_like_org_intro_not_needs(req_needs_only):
        req_needs_only = ""
    elif req_needs_only:
        req_needs_only = strip_doubled_company_name_prefix(req_needs_only, customer_name)
        if req_bg and _is_duplicate(req_needs_only, req_bg):
            req_needs_only = ""
        elif looks_like_org_intro_not_needs(req_needs_only):
            req_needs_only = ""
    req_needs_only, construction_sol = strip_construction_from_requirements(req_needs_only or req_needs, req_solution)
    if construction_sol and not req_solution:
        req_solution = construction_sol

    sol_head, sol_embedded_needs = split_solution_customer_needs(sol_text)
    sol_body_raw, sol_value = split_solution_value(sol_head)
    if not sol_value:
        sol_value = extract_value_benefits_from_html(sol_text)
    sol_body = clean_solution_text(sol_body_raw if sol_value else sol_head)

    embedded_needs = parse_embedded_customer_needs(sol_embedded_needs)
    requirements = pick_richer_requirements(req_needs_only or req_needs, embedded_needs)
    if pain_points_raw and not looks_like_numbered_solution_value(pain_points_raw):
        if not _has_valid_numbered_requirements(requirements or req_needs_only or req_needs):
            pain_needs = extract_embedded_user_needs(pain_points_raw) or extract_numbered_needs_block(
                pain_points_raw
            )
            if pain_needs and looks_like_numbered_solution_value(pain_needs):
                pain_needs = ""
            requirements = pick_richer_requirements(requirements or "", pain_needs)
    requirements = trim_requirements_effect_tail(requirements) if requirements else None
    if requirements:
        requirements = strip_requirements_intro_pollution(requirements, req_bg, customer_name)
        requirements = strip_other_org_pollution(requirements, customer_name)
        requirements = strip_secret_product_content(requirements)
        requirements = dedupe_repeated_block(requirements)
        requirements = normalize_display_markdown(requirements)
    requirements = _strip_footer(requirements) if requirements else None

    value = normalize_display_markdown(_strip_footer(sol_value or req_value))
    value = clean_effect_text(value, customer_name)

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
    if requirements and requirements_subsumed_by_background(
        requirements, req_bg, None, customer_name
    ):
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


def needs_lack_description_bodies(requirements: str | None) -> bool:
    """编号需求仅有短标题、无正文说明（需从 MinerU 补全）。"""
    body = (requirements or "").strip()
    if not body:
        return True
    parts = re.split(r"\d+[、.．]\s*", body)
    segments = [p.strip().rstrip(";；。") for p in parts if p.strip()]
    if len(segments) < 2:
        return False
    if any(
        len(seg) >= 50
        or re.search(r"(?:需要|通过|以便|能够|采用|实现|要求|确保|在使用)", seg)
        for seg in segments
    ):
        return False
    return all(len(seg) < 40 for seg in segments)


def resolve_effect_value(
    value: str,
    pain_points: str | None,
    customer_name: str,
    requirements: str | None,
    solution: str | None,
    project_background: str | None = None,
) -> str:
    """方案效果：优先 value 段（价值收益/方案价值），其次 pain_points（SOP 落库字段）。"""
    cleaned = clean_effect_text(value, customer_name)
    if cleaned and not _is_ipsip_footer_effect(cleaned):
        cleaned = strip_ppt_effect_slogans(strip_orphan_number_bold(cleaned))
        if cleaned and _GENERIC_EFFECT_RE.search(cleaned):
            cleaned = ""
        if cleaned and re.search(r"(?:安视交换机|多业务安全网关|网络控制器){2,}", cleaned):
            cleaned = ""
        if cleaned:
            return cleaned

    embedded = extract_embedded_effect_block(pain_points or "")
    if embedded:
        embedded = clean_effect_text(embedded, customer_name)
        if embedded and not looks_like_requirements_not_effect(embedded):
            embedded = strip_ppt_effect_slogans(strip_orphan_number_bold(_strip_footer(embedded)))
            if embedded and not _is_duplicate(embedded, requirements or ""):
                if not _is_duplicate(embedded, solution or ""):
                    return embedded

    pain = clean_effect_text(pain_points or "", customer_name)
    if not pain or is_placeholder_field(pain):
        return ""
    if looks_like_requirements_not_effect(pain):
        return ""
    if _is_duplicate(pain, requirements or ""):
        return ""
    if _MARKETING_SEMICOLON_BULLETS_RE.match(re.sub(r"\s+", "", pain)):
        return ""
    if _GENERIC_EFFECT_RE.search(pain):
        return ""
    if customer_name and "京东方" in customer_name and "南孚" in pain:
        return ""
    if customer_name and "南孚" in customer_name and "京东方" in pain:
        return ""
    if _is_duplicate(pain, solution or ""):
        return ""
    if _effect_subsumed_by_solution(pain, solution or ""):
        return ""
    if project_background and _is_duplicate(pain, project_background):
        return ""

    return strip_ppt_effect_slogans(strip_orphan_number_bold(_strip_footer(pain)))
