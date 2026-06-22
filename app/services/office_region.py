"""用户办事处名称 → 案例库 region 字段映射。"""
from __future__ import annotations

# 与 dw_plan sales_case_pipeline.regions.ALL_REGIONS 对齐
CASE_REGIONS: frozenset[str] = frozenset(
    {
        "上海",
        "东北",
        "云南",
        "北京",
        "华北",
        "四川",
        "安徽",
        "山东",
        "广东",
        "广西",
        "新疆",
        "江苏",
        "江西",
        "河北",
        "河南",
        "浙江",
        "深圳",
        "湖北",
        "湖南",
        "福建",
        "西北",
        "贵州",
        "重庆",
        "陕西",
        "总部",
    }
)

_OFFICE_ALIASES: dict[str, str] = {
    "黑吉": "东北",
    "黑吉办": "东北",
    "东北区": "东北",
    "华北区": "华北",
    "西北区": "西北",
    "华南区": "广东",
    "华东区": "上海",
    "西南区": "四川",
    "深圳区": "深圳",
    "深圳办事处": "深圳",
    "北京区": "北京",
    "上海区": "上海",
    "总部区": "总部",
}


def normalize_office_to_region(office_name: str | None) -> str | None:
    """将 token 中的 AreaName/officename 转为 sales_cases.region。"""
    raw = (office_name or "").strip()
    if not raw:
        return None
    if raw in _OFFICE_ALIASES:
        return _OFFICE_ALIASES[raw]
    if raw in CASE_REGIONS:
        return raw
    trimmed = raw.replace("办事处", "").strip()
    if trimmed in _OFFICE_ALIASES:
        return _OFFICE_ALIASES[trimmed]
    if trimmed in CASE_REGIONS:
        return trimmed
    if trimmed.endswith("区") and len(trimmed) > 1:
        core = trimmed[:-1]
        if core in CASE_REGIONS:
            return core
        if f"{core}区" in _OFFICE_ALIASES:
            return _OFFICE_ALIASES[f"{core}区"]
    return None
