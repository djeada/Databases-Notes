"""A very small orchestrator: run the steps of a night in the order of their dependencies.

python -m night_shift

Every step is a piece of SQL. While it runs, an employee holds a lock on the table of books for a moment,
and the file of the branch contains one line twice.
"""

import os
import threading
import time
from graphlib import TopologicalSorter

import psycopg

NIGHT = {  # step: (steps that must have succeeded, SQL)
    "report": (
        ("sales",),
        "CREATE TABLE night.report AS SELECT day, sum(cents) AS cents FROM night.sales GROUP BY day",
    ),
    "branch sales": (
        ("check branch", "sales"),
        "INSERT INTO night.sales SELECT day, product_id, cents FROM night.branch",
    ),
    "check branch": (
        ("load branch",),
        "ALTER TABLE night.branch ADD CONSTRAINT one_row_per_line UNIQUE (order_id, line_number)",
    ),
    "load branch": (
        (),
        """CREATE TABLE night.branch AS SELECT * FROM (VALUES
           (date '2025-10-14', 7001, 1, 10, 1500), ('2025-10-14', 7001, 1, 10, 1500), ('2025-10-14', 7002, 1, 20, 2500))
           AS file (day, order_id, line_number, product_id, cents)""",
    ),
    "sales": (
        ("copy orders", "copy books"),
        """CREATE TABLE night.sales AS SELECT day, product_id, cents
           FROM night.orders JOIN night.books USING (product_id)""",
    ),
    "copy orders": (
        (),
        """CREATE TABLE night.orders AS SELECT order_date AS day, product_id, quantity * unit_price_cents AS cents
           FROM orders JOIN order_items USING (order_id) WHERE order_date = '2025-10-14'""",
    ),
    "copy books": ((), "CREATE TABLE night.books AS SELECT product_id, title FROM products"),
}
WORTH_A_SECOND_TRY = (psycopg.errors.LockNotAvailable, psycopg.errors.DeadlockDetected)


def employee(url, ready):
    """Changes prices and holds the lock on the books for 2.4 seconds."""
    with psycopg.connect(url) as db:
        db.execute("LOCK TABLE products")
        ready.set()
        time.sleep(2.4)


def run(db, name, sql, tries=4, wait=1):
    for attempt in range(1, tries + 1):
        try:
            db.execute(sql)
            print(f"{name:<14} done")
            return True
        except WORTH_A_SECOND_TRY as error:
            print(f"{name:<14} {error.diag.message_primary}; next try in {wait} s")
            time.sleep(wait)
            wait *= 2
        except psycopg.Error as error:
            print(f"{name:<14} FAILED: {error.diag.message_primary}")
            return False
    return False


def main():
    url, ready, succeeded = os.environ["DATABASE_URL"], threading.Event(), set()
    with psycopg.connect(url, autocommit=True) as db:
        db.execute("SET lock_timeout = '200ms'")
        db.execute("DROP SCHEMA IF EXISTS night CASCADE")
        db.execute("CREATE SCHEMA night")
        threading.Thread(target=employee, args=(url, ready)).start()
        ready.wait()
        order = TopologicalSorter({step: needs for step, (needs, _) in NIGHT.items()}).static_order()
        for step in order:
            needs, sql = NIGHT[step]
            if missing := [need for need in needs if need not in succeeded]:
                print(f"{step:<14} skipped, because of: {', '.join(missing)}")
            elif run(db, step, sql):
                succeeded.add(step)


if __name__ == "__main__":
    main()
