"""口语自然语言 → 案例检索计划 → 合并结果（与 Case Skill oral-mappings 一致）。"""
from __future__ import annotations

import json
import re
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.schemas.case import CaseItem, CaseSearchRequest, CaseSearchResponse, CaseSmartSearchRequest, SearchFilters
from app.services.case_auth import CaseUserContext
from app.services.case_search import search_cases

DEFAULT_FILTERS: dict[str, Any] = {
    "provinces": [],
    "cities": [],
    "office_regions": [],
    "industry": [],
    "product": [],
    "scale": [],
    "scale_min": None,
    "scale_max": None,
    "customer_name": "",
}

MAPPINGS_PATH = Path(__file__).resolve().parent.parent / "data" / "oral-mappings.json"


@lru_cache(maxsize=1)
def load_mappings() -> dict[str, Any]:
    with MAPPINGS_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _matched_auxiliary_orals(aux: dict[str, Any], mappings: dict[str, Any]) -> list[str]:
    """已解析进 filters 的口语词，不应再作为全文检索关键字。"""
    config = mappings.get("auxiliary_extractors") or {}
    selected_provinces = set(aux.get("provinces") or [])
    selected_industry = set(aux.get("industry") or [])
    orals: list[str] = []
    for item in config.get("regions") or []:
        if selected_provinces & set(item.get("provinces") or []):
            orals.extend(item.get("oral") or [])
    for item in config.get("industries") or []:
        if selected_industry & set(item.get("industry") or []):
            orals.extend(item.get("oral") or [])
    return list(dict.fromkeys(o for o in orals if o))


def residual_text_query(normalized: str, aux: dict[str, Any], mappings: dict[str, Any]) -> str:
    """去掉地区/行业等已结构化进 filters 的口语后，剩余才走全文检索。"""
    text = (normalized or "").strip()
    if not text:
        return ""
    for oral in sorted(_matched_auxiliary_orals(aux, mappings), key=len, reverse=True):
        text = text.replace(oral, "")
    for token in aux.get("query_append") or []:
        if token:
            text = text.replace(token, "")
    for particle in ("地区", "本地", "当地"):
        text = text.replace(particle, "")
    return re.sub(r"\s+", "", text).strip()


def _request_with_residual_query(
    query_spec: dict[str, Any],
    *,
    normalized: str,
    aux: dict[str, Any],
    mappings: dict[str, Any],
) -> dict[str, Any]:
    residual = residual_text_query(normalized, aux, mappings)
    spec = dict(query_spec)
    if residual:
        spec["query"] = residual
        spec["query_active"] = True
    else:
        spec["query"] = ""
        spec["query_active"] = False
    return spec


def extract_auxiliary(user_text: str, mappings: dict[str, Any]) -> dict[str, Any]:
    config = mappings.get("auxiliary_extractors") or {}
    text = user_text.strip()
    aux: dict[str, Any] = {"provinces": [], "industry": [], "query_append": []}

    def pick(group: str, oral_key: str = "oral") -> list[dict[str, Any]]:
        items = list(config.get(group) or [])
        items.sort(key=lambda x: -max((len(o) for o in x.get(oral_key) or [""]), default=0))
        return items

    for item in pick("regions"):
        if any(o in text for o in (item.get("oral") or [])):
            aux["provinces"].extend(item.get("provinces") or [])
            break
    for item in pick("industries"):
        if any(o in text for o in (item.get("oral") or [])):
            aux["industry"].extend(item.get("industry") or [])
            break
    for item in pick("query_tokens"):
        if any(o in text for o in (item.get("oral") or [])):
            token = (item.get("token") or "").strip()
            if token:
                aux["query_append"].append(token)
    aux["provinces"] = list(dict.fromkeys(aux["provinces"]))
    aux["industry"] = list(dict.fromkeys(aux["industry"]))
    aux["query_append"] = list(dict.fromkeys(aux["query_append"]))
    return aux


def apply_auxiliary(requests: list[dict[str, Any]], aux: dict[str, Any]) -> list[dict[str, Any]]:
    if not aux.get("provinces") and not aux.get("industry") and not aux.get("query_append"):
        return requests
    out: list[dict[str, Any]] = []
    for req in requests:
        merged = deepcopy(req)
        filters = merged.setdefault("filters", deepcopy(DEFAULT_FILTERS))
        if aux.get("provinces"):
            filters["provinces"] = list(dict.fromkeys((filters.get("provinces") or []) + aux["provinces"]))
        if aux.get("industry"):
            filters["industry"] = list(dict.fromkeys((filters.get("industry") or []) + aux["industry"]))
        if aux.get("office_regions"):
            filters["office_regions"] = list(
                dict.fromkeys((filters.get("office_regions") or []) + aux["office_regions"])
            )
        if aux.get("query_append"):
            append = " ".join(aux["query_append"])
            merged["query"] = f"{merged.get('query') or ''} {append}".strip()
            merged["query_active"] = True
        out.append(merged)
    return out


