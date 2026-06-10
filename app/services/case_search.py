from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import NonStandardSalesCase, SalesCase
from app.schemas.case import CaseItem, CaseSearchRequest, CaseSearchResponse, TaxonomyFiltersResponse, TreeNode
from app.services.case_mapper import (
    decode_public_id,
    get_city_coords,
    haversine_km,
    map_non_standard_case,
    map_sales_case,
    normalize_query,
    parse_raw_json,
    query_match,
    region_match,
    resolve_sort_reference,
    scale_match,
    text_match,
)
from app.services.product_affiliation import parse_product_affiliation, product_affiliation_match
from app.services.product_mapping_loader import load_product_tree_from_mapping
from app.services.region_resolver import resolve_display_region

SCALE_OPTIONS = ["100个以下", "100-500个", "500-1000个", "1000个以上"]


def _product_tree_from_db(db: Session) -> list[TreeNode]:
    major_to_minors: dict[str, set[str]] = defaultdict(set)
    for (value,) in db.execute(select(SalesCase.product_affiliation)).all():
        for entry in parse_product_affiliation(value):
            if entry.major and entry.minor:
                major_to_minors[entry.major].add(entry.minor)
    for (value,) in db.execute(select(NonStandardSalesCase.product_affiliation)).all():
        for entry in parse_product_affiliation(value):
            if entry.major and entry.minor:
                major_to_minors[entry.major].add(entry.minor)
    if not major_to_minors:
        return load_product_tree_from_mapping()
    return [
        TreeNode(label=major, children=sorted(minors))
        for major, minors in sorted(major_to_minors.items())
    ]


def load_standard_cases(db: Session) -> list[CaseItem]:
    rows = db.scalars(select(SalesCase).order_by(SalesCase.id)).all()
    return [map_sales_case(row) for row in rows]


def load_non_standard_cases(db: Session) -> list[CaseItem]:
    rows = db.scalars(
        select(NonStandardSalesCase).where(NonStandardSalesCase.status == "active").order_by(NonStandardSalesCase.id)
    ).all()
    return [map_non_standard_case(row) for row in rows]


def search_cases(db: Session, payload: CaseSearchRequest) -> CaseSearchResponse:
    if payload.type == "standard":
        items = load_standard_cases(db)
    else:
        items = load_non_standard_cases(db)

    filters = payload.filters
    normalized = normalize_query(payload.query) if payload.query_active else ""

    filtered = [
        item
        for item in items
        if region_match(item.province, item.city, filters.provinces, filters.cities)
        and text_match(item.industry, filters.industry)
        and product_affiliation_match(item.product_affiliation, filters.product)
        and scale_match(
            item.scale_number,
            filters.scale,
            scale_min=filters.scale_min,
            scale_max=filters.scale_max,
        )
        and query_match(item, normalized)
    ]

    if payload.sort == "按照规模排序":
        filtered.sort(key=lambda item: item.scale_number, reverse=True)
    elif payload.sort == "按照距离排序":
        ref = resolve_sort_reference(
            payload.sort_reference.model_dump() if payload.sort_reference else None,
            filters.model_dump(),
        )

        def distance_key(item: CaseItem) -> tuple[float, int]:
            coords = get_city_coords(item.city, item.province)
            return (haversine_km(coords, ref), -item.scale_number)

        filtered.sort(key=distance_key)

    total = len(filtered)
    page_size = max(payload.page_size, 1)
    page_count = max(1, (total + page_size - 1) // page_size)
    page = min(max(payload.page, 1), page_count)
    start = (page - 1) * page_size
    page_items = filtered[start : start + page_size]

    type_label = "标准案例" if payload.type == "standard" else "非标准案例"
    action_text = "点击卡片查看详情。" if payload.type == "standard" else "仅展示信息，无详情入口。"

    return CaseSearchResponse(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
        page_count=page_count,
        meta={
            "typeLabel": type_label,
            "actionText": action_text,
            "resultMeta": (
                f"当前{type_label}匹配 {total} 条，每页 {page_size} 条，当前第 {page} 页，{action_text}"
            ),
        },
    )


def get_case_detail(db: Session, public_id: int) -> CaseItem | None:
    case_type, db_id = decode_public_id(public_id)
    if case_type == "standard":
        row = db.get(SalesCase, db_id)
        return map_sales_case(row) if row else None
    row = db.get(NonStandardSalesCase, db_id)
    return map_non_standard_case(row) if row else None


def build_taxonomy_filters(db: Session) -> TaxonomyFiltersResponse:
    area_sets: dict[str, set[str]] = defaultdict(set)
    industry_map: dict[str, set[str]] = defaultdict(set)

    for province, city, district, source_collection, raw_json in db.execute(
        select(
            SalesCase.province,
            SalesCase.city,
            SalesCase.district,
            SalesCase.source_collection,
            SalesCase.raw_json,
        )
    ).all():
        province_name, city_name, _ = resolve_display_region(
            province=province,
            city=city,
            district=district,
            source_collection=source_collection,
            raw=parse_raw_json(raw_json),
        )
        if province_name and city_name:
            area_sets[province_name].add(city_name)

    for province, city, district, source, raw_json in db.execute(
        select(
            NonStandardSalesCase.province,
            NonStandardSalesCase.city,
            NonStandardSalesCase.district,
            NonStandardSalesCase.order_api_source,
            NonStandardSalesCase.order_raw_json,
        )
    ).all():
        province_name, city_name, _ = resolve_display_region(
            province=province,
            city=city,
            district=district,
            source_collection=source,
            raw=raw_json if isinstance(raw_json, dict) else {},
        )
        if province_name and city_name:
            area_sets[province_name].add(city_name)

    for major, minor in db.execute(select(SalesCase.industry_major, SalesCase.industry_minor)).all():
        if major:
            industry_map[major].add(minor or "其他")

    for major, minor in db.execute(select(NonStandardSalesCase.industry_major, NonStandardSalesCase.industry_minor)).all():
        if major:
            industry_map[major].add(minor or "其他")

    industries: list[TreeNode | str] = [
        TreeNode(label=major, children=sorted(minors))
        for major, minors in sorted(industry_map.items())
    ]

    products = _product_tree_from_db(db)

    return TaxonomyFiltersResponse(
        areas={province: sorted(cities) for province, cities in sorted(area_sets.items())},
        industries=industries,
        products=products,
        scale_options=SCALE_OPTIONS,
    )
