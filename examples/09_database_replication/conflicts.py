"""Two sites change prices at random. How many titles end up with two different prices?

python -m conflicts               # after two_sites.py
"""

import math
import random
import threading
import time

import slow_link
from standby import PRIMARY, STANDBY, connect, one

TITLES, RATE, SECONDS = 500, 1000, 5  # RATE is in updates per second at each site
ROADS = {PRIMARY: "127.0.0.4", STANDBY: "127.0.0.3"}  # each site reaches the other over a slow road


def follow(sites):
    """Each site subscribes to the changes that the other one makes itself."""
    for address, db in sites.items():
        db.execute("CREATE TABLE prices (title INTEGER PRIMARY KEY, cents INTEGER NOT NULL)")
        db.execute("INSERT INTO prices SELECT i, 0 FROM generate_series(1, %s) i", [TITLES])
        db.execute("CREATE PUBLICATION prices FOR TABLE prices")
    for address, db in sites.items():
        name, road = f"prices_{address[-1]}", f"host={ROADS[address]} user=shop dbname=shop"
        db.execute(
            f"CREATE SUBSCRIPTION {name} CONNECTION '{road}' PUBLICATION prices "
            "WITH (copy_data = false, origin = none)"
        )


def change_prices(address, start, done):
    """Both sites stop at the same moment. If one went on alone, its last changes could not collide."""
    with connect(address) as db:
        number = 0
        while time.monotonic() < start + SECONDS:
            time.sleep(max(0, start + number / RATE - time.monotonic()))
            values = (random.randrange(1000, 5000), random.randint(1, TITLES))
            db.execute("UPDATE prices SET cents = %s WHERE title = %s", values)
            number += 1
    done.append(number)


def settle(sites):
    """Each site sends a last change and waits until the other one has applied it."""
    marks = {address: -int(address[-1]) for address in sites}  # rows that nobody else changes
    for address, db in sites.items():
        marks[address] = one(
            db,
            "INSERT INTO prices VALUES (%s, 1) ON CONFLICT (title) DO UPDATE SET cents = prices.cents + 1 "
            "RETURNING cents",
            marks[address],
        )
    for address, mark in marks.items():
        (other,) = (db for name, db in sites.items() if name != address)
        query = "SELECT count(*) FROM prices WHERE title = %s AND cents = %s"
        while not one(other, query, -int(address[-1]), mark):
            time.sleep(0.05)


def main():
    slow_link.start(0)
    sites = {address: connect(address) for address in ROADS}
    follow(sites)
    print("one way   updates    share of titles with two prices")
    print("   (ms)               expected    found")
    for delay in (5, 20, 50, 100, 200):
        slow_link.stop()
        slow_link.start(delay)
        settle(sites)
        start, done = time.monotonic() + 0.2, []
        writers = [threading.Thread(target=change_prices, args=(address, start, done)) for address in sites]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join()
        settle(sites)
        berlin, lisbon = (dict(db.execute("SELECT title, cents FROM prices")) for db in sites.values())
        found = sum(berlin[title] != lisbon[title] for title in berlin if title > 0) / TITLES
        rate = sum(done) / 2 / SECONDS  # what a site has really managed, on a busy computer less than RATE
        expected = 1 - math.exp(-rate / TITLES * delay / 1000)
        print(f"{delay:7} {sum(done):9,} {expected:12.1%} {found:8.1%}")
    slow_link.stop()


if __name__ == "__main__":
    main()
