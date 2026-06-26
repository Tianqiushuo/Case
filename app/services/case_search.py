from __future__ import annotations

from collections import defaultdict

from sqlalchemy import String, case as sql_case, cast, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import NonStandardSalesCase, SalesCase
from app.schemas.case import CaseDetailSection, CaseItem, CaseSearchRequest, CaseSearchResponse, TaxonomyFiltersResponse, TreeNode
from app.services.case_detail_sections import build_detail_sections_from_raw
from app.services.case_mapper import (
    decode_public_id,
    map_non_standard_case,
    map_non_standard_case_list,
    map_sales_case,
    map_sales_case_list,
    normalize_query,
    parse_raw_json,
)
from app.services.case_auth import CaseUserContext
from app.services.case_content import _CATALOG_SEGMENT_NAMES, is_phantom_catalog_case
from app.services.prefecture_cities import canonical_city_display
from app.services.product_mapping_loader import load_product_tree_from_mapping
from app.services.region_resolver import (
    MUNICIPALITIES,
    PROVINCE_CAPITALS,
    _normalize_province_name,
    resolve_display_region,
    strip_admin_suffix,
)

SCALE_OPTIONS = ["100个以下", "100-500个", "500-1000个", "1000个以上"]


def _product_affiliation_filter_clauses(col, tokens: list[str]):
    """按 product_affiliation JSON 中的 major / minor 精确匹配筛选项。"""
    clauses = []
    aff_text = cast(col, String)
    for token in tokens:
        text = str(token).strip()
        if not text:
            continue
        token_clauses = [
            aff_text.ilike(f'%"major": "{text}"%'),
            aff_text.ilike(f'%"major":"{text}"%'),
            aff_text.ilike(f'%"minor": "{text}"%'),
            aff_text.ilike(f'%"minor":"{text}"%'),
        ]
        # 物联网「其他」筛选项同时覆盖内部 minor=不统计
        if text == "其他":
            token_clauses.extend(
                [
                    aff_text.ilike('%"major": "物联网"%"minor": "不统计"%'),
                    aff_text.ilike('%"major":"物联网"%"minor":"不统计"%'),
                ]
            )
        clauses.append(or_(*token_clauses))
    return clauses


def _product_tree_for_filters() -> list[TreeNode]:
    """筛选项产品树以 Excel 映射表为准，不用库内 product_affiliation 反推（避免 NAC/NAP 等脏数据）。"""
    return load_product_tree_from_mapping()


def _like(col, token: str):
    return col.ilike(f"%{token}%")


def _province_filter(col, token: str):
    """按客户所在省精确筛选；不匹配 region（上报办事处）。"""
    raw = (token or "").strip()
    if not raw:
        return col.is_(None)
    short = strip_admin_suffix(raw) or raw
    full = _normalize_province_name(raw) or _normalize_province_name(short)
    variants: set[str] = set()
    for value in (raw, short, full):
        if not value:
            continue
        variants.add(value)
        stripped = strip_admin_suffix(value)
        if stripped:
            variants.add(stripped)
    for full_name in PROVINCE_CAPITALS:
        if strip_admin_suffix(full_name) == short:
            variants.add(full_name)
    clauses = [col == value for value in variants]
    suffix_targets = [name for name in variants if name in MUNICIPALITIES or name.endswith(("省", "自治区"))]
    if short in ("北京", "上海", "天津", "重庆"):
        suffix_targets.append(f"{short}市")
    for target in suffix_targets:
        clauses.append(col.like(f"%{target}"))
    return or_(*clauses) if clauses else col.is_(None)


def _city_filter(col, token: str):
    """按客户所在市精确筛选，禁止子串模糊匹配。"""
    raw = (token or "").strip()
    if not raw:
        return col.is_(None)
    display = canonical_city_display(raw) or raw
    short = strip_admin_suffix(display) or strip_admin_suffix(raw) or raw
    variants = {raw, display, short, f"{short}市"}
    variants = {value for value in variants if value}
    return or_(*(col == value for value in variants))


