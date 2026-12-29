"""How often do the two halves of a report not belong together?

createdb shop && psql -d shop -f examples/shop.sql
DATABASE_URL=postgresql:///shop python -m torn_report

Orders of 25 dollars arrive at random. A report counts the orders, pauses, and adds up their value.
One connection does this at READ COMMITTED, another at REPEATABLE READ.
"""

import concurrent.futures as cf
import math
import os
import random
import threading
import time

import psycopg

RATE = 40  # orders per second
REPORTS = 200
PRICE = 2500
BUY = """
    WITH new AS (INSERT INTO orders VALUES (%s, 1, '2025-01-14', 'open') RETURNING order_id)
    INSERT INTO order_items SELECT order_id, 1, 20, 1, %s FROM new
"""
stop = threading.Event()


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)


def sell():
    chance = random.Random(1)
    with connect() as db:
        due, number = time.perf_counter(), 1000
        while not stop.is_set():
            due += chance.expovariate(RATE)
            time.sleep(max(0, due - time.perf_counter()))
            number += 1
            db.execute(BUY, [number, PRICE])


def report(db, level, pause):
    db.execute(f"BEGIN ISOLATION LEVEL {level}")
    (orders,) = db.execute("SELECT count(*) FROM orders").fetchone()
    time.sleep(pause)
    (cents,) = db.execute("SELECT sum(quantity * unit_price_cents) FROM order_items").fetchone()
    db.execute("COMMIT")
    return cents - PRICE * orders


def torn(level, pause):
    """The number of reports whose value does not fit the number of orders."""
    with connect() as db:
        return sum(report(db, level, pause) != RIGHT for _ in range(REPORTS))


if __name__ == "__main__":
    with connect() as db:
        RIGHT = report(db, "REPEATABLE READ", 0)  # the same before and after every sale
    with cf.ThreadPoolExecutor(3) as pool:
        pool.submit(sell)
        print("pause (ms)   expected (%)   READ COMMITTED (%)   REPEATABLE READ (%)")
        for pause in (5, 10, 25, 50, 100):
            levels = ("READ COMMITTED", "REPEATABLE READ")
            shares = [100 * n / REPORTS for n in pool.map(torn, levels, [pause / 1000] * 2)]
            expected = 100 * (1 - math.exp(-RATE * pause / 1000))
            print(f"{pause:>10}{expected:>15.0f}{shares[0]:>21.0f}{shares[1]:>22.0f}")
        stop.set()
