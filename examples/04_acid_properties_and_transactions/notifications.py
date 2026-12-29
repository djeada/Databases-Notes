"""Confirm 1,000 orders by email with a program that crashes now and then, in three ways.

python -m notifications          # needs PostgreSQL with the tables of examples/shop.sql
"""

import collections
import os
import random

import psycopg

ORDERS, CRASH = 1000, 0.02  # chance of a crash in front of every single step


class Crash(Exception):
    pass


class Shop:
    """The connection of a program that may die before each step, and the mails that it has sent."""

    def __init__(self):
        self.dice, self.mails = random.Random(4), collections.Counter()
        self.restart()

    def restart(self):
        self.db = psycopg.connect(os.environ.get("DATABASE_URL", "dbname=shop"), autocommit=True)

    def step(self, action, *arguments):
        if self.dice.random() < CRASH:
            self.db.close()  # the server rolls an open transaction back
            raise Crash
        return action(*arguments)

    def sql(self, statement, *values):
        return self.step(self.db.execute, statement, values)

    def mail(self, order_id):
        self.step(self.mails.update, [order_id])


def mail_first(shop, order_id):
    shop.sql("BEGIN")
    shop.sql("INSERT INTO orders VALUES (%s, 1, '2025-01-14')", order_id)
    shop.mail(order_id)
    shop.sql("COMMIT")


def commit_first(shop, order_id):
    shop.sql("BEGIN")
    shop.sql("INSERT INTO orders VALUES (%s, 1, '2025-01-14')", order_id)
    shop.sql("COMMIT")
    shop.mail(order_id)


def outbox(shop, order_id):
    shop.sql("BEGIN")
    shop.sql("INSERT INTO orders VALUES (%s, 1, '2025-01-14')", order_id)
    shop.sql("INSERT INTO outbox (order_id) VALUES (%s)", order_id)
    shop.sql("COMMIT")


def worker(shop):
    """Send what is in the outbox. After a crash it is simply started again."""
    query = (
        "SELECT order_id FROM outbox WHERE sent_at IS NULL ORDER BY order_id LIMIT 1 FOR UPDATE SKIP LOCKED"
    )
    while True:
        try:
            shop.sql("BEGIN")
            if not (message := shop.sql(query).fetchone()):
                shop.db.execute("ROLLBACK")
                return
            shop.mail(message[0])
            shop.sql("UPDATE outbox SET sent_at = now() WHERE order_id = %s", message[0])
            shop.sql("COMMIT")
        except Crash:
            shop.restart()


def main():
    print(f"{'':<15}{'orders':>8}{'without mail':>14}{'mail without order':>20}{'mail twice':>12}")
    for confirm in (mail_first, commit_first, outbox):
        shop = Shop()
        shop.db.execute("DROP TABLE IF EXISTS outbox")
        shop.db.execute("DELETE FROM orders WHERE order_id >= 1000")
        shop.db.execute("CREATE TABLE outbox (order_id INTEGER PRIMARY KEY, sent_at TIMESTAMPTZ)")
        for order_id in range(1000, 1000 + ORDERS):
            try:
                confirm(shop, order_id)
            except Crash:
                shop.restart()
        worker(shop)
        found = {row[0] for row in shop.db.execute("SELECT order_id FROM orders WHERE order_id >= 1000")}
        lost, false = found - set(shop.mails), set(shop.mails) - found
        twice = sum(count > 1 for count in shop.mails.values())
        print(f"{confirm.__name__:<15}{len(found):>8}{len(lost):>14}{len(false):>20}{twice:>12}")


if __name__ == "__main__":
    main()
