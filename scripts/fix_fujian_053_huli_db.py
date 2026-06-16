"""福建:053 湖里中学：方案价值误入 solution，应展示为方案效果。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

SOURCE = "fix:fujian_053_huli"
CASE_KEY = "福建:053"

INTRO = (
    "厦门市湖里中学位于湖里南山路10号，创办于1986年。现有40个班级,是一所不断发展、力创特色、"
    "追求卓越的标准化学校构建和谐阳光校园，实现让学生身心健康成长、自主发展、教师德识双馨、"
    "精粹育人，培养“知书达礼”的新一代湖里中学人，努力争创“厦门市一流初中校”。"
)

EFFECT = (
    "1、全校网络覆盖：本次网络改造的区域包括：教室、办公室、会议室、体育馆、食堂以及室外区域。\n"
    "2、有线无线统一改造：采用1台框式交换机作为整网核心，同时采用1台网络控制器作为整网控制中心，"
    "旁挂在核心交换机上，对有线和无线进行统一的管理。\n"
    "3、安全可视，统一管理：信锐网络控制器，一台设备即支持无线、有线，全校的交换机、AP的配置均由控制器统一完成，"
    "更加便捷。建设安全、可视、易管理的智能网络。安视交换机可实现对有线终端的准入控制、可视化运维，"
    "让管理员通过web界面即可100%掌握交换机的工作状态，以及对交换机的统一管理配置。"
)

FIX = {
    "project_scene": INTRO,
    "requirements": "",
    "solution": "",
    "pain_points": EFFECT,
}

VIA_MAP = {
    "project_scene": "section:客户背景",
    "requirements": "no_requirements_confirmed",
    "solution": "no_solution_confirmed",
    "pain_points": "section:方案价值",
}


def main() -> None:
    with SessionLocal() as db:
        row = apply_case_fix(db, CASE_KEY, FIX, source=SOURCE, via_map=VIA_MAP)
        name = row.customer_name
        db.commit()
    print(f"fixed {CASE_KEY} ({name})")


if __name__ == "__main__":
    main()
