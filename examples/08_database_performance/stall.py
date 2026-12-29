"""Block the shop for one second during a load test, and see who notices.

python -m stall          # needs PostgreSQL with the big shop, and pgbench
"""

import threading
import time

from pgbench_run import connect, fill_the_shelves, percentile, pgbench

SECONDS = 5


def lock_for_a_second():
    time.sleep(2)
    with connect() as db, db.transaction():
        db.execute("LOCK TABLE products")
        time.sleep(1)


def main():
    fill_the_shelves()
    print("clients            requests     median       95%       99%       max")
    for name, options in (("wait for answers", ["-c", 4]), ("come when they do", ["-c", 4, "-R", 500])):
        blocker = threading.Thread(target=lock_for_a_second)
        blocker.start()
        times = pgbench("shop", SECONDS, *options)
        blocker.join()
        marks = [percentile(times, p) for p in (50, 95, 99, 100)]
        print(f"{name:<18}{len(times):>9,}" + "".join(f"{ms:>7.1f} ms" for ms in marks))


if __name__ == "__main__":
    main()
