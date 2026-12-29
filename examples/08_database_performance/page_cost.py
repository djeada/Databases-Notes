"""How much does the database read for page N, by position and by the last row seen?

python -m page_cost          # needs PostgreSQL with the big shop and the index orders_newest
"""

import os

import psycopg

SIZE = 50
ORDER = "ORDER BY order_date DESC, order_id DESC"
BY_POSITION = f"SELECT order_id, customer_id, order_date FROM orders {ORDER} LIMIT {SIZE} OFFSET %s"
BY_KEY = f"""
    SELECT order_id, customer_id, order_date FROM orders
    WHERE (order_date, order_id) < (%s::date, %s::int) {ORDER} LIMIT {SIZE}"""


def work(db, query, values):
    """Rows and pages (blocks of 8 kB) that the query reads."""
    db.execute(query, values).fetchall()  # once for nothing, so that the plan and the pages are in memory
    plan = db.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + query, values).fetchone()[0][0]["Plan"]
    scan = plan["Plans"][0]
    return int(scan["Actual Rows"]), plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    print("            by position          by key")
    print("  page     rows   blocks    rows   blocks")
    for page in (2, 10, 100, 1000, 10000, 20000):
        skipped = SIZE * (page - 1)
        last = f"SELECT order_date, order_id FROM orders {ORDER} LIMIT 1 OFFSET %s"
        date, order_id = db.execute(last, [skipped - 1]).fetchone()
        rows, blocks = work(db, BY_POSITION, [skipped])
        key_rows, key_blocks = work(db, BY_KEY, [date, order_id])
        print(f"{page:>6}{rows:>9}{blocks:>9}{key_rows:>8}{key_blocks:>9}")


if __name__ == "__main__":
    main()
