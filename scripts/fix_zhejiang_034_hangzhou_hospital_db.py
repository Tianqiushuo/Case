"""浙江:034 杭州师范大学附属医院：修正方案介绍三段合并与方案效果四点不完整。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "浙江:034"
SOURCE = "fix:zhejiang_034_hangzhou_hospital"

REQUIREMENTS = (
    "**全院无线覆盖**\n\n"
    "对整个医院进行无线覆盖，包含门诊楼、住院楼所有室内区域以及医院室外区域；\n\n"
    "**无线漫游**\n\n"
    "在整个医院不同场所间移动，快速、平滑的漫游切换，无需重复输入用户名、密码的无感知认证。\n\n"
    "**无线安全**\n\n"
    "内网、外网无线安全准入策略，医疗设备众多，终端一旦感染病毒，将会影响整个医院的医疗业务。\n\n"
    "**运营维护**\n\n"
    "在运营维护上需求充分考虑便捷化的管理模式，需要做到无线AP的一体化管控。"
)

SOLUTION = (
    "**核心交换组网**：独立无线交换机核心组网，全套高端核心交换机+全光汇聚+POE交换机。\n\n"
    "**内网零漫游覆盖**：通过AP虚拟化技术实现整个医院内网模拟成一个AP，"
    "终端移动过程中无漫游，不存在漫游切换产生的丢包问题。\n\n"
    "**外网WiFi7覆盖**：使用具备高带宽、高并发特性的WiFi7高密AP，"
    "支持三射频八空间流，满足门诊、急诊大密度场景的使用需求。"
)

EFFECT = (
    "**双网同时覆盖**：通过AP虚拟化技术实现整个医院内网模拟成一个AP，"
    "漫游零感知覆盖，并在内网的基础上进行物联网隔离，扩展病区外网无线。\n\n"
    "**网络运维智感2.0**：升级为智感2.0版本，支持业务质量感知、网络质量感知、"
    "安全立体感知，保障医疗业务网络稳定性和安全性。\n\n"
    "**物联网扩展+高速稳定**：支持平滑扩展物联网，无需前期过度投入，"
    "后期无需重复布线，成本降低。\n\n"
    "**安全合规**：信锐网络控制器支持智能PSK终端认证及Portal认证，"
    "打造合法合规的医院网络的同时，并支持定制医院无线认证首页。"
)

FIX = {
    "requirements": REQUIREMENTS,
    "solution": SOLUTION,
    "pain_points": EFFECT,
}

VIA_MAP = {
    "requirements": "section:需求分析",
    "solution": "section:解决方案",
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
