"""Twenty-four seconds in the life of a shop, and what a monitor sees of them.

python -m rush_hour         # needs PostgreSQL with the big shop

Eight clients look at orders, each 60 times a second if it can. From second 6 to 12 a new version of the website
runs a statement without an index, from 16 to 20 somebody holds the row of the bestseller.
A ninth connection reads the counters of the server once a second and prints the differences.
(A session hands in its counters only once a second. The clients here do it more often, by
pg_stat_force_next_flush(), so that the lines of the output do not jump.)
"""

import os
import random
import threading
import time

import psycopg

URL = os.environ.get("DATABASE_URL", "dbname=shop")
CLIENTS, RATE, SECONDS, BESTSELLER = 8, 60, 24, 1090
RELEASE, COFFEE = range(6, 12), range(16, 20)

COUNTERS = """SELECT xact_commit, blks_hit, blks_read
FROM pg_stat_database WHERE datname = current_database()"""
SESSIONS = """SELECT count(*) FILTER (WHERE state = 'active' AND wait_event_type IS DISTINCT FROM 'Lock'),
       count(*) FILTER (WHERE wait_event_type = 'Lock')
FROM pg_stat_activity WHERE application_name = 'client'"""


def client(number, begin):
    rng = random.Random(number)
    with psycopg.connect(URL, autocommit=True, application_name="client") as db:
        db.execute("SET max_parallel_workers_per_gather = 0")
        planned = begin - 1 + number / CLIENTS / RATE
        while (second := time.monotonic() - begin) < SECONDS + 1:
            time.sleep(max(0, planned - time.monotonic()))
            planned = max(planned + 1 / RATE, time.monotonic() - 1 / RATE)
            order = rng.randint(1, 1_000_000)
            db.execute("SELECT * FROM orders JOIN order_items USING (order_id) WHERE order_id = %s", [order])
            if int(second) in RELEASE and rng.random() < 0.3:
                db.execute("SELECT count(*) FROM orders WHERE customer_id = %s", [rng.randint(1, 50_000)])
            if rng.random() < 0.2:
                db.execute("SELECT pg_stat_force_next_flush()")
            if rng.random() < 0.05:
                db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = %s", [BESTSELLER])


def coffee(begin):
    with psycopg.connect(URL) as db:
        time.sleep(begin + COFFEE.start - time.monotonic())
        db.execute("UPDATE products SET stock = stock + 100 WHERE product_id = %s", [BESTSELLER])
        time.sleep(begin + COFFEE.stop - time.monotonic())


def main():
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute("UPDATE products SET stock = 1000000 WHERE product_id = %s", [BESTSELLER])
        db.execute("CREATE EXTENSION IF NOT EXISTS pg_prewarm")
        db.execute("SELECT pg_prewarm('orders')")
    begin = time.monotonic() + 2
    threads = [threading.Thread(target=client, args=(n, begin)) for n in range(CLIENTS)]
    threads.append(threading.Thread(target=coffee, args=(begin,)))
    for thread in threads:
        thread.start()
    with psycopg.connect(URL, autocommit=True) as db:
        print("second   commits   pages per commit   hit ratio   working   waiting for a lock")
        time.sleep(begin - time.monotonic())
        before = db.execute(COUNTERS).fetchone()
        for second in range(SECONDS):
            seen = []
            while time.monotonic() < begin + second + 1:
                seen.append(db.execute(SESSIONS).fetchone())
                time.sleep(0.05)
            now = db.execute(COUNTERS).fetchone()
            commits, hits, reads = (new - old for new, old in zip(now, before))
            before = now
            working, waiting = (sum(column) / len(seen) for column in zip(*seen))
            pages = (hits + reads) / max(commits, 1)
            ratio = f"{100 * hits / (hits + reads):.2f}%" if hits + reads else "-"
            print(f"{second:6} {commits:9,} {pages:18,.0f} {ratio:>11} {working:9.1f} {waiting:20.1f}")
    for thread in threads:
        thread.join()


if __name__ == "__main__":
    main()
