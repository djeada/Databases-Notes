"""A complete drill: destroy a shop that is taking orders, restore it, check it, and take the time.

python -m restore_drill           # everything as planned
python -m restore_drill --gap     # one file in the middle of the archive has disappeared

Everything happens on a server of its own in a temporary folder. The archive is closed every two
seconds instead of every minute, so that the drill is short.
"""

import shutil
import sys
import time
from pathlib import Path

import psycopg

EXAMPLES = Path(__file__).resolve().parents[1]
sys.path.append(str(EXAMPLES / "04_acid_properties_and_transactions"))
from scratch_cluster import Cluster

FIRST = 300_001  # the number of the first order after the backup
HISTORY = """
CREATE ROLE webshop LOGIN;
GRANT SELECT, INSERT ON orders, order_items TO webshop;
INSERT INTO orders SELECT n, n % 3 + 1, '2025-12-31', 'completed' FROM generate_series(1000, 300000) AS n;
INSERT INTO order_items SELECT n, 1, 10, 1, 4599 FROM generate_series(1000, 300000) AS n;
"""


def order(db, number):
    with db.transaction():
        db.execute("INSERT INTO orders VALUES (%s, 1, '2026-01-06', 'open')", [number])
        db.execute("INSERT INTO order_items VALUES (%s, 1, 10, 1, 4599)", [number])


def sell(server, seconds):
    """Take orders for some seconds. Returns the time at which each of them was confirmed."""
    confirmed, end = {}, time.monotonic() + seconds
    with server.connect() as db:
        while time.monotonic() < end:
            number = FIRST + len(confirmed)
            order(db, number)
            confirmed[number] = time.monotonic()
            time.sleep(0.005)
    return confirmed


def restore(server, backup, archive):
    shutil.copytree(backup, server.data)
    server.data.chmod(0o700)
    yield "copy the files"
    with open(server.data / "postgresql.conf", "a") as file:
        file.write(f"archive_mode = off\nrestore_command = 'cp {archive}/%f %p'\n")
    (server.data / "recovery.signal").touch()
    server.start()
    with server.connect() as db:
        while db.execute("SELECT pg_is_in_recovery()").fetchone()[0]:
            time.sleep(0.01)
    yield "replay the log"


def checks(server):
    """Questions that only a healthy shop answers with yes."""
    with server.connect() as db:
        count, last = db.execute(
            "SELECT count(*), max(order_id) FROM orders WHERE order_id >= %s", [FIRST]
        ).fetchone()
        yield "no order is missing in between", count == last - FIRST + 1
        orphans = """SELECT count(*) FROM orders WHERE order_id >= 1000
            AND NOT EXISTS (SELECT FROM order_items WHERE order_items.order_id = orders.order_id)"""
        yield "every order has its lines", db.execute(orphans).fetchone()[0] == 0
    try:
        with psycopg.connect(f"host={server.folder} user=webshop dbname=postgres", autocommit=True) as shop:
            order(shop, last + 1)
        yield "the web shop can log in and sell", True
    except psycopg.Error:
        yield "the web shop can log in and sell", False
    socket = f"--host={server.folder}"
    server.run("pg_amcheck", "--username=shop", socket, "--install-missing", "--heapallindexed", "postgres")
    yield "tables and indexes fit together", True  # pg_amcheck would have ended with an error


def main():
    options = {"archive_mode": "on", "archive_timeout": "2s", "max_wal_size": "4GB"}
    with Cluster(**options) as server:
        archive, backup = server.folder / "archive", server.folder / "backup"
        archive.mkdir()
        server.run(
            "psql",
            "--username=shop",
            f"--host={server.folder}",
            "postgres",
            f"--file={EXAMPLES / 'shop.sql'}",
        )
        with server.connect() as db:
            db.execute(HISTORY)
            db.execute(f"ALTER SYSTEM SET archive_command = 'test ! -f {archive}/%f && cp %p {archive}/%f'")
            db.execute("SELECT pg_reload_conf()")
        server.run(
            "pg_basebackup",
            "--username=shop",
            f"--host={server.folder}",
            "--checkpoint=fast",
            f"--pgdata={backup}",
        )
        confirmed = sell(server, 9)

        crash = time.monotonic()
        server.kill()
        shutil.rmtree(server.data)  # the disk is gone, with the last part of the log
        if "--gap" in sys.argv:
            sorted(archive.glob("?" * 24))[-3].unlink()
        clock = time.monotonic()
        for phase in restore(server, backup, archive):
            print(f"{phase:<34}{time.monotonic() - clock:>6.1f} s")
            clock = time.monotonic()
        with server.connect() as db:
            last = db.execute("SELECT max(order_id) FROM orders").fetchone()[0]
        for question, passed in checks(server):
            print(f"{question:<34}{'yes' if passed else 'NO':>6}")
        print(f"{'time for the checks':<34}{time.monotonic() - clock:>6.1f} s\n")
        print(f"{'confirmed orders':<34}{len(confirmed):>6,}")
        print(f"{'of these in the restored shop':<34}{last - FIRST + 1:>6,}")
        print(f"{'lost: the orders of the last':<34}{crash - confirmed[last]:>6.1f} s")


if __name__ == "__main__":
    main()
