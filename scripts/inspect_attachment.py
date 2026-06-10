import pymysql

c = pymysql.connect(
    host="127.0.0.1",
    user="root",
    password="1234",
    database="case_archiving",
    charset="utf8mb4",
)
cur = c.cursor(pymysql.cursors.DictCursor)

cur.execute(
    "SELECT id, customer_name, attachment_key, source_collection FROM sales_cases "
    "WHERE customer_name LIKE %s ORDER BY id LIMIT 10",
    ("%招商%",),
)
for row in cur.fetchall():
    print("case", row)
    if not row["attachment_key"]:
        continue
    cur.execute(
        "SELECT attachment_key, file_size, mime_type, HEX(LEFT(file_data, 8)) magic "
        "FROM case_attachments WHERE attachment_key=%s",
        (row["attachment_key"],),
    )
    print("  attachment", cur.fetchone())

# top search result by scale - id 122 from earlier
cur.execute(
    "SELECT id, customer_name, attachment_key FROM sales_cases WHERE id IN (122, 118, 1)"
)
print("--- ids ---")
for row in cur.fetchall():
    print(row)

c.close()
