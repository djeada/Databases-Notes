"""What do a nested loop and a hash join cost for the last N orders with their customers?

python -m join_cost          # needs PostgreSQL with the big shop of examples/big_shop.py

Only the join itself is counted, without the scan that finds the N orders.
"""

import os

import psycopg

QUERY = """
    EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
    SELECT o.order_id, c.name FROM orders AS o JOIN customers AS c USING (customer_id)
    WHERE o.order_id > 1000000 - {rows}
"""


def pages(node):
    return node["Shared Hit Blocks"] + node["Shared Read Blocks"]


def join(db, rows, method):
    """Cost and pages of the join when only one method is allowed."""
    for name in ("nestloop", "hashjoin", "mergejoin"):
        db.execute(f"SET enable_{name} = {'on' if name == method else 'off'}")
    plan = db.execute(QUERY.format(rows=rows)).fetchone()[0][0]["Plan"]
    orders = plan["Plans"][0]
    return plan["Total Cost"] - orders["Total Cost"], pages(plan) - pages(orders)


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    db.execute("SET enable_memoize = off")
    print("         nested loop       hash join")
    print("  rows   cost   pages     cost   pages")
    for rows in (30, 100, 200, 300, 500, 1000, 2000, 6000, 20000):
        (loop, loop_pages), (hashed, hash_pages) = (join(db, rows, m) for m in ("nestloop", "hashjoin"))
        print(f"{rows:>6}{loop:>7.0f}{loop_pages:>8}{hashed:>9.0f}{hash_pages:>8}")


if __name__ == "__main__":
    main()
