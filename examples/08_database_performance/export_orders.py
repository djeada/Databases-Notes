"""Read a million orders in four ways and watch the memory of the program.

python -m export_orders          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import multiprocessing
import os
import resource
import time

import psycopg

QUERY = "SELECT order_id, customer_id, order_date, status FROM orders ORDER BY order_id"


def fetchall(db):
    yield from db.execute(QUERY).fetchall()


def loop(db):
    yield from db.execute(QUERY)


def server_side_cursor(db):
    with db.cursor(name="export") as cursor:
        cursor.itersize = 1000
        yield from cursor.execute(QUERY)


def copy(db):
    with db.cursor() as cursor, cursor.copy(f"COPY ({QUERY}) TO STDOUT") as lines:
        yield from lines


def megabytes():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def measure(method, answer):
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"))
    db.execute("SET max_parallel_workers_per_gather = 0")
    before, start, first, count = megabytes(), time.perf_counter(), None, 0
    for _ in method(db):
        first = first or time.perf_counter() - start
        count += 1
    answer.put((count, first, time.perf_counter() - start, megabytes() - before))


def main():
    print("method                rows   first after   all after   memory")
    context = multiprocessing.get_context("spawn")  # a new process for each, with its own memory
    for method in (fetchall, loop, server_side_cursor, copy):
        answer = context.Queue()
        process = context.Process(target=measure, args=(method, answer))
        process.start()
        count, first, total, memory = answer.get()
        process.join()
        print(f"{method.__name__:<19}{count:>7}{first:>11.3f} s{total:>10.1f} s{memory:>6.0f} MB")


if __name__ == "__main__":
    main()
