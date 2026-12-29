"""Raise the price of 40,000 books in one command, and look at them meanwhile through another connection.

python -m half_done      # needs MongoDB at MONGODB_URL and PostgreSQL on 127.0.0.1

Prints how many books had the new price at each tenth of the time that the command took.
"""

import os
import threading
import time

import psycopg
from pymongo import MongoClient

BOOKS = 40_000
client = MongoClient(os.environ["MONGODB_URL"])
books = client.half_done.books


def watch(command, count):
    """Run the command in a thread and count the changed books until it has finished."""
    seen, begin = [(0, count())], time.monotonic()
    thread = threading.Thread(target=command)
    thread.start()
    while thread.is_alive():
        found = count()
        seen.append((time.monotonic() - begin, found))
    thread.join()
    total = time.monotonic() - begin
    seen.append((total, count()))
    # the first count after each tenth of the time
    return [next(found for moment, found in seen if moment >= total * tenth / 10) for tenth in range(11)]


def fill_mongo():
    books.drop()
    books.create_index("edition")
    books.insert_many({"_id": n, "price_cents": 1500, "edition": 1} for n in range(BOOKS))


def raise_mongo(session=None):
    books.update_many({}, {"$inc": {"price_cents": 100}, "$set": {"edition": 2}}, session=session)


def raise_mongo_together():
    with client.start_session() as session:
        session.with_transaction(raise_mongo)


def raise_postgres():
    with psycopg.connect(SHOP) as db:
        db.execute("UPDATE books SET price_cents = price_cents + 100, edition = 2")


SHOP = "host=127.0.0.1 user=shop dbname=shop"
rows = {}
for name, command in (("updateMany", raise_mongo), ("updateMany in a transaction", raise_mongo_together)):
    fill_mongo()
    rows["MongoDB, " + name] = watch(command, lambda: books.count_documents({"edition": 2}))
with psycopg.connect(SHOP, autocommit=True) as db:
    db.execute("DROP TABLE IF EXISTS books")
    db.execute(
        "CREATE TABLE books AS SELECT n AS book_id, 1500 AS price_cents, 1 AS edition "
        f"FROM generate_series(1, {BOOKS}) AS n"
    )
    db.execute("CREATE INDEX ON books (edition)")
    count = "SELECT count(*) FROM books WHERE edition = 2"
    rows["PostgreSQL, UPDATE"] = watch(raise_postgres, lambda: db.execute(count).fetchone()[0])
for name, seen in rows.items():
    print(f"{name}\n   ", *(f"{number:>6}" for number in seen))
