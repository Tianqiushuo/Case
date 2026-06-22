"""从 data/ 下型号映射表加载 产品型号 → 一二级分类；三四级存 JSON/DB 作指引。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.schemas.case import TreeNode

MAPPING_FILENAMES = (
    "product_catalog.xlsx",
    "switch_product_mapping.xlsx",
    "wireless_product_mapping.xlsx",
)

CATALOG_COLUMNS = ("产品线（一级分类）", "二级分类", "三级分类", "型号规范")


@dataclass(frozen=True)
class ProductAffiliationMapping:
    major: str
    minor: str
    tertiary: str = ""


def _data_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "data"


def _minor_column(columns: list[str]) -> str:
    for col in columns:
        if "产品小类" in str(col) or col == "二级分类":
            return col
    raise ValueError(f"未找到产品小类/二级分类列: {columns}")


def _major_column(columns: list[str]) -> str | None:
    for col in columns:
        if "产品大类" in str(col) or "产品线" in str(col):
            return col
    return None


def _tertiary_column(columns: list[str]) -> str | None:
    for col in columns:
        if "三级分类" in str(col):
            return col
    return None


def _model_column(columns: list[str]) -> str:
    for col in columns:
        if "产品型号" in str(col) or col in ("型号规范", "型号"):
            return col
    raise ValueError(f"未找到产品型号/型号规范列: {columns}")


def _cell(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def _load_catalog_xlsx(path: Path) -> dict[str, ProductAffiliationMapping]:
    df = pd.read_excel(path)
    columns = [str(c) for c in df.columns]
    major_col = _major_column(columns) or columns[0]
    minor_col = _minor_column(columns)
    tertiary_col = _tertiary_column(columns)
    model_col = _model_column(columns)
    mapping: dict[str, ProductAffiliationMapping] = {}
    for _, row in df.iterrows():
        model = _cell(row[model_col])
        major = _cell(row[major_col])
        minor = _cell(row[minor_col]) or major
        tertiary = _cell(row[tertiary_col]) if tertiary_col else ""
        if model and major and minor and model not in mapping:
            mapping[model] = ProductAffiliationMapping(major=major, minor=minor, tertiary=tertiary)
    return mapping


def load_model_to_affiliation_from_dir(data_dir: Path | None = None) -> dict[str, ProductAffiliationMapping]:
    root = data_dir or _data_dir()
    combined_path = root / "product_mapping.json"
    if combined_path.is_file():
        try:
            payload = json.loads(combined_path.read_text(encoding="utf-8"))
            models = payload.get("models")
            if isinstance(models, dict) and models:
                out: dict[str, ProductAffiliationMapping] = {}
                for model, info in models.items():
                    if not isinstance(info, dict):
                        continue
                    major = str(info.get("major") or "").strip()
                    minor = str(info.get("minor") or major).strip()
                    tertiary = str(info.get("tertiary") or "").strip()
                    if model and major and minor:
                        out[str(model).strip()] = ProductAffiliationMapping(
                            major=major, minor=minor, tertiary=tertiary
                        )
                if out:
                    return out
        except (json.JSONDecodeError, TypeError, KeyError):
            pass

    mapping: dict[str, ProductAffiliationMapping] = {}
    catalog = root / "product_catalog.xlsx"
    if catalog.is_file():
        mapping.update(_load_catalog_xlsx(catalog))
        if mapping:
            return mapping

    for filename in MAPPING_FILENAMES:
        if filename == "product_catalog.xlsx":
            continue
        path = root / filename
        if not path.is_file():
            continue
        df = pd.read_excel(path)
        columns = [str(c) for c in df.columns]
        model_col = _model_column(columns)
        minor_col = _minor_column(columns)
        major_col = _major_column(columns)
        for _, row in df.iterrows():
            model = _cell(row[model_col])
            minor_raw = row[minor_col]
            major_raw = row[major_col] if major_col else None
            minor = _cell(minor_raw)
            major = _cell(major_raw)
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


def _sanitize_product_tree(tree: list[TreeNode]) -> list[TreeNode]:
    """筛选项：物联网下不展示「不统计」，统一由「其他」承接。"""
    out: list[TreeNode] = []
    for node in tree:
        children = [c for c in node.children if not (node.label == "物联网" and c == "不统计")]
        out.append(TreeNode(label=node.label, children=children))
    return out


def load_product_tree_from_mapping() -> list[TreeNode]:
    """筛选用产品树：仅一二级（产品线 → 二级分类）。"""
    combined_path = _data_dir() / "product_mapping.json"
    if combined_path.is_file():
        try:
            payload = json.loads(combined_path.read_text(encoding="utf-8"))
            tree = payload.get("tree")
            if isinstance(tree, list) and tree:
                return _sanitize_product_tree(
                    [
                        TreeNode(
                            label=str(node["label"]),
                            children=[str(c) for c in node.get("children") or []],
                        )
                        for node in tree
                        if isinstance(node, dict) and node.get("label")
                    ]
                )
        except (json.JSONDecodeError, TypeError, KeyError):
            pass
    return _sanitize_product_tree(_tree_from_mapping(load_model_to_affiliation_from_dir()))


def load_subcategory_options() -> list[str]:
    return sorted({item.minor for item in load_model_to_affiliation_from_dir().values()})
