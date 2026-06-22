"""案例助手 SSO token：AES-128-CBC 解密与有效期校验。"""
from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import unquote

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.padding import PKCS7

from app.config import settings
from app.services.office_region import normalize_office_to_region


class CaseAuthError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class CaseUserContext:
    user_code: str
    user_name: str
    work_no: str
    office_name: str
    office_region: str | None
    issued_at: datetime


def _decode_token_blob(token: str) -> bytes:
    text = unquote((token or "").strip())
    if not text:
        raise CaseAuthError("missing_token", "缺少登录 token")
    # 兼容 URL 中 + 被解析为空格
    text = text.replace(" ", "+")
    pad = (-len(text)) % 4
    if pad:
        text += "=" * pad
    try:
        return base64.b64decode(text)
    except (binascii.Error, ValueError) as exc:
        raise CaseAuthError("invalid_token", "token 格式无效") from exc


def _decrypt_aes_cbc(ciphertext: bytes, key: bytes, iv: bytes) -> bytes:
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()
    unpadder = PKCS7(128).unpadder()
    try:
        return unpadder.update(padded) + unpadder.finalize()
    except ValueError as exc:
        raise CaseAuthError("tampered_token", "token 校验失败（可能被篡改）") from exc


def _parse_issued_at(payload: dict[str, Any]) -> datetime:
    raw = (payload.get("time") or payload.get("expireTime") or "").strip()
    if not raw:
        raise CaseAuthError("invalid_token", "token 缺少签发时间")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise CaseAuthError("invalid_token", "token 时间格式无效")


def parse_case_token(token: str) -> CaseUserContext:
    key = settings.case_auth_aes_key.encode("utf-8")
    iv = settings.case_auth_aes_iv.encode("utf-8")
    if len(key) != 16 or len(iv) != 16:
        raise CaseAuthError("server_misconfig", "鉴权密钥配置错误")

    blob = _decode_token_blob(token)
    try:
        plain = _decrypt_aes_cbc(blob, key, iv)
    except CaseAuthError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise CaseAuthError("tampered_token", "token 解密失败") from exc

    try:
        text = plain.decode("utf-8").strip().strip("\x00")
        payload = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CaseAuthError("tampered_token", "token 内容无效") from exc

    if not isinstance(payload, dict):
        raise CaseAuthError("invalid_token", "token 载荷无效")

    issued_at = _parse_issued_at(payload)
    ttl = max(int(settings.case_auth_token_ttl_seconds), 60)
    if datetime.now() - issued_at > timedelta(seconds=ttl):
        raise CaseAuthError("expired_token", "登录已过期，请重新从统一权限平台进入")

    user_code = str(payload.get("userCode") or payload.get("workNo") or "").strip()
    if not user_code:
        raise CaseAuthError("invalid_token", "token 缺少用户标识")

    office_name = str(
        payload.get("AreaName") or payload.get("officename") or payload.get("officeName") or ""
    ).strip()
    office_region = normalize_office_to_region(office_name)

    return CaseUserContext(
        user_code=user_code,
        user_name=str(payload.get("userName") or "").strip(),
        work_no=str(payload.get("workNo") or user_code).strip(),
        office_name=office_name,
        office_region=office_region,
        issued_at=issued_at,
    )
