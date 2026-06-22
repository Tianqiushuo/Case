"""将产品型号清单 Excel 转为 API 运行时使用的 JSON 映射（筛选用一二级，三四级作型号指引）。"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CATALOG_XLSX = DATA_DIR / "product_catalog.xlsx"
LEGACY_FILES = (
    ("switch_product_mapping.xlsx", "switch_product_mapping.json"),
    ("wireless_product_mapping.xlsx", "wireless_product_mapping.json"),
)


def _cell(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return str(value).strip()


def build_catalog_payload(xlsx_path: Path) -> dict:
    df = pd.read_excel(xlsx_path)
    columns = [str(c) for c in df.columns]
    if len(columns) < 4:
        raise ValueError(f"产品清单至少需要 4 列（一~四级）: {columns}")

    major_col, minor_col, tertiary_col, model_col = columns[:4]
    models: dict[str, dict[str, str]] = {}
    major_to_minors: dict[str, set[str]] = defaultdict(set)
    tertiary_guide: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    rows: list[dict[str, str]] = []

    for _, row in df.iterrows():
        major = _cell(row[major_col])
        minor = _cell(row[minor_col])
        tertiary = _cell(row[tertiary_col])
        model = _cell(row[model_col])
        if not major or not minor:
            continue
        major_to_minors[major].add(minor)
        if tertiary:
            bucket = tertiary_guide[f"{major}|{minor}"]
            if model:
                bucket[tertiary].add(model)
            else:
                bucket.setdefault(tertiary, set())
        if model and model not in models:
            models[model] = {"major": major, "minor": minor, "tertiary": tertiary}
        if model:
            rows.append(
                {
                    "product_line": major,
                    "category_l2": minor,
                    "category_l3": tertiary,
                    "model_spec": model,
                }
            )

    tree = [{"label": major, "children": sorted(minors)} for major, minors in sorted(major_to_minors.items())]
    guidance = {
        key: {tertiary: sorted(models_set) for tertiary, models_set in sorted(tertiary_map.items())}
        for key, tertiary_map in sorted(tertiary_guide.items())
    }
    return {
        "models": models,
        "tree": tree,
        "guidance": guidance,
        "catalog_rows": rows,
        "source": xlsx_path.name,
    }


def build_legacy_payload(xlsx_path: Path) -> dict:
    df = pd.read_excel(xlsx_path)
    columns = [str(c) for c in df.columns]

    def _column(keyword: str) -> str:
        for col in columns:
            if keyword in col:
                return col
        raise KeyError(f"未找到包含「{keyword}」的列: {columns}")

    model_col = _column("产品型号")
    major_col = _column("产品大类")
    minor_col = _column("产品小类")
    models: dict[str, dict[str, str]] = {}
    major_to_subs: dict[str, set[str]] = defaultdict(set)

    for _, row in df.iterrows():
        model = _cell(row[model_col])
        major = _cell(row[major_col])
        minor = _cell(row[minor_col]) or major
        if not model or not major:
            continue
        models[model] = {"major": major, "minor": minor, "tertiary": ""}
        major_to_subs[major].add(minor)

    tree = [{"label": major, "children": sorted(subs)} for major, subs in sorted(major_to_subs.items())]
    return {"models": models, "tree": tree}


def main() -> None:
    if CATALOG_XLSX.is_file():
        payload = build_catalog_payload(CATALOG_XLSX)
        combined_out = DATA_DIR / "product_mapping.json"
        combined_out.write_text(
            json.dumps(
                {
                    "models": payload["models"],
                    "tree": payload["tree"],
                    "guidance": payload["guidance"],
                    "source": payload["source"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(
            f"wrote {combined_out} "
            f"({len(payload['models'])} models, {len(payload['tree'])} L1, {len(payload['catalog_rows'])} rows)"
        )
        return

    combined_models: dict[str, dict[str, str]] = {}
    combined_major_to_subs: dict[str, set[str]] = defaultdict(set)

    for xlsx_name, json_name in LEGACY_FILES:
        xlsx_path = DATA_DIR / xlsx_name
        if not xlsx_path.is_file():
            print(f"skip missing {xlsx_path}")
            continue
        payload = build_legacy_payload(xlsx_path)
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
