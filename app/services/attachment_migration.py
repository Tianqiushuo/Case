"""附件原生格式迁移：内容基线固化 + 展示附件解析（legacy 兜底）。

迁移前将四段正文与当前附件指针写入 raw_json.content_baseline / attachment_migration，
正文展示始终读 DB 列，不受附件换格式影响。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

CONTENT_SNAPSHOT_FIELDS = (
    "project_scene",
    "requirements",
    "solution",
    "pain_points",
    "customer_name",
    "city",
    "province",
    "industry_detail",
    "industry_major",
    "industry_minor",
    "page_range",
    "attachment_key",
    "source_collection",
    "source_file",
)


def parse_raw_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


def build_content_baseline(row: Any) -> dict[str, Any]:
    """从 DB 行抽取展示用内容快照（迁移门禁基准）。"""
    raw = parse_raw_json(getattr(row, "raw_json", None))
    baseline: dict[str, Any] = {
        "snapshot_at": datetime.now().isoformat(timespec="seconds"),
    }
    for field in CONTENT_SNAPSHOT_FIELDS:
        val = getattr(row, field, None) if hasattr(row, field) else None
        if val in (None, "") and field in raw:
            val = raw.get(field)
        if val not in (None, ""):
            baseline[field] = val
    return baseline


def build_attachment_migration_state(row: Any, *, baseline_at: str) -> dict[str, Any]:
    """附件迁移状态：默认展示 legacy，native 通过 QA 后再切换。"""
    att_key = (getattr(row, "attachment_key", None) or "").strip()
    if not att_key and getattr(row, "case_key", None):
        att_key = f"att:{row.case_key}"
    existing = parse_raw_json(getattr(row, "raw_json", None)).get("attachment_migration") or {}
    return {
        "baseline_at": baseline_at,
        "display_mode": existing.get("display_mode") or "legacy",
        "legacy_attachment_key": existing.get("legacy_attachment_key") or att_key,
        "native_attachment_key": existing.get("native_attachment_key"),
        "native_mime_type": existing.get("native_mime_type"),
        "native_qa_score": existing.get("native_qa_score"),
        "native_qa_passed": bool(existing.get("native_qa_passed")),
        "native_qa_at": existing.get("native_qa_at"),
    }


def resolve_display_attachment_key(row: Any, raw: dict[str, Any] | None = None) -> str | None:
    """解析当前应对用户展示的 attachment_key（native 未过 QA 时用 legacy）。"""
    data = raw if raw is not None else parse_raw_json(getattr(row, "raw_json", None))
    mig = data.get("attachment_migration") or {}
    mode = (mig.get("display_mode") or "legacy").strip().lower()
    legacy = (mig.get("legacy_attachment_key") or "").strip()
    native = (mig.get("native_attachment_key") or "").strip()
    if mode == "native" and native and mig.get("native_qa_passed"):
        return native
    if legacy:
        return legacy
    att = (getattr(row, "attachment_key", None) or "").strip()
    if att:
        return att
    if getattr(row, "case_key", None):
        return f"att:{row.case_key}"
    return None


def mark_native_qa_result(
    raw: dict[str, Any],
    *,
    native_attachment_key: str,
    native_mime_type: str,
    score: float,
    passed: bool,
    threshold: float = 0.9,
) -> dict[str, Any]:
    """更新 attachment_migration；仅 passed 时切换 display_mode=native。"""
    mig = dict(raw.get("attachment_migration") or {})
    now = datetime.now().isoformat(timespec="seconds")
    mig.update(
        {
            "native_attachment_key": native_attachment_key,
            "native_mime_type": native_mime_type,
            "native_qa_score": round(score, 4),
            "native_qa_passed": passed and score >= threshold,
            "native_qa_at": now,
            "native_qa_threshold": threshold,
            "display_mode": "native" if passed and score >= threshold else "legacy",
        }
    )
    raw["attachment_migration"] = mig
    return raw
