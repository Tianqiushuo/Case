"""广西:017 华润置地（南宁）有限公司：去除归档元数据与 CRM 产品清单，恢复 MinerU 正文。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "广西:017"
SOURCE = "fix:guangxi_017_huarun"

INTRO = (
    "地处东盟商务区核心区，是广西最大、最具影响力的，"
    "集购物、餐饮、娱乐、休闲与时尚生活体验为一体的「现代化、一站式」消费中心。"
    "本次信息化建设主要为在为顾客提供更安全、更快速、更稳定的无线网络的同时，"
    "利用无线网络平台进行广告营销、营销策略、大数据分析等等功能。"
)

REQUIREMENTS = (
    "为顾客提供更安全、更快速、更稳定的无线网络；"
    "利用无线网络平台进行广告营销、营销策略与大数据分析。"
)

VALUE = (
    "1、营销增值\n"
    "控制器内置营销平台、认证服务器、数据分析平台，整体无线网络架构设备简单，"
    "无需额外的云化营销平台、云化大数据中心。\n\n"
    "2、管理运维\n"
    "极简的WEB管理界面对全网的NAP-4600进行统一集中管理，管理运维方式简单易用。\n\n"
    "3、安全可靠\n"
    "无线设备WIPS防钓鱼功能可以防范黑客钓鱼Wi-Fi上网风险，有效保障顾客上网安全性；"
    "可靠的网络灾备管理模式，当万象城控制器NAC故障或宕机时，"
    "商场内的各个AP仍然可以保证老用户继续上网。"
)

FIX = {
    "project_scene": INTRO,
    "requirements": REQUIREMENTS,
    "solution": "",
    "pain_points": VALUE,
}

VIA_MAP = {
    "project_scene": "manual_mineru_restore:intro",
    "requirements": "manual_mineru_restore:needs",
    "solution": "no_solution_confirmed",
    "pain_points": "section:方案优势",
}


def main() -> None:
    with SessionLocal() as db:
        row = apply_case_fix(db, CASE_KEY, FIX, source=SOURCE, via_map=VIA_MAP)
        name = row.customer_name
        db.commit()
    print(f"fixed {CASE_KEY} ({name})")


if __name__ == "__main__":
    main()
