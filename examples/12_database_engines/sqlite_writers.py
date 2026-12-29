"""How many orders per second can one SQLite file take, and who has to wait?

    python -m sqlite_writers

More and more processes sell books. Each has its own connection and its own product, so nobody
wants a row that another one has. In the second experiment the program thinks for 5 ms between
the beginning of the transaction and its end. Every line is the best of three runs of a second,
because other programs use the same disk.
"""

import multiprocessing as mp
import shutil
import sqlite3
import time
from pathlib import Path

SECONDS, RUNS = 1, 3


def connect():
    db = sqlite3.connect("race.db", autocommit=True, timeout=60)
    db.execute("PRAGMA synchronous = FULL")
    return db


def sell(product, thinking, start, results):
    db = connect()
    start.wait()
    sold, longest, end = 0, 0.0, time.monotonic() + SECONDS
    while (begin := time.monotonic()) < end:
        db.execute("BEGIN IMMEDIATE")
        longest = max(longest, time.monotonic() - begin)
        time.sleep(thinking)
        db.execute("UPDATE products SET stock = stock + 1 WHERE product_id = ?", [product])
        db.execute("COMMIT")
        sold += 1
    results.put((sold, longest))


def experiment(writers, thinking):
    for file in Path().glob("race.db*"):
        file.unlink()
    shutil.copy("shop.db", "race.db")
    db = connect()
    db.execute("PRAGMA journal_mode = WAL")
    db.executemany(
        "INSERT INTO products VALUES (?, 'Chess Stories', 1200, 0)", [[1000 + n] for n in range(writers)]
    )
    start, results = mp.Barrier(writers), mp.Queue()
    crowd = [mp.Process(target=sell, args=(1000 + n, thinking, start, results)) for n in range(writers)]
    for process in crowd:
        process.start()
    answers = [results.get() for _ in crowd]
    for process in crowd:
        process.join()
    return sum(sold for sold, _ in answers) / SECONDS, 1000 * max(wait for _, wait in answers)


def main():
    print("          short transactions             5 ms of work inside")
    print("writers   commits/s   longest wait       commits/s   longest wait")
    for writers in (1, 2, 4, 8, 16):
        short, thoughtful = (
            max(experiment(writers, thinking) for _ in range(RUNS)) for thinking in (0, 0.005)
        )
        print(
            f"{writers:>7} {short[0]:>11,.0f} {short[1]:>11,.0f} ms {thoughtful[0]:>15,.0f} {thoughtful[1]:>11,.0f} ms"
        )


if __name__ == "__main__":
    main()
