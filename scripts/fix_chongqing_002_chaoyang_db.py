"""重庆:002 朝阳小学：solution 误混入需求段；pain_points 为跨页污染；按源 PPT 第 7 页重写。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "重庆:002"
SOURCE = "fix:chongqing_002_chaoyang"

INTRO = (
    "重庆市北碚区朝阳小学创办于1866年，原名朝阳书院。学校素以“团结、奋进、创新、奉献”的朝阳精神和"
    "“严谨治学，严密程序，严格质量”的三严作风著称于世。学校注重教育科研，是全国现代教育技术实验学校，"
    "国家教育部“新世纪教材”实验基地，“九五”国家级重点课题“整体构建学校德育体系”实验基地，"
    "全国“尝试教学”实验基地，西南师范大学教育科学研究所教改科研实验学校，"
    "教育部西南基础教育课程研究中心实验学校。"
)

REQUIREMENTS = (
    "**基础网络需求**\n\n"
    "1、有线、无线全覆盖，实现无缝漫游移动办公；\n"
    "2、有线网络智能化建设，打造更加安全、可视化管理的有线网络；\n"
    "3、以现有网络基础架构为基础，实现无线网络全覆盖。\n"
    "全网统一运维，保证有线、无线和物联网稳定、安全。\n\n"
    "**物联网需求**\n\n"
    "1、物联扩展，后续可扩展统一管控，联动所有物联网设备；\n"
    "2、物联网设备远程巡检或控制、统计电量、空调智能调控、护眼灯光控制，"
    "可提前知晓用电安全隐患等应用。"
)

SOLUTION = (
    "**三网合一，一步到位**：朝阳小学创新性的将有线网、无线网、物联网三张基础传输网络深度融合统一控制。"
    "并且全部采用 WEB 页面配置控制，一步即可使设备上线、配置、调试，实现统一认证和管理。"
    "网络控制器平台采用容器技术，后期还能扩展更多物联网应用。\n\n"
    "**安全合规，一步到位**：建设严格按照网络安全法、教学信息化 2.0，网络安全等级保护条例，"
    "关键信息基础设施安全保护条例设计，赋能朝阳小学信息化建设安全合规能力。\n\n"
    "**智慧物联，一步到“未”**：采用先进的 Wi-Fi6 无线、IoT 物联网技术，满足智慧校园中 VR 教学、"
    "智慧教室、楼宇智控场景需求，并赋予学校未来多场景的扩展能力。物联网智能空开、智能门锁，"
    "空调管控，灯光管控、光感等传感层设备，打造 SDC 物联网教室。\n\n"
    "**多种物联网策略**：通过春蚕校园感知系统，教学设备不仅能通过信锐物联网平台实现实时控制，"
    "更能联动环境监测子系统，如：一键情景、定时策略、联动策略、巡检任务、告警策略；\n\n"
    "**可视化大屏展示**：集成丰富的大屏展示功能，可以对环境设备的状态、能耗数值、最近一月耗电量、"
    "当日用电占比、门锁异常统计等等可以进行可视化管理。"
)

FIX = {
    "project_scene": INTRO,
    "requirements": REQUIREMENTS,
    "solution": SOLUTION,
    "pain_points": "",
}

VIA_MAP = {
    "project_scene": "section:案例介绍",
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
