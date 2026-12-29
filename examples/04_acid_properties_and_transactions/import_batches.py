"""Import 10,000 customers with transactions of different sizes and count what the commits cost.

python -m import_batches          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os
import time

import psycopg

ROWS = 10_000


def flushes(db):
    """How often this connection has had the log written to the disk (fsync)."""
    db.execute("SELECT pg_stat_force_next_flush()")
    query = "SELECT sum(fsyncs) FROM pg_stat_io WHERE object = 'wal' AND backend_type = 'client backend'"
    return db.execute(query).fetchone()[0]


def load(db, size):
    for first in range(0, ROWS, size):
        with db.transaction():
            for i in range(first, first + size):
                row = [1000 + i, f"Customer {i}", f"customer{i}@example.com"]
                db.execute("INSERT INTO customers VALUES (%s, %s, %s)", row)


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    print(f"{'rows per transaction':>20}{'commits':>10}{'log flushes':>13}{'seconds':>9}")
    for size in (1, 10, 100, 1000, 10_000):
        before, start = flushes(db), time.perf_counter()
        load(db, size)
        seconds = time.perf_counter() - start
        print(f"{size:>20,}{ROWS // size:>10,}{flushes(db) - before:>13,}{seconds:>9.2f}")
        db.execute("DELETE FROM customers WHERE customer_id >= 1000")


if __name__ == "__main__":
    main()
