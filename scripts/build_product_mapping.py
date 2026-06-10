"""将交换机 / 无线分类 Excel 转为 API 运行时使用的 JSON 映射。"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
MAPPING_FILES = (
    ("switch_product_mapping.xlsx", "switch_product_mapping.json"),
    ("wireless_product_mapping.xlsx", "wireless_product_mapping.json"),
)


def _column(columns: list[str], keyword: str) -> str:
    for col in columns:
        if keyword in str(col):
            return col
    raise KeyError(f"未找到包含「{keyword}」的列: {columns}")


def build_payload(xlsx_path: Path) -> dict:
    df = pd.read_excel(xlsx_path)
    columns = [str(c) for c in df.columns]
    model_col = _column(columns, "产品型号")
    major_col = _column(columns, "产品大类")
    minor_col = _column(columns, "产品小类")
    models: dict[str, dict[str, str]] = {}
    major_to_subs: dict[str, set[str]] = defaultdict(set)

    for _, row in df.iterrows():
        model = str(row[model_col]).strip()
        major = str(row[major_col]).strip()
        minor_raw = row[minor_col]
        minor = str(minor_raw).strip() if pd.notna(minor_raw) else major
        models[model] = {"major": major, "minor": minor}
        major_to_subs[major].add(minor)

    tree = [{"label": major, "children": sorted(subs)} for major, subs in sorted(major_to_subs.items())]
    sub_to_models: dict[str, list[str]] = defaultdict(list)
    for model, info in models.items():
        sub_to_models[info["minor"]].append(model)
    return {
        "models": models,
        "tree": tree,
        "subcategory_to_models": {minor: sorted(model_list) for minor, model_list in sorted(sub_to_models.items())},
    }


def main() -> None:
    combined_models: dict[str, dict[str, str]] = {}
    combined_major_to_subs: dict[str, set[str]] = defaultdict(set)

    for xlsx_name, json_name in MAPPING_FILES:
        xlsx_path = DATA_DIR / xlsx_name
        if not xlsx_path.is_file():
            print(f"skip missing {xlsx_path}")
            continue
        payload = build_payload(xlsx_path)
        out_path = DATA_DIR / json_name
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {out_path} ({len(payload['models'])} models, {len(payload['tree'])} majors)")
        combined_models.update(payload["models"])
        for node in payload["tree"]:
            combined_major_to_subs[node["label"]].update(node["children"])

    combined_tree = [
        {"label": major, "children": sorted(subs)} for major, subs in sorted(combined_major_to_subs.items())
    ]
    combined_out = DATA_DIR / "product_mapping.json"
    combined_out.write_text(
        json.dumps({"models": combined_models, "tree": combined_tree}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"wrote {combined_out} ({len(combined_models)} models, {len(combined_tree)} majors)")


if __name__ == "__main__":
    main()
