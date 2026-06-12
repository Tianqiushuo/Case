from __future__ import annotations

from pydantic import BaseModel, Field


class SchemaCheckRequest(BaseModel):
    use_tunnel: bool = True


class TableSchemaIssue(BaseModel):
    table: str
    ok: bool
    error: str | None = None
    missing_columns: list[str] = Field(default_factory=list)


class SchemaCheckResponse(BaseModel):
    ok: bool
    remote_reachable: bool
    missing_tables: list[str] = Field(default_factory=list)
    tables: list[TableSchemaIssue] = Field(default_factory=list)
    ddl_files_suggested: list[str] = Field(default_factory=list)
    message: str = ""


class ApplyDdlRequest(BaseModel):
    use_tunnel: bool = True
    files: list[str] | None = None


class ApplyDdlResponse(BaseModel):
    ok: bool
    applied: list[str] = Field(default_factory=list)
    skipped: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class SyncDataRequest(BaseModel):
    use_tunnel: bool = True
    tables: list[str] | None = None
    batch_size: int | None = None
    truncate_remote: bool = False


class TableSyncResult(BaseModel):
    table: str
    rows_synced: int
    batches: int
    ok: bool
    error: str | None = None


class SyncDataResponse(BaseModel):
    ok: bool
    tables: list[TableSyncResult] = Field(default_factory=list)
    total_rows: int = 0
    message: str = ""
