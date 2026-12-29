"""Change the table of orders while the shop is selling, and measure how long the customers wait.

    python -m while_selling "ADD note TEXT" "ADD CHECK (order_date > '2000-01-01')"

One connection writes a new order every few milliseconds and a second one looks at an old order.
Meanwhile each change runs as ALTER TABLE orders ... PostgreSQL takes it back afterwards, so that all
changes meet the same table. MySQL cannot take it back, there the changes add up.
"""

import os
import sys
import threading
import time
from urllib.parse import urlsplit

URL = os.environ["DATABASE_URL"]
MYSQL = URL.startswith("mysql")
FIRST = 2_000_000
OLD_ORDER = "SELECT status FROM orders WHERE order_id = 500000"
STRONGEST = """
    SELECT upper(regexp_replace(mode, '(?<=[a-z])(?=[A-Z])', ' ', 'g')) FROM pg_locks
    WHERE pid = pg_backend_pid() AND relation = 'orders'::regclass
    ORDER BY array_position(ARRAY['AccessExclusiveLock', 'ShareRowExclusiveLock', 'ShareLock',
                                  'ShareUpdateExclusiveLock', 'RowExclusiveLock'], mode) LIMIT 1"""


def connect():
    if MYSQL:
        import pymysql

        socket = urlsplit(URL).query.removeprefix("unix_socket=")
        return pymysql.connect(unix_socket=socket, user="root", database="shop", autocommit=True)
    import psycopg

    return psycopg.connect(URL, autocommit=True)


def ask(db, query, *values):
    cursor = db.cursor()
    cursor.execute(query, values or None)
    return cursor.fetchone()[0] if cursor.description else None


class Customers:
    """Two connections that work without a break and remember their longest wait."""

    number = FIRST

    def __init__(self):
        self.longest, self.open, self.trouble = {}, True, ""
        self.threads = [threading.Thread(target=self.work, args=[kind]) for kind in ("write", "read")]

    def work(self, kind):
        db = connect()
        while self.open:
            start = time.perf_counter()
            try:
                self.order(db) if kind == "write" else ask(db, OLD_ORDER)
            except Exception as error:
                self.trouble = f"\n    the {kind}r fails: {error.args[-1]}"
            self.longest[kind] = max(self.longest.get(kind, 0), time.perf_counter() - start)
            time.sleep(0.002)
        db.close()

    def order(self, db):
        Customers.number += 1
        new = "INSERT INTO orders (order_id, customer_id, order_date) VALUES (%s, 1, '2026-03-14')"
        ask(db, new, Customers.number)

    def __enter__(self):
        for thread in self.threads:
            thread.start()
        time.sleep(0.2)
        self.longest.clear()
        return self

    def __exit__(self, *error):
        time.sleep(0.05)
        self.open = False
        for thread in self.threads:
            thread.join()


def change(db, statement):
    """Run it and return the lock and whether the table has got a new file, as far as we can see."""
    if MYSQL:
        ask(db, f"ALTER TABLE orders {statement}")
        return "", ""
    ask(db, "BEGIN")
    before = ask(db, "SELECT pg_relation_filenode('orders')")
    ask(db, f"ALTER TABLE orders {statement}")
    after = ask(db, "SELECT pg_relation_filenode('orders')")
    return "new file" if after != before else "", ask(db, STRONGEST).removesuffix(" LOCK")


def main():
    db = connect()
    width = max(map(len, sys.argv[1:])) + 2
    print(f"{'ALTER TABLE orders ...':{width}}{'takes':>6}{'writer':>8}{'reader':>8}")
    for statement in sys.argv[1:]:
        with Customers() as customers:
            start = time.perf_counter()
            try:
                result, seconds = change(db, statement), time.perf_counter() - start
            except Exception as error:
                result, seconds = ("", f"\n    {error.args[-1]}"), time.perf_counter() - start
            if not MYSQL:
                ask(db, "ROLLBACK")
        waits = "".join(f"{customers.longest[kind]:8.2f}" for kind in ("write", "read"))
        print(
            f"{statement:{width}}{seconds:6.2f}{waits}  {result[0]:8}  {result[1]}".rstrip()
            + customers.trouble
        )
        ask(db, f"DELETE FROM orders WHERE order_id > {FIRST}")


if __name__ == "__main__":
    main()
