from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.case import CaseItem, CaseSearchRequest, CaseSearchResponse
from app.services.attachment import AttachmentNotFoundError, get_case_attachment
from app.services.case_search import get_case_detail, search_cases

router = APIRouter(prefix="/cases", tags=["cases"])


@router.post("/search", response_model=CaseSearchResponse)
def cases_search(payload: CaseSearchRequest, db: Session = Depends(get_db)) -> CaseSearchResponse:
    return search_cases(db, payload)


@router.post("/agent/search", response_model=CaseSearchResponse)
def cases_agent_search(payload: CaseSearchRequest, db: Session = Depends(get_db)) -> CaseSearchResponse:
    """Agent Skill 专用检索入口，与 /search 等价，便于独立鉴权与审计。"""
    return search_cases(db, payload)


@router.get("/agent/schema")
def cases_agent_schema(db: Session = Depends(get_db)) -> dict:
    """返回 Agent Skill 可用的筛选字段说明。"""
    from app.services.case_search import build_taxonomy_filters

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
) -> Response:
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
def case_detail(case_id: int, db: Session = Depends(get_db)) -> CaseItem:
    item = get_case_detail(db, case_id)
    if not item:
        raise HTTPException(status_code=404, detail="案例不存在")
    return item
