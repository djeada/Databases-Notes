"""Make room for a fifth shard while the other four are full.

python -m move_slots          # after python -m shards 4 and python -m shards load

Every customer belongs to one of 1,024 slots, and a table says on which shard a slot lives. One slot
after the other is copied to the new shard, and the table is changed. The old rows are deleted at the end.
"""

import statistics
import time
from collections import defaultdict

from shards import Router, create, place, running, send

SLOTS = 1024
MINE = {
    "customers": "SELECT * FROM customers WHERE customer_id = ANY('{{{}}}')",
    "orders": "SELECT * FROM orders WHERE customer_id = ANY('{{{}}}')",
    "order_items": "SELECT i.* FROM order_items i JOIN orders USING (order_id) WHERE customer_id = ANY('{{{}}}')",
}


def move(old, new, customers):
    """During this time the slot is closed: its customers have to wait."""
    with new.transaction():
        for table, query in MINE.items():
            send(old, query.format(",".join(map(str, customers))), new, table)


def clean(old, customers):
    with old.transaction():
        lines = (
            "DELETE FROM order_items i USING orders o WHERE o.order_id = i.order_id AND customer_id = ANY(%s)"
        )
        old.execute(lines, [customers])
        old.execute("DELETE FROM orders WHERE customer_id = ANY(%s)", [customers])
        old.execute("DELETE FROM customers WHERE customer_id = ANY(%s)", [customers])


def show(shards, text):
    counts = [db.execute("SELECT count(*) FROM orders").fetchone()[0] for db in shards.values()]
    print(f"{text:9}" + " ".join(f"{count:8,}" for count in counts))
    return counts


def main():
    old = len(running())
    create(old + 1, first=old + 1)
    shards = Router(old + 1).shards
    new = shards[old + 1]
    send(shards[1], "SELECT * FROM products", new, "products")
    new.execute("CREATE INDEX ON orders (customer_id)")
    new.execute("SET session_replication_role = replica")  # do not check the foreign keys once more

    members = defaultdict(list)
    for number in range(1, old + 1):
        for (customer,) in shards[number].execute("SELECT customer_id FROM customers"):
            members[place(customer) % SLOTS].append(customer)
    table = {slot: slot % old + 1 for slot in range(SLOTS)}  # the same as place % 4 + 1

    print("orders on       1        2        3        4        5")
    show(shards, "before")
    leaving = [slot for slot in range(SLOTS) if slot // old % (old + 1) == 0][: SLOTS // (old + 1)]
    closed, gone = [], defaultdict(list)
    for slot in leaving:
        source, begin = shards[table[slot]], time.perf_counter()
        move(source, new, members[slot])
        table[slot] = old + 1
        closed.append(1000 * (time.perf_counter() - begin))
        gone[source] += members[slot]
    show(shards, "copied")
    for source, customers in gone.items():
        clean(source, customers)
    moved = show(shards, "cleaned")[-1]
    print(f"{len(leaving)} of {SLOTS} slots and {moved:,} orders have moved")
    print(f"a slot was closed for {statistics.median(closed):.0f} ms (median)")


if __name__ == "__main__":
    main()
