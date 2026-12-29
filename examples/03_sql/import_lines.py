"""Store a delivery note with 10,000 lines, 20 of them wrong, in three ways and count the work.

python -m import_lines          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os
import time

import psycopg

LINES = [(99 if i % 500 == 250 else 10, 1 + i % 5) for i in range(10_000)]  # there is no book 99
INSERT = "INSERT INTO delivery_lines (product_id, copies) VALUES (%s, %s)"


def transaction_per_line(db):
    for line in LINES:
        try:
            with db.transaction():  # BEGIN ... COMMIT
                db.execute(INSERT, line)
        except psycopg.errors.ForeignKeyViolation:
            pass


def savepoint_per_line(db):
    with db.transaction():
        for line in LINES:
            try:
                with db.transaction():  # inside another one: SAVEPOINT ... RELEASE
                    db.execute(INSERT, line)
            except psycopg.errors.ForeignKeyViolation:
                pass


def check_with_a_query(db):
    with db.transaction():
        db.execute("CREATE TEMP TABLE lines (product_id INTEGER, copies INTEGER) ON COMMIT DROP")
        with db.cursor().copy("COPY lines FROM STDIN") as copy:
            for line in LINES:
                copy.write_row(line)
        db.execute(
            """INSERT INTO delivery_lines (product_id, copies) SELECT product_id, copies FROM lines
               WHERE EXISTS (SELECT 1 FROM products WHERE products.product_id = lines.product_id)"""
        )


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("""CREATE TABLE delivery_lines (product_id INTEGER NOT NULL REFERENCES products (product_id),
                                        copies INTEGER NOT NULL CHECK (copies > 0))""")
    print(f"{'method':<24}{'stored':>8}{'transaction numbers':>21}{'seconds':>9}")
    for method in (transaction_per_line, savepoint_per_line, check_with_a_query):
        numbers = "SELECT pg_current_xact_id()::text::bigint"
        before, start = db.execute(numbers).fetchone()[0], time.perf_counter()
        method(db)
        seconds = time.perf_counter() - start
        used = db.execute(numbers).fetchone()[0] - before - 1  # the question uses one itself
        stored = db.execute("SELECT count(*) FROM delivery_lines").fetchone()[0]
        print(f"{method.__name__:<24}{stored:>8,}{used:>21,}{seconds:>9.2f}")
        db.execute("TRUNCATE delivery_lines")


if __name__ == "__main__":
    main()
