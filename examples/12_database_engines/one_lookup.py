"""How long does the smallest question take? 20,000 lookups by primary key, one at a time.

    python -m one_lookup

The program is the same for SQLite and PostgreSQL; DATABASE_URL says which one it asks.
"""

import os
import random
import sqlite3
import time

LOOKUPS = 20_000


def connect(url):
    if url.startswith("sqlite"):
        return sqlite3.connect(url.removeprefix("sqlite:///"), autocommit=True), "SQLite", "?"
    import psycopg

    return psycopg.connect(url, autocommit=True), "PostgreSQL", "%s"


def main():
    db, name, mark = connect(os.environ["DATABASE_URL"])
    question = f"SELECT title, stock FROM products WHERE product_id = {mark}"
    products = random.Random(1).choices((10, 20, 30), k=LOOKUPS)
    cursor = db.cursor()
    begin = time.perf_counter()
    for product in products:
        cursor.execute(question, [product]).fetchone()
    print(f"{name}: {(time.perf_counter() - begin) / LOOKUPS * 1e6:.1f} microseconds per question")


if __name__ == "__main__":
    main()
