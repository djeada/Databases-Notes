"""Ask the same two questions of the orders in four designs and count the pages that are read.

python -m shards 4
python -m shards load
python -m four_designs      # needs DATABASE_URL with the big shop

The designs: one table, one table with a part for each year, four servers, and four servers with parts.
"""

import os

import psycopg
from shards import Router

QUESTIONS = {
    "all orders of Alice": "SELECT * FROM {} WHERE customer_id = 1",
    "orders on Christmas Eve 2025": "SELECT count(*) FROM {} WHERE order_date = '2025-12-24'",
}


def divide(db):
    """Copy the orders into a table that has a part for each year. Both tables get the same index."""
    db.execute("CREATE INDEX IF NOT EXISTS orders_customer ON orders (customer_id)")
    db.execute("CREATE TABLE orders_by_year (LIKE orders) PARTITION BY RANGE (order_date)")
    for year in (2023, 2024, 2025):
        db.execute(
            f"CREATE TABLE orders_{year} PARTITION OF orders_by_year"
            f" FOR VALUES FROM ('{year}-01-01') TO ('{year + 1}-01-01')"
        )
    db.execute("INSERT INTO orders_by_year SELECT * FROM orders ORDER BY order_id")
    db.execute("CREATE INDEX ON orders_by_year (customer_id)")
    db.execute("VACUUM ANALYZE orders, orders_by_year")
    db.execute("SET max_parallel_workers_per_gather = 0")


def pages(db, query):
    plan = db.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]["Plan"]
    return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]


def main():
    one = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    router = Router(4)
    for db in (one, *router.shards.values()):
        divide(db)
    print(f"{'pages read':30}{'one server':>22}{'four servers':>30}")
    print(f"{'':30}{'one table':>11}{'by year':>11}{'one table':>15}{'by year':>15}")
    for question, query in QUESTIONS.items():
        asked = [router.shards[router.shard_of(1)]] if "Alice" in question else router.shards.values()
        cells = [f"{pages(one, query.format(table)):,}" for table in ("orders", "orders_by_year")]
        for table in ("orders", "orders_by_year"):
            counts = [pages(db, query.format(table)) for db in asked]
            cells.append(f"{len(counts)} x {sum(counts) / len(counts):,.0f}")
        print(f"{question:30}{cells[0]:>11}{cells[1]:>11}{cells[2]:>15}{cells[3]:>15}")


if __name__ == "__main__":
    main()
