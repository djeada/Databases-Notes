"""Crash a PostgreSQL server after more and more changes and measure how long the recovery takes.

python -m recovery_time

The program works on a server of its own in a temporary folder and needs 3 GB there for a minute.
"""

import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / "04_acid_properties_and_transactions"))
from scratch_cluster import Cluster

ROWS = 400_000


def size(lsn):
    """The position in the log as a number of bytes."""
    high, low = lsn.split("/")
    return (int(high, 16) << 32) + int(low, 16)


def main():
    # no checkpoint may come in between, so both limits are set out of reach
    with Cluster(checkpoint_timeout="1d", max_wal_size="20GB", shared_buffers="512MB") as server:
        with server.connect() as db:
            db.execute("CREATE TABLE stock (product_id INTEGER PRIMARY KEY, copies INTEGER)")
            db.execute(f"INSERT INTO stock SELECT n, 0 FROM generate_series(1, {ROWS}) AS n")
        print(f"{'rows changed':>12}{'log to replay':>16}{'seconds':>10}")
        for rounds in (0, 1, 2, 4, 8):
            with server.connect() as db:
                db.execute("VACUUM stock")
                db.execute("CHECKPOINT")
                for _ in range(rounds):
                    db.execute("UPDATE stock SET copies = copies + 1")
            server.kill()
            (server.folder / "log").write_text("")
            server.start()
            log = (server.folder / "log").read_text()
            start = re.search(r"redo starts at (\S+)", log)
            end = re.search(r"redo done at (\S+) .* elapsed: ([\d.]+) s", log)
            replayed = (size(end[1]) - size(start[1])) / 1e6 if start else 0
            print(f"{rounds * ROWS:>12,}{replayed:>13,.0f} MB{float(end[2]) if start else 0:>10.2f}")


if __name__ == "__main__":
    main()
