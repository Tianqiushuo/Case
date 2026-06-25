"""智能搜索：用户自然语言 → LLM 填槽 → 参数化 SQL 检索（禁止规则 oral 直查）。"""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any

import httpx
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.schemas.case import CaseAgentSqlSearchRequest, CaseSearchResponse, CaseSmartSearchRequest
from app.services.case_agent_sql_search import agent_sql_search_cases
from app.services.case_auth import CaseUserContext

logger = logging.getLogger(__name__)

_SLOT_FIELDS = frozenset(CaseAgentSqlSearchRequest.model_fields.keys()) - {
    "page",
    "page_size",
    "sort_reference",
}

_SEARCH_CONSTRAINT_KEYS = _SLOT_FIELDS - {
    "user_text",
    "reasoning",
    "type",
    "sort",
}

# 口语/写法变体 → 产品筛选树标准标签（与条件搜索 product 多选一致）
_PRODUCT_QUERY_ALIAS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"wifi\s*[-_]?\s*7", re.I), "Wi-Fi 7"),
    (re.compile(r"wi[\s-]?fi\s*7", re.I), "Wi-Fi 7"),
)

_SYSTEM_PROMPT = """你是客户案例检索 SQL 填槽器。根据用户自然语言，输出唯一 JSON 对象（不要 markdown 代码块，不要额外说明）。

可用字段（未使用可省略或 null）：
reasoning, province_core, city_like, industry_like, industry_major_in,
product_filter, solution_like, requirements_like,
device_min, device_max, scale_bucket,
prestige_l2, prestige_domain, customer_like, keyword,
sort（"综合排序" 或 "按照规模排序"）, type（"standard" 或 "nonstandard"）

规则：
1. reasoning 必填，1-3 句中文说明填槽依据
2. 教育/教育案例/学校 → industry_major_in=["普教","高教"]，keyword 留空
3. 产品筛选树名称（如国产化交换机、NAP、安视交换机）→ 必须用 product_filter 匹配 product_affiliation；禁止写入 keyword 或 solution_like（正文常不含产品标签名）
4. 985/世界500强 → prestige_l2 + prestige_domain
5. 问最大/规模最大/体量最大 → sort="按照规模排序"
6. 金融类 → industry_like:"金融" 或 customer_like 等，勿用 keyword 代替行业约束
7. 禁止查询成交金额/合同额（无字段）；若用户只问金额，reasoning 说明不可查，可改按设备规模排序
8. 若完全无法检索，输出 {"refused": true, "reasoning": "原因"}

只输出 JSON。"""


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = (text or "").strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", stripped, re.I)
    if fence:
        stripped = fence.group(1).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end <= start:
        raise HTTPException(status_code=502, detail="AI 未返回 JSON 填槽")
    try:
        parsed = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail=f"AI JSON 解析失败: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=502, detail="AI 返回非对象 JSON")
    return parsed


def _call_llm(user_text: str) -> dict[str, Any]:
    api_base = (settings.case_ai_api_base or "").strip().rstrip("/")
    api_key = (settings.case_ai_api_key or "").strip()
    if not api_base or not api_key:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "ai_not_configured",
                "message": "智能搜索 AI 未配置，请设置 CASE_AI_API_BASE 与 CASE_AI_API_KEY",
            },
        )

    chat_path = settings.case_ai_chat_path if settings.case_ai_chat_path.startswith("/") else f"/{settings.case_ai_chat_path}"
    url = f"{api_base}{chat_path}"
    body = {
        "model": settings.case_ai_model or "gpt-4o-mini",
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ],
        "stream": False,
        "temperature": 0,
    }

    try:
        with httpx.Client(timeout=settings.case_ai_timeout) as client:
            resp = client.post(
                url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=body,
            )
    except httpx.HTTPError as exc:
        logger.exception("case smart-search AI request failed")
        raise HTTPException(status_code=502, detail=f"AI 服务不可用: {exc}") from exc

    if resp.status_code >= 400:
        logger.warning("case smart-search AI HTTP %s: %s", resp.status_code, resp.text[:500])
        raise HTTPException(
            status_code=502,
            detail=f"AI 返回 HTTP {resp.status_code}",
        )

    try:
        payload = resp.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="AI 返回非 JSON") from exc

    choices = payload.get("choices") or []
    if not choices:
        raise HTTPException(status_code=502, detail="AI 返回空 choices")

    content = (choices[0].get("message") or {}).get("content") or ""
    if not str(content).strip():
        raise HTTPException(status_code=502, detail="AI 返回空内容")

    return _extract_json_object(str(content))


