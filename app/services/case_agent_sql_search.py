"""Agent Skill 参数化 SQL 检索（对齐 sql/case_query_ai_search.sql，禁止执行原始 SQL 字符串）。"""
from __future__ import annotations

import logging

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.db.models import NonStandardSalesCase, SalesCase
from app.schemas.case import CaseAgentSqlSearchRequest, CaseSearchResponse
from app.services.case_auth import CaseUserContext
from app.services.case_mapper import map_non_standard_case_list, map_sales_case_list, normalize_query
from app.services.case_search import (
    _apply_sort,
    _like,
    _product_affiliation_filter_clauses,
    _province_filter,
)

logger = logging.getLogger(__name__)

_SCALE_BUCKET_MAP = {
    "100以下": (0, 99),
    "100个以下": (0, 99),
    "100-500": (100, 500),
    "100-500个": (100, 500),
    "500-1000": (501, 1000),
    "500-1000个": (501, 1000),
    "1000以上": (1001, None),
    "1000个以上": (1001, None),
}


def _text_or_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _apply_agent_sql_filters(model, payload: CaseAgentSqlSearchRequest, *, table_name: str):
    clauses: list = []

    province = _text_or_none(payload.province_core)
    if province:
        clauses.append(_province_filter(model.province, province))

    city = _text_or_none(payload.city_like)
    if city:
        clauses.append(_like(model.city, city))

    majors = [m.strip() for m in payload.industry_major_in if m and m.strip()]
    if majors:
        clauses.append(model.industry_major.in_(majors))
    else:
        industry = _text_or_none(payload.industry_like)
        if industry:
            clauses.append(
                or_(
                    _like(model.industry_major, industry),
                    _like(model.industry_minor, industry),
                    _like(model.industry_detail, industry),
                )
            )

    product = _text_or_none(payload.product_filter)
    if product:
        prod_clauses = _product_affiliation_filter_clauses(model.product_affiliation, [product])
        if prod_clauses:
            from app.services.case_ai_search import is_catalog_product_filter_term

            if is_catalog_product_filter_term(product):
                clauses.append(or_(*prod_clauses))
            else:
                text_clauses = [
                    _like(model.solution, product),
                    _like(model.requirements, product),
                ]
                clauses.append(or_(*prod_clauses, *text_clauses))
        else:
            clauses.append(
                or_(
                    _like(model.solution, product),
                    _like(model.requirements, product),
                )
            )

    solution = _text_or_none(payload.solution_like)
    if solution:
        clauses.append(_like(model.solution, solution))

    requirements = _text_or_none(payload.requirements_like)
    if requirements:
        clauses.append(_like(model.requirements, requirements))

    if payload.device_min is not None:
        clauses.append(func.coalesce(model.device_count, 0) >= payload.device_min)
    if payload.device_max is not None:
        clauses.append(func.coalesce(model.device_count, 0) <= payload.device_max)

    bucket = _text_or_none(payload.scale_bucket)
    if bucket and bucket in _SCALE_BUCKET_MAP:
        low, high = _SCALE_BUCKET_MAP[bucket]
        clauses.append(func.coalesce(model.device_count, 0) >= low)
        if high is not None:
            clauses.append(func.coalesce(model.device_count, 0) <= high)

    customer = _text_or_none(payload.customer_like)
    if customer:
        clauses.append(_like(model.customer_name, customer))

    prestige_l2 = _text_or_none(payload.prestige_l2)
    if prestige_l2 and table_name == "sales_cases":
        domain = _text_or_none(payload.prestige_domain)
        clauses.append(
            text(
                "EXISTS ("
                "SELECT 1 FROM case_prestige_tags cpt "
                "JOIN prestige_taxonomy pt ON pt.id = cpt.taxonomy_id "
                f"WHERE cpt.sales_case_id = {table_name}.id "
                "AND pt.label_l2 = :prestige_l2 "
                "AND (:prestige_domain IS NULL OR pt.domain_l1 = :prestige_domain)"
                ")"
            ).bindparams(prestige_l2=prestige_l2, prestige_domain=domain)
        )

    keyword = _text_or_none(payload.keyword)
    if keyword:
        normalized = normalize_query(keyword)
        q = f"%{normalized}%"
        clauses.append(
            or_(
                model.customer_name.ilike(q),
                model.project_scene.ilike(q),
                model.industry_major.ilike(q),
                model.industry_minor.ilike(q),
                model.requirements.ilike(q),
                model.solution.ilike(q),
            )
        )

    return clauses


def agent_sql_search_cases(
    db: Session,
    payload: CaseAgentSqlSearchRequest,
    user: CaseUserContext | None = None,
) -> CaseSearchResponse:
    from app.services.case_ai_search import augment_agent_sql_search_request

    payload = augment_agent_sql_search_request(payload)
    page_size = max(payload.page_size, 1)
    office_region = user.office_region if user else None
    logger.info(
        "agent sql-search user=%s query=%r product_filter=%s keyword=%s type=%s",
        user.work_no if user else "-",
        payload.user_text,
        payload.product_filter,
        payload.keyword,
        payload.type,
    )

    if payload.type == "standard":
        base = select(SalesCase)
        clauses = _apply_agent_sql_filters(SalesCase, payload, table_name="sales_cases")
        if clauses:
            base = base.where(*clauses)
        base = _apply_sort(base, SalesCase, sort=payload.sort, office_region=office_region)

        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        page_count = max(1, (total + page_size - 1) // page_size)
        page = min(max(payload.page, 1), page_count)
        offset = (page - 1) * page_size
        rows = db.scalars(base.limit(page_size).offset(offset)).all()
        page_items = [map_sales_case_list(row) for row in rows]
    else:
        base = select(NonStandardSalesCase).where(NonStandardSalesCase.status == "active")
        clauses = _apply_agent_sql_filters(
            NonStandardSalesCase, payload, table_name="non_standard_sales_cases"
        )
        if clauses:
            base = base.where(*clauses)
        base = _apply_sort(base, NonStandardSalesCase, sort=payload.sort, office_region=office_region)

        total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        page_count = max(1, (total + page_size - 1) // page_size)
        page = min(max(payload.page, 1), page_count)
        offset = (page - 1) * page_size
        rows = db.scalars(base.limit(page_size).offset(offset)).all()
        page_items = [map_non_standard_case_list(row) for row in rows]

    type_label = "标准案例" if payload.type == "standard" else "非标准案例"
    action_text = "点击卡片查看详情。" if payload.type == "standard" else "仅展示信息，无详情入口。"
    logger.info(
        "agent sql-search done query=%r total=%s page=%s",
        payload.user_text,
        total,
        page,
    )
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
            "agentReasoning": payload.reasoning,
            "userText": payload.user_text,
        },
    )
