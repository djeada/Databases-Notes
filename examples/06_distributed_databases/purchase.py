"""One purchase on two servers with two-phase commit. The coordinator can be made to die on the way.

python -m shards 2 --small                    # 127.0.0.11 keeps the orders, 127.0.0.12 the stock
python -m purchase 105                        # Alice buys a copy of product 20 as order 105
python -m purchase 105 --die-before-decision  # stop after both servers have promised
python -m purchase 105 --die-after-decision   # stop after the decision, but before anybody knows it
python -m purchase --recover                  # what a new coordinator does
"""

import argparse
import os
from pathlib import Path

import psycopg

ORDERS, STOCK = "127.0.0.11", "127.0.0.12"
LOG = Path("decisions.log")


def connect(host):
    return psycopg.connect(host=host, user="shop", dbname="shop", autocommit=True)


def decide(name, decision):
    """The purchase is decided at the moment when this line is on the disk, and not before."""
    with LOG.open("a") as log:
        log.write(f"{name} {decision}\n")
        log.flush()
        os.fsync(log.fileno())


def die(message):
    print(message, flush=True)
    os._exit(1)


def buy(order, stop):
    name = f"order-{order}"
    orders, stock = connect(ORDERS), connect(STOCK)
    orders.execute("BEGIN")
    orders.execute("INSERT INTO orders VALUES (%s, 1, '2026-03-14', 'open')", [order])
    stock.execute("BEGIN")
    sold = stock.execute(
        "UPDATE products SET stock = stock - 1 WHERE product_id = 20 AND stock >= 1"
    ).rowcount
    if not sold:
        orders.execute("ROLLBACK")
        stock.execute("ROLLBACK")
        return print("sold out")
    for server in (orders, stock):
        server.execute(f"PREPARE TRANSACTION '{name}'")
    if stop == "before":
        die("both servers have promised, and the coordinator is dead")
    decide(name, "commit")
    if stop == "after":
        die("the decision is written down, and the coordinator is dead")
    for server in (orders, stock):
        server.execute(f"COMMIT PREPARED '{name}'")
    print(f"{name} is complete")


def recover():
    """Finish what is open: commit it if that has been decided, and otherwise undo it."""
    decided = set(LOG.read_text().split("\n")) if LOG.exists() else set()
    for host in (ORDERS, STOCK):
        server = connect(host)
        for (name,) in server.execute("SELECT gid FROM pg_prepared_xacts ORDER BY gid").fetchall():
            verb = "COMMIT" if f"{name} commit" in decided else "ROLLBACK"
            server.execute(f"{verb} PREPARED '{name}'")
            print(f"{host}: {verb} PREPARED '{name}'")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("order", nargs="?", type=int)
    parser.add_argument("--die-before-decision", dest="stop", action="store_const", const="before")
    parser.add_argument("--die-after-decision", dest="stop", action="store_const", const="after")
    parser.add_argument("--recover", action="store_true")
    options = parser.parse_args()
    recover() if options.recover else buy(options.order, options.stop)
