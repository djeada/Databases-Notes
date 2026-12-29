"""How long do customers wait for one row, if each of them holds its lock for 5 ms?

python -m lock_queue         # needs PostgreSQL with the tables of examples/shop.sql, takes 1 minute

Customers arrive at random moments, on average `rate` per second. The formula is the one for
a queue with random arrivals and a constant service time.
"""

import concurrent.futures as cf
import os
import random
import threading
import time

import psycopg

WORK = 0.005  # seconds of work while the lock is held
SECONDS = 10  # for each rate
CONNECTIONS = 60
local = threading.local()


def connect(*_):
    local.db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    time.sleep(0.2)  # so that every thread of the pool gets a turn


def buy(arrival):
    time.sleep(max(0, arrival - time.perf_counter()))
    with local.db.transaction():
        local.db.execute("SELECT stock FROM products WHERE product_id = 20 FOR UPDATE")
        locked = time.perf_counter()
        time.sleep(WORK)
        local.db.execute("UPDATE products SET stock = 8 WHERE product_id = 20")
    return locked - arrival, time.perf_counter() - locked


def main():
    chance = random.Random(7)
    print("customers per second   lock in use   mean wait (ms)   formula (ms)")
    with cf.ThreadPoolExecutor(CONNECTIONS) as pool:
        list(pool.map(connect, range(CONNECTIONS)))
        for rate in (20, 60, 100, 130, 150):
            moment, arrivals = time.perf_counter() + 0.1, []
            for _ in range(rate * SECONDS):
                moment += chance.expovariate(rate)
                arrivals.append(moment)
            waits, holds = zip(*pool.map(buy, arrivals))
            hold = sum(holds) / len(holds)
            use = rate * hold
            mean = sum(waits) / len(waits)
            formula = f"{1000 * use * hold / (2 * (1 - use)):.1f}" if use < 1 else "no limit"
            print(f"{rate:>20}{use:>14.0%}{1000 * mean:>17.1f}{formula:>15}")


if __name__ == "__main__":
    main()
