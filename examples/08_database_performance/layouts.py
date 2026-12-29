"""The same 1.8 million sales, arranged in five ways. How many pages does each question read?

python -m layouts           # needs PostgreSQL with the big shop and 1 GB of disk

Every arrangement has the same four indexes, and PostgreSQL chooses the best plan itself.
"""

import os

import psycopg

SALES = """SELECT order_id, customer_id, order_date, product_id, quantity, unit_price_cents
FROM orders JOIN order_items USING (order_id)"""
COLUMNS = """order_id INTEGER, customer_id INTEGER, order_date DATE,
product_id INTEGER, quantity INTEGER, unit_price_cents INTEGER"""
BY_MONTH = "PARTITION BY RANGE (order_date)"
BY_HASH = "PARTITION BY HASH (customer_id)"
LAYOUTS = {
    "by time": ("", "order_id"),
    "by customer": ("", "customer_id, order_id"),
    "by book": ("", "product_id, order_id"),
    "months, by customer inside": (BY_MONTH, "customer_id, order_id"),
    "16 parts by hash of customer": (BY_HASH, "order_id"),
}
QUESTIONS = {
    "one order": "order_id = 777777",
    "one customer": "customer_id = 4",
    "one book": "product_id = 3000",
    "one month": "order_date BETWEEN '2025-12-01' AND '2025-12-31'",
}
INDEXES = ("order_id", "customer_id", "product_id", "order_date")


def build(db, divided, order):
    db.execute("DROP TABLE IF EXISTS sales")
    if not divided:
        db.execute(f"CREATE TABLE sales AS {SALES} ORDER BY {order}")
    else:
        db.execute(f"CREATE TABLE sales ({COLUMNS}) {divided}")
    if divided == BY_MONTH:
        for month in range(36):
            first, last = (f"{2023 + m // 12}-{m % 12 + 1:02}-01" for m in (month, month + 1))
            db.execute(
                f"CREATE TABLE sales_{month} PARTITION OF sales FOR VALUES FROM ('{first}') TO ('{last}')"
            )
    if divided == BY_HASH:
        for part in range(16):
            db.execute(
                f"CREATE TABLE sales_{part} PARTITION OF sales FOR VALUES WITH (MODULUS 16, REMAINDER {part})"
            )
    if divided:
        db.execute(f"INSERT INTO sales {SALES} ORDER BY {order}")
    for column in INDEXES:
        db.execute(f"CREATE INDEX ON sales ({column})")
    db.execute("VACUUM ANALYZE sales")


def ask(db, condition):
    query = f"SELECT count(quantity), sum(quantity * unit_price_cents) FROM sales WHERE {condition}"
    db.execute(query)
    ((plan,),) = db.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}").fetchall()
    top = plan[0]["Plan"]
    return db.execute(query).fetchone()[0], top["Shared Hit Blocks"] + top["Shared Read Blocks"]


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    print(f"{'pages read for':<30}" + "".join(f"{name:>14}" for name in QUESTIONS))
    for number, (name, (divided, order)) in enumerate(LAYOUTS.items()):
        build(db, divided, order)
        answers = [ask(db, condition) for condition in QUESTIONS.values()]
        if number == 0:
            print(f"{'(rows in the answer)':<30}" + "".join(f"{rows:14,}" for rows, _ in answers))
        print(f"{name:<30}" + "".join(f"{pages:14,}" for _, pages in answers))
    (pages,) = db.execute(
        "SELECT sum(pg_relation_size(relid)) / 8192 FROM pg_partition_tree('sales')"
    ).fetchone()
    print(f"the whole table has {int(pages):,} pages")


if __name__ == "__main__":
    main()
