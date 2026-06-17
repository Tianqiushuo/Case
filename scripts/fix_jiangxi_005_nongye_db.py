"""江西:005 江西农业大学：源 PPT 仅有用户需求+方案价值，无独立解决方案段。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

SOURCE = "fix:jiangxi_005_nongye"
CASE_KEY = "江西:005"

FIX = {
    "requirements": (
        "1、对学校新建办公楼进行全天候、全覆盖的支持多业务的无线网络接入服务。\n"
        "2、保障教学应用灵活管控需求，要求无线系统能够对教学/非教学应用进行管控。\n"
        "3、会议室区域满足高密的突发无线接入、办公区域满足稳定、持续、安全的无线接入、"
        "普通教室区域满足一般教学要求。"
    ),
    "pain_points": (
        "**无缝上网**：通过在教室和走廊部署双频AP，每个办公室部署面板AP，"
        "实现上网快速稳定、不同终端在无线覆盖区域能基本实现无缝漫游。\n\n"
        "**统一认证**：师生实现校园内无线上网认证漫游，无线控制器内置Portal服务器，"
        "无需额外部署认证服务器。\n\n"
        "**行为管控**：通过无线控制器内置上网行为管理功能，对学生上网行为进行管控。\n\n"
        "**部署方便**：不改变原有网络架构，无线控制器NAC采用旁路模式部署，"
        "在原有有线网络的基础上，在楼层交换中心增加POE交换机，"
        "各AP直连到楼层交换中心的POE交换机。"
    ),
    "solution": "",
}

VIA_MAP = {
    "pain_points": "section:方案价值",
    "requirements": "manual_requirements",
    "solution": "no_solution_confirmed",
}


def main() -> None:
    with SessionLocal() as db:
        row = apply_case_fix(
            db,
            CASE_KEY,
            FIX,
            source=SOURCE,
            via_map=VIA_MAP,
        )
        name = row.customer_name
        db.commit()
    print(f"fixed {CASE_KEY} ({name})")


if __name__ == "__main__":
    main()
