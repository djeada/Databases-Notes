"""Eight clients send orders while the primary dies. Which confirmed orders are still there?

python -m outage 1            # write concern: the primary alone confirms
python -m outage majority     # a majority of the servers confirms

Needs the three servers of replica_set.py. Servers that are down are started again before and after.
"""

import sys
import threading
import time
from collections import Counter

from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern
from replica_set import address, send, start, state, wait

CLIENTS, BEFORE, AFTER = 8, 3, 3


def main(concern):
    client = MongoClient([address(1), address(2)], replicaSet="shop")
    concern = WriteConcern(w=int(concern) if concern.isdigit() else concern)
    orders = client.shop.get_collection("outage", write_concern=concern)
    orders.drop()
    primary = 1 if state(1) == "PRIMARY" else 2
    confirmed, failed, seconds, pauses, end = [], [], Counter(), [], [float("inf")]
    begin = time.monotonic()

    def buy(number):
        order, latest = number, begin
        while time.monotonic() < end[0]:
            try:
                orders.insert_one({"_id": order})
                confirmed.append(order)
            except PyMongoError as error:
                failed.append(error)
            now = time.monotonic()
            seconds[int(now - begin)] += 1
            pauses.append(now - latest)
            order, latest = order + CLIENTS, now

    threads = [threading.Thread(target=buy, args=(number,)) for number in range(CLIENTS)]
    for thread in threads:
        thread.start()
    time.sleep(BEFORE)
    send("kill", primary)
    other, already = 3 - primary, len(confirmed) + CLIENTS
    wait(lambda: state(other) == "PRIMARY" and len(confirmed) > already)
    end[0] = time.monotonic() + AFTER
    for thread in threads:
        thread.join()
    start(primary)
    wait(lambda: state(primary) in ("SECONDARY", "PRIMARY"))
    found = {order["_id"] for order in orders.find()}
    print(f"server {primary} was killed, server {other} took over")
    print(f"confirmed orders   {len(confirmed):,}")
    print(f"of these missing   {len(set(confirmed) - found):,}")
    print(f"errors             {len(failed):,}")
    print(f"longest pause      {max(pauses):.1f} s")
    print("orders per second ", *(seconds[second] for second in range(max(seconds) + 1)))


if __name__ == "__main__":
    main(sys.argv[1])
