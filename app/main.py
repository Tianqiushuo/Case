from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.config import settings
from app.db.models import NonStandardSalesCase, SalesCase
from app.db.session import SessionLocal
from app.routers import cases, sync, taxonomy
from app.schemas.case import HealthResponse

app = FastAPI(title="DW Case Search API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_PREFIX = settings.api_route_prefix.rstrip("/")

app.include_router(cases.router, prefix=API_PREFIX)
app.include_router(taxonomy.router, prefix=API_PREFIX)
app.include_router(sync.router, prefix=API_PREFIX)


@app.get(f"{API_PREFIX}/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get(f"{API_PREFIX}/health/db", response_model=HealthResponse)
def health_db() -> HealthResponse:
    db = SessionLocal()
    try:
        sales_count = db.scalar(select(func.count()).select_from(SalesCase)) or 0
        non_std_count = db.scalar(select(func.count()).select_from(NonStandardSalesCase)) or 0
        return HealthResponse(
            status="ok",
            database="connected",
            sales_cases=sales_count,
            non_standard_cases=non_std_count,
            app_env=settings.app_env,
            mysql_host=settings.mysql_host,
        )
    finally:
        db.close()


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=True)


if __name__ == "__main__":
    run()
