"""Kill a PostgreSQL server while it accepts orders and count the confirmed orders that are gone.

python -m lost_commits 20         # 20 crashes with each setting of synchronous_commit

The program works on a server of its own in a temporary folder.
"""

import random
import sys
import threading
import time

import psycopg
from scratch_cluster import Cluster


def customer(server, setting, confirmed):
    """Order as fast as possible. An order is confirmed when the commit has been answered."""
    try:
        with server.connect() as db:
            db.execute(f"SET synchronous_commit = {setting}")
            while True:
                (number,) = db.execute("INSERT INTO orders DEFAULT VALUES RETURNING number").fetchone()
                confirmed[number] = time.monotonic()
    except psycopg.OperationalError:
        pass  # the server has been killed


def crash(server, setting, seconds):
    confirmed = {}
    with server.connect() as db:
        db.execute("DROP TABLE IF EXISTS orders")
        db.execute("CREATE TABLE orders (number BIGINT GENERATED ALWAYS AS IDENTITY)")
    thread = threading.Thread(target=customer, args=(server, setting, confirmed))
    thread.start()
    time.sleep(seconds)
    server.kill()
    thread.join()
    server.start()
    with server.connect() as db:
        found = {row[0] for row in db.execute("SELECT number FROM orders")}
    lost = [when for number, when in confirmed.items() if number not in found]
    return len(confirmed), len(lost), 1000 * (max(confirmed.values()) - min(lost)) if lost else 0


def main():
    crashes, dice = int(sys.argv[1]), random.Random(1)
    print(
        f"{'synchronous_commit':<20}{'crashes':>8}{'confirmed':>11}{'lost':>8}   lost in milliseconds, each crash"
    )
    with Cluster() as server:
        for setting in ("on", "off"):
            results = [crash(server, setting, 0.5 + dice.random() / 2) for _ in range(crashes)]
            confirmed, lost = (sum(result[i] for result in results) for i in (0, 1))
            windows = " ".join(f"{result[2]:.0f}" for result in results)
            print(f"{setting:<20}{crashes:>8}{confirmed:>11,}{lost:>8,}   {windows}")


if __name__ == "__main__":
    main()
