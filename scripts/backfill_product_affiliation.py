"""按型号映射表（交换机 + 无线）回填 product_affiliation（含产品大类 + 产品小类）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.product_mapping_loader import load_model_to_affiliation_from_dir

DATABASE_URL = "mysql+pymysql://root:1234@127.0.0.1:3306/case_archiving?charset=utf8mb4"


def affiliations_from_raw(raw: dict | str | None, model_map: dict) -> list[dict[str, str]]:
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    if not isinstance(raw, dict):
        return []
    products = raw.get("products")
    if not isinstance(products, dict):
        return []
    found: dict[tuple[str, str], dict[str, str]] = {}
    for item in products.get("product_models") or []:
        if not isinstance(item, dict):
            continue
        model = str(item.get("model", "")).strip()
        mapped = model_map.get(model)
        if not mapped:
            continue
        key = (mapped.major, mapped.minor)
        found[key] = {"major": mapped.major, "minor": mapped.minor}
    return [found[key] for key in sorted(found)]


def main() -> None:
    model_map = load_model_to_affiliation_from_dir(ROOT / "data")
    print(f"loaded {len(model_map)} model mappings")
    engine = create_engine(DATABASE_URL)

    with engine.begin() as conn:
        for table, json_col in (
            ("sales_cases", "raw_json"),
            ("non_standard_sales_cases", "order_raw_json"),
        ):
            rows = conn.execute(text(f"SELECT id, {json_col} FROM {table}")).fetchall()
            updated = 0
            for row_id, raw in rows:
                affiliations = affiliations_from_raw(raw, model_map)
                conn.execute(
                    text(f"UPDATE {table} SET product_affiliation = :affiliations WHERE id = :id"),
                    {"affiliations": json.dumps(affiliations, ensure_ascii=False), "id": row_id},
                )
                if affiliations:
                    updated += 1
            print(f"{table}: {updated}/{len(rows)} rows with product_affiliation")


if __name__ == "__main__":
    main()
