from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


CaseType = Literal["standard", "nonstandard"]
SortOption = Literal["综合排序", "按照规模排序"]


class SortReference(BaseModel):
    lat: float
    lng: float


class SearchFilters(BaseModel):
    provinces: list[str] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list)
    office_regions: list[str] = Field(default_factory=list)
    industry: list[str] = Field(default_factory=list)
    product: list[str] = Field(default_factory=list)
    scale: list[str] = Field(default_factory=list)
    scale_min: int | None = None
    scale_max: int | None = None
    customer_name: str = ""


class CaseSearchRequest(BaseModel):
    query: str = ""
    query_active: bool = False
    type: CaseType = "standard"
    filters: SearchFilters = Field(default_factory=SearchFilters)
    sort: SortOption = "综合排序"
    page: int = 1
    page_size: int = 10
    sort_reference: SortReference | None = None


class CaseSmartSearchRequest(BaseModel):
    """自然语言智能搜索：服务端经 LLM 填槽后返回案例卡片列表。"""

    query: str
    type: CaseType = "standard"
    sort: SortOption = "综合排序"
    page: int = 1
    page_size: int = 10
    sort_reference: SortReference | None = None


class CaseAgentSqlSearchRequest(BaseModel):
    """Agent Skill 专用：LLM 填槽后由服务端参数化执行（对齐 sql/case_query_ai_search.sql）。"""

    user_text: str = ""
    reasoning: str = ""

    province_core: str | None = None
    city_like: str | None = None
    industry_like: str | None = None
    industry_major_in: list[str] = Field(default_factory=list)
    product_filter: str | None = None
    solution_like: str | None = None
    requirements_like: str | None = None
    device_min: int | None = None
    device_max: int | None = None
    scale_bucket: str | None = None
    prestige_l2: str | None = None
    prestige_domain: str | None = None
    customer_like: str | None = None
    keyword: str | None = None

    type: CaseType = "standard"
    sort: SortOption = "综合排序"
    page: int = 1
    page_size: int = 10
    sort_reference: SortReference | None = None

    @field_validator("industry_major_in", mode="before")
    @classmethod
    def coerce_industry_major_in(cls, value: object) -> list[str]:
        education_aliases = {"教育", "教育行业", "学校", "校园"}

        def expand_major(text: str) -> list[str]:
            label = text.strip()
            if not label:
                return []
            if label in education_aliases or label.endswith("教育"):
                return ["普教", "高教"]
            return [label]

        if value is None or value == "":
            return []
        if isinstance(value, str):
            return expand_major(value)
        if isinstance(value, list):
            merged: list[str] = []
            seen: set[str] = set()
            for item in value:
                if item is None:
                    continue
                for major in expand_major(str(item)):
                    if major not in seen:
                        seen.add(major)
                        merged.append(major)
            return merged
        return []


class ProductAffiliationEntry(BaseModel):
    major: str = ""
    minor: str = ""


class CaseDetailSection(BaseModel):
    title: str
    content: str
    module_class: Literal["intro", "need", "solution", "effect"]


class CaseItem(BaseModel):
    id: int
    name: str
    type: CaseType
    province: str
    city: str
    industry: str
    product: str
    scale_number: int
    scale: str
    scale_display: str
    fame: str
    image_ready: bool
    summary: str
    value: str = ""
    tags: list[str] = Field(default_factory=list)
    source: str = ""
    updated_at: str = ""
    project_background: str | None = None
    requirements: str | None = None
    solution: str | None = None
    image_path: str | None = None
    product_affiliation: list[ProductAffiliationEntry] = Field(default_factory=list)
    region: str = ""
    project_time: str = ""
    sales_owner: str = ""
    detail_sections: list[CaseDetailSection] | None = None


class CaseSearchResponse(BaseModel):
    items: list[CaseItem]
    total: int
    page: int
    page_size: int
    page_count: int
    meta: dict[str, str]


class TreeNode(BaseModel):
    label: str
    children: list[TreeNode | str] = Field(default_factory=list)


class TaxonomyFiltersResponse(BaseModel):
    areas: dict[str, list[str]]
    industries: list[TreeNode | str]
    products: list[TreeNode | str]
    scale_options: list[str]


class HealthResponse(BaseModel):
    status: str
    database: str
    sales_cases: int
    non_standard_cases: int
    app_env: str | None = None
    mysql_host: str | None = None


class CaseAuthSessionResponse(BaseModel):
    user_code: str
    user_name: str
    work_no: str
    office_name: str
    office_region: str | None = None
    issued_at: str
