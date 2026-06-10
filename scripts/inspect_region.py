import json
from sqlalchemy import create_engine, text

engine = create_engine("mysql+pymysql://root:1234@127.0.0.1:3306/case_archiving?charset=utf8mb4")
with engine.connect() as conn:
    rows = conn.execute(
        text(
            "SELECT id, customer_name, province, city, raw_json "
            "FROM sales_cases WHERE customer_name LIKE :name LIMIT 10"
        ),
        {"name": "%招商银行%"},
    ).fetchall()
    r = conn.execute(text("SELECT id, province, city, district FROM sales_cases WHERE id=122")).fetchone()
    print("case122 columns:", r)
    rows = conn.execute(
        text(
            "SELECT id, customer_name, province, city, district "
            "FROM sales_cases WHERE district LIKE :pat OR city LIKE :pat LIMIT 15"
        ),
        {"pat": "%深圳%"},
    ).fetchall()
    for x in rows:
        print(x)
