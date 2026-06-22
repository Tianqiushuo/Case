from __future__ import annotations

from fastapi import Header, HTTPException, Query, Request

from app.config import settings
from app.services.case_auth import CaseAuthError, CaseUserContext, parse_case_token


def _extract_raw_token(
    request: Request,
    header_token: str | None,
    query_token: str | None,
) -> str | None:
    token = (header_token or "").strip() or (query_token or "").strip()
    if token:
        return token
    auth = (request.headers.get("Authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def get_optional_case_user(
    request: Request,
    x_case_token: str | None = Header(default=None, alias="X-Case-Token"),
    token: str | None = Query(default=None),
) -> CaseUserContext | None:
    raw = _extract_raw_token(request, x_case_token, token)
    if not raw:
        return None
    try:
        return parse_case_token(raw)
    except CaseAuthError as exc:
        if settings.case_auth_required:
            raise HTTPException(status_code=401, detail={"code": exc.code, "message": exc.message}) from exc
        return None


def require_case_user(
    request: Request,
    x_case_token: str | None = Header(default=None, alias="X-Case-Token"),
    token: str | None = Query(default=None),
) -> CaseUserContext:
    ctx = get_optional_case_user(request, x_case_token, token)
    if ctx is not None:
        return ctx
    raise HTTPException(
        status_code=401,
        detail={
            "code": "missing_token",
            "message": "缺少登录 token，请从统一权限平台重新进入",
        },
    )
