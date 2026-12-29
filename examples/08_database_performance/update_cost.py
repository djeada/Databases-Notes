"""Complete 100,000 open orders, 1,000 in each statement, on tables that differ only in one thing.

python -m update_cost          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import os

import psycopg

VARIANTS = [
    ("full pages", 100, None),
    ("10% of each page free", 90, None),
    ("index on order_date", 100, "(order_date)"),
    ("index on status", 100, "(status)"),
    ("index on open orders", 100, "(customer_id) WHERE status = 'open'"),
]


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)

    def value(query):
        return db.execute(query).fetchone()[0]

    print("table                    HOT updates   indexes before   after     log")
    for label, fillfactor, index in VARIANTS:
        options = f"fillfactor = {fillfactor}, autovacuum_enabled = off"
        db.execute(f"CREATE TABLE some_orders (LIKE orders) WITH ({options})")
        db.execute("""INSERT INTO some_orders SELECT order_id, customer_id, order_date, 'open'
                      FROM orders WHERE order_id <= 100000""")
        db.execute("ALTER TABLE some_orders ADD PRIMARY KEY (order_id)")
        if index:
            db.execute(f"CREATE INDEX ON some_orders {index}")
        db.execute("VACUUM ANALYZE some_orders")
        db.execute("CHECKPOINT")
        before, start = (
            value("SELECT pg_indexes_size('some_orders')"),
            value("SELECT pg_current_wal_insert_lsn()"),
        )
        for part in range(100):
            db.execute(f"UPDATE some_orders SET status = 'completed' WHERE order_id % 100 = {part}")
        log = value(f"SELECT pg_wal_lsn_diff(pg_current_wal_insert_lsn(), '{start}')::float")
        db.execute("SELECT pg_stat_force_next_flush()")
        hot = value("SELECT n_tup_hot_upd FROM pg_stat_user_tables WHERE relname = 'some_orders'")
        after = value("SELECT pg_indexes_size('some_orders')")
        print(
            f"{label:<24}{hot / 1000:>10.0f} %{before / 1e6:>14.1f} MB{after / 1e6:>5.1f} MB{log / 1e6:>5.0f} MB"
        )
        db.execute("DROP TABLE some_orders")


if __name__ == "__main__":
    main()
