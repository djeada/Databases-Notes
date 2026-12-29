"""Count the stock of 500 shelves while books are moved from shelf to shelf.

python -m count_and_move     # needs PostgreSQL

A count reads the shelves in ten portions, which takes about 60 ms. Meanwhile eight connections
move single copies. No copy is ever added or lost, so every correct count finds 5,000.
"""

import concurrent.futures as cf
import os
import random
import threading
import time

import psycopg

SHELVES, COPIES, MOVERS, SECONDS = 500, 10, 8, 3
stop = threading.Event()


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)


def move(seed):
    """Move copies until the count is over. Returns the number of moves and the longest one."""
    chance, moves, longest = random.Random(seed), 0, 0
    with connect() as db:
        while not stop.is_set():
            pair = chance.sample(range(1, SHELVES + 1), 2)
            change = dict(zip(pair, (-1, 1)))
            start = time.perf_counter()
            with db.transaction():
                for shelf in sorted(pair):  # one order for all, so that there is no deadlock
                    db.execute(
                        "UPDATE shelves SET copies = copies + %s WHERE shelf = %s", [change[shelf], shelf]
                    )
            longest = max(longest, time.perf_counter() - start)
            moves += 1
            time.sleep(0.001)
    return moves, longest


def count(db, lock):
    total = 0
    for first in range(1, SHELVES + 1, 50):
        query = f"SELECT copies FROM shelves WHERE shelf BETWEEN %s AND %s ORDER BY shelf {lock}"
        total += sum(copies for (copies,) in db.execute(query, [first, first + 49]))
        time.sleep(0.005)
    return total


def trial(db, lock, level, seconds):
    """Count again and again while the movers work. Returns the totals, the moves and the longest move."""
    stop.clear()
    with cf.ThreadPoolExecutor(MOVERS) as pool:
        movers = [pool.submit(move, seed) for seed in range(MOVERS)]
        totals, end = [], time.perf_counter() + seconds
        while time.perf_counter() < end:
            if level:
                db.execute(f"BEGIN ISOLATION LEVEL {level}")
            totals.append(count(db, lock))
            if level:
                db.execute("COMMIT")
        stop.set()
        moves, longest = zip(*(mover.result() for mover in movers))
    return totals, sum(moves), max(longest)


def main():
    db = connect()
    db.execute("CREATE TABLE shelves (shelf INTEGER PRIMARY KEY, copies INTEGER NOT NULL)")
    db.execute("INSERT INTO shelves SELECT i, %s FROM generate_series(1, %s) i", [COPIES, SHELVES])
    trial(db, "", "READ COMMITTED", 1)  # to warm up
    print("the count uses               counts   wrong   moves   longest move (ms)")
    for name, lock, level in (
        ("no locks", "", "READ COMMITTED"),
        ("a shared lock per portion", "FOR SHARE", None),
        ("shared locks until the end", "FOR SHARE", "READ COMMITTED"),
        ("a snapshot", "", "REPEATABLE READ"),
    ):
        totals, moves, longest = trial(db, lock, level, SECONDS)
        wrong = sum(total != SHELVES * COPIES for total in totals)
        print(f"{name:<28}{len(totals):>7}{wrong:>8}{moves:>8}{1000 * longest:>20.0f}")


if __name__ == "__main__":
    main()
