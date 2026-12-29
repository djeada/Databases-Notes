"""Ask an engine three questions of the shop and print the times.

    python -m same_questions

    lookup   one order by its number, in microseconds (median of 2,000 random ones)
    commit   one new order that is safe on the disk, in microseconds (median of 300)
    report   the sales of each book over all 1.8 million order lines, in milliseconds: the best
             of all tries in 5 seconds, since other work on the computer can only add time

Which engine it is follows from DATABASE_URL or REDIS_URL; without both it is ClickHouse on this
computer. SQLite, PostgreSQL and MySQL have the big shop already. ClickHouse gets the same tables here, and
Redis a million orders of the same shape.
"""

import os
import random
import sqlite3
import statistics
import time
import urllib.request

BIG, NEW = "big_shop", 5_000_000
LOOKUP = "SELECT * FROM orders WHERE order_id = {}"
INSERT = "INSERT INTO orders VALUES ({}, 1, '2026-01-05', 'open')"
REPORT = "SELECT product_id, sum(quantity * unit_price_cents) FROM order_items GROUP BY product_id"


def median(action, arguments):
    times = []
    for argument in arguments:
        begin = time.perf_counter()
        action(argument)
        times.append(time.perf_counter() - begin)
    return statistics.median(times)


def best(action, argument, seconds=5):
    times, end = [], time.perf_counter() + seconds
    while len(times) < 3 or time.perf_counter() < end:
        times.append(median(action, [argument]))
    return min(times)


def relational():
    """SQLite, PostgreSQL or MySQL"""
    url = os.environ["DATABASE_URL"]
    if url.startswith("sqlite"):
        db, name = sqlite3.connect(url.removeprefix("sqlite:///"), autocommit=True), "SQLite"
    elif url.startswith("postgres"):
        import psycopg

        db, name = psycopg.connect(url, autocommit=True), "PostgreSQL"
    else:
        import pymysql

        db, name = (
            pymysql.connect(unix_socket=url.split("=")[-1], user="root", database="shop", autocommit=True),
            "MySQL",
        )
    cursor = db.cursor()

    def ask(sql):
        cursor.execute(sql)
        return cursor.fetchall() if cursor.description else None

    return name, ask


def clickhouse():
    def ask(sql):
        with urllib.request.urlopen("http://127.0.0.1:8123/?database=shop", sql.encode()) as answer:
            return answer.read()

    ask(
        "CREATE TABLE orders (order_id UInt32, customer_id UInt32, order_date Date, status String)"
        " ORDER BY order_id"
    )
    ask(
        "CREATE TABLE order_items (order_id UInt32, line_number UInt8, product_id UInt32, quantity UInt32,"
        " unit_price_cents UInt32) ORDER BY (order_id, line_number)"
    )
    for table in ("orders", "order_items"):
        ask(f"INSERT INTO {table} SELECT * FROM file('{BIG}/{table}.csv')")
        ask(f"OPTIMIZE TABLE {table} FINAL")
    return "ClickHouse", ask


def redis():
    """An order is a string under its number. There are no tables, so there is no report."""
    import redis

    db = redis.Redis(unix_socket_path=os.environ["REDIS_URL"].removeprefix("unix://"))
    for first in range(1, 1_000_001, 10_000):  # a million orders of the same shape as in the shop
        numbers = range(first, first + 10_000)
        db.mset({f"order:{number}": f"{number % 50_000 + 1},2025-01-10,completed" for number in numbers})
    db.config_set("appendonly", "yes")
    db.config_set("appendfsync", "always")  # as safe as the commit of the others
    while db.info("persistence")["aof_rewrite_in_progress"]:
        time.sleep(0.2)
    return db


def main():
    places = random.Random(1).sample(range(1, 1_000_001), 2000)
    if "REDIS_URL" in os.environ:
        db, name, report = redis(), "Redis", None
        lookup = median(lambda number: db.get(f"order:{number}"), places)
        commit = median(lambda number: db.set(f"order:{number}", "1,2026-01-05,open"), range(NEW, NEW + 300))
    else:
        name, ask = relational() if "DATABASE_URL" in os.environ else clickhouse()
        lookup = median(lambda number: ask(LOOKUP.format(number)), places)
        commit = median(lambda number: ask(INSERT.format(number)), range(NEW, NEW + 300))
        report = best(ask, REPORT)
    last = f"{report * 1e3:8.0f} ms" if report else f"{'-':>11}"
    print(f"{name:<11}{lookup * 1e6:8.0f} µs{commit * 1e6:9.0f} µs{last}")


if __name__ == "__main__":
    main()
