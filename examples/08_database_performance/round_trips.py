"""Fetch 100 orders with the names of their customers in three ways, over three networks.

python -m round_trips          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import os
import statistics
import time

import psycopg
from slow_network import slow_network

ORDERS = "SELECT order_id, customer_id FROM orders ORDER BY order_id DESC LIMIT 100"


def one_by_one(db):
    rows = []
    for order_id, customer_id in db.execute(ORDERS).fetchall():
        (name,) = db.execute("SELECT name FROM customers WHERE customer_id = %s", [customer_id]).fetchone()
        rows.append((order_id, name))
    return rows


def two_queries(db):
    orders = db.execute(ORDERS).fetchall()
    numbers = list({customer_id for _, customer_id in orders})
    query = "SELECT customer_id, name FROM customers WHERE customer_id = ANY(%s)"
    names = dict(db.execute(query, [numbers]).fetchall())
    return [(order_id, names[customer_id]) for order_id, customer_id in orders]


def join(db):
    return db.execute("""
        SELECT o.order_id, c.name FROM orders AS o JOIN customers AS c USING (customer_id)
        ORDER BY o.order_id DESC LIMIT 100""").fetchall()


def main():
    delays = (None, 0.001, 0.010)  # None: directly, without the simulated line
    print("              round trips   same computer   1 ms away   10 ms away")
    for method in (one_by_one, two_queries, join):
        times = []
        for delay in delays:
            with slow_network(delay or 0) as line:
                url = line.url if delay else os.environ.get("DATABASE_URL", "dbname=shop")
                db = psycopg.connect(url, autocommit=True, prepare_threshold=None)
                method(db)  # the first time fills the caches
                before, samples = line.round_trips, []
                for _ in range(5):
                    start = time.perf_counter()
                    assert len(method(db)) == 100
                    samples.append(time.perf_counter() - start)
                trips = (line.round_trips - before) // 5
                times.append(1000 * statistics.median(samples))
                db.close()
        print(f"{method.__name__:<14}{trips:>11}{times[0]:>13.1f} ms{times[1]:>9.1f} ms{times[2]:>10.1f} ms")


if __name__ == "__main__":
    main()
