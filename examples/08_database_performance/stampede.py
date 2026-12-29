"""Sixty customers per second look at the bestseller, and its entry in the cache expires.

python -m stampede          # needs PostgreSQL with the big shop, and Redis

The answer takes the database about a quarter of a second. For each of three ways to deal with a
missing entry the program prints the number of queries, the waiting times, and the most queries
that were running at once in each quarter of a second.
"""

import concurrent.futures
import queue
import random
import threading
import time

from also_bought import BESTSELLER, ask_the_database, database, redis_cache

RATE, SECONDS, EXPIRES = 60, 5, 1  # the entry disappears after one second
KEY, OLD, LOCK = "also_bought", "also_bought:old", "also_bought:lock"


class Shop:
    def __init__(self):
        self.cache = redis_cache()
        self.connections = queue.LifoQueue()
        for _ in range(80):
            self.connections.put(database())
        self.running, self.queries, self.guard = 0, 0, threading.Lock()
        self.begin, self.last, self.most = 0, 0, [0] * (4 * SECONDS + 1)

    def count(self, step):
        """A query begins (1) or ends (-1); from now on so many are running."""
        with self.guard:
            now = int(4 * (time.monotonic() - self.begin))
            for quarter in range(max(self.last, 0), min(now, 4 * SECONDS) + 1):
                self.most[quarter] = max(self.most[quarter], self.running)
            self.last = now
            self.running += step
            self.queries += step > 0
            if 0 <= now <= 4 * SECONDS:
                self.most[now] = max(self.most[now], self.running)

    def compute(self):
        db = self.connections.get()
        self.count(1)
        try:
            answer = ask_the_database(db, BESTSELLER)
        finally:
            self.count(-1)
            self.connections.put(db)
        self.cache.set(KEY, answer, ex=60)
        self.cache.set(OLD, answer, ex=3600)  # a copy that lives longer
        return answer

    def everybody_asks(self):
        return self.cache.get(KEY) or self.compute()

    def one_asks(self):
        while (answer := self.cache.get(KEY)) is None:
            if self.cache.set(LOCK, "me", nx=True, ex=10):
                answer = self.cache.get(KEY) or self.compute()  # it may have come in the last moment
                self.cache.delete(LOCK)
                break
            time.sleep(0.02)
        return answer

    def old_answer_meanwhile(self):
        if (answer := self.cache.get(KEY)) is None:
            if self.cache.set(LOCK, "me", nx=True, ex=10):
                threading.Thread(target=self.refresh).start()
            answer = self.cache.get(OLD) or self.one_asks()
        return answer

    def refresh(self):
        self.compute()
        self.cache.delete(LOCK)


def timed(method, planned):
    method()
    return 1000 * (time.monotonic() - planned)


def run(shop, method):
    for _ in range(3):
        shop.compute()  # warm connection, pages in memory
    shop.cache.delete(LOCK)
    shop.cache.pexpire(KEY, 1000 * EXPIRES)
    rng, crowd = random.Random(3), []
    begin = arrival = time.monotonic()
    shop.queries, shop.begin, shop.last, shop.most = 0, begin, 0, [0] * (4 * SECONDS + 1)
    with concurrent.futures.ThreadPoolExecutor(200) as pool:
        while (arrival := arrival + rng.expovariate(RATE)) < begin + SECONDS:
            time.sleep(max(0, arrival - time.monotonic()))
            crowd.append(pool.submit(timed, method, arrival))
    return shop.queries, [request.result() for request in crowd], shop.most[: 4 * SECONDS]


def main():
    shop, curves = Shop(), {}
    print("entry has expired      requests   queries   waited 0.1 s   longest")
    for name in ("everybody_asks", "one_asks", "old_answer_meanwhile"):
        queries, times, curves[name] = run(shop, getattr(shop, name))
        slow = sum(ms > 100 for ms in times)
        print(f"{name:<21} {len(times):9} {queries:9} {slow:14} {max(times):6.0f} ms")
    print("\nmost queries running at once, in each quarter of a second")
    for name, curve in curves.items():
        print(f"{name:<21}" + "".join(f"{running:4}" for running in curve))


if __name__ == "__main__":
    main()
