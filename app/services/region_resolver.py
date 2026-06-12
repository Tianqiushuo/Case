"""案例展示地区：省/市成对匹配，禁止用工商注册 district 覆盖案例所在地。"""
from __future__ import annotations

import re
from typing import Any

from app.services.prefecture_cities import admin_city_prefix, build_city_province_key, canonical_city_display

MUNICIPALITIES = frozenset({"北京市", "上海市", "天津市", "重庆市"})

PROVINCE_CAPITALS: dict[str, str] = {
    "北京市": "北京市",
    "上海市": "上海市",
    "天津市": "天津市",
    "重庆市": "重庆市",
    "吉林省": "长春市",
    "辽宁省": "沈阳市",
    "黑龙江省": "哈尔滨市",
    "河北省": "石家庄市",
    "山西省": "太原市",
    "陕西省": "西安市",
    "甘肃省": "兰州市",
    "青海省": "西宁市",
    "山东省": "济南市",
    "河南省": "郑州市",
    "江苏省": "南京市",
    "浙江省": "杭州市",
    "安徽省": "合肥市",
    "福建省": "福州市",
    "江西省": "南昌市",
    "湖南省": "长沙市",
    "湖北省": "武汉市",
    "广东省": "广州市",
    "广西壮族自治区": "南宁市",
    "海南省": "海口市",
    "四川省": "成都市",
    "贵州省": "贵阳市",
    "云南省": "昆明市",
    "新疆维吾尔自治区": "乌鲁木齐市",
    "内蒙古自治区": "呼和浩特市",
    "宁夏回族自治区": "银川市",
    "西藏自治区": "拉萨市",
}

_CITY_PROVINCE_KEY: dict[str, str] = {
    "深圳": "广东",
    "广州": "广东",
    "长春": "吉林",
    "沈阳": "辽宁",
    "哈尔滨": "黑龙江",
    "武汉": "湖北",
    "长沙": "湖南",
    "西安": "陕西",
    "成都": "四川",
    "昆明": "云南",
    "南宁": "广西",
    "合肥": "安徽",
    "南京": "江苏",
    "杭州": "浙江",
    "福州": "福建",
    "南昌": "江西",
    "贵阳": "贵州",
    "太原": "山西",
    "石家庄": "河北",
    "郑州": "河南",
    "济南": "山东",
    "兰州": "甘肃",
    "呼和浩特": "内蒙古",
    "乌鲁木齐": "新疆",
    "银川": "宁夏",
    "拉萨": "西藏",
    "海口": "海南",
}
_CITY_PROVINCE_KEY.update(build_city_province_key())

_CUSTOMER_PREFIX_CITY = re.compile(r"^([\u4e00-\u9fff]{2,8}市)")

_COLLECTION_PROVINCE_HINTS: tuple[tuple[str, str], ...] = (
    ("黑龙江", "黑龙江省"),
    ("吉林", "吉林省"),
    ("辽宁", "辽宁省"),
    ("广西", "广西壮族自治区"),
    ("广东", "广东省"),
    ("云南", "云南省"),
    ("四川", "四川省"),
    ("重庆", "重庆市"),
    ("陕西", "陕西省"),
    ("湖南", "湖南省"),
    ("湖北", "湖北省"),
)