@lru_cache(maxsize=1)
def _product_filter_terms() -> tuple[str, ...]:
    from app.services.case_search import _product_tree_for_filters

    terms: set[str] = set()
    for node in _product_tree_for_filters():
        label = (node.label or "").strip()
        if label:
            terms.add(label)
        for child in node.children or []:
            text = child if isinstance(child, str) else getattr(child, "label", "")
            text = str(text).strip()
            if text:
                terms.add(text)
    return tuple(sorted(terms, key=len, reverse=True))


def _match_product_alias(text: str) -> str | None:
    body = (text or "").strip()
    if not body:
        return None
    for pattern, label in _PRODUCT_QUERY_ALIAS_PATTERNS:
        if pattern.search(body):
            return label
    return None


def is_catalog_product_filter_term(term: str) -> bool:
    label = (term or "").strip()
    return bool(label) and label in _product_filter_terms()


def _find_product_term(text: str) -> str | None:
    body = (text or "").strip()
    if not body:
        return None
    alias = _match_product_alias(body)
    if alias:
        return alias
    for term in _product_filter_terms():
        if term in body:
            return term
    return None


def _augment_ai_search_slots(query: str, slots: dict[str, Any]) -> dict[str, Any]:
    """LLM 常把产品标签误填 keyword/solution_like；按 query 与筛选树补全 product_filter。"""
    out = dict(slots)
    q = (query or "").strip()
    matched = _find_product_term(q)

    for field in ("solution_like", "requirements_like"):
        val = str(out.get(field) or "").strip()
        if not val:
            continue
        term = _find_product_term(val)
        if term:
            matched = matched or term
            out.pop(field, None)

    if matched and not out.get("product_filter"):
        out["product_filter"] = matched

    kw = str(out.get("keyword") or "").strip()
    if kw:
        product_in_kw = _find_product_term(kw)
        if product_in_kw:
            matched = matched or product_in_kw
            kw = kw.replace(product_in_kw, "").strip()
        alias_in_kw = _match_product_alias(kw)
        if alias_in_kw:
            matched = matched or alias_in_kw
            kw = ""
        for noise in ("案例", "的", "使用", "了", "行业", "相关", "有关"):
            kw = kw.replace(noise, "").strip()
        if matched and not out.get("product_filter"):
            out["product_filter"] = matched
        if not kw or _find_product_term(kw) or kw in {"教育", "学校", "校园"}:
            out.pop("keyword", None)
        else:
            out["keyword"] = kw

    if any(w in q for w in ("教育", "学校", "校园", "高校", "普教", "高教", "院校", "职院")):
        industry_like = str(out.get("industry_like") or "").strip()
        if not out.get("industry_major_in") and industry_like in ("", "教育", "教育行业"):
            out.pop("industry_like", None)
            out["industry_major_in"] = ["普教", "高教"]

    return out


def _has_search_constraint(slots: dict[str, Any]) -> bool:
    for key in _SEARCH_CONSTRAINT_KEYS:
        val = slots.get(key)
        if val is None or val == "" or val == []:
            continue
        return True
    return False


def _promote_product_aliases(query: str, slots: dict[str, Any]) -> dict[str, Any]:
    """将 wifi7 等口语映射为产品树标签，与条件搜索 product 筛选一致。"""
    query_term = _find_product_term(query)
    if query_term and not _query_mentions_industry(query):
        reasoning = slots.get("reasoning")
        return {"reasoning": reasoning, "product_filter": query_term} if reasoning else {
            "product_filter": query_term
        }

    out = dict(slots)
    for src in (query, str(out.get("keyword") or ""), str(out.get("product_filter") or "")):
        term = _find_product_term(src)
        if term:
            out["product_filter"] = term
            out.pop("keyword", None)
            out.pop("solution_like", None)
            out.pop("requirements_like", None)
            return out
    return out


