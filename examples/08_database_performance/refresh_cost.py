"""Refresh a materialized view with 390,000 rows after a single new order, in three ways.

python -m refresh_cost      # needs PostgreSQL with the big shop
"""

import os

import psycopg

SALES = """
CREATE MATERIALIZED VIEW {name} AS
SELECT o.order_date AS day, i.product_id, sum(i.quantity) AS copies,
       sum(i.quantity * i.unit_price_cents) AS cents {more}
FROM orders AS o JOIN order_items AS i USING (order_id)
WHERE o.status <> 'cancelled' GROUP BY o.order_date, i.product_id;
CREATE UNIQUE INDEX ON {name} (day, product_id)"""


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    print("                                 rows written        log   file after")
    for number, (name, how, more) in enumerate(
        (
            ("plain", "", ""),
            ("concurrently", "CONCURRENTLY", ""),
            ("concurrently, with now()", "CONCURRENTLY", ", now() AS refreshed_at"),
        ),
        1,
    ):
        view = f"book_sales_{number}"
        db.execute(f"DROP MATERIALIZED VIEW IF EXISTS {view}")
        db.execute(SALES.format(name=view, more=more))
        db.execute(f"VACUUM ANALYZE {view}")
        order = 2_000_000 + number
        db.execute("INSERT INTO orders VALUES (%s, 1, '2025-12-31', 'open') ON CONFLICT DO NOTHING", [order])
        db.execute("INSERT INTO order_items VALUES (%s, 1, 20, 1, 2500) ON CONFLICT DO NOTHING", [order])
        count = "SELECT n_tup_ins + n_tup_upd FROM pg_stat_all_tables WHERE relname = %s"
        db.execute("SELECT pg_stat_force_next_flush()")
        (before,) = db.execute(count, [view]).fetchone()
        db.execute("CHECKPOINT")
        (start,) = db.execute("SELECT pg_current_wal_insert_lsn()").fetchone()
        db.execute(f"REFRESH MATERIALIZED VIEW {how} {view}")
        (log,) = db.execute("SELECT pg_current_wal_insert_lsn() - %s::pg_lsn", [start]).fetchone()
        db.execute("SELECT pg_stat_force_next_flush()")
        (after,) = db.execute(count, [view]).fetchone()
        (size,) = db.execute("SELECT pg_relation_size(%s::regclass)", [view]).fetchone()
        print(f"{name:<30} {after - before:14,} {float(log) / 1e6:7.1f} MB {size / 1e6:9.1f} MB")
        db.execute(f"DROP MATERIALIZED VIEW {view}")
        db.execute("DELETE FROM order_items WHERE order_id = %s", [order])
        db.execute("DELETE FROM orders WHERE order_id = %s", [order])


if __name__ == "__main__":
    main()
