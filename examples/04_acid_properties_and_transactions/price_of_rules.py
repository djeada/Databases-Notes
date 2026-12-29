"""Insert 300,000 order lines into tables with more and more rules and measure what the rules cost.

python -m price_of_rules          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os
import statistics
import time

import psycopg

LINES = 300_000
RULES = [
    ("no rules", []),
    ("NOT NULL, CHECK", ["CHECK (quantity > 0)", "CHECK (unit_price_cents >= 0)"]),
    ("primary key", ["PRIMARY KEY (order_id, line_number)"]),
    ("reference to products", ["FOREIGN KEY (product_id) REFERENCES products"]),
    ("reference to orders", ["FOREIGN KEY (order_id) REFERENCES orders"]),
]
COLUMNS = ("order_id", "line_number", "product_id", "quantity", "unit_price_cents")


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute(
        f"INSERT INTO orders SELECT n, 1, '2025-01-14' FROM generate_series(1001, {1000 + LINES}) AS n"
    )
    insert = f"INSERT INTO lines SELECT n, 1, 10, 1, 1500 FROM generate_series(1001, {1000 + LINES}) AS n"
    seconds = {name: [] for name, _ in RULES}
    for _ in range(5):
        rules, kind = [], "INTEGER"
        for name, more in RULES:
            rules, kind = rules + more, "INTEGER NOT NULL" if rules + more else kind
            db.execute("DROP TABLE IF EXISTS lines")
            db.execute(f"CREATE TABLE lines ({', '.join([f'{c} {kind}' for c in COLUMNS] + rules)})")
            start = time.perf_counter()
            db.execute(insert)
            seconds[name].append(time.perf_counter() - start)
    before = 0
    print(f"{'and this rule too':<25}{'seconds':>8}{'more':>8}")
    for name, values in seconds.items():
        now = statistics.median(values)
        print(f"{name:<25}{now:>8.2f}{now - before:>8.2f}")
        before = now
    db.execute("DROP TABLE lines")
    db.execute("DELETE FROM orders WHERE order_id > 1000")


if __name__ == "__main__":
    main()