def maybe_region_prestige_requests(
    entry: dict[str, Any] | None,
    requests: list[dict[str, Any]],
    aux: dict[str, Any],
) -> list[dict[str, Any]]:
    if not entry or not aux.get("provinces"):
        return requests
    region_mode = (entry.get("region_compound") or {}).get("strategy")
    if entry.get("category") != "prestige" and region_mode != "province_filter_post_prestige":
        return requests
    if region_mode == "province_filter_post_prestige" or entry.get("category") == "prestige":
        return [
            build_request(
                {
                    "query": "",
                    "query_active": False,
                    "filters": {"provinces": aux["provinces"]},
                },
                case_type=(entry.get("search_plan") or {}).get("type", "standard"),
            )
        ]
    return requests


def finalize_plan(
    plan: dict[str, Any],
    aux: dict[str, Any],
    entry: dict[str, Any] | None = None,
    *,
    mappings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    mappings = mappings or load_mappings()
    if entry and aux.get("provinces") and entry.get("category") == "prestige":
        plan["requests"] = maybe_region_prestige_requests(entry, plan.get("requests") or [], aux)
        aux = {**aux, "query_append": []}
    elif entry and entry.get("category") == "prestige" and plan.get("requests"):
        # 知名度映射已给出检索词，勿再把「合作」等辅助词拼进 query。
        aux = {**aux, "query_append": []}
    plan["auxiliary"] = aux
    plan["requests"] = apply_auxiliary(plan.get("requests") or [], aux)
    if aux.get("provinces") or aux.get("industry") or aux.get("office_regions"):
        normalized = plan.get("normalized_remainder") or ""
        plan["requests"] = [
            _request_with_residual_query(req, normalized=normalized, aux=aux, mappings=mappings)
            for req in plan["requests"]
        ]
    return plan


def normalize_user_text(text: str, config: dict[str, Any]) -> str:
    value = (text or "").strip()
    norm = config.get("query_normalize") or {}
    for ch in norm.get("strip_chars", ""):
        value = value.replace(ch, "")
    for phrase in sorted(norm.get("strip_phrases") or [], key=len, reverse=True):
        value = value.replace(phrase, "")
    for suffix in norm.get("strip_suffixes") or []:
        if value.endswith(suffix):
            value = value[: -len(suffix)]
    return re.sub(r"\s+", " ", value).strip()


def find_mapping(user_text: str, entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    text = user_text.strip()
    candidates: list[tuple[int, dict[str, Any]]] = []
    for entry in entries:
        if entry.get("status") == "deprecated":
            continue
        for oral in entry.get("oral") or []:
            if oral and oral in text:
                candidates.append((len(oral), entry))
    if not candidates:
        return None
    candidates.sort(key=lambda x: (-x[0], x[1].get("id", "")))
    return candidates[0][1]


def build_request(
    query_spec: dict[str, Any],
    *,
    case_type: str = "standard",
    sort: str = "综合排序",
    page: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    filters = deepcopy(DEFAULT_FILTERS)
    spec_filters = query_spec.get("filters") or {}
    for key in filters:
        if key in spec_filters and spec_filters[key] is not None:
            filters[key] = spec_filters[key]
    return {
        "query": query_spec.get("query", ""),
        "query_active": bool(query_spec.get("query_active", bool(query_spec.get("query")))),
        "type": query_spec.get("type", case_type),
        "filters": filters,
        "sort": query_spec.get("sort", sort),
        "page": query_spec.get("page", page),
        "page_size": query_spec.get("page_size", page_size),
    }


def apply_post_filter(items: list[dict[str, Any]], post_filter: dict[str, Any]) -> list[dict[str, Any]]:
    if not post_filter:
        return items
    fame_any = post_filter.get("fame_or_tags_match_any") or []
    industry_any = post_filter.get("industry_match_any") or []
    mode = post_filter.get("fame_match_mode", "contains")

    def fame_hit(item: dict[str, Any]) -> bool:
        if not fame_any:
            return True
        hay = [str(item.get("fame") or "")]
        hay.extend(str(t) for t in (item.get("tags") or []))
        blob = " ".join(hay)
        if mode == "contains":
            return any(token in blob for token in fame_any)
        return any(token == blob for token in fame_any)

    def industry_hit(item: dict[str, Any]) -> bool:
        if not industry_any:
            return True
        blob = str(item.get("industry") or "")
        return any(token in blob for token in industry_any)

    return [item for item in items if fame_hit(item) and industry_hit(item)]


def resolve_plan(user_text: str, mappings: dict[str, Any]) -> dict[str, Any]:
    entry = find_mapping(user_text, mappings.get("entries") or [])
    normalized = normalize_user_text(user_text, mappings)
    aux = extract_auxiliary(user_text, mappings)
    if not entry:
        query_spec = _request_with_residual_query(
            {"query": normalized or user_text.strip(), "query_active": True},
            normalized=normalized,
            aux=aux,
            mappings=mappings,
        )
        has_scope = bool(
            query_spec.get("query")
            or aux.get("provinces")
            or aux.get("industry")
            or aux.get("office_regions")
        )
        plan = {
            "mapping_id": None,
            "mapping_matched": False,
            "user_text": user_text,
            "normalized_remainder": normalized,
            "requests": [build_request(query_spec)] if has_scope else [],
            "post_filter": None,
            "merge": "single",
        }
        return finalize_plan(plan, aux, None, mappings=mappings)

    plan_obj = entry.get("search_plan") or {}
    requests = [
        build_request(q, case_type=plan_obj.get("type", "standard"))
        for q in (plan_obj.get("queries") or [])
    ]
    plan = {
        "mapping_id": entry.get("id"),
        "mapping_matched": True,
        "user_text": user_text,
        "normalized_remainder": normalized,
        "requests": requests,
        "post_filter": plan_obj.get("post_filter"),
        "merge": plan_obj.get("merge", plan_obj.get("strategy", "single")),
    }
    return finalize_plan(plan, aux, entry, mappings=mappings)


SMART_SEARCH_FETCH_BATCH = 500
SMART_SEARCH_MAX_PAGES = 200


def _to_search_request(
    req_dict: dict[str, Any],
    payload: CaseSmartSearchRequest,
    *,
    page: int | None = None,
    page_size: int | None = None,
) -> CaseSearchRequest:
    filters_raw = req_dict.get("filters") or {}
    default_page_size = max(payload.page_size, int(req_dict.get("page_size") or payload.page_size))
    return CaseSearchRequest(
        query=str(req_dict.get("query") or ""),
        query_active=bool(req_dict.get("query_active", False)),
        type=req_dict.get("type", payload.type),
        filters=SearchFilters(**{**DEFAULT_FILTERS, **filters_raw}),
        sort=payload.sort,
        page=max(page or 1, 1),
        page_size=page_size if page_size is not None else default_page_size,
        sort_reference=payload.sort_reference,
    )


def _collect_search_results(
    db: Session,
    req_dict: dict[str, Any],
    payload: CaseSmartSearchRequest,
    user: CaseUserContext | None,
) -> dict[int, CaseItem]:
    """多路 union / post_filter 场景：按页拉全量，避免仅用前 30 条充当 total。"""
    merged: dict[int, CaseItem] = {}
    page = 1
    while page <= SMART_SEARCH_MAX_PAGES:
        req = _to_search_request(req_dict, payload, page=page, page_size=SMART_SEARCH_FETCH_BATCH)
        result = search_cases(db, req, user)
        for item in result.items:
            merged[item.id] = item
        if page >= result.page_count:
            break
        page += 1
    return merged


def smart_search_cases(
    db: Session,
    payload: CaseSmartSearchRequest,
    user: CaseUserContext | None,
) -> CaseSearchResponse:
    query = (payload.query or "").strip()
    if not query:
        return CaseSearchResponse(
            items=[],
            total=0,
            page=max(payload.page, 1),
            page_size=payload.page_size,
            page_count=1,
            meta={"resultMeta": "请输入搜索描述"},
        )

    plan = resolve_plan(query, load_mappings())
    requests = plan.get("requests") or []
    if not requests:
        requests = [build_request({"query": query, "query_active": True}, case_type=payload.type)]

    post_filter = plan.get("post_filter") or {}

    # 单路检索且无后置过滤：与 POST /cases/search 共用 SQL 分页与 total
    if len(requests) == 1 and not post_filter:
        req = _to_search_request(
            requests[0],
            payload,
            page=payload.page,
            page_size=payload.page_size,
        )
        return search_cases(db, req, user)

    merged: dict[int, CaseItem] = {}
    for req_dict in requests:
        merged.update(_collect_search_results(db, req_dict, payload, user))

    items = [item.model_dump() for item in merged.values()]
    filtered = apply_post_filter(items, post_filter)
    total = len(filtered)
    page = max(payload.page, 1)
    page_size = payload.page_size
    start = (page - 1) * page_size
    page_items = [CaseItem(**row) for row in filtered[start : start + page_size]]
    page_count = max(1, (total + page_size - 1) // page_size) if total else 1
    return CaseSearchResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        page_count=page_count,
        meta={"resultMeta": f"匹配 {total} 条"},
    )
