"""Insert 5,000 rows in batches of different sizes, over a network with 1 ms for a round trip.

python -m batch_size          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import time

import psycopg
from slow_network import slow_network

ROWS = 5_000
CREATE = "CREATE TEMP TABLE views (view_id INTEGER, customer_id INTEGER, product_id INTEGER, seconds INTEGER)"
DATA = [(n, 1 + n * 7919 % 50_000, 10 + 10 * (n % 500), n % 60) for n in range(ROWS)]


def in_batches(size):
    def insert(db):
        for start in range(0, ROWS, size):
            batch = DATA[start : start + size]
            places = ", ".join(["(%s, %s, %s, %s)"] * len(batch))
            db.execute(f"INSERT INTO views VALUES {places}", [value for row in batch for value in row])

    return insert


def executemany(db):
    db.cursor().executemany("INSERT INTO views VALUES (%s, %s, %s, %s)", DATA)


def copy(db):
    with db.cursor().copy("COPY views FROM STDIN") as rows:
        for row in DATA:
            rows.write_row(row)


def main():
    methods = {f"{size} per statement": in_batches(size) for size in (1, 10, 100, 1000, 5000)}
    methods |= {"executemany": executemany, "COPY": copy}
    print("rows                   round trips   seconds")
    with slow_network(0.001) as line:
        for name, insert in methods.items():
            db = psycopg.connect(line.url, autocommit=True, prepare_threshold=None)
            db.execute(CREATE)
            with db.transaction():
                before, start = line.round_trips, time.perf_counter()
                insert(db)
                seconds = time.perf_counter() - start
                trips = line.round_trips - before
                assert db.execute("SELECT count(*) FROM views").fetchone() == (ROWS,)
            print(f"{name:<23}{trips:>11}{seconds:>10.3f}")
            db.close()


if __name__ == "__main__":
    main()