ADMIN_SUFFIXES = ("特别行政区", "维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "省", "市")

_REGION_ZONE_RE = re.compile(r"^(?:华北|东北|西北|华南|华东|西南|总部)区$")
_INDUSTRY_AS_CITY = frozenset({"能源", "医疗", "金融", "商企", "政府", "其他", "制造", "教育"})
_UNIVERSITY_CITY_RE = re.compile(r"^([\u4e00-\u9fff]{2,8})大学")

_POLLUTION_MARKERS = (
    "银行",
    "烟草",
    "公司",
    "集团",
    "有限",
    "股份",
    "企业",
    "农商",
    "农信",
    "现为",
    "始建于",
    "卷烟厂",
    "前身",
)

_COUNTY_TO_LOCATION: dict[str, tuple[str, str]] = {
    "泾源": ("宁夏回族自治区", "固原市"),
}

_KNOWN_INSTITUTION_LOCATIONS: dict[str, tuple[str, str]] = {
    "中国科学院西北高原生物研究所": ("青海省", "西宁市"),
    "中国人民解放军第九四一医院": ("甘肃省", "兰州市"),
    "中国人民解放军第九四零医院": ("甘肃省", "庆阳市"),
}


def strip_admin_suffix(name: str | None) -> str:
    if not name:
        return ""
    value = name.strip()
    for suffix in ADMIN_SUFFIXES:
        if value.endswith(suffix):
            return value[: -len(suffix)]
    return value


def _build_short_to_full_province() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for full in PROVINCE_CAPITALS:
        short = strip_admin_suffix(full)
        mapping[short] = full
        mapping[full] = full
    for muni in MUNICIPALITIES:
        short = strip_admin_suffix(muni)
        mapping[short] = muni
        mapping[muni] = muni
    return mapping


_SHORT_TO_FULL_PROVINCE = _build_short_to_full_province()


def _contains_pollution(text: str) -> bool:
    return any(marker in text for marker in _POLLUTION_MARKERS)


def _is_known_province(name: str) -> bool:
    if not name:
        return False
    if name in MUNICIPALITIES or name in PROVINCE_CAPITALS:
        return True
    return strip_admin_suffix(name) in _SHORT_TO_FULL_PROVINCE


def _province_from_city_prefix(text: str) -> str | None:
    for city_prefix, prov_key in _CITY_PROVINCE_KEY.items():
        if city_prefix not in text:
            continue
        for full, short in ((full, strip_admin_suffix(full)) for full in PROVINCE_CAPITALS):
            if prov_key in full or short == prov_key or prov_key in short:
                return full
    return None


def _extract_province_from_text(text: str) -> str | None:
    if not text:
        return None
    value = text.strip()
    for short in sorted(_SHORT_TO_FULL_PROVINCE, key=len, reverse=True):
        if len(short) >= 2 and short in value:
            return _SHORT_TO_FULL_PROVINCE[short]
    return _province_from_city_prefix(value)


def _extract_city_from_text(text: str, province_full: str | None = None) -> str | None:
    if not text:
        return None
    value = text.strip()
    if province_full in MUNICIPALITIES:
        return province_full
    for city_prefix, _ in sorted(_CITY_PROVINCE_KEY.items(), key=lambda item: len(item[0]), reverse=True):
        if city_prefix in value:
            candidate = f"{city_prefix}市"
            if province_full is None or city_matches_province(candidate, province_full):
                return candidate
    match = re.search(r"([\u4e00-\u9fa5]{2,8}市)$", value)
    if match:
        candidate = match.group(1)
        if province_full is None or city_matches_province(candidate, province_full):
            return candidate
    return None


def _sanitize_polluted_location(province: str | None, city: str | None) -> tuple[str | None, str | None]:
    province_text = (province or "").strip()
    city_text = (city or "").strip()
    polluted = _contains_pollution(province_text) or _contains_pollution(city_text)
    if not polluted and province_text and _is_known_province(province_text):
        return province_text or None, city_text or None
    if not polluted and not province_text:
        return None, city_text or None

    province_full = _extract_province_from_text(province_text) or _extract_province_from_text(city_text)
    city_value = None
    if city_text and not _contains_pollution(city_text):
        city_value = city_text if province_full is None or city_matches_province(city_text, province_full) else None
    if not city_value:
        city_value = _extract_city_from_text(city_text, province_full) or _extract_city_from_text(province_text, province_full)
    if province_full and not city_value:
        city_value = PROVINCE_CAPITALS.get(province_full, "")
    return province_full, city_value or None


def _is_region_zone(name: str | None) -> bool:
    return bool(name and _REGION_ZONE_RE.match(name.strip()))


def _location_from_embedded_city(customer: str) -> tuple[str | None, str | None]:
    text = (customer or "").strip()
    if not text:
        return None, None
    best: tuple[str | None, str | None] = (None, None)
    best_len = 0
    for city_key in sorted(_CITY_PROVINCE_KEY, key=len, reverse=True):
        if city_key not in text:
            continue
        prov_short = _CITY_PROVINCE_KEY[city_key]
        for full_prov in PROVINCE_CAPITALS:
            if _province_key(full_prov) != prov_short:
                continue
            city_disp = city_key if city_key.endswith("市") else f"{city_key}市"
            if len(city_key) >= best_len and city_matches_province(
                city_disp, full_prov, customer=customer
            ):
                best = (full_prov, city_disp)
                best_len = len(city_key)
            break
    return best


def _location_from_embedded_province(customer: str) -> tuple[str | None, str | None]:
    text = (customer or "").strip()
    if not text:
        return None, None
    for full_prov in sorted(
        PROVINCE_CAPITALS, key=lambda p: len(strip_admin_suffix(p)), reverse=True
    ):
        short = strip_admin_suffix(full_prov)
        if len(short) < 2 or short not in text:
            continue
        cap = PROVINCE_CAPITALS.get(full_prov)
        if cap:
            return full_prov, cap
    return None, None


def _location_from_county_or_institution(customer: str) -> tuple[str | None, str | None]:
    text = (customer or "").strip()
    if not text:
        return None, None
    for name, loc in _KNOWN_INSTITUTION_LOCATIONS.items():
        if name in text:
            return loc
    for county_key, loc in _COUNTY_TO_LOCATION.items():
        if county_key in text:
            return loc
    return None, None


def _infer_location_from_customer(customer: str) -> tuple[str | None, str | None]:
    if not customer:
        return None, None
    m = re.search(r"([\u4e00-\u9fff]{2,6})(?:分行|支行|分部)", customer)
    if m:
        token = m.group(1)
        if not any(x in token for x in ("股份", "有限", "公司", "集团", "全国", "银行")):
            city = token if token.endswith(("市", "州", "盟")) else f"{token}市"
            prov = _extract_province_from_text(city) or infer_province_from_city_api(city)
            if prov and city_matches_province(city, prov, customer=customer):
                return prov, city
    um = _UNIVERSITY_CITY_RE.match(customer.strip())
    if um:
        token = um.group(1)
        city = f"{token}市"
        prov = infer_province_from_city_api(city)
        if prov and city_matches_province(city, prov, customer=customer):
            return prov, city
    embedded = _location_from_embedded_city(customer)
    if embedded[0] and embedded[1]:
        return embedded
    inst = _location_from_county_or_institution(customer)
    if inst[0] and inst[1]:
        return inst
    prov_embedded = _location_from_embedded_province(customer)
    if prov_embedded[0] and prov_embedded[1]:
        return prov_embedded
    return None, None


def infer_province_from_city_api(city: str | None) -> str | None:
    if not city:
        return None
    c = city.strip()
    if c in MUNICIPALITIES:
        return c
    prefix = admin_city_prefix(c)
    for city_prefix, prov_key in sorted(_CITY_PROVINCE_KEY.items(), key=lambda x: -len(x[0])):
        if prefix.startswith(city_prefix) or city_prefix.startswith(prefix[:2]):
            for full in PROVINCE_CAPITALS:
                if prov_key in full or strip_admin_suffix(full) == prov_key:
                    return full
    return None


def _normalize_province_name(province: str | None) -> str | None:
    if not province:
        return None
    p = province.strip()
    if _is_region_zone(p) or p in _INDUSTRY_AS_CITY:
        return None
    if p in MUNICIPALITIES or p in PROVINCE_CAPITALS:
        return p
    short_map = {
        "北京": "北京市",
        "上海": "上海市",
        "天津": "天津市",
        "重庆": "重庆市",
        "内蒙古": "内蒙古自治区",
        "广西": "广西壮族自治区",
        "宁夏": "宁夏回族自治区",
        "新疆": "新疆维吾尔自治区",
        "西藏": "西藏自治区",
        "吉林": "吉林省",
        "黑龙江": "黑龙江省",
        "辽宁": "辽宁省",
    }
    if p in short_map:
        return short_map[p]
    if p.endswith(("省", "自治区")):
        return p
    return p


def _province_key(province: str) -> str:
    p = province.strip()
    for token in ("壮族自治区", "维吾尔自治区", "回族自治区", "自治区", "省", "市"):
        p = p.replace(token, "")
    return p


def city_matches_province(
    city: str | None, province: str | None, *, customer: str = ""
) -> bool:
    if not province:
        return True
    if not city or not str(city).strip():
        return False
    city_text = str(city).strip()
    if province in MUNICIPALITIES:
        return city_text == province
    prefix = admin_city_prefix(city_text)
    pk = _province_key(province)
    capital = PROVINCE_CAPITALS.get(province, "")
    if capital and (city_text == capital or prefix == admin_city_prefix(capital)):
        return True

    if customer:
        cust = customer.strip()
        ct = str(city).strip()
        c = admin_city_prefix(ct)
        if cust.startswith(ct) or cust.startswith(f"{c}市"):
            for city_prefix, prov_key in sorted(_CITY_PROVINCE_KEY.items(), key=lambda x: len(x[0]), reverse=True):
                if prefix.startswith(city_prefix) and prov_key in province:
                    return True
            return True

    for city_prefix, prov_key in sorted(_CITY_PROVINCE_KEY.items(), key=lambda x: len(x[0]), reverse=True):
        if prefix.startswith(city_prefix) and prov_key in province:
            return True
    if len(prefix) >= 2 and pk.startswith(prefix[:2]):
        return True
    if len(prefix) >= 2 and prefix.startswith(pk[:2]):
        return True
    return False


def _province_from_collection(source_collection: str | None) -> str | None:
    stem = source_collection or ""
    for key, prov in _COLLECTION_PROVINCE_HINTS:
        if key in stem:
            return prov
    return None


def _coerce_city(
    province: str, city: str | None, source_collection: str | None, *, customer: str = ""
) -> str:
    if city and city_matches_province(city, province, customer=customer):
        return city.strip()
    from_collection = _province_from_collection(source_collection)
    if from_collection == province:
        return PROVINCE_CAPITALS.get(province, city or "")
    return PROVINCE_CAPITALS.get(province, city or "")


def resolve_display_region(
    *,
    province: str | None,
    city: str | None,
    district: str | None = None,
    source_collection: str | None = None,
    raw: dict[str, Any] | None = None,
) -> tuple[str, str, str]:
    """
    返回 (province_display, city_display, region_display)。
    仅用案例所在地 province/city，district 不参与展示。
    """
    raw = raw or {}
    customer = (raw.get("customer_name") or "").strip()
    raw_province = (province or raw.get("province") or "").strip()
    raw_city = (city or raw.get("city") or "").strip()
    if _is_region_zone(raw_province) or raw_province in _INDUSTRY_AS_CITY:
        raw_province = ""
    if raw_city in _INDUSTRY_AS_CITY:
        raw_city = ""
    cleaned_province, cleaned_city = _sanitize_polluted_location(raw_province, raw_city)
    if not cleaned_province and not cleaned_city:
        inferred_p, inferred_c = _infer_location_from_customer(customer)
        if inferred_p:
            cleaned_province, cleaned_city = inferred_p, inferred_c
    reg_detail = raw.get("registered_company_detail") or {}
    if isinstance(reg_detail, dict) and not cleaned_province:
        reg_p = _normalize_province_name(str(reg_detail.get("province") or ""))
        reg_c = str(reg_detail.get("city") or "").strip()
        if reg_p and reg_c and city_matches_province(reg_c, reg_p, customer=customer):
            cleaned_province, cleaned_city = reg_p, reg_c
    province_full = _normalize_province_name(cleaned_province)
    if not province_full:
        province_full = _normalize_province_name(_province_from_collection(source_collection or raw.get("source_collection")))
    prefix_match = _CUSTOMER_PREFIX_CITY.match(customer)
    prefix_city = prefix_match.group(1) if prefix_match else None
    city_value = cleaned_city or raw_city
    if province_full:
        city_value = canonical_city_display(city_value, province_full) or city_value
    if province_full and prefix_city and city_matches_province(prefix_city, province_full, customer=customer):
        city_value = prefix_city
    elif province_full:
        city_value = _coerce_city(
            province_full,
            city_value,
            source_collection or raw.get("source_collection"),
            customer=customer,
        )
    province_display = strip_admin_suffix(province_full) or province_full or ""
    city_display = canonical_city_display(city_value, province_full) or city_value or ""
    region_display = f"{province_display} / {city_display}" if province_display and city_display else province_display or city_display
    return province_display, city_display, region_display
