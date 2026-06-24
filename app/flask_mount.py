"""案例 API 接入基座 Flask。

默认：进程内 ASGI 直调 dw_api（filebase 基座路由，无需 DW_CASE_API_BASE / K8s DNS）。
可选：设置 DW_CASE_API_BASE 时改为 HTTP 转发独立 dw-case-api 服务。
"""
from __future__ import annotations

import logging
import os
import sys
from functools import lru_cache
from pathlib import Path

import httpx
from flask import Blueprint, Response, jsonify, request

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
_DW_API_MYSQL_KEYS = frozenset(
    {"MYSQL_HOST", "MYSQL_PORT", "MYSQL_USER", "MYSQL_PASSWORD", "MYSQL_DATABASE", "APP_ENV"}
)
_DEFAULT_K8S_BASE = "http://dw-case-api.case-assistant.svc.cluster.local:8000"


def _remote_api_base() -> str:
    """仅当显式配置 DW_CASE_API_BASE 时走远程 HTTP 代理。"""
    try:
        from config import DW_CASE_API_BASE

        base = (DW_CASE_API_BASE or "").strip().rstrip("/")
    except ImportError:
        base = os.environ.get("DW_CASE_API_BASE", "").strip().rstrip("/")
    return base


def _remote_timeout() -> float:
    try:
        from config import DW_CASE_HTTP_TIMEOUT

        return float(DW_CASE_HTTP_TIMEOUT)
    except ImportError:
        return float(os.environ.get("DW_CASE_HTTP_TIMEOUT", "120"))


def _use_remote_proxy() -> bool:
    """默认进程内 ASGI；仅 DW_CASE_USE_REMOTE=1 且配置了 DW_CASE_API_BASE 时走 HTTP 转发。"""
    flag = os.environ.get("DW_CASE_USE_REMOTE", "").strip().lower()
    if flag not in ("1", "true", "yes"):
        return False
    return bool(_remote_api_base())


def _apply_dw_api_mysql_env() -> None:
    """进程内模式：为 dw_api 注入 case_archiving 库配置，不改动 Flask config 模块已加载的 sdkb 常量。"""
    profile_name = os.environ.get("DW_CASE_EMBEDDED_ENV") or os.environ.get("APP_ENV", "production")
    profile = _DW_API_ROOT / "deploy" / "env" / f"{profile_name}.env"
    if not profile.is_file():
        profile = _DW_API_ROOT / "deploy" / "env" / "production.env"
    if not profile.is_file():
        logger.warning("dw_api 环境文件缺失: %s", profile)
        return
    from dotenv import dotenv_values

    for key, value in dotenv_values(profile).items():
        if key in _DW_API_MYSQL_KEYS and value not in (None, ""):
            os.environ[key] = str(value)
    logger.info("cases_proxy 进程内模式使用 dw_api 配置: %s", profile.name)


@lru_cache(maxsize=1)
def _embedded_client():
    """同进程加载 dw_api FastAPI（基座入口也叫 app，需临时让出包名）。"""
    _apply_dw_api_mysql_env()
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

    from starlette.testclient import TestClient

    logger.info("cases_proxy 进程内 ASGI 已加载 dw_api (TestClient)")
    return TestClient(fastapi_app)


def _request_headers() -> dict[str, str]:
    return {
        key: value
        for key, value in request.headers
        if key.lower() not in _HOP_HEADERS
    }


def _request_url() -> str:
    path = request.path
    if request.query_string:
        return f"{path}?{request.query_string.decode()}"
    return path


def _to_flask_response(upstream: httpx.Response) -> Response:
    resp_headers = [
        (key, value)
        for key, value in upstream.headers.items()
        if key.lower() not in _HOP_HEADERS
    ]
    return Response(upstream.content, status=upstream.status_code, headers=resp_headers)


def _proxy_embedded() -> Response:
    url = _request_url()
    body = request.get_data()
    try:
        upstream = _embedded_client().request(
            request.method,
            url,
            headers=_request_headers(),
            content=body if body else None,
        )
    except Exception as exc:
        logger.exception("案例 API 进程内调用失败 path=%s", request.path)
        return Response(
            f'{{"detail":"案例 API 异常: {exc}","mode":"embedded"}}',
            status=500,
            mimetype="application/json",
        )
    return _to_flask_response(upstream)


def _proxy_remote() -> Response:
    base = _remote_api_base()
    timeout = _remote_timeout()
    url = f"{base}{_request_url()}"
    body = request.get_data()
    try:
        with httpx.Client(timeout=timeout) as client:
            upstream = client.request(
                request.method,
                url,
                headers=_request_headers(),
                content=body if body else None,
            )
    except httpx.RequestError as exc:
        logger.exception("案例 API 远程转发失败 base=%s path=%s", base, request.path)
        return Response(
            f'{{"detail":"案例 API 不可用: {exc}","dw_case_api_base":"{base}","mode":"remote"}}',
            status=502,
            mimetype="application/json",
        )
    return _to_flask_response(upstream)


def _proxy() -> Response:
    return _proxy_remote() if _use_remote_proxy() else _proxy_embedded()


@cases_proxy_bp.route("/api/health/cases-proxy", methods=["GET", "HEAD"])
def cases_proxy_health() -> Response:
    if _use_remote_proxy():
        return jsonify(
            {
                "status": "ok",
                "cases_proxy": "mounted",
                "mode": "remote",
                "dw_case_api_base": _remote_api_base(),
                "timeout": _remote_timeout(),
            }
        )
    return jsonify(
        {
            "status": "ok",
            "cases_proxy": "mounted",
            "mode": "embedded",
            "dw_api_profile": os.environ.get("DW_CASE_EMBEDDED_ENV")
            or os.environ.get("APP_ENV", "production"),
        }
    )


@cases_proxy_bp.route("/api/cases", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/cases/<path:subpath>", methods=_PROXY_METHODS)
def proxy_cases(subpath: str) -> Response:
    return _proxy()


@cases_proxy_bp.route("/api/taxonomy", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/taxonomy/<path:subpath>", methods=_PROXY_METHODS)
def proxy_taxonomy(subpath: str) -> Response:
    return _proxy()


@cases_proxy_bp.route("/api/sync", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/sync/<path:subpath>", methods=_PROXY_METHODS)
def proxy_sync(subpath: str) -> Response:
    return _proxy()


@cases_proxy_bp.route("/api/health", methods=["GET", "HEAD"])
@cases_proxy_bp.route("/api/health/db", methods=["GET", "HEAD"])
def proxy_health() -> Response:
    return _proxy()


def post_embedded_case_api(path: str, payload: dict, headers: dict | None = None):
    """进程内调用 dw_api（供 agent case-search 回退 sql-search 使用）。"""
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    return _embedded_client().post(path, headers=hdrs, json=payload)
