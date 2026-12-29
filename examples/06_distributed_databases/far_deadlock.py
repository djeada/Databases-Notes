"""Two transactions wait for each other, but on two different servers.

python -m shards 2 --small
python -m far_deadlock

Alice changes book 20 on server 1 and then on server 2, Bob the other way round.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg

FIRST, SECOND = "127.0.0.11", "127.0.0.12"
both_have_one = threading.Barrier(2)
both_have_waited = threading.Barrier(2)


def change(*hosts):
    servers = [psycopg.connect(host=host, user="shop", dbname="shop") for host in hosts]
    for db in servers:
        db.execute("SET lock_timeout = '5s'")
    try:
        for db in servers:
            db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 20")
            if db is servers[0]:
                both_have_one.wait()
        return "done"
    except psycopg.errors.DeadlockDetected:
        return "the server has noticed the deadlock"
    except psycopg.errors.LockNotAvailable:
        both_have_waited.wait()  # keep the lock, so that the other one is not saved by our rollback
        return "gave up after 5 seconds"
    finally:
        for db in servers:
            db.rollback()


if __name__ == "__main__":
    with ThreadPoolExecutor(2) as pool:
        alice, bob = pool.submit(change, FIRST, SECOND), pool.submit(change, SECOND, FIRST)
    print("Alice:", alice.result())
    print("Bob:  ", bob.result())
