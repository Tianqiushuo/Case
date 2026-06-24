"""案例 API 接入基座 Flask：转发至 K8s 流水线部署的 dw-case-api。

浏览器 /sf/api/cases → 网关 strip /sf → Flask /api/cases → dw-case-api（case-assistant 命名空间）
"""
from __future__ import annotations

import logging
import os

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

# K8s 案例助手 Service（与流水线 deploy/k8s 一致）；本地 Flask 调试可设 DW_CASE_API_BASE=http://127.0.0.1:8001
_DEFAULT_K8S_BASE = "http://dw-case-api.case-assistant.svc.cluster.local:8000"


def _case_api_base() -> str:
    try:
        from config import DW_CASE_API_BASE, DW_CASE_HTTP_TIMEOUT  # noqa: F401

        return DW_CASE_API_BASE.rstrip("/"), float(DW_CASE_HTTP_TIMEOUT)
    except ImportError:
        base = os.environ.get("DW_CASE_API_BASE", _DEFAULT_K8S_BASE).strip().rstrip("/")
        timeout = float(os.environ.get("DW_CASE_HTTP_TIMEOUT", "120"))
        return base, timeout


def _proxy_remote() -> Response:
    base, timeout = _case_api_base()
    path = request.path
    url = f"{base}{path}"
    if request.query_string:
        url = f"{url}?{request.query_string.decode()}"

    headers = {
        key: value
        for key, value in request.headers
        if key.lower() not in _HOP_HEADERS
    }
    body = request.get_data()

    try:
        with httpx.Client(timeout=timeout) as client:
            upstream = client.request(
                request.method,
                url,
                headers=headers,
                content=body if body else None,
            )
    except httpx.RequestError as exc:
        logger.exception("案例 API 转发失败 base=%s path=%s", base, path)
        return Response(
            f'{{"detail":"案例 API 不可用: {exc}","dw_case_api_base":"{base}"}}',
            status=502,
            mimetype="application/json",
        )

    resp_headers = [
        (key, value)
        for key, value in upstream.headers.items()
        if key.lower() not in _HOP_HEADERS
    ]
    return Response(upstream.content, status=upstream.status_code, headers=resp_headers)


@cases_proxy_bp.route("/api/health/cases-proxy", methods=["GET", "HEAD"])
def cases_proxy_health() -> Response:
    """基座自检：cases_proxy 已挂载及转发目标（不探测上游）。"""
    base, timeout = _case_api_base()
    return jsonify(
        {
            "status": "ok",
            "cases_proxy": "mounted",
            "dw_case_api_base": base,
            "timeout": timeout,
        }
    )


@cases_proxy_bp.route("/api/cases", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/cases/<path:subpath>", methods=_PROXY_METHODS)
def proxy_cases(subpath: str) -> Response:
    return _proxy_remote()


@cases_proxy_bp.route("/api/taxonomy", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/taxonomy/<path:subpath>", methods=_PROXY_METHODS)
def proxy_taxonomy(subpath: str) -> Response:
    return _proxy_remote()


@cases_proxy_bp.route("/api/sync", methods=_PROXY_METHODS, defaults={"subpath": ""})
@cases_proxy_bp.route("/api/sync/<path:subpath>", methods=_PROXY_METHODS)
def proxy_sync(subpath: str) -> Response:
    return _proxy_remote()


@cases_proxy_bp.route("/api/health", methods=["GET", "HEAD"])
@cases_proxy_bp.route("/api/health/db", methods=["GET", "HEAD"])
def proxy_health() -> Response:
    return _proxy_remote()
