"""Store the same million orders in SQLite with eight page sizes and look at one lookup.

python -m page_size shop.db          # a SQLite file with the table orders of the big shop
"""

import sqlite3
import sys
import tempfile
from pathlib import Path


def build(shop, folder, page_size):
    db = sqlite3.connect(Path(folder) / f"{page_size}.db", isolation_level=None)
    db.execute(f"PRAGMA page_size = {page_size}")
    db.execute("PRAGMA synchronous = OFF")
    db.execute("ATTACH ? AS shop", [str(shop)])
    db.execute("CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id, order_date, status)")
    db.execute("INSERT INTO orders SELECT * FROM shop.orders ORDER BY order_id")
    return db


def main(shop):
    print(f"{'page size':>9}{'leaf pages':>12}{'orders/leaf':>13}{'levels':>8}{'bytes for one lookup':>22}")
    with tempfile.TemporaryDirectory(dir=".") as folder:
        for page_size in (512, 1024, 2048, 4096, 8192, 16384, 32768, 65536):
            db = build(shop, folder, page_size)
            # dbstat writes the way from the root to a page as /000/01f/, one part for each level
            leaves, levels = db.execute(
                "SELECT count(*), max(length(path) - length(replace(path, '/', ''))) "
                "FROM dbstat WHERE name = 'orders' AND pagetype = 'leaf'"
            ).fetchone()
            print(f"{page_size:>9}{leaves:>12}{1_000_000 / leaves:>13.0f}{levels:>8}{levels * page_size:>22}")
            db.close()
            (Path(folder) / f"{page_size}.db").unlink()


if __name__ == "__main__":
    main(sys.argv[1])
