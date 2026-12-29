"""How many commits share one trip to the disk? Measured with pgbench and pg_stat_io.

python -m commit_speed          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os
import re
import subprocess
import tempfile

import psycopg

ORDER = "INSERT INTO visits (customer_id) VALUES (1);\n"


def flushes(db):
    db.execute("SELECT pg_stat_force_next_flush()")
    return db.execute("SELECT sum(fsyncs) FROM pg_stat_io WHERE object = 'wal'").fetchone()[0]


def measure(db, setting, clients):
    """Commits, trips to the disk and commits per second of pgbench with this many connections."""
    db.execute("CHECKPOINT")
    before = flushes(db)
    with tempfile.NamedTemporaryFile("w", suffix=".sql") as script:
        script.write(ORDER)
        script.flush()
        command = ["pgbench", "-n", "-T", "2", "-c", str(clients), "-j", "2", "-f", script.name]
        environment = {**os.environ, "PGOPTIONS": f"-c synchronous_commit={setting}"}
        done = subprocess.run(command, env=environment, capture_output=True, text=True, check=True)
    commits = int(re.search(r"actually processed: (\d+)", done.stdout)[1])
    speed = float(re.search(r"tps = ([\d.]+)", done.stdout)[1])
    return commits, flushes(db) - before, speed


def main():
    db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)
    db.execute("CREATE TABLE IF NOT EXISTS visits (customer_id INTEGER, at TIMESTAMPTZ DEFAULT now())")
    print(f"{'synchronous_commit':<20}{'connections':>12}{'commits per flush':>20}{'commits per second':>20}")
    for setting, clients in [("on", c) for c in (1, 2, 4, 8, 16, 32, 64)] + [("off", 1), ("off", 16)]:
        commits, trips, speed = measure(db, setting, clients)
        print(f"{setting:<20}{clients:>12}{commits / trips:>20,.1f}{speed:>20,.0f}")


if __name__ == "__main__":
    main()
