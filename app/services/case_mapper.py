from __future__ import annotations

import json
import math
import re
from typing import Any

from app.config import settings
from app.services.case_content import (
    clean_effect_text,
    clean_solution_text,
    detect_collage_hospital_pollution,
    extract_intro_customer_name,
    is_archival_metadata_blob,
    is_scene_placeholder_customer_name,
    resolve_registered_company_name,
    extract_project_background,
    is_foreign_customer_content,
    is_locked_requirements_field,
    normalize_display_markdown,
    requirements_subsumed_by_background,
    resolve_case_content,
    resolve_effect_value,
    restore_locked_requirements,
    needs_lack_description_bodies,
    sanitize_customer_display_name,
    sanitize_list_summary,
    strip_case_intro_pollution,
    strip_collage_pollution_from_fields,
    strip_project_scene_to_background,
)
from app.services.mineru_value import (
    count_value_sections,
    extract_requirements_from_mineru,
    extract_value_from_mineru,
    extract_value_from_plan,
    looks_like_background_not_effect,
    load_plan_case,
    pick_best_effect_candidate,
)
from app.services.product_affiliation import parse_product_affiliation
from app.services.region_resolver import resolve_display_region
from app.db.models import NonStandardSalesCase, SalesCase
from app.schemas.case import CaseItem, CaseType

ADMIN_SUFFIXES = ("特别行政区", "维吾尔自治区", "壮族自治区", "回族自治区", "自治区", "省", "市")

PROVINCE_COORDS: dict[str, tuple[float, float]] = {
    "北京": (39.9042, 116.4074),
    "天津": (39.0842, 117.2009),
    "河北": (38.0428, 114.5149),
    "山西": (37.8706, 112.5489),
    "内蒙古": (40.8424, 111.7519),
    "辽宁": (41.8057, 123.4315),
    "吉林": (43.8868, 125.3245),
    "黑龙江": (45.8038, 126.535),
    "上海": (31.2304, 121.4737),
    "江苏": (32.0603, 118.7969),
    "浙江": (30.2741, 120.1551),
    "安徽": (31.8206, 117.2272),
    "福建": (26.0745, 119.2965),
    "江西": (28.682, 115.8579),
    "山东": (36.6512, 117.1201),
    "河南": (34.7466, 113.6254),
    "湖北": (30.5928, 114.3055),
    "湖南": (28.2282, 112.9388),
    "广东": (23.1291, 113.2644),
    "广西": (22.817, 108.3665),
    "海南": (20.044, 110.1999),
    "重庆": (29.563, 106.5516),
    "四川": (30.5728, 104.0668),
    "贵州": (26.647, 106.6302),
    "云南": (25.0406, 102.7123),
    "西藏": (29.652, 91.1721),
    "陕西": (34.3416, 108.9398),
    "甘肃": (36.0611, 103.8343),
    "青海": (36.6171, 101.7782),
    "宁夏": (38.4872, 106.2309),
    "新疆": (43.8256, 87.6168),
    "香港": (22.3193, 114.1694),
    "澳门": (22.1987, 113.5439),
    "台湾": (25.033, 121.5654),
}

CITY_COORDS: dict[str, tuple[float, float]] = {
    "北京市": (39.9042, 116.4074),
    "天津市": (39.0842, 117.2009),
    "上海市": (31.2304, 121.4737),
    "重庆市": (29.563, 106.5516),
    "广州市": (23.1291, 113.2644),
    "深圳市": (22.5431, 114.0579),
    "杭州市": (30.2741, 120.1551),
    "南京市": (32.0603, 118.7969),
    "武汉市": (30.5928, 114.3055),
    "成都市": (30.5728, 104.0668),
    "西安市": (34.3416, 108.9398),
    "郑州市": (34.7466, 113.6254),
    "青岛市": (36.0671, 120.3826),
    "厦门市": (24.4798, 118.0894),
    "福州市": (26.0745, 119.2965),
    "南宁市": (22.817, 108.3665),
    "昆明市": (25.0406, 102.7123),
    "贵阳市": (26.647, 106.6302),
    "海口市": (20.044, 110.1999),
    "乌鲁木齐市": (43.8256, 87.6168),
    "哈尔滨市": (45.8038, 126.535),
    "太原市": (37.8706, 112.5489),
    "合肥市": (31.8206, 117.2272),
    "长沙市": (28.2282, 112.9388),
    "大连市": (38.914, 121.6147),
    "长春市": (43.8171, 125.3235),
    "马鞍山市": (31.6707, 118.506),
    "芜湖市": (31.3529, 118.4329),
}

