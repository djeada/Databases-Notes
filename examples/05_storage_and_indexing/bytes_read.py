"""Count the bytes that five questions about order_items read from files of different formats.

python -m bytes_read big_shop          # the folder with the CSV files of examples/big_shop.py

Linux counts the bytes that a process reads, from the disk or from the cache of the operating system,
in the line "rchar" of /proc/self/io. Every question gets a new connection with an empty cache.
"""

import csv
import sqlite3
import sys
import tempfile
from pathlib import Path

import duckdb

COLUMNS = ("order_id", "line_number", "product_id", "quantity", "unit_price_cents")
QUESTIONS = {
    "one column": "SELECT sum(quantity) FROM {}",
    "two columns": "SELECT sum(quantity * unit_price_cents) FROM {}",
    "all columns": f"SELECT {', '.join(f'sum({name})' for name in COLUMNS)} FROM {{}}",
    "one order": "SELECT * FROM {} WHERE order_id = 500000",
    "one product": "SELECT sum(quantity) FROM {} WHERE product_id = 20",
}


def bytes_read():
    return int(Path("/proc/self/io").read_text().split()[1])


def prepare(shop, folder):
    table = f"CREATE TABLE order_items ({', '.join(f'{name} INTEGER NOT NULL' for name in COLUMNS)}"
    db = sqlite3.connect(folder / "shop.sqlite")
    db.execute(f"{table}, PRIMARY KEY (order_id, line_number))")
    with open(shop / "order_items.csv", newline="") as file:
        lines = csv.reader(file)
        next(lines)
        db.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", lines)
    db.commit()
    db.close()
    db = duckdb.connect(folder / "shop.duckdb")
    db.execute("SET threads = 1")  # so that the files are the same in every run
    db.execute(f"{table})")
    db.execute(f"INSERT INTO order_items SELECT * FROM read_csv('{shop}/order_items.csv')")
    db.execute(f"COPY order_items TO '{folder}/items.parquet'")
    db.execute(f"COPY (FROM order_items ORDER BY product_id, order_id) TO '{folder}/by_product.parquet'")
    db.close()


def main(shop):
    with tempfile.TemporaryDirectory(dir=".") as folder:
        folder = Path(folder)
        prepare(shop, folder)
        sources = {
            "SQLite": (sqlite3, folder / "shop.sqlite", "order_items"),
            "DuckDB": (duckdb, folder / "shop.duckdb", "order_items"),
            "Parquet": (duckdb, ":memory:", f"'{folder}/items.parquet'"),
            "Parquet by product": (duckdb, ":memory:", f"'{folder}/by_product.parquet'"),
        }
        print("kilobytes read".ljust(20) + "".join(name.rjust(13) for name in QUESTIONS))
        for name, (module, file, source) in sources.items():
            line = name.ljust(20)
            for question in QUESTIONS.values():
                db = module.connect(file)
                db.execute("SELECT 1").fetchall()
                before = bytes_read()
                db.execute(question.format(source)).fetchall()
                line += f"{(bytes_read() - before) / 1000:13,.0f}"
                db.close()
            print(line)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
