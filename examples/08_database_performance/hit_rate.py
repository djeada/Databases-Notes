"""Replay the sales of the shop against a Redis that has room for only some of the books.

python -m hit_rate          # needs PostgreSQL with the big shop, and Redis
"""

import collections

from also_bought import database, redis_cache

VIEWS, WARM_UP = 20_000, 5_000
PAGE = "x" * 10_000  # one product page as HTML


def best_possible(size, books=500):
    """The share of the views that go to the most popular books: the k-th has the weight 1 / (k + 2)."""
    return sum(1 / (k + 2) for k in range(1, size + 1)) / sum(1 / (k + 2) for k in range(1, books + 1))


def exact_lru(views, size):
    """A cache that always throws out the book that nobody has looked at for the longest time."""
    pages, hits = collections.OrderedDict(), 0
    for number, book in enumerate(views):
        hits += book in pages and number >= WARM_UP
        pages[book] = True
        pages.move_to_end(book)
        if len(pages) > size:
            pages.popitem(last=False)
    return hits / (len(views) - WARM_UP)


def redis_hits(cache, views, size, policy):
    cache.flushall()
    cache.config_set("maxmemory", 0)
    cache.config_set("maxmemory-policy", policy)
    empty = cache.info("memory")["used_memory"] + 40_000  # and some room for the connection
    cache.set("page", PAGE)
    cache.config_set("maxmemory", empty + size * cache.memory_usage("page"))
    hits = 0
    for number, book in enumerate(views):
        if cache.get(f"page:{book}") is None:
            cache.set(f"page:{book}", PAGE)
        elif number >= WARM_UP:
            hits += 1
    cache.config_set("maxmemory", 0)
    return hits / (len(views) - WARM_UP)


def main():
    db, cache = database(), redis_cache()
    sales = (
        "SELECT product_id FROM order_items WHERE order_id > 900000 ORDER BY order_id, line_number LIMIT %s"
    )
    views = [book for (book,) in db.execute(sales, [VIEWS])]
    print("room for    best possible   exact LRU   Redis LRU   Redis random   Redis LFU")
    for size in (25, 50, 100, 200, 400):
        policies = ("allkeys-lru", "allkeys-random", "allkeys-lfu")
        lru, chance, lfu = (redis_hits(cache, views, size, policy) for policy in policies)
        print(
            f"{size:4} books {best_possible(size):13.0%} {exact_lru(views, size):13.0%}"
            f" {lru:11.0%} {chance:13.0%} {lfu:12.0%}"
        )


if __name__ == "__main__":
    main()
