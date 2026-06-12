from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException

from app.config import settings
from app.schemas.sync import (
    ApplyDdlRequest,
    ApplyDdlResponse,
    SchemaCheckRequest,
    SchemaCheckResponse,
    SyncDataRequest,
    SyncDataResponse,
    TableSchemaIssue,
    TableSyncResult,
)
from app.services import db_sync

router = APIRouter(prefix="/sync", tags=["sync"])


def _require_sync_token(x_sync_token: str | None) -> None:
    if settings.sync_api_token and x_sync_token != settings.sync_api_token:
        raise HTTPException(status_code=401, detail="invalid sync token")


@router.post("/schema-check", response_model=SchemaCheckResponse)
def schema_check(
    payload: SchemaCheckRequest,
    x_sync_token: str | None = Header(default=None),
) -> SchemaCheckResponse:
    """全表全字段探测远程库结构（SELECT 全部列 LIMIT 1）。"""
    _require_sync_token(x_sync_token)
    if not settings.remote_mysql_host:
        raise HTTPException(status_code=400, detail="REMOTE_MYSQL_HOST 未配置")

    result = db_sync.check_schema(use_tunnel=payload.use_tunnel)
    return SchemaCheckResponse(
        ok=result["ok"],
        remote_reachable=result["remote_reachable"],
        missing_tables=result["missing_tables"],
        tables=[TableSchemaIssue(**item) for item in result["tables"]],
        ddl_files_suggested=result["ddl_files_suggested"],
        message=result["message"],
    )


@router.post("/apply-ddl", response_model=ApplyDdlResponse)
def apply_ddl(
    payload: ApplyDdlRequest,
    x_sync_token: str | None = Header(default=None),
) -> ApplyDdlResponse:
    """按序补全远程 DDL（缺表/缺列时执行）。"""
    _require_sync_token(x_sync_token)
    if not settings.remote_mysql_host:
        raise HTTPException(status_code=400, detail="REMOTE_MYSQL_HOST 未配置")

    result = db_sync.apply_ddl(use_tunnel=payload.use_tunnel, files=payload.files)
    return ApplyDdlResponse(**result)


@router.post("/data", response_model=SyncDataResponse)
def sync_data(
    payload: SyncDataRequest,
    x_sync_token: str | None = Header(default=None),
) -> SyncDataResponse:
    """分批 upsert 同步本地数据到远程库。"""
    _require_sync_token(x_sync_token)
    if not settings.remote_mysql_host:
        raise HTTPException(status_code=400, detail="REMOTE_MYSQL_HOST 未配置")

    result = db_sync.sync_data(
        use_tunnel=payload.use_tunnel,
        tables=payload.tables,
        batch_size=payload.batch_size,
        truncate_remote=payload.truncate_remote,
    )
    return SyncDataResponse(
        ok=result["ok"],
        tables=[TableSyncResult(**item) for item in result["tables"]],
        total_rows=result["total_rows"],
        message=result["message"],
    )
