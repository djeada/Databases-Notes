"""Try every pair of row locks in PostgreSQL, and look up which lock a statement takes.

python -m who_waits          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os

import psycopg
from psycopg.errors import LockNotAvailable

MODES = ["FOR KEY SHARE", "FOR SHARE", "FOR NO KEY UPDATE", "FOR UPDATE"]
STATEMENTS = [
    "SELECT * FROM products WHERE product_id = 30",
    "INSERT INTO order_items VALUES (102, 2, 30, 1, 1800)",
    "UPDATE products SET stock = 7 WHERE product_id = 30",
    "UPDATE products SET product_id = 31 WHERE product_id = 30",
    "DELETE FROM products WHERE product_id = 30",
]


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"))


def main():
    first, second = connect(), connect()
    row = "SELECT * FROM products WHERE product_id = 30 "

    print(f"{'lock held':<19}" + "".join(f"{mode:<19}" for mode in ["SELECT", *MODES]).rstrip())
    for held in MODES:
        first.execute(row + held)
        answers = []
        for wanted in ["", *MODES]:
            try:
                second.execute(row + (wanted and wanted + " NOWAIT"))
                answers.append("goes on")
            except LockNotAvailable:
                answers.append("waits")
            second.rollback()
        first.rollback()
        print(f"{held:<19}" + "".join(f"{answer:<19}" for answer in answers).rstrip())

    second.execute("CREATE EXTENSION IF NOT EXISTS pgrowlocks")
    second.commit()
    print(f"\n{'statement':<59}lock on the product's row")
    for statement in STATEMENTS:
        first.execute(statement)
        query = "SELECT modes FROM products p JOIN pgrowlocks('products') l ON l.locked_row = p.ctid"
        found = second.execute(query).fetchone()
        print(f"{statement:<59}{', '.join(found[0]) if found else 'none'}")
        first.rollback()
        second.rollback()


if __name__ == "__main__":
    main()
