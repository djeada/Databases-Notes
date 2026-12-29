"""How full are the pages of a B-tree, from its smallest to its largest value?

    python -m leaf_fill order_items_pkey items_product

Follows the lowest level of each index from left to right and prints the average filling of
its pages in percent for ten parts of equal length. Creates the extension pageinspect.
"""

import os
import sys

import psycopg

SPACE = 8152  # bytes of a page that can hold entries


def leaf_pages(db, index):
    """The filling of each leaf page, in the order of the values."""
    pages, right = {}, {}
    rows = db.execute(
        "SELECT blkno, btpo_prev, btpo_next, free_size FROM bt_multi_page_stats(%s, 1, -1) WHERE type = 'l'",
        [index],
    ).fetchall()
    first = next(page for page, previous, _, _ in rows if previous == 0)
    for page, _, following, free in rows:
        pages[page], right[page] = 1 - free / SPACE, following
    while first:
        yield pages[first]
        first = right[first]


def main(indexes):
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        db.execute("SET client_min_messages = warning")
        db.execute("CREATE EXTENSION IF NOT EXISTS pageinspect")
        print(f"{'index':18} {'size':>6}   filling in percent, from the smallest to the largest value")
        for index in indexes:
            fill = list(leaf_pages(db, index))
            size = db.execute("SELECT pg_size_pretty(pg_relation_size(%s))", [index]).fetchone()[0]
            parts = [fill[len(fill) * i // 10 : len(fill) * (i + 1) // 10] for i in range(10)]
            print(f"{index:18} {size:>6}  ", *(f"{100 * sum(part) / len(part):3.0f}" for part in parts))


if __name__ == "__main__":
    main(sys.argv[1:])