DEFAULT_REFERENCE = (22.5431, 114.0579)


def strip_admin_suffix(name: str | None) -> str:
    if not name:
        return ""
    value = name.strip()
    for suffix in ADMIN_SUFFIXES:
        if value.endswith(suffix):
            return value[: -len(suffix)]
    return value


def normalize_query(value: str) -> str:
    return (
        value.replace("？", "")
        .replace("?", "")
        .replace("公司", "")
        .replace("有哪些", "")
        .replace("有无", "")
        .replace("案例", "")
        .replace("以上", "")
        .strip()
    )


def approximate_scale(scale_number: int | None, fallback: str = "") -> str:
    if scale_number is None or not math.isfinite(scale_number):
        return fallback
    if scale_number < 100:
        return "100以下"
    return f"{int(scale_number // 100) * 100}+"


def _resolve_scale_fields(
    device_count: int | None,
    raw: dict[str, Any] | None = None,
) -> tuple[int, str, str]:
    """返回 scale_number, scale 文本, scale_display。"""
    raw_dc = (raw or {}).get("device_count") if isinstance(raw, dict) else None
    products = (raw or {}).get("products") if isinstance(raw, dict) else None
    product_dc = (
        products.get("device_count_total")
        if isinstance(products, dict)
        else None
    )
    val = device_count if device_count is not None else raw_dc
    if val is None and product_dc is not None:
        val = product_dc
    if val is None:
        return 0, "未标注", "未标注"
    try:
        n = int(val)
    except (TypeError, ValueError):
        return 0, "未标注", "未标注"
    if n <= 0:
        return 0, "未标注", "未标注"
    display = approximate_scale(n, str(n))
    return n, f"{n}台", display


def parse_raw_json(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


def format_industry(major: str | None, minor: str | None, detail: str | None = None) -> str:
    if detail and "\\" in detail:
        parts = detail.replace("\\", "/").split("/")
        return " / ".join(part.strip() for part in parts if part.strip())
    if major and minor:
        return f"{major} / {minor}"
    return major or minor or detail or "未分类"


def extract_product(raw: dict[str, Any]) -> str:
    products = raw.get("products")
    if not isinstance(products, dict):
        return "未标注产品"
    lines = products.get("product_lines") or []
    if isinstance(lines, list) and lines:
        names = [str(item.get("product_line", "")).strip() for item in lines if isinstance(item, dict)]
        names = [name for name in names if name]
        if names:
            return "、".join(names[:3])
    families = products.get("product_families") or []
    if isinstance(families, list) and families:
        names = [str(x).strip() for x in families if str(x).strip()]
        if names:
            return "、".join(names[:3])
    return "未标注产品"


def display_product_minor(minor: str, major: str = "") -> str:
    """内部小类「不统计」对用户展示为「其他」。"""
    m = (minor or "").strip()
    if m == "不统计":
        return "其他"
    return m


def format_product_display(row: SalesCase, raw: dict[str, Any]) -> str:
    """列表产品标签：优先 product_affiliation 小类，与筛选树一致。"""
    entries = parse_product_affiliation(row.product_affiliation)
    labels: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        minor = (entry.minor or "").strip()
        major = (entry.major or "").strip()
        label = display_product_minor(minor, major) or major
        if not label or label in seen:
            continue
        seen.add(label)
        labels.append(label)
    if labels:
        return "、".join(labels[:4])
    return extract_product(raw)


def _clean_prestige_labels(items: list[Any]) -> list[str]:
    labels: list[str] = []
    for item in items:
        if isinstance(item, dict):
            nested = item.get("tags")
            if isinstance(nested, list):
                labels.extend(str(x).strip() for x in nested if str(x).strip())
            continue
        text = str(item).strip()
        if not text or text.startswith("{"):
            continue
        labels.append(text)
    return labels


def _parse_prestige_value(prestige: Any) -> list[str]:
    if prestige is None:
        return []
    if isinstance(prestige, dict):
        nested = prestige.get("tags")
        if isinstance(nested, list):
            return _clean_prestige_labels(nested)
        return []
    text = str(prestige).strip()
    if not text:
        return []
    if text.startswith("{"):
        try:
            parsed = json.loads(text.replace("'", '"'))
            if isinstance(parsed, dict):
                return _parse_prestige_value(parsed)
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in text.replace("，", "、").split("、") if part.strip()]


