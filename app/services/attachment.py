"""案例 PDF 附件读取。"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import SalesCase
from app.services.attachment_migration import resolve_display_attachment_key
from app.services.case_mapper import decode_public_id, parse_raw_json
from app.services.oss_client import fetch_oss_bytes


class AttachmentNotFoundError(Exception):
    pass


def _resolve_attachment_key(row: SalesCase) -> str | None:
    raw = parse_raw_json(row.raw_json)
    display = resolve_display_attachment_key(row, raw)
    if display:
        return display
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
    attachment = db.execute(
        text(
            "SELECT oss_path, file_data, mime_type FROM case_attachments "
            "WHERE attachment_key = :key LIMIT 1"
        ),
        {"key": att_key},
    ).first()
    if not attachment:
        raise AttachmentNotFoundError("配套 PDF 不存在")

    mime = attachment.mime_type or "application/pdf"
    file_data: bytes | None = None
    if attachment.oss_path:
        try:
            file_data = fetch_oss_bytes(attachment.oss_path)
        except Exception:
            file_data = None
    if not file_data and attachment.file_data:
        file_data = bytes(attachment.file_data)
    if not file_data:
        raise AttachmentNotFoundError("配套 PDF 不存在")
    ext = "pdf"
    if mime and mime != "application/pdf":
        if "presentation" in mime or mime.endswith("pptx"):
            ext = "pptx"
        elif "word" in mime or mime.endswith("docx"):
            ext = "docx"
    filename = f"{row.customer_name}.{ext}"
    return bytes(file_data), filename, mime


def get_case_attachment(db: Session, public_id: int) -> tuple[bytes, str, str]:
    case_type, db_id = decode_public_id(public_id)
    if case_type != "standard":
        raise AttachmentNotFoundError("非标准案例暂无配套 PDF")
    return get_standard_case_attachment(db, db_id)
