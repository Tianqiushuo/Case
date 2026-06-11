"""公司内网 OSS 上传与拉取 — 对接 itgw MinIO 上传网关。"""
from __future__ import annotations

import logging
import secrets
import string
from datetime import datetime

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_NAME_POOL = string.ascii_letters + string.digits


def to_public_url(url: str) -> str:
    """接口返回内网 itminio 域名，落库/对外使用 atrust 公网域名。"""
    host = settings.oss_internal_host
    if not url or not host or host not in url:
        return url
    path = url[url.find(host) + len(host) :]
    return settings.oss_public_base.rstrip("/") + path


def to_internal_url(url: str) -> str:
    """API 服务端拉取时，将 atrust 公网 URL 换回内网域名。"""
    public = settings.oss_public_base.rstrip("/")
    host = settings.oss_internal_host
    if not url or not public or public not in url:
        return url
    path = url[url.find(public) + len(public) :]
    return f"http://{host}{path}"


def random_filename(filename: str) -> str:
    """与 oss_upload.py 一致：6 位字母数字 + 原扩展名。"""
    stem, dot, ext = filename.rpartition(".")
    if not dot:
        stem, ext = filename, "pdf"
    random_stem = "".join(secrets.choice(_NAME_POOL) for _ in range(6))
    return f"{random_stem}.{ext}" if ext else random_stem


def upload_pdf_bytes(
    content: bytes,
    filename: str,
    *,
    folder_prefix: str | None = None,
    randomize_name: bool = True,
) -> tuple[str, str]:
    """上传 PDF 到 OSS，返回 (oss_path 公网URL, storage_path 目录/key)。"""
    if not settings.oss_upload_url:
        raise ValueError("OSS_UPLOAD_URL 未配置")

    upload_name = random_filename(filename) if randomize_name else filename
    folder = folder_prefix or settings.oss_folder_prefix
    folder_path = f"{folder}/{datetime.now():%Y%m%d}/"

    data = {
        "bucketName": settings.oss_bucket_name,
        "folderName": folder_path,
        "fileName": upload_name,
    }
    files = {"file": (upload_name, content, "application/octet-stream")}

    with httpx.Client(timeout=600.0) as client:
        response = client.post(settings.oss_upload_url, data=data, files=files)
        response.raise_for_status()
        payload = response.json()

    raw_url = payload.get("url") or payload.get("fileUrl") or ""
    if not raw_url:
        raise ValueError(f"OSS 上传响应缺少 url: {payload}")

    oss_path = to_public_url(raw_url)
    storage_path = f"{folder_path}{upload_name}"
    logger.info("OSS uploaded %s -> %s", storage_path, oss_path)
    return oss_path, storage_path


def fetch_oss_bytes(oss_path: str) -> bytes:
    """从 OSS 拉取文件（服务端走内网域名）。"""
    url = to_internal_url(oss_path)
    with httpx.Client(timeout=120.0, follow_redirects=True) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.content
