"""ORM 映射 — 对齐 case_archiving.sales_cases / non_standard_sales_cases。"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Integer, LargeBinary, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CaseAttachment(Base):
    __tablename__ = "case_attachments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    attachment_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(64), default="application/pdf")
    file_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    oss_path: Mapped[str | None] = mapped_column(String(512))
    storage_path: Mapped[str | None] = mapped_column(String(256))
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class SalesCase(Base):
    __tablename__ = "sales_cases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    region: Mapped[str | None] = mapped_column(String(32))
    sales_owner: Mapped[str | None] = mapped_column(String(64))
    province: Mapped[str | None] = mapped_column(String(64))
    city: Mapped[str | None] = mapped_column(String(64))
    district: Mapped[str | None] = mapped_column(String(64))
    industry_detail: Mapped[str | None] = mapped_column(String(128))
    industry_major: Mapped[str | None] = mapped_column(String(64))
    industry_minor: Mapped[str | None] = mapped_column(String(64))
    project_scene: Mapped[str | None] = mapped_column(Text)
    pain_points: Mapped[str | None] = mapped_column(Text)
    requirements: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    source_collection: Mapped[str | None] = mapped_column(String(255))
    project_time: Mapped[str | None] = mapped_column(String(64))
    total_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    device_count: Mapped[int | None] = mapped_column(Integer)
    industry_prestige: Mapped[str | None] = mapped_column(String(512))
    product_affiliation: Mapped[list | None] = mapped_column(JSON)
    attachment_key: Mapped[str | None] = mapped_column(String(128))
    case_key: Mapped[str | None] = mapped_column(String(64))
    raw_json: Mapped[dict | str] = mapped_column(JSON, nullable=False)
    review_flag: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class ProductModelCatalog(Base):
    __tablename__ = "product_model_catalog"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    product_line: Mapped[str] = mapped_column(String(64), nullable=False)
    category_l2: Mapped[str] = mapped_column(String(128), nullable=False)
    category_l3: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    model_spec: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class NonStandardSalesCase(Base):
    __tablename__ = "non_standard_sales_cases"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    adhoc_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    customer_query: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_name: Mapped[str | None] = mapped_column(String(255))
    region: Mapped[str | None] = mapped_column(String(32))
    sales_owner: Mapped[str | None] = mapped_column(String(64))
    province: Mapped[str | None] = mapped_column(String(64))
    city: Mapped[str | None] = mapped_column(String(64))
    district: Mapped[str | None] = mapped_column(String(64))
    industry_detail: Mapped[str | None] = mapped_column(String(128))
    industry_major: Mapped[str | None] = mapped_column(String(64))
    industry_minor: Mapped[str | None] = mapped_column(String(64))
    project_scene: Mapped[str | None] = mapped_column(Text)
    pain_points: Mapped[str | None] = mapped_column(Text)
    requirements: Mapped[str | None] = mapped_column(Text)
    solution: Mapped[str | None] = mapped_column(Text)
    project_time: Mapped[str | None] = mapped_column(String(64))
    total_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    device_count: Mapped[int | None] = mapped_column(Integer)
    industry_prestige: Mapped[str | None] = mapped_column(String(512))
    product_affiliation: Mapped[list | None] = mapped_column(JSON)
    order_api_source: Mapped[str] = mapped_column(String(32), default="api:sangfor_customer")
    order_raw_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    ai_raw_json: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
