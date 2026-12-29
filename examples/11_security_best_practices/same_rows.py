"""Compare the tables of the shop on two servers: the number of rows and a sum over their contents.

    python -m same_rows 127.0.0.1 127.0.0.2

Each row is written as text and hashed, and the hashes are added up, so the order of the rows does not
matter. If a sum differs, the table is halved again and again until the rows are found.
"""

import itertools
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg

TABLES = re.findall(r"CREATE TABLE (\w+)", (Path(__file__).parents[1] / "shop.sql").read_text())
SUM = """
    SELECT count(*), coalesce(sum(('x' || left(md5(t::text), 16))::bit(64)::bigint), 0)
    FROM {table} AS t WHERE {key} BETWEEN {first} AND {last}"""


def ask(servers, query):
    """The same question to both servers at the same time."""
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda server: server.execute(query).fetchone(), servers))


def search(servers, table, key, first, last):
    """The keys of rows that differ, by halving."""
    here, there = ask(servers, SUM.format(table=table, key=key, first=first, last=last))
    if here == there:
        return
    if first == last:
        yield first
        return
    middle = (first + last) // 2
    yield from search(servers, table, key, first, middle)
    yield from search(servers, table, key, middle + 1, last)


def compare(servers):
    for table in TABLES:
        key = "product_id" if table == "products" else f"{table.split('_')[0].rstrip('s')}_id"
        last = max(row[0] or 0 for row in ask(servers, f"SELECT max({key}) FROM {table}"))
        here, there = ask(servers, SUM.format(table=table, key=key, first=0, last=last))
        same = "same sum" if here[1] == there[1] else "DIFFERENT SUM"
        print(f"{table:12}{here[0]:>10,}{there[0]:>10,} rows  {same}")
        if here != there:
            print(f"{'':12}look at {key}", *itertools.islice(search(servers, table, key, 0, last), 5))


if __name__ == "__main__":
    user, name = os.environ["PGUSER"], os.environ["PGDATABASE"]
    compare([psycopg.connect(host=host, user=user, dbname=name, autocommit=True) for host in sys.argv[1:]])