def _prestige_labels(raw: dict[str, Any], prestige: str | None) -> list[str]:
    tags = raw.get("prestige_tags_l2")
    if isinstance(tags, dict):
        nested = tags.get("tags")
        if isinstance(nested, list):
            labels = _clean_prestige_labels(nested)
            if labels:
                return labels
    if isinstance(tags, list):
        labels = _clean_prestige_labels(tags)
        if labels:
            return labels
    for key in ("industry_prestige",):
        labels = _parse_prestige_value(raw.get(key))
        if labels:
            return labels
    return _parse_prestige_value(prestige)


def extract_tags(raw: dict[str, Any], case_type: CaseType, industry: str) -> list[str]:
    tags: list[str] = []
    if case_type == "standard":
        tags.append("标准案例")
    else:
        tags.extend(["非标准", "线索记录"])
    labels = _prestige_labels(raw, raw.get("industry_prestige"))
    tags.extend(labels[:2])
    major = industry.split(" / ")[0].strip()
    if major and major not in tags:
        tags.append(major)
    return tags[:4]


def extract_fame(raw: dict[str, Any], prestige: str | None) -> str:
    labels = _prestige_labels(raw, prestige)
    if labels:
        return labels[0]
    return "未标注"


def public_id(case_type: CaseType, db_id: int) -> int:
    if case_type == "nonstandard":
        return settings.non_standard_id_offset + db_id
    return db_id


def decode_public_id(public: int) -> tuple[CaseType, int]:
    if public >= settings.non_standard_id_offset:
        return "nonstandard", public - settings.non_standard_id_offset
    return "standard", public


