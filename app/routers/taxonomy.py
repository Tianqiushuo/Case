from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.case import TaxonomyFiltersResponse
from app.services.case_search import build_taxonomy_filters

router = APIRouter(prefix="/taxonomy", tags=["taxonomy"])


@router.get("/filters", response_model=TaxonomyFiltersResponse)
def taxonomy_filters(db: Session = Depends(get_db)) -> TaxonomyFiltersResponse:
    return build_taxonomy_filters(db)
