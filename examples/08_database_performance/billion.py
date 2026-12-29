"""What does the table orders need with a million, ten million and a billion rows?

python -m billion           # needs PostgreSQL with the big shop and 800 MB of disk

Sizes are calculated from the bytes of a row and of an index entry. A million and ten million
rows are measured as well. The times for a billion are those for ten million times a hundred.
"""

import os
import time

import psycopg

PAGE, ROW, ENTRY = 8192 - 24, 52, 20  # usable bytes of a page; bytes of an order, of an index entry
LEAF, INNER = int(0.9 * (PAGE - 16) / ENTRY), int(0.7 * (PAGE - 16) / ENTRY)
STEPS = {
    "find one order": "SELECT * FROM {t} WHERE order_id = 777777",
    "count all orders": "SELECT count(status) FROM {t}",
    "add a column with a default": "ALTER TABLE {t} ADD COLUMN gift BOOLEAN NOT NULL DEFAULT false",
    "index on the customer": "CREATE INDEX ON {t} (customer_id)",
    "change order_id to BIGINT": "ALTER TABLE {t} ALTER COLUMN order_id TYPE BIGINT",
}


def calculated(rows):
    """Pages of the table, pages of the index on order_id, and the levels of the index."""
    level = -(-rows // LEAF)
    pages, levels = level, 1
    while level > 1:
        level = -(-level // INNER)
        pages, levels = pages + level, levels + 1
    return -(-rows // (PAGE // ROW)), pages, levels


def measured(db, table):
    size = "SELECT pg_relation_size(%s::regclass) / 8192"
    (pages,), (index,) = (db.execute(size, [name]).fetchone() for name in (table, f"{table}_pkey"))
    (level,) = db.execute("SELECT tree_level FROM pgstatindex(%s)", [f"{table}_pkey"]).fetchone()
    return pages, index, level + 1


def seconds(db, statement):
    start = time.perf_counter()
    db.execute(statement)
    return time.perf_counter() - start


def show(duration):
    if duration < 0.01:
        return f"{1000 * duration:.1f} ms"
    return f"{duration:.2f} s" if duration < 60 else f"{duration / 60:.0f} min"


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    db.execute("SET max_parallel_maintenance_workers = 0")
    db.execute("CREATE EXTENSION IF NOT EXISTS pgstattuple")
    times = {}
    print("orders                      table pages   index pages   levels   together")
    for rows in (10**6, 10**7, 10**9):
        table = f"orders_{rows}"
        if rows < 10**9:
            db.execute(f"CREATE UNLOGGED TABLE {table} (LIKE orders)")
            db.execute(
                f"INSERT INTO {table} SELECT order_id + {10**6} * n, customer_id, order_date, status"
                f" FROM generate_series(0, {rows // 10**6 - 1}) AS n, orders WHERE order_id <= {10**6} ORDER BY n, order_id"
            )
            db.execute(f"ALTER TABLE {table} ADD PRIMARY KEY (order_id)")
            db.execute(f"VACUUM ANALYZE {table}")
        for how, (pages, index, levels) in (
            ("calculated", calculated(rows)),
            ("measured", measured(db, table) if rows < 10**9 else (0, 0, 0)),
        ):
            if pages:
                size = (pages + index) * 8192 / 1e9
                print(f"{rows:13,} {how:<11} {pages:13,} {index:13,} {levels:8} {size:7.2f} GB")
        if rows < 10**9:
            db.execute(f"SELECT count(status) FROM {table}")
            times[rows] = {name: seconds(db, sql.format(t=table)) for name, sql in STEPS.items()}
            db.execute(f"DROP TABLE {table}")
    print("\n                               1 million   10 million   a billion")
    for name in STEPS:
        small, large = times[10**6][name], times[10**7][name]
        huge = 100 * large if large > 0.1 else large
        print(f"{name:<28} {show(small):>11} {show(large):>12} {show(huge):>11}")


if __name__ == "__main__":
    main()
