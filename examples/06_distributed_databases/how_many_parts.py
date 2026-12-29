"""Cut the orders of the big shop into 1, 3, 12, 36, 157 and 1096 parts by date and count the pages read.

python -m how_many_parts          # needs the big shop in DATABASE_URL

One question names the date (the cancelled orders of December 2025), the other does not (all orders of Alice).
The last row is a table in one piece with an ordinary index on the date.
"""

import datetime
import os

import psycopg

FIRST, END = datetime.date(2023, 1, 1), datetime.date(2026, 1, 1)
MONTHS = [datetime.date(2023 + m // 12, m % 12 + 1, 1) for m in range(36)]
CUTS = {
    "nothing": [FIRST],
    "years": MONTHS[::12],
    "quarters": MONTHS[::3],
    "months": MONTHS,
    "weeks": [FIRST + datetime.timedelta(7 * n) for n in range(157)],
    "days": [FIRST + datetime.timedelta(n) for n in range(1096)],
}
DECEMBER = "SELECT count(*) FROM parts WHERE order_date >= '2025-12-01' AND status = 'cancelled'"
ALICE = "SELECT * FROM parts WHERE customer_id = 1"


def cut(db, borders):
    db.execute("DROP TABLE IF EXISTS parts")
    db.execute("CREATE TABLE parts (LIKE orders) PARTITION BY RANGE (order_date)")
    for number, (start, end) in enumerate(zip(borders, [*borders[1:], END])):
        db.execute(f"CREATE TABLE parts_{number} PARTITION OF parts FOR VALUES FROM ('{start}') TO ('{end}')")
    db.execute("INSERT INTO parts SELECT * FROM orders")
    db.execute("CREATE INDEX ON parts (customer_id)")
    db.execute("VACUUM ANALYZE parts")


def pages(db, query):
    """Pages that the execution of the query touches, in memory or not."""
    plan = db.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT json) {query}").fetchone()[0][0]["Plan"]
    return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]


def locks(db, query):
    """Tables and indexes that the query has to lock."""
    with db.transaction():
        db.execute(query)
        mine = "SELECT count(*) FROM pg_locks WHERE pid = pg_backend_pid() AND relation::regclass::text ~ '^parts'"
        return db.execute(mine).fetchone()[0]


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        db.execute("SET max_parallel_workers_per_gather = 0")
        print("cut by     parts   pages read for         locks for")
        print("                   December     Alice      Alice")
        for name, borders in [*CUTS.items(), ("(index)", [FIRST])]:
            cut(db, borders)
            if name == "(index)":
                db.execute("CREATE INDEX ON parts (order_date)")
            row = (pages(db, DECEMBER), pages(db, ALICE), locks(db, ALICE))
            print(f"{name:9} {len(borders):6,} {row[0]:10,} {row[1]:9,} {row[2]:10,}")


if __name__ == "__main__":
    main()
