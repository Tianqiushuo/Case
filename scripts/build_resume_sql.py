#!/usr/bin/env python3
"""Build resume SQL from 总部:016 onward for manual_sync_round_20260623."""
from pathlib import Path

PATCH = Path(__file__).resolve().parent.parent / "sql" / "export" / "patches"


def extract_blocks(text: str, prefixes: tuple[str, ...]) -> list[str]:
    blocks: list[str] = []
    for part in text.split("-- 总部:"):
        for prefix in prefixes:
            if part.startswith(prefix):
                blocks.append("-- 总部:" + part.rstrip())
                break
    return blocks


def main() -> None:
    zongbu = (PATCH / "manual_sync_zongbu_energy_index_prefix_full.sql").read_text(
        encoding="utf-8"
    )
    merge = (PATCH / "manual_sync_round_20260623_full.sql").read_text(encoding="utf-8")

    lines = [
        "-- 续跑 manual_sync_round_20260623 | 从总部:016 起（前 8 条已成功）",
        "USE `case_archiving`;",
        "",
    ]
    lines.extend(extract_blocks(zongbu, ("016", "052")))

    marker = "-- ========== manual_sync_spot_check_pollution_batch7_full.sql =========="
    idx = merge.find(marker)
    if idx >= 0:
        lines.extend(["", merge[idx:].rstrip()])

    out = PATCH / "manual_sync_round_20260623_resume_from_016_full.sql"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written {out} ({len(lines)} sections)")


if __name__ == "__main__":
    main()
