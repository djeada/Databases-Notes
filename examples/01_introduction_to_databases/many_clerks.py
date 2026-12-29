"""Let several clerks take 20 orders each at the same time, in a CSV file and in SQLite.

python -m many_clerks

The program for the file reads all lines, adds one, and saves all lines. It is even careful: it
writes a new file and puts it into the place of the old one in a single step, so that nobody ever
reads half a file.
"""

import csv
import multiprocessing
import os
import sqlite3
import tempfile
import time
from pathlib import Path

ORDERS = 20
WORK = 0.002  # seconds between reading and saving, for the clerk's program


def file_clerk(folder, clerk):
    path = Path(folder) / "orders.csv"
    for number in range(ORDERS):
        with open(path, newline="") as file:
            rows = list(csv.reader(file))
        time.sleep(WORK)
        rows.append([f"{clerk}-{number}", "Database Basics"])
        new = path.with_suffix(f".{clerk}")
        with open(new, "w", newline="") as file:
            csv.writer(file).writerows(rows)
        os.replace(new, path)


def database_clerk(folder, clerk):
    db = sqlite3.connect(Path(folder) / "orders.db", timeout=60)
    for number in range(ORDERS):
        time.sleep(WORK)
        with db:
            db.execute("INSERT INTO orders VALUES (?, ?)", (f"{clerk}-{number}", "Database Basics"))
    db.close()


def main():
    print(f"{'clerks':>6}{'orders taken':>14}{'in the file':>13}{'in SQLite':>11}")
    for clerks in (1, 2, 5, 10):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "orders.csv").touch()
            db = sqlite3.connect(Path(folder) / "orders.db")
            db.execute("CREATE TABLE orders (order_id TEXT PRIMARY KEY, title TEXT)")
            for work in (file_clerk, database_clerk):
                team = [multiprocessing.Process(target=work, args=(folder, c)) for c in range(clerks)]
                for clerk in team:
                    clerk.start()
                for clerk in team:
                    clerk.join()
            lines = len((Path(folder) / "orders.csv").read_text().splitlines())
            rows = db.execute("SELECT count(*) FROM orders").fetchone()[0]
            print(f"{clerks:>6}{clerks * ORDERS:>14}{lines:>13}{rows:>11}")
            db.close()


if __name__ == "__main__":
    main()
