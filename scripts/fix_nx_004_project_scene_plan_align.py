"""西北:004：清空 plan/DB 中 project_scene 使其一致（DB 为 ''）。"""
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
SOURCE = "fix:nx_004_project_scene_align"


def main() -> None:
    with SessionLocal() as db:
        apply_case_fix(
            db,
            CASE_KEY,
            {"project_scene": ""},
            source=SOURCE,
            via_map={"project_scene": "align:project_scene"},
            verify=False,
        )
        db.commit()
    print(f"aligned {CASE_KEY} project_scene to empty")


if __name__ == "__main__":
    main()

