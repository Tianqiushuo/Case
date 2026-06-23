"""案例 API 接入基座 Flask：进程内挂载 FastAPI，无需独立 dw_api 服务。

浏览器 /sf/api/cases → 网关 strip /sf → Flask /api/cases → ASGI 直调 dw_api（同进程）。
"""
from __future__ import annotations

import logging
import sys
from functools import lru_cache
from pathlib import Path

import httpx
from flask import Blueprint, Response, request

logger = logging.getLogger(__name__)

cases_proxy_bp = Blueprint("cases_proxy", __name__)

_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)

_PROXY_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"]

_DW_API_ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def _embedded_client() -> httpx.Client:
    """加载 dw_api FastAPI。基座入口模块也叫 app，需临时让出 app 包名。"""
    dw_root = str(_DW_API_ROOT)
    flask_app_mod = sys.modules.get("app")
    saved_path = list(sys.path)

    try:
        if flask_app_mod is not None:
            sys.modules.pop("app", None)
        if dw_root not in sys.path:
            sys.path.insert(0, dw_root)
        from app.main import app as fastapi_app
    finally:
        if flask_app_mod is not None:
            sys.modules["app"] = flask_app_mod
        sys.path[:] = saved_path

    transport = httpx.ASGITransport(app=fastapi_app)
    return httpx.Client(transport=transport, base_url="http://dw-case.embedded")


def _proxy_embedded() -> Response:
    path = request.path
    query = request.query_string.decode() if request.query_string else ""
    url = f"{path}?{query}" if query else path
    headers = {
        key: value
        for key, value in request.headers
        if key.lower() not in _HOP_HEADERS
    }
    body = request.get_data()
    try:
        upstream = _embedded_client().request(
            request.method,
            url,
            headers=headers,
            content=body if body else None,
        )
    except Exception as exc:
        logger.exception("案例 API 进程内调用失败 path=%s", path)
        return Response(
            f'{{"detail":"案例 API 异常: {exc}"}}',
            status=500,
            mimetype="application/json",
        )

    resp_headers = [
        (key, value)
        for key, value in upstream.headers.items()
        if key.lower() not in _HOP_HEADERS
    ]
    return Response(upstream.content, status=upstream.status_code, headers=resp_headers)


@cases_proxy_bp.route("/api/cases", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/cases/<path:subpath>", methods=_PROXY_METHODS)
def proxy_cases(subpath: str) -> Response:
    return _proxy_embedded()


@cases_proxy_bp.route("/api/taxonomy", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/taxonomy/<path:subpath>", methods=_PROXY_METHODS)
def proxy_taxonomy(subpath: str) -> Response:
    return _proxy_embedded()


@cases_proxy_bp.route("/api/sync", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/sync/<path:subpath>", methods=_PROXY_METHODS)
def proxy_sync(subpath: str) -> Response:
    return _proxy_embedded()


@cases_proxy_bp.route("/api/health", methods=["GET", "HEAD"])
@cases_proxy_bp.route("/api/health/db", methods=["GET", "HEAD"])
def proxy_health() -> Response:
    return _proxy_embedded()
