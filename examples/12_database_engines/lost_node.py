"""What do the customers notice when a server of a cluster disappears?

    python -m lost_node

Three CockroachDB servers run on this computer. One customer after the other orders something,
always through server 1. Server 2 leads the table and is stopped, once in an orderly way and
once with kill -9. The program counts lost orders and measures the longest time without one.

A commit that is on its way during the crash can end with "result is ambiguous": the order may be
stored or not. The program then repeats it in a way that does no harm if it is there already.
"""

import os
import subprocess
import tempfile
import time

import psycopg
from cluster import FIRST_PORT, wait_for_copies

RANGES = "[SHOW RANGES FROM TABLE orders WITH DETAILS]"
PLACES = [f"127.0.0.1:{FIRST_PORT + number}" for number in range(3)]


def start(folder, number):
    command = ["cockroach", "start", "--insecure", "--store", "type=mem,size=640MiB", "--cache", "64MiB"]
    command += ["--max-sql-memory", "64MiB", "--listen-addr", PLACES[number], "--join", ",".join(PLACES)]
    command += ["--http-addr", f"127.0.0.1:{8080 + number}"]
    quiet = {"HOME": folder, "COCKROACH_SKIP_ENABLING_DIAGNOSTIC_REPORTING": "true"}
    with open(f"{folder}/log{number}", "w") as log:
        return subprocess.Popen(command, stdout=log, stderr=log, cwd=folder, env={**os.environ, **quiet})


def sell(session, stop, seconds=15):
    """Orders for some seconds. After two of them, stop() is called."""
    confirmed, unclear, longest, begin, stopped = [], 0, 0, time.monotonic(), False
    last = begin
    while time.monotonic() - begin < seconds:
        if not stopped and time.monotonic() - begin > 2:
            stop()
            stopped = True
        order = len(confirmed) + 1
        try:
            session.execute("INSERT INTO orders VALUES (%s)", (order,))
        except psycopg.errors.StatementCompletionUnknown:
            unclear += 1
            session.execute("INSERT INTO orders VALUES (%s) ON CONFLICT DO NOTHING", (order,))
        confirmed.append(order)
        longest, last = max(longest, time.monotonic() - last), time.monotonic()
    stored = {row[0] for row in session.execute("SELECT order_id FROM orders")}
    return len(set(confirmed) - stored), unclear, longest


def experiment(kill):
    with tempfile.TemporaryDirectory() as folder:
        servers = [start(folder, number) for number in range(3)]
        try:
            init = ["cockroach", "init", "--insecure", "--host", PLACES[0]]
            while subprocess.run(init, capture_output=True, env={**os.environ, "HOME": folder}).returncode:
                time.sleep(0.5)
            address = "postgresql://root@{}/defaultdb"
            with psycopg.connect(address.format(PLACES[1]), autocommit=True) as second:
                leader = second.execute("SHOW node_id").fetchone()[0]  # given in the order of arrival
            with psycopg.connect(address.format(PLACES[0]), autocommit=True) as session:
                session.execute("CREATE TABLE orders (order_id INT PRIMARY KEY)")
                wait_for_copies(session, "orders", 3)
                move = f"ALTER RANGE RELOCATE LEASE TO {leader} FOR SELECT range_id FROM {RANGES}"
                while session.execute(f"SELECT lease_holder FROM {RANGES}").fetchone()[0] != int(leader):
                    session.execute(move)
                    time.sleep(1)
                time.sleep(3)
                return sell(session, servers[1].kill if kill else servers[1].terminate)
        finally:
            for server in servers:
                server.kill()
                server.wait()


def main():
    print("server 2          lost orders   unclear answers   longest pause")
    for name, kill in (("is switched off", False), ("is killed", True)):
        lost, unclear, longest = experiment(kill)
        print(f"{name:<18}{lost:11}{unclear:18}{longest:14.1f} s")


if __name__ == "__main__":
    main()
