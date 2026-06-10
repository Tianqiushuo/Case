"""案例 PDF 附件读取。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import CaseAttachment, NonStandardSalesCase, SalesCase
from app.services.case_mapper import decode_public_id


class AttachmentNotFoundError(Exception):
    pass


def get_standard_case_attachment(db: Session, case_id: int) -> tuple[bytes, str, str]:
    row = db.get(SalesCase, case_id)
    if not row or not row.attachment_key:
        raise AttachmentNotFoundError("该案例暂无配套 PDF")
    attachment = db.scalar(
        select(CaseAttachment).where(CaseAttachment.attachment_key == row.attachment_key)
    )
    if not attachment or not attachment.file_data:
        raise AttachmentNotFoundError("配套 PDF 不存在")
    file_data = bytes(attachment.file_data)
    filename = f"{row.customer_name}.pdf"
    mime = attachment.mime_type or "application/pdf"
    return file_data, filename, mime


def get_case_attachment(db: Session, public_id: int) -> tuple[bytes, str, str]:
    case_type, db_id = decode_public_id(public_id)
    if case_type != "standard":
        raise AttachmentNotFoundError("非标准案例暂无配套 PDF")
    return get_standard_case_attachment(db, db_id)