def _query_mentions_industry(query: str) -> bool:
    q = (query or "").strip()
    return any(
        w in q
        for w in (
            "教育",
            "学校",
            "校园",
            "高校",
            "普教",
            "高教",
            "金融",
            "制造",
            "医疗",
            "政府",
            "行业",
        )
    )


def _apply_augmented_slots(
    payload: CaseAgentSqlSearchRequest, augmented: dict[str, Any]
) -> CaseAgentSqlSearchRequest:
    """合并增强填槽；显式清空被移除字段，避免 model_copy 保留 Agent 原 keyword 等。"""
    update_fields: dict[str, Any] = dict(augmented)
    for key in _SEARCH_CONSTRAINT_KEYS:
        if key not in augmented:
            update_fields[key] = [] if key == "industry_major_in" else None
    return payload.model_copy(update=update_fields)


def augment_agent_sql_search_request(payload: CaseAgentSqlSearchRequest) -> CaseAgentSqlSearchRequest:
    """广场 Agent 填槽经前端转发后，补全产品树映射与 keyword 兜底（对齐 smart-search）。"""
    from app.services.case_mapper import normalize_query

    slot_data = {
        k: getattr(payload, k)
        for k in _SEARCH_CONSTRAINT_KEYS | {"reasoning"}
        if getattr(payload, k, None) not in (None, "", [])
    }
    augmented = _augment_ai_search_slots(payload.user_text, slot_data)
    augmented = _promote_product_aliases(payload.user_text, augmented)
    if not _has_search_constraint(augmented):
        term = _find_product_term(payload.user_text)
        if term:
            augmented["product_filter"] = term
        else:
            kw = normalize_query(payload.user_text)
            if kw:
                term = _find_product_term(kw)
                if term:
                    augmented["product_filter"] = term
                else:
                    augmented["keyword"] = kw
    return _apply_augmented_slots(payload, augmented)


def _build_agent_request(
    user_text: str,
    slots: dict[str, Any],
    payload: CaseSmartSearchRequest,
) -> CaseAgentSqlSearchRequest:
    data: dict[str, Any] = {"user_text": user_text}
    for key in _SLOT_FIELDS:
        if key in slots and slots[key] is not None:
            data[key] = slots[key]
    if not data.get("reasoning"):
        data["reasoning"] = "AI 填槽检索"
    data["type"] = slots.get("type") or payload.type
    data["sort"] = slots.get("sort") or payload.sort
    data["page"] = payload.page
    data["page_size"] = payload.page_size
    data["sort_reference"] = payload.sort_reference
    return CaseAgentSqlSearchRequest.model_validate(data)


def smart_search_cases(
    db: Session,
    payload: CaseSmartSearchRequest,
    user: CaseUserContext | None,
) -> CaseSearchResponse:
    query = (payload.query or "").strip()
    if not query:
        return CaseSearchResponse(
            items=[],
            total=0,
            page=max(payload.page, 1),
            page_size=payload.page_size,
            page_count=1,
            meta={"resultMeta": "请输入搜索描述"},
        )

    slots = _augment_ai_search_slots(query, _call_llm(query))
    if slots.get("refused"):
        msg = str(slots.get("reasoning") or slots.get("message") or "该问题无法检索")
        return CaseSearchResponse(
            items=[],
            total=0,
            page=max(payload.page, 1),
            page_size=payload.page_size,
            page_count=1,
            meta={
                "resultMeta": msg,
                "aiMode": "llm_slot_fill",
                "agentReasoning": msg,
            },
        )

    agent_payload = _build_agent_request(query, slots, payload)
    result = agent_sql_search_cases(db, agent_payload, user)
    meta = dict(result.meta)
    meta["aiMode"] = "llm_slot_fill"
    return result.model_copy(update={"meta": meta})
