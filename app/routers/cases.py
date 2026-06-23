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
    CaseItem,
    CaseSearchRequest,
    CaseSearchResponse,
    CaseSmartSearchRequest,
    TaxonomyFiltersResponse,
)
from app.services.attachment import AttachmentNotFoundError, get_case_attachment
from app.services.case_auth import CaseUserContext
from app.services.case_oral_search import smart_search_cases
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


@router.post("/smart-search", response_model=CaseSearchResponse)
def cases_smart_search(
    payload: CaseSmartSearchRequest,
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> CaseSearchResponse:
    """自然语言智能搜索：解析口语映射后直接返回案例列表（无对话文本）。"""
    if settings.case_auth_required and user is None:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "missing_token",
                "message": "缺少登录 token，请从统一权限平台重新进入",
                "login_url": settings.case_auth_login_url,
            },
        )
    return smart_search_cases(db, payload, user)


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
    """返回 Agent Skill 可用的筛选字段说明。"""
    taxonomy = build_taxonomy_filters(db)
    return {
        "filters": {
            "provinces": "省份列表",
            "cities": "城市列表",
            "industry": "行业关键词",
            "product": "产品大类/小类",
            "scale": taxonomy.scale_options,
            "scale_min": "设备数下限",
            "scale_max": "设备数上限",
        },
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
