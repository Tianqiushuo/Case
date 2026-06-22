from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.db.session import get_db
from app.dependencies.case_auth import get_optional_case_user
from app.schemas.case import TaxonomyFiltersResponse
from app.services.case_auth import CaseUserContext
from app.services.case_search import build_taxonomy_filters

router = APIRouter(prefix="/taxonomy", tags=["taxonomy"])


@router.get("/filters", response_model=TaxonomyFiltersResponse)
def taxonomy_filters(
    db: Session = Depends(get_db),
    user: CaseUserContext | None = Depends(get_optional_case_user),
) -> TaxonomyFiltersResponse:
    if settings.case_auth_required and user is None:
        raise HTTPException(status_code=401, detail="未授权访问筛选项")
    return build_taxonomy_filters(db)