def _apply_area_filters(clauses: list, province_col, city_col, filters) -> None:
    """已选省时只按省筛；仅勾选部分市时按市筛。避免省+市 AND 与 ILIKE 误匹配。"""
    provinces = [p.strip() for p in (filters.provinces or []) if p and p.strip()]
    cities = [c.strip() for c in (filters.cities or []) if c and c.strip()]
    if provinces:
        clauses.append(or_(*[_province_filter(province_col, p) for p in provinces]))
    elif cities:
        clauses.append(or_(*[_city_filter(city_col, c) for c in cities]))


def _apply_standard_sql_filters(stmt, filters, normalized_query: str):
    clauses = [
        SalesCase.customer_name.notin_(list(_CATALOG_SEGMENT_NAMES)),
        or_(
            SalesCase.requirements.is_(None),
            ~SalesCase.requirements.ilike("%WLAN市场典型案例%"),
        ),
    ]
    _apply_area_filters(clauses, SalesCase.province, SalesCase.city, filters)
    office_regions = [r.strip() for r in (filters.office_regions or []) if r and r.strip()]
    if office_regions:
        clauses.append(SalesCase.region.in_(office_regions))
    if filters.industry:
        ind_clauses = []
        for token in filters.industry:
            if not token:
                continue
            ind_clauses.append(
                or_(
                    _like(SalesCase.industry_major, token),
                    _like(SalesCase.industry_minor, token),
                    _like(SalesCase.industry_detail, token),
                )
            )
        if ind_clauses:
            clauses.append(or_(*ind_clauses))
    if filters.product:
        prod_clauses = _product_affiliation_filter_clauses(SalesCase.product_affiliation, filters.product)
        if prod_clauses:
            clauses.append(or_(*prod_clauses))
    if filters.scale_min is not None:
        clauses.append(func.coalesce(SalesCase.device_count, 0) >= filters.scale_min)
    if filters.scale_max is not None:
        clauses.append(func.coalesce(SalesCase.device_count, 0) <= filters.scale_max)
    if filters.customer_name:
        clauses.append(_like(SalesCase.customer_name, filters.customer_name.strip()))
    if filters.scale and filters.scale_min is None and filters.scale_max is None:
        scale_clauses = []
        for item in filters.scale:
            if item == "100个以下":
                scale_clauses.append(func.coalesce(SalesCase.device_count, 0) < 100)
            elif item == "100-500个":
                scale_clauses.append(func.coalesce(SalesCase.device_count, 0).between(100, 500))
            elif item == "500-1000个":
                scale_clauses.append(func.coalesce(SalesCase.device_count, 0).between(501, 1000))
            elif item == "1000个以上":
                scale_clauses.append(func.coalesce(SalesCase.device_count, 0) > 1000)
        if scale_clauses:
            clauses.append(or_(*scale_clauses))
    if normalized_query:
        q = f"%{normalized_query}%"
        clauses.append(
            or_(
                SalesCase.customer_name.ilike(q),
                SalesCase.project_scene.ilike(q),
                SalesCase.industry_major.ilike(q),
                SalesCase.industry_minor.ilike(q),
                SalesCase.requirements.ilike(q),
                SalesCase.solution.ilike(q),
            )
        )
    if clauses:
        stmt = stmt.where(*clauses)
    return stmt


