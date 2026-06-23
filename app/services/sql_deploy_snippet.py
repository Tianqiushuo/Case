"""生产 SQL 提交审核兼容头尾（仅 USE + SET NAMES，无 SESSION 变量）。"""

AUDIT_SAFE_HEADER = """USE `case_archiving`;
SET NAMES utf8mb4;

"""

AUDIT_SAFE_FOOTER = "\n"

# 审核工具常见拦截项
STRIP_LINES = (
    "SET FOREIGN_KEY_CHECKS",
    "SET UNIQUE_CHECKS",
    "SET SQL_MODE",
)


def strip_audit_blocked_sql(text: str) -> str:
    lines = []
    for line in text.splitlines():
        s = line.strip()
        if any(s.upper().startswith(x) for x in STRIP_LINES):
            continue
        lines.append(line)
    return "\n".join(lines).rstrip() + "\n"
