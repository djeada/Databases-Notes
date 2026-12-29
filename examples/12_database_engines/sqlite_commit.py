"""What does one commit cost in SQLite? Count its calls to the operating system.

    python -m sqlite_commit

For each setting a child process inserts 100 orders with one commit each into a copy of
the shop, and strace records what it writes and how often it waits for the disk.
"""

import os
import re
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

COMMITS = 100
SETTINGS = [
    ("DELETE", "EXTRA"),
    ("DELETE", "FULL"),
    ("DELETE", "NORMAL"),
    ("DELETE", "OFF"),
    ("WAL", "FULL"),
    ("WAL", "NORMAL"),
]


def insert(path, synchronous):
    """The child process. The marks tell the parent where the commits begin and end."""
    db = sqlite3.connect(path, autocommit=True)
    db.execute(f"PRAGMA synchronous = {synchronous}")
    db.execute("SELECT count(*) FROM orders").fetchone()
    os.stat("/begin") if os.path.exists("/begin") else None
    for number in range(COMMITS):
        db.execute("INSERT INTO orders VALUES (?, 2, '2025-12-13', 'open')", [1000 + number])
    os.path.exists("/end")
    db.close()


def main():
    print("journal_mode  synchronous   waits for the disk   kilobytes written   (per commit)")
    for journal, synchronous in SETTINGS:
        copy, log = Path("copy.db"), Path("calls.txt")
        shutil.copy("shop.db", copy)
        db = sqlite3.connect(copy)
        db.execute(f"PRAGMA journal_mode = {journal}")
        db.close()
        subprocess.run(
            ["strace", "-o", log, "-e", "trace=fsync,fdatasync,pwrite64,write,stat,newfstatat"]
            + [sys.executable, "-m", "sqlite_commit", copy, synchronous],
            check=True,
        )
        calls = log.read_text().partition('"/begin"')[2].partition('"/end"')[0]
        waits = len(re.findall(r"^f\w*sync\(", calls, re.MULTILINE))
        written = sum(map(int, re.findall(r"^p?write.* = (\d+)$", calls, re.MULTILINE)))
        print(f"{journal:<13} {synchronous:<12} {waits / COMMITS:>19.1f} {written / COMMITS / 1024:>19.1f}")
        for file in Path().glob("copy.db*"):
            file.unlink()


if __name__ == "__main__":
    insert(*sys.argv[1:]) if len(sys.argv) > 1 else main()
