"""How much log does PostgreSQL write for 1,000 new orders, with more and more indexes?

python -m insert_cost          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import os

import psycopg

INSERT = """
    EXPLAIN (ANALYZE, WAL, FORMAT JSON)
    INSERT INTO orders
    SELECT 1000000 + n, 1 + n * 7919 % 50000, '2026-01-01', 'open' FROM generate_series(1, 1000) AS n"""
INDEXES = ["order_date", "status, order_date", "customer_id"]


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    print("indexes                     log records   whole pages     log")
    label = "primary key"
    for number, columns in enumerate([None, *INDEXES]):
        if columns:
            db.execute(f"CREATE INDEX extra{number} ON orders ({columns})")
            label = f"+ ({columns})"
        db.execute("VACUUM orders")
        db.execute("CHECKPOINT")
        plan = db.execute(INSERT).fetchone()[0][0]["Plan"]
        kilobytes = plan["WAL Bytes"] / 1000
        print(f"{label:<28}{plan['WAL Records']:>11}{plan['WAL FPI']:>14}{kilobytes:>8,.0f} kB")
        db.execute("DELETE FROM orders WHERE order_id > 1000000")
    for number in range(1, len(INDEXES) + 1):
        db.execute(f"DROP INDEX extra{number}")
    db.execute("VACUUM orders")


if __name__ == "__main__":
    main()
