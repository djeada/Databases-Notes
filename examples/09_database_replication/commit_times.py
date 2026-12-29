"""How long does a commit take, and how many fit into a second?

python -m commit_times            # needs the standby of standby.py, and puts it at the end of a slow road
"""

import statistics
import threading
import time

import slow_link
import standby
from standby import PRIMARY, connect, one

LEVELS = ("off", "local", "remote_write", "on", "remote_apply")
ORDERS = "INSERT INTO orders VALUES (nextval('order_numbers'), 1, current_date, 'open')"
SALE = "UPDATE products SET stock = stock - 1 WHERE product_id = %s"
DISTANT = 10  # milliseconds in one direction, for the second table


def build_road(delay):
    """Replace the road and wait until the standby is synchronous again."""
    slow_link.stop()
    slow_link.start(delay)
    with connect() as db:
        while not one(db, "SELECT count(*) FROM pg_stat_replication WHERE sync_state = 'sync'"):
            time.sleep(0.05)


def commit_time(level, repeat=40):
    times = []
    with connect() as db:
        db.execute(f"SET synchronous_commit = {level}")
        for _ in range(repeat):
            start = time.perf_counter()
            db.execute(ORDERS)
            times.append(time.perf_counter() - start)
    return 1000 * statistics.median(times)


def commits_per_second(clients, statement, seconds=2):
    done = [0] * clients
    end = time.monotonic() + seconds

    def work(number):
        with connect() as db:
            while time.monotonic() < end:
                db.execute(statement, [1000 + number] if "%s" in statement else None)
                done[number] += time.monotonic() < end

    threads = [threading.Thread(target=work, args=[number]) for number in range(clients)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sum(done) / seconds


def main():
    slow_link.start(0)
    standby.follow("127.0.0.3")
    with connect() as db:
        db.execute("CREATE SEQUENCE IF NOT EXISTS order_numbers START 1000")
        db.execute(
            "INSERT INTO products SELECT i, 'Title ' || i, 1500, 1000000 FROM generate_series(1000, 1019) i"
        )
        db.execute("ALTER SYSTEM SET synchronous_standby_names = 'standby1'")
        db.execute("SELECT pg_reload_conf()")
    print("median commit time in ms")
    print("round trip" + "".join(f"{level:>14}" for level in LEVELS))
    for delay in (0, 1, 5, 10, 20, 40):
        build_road(delay)
        print(f"{2 * delay:7} ms" + "".join(f"{commit_time(level):14.2f}" for level in LEVELS))
    build_road(DISTANT)
    one_title = SALE.replace("%s", "1000")
    print(f"\ncommits per second at a round trip of {2 * DISTANT} ms, synchronous_commit = on")
    for text, clients, statement in (
        ("1 client", 1, SALE),
        ("20 clients, 20 titles", 20, SALE),
        ("20 clients, one title", 20, one_title),
    ):
        print(f"{text:22} {commits_per_second(clients, statement):6.0f}")
    with connect() as db:
        db.execute("ALTER SYSTEM RESET synchronous_standby_names")
        db.execute("SELECT pg_reload_conf()")
    standby.follow(PRIMARY)
    slow_link.stop()


if __name__ == "__main__":
    main()
