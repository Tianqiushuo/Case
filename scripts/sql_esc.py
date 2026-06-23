"""MySQL 字符串字面量转义（DML 生成共用）。"""
from __future__ import annotations


def esc(s: str | None) -> str:
    if s is None:
        return "NULL"
    text = str(s).replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\").replace("'", "''").replace("\n", "\\n")
    return f"'{text}'"
