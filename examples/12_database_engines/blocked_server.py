"""How long do other clients of Redis wait while one client does something slow?

python -m blocked_server          # a million keys; prints the slowest answer to PING
python -m blocked_server times    # one line per PING during KEYS and SCAN, for the figure
"""

import multiprocessing
import sys
import time

import redis

KEYS = 1_000_000


def ping(stop, pipe):
    """Another client: send PING again and again and note when it was sent and how long it took."""
    shop, answers = redis.Redis(), []
    shop.ping()
    pipe.send("ready")
    while not stop.is_set():
        start = time.monotonic()
        shop.ping()
        answers.append((start, 1000 * (time.monotonic() - start)))
        time.sleep(0.002)
    pipe.send(answers)


def watch(slow):
    stop, (mine, theirs) = multiprocessing.Event(), multiprocessing.Pipe()
    other = multiprocessing.Process(target=ping, args=(stop, theirs))
    other.start()
    mine.recv()
    time.sleep(0.1)
    start = time.monotonic()
    slow()
    seconds = time.monotonic() - start
    time.sleep(0.1)
    stop.set()
    answers = mine.recv()
    other.join()
    return seconds, [(when - start, took) for when, took in answers]


def main(times):
    shop = redis.Redis()
    shop.flushall()
    pipe = shop.pipeline(transaction=False)
    for first in range(0, KEYS, 1000):
        pipe.mset({f"page:{number}": 1 for number in range(first, first + 1000)})
        if first % 20_000 == 0:
            pipe.execute()
    pipe.execute()
    work = {
        "KEYS": lambda: shop.keys("page:77*"),
        "SCAN": lambda: list(shop.scan_iter("page:77*", count=1000)),
    }
    for name, slow in work.items():
        seconds, answers = watch(slow)
        if times:
            print(*(f"{name} {1000 * when:.1f} {took:.2f}" for when, took in answers), sep="\n")
        else:
            slowest = max(took for _, took in answers)
            print(f"{name:<6}took {1000 * seconds:5.0f} ms, the slowest PING meanwhile {slowest:6.1f} ms")
    shop.flushall()


if __name__ == "__main__":
    main(sys.argv[1:] == ["times"])
