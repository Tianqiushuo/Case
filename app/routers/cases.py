from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.dependencies.case_auth import get_optional_case_user, require_case_user
from app.schemas.case import (
    CaseAuthSessionResponse,
    CaseAgentSqlSearchRequest,
    CaseItem,
    CaseSearchRequest,
    CaseSearchResponse,
    CaseSmartSearchRequest,
    TaxonomyFiltersResponse,
)
from app.services.attachment import AttachmentNotFoundError, get_case_attachment
from app.services.case_auth import CaseUserContext
from app.services.case_agent_sql_search import agent_sql_search_cases
from app.services.case_ai_search import smart_search_cases as ai_smart_search_cases
from app.services.case_oral_search import smart_search_cases as oral_smart_search_cases
from app.services.case_search import build_taxonomy_filters, get_case_detail, search_cases

router = APIRouter(prefix="/cases", tags=["cases"])


@router.get("/auth/config")
def case_auth_config() -> dict:
    return {
        "required": settings.case_auth_required,
        "login_url": settings.case_auth_login_url,
    }


@router.get("/auth/session", response_model=CaseAuthSessionResponse)
def case_auth_session(user: CaseUserContext = Depends(require_case_user)) -> CaseAuthSessionResponse:
    return CaseAuthSessionResponse(
        user_code=user.user_code,
        user_name=user.user_name,
        work_no=user.work_no,
        office_name=user.office_name,
        office_region=user.office_region,
        issued_at=user.issued_at.isoformat(sep=" ", timespec="seconds"),
    )


@router.post("/search", response_model=CaseSearchResponse)
def cases_search(
    payload: CaseSearchRequest,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseSearchResponse:
    if settings.case_auth_required and user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "missing_token",
                "message": "缺少登录 token，请从统一权限平台重新进入",
                "login_url": settings.case_auth_login_url,
            },
        )
    return search_cases(db, payload, user)


@router.post("/agent/search", response_model=CaseSearchResponse)
def cases_agent_search(
    payload: CaseSearchRequest,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseSearchResponse:
    """Agent Skill 专用检索入口，与 /search 等价，便于独立鉴权与审计。"""
    return search_cases(db, payload, user)


@router.post("/agent/sql-search", response_model=CaseSearchResponse)
def cases_agent_sql_search(
    payload: CaseAgentSqlSearchRequest,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseSearchResponse:
    """Agent Skill 专用：接收 LLM 填槽后的 SQL 参数，服务端参数化查询后返回案例列表。"""
    return agent_sql_search_cases(db, payload, user)


@router.post("/smart-search", response_model=CaseSearchResponse)
def cases_smart_search(
    payload: CaseSmartSearchRequest,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseSearchResponse:
    """自然语言智能搜索（兼容入口）。

    - 页面智能搜索应走广场 Agent → /agent/sql-search，不依赖本接口。
    - 已配置 CASE_AI_API_KEY 时：LLM 填槽 + SQL 检索。
    - 未配置时：回退 oral-mappings 规则检索（避免 503）。
    """
    if settings.case_auth_required and user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "missing_token",
                "message": "缺少登录 token，请从统一权限平台重新进入",
                "login_url": settings.case_auth_login_url,
            },
        )
    search_fn = ai_smart_search_cases if settings.case_ai_configured else oral_smart_search_cases
    return search_fn(db, payload, user)


@router.get("/taxonomy/filters", response_model=TaxonomyFiltersResponse)
def cases_taxonomy_filters(
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> TaxonomyFiltersResponse:
    """筛选项（挂在 /cases 下，与前端 /sf/api/cases/taxonomy/filters 一致）。"""
    if settings.case_auth_required and user is None:
        raise HTTPException(status_code=401, detail="未授权访问筛选项")
    return build_taxonomy_filters(db)


@router.get("/agent/schema")
def cases_agent_schema(db: Session = Depends(get_db)) -> dict:
    """返回 Agent Skill 可用的 SQL 填槽字段说明（对齐 sql/case_query_ai_search.sql）。"""
    taxonomy = build_taxonomy_filters(db)
    return {
        "endpoint": "POST /api/cases/agent/sql-search",
        "sql_template": "sql/case_query_ai_search.sql",
        "slots": {
            "province_core": "省份（仅匹配 province 列）",
            "city_like": "城市模糊匹配",
            "industry_like": "行业关键词（major/minor/detail LIKE）",
            "industry_major_in": "行业大类精确匹配列表，如教育→['普教','高教']",
            "product_filter": "产品大类/小类（product_affiliation JSON + 方案/需求正文）",
            "solution_like": "方案介绍正文关键词",
            "requirements_like": "客户需求正文关键词",
            "device_min": "设备数下限",
            "device_max": "设备数上限",
            "scale_bucket": "规模档位",
            "prestige_l2": "知名度 L2（如 985、世界500强）",
            "prestige_domain": "知名度领域（如 教育）",
            "customer_like": "客户名模糊匹配",
            "keyword": "全文关键词（客户名/场景/需求/方案，不含行业列）",
        },
        "rules": [
            "教育行业/教育案例 → industry_major_in=['普教','高教']，keyword 留空",
            "产品词（如核心交换机）→ product_filter 或 solution_like",
            "禁止提交原始 SQL 字符串，仅提交 JSON 填槽",
        ],
        "scale_options": taxonomy.scale_options,
        "sort": ["综合排序", "按照规模排序"],
        "type": ["standard", "nonstandard"],
    }


@router.get("/{case_id}/attachment/pdf")
def case_attachment_pdf(
    case_id: int,
    disposition: str = Query("inline", pattern="^(inline|attachment)$"),
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> Response:
    if settings.case_auth_required and user is None:
        raise HTTPException(status_code=401, detail="未授权访问附件")
    try:
        file_data, filename, mime_type = get_case_attachment(db, case_id)
    except AttachmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    encoded_name = quote(filename)
    content_disposition = (
        f'inline; filename="{encoded_name}"; filename*=UTF-8\'\'{encoded_name}'
        if disposition == "inline"
        else f'attachment; filename="{encoded_name}"; filename*=UTF-8\'\'{encoded_name}'
    )
    return Response(
        content=file_data,
        media_type=mime_type,
        headers={"Content-Disposition": content_disposition},
    )


@router.get("/{case_id}", response_model=CaseItem)
def case_detail(
    case_id: int,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseItem:
    if settings.case_auth_required and user is None:
        raise HTTPException(status_code=401, detail="未授权访问案例详情")
    item = get_case_detail(db, case_id)
    if not item:
        raise HTTPException(status_code=404, detail="案例不存在")
    return item
