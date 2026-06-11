"""案例 PDF 附件读取。"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import SalesCase
from app.services.case_mapper import decode_public_id
from app.services.oss_client import fetch_oss_bytes


class AttachmentNotFoundError(Exception):
    pass


def _resolve_attachment_key(row: SalesCase) -> str | None:
    if row.attachment_key:
        return row.attachment_key
    if row.case_key:
        return f"att:{row.case_key}"
    return None


def get_standard_case_attachment(db: Session, case_id: int) -> tuple[bytes, str, str]:
    row = db.get(SalesCase, case_id)
    att_key = _resolve_attachment_key(row) if row else None
    if not row or not att_key:
        raise AttachmentNotFoundError("该案例暂无配套 PDF")
    # 仅查 file_data/mime_type，兼容尚未执行 oss_path 迁移的库表
    attachment = db.execute(
        text(
            "SELECT file_data, mime_type FROM case_attachments WHERE attachment_key = :key LIMIT 1"
        ),
        {"key": att_key},
    ).first()
    if not attachment:
        raise AttachmentNotFoundError("配套 PDF 不存在")

    file_data = attachment.file_data
    mime = attachment.mime_type or "application/pdf"
    if not file_data:
        # oss_path 列存在时再走 OSS（迁移后）
        try:
            oss_row = db.execute(
                text("SELECT oss_path FROM case_attachments WHERE attachment_key = :key LIMIT 1"),
                {"key": att_key},
            ).first()
            if oss_row and oss_row.oss_path:
                file_data = fetch_oss_bytes(oss_row.oss_path)
        except Exception:
            pass
    if not file_data:
        raise AttachmentNotFoundError("配套 PDF 不存在")
    filename = f"{row.customer_name}.pdf"
    return bytes(file_data), filename, mime


def get_case_attachment(db: Session, public_id: int) -> tuple[bytes, str, str]:
    case_type, db_id = decode_public_id(public_id)
    if case_type != "standard":
        raise AttachmentNotFoundError("非标准案例暂无配套 PDF")
    return get_standard_case_attachment(db, db_id)
