"""Run several small PostgreSQL servers and spread the orders of the big shop over them.

python -m shards 4                # start four servers, on 127.0.0.11 to 127.0.0.14
python -m shards load             # copy the shop in DATABASE_URL there, by a hash of the customer
python -m shards 2 --small        # two servers, each with the whole small shop
python -m shards kill 3           # the third one crashes
python -m shards start 3
python -m shards stop

As a module: Router asks one shard or all of them.
"""

import hashlib
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg

SETTINGS = {
    "shared_buffers": "32MB",
    "fsync": "off",
    "max_connections": "30",
    "max_prepared_transactions": "10",
}
SETTINGS["random_page_cost"] = "1.1"  # reading a single page is cheap here
TABLES = Path(__file__).resolve().parents[1] / "shop.sql"


def address(number):
    return f"127.0.0.{10 + number}"


def place(customer):
    """A number from 0 to 2**64 - 1 that looks random and is always the same for the same customer."""
    return int.from_bytes(hashlib.sha256(str(customer).encode()).digest()[:8], "big")


def run(*command):
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{' '.join(map(str, command))}\n{done.stdout}{done.stderr}")


def start(number):
    folder = f"shard{number}"
    if not Path(folder).exists():
        run(
            "initdb", f"--pgdata={folder}", "--username=shop", "--auth=trust", "--no-sync", "--locale=C.UTF-8"
        )
        with open(f"{folder}/postgresql.conf", "a") as file:
            file.write(f"listen_addresses = '{address(number)}'\nunix_socket_directories = ''\n")
            file.writelines(f"{name} = {value}\n" for name, value in SETTINGS.items())
    run("pg_ctl", "start", "--wait", f"--pgdata={folder}", f"--log={folder}.log")


def stop(number, mode="fast"):
    run("pg_ctl", "stop", "--wait", f"--pgdata=shard{number}", f"--mode={mode}")


def connect(number, name="shop", **options):
    return psycopg.connect(host=address(number), user="shop", dbname=name, autocommit=True, **options)


def create(last, first=1, rows=False):
    """Start the servers side by side, each with the tables of the shop, with or without the rows."""
    with ThreadPoolExecutor() as pool:
        list(pool.map(start, range(first, last + 1)))
    tables = TABLES.read_text() if rows else TABLES.read_text().partition("INSERT INTO")[0]
    for number in range(first, last + 1):
        with connect(number, "postgres") as db:
            db.execute("CREATE DATABASE shop")
        with connect(number) as db:
            db.execute(tables)


def running():
    return sorted(int(folder.parent.name[5:]) for folder in Path.cwd().glob("shard*/postmaster.pid"))


class Router:
    """Knows where a customer lives. Everything else has to ask all shards."""

    def __init__(self, count):
        self.shards = {number: connect(number) for number in range(1, count + 1)}

    def shard_of(self, customer):
        return place(customer) % len(self.shards) + 1

    def one(self, customer, query, *parameters):
        return self.shards[self.shard_of(customer)].execute(query, parameters).fetchall()

    def all(self, query, *parameters):
        """The rows of every shard, one list for each."""
        ask = lambda db: db.execute(query, parameters).fetchall()
        with ThreadPoolExecutor(len(self.shards)) as pool:
            return dict(zip(self.shards, pool.map(ask, self.shards.values())))


def send(source, query, target, table):
    """Pipe the result of a query on one server into a table on another."""
    with (
        source.cursor() as here,
        target.cursor() as there,
        here.copy(f"COPY ({query}) TO STDOUT") as rows,
        there.copy(f"COPY {table} FROM STDIN") as out,
    ):
        for block in rows:
            out.write(block)


def load(count):
    """Customers, orders and lines go to the shard of the customer, the products to all of them."""
    router = Router(count)
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as shop:
        customers = [row[0] for row in shop.execute("SELECT customer_id FROM customers")]
        shop.execute("CREATE TEMPORARY TABLE homes (customer_id INTEGER PRIMARY KEY, shard INTEGER)")
        with shop.cursor() as cursor, cursor.copy("COPY homes FROM STDIN") as out:
            for customer in customers:
                out.write_row((customer, router.shard_of(customer)))
        shop.execute("ANALYZE homes")
        for number, db in router.shards.items():
            db.execute("SET session_replication_role = replica")  # the rows are checked already
            here = f"JOIN homes USING (customer_id) WHERE shard = {number}"
            send(shop, "SELECT * FROM products", db, "products")
            send(shop, f"SELECT customers.* FROM customers {here}", db, "customers")
            send(shop, f"SELECT orders.* FROM orders {here}", db, "orders")
            lines = f"SELECT order_items.* FROM order_items JOIN orders USING (order_id) {here}"
            send(shop, lines, db, "order_items")
            db.execute("RESET session_replication_role")
            db.execute("CREATE INDEX ON orders (customer_id)")
            db.execute("VACUUM ANALYZE")


def main():
    action, *numbers = sys.argv[1:] or ["4"]
    if action.isdigit():
        create(int(action), rows="--small" in numbers)
        print("\n".join(f"shard {n} runs on {address(n)}" for n in range(1, int(action) + 1)))
    elif action == "load":
        load(len(running()))
    else:
        for number in map(int, numbers or running()):
            {"start": start, "stop": stop, "kill": lambda n: stop(n, "immediate")}[action](number)


if __name__ == "__main__":
    os.environ.pop("PGHOST", None)
    main()
