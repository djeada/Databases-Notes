"""Orders arrive while the log of a big import blocks the road to the standby.

python -m burst                   # needs the standby of standby.py, and puts it at the end of a slow road

First the standby is asynchronous. For each order we measure how long it exists only on the
primary. Then the standby is synchronous, and we measure how long the customer waits.
"""

import bisect
import threading
import time
from statistics import fmean

import slow_link
import standby
from standby import PRIMARY, connect, one

DELAY, RATE = 5, 8  # milliseconds in one direction, megabytes per second
ORDERS, IMPORT, END = 40, 1, 5  # orders per second; second of the import; seconds in total
CLIENTS = 80
ORDER = "INSERT INTO orders VALUES (nextval('order_numbers'), 1, current_date, 'open')"


def place_orders(client, start, orders):
    """Every client places an order now and then and notes when, how long it took and its position."""
    with connect() as db:
        for number in range(client, END * ORDERS, CLIENTS):
            planned = number / ORDERS
            time.sleep(max(0, start + planned - time.monotonic()))
            db.execute(ORDER)
            confirmed = time.monotonic() - start
            position = one(db, "SELECT pg_wal_lsn_diff(pg_current_wal_flush_lsn(), '0/0')")
            orders.append((planned, confirmed, int(position)))


def import_prices(start):
    with connect() as db:
        db.execute("SET synchronous_commit = local")
        time.sleep(max(0, start + IMPORT - time.monotonic()))
        db.execute("INSERT INTO import SELECT i, repeat('x', 200) FROM generate_series(1, 70000) i")


def watch(start, arrived, stop):
    with connect() as db:
        while not stop.is_set():
            position = one(db, "SELECT pg_wal_lsn_diff(flush_lsn, '0/0') FROM pg_stat_replication")
            arrived.append((int(position), time.monotonic() - start))
            time.sleep(0.005)


def experiment():
    orders, arrived, stop = [], [], threading.Event()
    start = time.monotonic() + 0.5
    workers = [threading.Thread(target=place_orders, args=(n, start, orders)) for n in range(CLIENTS)]
    workers.append(threading.Thread(target=import_prices, args=[start]))
    watcher = threading.Thread(target=watch, args=(start, arrived, stop))
    watcher.start()
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    time.sleep(1)
    stop.set()
    watcher.join()
    positions = [position for position, _ in arrived]
    safe = [arrived[bisect.bisect_left(positions, position)][1] for *_, position in orders]
    return [(planned, confirmed, there) for (planned, confirmed, _), there in zip(orders, safe)]


def main():
    slow_link.start(DELAY, rate=RATE)
    standby.follow("127.0.0.3")
    with connect() as db:
        db.execute("CREATE SEQUENCE IF NOT EXISTS order_numbers START 1000")
        db.execute("CREATE TABLE import (product_id INTEGER, note TEXT)")
        without = experiment()
        db.execute("ALTER SYSTEM SET synchronous_standby_names = 'standby1'")
        db.execute("SELECT pg_reload_conf()")
        time.sleep(2)
        waiting = experiment()
        db.execute("ALTER SYSTEM RESET synchronous_standby_names")
        db.execute("SELECT pg_reload_conf()")
    standby.follow(PRIMARY)
    slow_link.stop()
    print("              asynchronous            synchronous")
    print("second    only here    lost by a    customer  customers")
    print("               (ms)    crash now  waits (ms)    waiting")
    for step in range(1, END * 4):
        moment = step / 4
        alone = [
            1000 * (there - confirmed) for planned, confirmed, there in without if 0 <= planned - moment < 0.1
        ]
        waits = [
            1000 * (confirmed - planned) for planned, confirmed, _ in waiting if 0 <= planned - moment < 0.1
        ]
        lost = sum(confirmed <= moment < there for _, confirmed, there in without)
        queue = sum(planned <= moment < confirmed for planned, confirmed, _ in waiting)
        print(f"{moment:6.2f} {fmean(alone):12.0f} {lost:12} {fmean(waits):11.0f} {queue:10}")


if __name__ == "__main__":
    main()
