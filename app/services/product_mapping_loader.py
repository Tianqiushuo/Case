"""从 data/ 下型号映射表（交换机、无线等）加载 产品型号 → 产品大类 / 产品小类。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.schemas.case import TreeNode

MAPPING_FILENAMES = (
    "switch_product_mapping.xlsx",
    "wireless_product_mapping.xlsx",
)


@dataclass(frozen=True)
class ProductAffiliationMapping:
    major: str
    minor: str


def _data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"


def _minor_column(columns: list[str]) -> str:
    for col in columns:
        if "产品小类" in str(col):
            return col
    raise ValueError(f"未找到产品小类列: {columns}")


def _major_column(columns: list[str]) -> str | None:
    for col in columns:
        if "产品大类" in str(col):
            return col
    return None


def _model_column(columns: list[str]) -> str:
    for col in columns:
        if "产品型号" in str(col):
            return col
    raise ValueError(f"未找到产品型号列: {columns}")


def load_model_to_affiliation_from_dir(data_dir: Path | None = None) -> dict[str, ProductAffiliationMapping]:
    root = data_dir or _data_dir()
    mapping: dict[str, ProductAffiliationMapping] = {}
    for filename in MAPPING_FILENAMES:
        path = root / filename
        if not path.is_file():
            continue
        df = pd.read_excel(path)
        columns = [str(c) for c in df.columns]
        model_col = _model_column(columns)
        minor_col = _minor_column(columns)
        major_col = _major_column(columns)
        for _, row in df.iterrows():
            model = str(row[model_col]).strip()
            minor_raw = row[minor_col]
            major_raw = row[major_col] if major_col else None
            minor = str(minor_raw).strip() if pd.notna(minor_raw) else ""
            major = str(major_raw).strip() if major_raw is not None and pd.notna(major_raw) else ""
            if not minor and major:
                minor = major
            if model and major and minor:
                mapping[model] = ProductAffiliationMapping(major=major, minor=minor)
    return mapping


@lru_cache
def load_model_to_affiliation() -> dict[str, ProductAffiliationMapping]:
    return load_model_to_affiliation_from_dir()


def load_model_to_subcategory_from_dir(data_dir: Path | None = None) -> dict[str, str]:
    return {model: item.minor for model, item in load_model_to_affiliation_from_dir(data_dir).items()}


@lru_cache
def load_model_to_subcategory() -> dict[str, str]:
    return load_model_to_subcategory_from_dir()


def _tree_from_mapping(mapping: dict[str, ProductAffiliationMapping]) -> list[TreeNode]:
    major_to_minors: dict[str, set[str]] = {}
    for item in mapping.values():
        major_to_minors.setdefault(item.major, set()).add(item.minor)
    return [
        TreeNode(label=major, children=sorted(minors))
        for major, minors in sorted(major_to_minors.items())
    ]


def load_product_tree_from_mapping() -> list[TreeNode]:
    combined_path = _data_dir() / "product_mapping.json"
    if combined_path.is_file():
        try:
            payload = json.loads(combined_path.read_text(encoding="utf-8"))
            tree = payload.get("tree")
            if isinstance(tree, list) and tree:
                return [
                    TreeNode(label=str(node["label"]), children=[str(c) for c in node.get("children") or []])
                    for node in tree
                    if isinstance(node, dict) and node.get("label")
                ]
        except (json.JSONDecodeError, TypeError, KeyError):
            pass
    return _tree_from_mapping(load_model_to_affiliation_from_dir())


def load_subcategory_options() -> list[str]:
    return sorted({item.minor for item in load_model_to_affiliation_from_dir().values()})
