"""Send the queries that the shop's pages send in one busy minute, one after the other.

python -m busy_minute                # needs PostgreSQL with the big shop of examples/big_shop.py
python -m busy_minute --by-range     # the dashboard asks for a range of dates
"""

import os
import random
import sys
import time

import psycopg

PRODUCT = "SELECT title, price_cents, stock FROM products WHERE product_id = %s"
ORDER = """
    SELECT i.line_number, p.title, i.quantity, i.unit_price_cents
    FROM order_items AS i JOIN products AS p USING (product_id)
    WHERE i.order_id = %s ORDER BY i.line_number"""
ACCOUNT = """
    SELECT order_id, order_date FROM orders
    WHERE customer_id = %s AND status = 'open'
    ORDER BY order_date DESC, order_id DESC"""
DASHBOARD = "SELECT count(*) FROM orders WHERE to_char(order_date, 'YYYY-MM') = %s"
BY_RANGE = """
    SELECT count(*) FROM orders
    WHERE order_date >= %s::date AND order_date < %s::date + interval '1 month'"""
REPORT = """
    SELECT p.title, sum(i.quantity * i.unit_price_cents) AS cents
    FROM order_items AS i JOIN products AS p USING (product_id)
    GROUP BY p.product_id, p.title ORDER BY cents DESC LIMIT 10"""


def main():
    rng = random.Random(8)
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    db.execute("CREATE EXTENSION IF NOT EXISTS pg_prewarm")
    db.execute("SELECT pg_prewarm('orders')")  # every run starts with the orders in memory
    buyers = [row[0] for row in db.execute("SELECT customer_id FROM orders WHERE order_id % 5000 = 0")]
    work = [(PRODUCT, [10 * rng.randint(1, 500)]) for _ in range(6000)]
    work += [(ORDER, [rng.randint(900_000, 1_000_000)]) for _ in range(1500)]
    work += [(ACCOUNT, [rng.choice(buyers)]) for _ in range(150)]
    by_range = "--by-range" in sys.argv
    work += [(BY_RANGE, ["2025-12-01"] * 2) if by_range else (DASHBOARD, ["2025-12"])] * 4
    rng.shuffle(work)
    db.execute("SELECT pg_stat_statements_reset()")
    start = time.perf_counter()
    for query, values in work:
        db.execute(query, values).fetchall()
    db.execute(REPORT).fetchall()
    print(f"{len(work) + 1} queries in {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