def _apply_nonstandard_sql_filters(stmt, filters, normalized_query: str):
    clauses = [NonStandardSalesCase.status == "active"]
    _apply_area_filters(clauses, NonStandardSalesCase.province, NonStandardSalesCase.city, filters)
    office_regions = [r.strip() for r in (filters.office_regions or []) if r and r.strip()]
    if office_regions:
        clauses.append(NonStandardSalesCase.region.in_(office_regions))
    if filters.industry:
        ind_clauses = []
        for token in filters.industry:
            if not token:
                continue
            ind_clauses.append(
                or_(
                    _like(NonStandardSalesCase.industry_major, token),
                    _like(NonStandardSalesCase.industry_minor, token),
                    _like(NonStandardSalesCase.industry_detail, token),
                )
            )
        if ind_clauses:
            clauses.append(or_(*ind_clauses))
    if filters.product:
        prod_clauses = _product_affiliation_filter_clauses(
            NonStandardSalesCase.product_affiliation, filters.product
        )
        if prod_clauses:
            clauses.append(or_(*prod_clauses))
    if filters.scale_min is not None:
        clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0) >= filters.scale_min)
    if filters.scale_max is not None:
        clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0) <= filters.scale_max)
    if filters.customer_name:
        clauses.append(_like(NonStandardSalesCase.customer_name, filters.customer_name.strip()))
    if filters.scale and filters.scale_min is None and filters.scale_max is None:
        scale_clauses = []
        for item in filters.scale:
            if item == "100个以下":
                scale_clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0) < 100)
            elif item == "100-500个":
                scale_clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0).between(100, 500))
            elif item == "500-1000个":
                scale_clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0).between(501, 1000))
            elif item == "1000个以上":
                scale_clauses.append(func.coalesce(NonStandardSalesCase.device_count, 0) > 1000)
        if scale_clauses:
            clauses.append(or_(*scale_clauses))
    if normalized_query:
        q = f"%{normalized_query}%"
        clauses.append(
            or_(
                NonStandardSalesCase.customer_name.ilike(q),
                NonStandardSalesCase.customer_query.ilike(q),
                NonStandardSalesCase.project_scene.ilike(q),
                NonStandardSalesCase.industry_major.ilike(q),
                NonStandardSalesCase.industry_minor.ilike(q),
            )
        )
    return stmt.where(*clauses)


def _apply_sort(stmt, model, *, sort: str, office_region: str | None):
    """按照规模排序：全库按 device_count 降序，与地区无关。

    综合排序：用户办事处案例优先，办事处内按规模（device_count）降序；
    其余地区案例保持默认 id 升序。
    """
    if sort == "按照规模排序":
        return stmt.order_by(func.coalesce(model.device_count, 0).desc(), model.id.asc())
    if office_region:
        is_home = model.region == office_region
        return stmt.order_by(
            sql_case((is_home, 0), else_=1).asc(),
            sql_case((is_home, func.coalesce(model.device_count, 0)), else_=0).desc(),
            model.id.asc(),
        )
    return stmt.order_by(model.id.asc())


def search_cases(db: Session, payload: CaseSearchRequest, user: CaseUserContext | None = None) -> CaseSearchResponse:
    filters = payload.filters
    normalized = normalize_query(payload.query) if payload.query_active else ""
    page_size = max(payload.page_size, 1)
    office_region = user.office_region if user else None

    if payload.type == "standard":
        base = select(SalesCase)
        base = _apply_standard_sql_filters(base, filters, normalized)
        base = _apply_sort(base, SalesCase, sort=payload.sort, office_region=office_region)

        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        page_count = max(1, (total + page_size - 1) // page_size)
        page = min(max(payload.page, 1), page_count)
        offset = (page - 1) * page_size
        rows = db.scalars(base.limit(page_size).offset(offset)).all()
        page_items = [map_sales_case_list(row) for row in rows]
    else:
        base = select(NonStandardSalesCase)
        base = _apply_nonstandard_sql_filters(base, filters, normalized)
        base = _apply_sort(base, NonStandardSalesCase, sort=payload.sort, office_region=office_region)

        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        page_count = max(1, (total + page_size - 1) // page_size)
        page = min(max(payload.page, 1), page_count)
        offset = (page - 1) * page_size
        rows = db.scalars(base.limit(page_size).offset(offset)).all()
        page_items = [map_non_standard_case_list(row) for row in rows]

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
        if row and is_phantom_catalog_case(
            row.customer_name, row.requirements, row.solution
        ):
            return None
        if not row:
            return None
        item = map_sales_case(row)
        raw_sections = build_detail_sections_from_raw(row)
        if raw_sections:
            sections = [CaseDetailSection(**section) for section in raw_sections]
            return item.model_copy(update={"detail_sections": sections})
        return item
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

    products = _product_tree_for_filters()

    return TaxonomyFiltersResponse(
        areas={province: sorted(cities) for province, cities in sorted(area_sets.items())},
        industries=industries,
        products=products,
        scale_options=SCALE_OPTIONS,
    )
