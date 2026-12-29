"""Sell books through 1, 2, 4, ... 90 connections that are always busy, and look at speed and waiting.

python -m pool_size          # needs PostgreSQL with the big shop, and pgbench

A few books are wanted far more often than the others, see sale.sql.
"""

import os
import re
import subprocess
import threading
from pathlib import Path

import psycopg

SECONDS = 2
WAITING = """
    SELECT count(*) FILTER (WHERE wait_event_type = 'Lock') FROM pg_stat_activity
    WHERE application_name = 'pgbench'"""


def sell(connections):
    script = Path(__file__).with_name("sale.sql")
    command = ["pgbench", "-n", "-f", script, "-T", SECONDS, "-c", connections, "-j", min(connections, 4)]
    done = subprocess.run([str(word) for word in command], capture_output=True, text=True, check=True)
    return tuple(
        float(re.search(rf"{word} = ([\d.]+)", done.stdout)[1]) for word in ("tps", "latency average")
    )


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("CREATE SEQUENCE IF NOT EXISTS new_order START 2000000")
    db.execute("UPDATE products SET stock = 1000000")
    db.execute("VACUUM ANALYZE products")
    print("connections   sales per second   time of a sale   waiting for a lock")
    for connections in (1, 2, 4, 8, 16, 32, 64, 90):
        counts, done = [], threading.Event()

        def watch(counts=counts, done=done):
            while not done.wait(0.05):
                counts.append(db.execute(WAITING).fetchone()[0])

        watcher = threading.Thread(target=watch)
        watcher.start()
        speed, latency = sell(connections)
        done.set()
        watcher.join()
        blocked = sum(counts) / len(counts)
        print(f"{connections:>11}{speed:>19,.0f}{latency:>14.1f} ms{blocked:>21.0f}")


if __name__ == "__main__":
    main()
