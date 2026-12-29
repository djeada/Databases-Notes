"""Four ways in which one SQLite connection gets in the way of another.

python -m busy_or_deadlock   # needs only Python 3.11 or newer

Every connection is ready to wait for one second. The program prints how long it really waited.
"""

import os
import sqlite3
import tempfile
import threading
import time

PATIENCE = 1.0


def connect(name="shop.db", journal="DELETE"):
    db = sqlite3.connect(name, timeout=PATIENCE, isolation_level=None, check_same_thread=False)
    db.execute(f"PRAGMA journal_mode = {journal}")
    db.execute("CREATE TABLE IF NOT EXISTS products (product_id INTEGER PRIMARY KEY, stock INTEGER)")
    db.execute("INSERT OR IGNORE INTO products VALUES (10, 5), (20, 8)")
    return db


def attempt(db, statement):
    start = time.perf_counter()
    try:
        db.execute(statement)
        answer = "goes on"
    except sqlite3.OperationalError as error:
        answer = error.sqlite_errorname
    return answer, time.perf_counter() - start


def another_writer():
    a, b = connect(), connect()
    a.execute("BEGIN IMMEDIATE")
    threading.Timer(0.3, a.execute, ["COMMIT"]).start()
    return attempt(b, "BEGIN IMMEDIATE")


def both_have_read(journal):
    a, b = connect(journal=journal), connect(journal=journal)
    for db in (a, b):
        db.execute("BEGIN")
        db.execute("SELECT stock FROM products").fetchall()
    a.execute("UPDATE products SET stock = 4 WHERE product_id = 10")
    if journal == "WAL":
        a.execute("COMMIT")  # with the old journal A has to wait here until B has finished reading
    return attempt(b, "UPDATE products SET stock = 4 WHERE product_id = 10")


def two_files():
    connect("history.db").close()
    a, b = connect(), connect()
    for db, first in ((a, "main"), (b, "history")):
        db.execute("ATTACH 'history.db' AS history")
        db.execute("BEGIN")
        db.execute(f"UPDATE {first}.products SET stock = 4")
    other = threading.Thread(target=attempt, args=(a, "UPDATE history.products SET stock = 4"))
    other.start()
    result = attempt(b, "UPDATE main.products SET stock = 4")
    other.join()
    return result


def main():
    print(f"{'B wants to write, but':<47}{'answer':<23}after")
    for situation, function, arguments in (
        ("A is writing and commits after 0.3 s", another_writer, ()),
        ("both have read, and A has begun to write", both_have_read, ("DELETE",)),
        ("both have read, and A has written (WAL)", both_have_read, ("WAL",)),
        ("A and B have locked two files crosswise", two_files, ()),
    ):
        with tempfile.TemporaryDirectory() as folder:
            os.chdir(folder)
            answer, seconds = function(*arguments)
            print(f"{situation:<47}{answer:<23}{seconds:.1f} s")
            os.chdir("/")


if __name__ == "__main__":
    main()
