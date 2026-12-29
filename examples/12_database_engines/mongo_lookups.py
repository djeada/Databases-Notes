"""Four clients look up the orders of customers while a fifth sells books, with and without an index.

python -m mongo_lookups        # needs the orders of mongo_shop.py; drops and creates indexes
"""

import os
import random
import statistics
import threading
import time

from pymongo import MongoClient

SECONDS, CLIENTS, CUSTOMERS = 5, 4, 50_000
db = MongoClient(os.environ["MONGODB_URL"]).shop


def run():
    """Lookups per second, and the milliseconds that a sale takes in the meantime."""
    lookups, sales, end = [], [], time.monotonic() + SECONDS

    def look_up(client):
        rng = random.Random(client)
        while time.monotonic() < end:
            db.orders.find({"customer.id": rng.randint(1, CUSTOMERS)}).to_list()
            lookups.append(1)

    def sell():
        while time.monotonic() < end:
            begin = time.perf_counter()
            db.products.update_one({"_id": 10}, {"$inc": {"stock": -1}})
            sales.append(1000 * (time.perf_counter() - begin))
            time.sleep(0.02)

    threads = [threading.Thread(target=look_up, args=(client,)) for client in range(CLIENTS)]
    threads.append(threading.Thread(target=sell))
    begin = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return len(lookups) / (time.monotonic() - begin), statistics.median(sales)


if __name__ == "__main__":
    print("                 lookups per second    one sale")
    for name in ("without index", "with index"):
        db.orders.drop_indexes()
        if name == "with index":
            db.orders.create_index("customer.id")
        rate, sale = run()
        print(f"{name:<17}{rate:>18,.1f}{sale:>9.1f} ms")