def format_datetime(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    return text[:10] if len(text) >= 10 else text


def resolve_project_time(row: Any, raw: dict[str, Any] | None) -> str:
    raw = raw or {}
    return str(getattr(row, "project_time", None) or raw.get("project_time") or "").strip()


def resolve_sales_owner(row: Any, raw: dict[str, Any] | None) -> str:
    raw = raw or {}
    return str(getattr(row, "sales_owner", None) or raw.get("sales_owner") or "").strip()


_BARE_BRANCH_NAME_RE = re.compile(r"^[\u4e00-\u9fff]{2,10}分行$")


def _is_bare_branch_display(name: str) -> bool:
    n = (name or "").strip()
    if not _BARE_BRANCH_NAME_RE.match(n):
        return False
    return not re.search(r"(?:银行|有限公司|股份|集团|有限责任)", n)


_SUFFIX_ONLY_CUSTOMER_NAME_RE = re.compile(
    r"^(?:股份有限公司|有限责任公司|有限公司|集团有限公司|集团)$"
)


def _intro_name_fallback(row: SalesCase, raw: dict[str, Any]) -> str:
    return extract_intro_customer_name(
        row.project_scene
        or raw.get("project_scene")
        or row.requirements
        or raw.get("requirements")
        or row.pain_points
        or raw.get("pain_points")
    )


def _resolve_list_customer_name(row: SalesCase, raw: dict[str, Any]) -> str:
    registered = resolve_registered_company_name(raw)
    intro = _intro_name_fallback(row, raw)
    raw_name = (row.customer_name or "").strip()
    display = sanitize_customer_display_name(raw_name)
    if not display or _SUFFIX_ONLY_CUSTOMER_NAME_RE.fullmatch(display):
        for candidate in (registered, intro, raw_name):
            cand = (candidate or "").strip()
            if cand and not _SUFFIX_ONLY_CUSTOMER_NAME_RE.fullmatch(cand):
                display = cand
                break
        else:
            display = registered or intro or raw_name
    if display and _SUFFIX_ONLY_CUSTOMER_NAME_RE.fullmatch(display):
        display = registered or intro or ""
    if display and is_scene_placeholder_customer_name(display):
        if registered:
            return registered
        if intro:
            return intro
        return display
    if display and not _is_bare_branch_display(display):
        return display
    if registered and _is_bare_branch_display(display) and _BARE_BRANCH_NAME_RE.search(registered):
        return registered
    if not display and registered:
        return registered
    if not display and intro:
        return intro
    return display or intro or raw_name


def map_sales_case_list(row: SalesCase) -> CaseItem:
    """列表/搜索轻量映射，不做全文清洗。"""
    raw = parse_raw_json(row.raw_json)
    display_name = _resolve_list_customer_name(row, raw)
    scale_number, scale_text, scale_display = _resolve_scale_fields(row.device_count, raw)
    industry = format_industry(row.industry_major, row.industry_minor, row.industry_detail)
    product = format_product_display(row, raw)
    raw_summary = row.project_scene or raw.get("project_scene") or ""
    if raw.get("content_format") == "original_sections":
        for item in raw.get("detail_sections") or []:
            if not isinstance(item, dict):
                continue
            content = str(item.get("content") or "").strip()
            if content:
                raw_summary = content[:500]
                break
    if is_foreign_customer_content(raw_summary, display_name):
        raw_summary = ""
    summary = sanitize_list_summary(raw_summary, display_name)
    province, city, region = resolve_display_region(
        province=row.province,
        city=row.city,
        district=row.district,
        source_collection=row.source_collection,
        raw=raw,
    )
    fame = extract_fame(raw, row.industry_prestige)
    return CaseItem(
        id=public_id("standard", row.id),
        name=display_name or row.customer_name,
        type="standard",
        province=province,
        city=city,
        region=region,
        industry=industry,
        product=product,
        scale_number=scale_number,
        scale=scale_text,
        scale_display=scale_display,
        fame=fame,
        image_ready=bool(row.attachment_key),
        summary=summary,
        value="",
        tags=extract_tags(raw, "standard", industry),
        source=row.source_collection or "案例库",
        updated_at=format_datetime(row.updated_at),
        project_background=None,
        requirements=None,
        solution=None,
        image_path=None,
        product_affiliation=parse_product_affiliation(row.product_affiliation),
        project_time=resolve_project_time(row, raw),
        sales_owner=resolve_sales_owner(row, raw),
    )


def map_non_standard_case_list(row: NonStandardSalesCase) -> CaseItem:
    raw = row.order_raw_json or {}
    ai_raw = row.ai_raw_json or {}
    merged = {**raw, **(ai_raw if isinstance(ai_raw, dict) else {})}
    scale_number, scale_text, scale_display = _resolve_scale_fields(
        row.device_count, merged if isinstance(merged, dict) else None
    )
    industry = format_industry(row.industry_major, row.industry_minor, row.industry_detail)
    product = extract_product(merged) if isinstance(merged, dict) else "未标注产品"
    summary = (row.project_scene or row.customer_query or "").strip()
    province, city, region = resolve_display_region(
        province=row.province,
        city=row.city,
        district=row.district,
        source_collection=row.order_api_source,
        raw=merged if isinstance(merged, dict) else {},
    )
    fame = extract_fame(merged if isinstance(merged, dict) else {}, row.industry_prestige)
    return CaseItem(
        id=public_id("nonstandard", row.id),
        name=row.customer_name or row.customer_query,
        type="nonstandard",
        province=province,
        city=city,
        region=region,
        industry=industry,
        product=product,
        scale_number=scale_number,
        scale=scale_text,
        scale_display=scale_display,
        fame=fame,
        image_ready=False,
        summary=summary or f"线索记录：客户关注{product}在{industry}场景中的落地。",
        value="",
        tags=extract_tags(merged if isinstance(merged, dict) else {}, "nonstandard", industry),
        source=row.order_api_source or "订单线索",
        updated_at=format_datetime(row.updated_at),
        project_background=None,
        requirements=None,
        solution=None,
        image_path=None,
        product_affiliation=parse_product_affiliation(row.product_affiliation),
        project_time=resolve_project_time(row, merged if isinstance(merged, dict) else {}),
        sales_owner=resolve_sales_owner(row, merged if isinstance(merged, dict) else {}),
    )


def map_sales_case(row: SalesCase) -> CaseItem:
    raw = parse_raw_json(row.raw_json)
    display_name = _resolve_list_customer_name(row, raw)
    scale_number, scale_text, scale_display = _resolve_scale_fields(row.device_count, raw)
    industry = format_industry(row.industry_major, row.industry_minor, row.industry_detail)
    product = format_product_display(row, raw)
    scene_prov = (raw.get("field_provenance") or {}).get("project_scene") or {}
    scene_via = str(scene_prov.get("via") or "")
    scene_source = str(scene_prov.get("source") or "")
    scene_manual = (
        scene_via == "manual_background"
        or scene_via.startswith("manual_guidance:")
        or scene_source.startswith("fix:manual_guidance")
    )
    summary = (row.project_scene or raw.get("project_scene") or "").strip()
    if not scene_manual and is_foreign_customer_content(summary, display_name):
        summary = ""
    summary = sanitize_list_summary(summary, display_name)
    requirements, solution, value = resolve_case_content(
        row.requirements or raw.get("requirements"),
        row.solution or raw.get("solution"),
        row.pain_points or raw.get("pain_points"),
        display_name,
    )
    req_prov = (raw.get("field_provenance") or {}).get("requirements") or {}
    if is_locked_requirements_field(req_prov):
        locked_req = restore_locked_requirements(
            row.requirements or raw.get("requirements"),
            display_name,
            row.project_scene or raw.get("project_scene"),
        )
        if locked_req:
            requirements = locked_req
    raw_sol = (row.solution or raw.get("solution") or "").strip()
    sol_prov = (raw.get("field_provenance") or {}).get("solution") or {}
    sol_locked = (
        sol_prov.get("via") in ("manual_solution",)
        or str(sol_prov.get("source") or "").startswith("fix:")
        or str(sol_prov.get("source") or "").startswith("fix:dongbei_064")
    )
    if sol_locked and raw_sol:
        solution = normalize_display_markdown(raw_sol, display_name) or raw_sol
    db_scene = (row.project_scene or raw.get("project_scene") or "").strip()
    db_solution = (row.solution or raw.get("solution") or "").strip()
    raw_req = (row.requirements or raw.get("requirements") or "").strip()
    collage_polluted, _ = detect_collage_hospital_pollution(
        db_scene + db_solution + raw_req,
        display_name,
    )
    req_foreign = is_foreign_customer_content(raw_req, display_name)
    if req_foreign or collage_polluted:
        if not is_locked_requirements_field(req_prov):
            requirements = None
    if needs_lack_description_bodies(requirements) and not collage_polluted and not req_foreign:
        try:
            mineru_req = extract_requirements_from_mineru(row)
            if mineru_req and len(mineru_req) > len(requirements or "") + 20:
                if not is_foreign_customer_content(mineru_req, display_name):
                    requirements = normalize_display_markdown(mineru_req, display_name)
        except OSError:
            pass
    collage_scene, collage_sol = strip_collage_pollution_from_fields(
        db_scene, db_solution, display_name
    )
    if collage_scene and collage_scene != summary:
        if not is_foreign_customer_content(collage_scene, display_name):
            summary = sanitize_list_summary(collage_scene, display_name)
    polluted, _ = detect_collage_hospital_pollution(db_scene + db_solution, display_name)
    if polluted and collage_sol and not is_foreign_customer_content(collage_sol, display_name):
        solution = normalize_display_markdown(collage_sol, display_name) or solution
    if scene_manual and summary:
        project_background = normalize_display_markdown(summary, display_name) or summary
    elif collage_polluted or req_foreign:
        project_background = None
    else:
        project_background = normalize_display_markdown(
            extract_project_background(
                row.requirements or raw.get("requirements"),
                row.solution or raw.get("solution"),
                display_name,
            )
            or strip_project_scene_to_background(
                strip_case_intro_pollution(summary, display_name),
            ),
            display_name,
        )
        if is_foreign_customer_content(project_background, display_name):
            project_background = ""
    if project_background and is_archival_metadata_blob(project_background):
        project_background = ""
    if requirements and requirements_subsumed_by_background(
        requirements, project_background, summary, display_name
    ) and not is_locked_requirements_field(req_prov):
        requirements = None
    raw_pp = (row.pain_points or raw.get("pain_points") or "").strip()
    pain_prov = (raw.get("field_provenance") or {}).get("pain_points") or {}
    pain_locked = pain_prov.get("via") in (
        "manual_effect",
        "manual_function_value",
        "ipsip_highlights",
        "section:方案价值",
        "section:方案亮点",
        "section:用户认可的价值",
    )
    if pain_locked and raw_pp:
        value = resolve_effect_value(
            "",
            raw_pp,
            display_name,
            requirements,
            solution,
            project_background,
        )
    else:
        value = resolve_effect_value(
            value,
            raw_pp,
            display_name,
            requirements,
            solution,
            project_background,
        )
    pain_cleared = not raw_pp
    no_effect = pain_prov.get("via") in ("no_effect_confirmed", "background_cleared", "manual_no_effect")
    if pain_cleared and no_effect:
        value = ""
    elif pain_locked and raw_pp:
        pass
    elif value and pain_locked and count_value_sections(value) >= 1:
        pass
    else:
        try:
            plan = load_plan_case(row.case_key or "")
            candidates: list[tuple[str, str]] = []
            if value and not looks_like_background_not_effect(value):
                candidates.append((value, "resolved"))
            for raw_val, via in (
                (extract_value_from_mineru(row), "mineru"),
                (extract_value_from_plan(plan), "plan_json"),
            ):
                if not raw_val:
                    continue
                cleaned = clean_effect_text(raw_val, display_name)
                if cleaned and is_foreign_customer_content(cleaned, display_name):
                    continue
                if cleaned and not looks_like_background_not_effect(cleaned):
                    candidates.append((cleaned, via))
            best, via = pick_best_effect_candidate(candidates)
            if best and is_foreign_customer_content(best, display_name):
                best = ""
            if best and (
                not value
                or (
                    "**方案价值**" in best
                    and "**方案价值**" not in (value or "")
                )
                or (
                    count_value_sections(best) > count_value_sections(value)
                    and not is_foreign_customer_content(best, display_name)
                )
                or (
                    len(best) > len(value) + 40
                    and not is_foreign_customer_content(best, display_name)
                    and count_value_sections(value) < 2
                )
            ):
                value = best
        except OSError:
            pass
    if value and looks_like_background_not_effect(value):
        value = ""
    province, city, region = resolve_display_region(
        province=row.province,
        city=row.city,
        district=row.district,
        source_collection=row.source_collection,
        raw=raw,
    )
    fame = extract_fame(raw, row.industry_prestige)

    return CaseItem(
        id=public_id("standard", row.id),
        name=display_name or row.customer_name,
        type="standard",
        province=province,
        city=city,
        region=region,
        industry=industry,
        product=product,
        scale_number=scale_number,
        scale=scale_text,
        scale_display=scale_display,
        fame=fame,
        image_ready=bool(row.attachment_key),
        summary=summary,
        value=value,
        tags=extract_tags(raw, "standard", industry),
        source=row.source_collection or "案例库",
        updated_at=format_datetime(row.updated_at),
        project_background=project_background,
        requirements=requirements,
        solution=solution,
        image_path=None,
        product_affiliation=parse_product_affiliation(row.product_affiliation),
        project_time=resolve_project_time(row, raw),
        sales_owner=resolve_sales_owner(row, raw),
    )


def map_non_standard_case(row: NonStandardSalesCase) -> CaseItem:
    raw = row.order_raw_json or {}
    ai_raw = row.ai_raw_json or {}
    merged = {**raw, **(ai_raw if isinstance(ai_raw, dict) else {})}
    scale_number, scale_text, scale_display = _resolve_scale_fields(
        row.device_count, merged if isinstance(merged, dict) else None
    )
    industry = format_industry(row.industry_major, row.industry_minor, row.industry_detail)
    product = extract_product(merged) if isinstance(merged, dict) else "未标注产品"
    summary = (row.project_scene or row.customer_query or "").strip()
    province, city, region = resolve_display_region(
        province=row.province,
        city=row.city,
        district=row.district,
        source_collection=row.order_api_source,
        raw=merged if isinstance(merged, dict) else {},
    )
    fame = extract_fame(merged if isinstance(merged, dict) else {}, row.industry_prestige)

    return CaseItem(
        id=public_id("nonstandard", row.id),
        name=row.customer_name or row.customer_query,
        type="nonstandard",
        province=province,
        city=city,
        region=region,
        industry=industry,
        product=product,
        scale_number=scale_number,
        scale=scale_text,
        scale_display=scale_display,
        fame=fame,
        image_ready=False,
        summary=summary or f"线索记录：客户关注{product}在{industry}场景中的落地。",
        value="当前作为非标准案例保留，等待补充完整案例内容后升级为标准案例。",
        tags=extract_tags(merged if isinstance(merged, dict) else {}, "nonstandard", industry),
        source=row.order_api_source or "订单线索",
        updated_at=format_datetime(row.updated_at),
        project_background=summary,
        requirements=row.requirements,
        solution=row.solution,
        image_path=None,
        product_affiliation=parse_product_affiliation(row.product_affiliation),
        project_time=resolve_project_time(row, merged if isinstance(merged, dict) else {}),
        sales_owner=resolve_sales_owner(row, merged if isinstance(merged, dict) else {}),
    )


def region_match(province: str | None, city: str | None, provinces: list[str], cities: list[str]) -> bool:
    if not provinces and not cities:
        return True
    norm_province = strip_admin_suffix(province)
    norm_city = (city or "").strip()
    if cities and norm_city:
        for selected in cities:
            if selected == norm_city or selected in norm_city or norm_city in selected:
                return True
    if provinces and norm_province:
        for selected in provinces:
            selected_norm = strip_admin_suffix(selected)
            if selected_norm == norm_province or selected in (province or "") or (province or "").startswith(selected):
                return True
    return False


def scale_match(
    scale_number: int | None,
    selected: list[str],
    *,
    scale_min: int | None = None,
    scale_max: int | None = None,
) -> bool:
    count = scale_number or 0
    if scale_min is not None and count < scale_min:
        return False
    if scale_max is not None and count > scale_max:
        return False
    if scale_min is not None or scale_max is not None:
        return True
    if not selected:
        return True
    checks = {
        "100个以下": count < 100,
        "100-500个": 100 <= count <= 500,
        "500-1000个": 500 < count <= 1000,
        "1000个以上": count > 1000,
    }
    return any(checks.get(item, False) for item in selected)


def text_match(value: str | None, selected: list[str]) -> bool:
    if not selected:
        return True
    target = value or ""
    return any(item and item in target for item in selected)


def query_match(item: CaseItem, normalized_query: str) -> bool:
    if not normalized_query:
        return True
    query_text = " ".join(
        [
            item.name,
            item.province,
            item.city,
            item.industry,
            item.product,
            item.scale,
            item.fame,
            " ".join(item.tags),
            "非标准线索" if item.type == "nonstandard" else "标准案例",
        ]
    )
    if normalized_query in query_text:
        return True
    if "1000" in normalized_query and item.scale_number > 1000:
        return True
    return False


def get_city_coords(city: str, province: str) -> tuple[float, float]:
    if city in CITY_COORDS:
        return CITY_COORDS[city]
    province_key = strip_admin_suffix(province)
    return PROVINCE_COORDS.get(province_key, DEFAULT_REFERENCE)


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = a
    lat2, lon2 = b
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    x = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(x), math.sqrt(1 - x))


def resolve_sort_reference(
    sort_reference: dict[str, float] | None,
    filters: dict[str, list[str]],
) -> tuple[float, float]:
    if sort_reference and "lat" in sort_reference and "lng" in sort_reference:
        return sort_reference["lat"], sort_reference["lng"]
    cities = filters.get("cities") or []
    if cities:
        city = cities[0]
        return CITY_COORDS.get(city, DEFAULT_REFERENCE)
    provinces = filters.get("provinces") or []
    if provinces:
        key = strip_admin_suffix(provinces[0])
        return PROVINCE_COORDS.get(key, DEFAULT_REFERENCE)
    return DEFAULT_REFERENCE
