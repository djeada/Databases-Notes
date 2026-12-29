"""Prices live in PostgreSQL, and the pages of the shop read a copy from MongoDB. Do the two agree?

python -m two_stores crash     # 32 clients change 1,600 prices of 100 books, and some die on the way
python -m two_stores pause     # 200 changes per second; the relay can carry 600, but stands still for 4 s

Needs PostgreSQL on this computer and MongoDB at MONGODB_URL. Makes its own schema and its
own collection, both called "two_stores".
"""

import os
import random
import sys
import threading
import time

import psycopg
from pymongo import MongoClient, UpdateOne, WriteConcern

BOOKS, CHANGES, CLIENTS, DEATH = 100, 1_600, 32, 0.05
pages = MongoClient(os.environ["MONGODB_URL"]).two_stores.pages


def connect():
    options = "-c search_path=two_stores -c client_min_messages=warning"
    return psycopg.connect("host=127.0.0.1 user=shop dbname=shop", autocommit=True, options=options)


def start_again():
    with connect() as db:
        db.execute("DROP SCHEMA IF EXISTS two_stores CASCADE")
        db.execute("CREATE SCHEMA two_stores")
        db.execute("CREATE TABLE books (book_id int PRIMARY KEY, price_cents int NOT NULL)")
        db.execute("CREATE TABLE outbox (id bigserial PRIMARY KEY, book_id int, price_cents int)")
        db.execute("INSERT INTO books SELECT n, 1000 FROM generate_series(1, %s) AS n", (BOOKS,))
    pages.drop()
    pages.insert_many({"_id": n, "price_cents": 1000, "version": 0} for n in range(1, BOOKS + 1))


class Dead(Exception):
    """The program has been killed at this point."""


def travel():
    """Up to 20 ms on the way to the other server."""
    time.sleep(random.random() / 50)


def one_after_the_other(db, book, price, dies):
    db.execute("UPDATE books SET price_cents = %s WHERE book_id = %s", (price, book))
    if dies:
        raise Dead
    travel()
    pages.update_one({"_id": book}, {"$set": {"price_cents": price}})


def inside_the_transaction(db, book, price, dies):
    with db.transaction():
        db.execute("UPDATE books SET price_cents = %s WHERE book_id = %s", (price, book))
        travel()
        pages.update_one({"_id": book}, {"$set": {"price_cents": price}})
        if dies:
            raise Dead


def outbox(db, book, price, dies):
    with db.transaction():
        db.execute("UPDATE books SET price_cents = %s WHERE book_id = %s", (price, book))
        db.execute("INSERT INTO outbox (book_id, price_cents) VALUES (%s, %s)", (book, price))
        if dies:
            raise Dead


def relay(db, limit=100, dies=False, pages=pages):
    """Carry the oldest waiting changes over to MongoDB, and only then forget them."""
    rows = db.execute("SELECT id, book_id, price_cents FROM outbox ORDER BY id LIMIT %s", (limit,)).fetchall()
    if rows:
        pages.bulk_write(
            [
                UpdateOne(
                    {"_id": book, "version": {"$lt": number}},
                    {"$set": {"price_cents": price, "version": number}},
                )
                for number, book, price in rows
            ]
        )
        if dies:
            raise Dead
        db.execute("DELETE FROM outbox WHERE id = ANY(%s)", ([row[0] for row in rows],))
    return len(rows)


def differences():
    with connect() as db:
        prices = dict(db.execute("SELECT book_id, price_cents FROM books").fetchall())
    return sum(prices[page["_id"]] != page["price_cents"] for page in pages.find())


def change_prices(way, death):
    """Let the clients work; returns how many of them died and how many changes were carried over twice."""
    deaths, repeated, busy = [], [], threading.Event()

    def client(number):
        rng = random.Random(number)
        with connect() as db:
            for _ in range(CHANGES // CLIENTS):
                try:
                    way(db, rng.randint(1, BOOKS), rng.randint(500, 9_999), rng.random() < death)
                except Dead:
                    deaths.append(number)

    def carry():
        rng = random.Random(0)
        with connect() as db:
            while True:
                last_round = busy.is_set()
                try:
                    if relay(db, dies=rng.random() < 10 * death) == 0:
                        if last_round:
                            return
                        time.sleep(0.02)
                except Dead:
                    repeated.append(1)

    clients = [threading.Thread(target=client, args=(number,)) for number in range(CLIENTS)]
    carrier = threading.Thread(target=carry)
    for thread in [*clients, carrier]:
        thread.start()
    for thread in clients:
        thread.join()
    busy.set()
    carrier.join()
    return len(deaths), len(repeated)


def crash():
    print("                                    clients   relay     pages with")
    print("                                     killed  killed  a wrong price")
    for name, way, death in (
        ("one after the other", one_after_the_other, 0),
        ("one after the other", one_after_the_other, DEATH),
        ("MongoDB inside the transaction", inside_the_transaction, DEATH),
        ("outbox", outbox, DEATH),
    ):
        start_again()
        deaths, repeated = change_prices(way, death)
        print(f"{name:<32}{deaths:>11}{repeated:>8}{differences():>15}")


def pause(rate=200, seconds=12, still=(3, 7)):
    start_again()
    fast = pages.with_options(write_concern=WriteConcern(1))  # a busy disk shall not disturb the picture
    begin, waiting = time.monotonic(), []

    def carry():
        with connect() as db:
            db.execute("SET synchronous_commit = off")
            for tick in range(4 * seconds):
                time.sleep(max(0, begin + tick / 4 - time.monotonic()))
                if not still[0] <= tick / 4 < still[1]:
                    relay(db, limit=150, pages=fast)

    def count():
        with connect() as db:
            for tick in range(2 * seconds):
                time.sleep(max(0, begin + tick / 2 + 0.1 - time.monotonic()))
                waiting.append(db.execute("SELECT count(*) FROM outbox").fetchone()[0])

    def write(writer, writers=8):
        rng = random.Random(writer)
        with connect() as db:
            db.execute("SET synchronous_commit = off")
            for number in range(writer, rate * seconds, writers):
                time.sleep(max(0, begin + number / rate - time.monotonic()))
                outbox(db, rng.randint(1, BOOKS), rng.randint(500, 9_999), False)

    threads = [threading.Thread(target=write, args=(writer,)) for writer in range(8)]
    threads += [threading.Thread(target=carry), threading.Thread(target=count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    print("changes waiting, every half second:")
    for start in range(0, len(waiting), 12):
        print("".join(f"{count:5}" for count in waiting[start : start + 12]))


if __name__ == "__main__":
    {"crash": crash, "pause": pause}[sys.argv[1]]()
