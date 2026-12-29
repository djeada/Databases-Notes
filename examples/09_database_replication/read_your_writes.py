"""Place an order on the primary, look for it on a standby, and count how often it is missing.

python -m read_your_writes        # needs the standby of standby.py, and makes a second one far away
"""

import statistics
import time

import slow_link
import standby
from standby import STANDBY, connect, one

ORDERS = 400
PAUSES = (0, 0.1, 0.2, 0.5, 1, 2, 2.5, 3, 5, 10)  # milliseconds between writing and reading
FAR_AWAY = "127.0.0.5"  # its changes come over a road of 2 ms, the length of about 400 km

NEW = "INSERT INTO orders VALUES (nextval('order_numbers'), 1, current_date, 'open') RETURNING order_id"
FIND = "SELECT count(*) FROM orders WHERE order_id = %s"
REPLAYED = "SELECT pg_last_wal_replay_lsn() >= %s::pg_lsn"


def missing(primary, copy, pause):
    count = 0
    for _ in range(ORDERS):
        number = one(primary, NEW)
        time.sleep(pause / 1000)
        count += not one(copy, FIND, number)
    return count


def wait_for_position(primary, copy):
    """Read only after the standby has replayed everything up to our own commit."""
    count, waits = 0, []
    for _ in range(ORDERS):
        number = one(primary, NEW)
        position = one(primary, "SELECT pg_current_wal_flush_lsn()")
        start = time.perf_counter()
        while not one(copy, REPLAYED, position):
            time.sleep(0.0002)
        waits.append(1000 * (time.perf_counter() - start))
        count += not one(copy, FIND, number)
    return count, statistics.median(waits)


slow_link.start(2)
standby.create("standby2", "127.0.0.3", "standby2", FAR_AWAY)
with connect() as primary, connect(STANDBY) as near, connect(FAR_AWAY) as far:
    primary.execute("CREATE SEQUENCE order_numbers START 1000")
    print(f"orders out of {ORDERS} that the standby does not know yet")
    print("pause (ms)   next door   400 km away")
    for pause in PAUSES:
        print(f"{pause:7} {missing(primary, near, pause):12} {missing(primary, far, pause):13}")
    (near_count, near_wait), (far_count, far_wait) = (
        wait_for_position(primary, copy) for copy in (near, far)
    )
    print(f"position {near_count:11} {far_count:13}")
    print(f"  waited {near_wait:8.1f} ms {far_wait:10.1f} ms")
standby.stop("standby2")
slow_link.stop()
with connect() as primary:
    primary.execute("SELECT pg_drop_replication_slot('standby2')")
