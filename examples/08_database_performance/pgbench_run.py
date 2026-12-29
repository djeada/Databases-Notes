"""Run pgbench with one of the small scripts below and return the time of every transaction."""

import os
import subprocess
import tempfile
from pathlib import Path

import psycopg

SCRIPTS = {
    # a customer opens the page of an order
    "order_page": r"""
\set order random(1, 1000000)
SELECT p.title, i.quantity FROM order_items AS i JOIN products AS p USING (product_id) WHERE i.order_id = :order;
""",
    # a customer looks at a product and one in ten buys it
    "shop": r"""
\set product 10 * random_zipfian(1, 500, 1.1)
\set dice random(1, 10)
SELECT title, price_cents, stock FROM products WHERE product_id = :product;
\if :dice = 1
UPDATE products SET stock = stock - 1 WHERE product_id = :product;
\endif
""",
    # a page that keeps its connection for 5 to 15 ms, almost without using the processor
    "slow_page": r"""
\set product 10 * random(1, 500)
\set ms random(5, 15)
SELECT title, price_cents, stock, pg_sleep(:ms / 1000.0) FROM products WHERE product_id = :product;
""",
}


def connect():
    return psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)


def fill_the_shelves():
    db = connect()
    db.execute("UPDATE products SET stock = 1000000")
    db.execute("VACUUM ANALYZE products")
    db.execute("CHECKPOINT")


def pgbench(script, seconds, *options, **settings):
    """The milliseconds of each transaction, in the order in which they ended."""
    environment = os.environ | {"PGOPTIONS": " ".join(f"-c {k}={v}" for k, v in settings.items())}
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "script.sql").write_text(SCRIPTS[script])
        command = ["pgbench", "-n", "-l", "-f", "script.sql", "-T", str(seconds), *map(str, options)]
        subprocess.run(command, cwd=folder, env=environment, capture_output=True, check=True)
        lines = [line.split() for log in Path(folder).glob("pgbench_log.*") for line in log.open()]
    lines.sort(key=lambda line: (int(line[4]), int(line[5])))
    return [int(line[2]) / 1000 for line in lines]


def percentile(times, percent):
    """The time that this percentage of the transactions did not exceed."""
    return sorted(times)[min(len(times) - 1, int(len(times) * percent / 100))]
