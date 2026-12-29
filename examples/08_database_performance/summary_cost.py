"""Eight customers buy at the same time, and each purchase also corrects a table of daily sums.

python -m summary_cost      # needs PostgreSQL with the big shop

A purchase inserts an order and a line and needs 5 ms for the rest of its work. The sum of the
day is one row that all purchases share. They add to it at the beginning or at the end.
"""

import os
import threading
import time

import psycopg

SECONDS, CLIENTS, DAY = 2, 8, "2026-01-01"
ADD = """
INSERT INTO daily_live AS d VALUES (%s, 1, 2500)
ON CONFLICT (day) DO UPDATE SET orders = d.orders + 1, cents = d.cents + excluded.cents"""


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)


def customer(when, stop, done):
    with connect() as db:
        while time.monotonic() < stop:
            order = next(NUMBERS)
            with db.transaction():
                if when == "sum first":
                    db.execute(ADD, [DAY])
                db.execute("INSERT INTO orders VALUES (%s, 1, %s, 'open')", [order, DAY])
                db.execute("INSERT INTO order_items VALUES (%s, 1, 20, 1, 2500)", [order])
                time.sleep(0.005)
                if when == "sum last":
                    db.execute(ADD, [DAY])
            done.append(order)


def main():
    db = connect()
    db.execute("DROP TABLE IF EXISTS daily_live")
    db.execute(
        "CREATE TABLE daily_live (day DATE PRIMARY KEY, orders BIGINT NOT NULL, cents BIGINT NOT NULL)"
    )
    print("             purchases per second   sum of the day   orders of the day")
    for when in ("no sum", "sum first", "sum last"):
        done, stop = [], time.monotonic() + SECONDS
        crowd = [threading.Thread(target=customer, args=(when, stop, done)) for _ in range(CLIENTS)]
        for buyer in crowd:
            buyer.start()
        for buyer in crowd:
            buyer.join()
        (summed,) = db.execute("SELECT sum(orders) FROM daily_live WHERE day = %s", [DAY]).fetchone()
        (real,) = db.execute("SELECT count(*) FROM orders WHERE order_id > 3000000").fetchone()
        print(f"{when:<12} {len(done) / SECONDS:20,.0f} {summed or '-':>16} {real:19}")
        db.execute("DELETE FROM order_items WHERE order_id > 3000000")
        db.execute("DELETE FROM orders WHERE order_id > 3000000")
        db.execute("TRUNCATE daily_live")


NUMBERS = iter(range(3_000_001, 4_000_000))

if __name__ == "__main__":
    main()
