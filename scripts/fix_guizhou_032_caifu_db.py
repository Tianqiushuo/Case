"""贵州:032 贵州财经大学：方案三条合并展示；pain_points 误填需求导致方案效果重复。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "贵州:032"
SOURCE = "fix:guizhou_032_caifu"

REQUIREMENTS = (
    "**多样化的认证方式**\n\n"
    "用户认证，内部员工使用账号密码接入无线网络，并且对账号和终端进行绑定，实现实名认证上网\n\n"
    "**统一运维**\n\n"
    "统一运维，所有设备统一管理，实现设备的状态查看及告警，保证无线稳定、持续、安全\n\n"
    "**流量安全**\n\n"
    "可疑实现校内流量的监测，能够对可疑流量进行查看的反馈，能保障校园内部的流量安全\n\n"
    "**图形化管理**\n\n"
    "为满足低门槛的系统运维，提供全图形化的瘦模式部署，降低运维的难度，提高运维效率"
)

SOLUTION = (
    "1、无线信号覆盖校园，为校园师生提供网络稳定、信号强劲的无线接入网络。\n\n"
    "2、整体采用“瘦”架构，由无线控制器进行整体的运维与管控。\n\n"
    "3、根据不同的人员角色，提供不同的认证形式，“内部+访客”认证形式，区分不同的人员。"
    "同时策略随人行，不同区域不同时间拥有不同的上网权限。"
)

FIX = {
    "requirements": REQUIREMENTS,
    "solution": SOLUTION,
    "pain_points": "",
}

VIA_MAP = {
    "requirements": "section:需求分析",
    "solution": "section:解决方案",
    "pain_points": "no_effect_confirmed",
}


def main() -> None:
    with SessionLocal() as db:
        row = apply_case_fix(db, CASE_KEY, FIX, source=SOURCE, via_map=VIA_MAP)
        name = row.customer_name
        db.commit()
    print(f"fixed {CASE_KEY} ({name})")


if __name__ == "__main__":
    main()
