"""When does an index stop saving pages?  Needs the big bookshop and indexes on the two columns.

    python -m break_even customer_id    # orders of the customers 1 to k, scattered over the table
    python -m break_even order_date     # orders of the first k days, side by side in the table

index scan    pages read, index included, if the rows are fetched in the order of the index
bitmap scan   pages of the table alone, if the addresses are collected and sorted first
formula       what the note predicts for the pages of the table
"""

import math
import os
import sys

import psycopg

CONDITIONS = {
    "customer_id": ("customer_id <= {}", (1, 3, 10, 40, 100, 300, 1000, 5000, 10000, 25000, 50000)),
    "order_date": ("order_date < DATE '2023-01-01' + {}", (1, 10, 100, 300, 600, 800, 900, 1000, 1096)),
}
NAMES = {"Seq Scan": "whole table", "Bitmap Heap Scan": "bitmap scan", "Index Scan": "index scan"}


def plan(db, condition, analyze=True, **settings):
    """The top node of the plan, with planner settings such as enable_seqscan="off"."""
    db.execute("RESET ALL; SET max_parallel_workers_per_gather = 0")
    for name, value in settings.items():
        db.execute(f"SET {name} = {value}")
    options = "ANALYZE, BUFFERS, FORMAT JSON" if analyze else "FORMAT JSON"
    row = db.execute(f"EXPLAIN ({options}) SELECT * FROM orders WHERE {condition}").fetchone()
    return row[0][0]["Plan"]


def buffers(node):
    return node["Shared Hit Blocks"] + node["Shared Read Blocks"]


def change(db, condition, high, **settings):
    """The first k for which the planner reads the whole table, and the number of rows there."""
    low = 1
    while high - low > 1:
        middle = (low + high) // 2
        if plan(db, condition.format(middle), analyze=False, **settings)["Node Type"] == "Seq Scan":
            high = middle
        else:
            low = middle
    return high, db.execute(f"SELECT count(*) FROM orders WHERE {condition.format(high)}").fetchone()[0]


def main(column):
    condition, values = CONDITIONS[column]
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        pages = db.execute("SELECT relpages FROM pg_class WHERE relname = 'orders'").fetchone()[0]
        print(f"{'k':>6} {'rows':>9} {'index scan':>11} {'bitmap scan':>12} {'formula':>8}   planner takes")
        for k in values:
            where = condition.format(k)
            single = plan(db, where, enable_seqscan="off", enable_bitmapscan="off")
            bitmap = plan(db, where, enable_seqscan="off", enable_indexscan="off")
            rows = round(single["Actual Rows"])
            scattered = pages * (1 - math.exp(-rows / pages))
            formula = scattered if column == "customer_id" else rows / (1_000_000 / pages)
            choice = NAMES[plan(db, where, analyze=False)["Node Type"]]
            print(
                f"{k:6} {rows:9,} {buffers(single):11,} {bitmap['Exact Heap Blocks']:12,}"
                f" {formula:8,.0f}   {choice}"
            )
        k, rows = change(db, condition, values[-1])
        print(f"The planner reads the whole table from k = {k:,} on ({rows:,} rows).")
        k, rows = change(db, condition, values[-1], enable_bitmapscan="off")
        print(f"Without bitmap scans it does so from k = {k:,} on ({rows:,} rows).")


if __name__ == "__main__":
    main(sys.argv[1])
