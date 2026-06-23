"""验收：教育案例 / 教育+核心交换机 SQL 填槽检索。"""
from __future__ import annotations

import sys

sys.path.insert(0, r"D:\Codes\xr_base_api\dw_api")

from app.db.session import SessionLocal
from app.schemas.case import CaseAgentSqlSearchRequest
from app.services.case_agent_sql_search import agent_sql_search_cases


def run(label: str, payload: CaseAgentSqlSearchRequest) -> None:
    db = SessionLocal()
    try:
        result = agent_sql_search_cases(db, payload)
        names = [item.name for item in result.items[:5]]
        print(f"\n=== {label} ===")
        print("total:", result.total)
        print("sample:", names)
        gov = [n for n in names if "税务" in n]
        if gov:
            print("WARN: government case in sample:", gov)
    finally:
        db.close()


if __name__ == "__main__":
    run(
        "教育案例",
        CaseAgentSqlSearchRequest(
            user_text="教育案例",
            reasoning="教育→普教+高教大类",
            industry_major_in=["普教", "高教"],
        ),
    )
    run(
        "教育+核心交换机",
        CaseAgentSqlSearchRequest(
            user_text="教育行业有核心交换机应用的案例",
            reasoning="教育大类+核心交换机产品",
            industry_major_in=["普教", "高教"],
            product_filter="核心交换机",
        ),
    )
