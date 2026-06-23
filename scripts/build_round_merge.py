#!/usr/bin/env python3
"""Rebuild manual_sync_round_20260623_full.sql from component patch files."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "sql" / "export" / "patches"

COMPONENTS = (
    "manual_sync_guangxi_015_full.sql",
    "manual_sync_zongbu_energy_index_prefix_full.sql",
    "manual_sync_spot_check_pollution_batch7_full.sql",
)


def strip_header(text: str) -> str:
  lines = text.splitlines()
  out: list[str] = []
  for line in lines:
    if line.startswith("USE `case_archiving`"):
      continue
    if line.startswith("-- pollution_batch7") or line.startswith("-- zongbu") or line.startswith("-- guangxi"):
      continue
    out.append(line)
  return "\n".join(out).strip()


def main() -> None:
  ts = datetime.now().strftime("%Y-%m-%d")
  parts = [
    f"-- 本轮修复合并 FULL | {ts} | 共21条",
    "USE `case_archiving`;",
    "",
  ]
  for name in COMPONENTS:
    path = PATCH / name
    body = strip_header(path.read_text(encoding="utf-8"))
    parts.append(f"-- ========== {name} ==========")
    parts.append("")
    parts.append(body)
    parts.append("")

  out = PATCH / "manual_sync_round_20260623_full.sql"
  out.write_text("\n".join(parts).rstrip() + "\n", encoding="utf-8")
  print(f"written {out}")


if __name__ == "__main__":
  main()
