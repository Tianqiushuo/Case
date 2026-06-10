import json
import pymysql

c = pymysql.connect(
    host="127.0.0.1",
    user="root",
    password="1234",
    database="case_archiving",
    charset="utf8mb4",
)
cur = c.cursor(pymysql.cursors.DictCursor)
cur.execute("SELECT raw_json FROM sales_cases LIMIT 5")
for row in cur.fetchall():
    raw = row["raw_json"]
    if isinstance(raw, str):
        raw = json.loads(raw)
    print("products:", raw.get("products"))
    print("---")
cur.execute(
    "SELECT id, customer_name, province, city, industry_major, device_count FROM non_standard_sales_cases LIMIT 2"
)
print("nonstd:", cur.fetchall())
c.close()
