"""For each pair of columns: do rows with the same value in the first always agree in the second?

python -m dependencies        # reads the big shop below the folder BIG_SHOP

    =   the rule holds in the four lines of the small shop and in the 1.8 million of the big one
    x   the four lines agree with it, the big shop does not
    .   the four lines already contradict it
"""

import os
from pathlib import Path

import duckdb

COLUMNS = {
    "order_id": "order",
    "order_date": "date",
    "customer_id": "customer",
    "name": "name",
    "email": "email",
    "product_id": "book",
    "title": "title",
    "quantity": "copies",
}
SMALL = """
    SELECT * FROM (VALUES
        (101, '2025-01-10', 1, 'Alice', 'alice@example.com', 10, 'Database Basics', 2),
        (101, '2025-01-10', 1, 'Alice', 'alice@example.com', 20, 'SQL Practice', 1),
        (102, '2025-01-12', 1, 'Alice', 'alice@example.com', 10, 'Database Basics', 1),
        (103, '2025-01-12', 2, 'Bob', 'bob@example.com', 20, 'SQL Practice', 2)
    ) AS lines (order_id, order_date, customer_id, name, email, product_id, title, quantity)"""


def file(name):
    return f"read_csv('{next(Path(os.environ.get('BIG_SHOP', '.')).rglob(name + '.csv'))}') AS {name}"


def rules(db, table):
    """The set of pairs (first, second) for which no value of the first has two values of the second."""
    found = set()
    for first in COLUMNS:
        others = [column for column in COLUMNS if column != first]
        counts = ", ".join(f"min({c}) IS DISTINCT FROM max({c}) AS {c}" for c in others)
        broken = ", ".join(f"bool_or({c})" for c in others)
        row = db.execute(f"SELECT {broken} FROM (SELECT {counts} FROM {table} GROUP BY {first})").fetchone()
        found |= {(first, second) for second, contradiction in zip(others, row) if not contradiction}
    return found


def main():
    db = duckdb.connect()
    db.execute("SET threads = 2")
    db.execute(f"CREATE TABLE small AS {SMALL}")
    db.execute(
        f"""CREATE TABLE big AS SELECT {", ".join(COLUMNS)} FROM {file("order_items")} JOIN {file("orders")}
            USING (order_id) JOIN {file("customers")} USING (customer_id) JOIN {file("products")} USING (product_id)"""
    )
    small, big = rules(db, "small"), rules(db, "big")
    print(f"{'determines':<12}" + "".join(f"{name:>10}" for name in COLUMNS.values()))
    for first, name in COLUMNS.items():
        marks = [
            "" if first == c else "=" if (first, c) in big else "x" if (first, c) in small else "."
            for c in COLUMNS
        ]
        print(f"{name:<12}" + "".join(f"{mark:>10}" for mark in marks))
    lines = db.execute("SELECT count(*) FROM big").fetchone()[0]
    print(f"{len(small)} rules in 4 lines, {len(big)} are left in {lines:,} lines")


if __name__ == "__main__":
    main()
