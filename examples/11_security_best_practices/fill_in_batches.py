"""Fill the new column ordered_at of a million orders, in one statement or in portions.

python -m fill_in_batches               # the real one: fills orders, can be stopped and started again
python -m fill_in_batches compare       # three ways on three copies of the table
"""

import os
import sys
import time

import psycopg

SIZE = 5000
FILL = """
    UPDATE {table} SET ordered_at = order_date::timestamp AT TIME ZONE 'Europe/Berlin'
    WHERE ordered_at IS NULL AND order_id BETWEEN {first} AND {last}"""


def dead_rows(db, table):
    db.execute("SELECT pg_stat_force_next_flush()")
    return db.execute(f"SELECT n_dead_tup FROM pg_stat_user_tables WHERE relname = '{table}'").fetchone()[0]


def fill(db, table="orders", size=SIZE, clean_every=20):
    """Go through the table by its key and commit after each portion.

    Return the seconds of the longest portion and the largest number of dead rows."""
    last = db.execute(f"SELECT max(order_id) FROM {table}").fetchone()[0]
    longest = dead = 0
    for number, first in enumerate(range(1, last + 1, size), 1):
        start = time.perf_counter()
        db.execute(FILL.format(table=table, first=first, last=first + size - 1))
        longest = max(longest, time.perf_counter() - start)
        if clean_every and number % clean_every == 0:
            dead = max(dead, dead_rows(db, table))
            db.execute(f"VACUUM (INDEX_CLEANUP on) {table}")
    return longest, max(dead, dead_rows(db, table))


def compare(db):
    ways = {
        "one statement": {"size": 10**9, "clean_every": 0},
        f"portions of {SIZE:,}": {"clean_every": 0},
        "and VACUUM after 20": {},
    }
    print(f"{'':20}{'seconds':>8}{'longest lock':>14}{'log':>9}{'dead rows':>12}{'file':>9}")
    for number, (name, options) in enumerate(ways.items(), 1):
        table = f"copy{number}"
        db.execute(f"CREATE TABLE {table} (LIKE orders INCLUDING ALL) WITH (autovacuum_enabled = off)")
        db.execute(f"INSERT INTO {table} SELECT * FROM orders")
        db.execute(f"VACUUM ANALYZE {table}")
        db.execute("CHECKPOINT")
        place, start = db.execute("SELECT pg_current_wal_lsn()").fetchone()[0], time.perf_counter()
        longest, dead = fill(db, table, **options)
        seconds = time.perf_counter() - start
        log = db.execute("SELECT (pg_current_wal_lsn() - %s::pg_lsn)::float", [place]).fetchone()[0]
        file = db.execute("SELECT pg_relation_size(%s)", [table]).fetchone()[0]
        numbers = f"{seconds:8.1f}{longest:12.2f} s{log / 1e6:6.0f} MB{dead:12,}{file / 1e6:6.0f} MB"
        print(f"{name:20}{numbers}")
        db.execute(f"DROP TABLE {table}")


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as shop:
        if sys.argv[1:] == ["compare"]:
            compare(shop)
        else:
            print(f"filled, longest portion {1000 * fill(shop)[0]:.0f} ms")
