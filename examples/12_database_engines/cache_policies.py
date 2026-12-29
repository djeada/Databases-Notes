"""Which profiles should a full cache throw away? Tried with the customers of the big shop.

python -m cache_policies          # needs the folder big_shop in the current folder

Every request asks for the profile of a customer, 1,000 bytes. If Redis does not have it, the
program puts it there. The customers are those of the last orders, in their true order. In the
first column a customer sends one request per visit, in the second five, not all in a row.
"""

import collections
import csv
import random

import redis

REQUESTS, AT_ONCE, MEGABYTES, SPREAD = 300_000, 50, 10, 500
POLICIES = ("allkeys-random", "allkeys-lru", "allkeys-lfu")


def requests(per_visit):
    with open("big_shop/orders.csv", newline="") as file:
        customers = [row["customer_id"] for row in csv.DictReader(file)][-REQUESTS // per_visit :]
    dice = random.Random(1)
    timed = [
        (when + (dice.random() * SPREAD if number else 0), customer)
        for when, customer in enumerate(customers)
        for number in range(per_visit)
    ]
    return [customer for _, customer in sorted(timed)]


def share_found(shop, policy, customers):
    """Returns the share of requests that were answered from the cache, and the keys in it."""
    shop.config_set("maxmemory", 0)
    shop.flushall()
    shop.config_set("maxmemory-policy", policy)
    shop.config_set("maxmemory", int(shop.info("memory")["used_memory"]) + MEGABYTES * 1_000_000)
    pipe, found = shop.pipeline(transaction=False), 0
    for first in range(0, len(customers), AT_ONCE):
        keys = [f"profile:{customer}" for customer in customers[first : first + AT_ONCE]]
        for key in keys:
            pipe.get(key)
        for key, answer in zip(keys, pipe.execute()):
            if answer is None:
                pipe.set(key, "x" * 1000)
            else:
                found += 1
        pipe.execute()
    return found / len(customers), shop.dbsize()


def main():
    shop = redis.Redis()
    once, often = requests(1), requests(5)
    print(f"{'':<16}{'1 request per visit':>21}{'5 requests per visit':>22}")
    for policy in POLICIES:
        (a, kept), (b, _) = (share_found(shop, policy, customers) for customers in (once, often))
        print(f"{policy:<16}{a:>21.0%}{b:>22.0%}")
    counts = collections.Counter(once)
    best = sum(count for _, count in counts.most_common(kept)) / len(once)
    print(
        f"{kept:,} of {len(counts):,} customers fit; the most active {kept:,} send {best:.0%} of the requests"
    )
    shop.config_set("maxmemory", 0)
    shop.flushall()


if __name__ == "__main__":
    main()
