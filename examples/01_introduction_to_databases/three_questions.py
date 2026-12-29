"""Put three questions of the shop to one database after the other and measure the median time.

python -m three_questions     # PostgreSQL, Redis or DuckDB, whichever the environment offers

    one order     the lines of order 769903
    all orders    copies sold of each book, from 1.8 million order lines
    one change    one copy more in the basket of a visitor

PostgreSQL has loaded the big shop already. The other two read order_items.csv, written by
examples/big_shop.py, from somewhere below the folder BIG_SHOP. Each database gets one processor core.
"""

import collections
import csv
import itertools
import os
import statistics
import time
from pathlib import Path

ORDER = 769903
LINES = "SELECT product_id, quantity FROM order_items WHERE order_id = "
BOOKS = "SELECT product_id, sum(quantity) FROM order_items GROUP BY product_id"
BASKETS = "CREATE TABLE baskets (visitor INTEGER, product_id INTEGER, copies INTEGER, PRIMARY KEY (visitor))"
ONE_MORE = "UPDATE baskets SET copies = copies + 1 WHERE visitor = 1"


def file():
    return next(Path(os.environ.get("BIG_SHOP", ".")).rglob("order_items.csv"))


def report(name, **questions):
    for question, (work, times) in questions.items():
        seconds = []
        for _ in range(times):
            start = time.perf_counter()
            work()
            seconds.append(time.perf_counter() - start)
        milliseconds = 1000 * statistics.median(seconds)
        print(f"{name:<12}{question.replace('_', ' '):<12}{milliseconds:>10,.2f} ms")


def with_sql(name, db, mark):
    db.execute(BASKETS)
    db.execute("INSERT INTO baskets VALUES (1, 10, 1)")
    report(
        name,
        one_order=(lambda: db.execute(LINES + mark, (ORDER,)).fetchall(), 500),
        all_orders=(lambda: db.execute(BOOKS).fetchall(), 9),
        one_change=(lambda: db.execute(ONE_MORE), 500),
    )


def postgres():
    import psycopg

    db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    with_sql("PostgreSQL", db, "%s")


def duckdb():
    import duckdb

    db = duckdb.connect("shop.duckdb")
    db.execute(f"CREATE TABLE order_items AS FROM '{file()}'")
    db.execute("SET threads = 1")
    with_sql("DuckDB", db, "?")


def redis():
    import redis

    db = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)
    orders = collections.defaultdict(list)
    with open(file(), newline="") as lines:
        for line in csv.DictReader(lines):
            orders[f"order:{line['order_id']}"].append(f"{line['product_id']}x{line['quantity']}")
    values = ((key, " ".join(items)) for key, items in orders.items())
    for batch in itertools.batched(values, 10_000):
        db.mset(dict(batch))

    def copies_sold():  # Redis cannot add this up, so the program fetches every order
        sold = collections.Counter()
        for keys in itertools.batched(db.scan_iter("order:*", count=10_000), 10_000):
            for order in db.mget(keys):
                for item in order.split():
                    book, copies = item.split("x")
                    sold[book] += int(copies)
        return sold

    report(
        "Redis",
        one_order=(lambda: db.get(f"order:{ORDER}"), 500),
        all_orders=(copies_sold, 1),
        one_change=(lambda: db.hincrby("basket:1", "10", 1), 500),
    )


if __name__ == "__main__":
    if "REDIS_URL" in os.environ:
        redis()
    elif os.environ.get("DATABASE_URL", "").startswith("postgres"):
        postgres()
    else:
        duckdb()
