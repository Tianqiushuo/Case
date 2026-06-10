import json
import pandas as pd
from sqlalchemy import create_engine, text

path = r"d:\Users\User\My Document\WXWork\1688856813781545\Cache\File\2026-06\交换机分类20260605.xlsx"
df = pd.read_excel(path)
print("unique 产品小类:", sorted(df["产品小类"].dropna().unique().tolist()))
print("unique 产品大类:", sorted(df["产品大类"].dropna().unique().tolist()))

engine = create_engine("mysql+pymysql://root:1234@127.0.0.1:3306/case_archiving?charset=utf8mb4")
with engine.connect() as conn:
    raw_rows = conn.execute(
        text("SELECT raw_json FROM sales_cases WHERE raw_json IS NOT NULL LIMIT 20")
    ).fetchall()
    model_set = set()
    line_set = set()
    for raw, in raw_rows:
        p = json.loads(raw)
        prods = p.get("products", {})
        for line in prods.get("product_lines") or []:
            if isinstance(line, dict) and line.get("product_line"):
                line_set.add(line["product_line"])
        for m in prods.get("product_models") or []:
            if isinstance(m, dict) and m.get("model"):
                model_set.add(m["model"])
    print("sample product_lines:", sorted(line_set)[:20])
    print("sample product_models:", sorted(model_set)[:30])
    print("model count in sample:", len(model_set))

    all_models = set()
    for raw, in conn.execute(text("SELECT raw_json FROM sales_cases WHERE raw_json IS NOT NULL")).fetchall():
        p = json.loads(raw)
        for m in (p.get("products") or {}).get("product_models") or []:
            if isinstance(m, dict) and m.get("model"):
                all_models.add(str(m["model"]).strip())
    excel_models = set(df["产品型号"].astype(str).str.strip())
    matched = all_models & excel_models
    print("all db models:", len(all_models))
    print("excel models:", len(excel_models))
    print("matched:", len(matched))
    print("unmatched db models sample:", sorted(all_models - excel_models)[:15])

    model_to_sub = dict(zip(df["产品型号"].astype(str).str.strip(), df["产品小类"].astype(str).str.strip()))
    case_with_sub = 0
    sub_counts: dict[str, int] = {}
    for raw, in conn.execute(text("SELECT raw_json FROM sales_cases WHERE raw_json IS NOT NULL")).fetchall():
        p = json.loads(raw)
        subs = set()
        for m in (p.get("products") or {}).get("product_models") or []:
            if isinstance(m, dict) and m.get("model"):
                sub = model_to_sub.get(str(m["model"]).strip())
                if sub:
                    subs.add(sub)
        if subs:
            case_with_sub += 1
            for s in subs:
                sub_counts[s] = sub_counts.get(s, 0) + 1
    print("cases with mapped 产品小类:", case_with_sub)
    print("subcategory counts:", sorted(sub_counts.items(), key=lambda x: -x[1]))
