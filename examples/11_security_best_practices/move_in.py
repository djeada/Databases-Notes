"""The moment of the switch: customers keep ordering while the shop moves from one server to the other.

    python -m move_in 127.0.0.1 127.0.0.2

The new server already follows the old one through the subscription "moving". Four customers order
without a break, as the role "program". Whoever gets an error looks up the address and tries again.
"""

import itertools
import os
import sys
import threading
import time

import psycopg
from psycopg import errors

NAME = os.environ["PGDATABASE"]
ORDER = "INSERT INTO orders (customer_id, ordered_at) VALUES (%s, now()) RETURNING order_id"
SEQUENCES = "SELECT schemaname, sequencename, last_value FROM pg_sequences WHERE last_value IS NOT NULL"


def connect(host, user="program", **options):
    return psycopg.connect(host=host, user=user, dbname=NAME, autocommit=True, **options)


class Customers:
    def __init__(self, address):
        self.address, self.open = address, True
        self.confirmed, self.finished = [], [time.perf_counter()]
        self.threads = [threading.Thread(target=self.work, args=[number]) for number in range(1, 5)]
        for thread in self.threads:
            thread.start()

    def work(self, number):
        db = None
        while self.open:
            try:
                db = db or connect(self.address)
                self.confirmed.append(db.execute(ORDER, [number]).fetchone()[0])
                self.finished.append(time.perf_counter())
                time.sleep(0.005)
            except (psycopg.OperationalError, errors.AdminShutdown):
                db = None
                time.sleep(0.01)

    def go_home(self):
        self.open = False
        for thread in self.threads:
            thread.join()
        times = sorted(self.finished)
        return max(later - earlier for earlier, later in itertools.pairwise(times))


def wait_for(db, query, *values, patience=10):
    end = time.monotonic() + patience
    while not db.execute(query, values).fetchone()[0]:
        if time.monotonic() > end:
            raise TimeoutError(f"not true after {patience} s: {query}")
        time.sleep(0.005)


def switch(old, new, customers, address):
    start = time.perf_counter()

    def report(text):
        print(f"{1000 * (time.perf_counter() - start):6.0f} ms  {text}")

    old.execute("ALTER ROLE program NOLOGIN")
    old.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'program'")
    wait_for(old, "SELECT count(*) = 0 FROM pg_stat_activity WHERE usename = 'program'")
    report("the old server accepts no more orders")
    end = old.execute("SELECT pg_current_wal_lsn()").fetchone()[0]
    wait_for(
        old, "SELECT confirmed_flush_lsn >= %s FROM pg_replication_slots WHERE slot_name = 'moving'", end
    )
    report("the new server has read the log to its end")
    for schema, name, value in old.execute(SEQUENCES).fetchall():
        new.execute(
            "SELECT setval(format('%%I.%%I', %s::text, %s::text)::regclass, %s)", [schema, name, value]
        )
    report("the sequences go on where the old ones have stopped")
    counts = [db.execute("SELECT count(*), max(order_id) FROM orders").fetchone() for db in (old, new)]
    if counts[0] != counts[1]:
        raise ValueError(f"the servers have different orders: {counts}")
    report(f"both have {counts[0][0]:,} orders")
    new.execute("DROP SUBSCRIPTION moving")
    new.execute("CREATE PUBLICATION back FOR ALL TABLES")
    way = f"host={address} user={new.info.user} dbname={NAME}"
    old.execute(f"CREATE SUBSCRIPTION back CONNECTION '{way}' PUBLICATION back WITH (copy_data = off)")
    report("the old server follows the new one")
    customers.address = address
    new.execute("ALTER ROLE program LOGIN")
    report("open again")


def main(old_address, new_address):
    user = os.environ["PGUSER"]
    with connect(old_address, user) as old, connect(new_address, user) as new:
        customers = Customers(old_address)
        time.sleep(1)
        try:
            switch(old, new, customers, new_address)
        except Exception as error:  # better the old house than none
            old.execute("ALTER ROLE program LOGIN")
            print("not today,", error)
        time.sleep(1)
        longest = customers.go_home()
        print(f"longest time without an order: {1000 * longest:.0f} ms")
        orders = customers.confirmed
        found = "SELECT count(*) = %s FROM orders WHERE order_id = ANY(%s)"
        safe = len(set(orders)) == len(orders) and new.execute(found, [len(orders), orders]).fetchone()[0]
        print(f"{len(orders)} orders confirmed,", "all on the new server" if safe else "SOME ARE MISSING")
        wait_for(old, found, len(orders), orders)
        print("and by now also on the old one")


if __name__ == "__main__":
    main(*sys.argv[1:])
