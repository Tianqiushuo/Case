"""case_ai_search JSON 解析与填槽增强单测（不调用真实 LLM）。"""
from __future__ import annotations

import pytest

from app.services.case_ai_search import (
    _augment_ai_search_slots,
    _extract_json_object,
    _find_product_term,
    augment_agent_sql_search_request,
)
from app.schemas.case import CaseAgentSqlSearchRequest


def test_extract_json_plain():
    data = _extract_json_object('{"reasoning":"x","industry_like":"金融","sort":"按照规模排序"}')
    assert data["industry_like"] == "金融"
    assert data["sort"] == "按照规模排序"


def test_extract_json_fence():
    raw = '说明\n```json\n{"reasoning":"教育","industry_major_in":["普教","高教"]}\n```'
    data = _extract_json_object(raw)
    assert data["industry_major_in"] == ["普教", "高教"]


def test_augment_moves_product_from_keyword_to_product_filter():
    query = "使用了国产化交换机的教育案例"
    slots = {
        "reasoning": "test",
        "industry_major_in": ["普教", "高教"],
        "keyword": "国产化交换机",
    }
    out = _augment_ai_search_slots(query, slots)
    assert out.get("product_filter") == "国产化交换机"
    assert "keyword" not in out


def test_augment_moves_solution_like_product_to_product_filter():
    query = "国产化交换机 教育案例"
    slots = {
        "reasoning": "test",
        "industry_major_in": ["普教", "高教"],
        "solution_like": "国产化交换机",
    }
    out = _augment_ai_search_slots(query, slots)
    assert out.get("product_filter") == "国产化交换机"
    assert "solution_like" not in out


def test_augment_agent_sql_request_fills_wifi7_keyword_when_slots_empty():
    payload = CaseAgentSqlSearchRequest(
        user_text="WIFI7案例有哪些",
        reasoning="仅说明意图",
    )
    out = augment_agent_sql_search_request(payload)
    assert out.product_filter == "Wi-Fi 7"
    assert out.keyword is None


def test_augment_agent_sql_request_clears_stale_keyword():
    payload = CaseAgentSqlSearchRequest(
        user_text="wifi7案例有哪些",
        reasoning="agent 填槽",
        keyword="WIFI 7",
    )
    out = augment_agent_sql_search_request(payload)
    assert out.product_filter == "Wi-Fi 7"
    assert out.keyword is None
    assert out.solution_like is None


def test_agent_sql_request_coerces_industry_major_in_string():
    payload = CaseAgentSqlSearchRequest(
        user_text="教育行业案例有哪些",
        reasoning="教育",
        industry_major_in="教育",
    )
    assert payload.industry_major_in == ["普教", "高教"]


def test_augment_agent_sql_request_product_focus_drops_agent_industry():
    payload = CaseAgentSqlSearchRequest(
        user_text="wifi7案例有哪些",
        reasoning="agent 填槽",
        product_filter="WIFI 7",
        industry_like="教育",
    )
    out = augment_agent_sql_search_request(payload)
    assert out.product_filter == "Wi-Fi 7"
    assert out.industry_like is None


def test_find_product_term_wifi7_alias():
    assert _find_product_term("wifi7案例有哪些") == "Wi-Fi 7"
    assert _find_product_term("WIFI7") == "Wi-Fi 7"
