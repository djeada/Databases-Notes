"""Sell random baskets through 20 connections and count the deadlocks.

python -m basket_order       # needs PostgreSQL with the tables of examples/shop.sql, takes 1 minute

Each transaction takes one copy of every product in its basket, first in the order of the
basket, then sorted by product number. A deadlock is answered by repeating the whole transaction.
"""

import concurrent.futures as cf
import os
import random
import threading
import time

import psycopg
from psycopg.errors import DeadlockDetected

CONNECTIONS, PRODUCTS, COPIES = 20, 500, 1_000_000
local = threading.local()


def connect(*_):
    local.db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    local.db.execute("SET deadlock_timeout = '5ms'")  # look for a deadlock soon, for a fair count
    time.sleep(0.1)


def sell(basket):
    """Take the books of one basket. Returns how many deadlocks were in the way."""
    for attempt in range(50):
        try:
            with local.db.transaction():
                for product in basket:
                    local.db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = %s", [product])
                    time.sleep(0.001)  # work between two statements
            return attempt
        except DeadlockDetected:
            time.sleep(random.uniform(0, 0.005 * 2 ** min(attempt, 5)))
    raise RuntimeError("50 deadlocks in a row")


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("INSERT INTO products SELECT i, 'Book ' || i, 1000, 0 FROM generate_series(1001, 1500) i")
    chance = random.Random(1)
    print("books  orders      deadlocks          estimate       deadlocks")
    print("               as in the basket                  sorted by product")
    with cf.ThreadPoolExecutor(CONNECTIONS) as pool:
        list(pool.map(connect, range(CONNECTIONS)))
        for size, orders in ((2, 10_000), (4, 20_000), (6, 10_000), (8, 5_000), (10, 3_000)):
            baskets = [chance.sample(range(1001, 1001 + PRODUCTS), size) for _ in range(orders)]
            counts = []
            for order in (list, sorted):
                db.execute("UPDATE products SET stock = %s WHERE product_id > 1000", [COPIES])
                counts.append(sum(pool.map(lambda basket, order=order: sell(order(basket)), baskets)))
                (left,) = db.execute("SELECT sum(stock) FROM products WHERE product_id > 1000").fetchone()
                assert left == PRODUCTS * COPIES - size * orders, "a book was lost or sold twice"
            estimate = orders * CONNECTIONS * size**4 / (12 * PRODUCTS**2)
            print(f"{size:>5}{orders:>8}{counts[0]:>15}{estimate:>18.0f}{counts[1]:>16}")
    db.execute("DELETE FROM products WHERE product_id > 1000")


if __name__ == "__main__":
    main()
