from __future__ import annotations

import json
from typing import Any

from app.schemas.case import ProductAffiliationEntry


def parse_product_affiliation(value: Any) -> list[ProductAffiliationEntry]:
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return [
                ProductAffiliationEntry(major="", minor=part.strip())
                for part in text.split(",")
                if part.strip()
            ]
        return parse_product_affiliation(parsed)
    if isinstance(value, list):
        entries: list[ProductAffiliationEntry] = []
        seen: set[tuple[str, str]] = set()
        for item in value:
            if isinstance(item, dict):
                major = str(item.get("major") or item.get("产品大类") or "").strip()
                minor = str(item.get("minor") or item.get("产品小类") or "").strip()
                if not minor and major:
                    minor = major
                if major or minor:
                    key = (major, minor)
                    if key not in seen:
                        seen.add(key)
                        entries.append(ProductAffiliationEntry(major=major, minor=minor))
                continue
            text = str(item).strip()
            if text:
                key = ("", text)
                if key not in seen:
                    seen.add(key)
                    entries.append(ProductAffiliationEntry(major="", minor=text))
        return sorted(entries, key=lambda entry: (entry.major, entry.minor))
    return []


def product_affiliation_match(
    case_affiliations: list[ProductAffiliationEntry],
    selected: list[str],
) -> bool:
    if not selected:
        return True
    if not case_affiliations:
        return False
    selected_set = {str(item).strip() for item in selected if str(item).strip()}
    case_majors = {entry.major for entry in case_affiliations if entry.major}
    case_minors = {entry.minor for entry in case_affiliations if entry.minor}
    return bool(selected_set & case_majors or selected_set & case_minors)
