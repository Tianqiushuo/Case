from sqlalchemy import create_engine, text

engine = create_engine("mysql+pymysql://root:1234@127.0.0.1:3306/case_archiving?charset=utf8mb4")
with engine.begin() as conn:
    for table in ("sales_cases", "non_standard_sales_cases"):
        exists = conn.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA='case_archiving' AND TABLE_NAME=:t AND COLUMN_NAME='product_affiliation'"
            ),
            {"t": table},
        ).scalar()
        if exists:
            print(f"{table}: column already exists")
            continue
        conn.execute(
            text(
                f"ALTER TABLE {table} ADD COLUMN product_affiliation JSON NULL "
                "COMMENT '产品归属（产品小类列表）' AFTER industry_prestige"
            )
        )
        print(f"{table}: column added")
