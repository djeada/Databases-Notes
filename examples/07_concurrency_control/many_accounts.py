"""How often does SERIALIZABLE refuse transactions that have nothing to do with each other?

python -m many_accounts      # needs PostgreSQL with the tables of examples/shop.sql

Every transaction counts the open orders of a customer of its own and adds one. The program runs
2,000 of them through 20 connections, with and without an index on orders (customer_id).
"""

import concurrent.futures as cf
import os
import random
import threading
import time

import psycopg
from psycopg import IsolationLevel
from psycopg.errors import SerializationFailure

CONNECTIONS, CUSTOMERS = 20, 2_000
local = threading.local()


def connect(*_):
    local.db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    time.sleep(0.1)


def order(customer, level):
    """Returns the number of attempts."""
    local.db.isolation_level = level
    for attempt in range(1, 1000):
        try:
            with local.db.transaction():
                query = "SELECT count(*) FROM orders WHERE customer_id = %s AND status = 'open'"
                (count,) = local.db.execute(query, [customer]).fetchone()
                time.sleep(0.002)
                if count < 2:
                    local.db.execute(
                        "INSERT INTO orders VALUES (nextval('order_ids'), %s, '2025-01-13')", [customer]
                    )
            return attempt
        except SerializationFailure:
            continue
    raise RuntimeError("no success in 1,000 attempts")


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute(
        "INSERT INTO customers SELECT i, 'C' || i, i || '@example.com' FROM generate_series(1001, 11000) i"
    )
    db.execute(
        "INSERT INTO orders SELECT i, 1001 + i % 10000, '2025-01-01', 'completed' FROM generate_series(1001, 41000) i"
    )
    db.execute("CREATE SEQUENCE order_ids START 100001")
    print("isolation level    index    orders   attempts")
    with cf.ThreadPoolExecutor(CONNECTIONS) as pool:
        list(pool.map(connect, range(CONNECTIONS)))
        for index in ("no", "yes"):
            if index == "yes":
                db.execute("CREATE INDEX orders_customer ON orders (customer_id)")
            db.execute("VACUUM ANALYZE orders")
            for level in (IsolationLevel.REPEATABLE_READ, IsolationLevel.SERIALIZABLE):
                customers = random.Random(3).sample(range(1001, 11001), CUSTOMERS)
                attempts = sum(pool.map(lambda customer, level=level: order(customer, level), customers))
                print(f"{level.name.replace('_', ' '):<19}{index:<9}{CUSTOMERS:>6}{attempts:>11}")
                db.execute("DELETE FROM orders WHERE order_id > 100000")


if __name__ == "__main__":
    main()
