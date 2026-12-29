"""Let 200 customers buy 100 copies at the same time, in five ways, and count.

python -m double_booking          # needs PostgreSQL with the tables of examples/shop.sql
"""

import concurrent.futures as cf
import os
import threading
import time

import psycopg
from psycopg.errors import SerializationFailure

COPIES, CUSTOMERS, CONNECTIONS = 100, 200, 20
WORK = 0.005  # seconds that the program needs between reading and writing
local = threading.local()
attempts = [0]


def connection():
    if not hasattr(local, "db"):
        local.db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    return local.db


def read_then_write(db):
    with db.transaction():
        (stock,) = db.execute("SELECT stock FROM products WHERE product_id = 20").fetchone()
        if stock < 1:
            return False
        time.sleep(WORK)
        db.execute("UPDATE products SET stock = %s WHERE product_id = 20", [stock - 1])
        return True


def one_statement(db):
    with db.transaction():
        time.sleep(WORK)
        done = db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1")
        return done.rowcount == 1


def lock_first(db):
    with db.transaction():
        query = "SELECT stock FROM products WHERE product_id = 20 FOR UPDATE"
        (stock,) = db.execute(query).fetchone()
        if stock < 1:
            return False
        time.sleep(WORK)
        db.execute("UPDATE products SET stock = %s WHERE product_id = 20", [stock - 1])
        return True


def compare_version(db):
    while True:
        attempts[0] += 1
        query = "SELECT stock, version FROM products WHERE product_id = 20"
        stock, version = db.execute(query).fetchone()
        if stock < 1:
            return False
        time.sleep(WORK)
        done = db.execute(
            "UPDATE products SET stock = %s, version = version + 1 WHERE product_id = 20 AND version = %s",
            [stock - 1, version],
        )
        if done.rowcount == 1:
            return True


def serializable(db):
    db.isolation_level = psycopg.IsolationLevel.SERIALIZABLE
    while True:
        attempts[0] += 1
        try:
            return read_then_write(db)
        except SerializationFailure:
            continue  # nothing was written, so start again from the reading


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("ALTER TABLE products ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 0")
    print(f"{'method':<17}{'confirmed':>10}{'stock left':>12}{'attempts':>10}{'seconds':>9}")
    for buy in (read_then_write, one_statement, lock_first, compare_version, serializable):
        db.execute("UPDATE products SET stock = %s WHERE product_id = 20", [COPIES])
        attempts[0] = 0
        with cf.ThreadPoolExecutor(CONNECTIONS) as pool:
            list(pool.map(lambda _: connection() and time.sleep(0.02), range(CONNECTIONS)))
            start = time.perf_counter()
            confirmed = sum(pool.map(lambda _, buy=buy: buy(connection()), range(CUSTOMERS)))
            seconds = time.perf_counter() - start
        (stock,) = db.execute("SELECT stock FROM products WHERE product_id = 20").fetchone()
        tries = attempts[0] or CUSTOMERS
        print(f"{buy.__name__:<17}{confirmed:>10}{stock:>12}{tries:>10}{seconds:>9.2f}")


if __name__ == "__main__":
    main()
