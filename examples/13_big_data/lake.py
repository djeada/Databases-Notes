"""DuckDB on a folder of files as if it were a storage service: every request and every byte is counted.

    from lake import ask, connection

    ask("SELECT sum(quantity) FROM read_parquet('lake://sales/*/*.parquet')")

The paths that begin with lake:// lie in the current folder. ask() prints the result and what had to be
fetched: how many files were opened, how many requests for a piece of a file were made, and their bytes.
Needs "pip install duckdb fsspec".
"""

import json
from pathlib import Path
from string import ascii_uppercase

import duckdb
from fsspec.implementations.local import LocalFileSystem

opened, count = set(), {"requests": 0, "bytes": 0}


class Lake(LocalFileSystem):
    protocol = "lake"

    @classmethod
    def _strip_protocol(cls, path):
        return super()._strip_protocol(str(path).removeprefix("lake://"))

    def _open(self, path, mode="rb", **options):
        file = super()._open(path, mode, **options)
        if "r" in mode:
            opened.add(path)
            read = file.f.read

            def counted(size=-1):
                data = read(size)
                count["requests"] += 1
                count["bytes"] += len(data)
                return data

            file.read = counted
        return file


connection = duckdb.connect()
connection.register_filesystem(Lake())
for setting in (
    "threads = 1",
    "async_threads = 1",
    "enable_external_file_cache = false",
    "enable_progress_bar = false",
):
    connection.execute(f"SET {setting}")


def ask(question):
    opened.clear()
    count.update(requests=0, bytes=0)
    for row in connection.execute(question).fetchall():
        print("answer:", *row)
    print(
        f"   {len(opened):,} file{'s' * (len(opened) != 1)} opened, {count['requests']:,} requests, {count['bytes']:,} bytes"
    )


def log(folder):
    """The log of a Delta Lake table in a short form. The files get letters in the order of their arrival."""
    letters = {}
    for entry in sorted(Path(folder, "_delta_log").glob("*.json")):
        actions = [json.loads(line) for line in entry.read_text().splitlines()]
        words = []
        for action in actions:
            if "add" in action:
                rows = json.loads(action["add"]["stats"])["numRecords"]
                letter = letters.setdefault(action["add"]["path"], ascii_uppercase[len(letters)])
                words.append(f"+{letter} ({rows:,} rows)")
            if "remove" in action:
                words.append(f"-{letters[action['remove']['path']]}")
        what = next(action["commitInfo"]["operation"] for action in actions if "commitInfo" in action)
        print(f"{int(entry.stem):2} {what:7} {' '.join(sorted(words))}")
