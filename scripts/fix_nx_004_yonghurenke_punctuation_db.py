"""西北:004 泾源县税务局：方案效果（价值）标点/结构不完整。统一为用户原文的价值三条。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402

CASE_KEY = "西北:004"
SOURCE = "fix:nx_004_huohui_effect_punctuation"

PAIN_POINTS = (
    "**无人值守**：实现“无人值守”机械室，应用 3D 建模及数字孪生技术实现每间机械室状态感知；\n\n"
    "**分级分权管控**：根据业务及地理位置划分管控范围，优化整体 IT 流程；\n\n"
    "**风险预警及定位**：能够精准定位告警位置及状态详情；"
)


VIA_MAP = {"pain_points": "section:用户认可的价值"}


def main() -> None:
    with SessionLocal() as db:
        row = apply_case_fix(
            db,
            CASE_KEY,
            {"pain_points": PAIN_POINTS},
            source=SOURCE,
            via_map=VIA_MAP,
            verify=True,
        )
        db.commit()
    print(f"fixed {CASE_KEY} ({row.customer_name})")


if __name__ == "__main__":
    main()

