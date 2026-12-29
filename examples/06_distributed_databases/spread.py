"""Five rules that divide the orders of the big shop among four shards.

python -m spread          # needs the big shop in DATABASE_URL

For each rule: the share of all orders on each shard, and the share of the orders of December 2025,
which is what the shards have to write at the moment.
"""

import os
from collections import Counter

import psycopg
from shards import place

RULES = {
    "hash of the customer": lambda order, customer, date: place(customer) % 4,
    "customer number": lambda order, customer, date: (customer - 1) // 12_500,
    "order number": lambda order, customer, date: (order - 1) // 250_000,
    "nine months each": lambda order, customer, date: month(date) // 9,
    "month by month": lambda order, customer, date: month(date) % 4,
}


def month(date):
    return 12 * (date.year - 2023) + date.month - 1


def percent(counts):
    total = sum(counts.values())
    return " ".join(f"{100 * counts[shard] / total:6.1f}" for shard in range(4))


def main():
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        orders = db.execute("SELECT order_id, customer_id, order_date FROM orders").fetchall()
    print("divided by                 % of all orders on shard     % of the new orders on shard")
    print("                               1      2      3      4       1      2      3      4")
    for name, rule in RULES.items():
        everything, new = Counter(), Counter()
        for order in orders:
            shard = rule(*order)
            everything[shard] += 1
            new[shard] += order[2].year == 2025 and order[2].month == 12
        print(f"{name:25} {percent(everything)} {percent(new)}")


if __name__ == "__main__":
    main()
