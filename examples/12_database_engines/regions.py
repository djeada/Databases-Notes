"""How long do reads and commits take in a database that spans three regions?

    python -m regions

Nine nodes run on this computer, three per region. "cockroach demo --global" delays the messages
between the regions as if they were in Europe and on both coasts of the United States. There are
two databases with the same table. One has to survive the failure of a zone, a data center, the
other one that of a whole region. Both live in us-east1.
"""

import itertools
import statistics
import threading
import time

from cluster import cluster, wait_for_copies

HOME, OTHERS = "us-east1", ("us-west1", "europe-west1")
NODES = {"us-east1": 1, "us-west1": 4, "europe-west1": 7}
GOALS = {"zone": 3, "region": 5}  # and the number of voting copies
number = itertools.count(1)


def read(session):
    session.execute("SELECT * FROM orders WHERE order_id = 0")


def insert(session):
    session.execute("INSERT INTO orders VALUES (%s, 1)", (next(number),))


def transaction(session):
    with session.transaction():
        read(session)
        insert(session)
        insert(session)


def milliseconds(action, session, times=7):
    results = []
    for _ in range(times):
        start = time.perf_counter()
        action(session)
        results.append(1000 * (time.perf_counter() - start))
    return statistics.median(results)


def bestseller(connect, database, seconds=4, buyers=8):
    """Eight buyers want the same book, in the home region. How many sales per second?"""
    sold, end = [], time.monotonic() + seconds

    def buy():
        with connect(NODES[HOME], database) as session:
            while time.monotonic() < end:
                session.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")
                sold.append(1)

    threads = [threading.Thread(target=buy) for _ in range(buyers)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return len(sold) / seconds


def main():
    with cluster(9, "--global") as connect:
        admin = connect()
        for goal in GOALS:
            regions = ", ".join(f'"{region}"' for region in OTHERS)
            admin.execute(f'CREATE DATABASE {goal} PRIMARY REGION "{HOME}" REGIONS {regions}')
            admin.execute(f"ALTER DATABASE {goal} SURVIVE {goal} FAILURE")
            admin.execute(f"CREATE TABLE {goal}.orders (order_id INT PRIMARY KEY, customer_id INT)")
            admin.execute(f"CREATE TABLE {goal}.products (product_id INT PRIMARY KEY, stock INT)")
            admin.execute(f"INSERT INTO {goal}.orders VALUES (0, 1)")
            admin.execute(f"INSERT INTO {goal}.products VALUES (20, 1000000)")
        for goal, copies in GOALS.items():
            wait_for_copies(admin, f"{goal}.orders", copies)
            wait_for_copies(admin, f"{goal}.products", copies)
        time.sleep(5)

        print("milliseconds                       read   insert   transaction")
        for goal in GOALS:
            for region, node in NODES.items():
                session = connect(node, goal)
                times = [milliseconds(action, session) for action in (read, insert, transaction)]
                print(f"survives a {goal:<8}{region:<14}{times[0]:6.0f}{times[1]:9.0f}{times[2]:14.0f}")
        for goal in GOALS:
            print(f"survives a {goal:<8}sales of one book per second: {bestseller(connect, goal):5.0f}")


if __name__ == "__main__":
    main()
