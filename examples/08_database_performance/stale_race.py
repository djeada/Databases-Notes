"""Change a price 100 times while customers look at it, and count how often the old one stays in the cache.

python -m stale_race        # needs PostgreSQL with the big shop, and Redis

Every reader looks for the price in Redis. If it is missing, the reader fetches it from
PostgreSQL, needs 10 ms to build the page, and stores it. The writer takes 10 ms between
its UPDATE and its COMMIT. Before each change the entry has just expired, or it is still there.
"""

import random
import threading
import time
import uuid

from also_bought import database, redis_cache

BOOK, KEY, TICKET = 20, "price:20", "ticket:20"
CHANGES, READERS = 100, 8
STORE = """
if redis.call('GET', KEYS[2]) == ARGV[2] then
    redis.call('DEL', KEYS[2])
    return redis.call('SET', KEYS[1], ARGV[1], 'EX', 60)
end"""


def read_price(db, cache, store):
    if (price := cache.get(KEY)) is not None:
        return price
    ticket = str(uuid.uuid4())
    if store:
        cache.set(TICKET, ticket, nx=True, ex=5)
    (price,) = db.execute("SELECT price_cents FROM products WHERE product_id = %s", [BOOK]).fetchone()
    time.sleep(0.01)  # the rest of the page
    if store:
        store(keys=[KEY, TICKET], args=[price, ticket])
    else:
        cache.set(KEY, price, ex=60)
    return price


def change_price(db, cache, price, order):
    with db.transaction():
        db.execute("UPDATE products SET price_cents = %s WHERE product_id = %s", [price, BOOK])
        if order == "delete, then commit":
            cache.delete(KEY)
        time.sleep(0.01)  # the rest of the transaction
    if order != "delete, then commit":
        cache.delete(KEY, TICKET)


def customer(stop, rng, store):
    db, cache = database(), redis_cache()
    while not stop.is_set():
        read_price(db, cache, store)
        time.sleep(rng.expovariate(100))


def run(order, just_expired):
    db, cache = database(), redis_cache()
    store = cache.register_script(STORE) if order == "commit, delete, ticket" else None
    stop, stale = threading.Event(), 0
    crowd = [threading.Thread(target=customer, args=(stop, random.Random(i), store)) for i in range(READERS)]
    for reader in crowd:
        reader.start()
    for change in range(CHANGES):
        while cache.get(KEY) is None:
            time.sleep(0.001)
        time.sleep(0.02)  # until nobody is loading any more
        if just_expired:
            cache.delete(KEY, TICKET)
        change_price(db, cache, 2000 + change, order)
        time.sleep(0.04)  # until everybody who had read the old price has finished
        cached = cache.get(KEY)
        stale += cached is not None and int(cached) != 2000 + change
        cache.delete(KEY, TICKET)
    stop.set()
    for reader in crowd:
        reader.join()
    return stale


def main():
    print(f"old price still in the cache after {CHANGES} changes")
    print("                          entry was there   entry had just expired")
    for order in ("delete, then commit", "commit, then delete", "commit, delete, ticket"):
        print(f"{order:<24} {run(order, False):16} {run(order, True):24}")


if __name__ == "__main__":
    main()
