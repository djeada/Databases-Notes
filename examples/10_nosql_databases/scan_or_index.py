"""Which carts contain "SQL Practice"? Ask all carts, or keep a second set of keys.

python -m scan_or_index
"""

import random

import redis

CARTS, BOOK = 100_000, 20


def fill(shop):
    dice = random.Random(1)
    pipe = shop.pipeline(transaction=False)
    for customer in range(1, CARTS + 1):
        books = dice.sample(range(10, 5001, 10), 3)
        pipe.hset(f"cart:{customer}", mapping=dict.fromkeys(books, 1))
        for book in books:
            pipe.sadd(f"in_carts:{book}", customer)
        if customer % 1000 == 0:
            pipe.execute()


def ask_every_cart(shop):
    found = set()
    pipe = shop.pipeline(transaction=False)
    position = None
    while position != 0:
        position, carts = shop.scan(position or 0, match="cart:*", count=1000)
        for cart in carts:
            pipe.hexists(cart, BOOK)
        found |= {cart for cart, yes in zip(carts, pipe.execute()) if yes}
    return found


def ask_the_index(shop):
    return shop.smembers(f"in_carts:{BOOK}")


if __name__ == "__main__":
    client = redis.Redis(decode_responses=True)
    client.flushall()
    fill(client)
    for method in (ask_every_cart, ask_the_index):
        client.config_resetstat()
        carts = method(client)
        statistics = client.info("commandstats").values()
        commands = sum(command["calls"] for command in statistics) - 1  # without the reset itself
        print(f"{method.__name__:<16}{len(carts):>5} carts found with {commands:>8,} commands")
    client.flushall()
