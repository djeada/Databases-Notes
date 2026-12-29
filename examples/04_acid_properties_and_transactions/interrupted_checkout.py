"""Kill a checkout after each of its steps and look at what it leaves behind.

python -m interrupted_checkout          # needs PostgreSQL with the tables of examples/shop.sql
"""

import os
import signal
import subprocess
import sys

import psycopg

URL = os.environ.get("DATABASE_URL", "dbname=shop")
STEPS = [
    "UPDATE products SET stock = stock - 1 WHERE product_id = 10 AND stock >= 1",
    "INSERT INTO orders (order_id, customer_id, order_date) VALUES (104, 2, '2025-01-13')",
    "INSERT INTO order_items VALUES (104, 1, 10, 1, 1500)",
]


def checkout(transaction, survives):
    """The program that is killed. It gets through the given number of steps."""
    db = psycopg.connect(URL, autocommit=True)
    steps = ["BEGIN", *STEPS, "COMMIT"] if transaction else STEPS
    for step in steps[:survives]:
        db.execute(step)
    os.kill(os.getpid(), signal.SIGKILL)  # no goodbye, no cleaning up


def state(db):
    counts = (
        "SELECT stock FROM products WHERE product_id = 10",
        "SELECT count(*) FROM orders WHERE order_id = 104",
        "SELECT count(*) FROM order_items WHERE order_id = 104",
    )
    return [db.execute(query).fetchone()[0] for query in counts]


def main():
    db = psycopg.connect(URL, autocommit=True)
    for transaction in (False, True):
        names = ["taking the copy", "writing the order", "writing the item"]
        names = ["nothing", "BEGIN", *names, "COMMIT"] if transaction else ["nothing", *names]
        print(
            f"{'one transaction' if transaction else 'no transaction':<20}{'stock':>10}{'orders':>8}{'items':>8}"
        )
        for survives, name in enumerate(names):
            subprocess.run([sys.executable, "-m", "interrupted_checkout", str(transaction), str(survives)])
            stock, orders, items = state(db)
            broken = "" if (5 - stock, orders) == (orders, items) else "  <- half a purchase"
            print(f"  after {name:<17}{stock:>5}{orders:>8}{items:>8}{broken}")
            db.execute("DELETE FROM order_items WHERE order_id = 104")
            db.execute("DELETE FROM orders WHERE order_id = 104")
            db.execute("UPDATE products SET stock = 5 WHERE product_id = 10")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        checkout(sys.argv[1] == "True", int(sys.argv[2]))
    else:
        main()
