"""Move the finished orders of 2023 with their lines to an archive, 10,000 at a time.

python -m archive_orders    # needs PostgreSQL with the big shop

Every batch is one statement and therefore one transaction. The program can be stopped at any
moment and started again. It goes on from the smallest order that is still there. It works on
copies of the two tables in a schema of its own, so the shop is left alone.
"""

import os
import time

import psycopg

BATCH, BEFORE = 10_000, "2024-01-01"
ONLY_OLD = {"orders": "AND order_date < '2026-01-01'"}
TABLES = ("orders", "order_items", "orders_archive", "order_items_archive")
MOVE = """
WITH batch AS (
    SELECT order_id FROM orders
    WHERE order_id > %(last)s AND order_date < %(before)s AND status <> 'open'
    ORDER BY order_id LIMIT %(size)s FOR UPDATE
), lines AS (
    DELETE FROM order_items USING batch WHERE order_items.order_id = batch.order_id
    RETURNING order_items.*
), moved AS (
    DELETE FROM orders USING batch WHERE orders.order_id = batch.order_id
    RETURNING orders.*
), kept_lines AS (
    INSERT INTO order_items_archive SELECT * FROM lines
), kept AS (
    INSERT INTO orders_archive SELECT * FROM moved RETURNING order_id
)
SELECT count(*), max(order_id) FROM kept"""


def report(db, title):
    line = f"{title:<26}"
    for table in TABLES:
        (rows,) = db.execute(f"SELECT count(*) FROM {table}").fetchone()
        (size,) = db.execute("SELECT pg_relation_size(%s::regclass)", [table]).fetchone()
        line += f"{rows:13,} {size / 2**20:4.0f} MB"
    print(line)


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("DROP SCHEMA IF EXISTS archive_test CASCADE")
    db.execute("CREATE SCHEMA archive_test")
    db.execute("SET search_path = archive_test")
    for table, key in (("orders", "order_id"), ("order_items", "order_id, line_number")):
        for name in (table, f"{table}_archive"):
            db.execute(f"CREATE TABLE {name} (LIKE public.{table}, PRIMARY KEY ({key}))")
        db.execute(
            f"INSERT INTO {table} SELECT * FROM public.{table}"
            f" WHERE order_id <= 1000000 {ONLY_OLD.get(table, '')} ORDER BY {key}"
        )
    db.execute("VACUUM ANALYZE")
    print(" " * 26 + "".join(f"{table:>21}" for table in TABLES))
    report(db, "before")
    batches, longest, last = 0, 0, 0
    while True:
        start = time.perf_counter()
        moved, newest = db.execute(MOVE, {"last": last, "before": BEFORE, "size": BATCH}).fetchone()
        if not moved:
            break
        batches, last = batches + 1, newest
        longest = max(longest, time.perf_counter() - start)
    report(db, "after the last batch")
    db.execute("VACUUM orders, order_items")
    db.execute(
        "INSERT INTO orders SELECT order_id + 1000000, customer_id, order_date + 1096, status"
        " FROM orders_archive"
    )
    db.execute(
        "INSERT INTO order_items SELECT order_id + 1000000, line_number, product_id, quantity,"
        " unit_price_cents FROM order_items_archive"
    )
    report(db, "a year of new orders later")
    print(f"{batches} transactions, the longest took {longest:.2f} s")


if __name__ == "__main__":
    main()
