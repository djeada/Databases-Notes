"""How many bytes does a shopping cart with five books need in Redis?

python -m cart_shapes            # 50,000 carts in each of four shapes, without and with an expiry
python -m cart_shapes grow       # one hash that gets longer and longer
"""

import json
import sys

import redis

CARTS = 50_000
BOOKS = {10: 1, 20: 1, 570: 1, 2000: 1, 4310: 2}
DAY = 86_400


def json_lines(shop, cart, ttl):
    lines = [{"product_id": book, "quantity": number} for book, number in BOOKS.items()]
    shop.set(cart, json.dumps(lines), ex=ttl)


def json_short(shop, cart, ttl):
    shop.set(cart, json.dumps(BOOKS), ex=ttl)


def one_hash(shop, cart, ttl):
    shop.hset(cart, mapping=BOOKS)
    if ttl:
        shop.expire(cart, ttl)


def key_per_book(shop, cart, ttl):
    for book, number in BOOKS.items():
        shop.set(f"{cart}:{book}", number, ex=ttl)


def used(shop):
    memory = shop.info("memory")
    return memory["used_memory"] - memory["mem_clients_normal"]  # without the buffers of this program


def bytes_per_cart(shop, shape, ttl):
    shop.flushall()
    before = used(shop)
    pipe = shop.pipeline(transaction=False)
    for customer in range(1, CARTS + 1):
        shape(pipe, f"cart:{customer}", ttl)
        if customer % 1000 == 0:
            pipe.execute()
    return (used(shop) - before) / CARTS


def shapes(shop):
    print(f"{'shape':<14}{'keys':>6}{'bytes per cart':>16}{'with expiry':>13}")
    for shape in (json_lines, json_short, one_hash, key_per_book):
        plain, expiring = (bytes_per_cart(shop, shape, ttl) for ttl in (None, DAY))
        keys = shop.dbsize() // CARTS
        print(f"{shape.__name__:<14}{keys:>6}{plain:>16.0f}{expiring:>13.0f}")
    shop.flushall()


def grow(shop):
    print(f"{'fields':>6}{'bytes':>9}{'per field':>11}  encoding")
    for fields in (5, 50, 200, 512, 513, 1000, 5000):
        shop.delete("cart:0")
        shop.hset("cart:0", mapping={10 * number: 1 for number in range(1, fields + 1)})
        size = shop.memory_usage("cart:0", samples=0)
        print(f"{fields:>6}{size:>9,}{size / fields:>11.1f}  {shop.object('encoding', 'cart:0')}")
    shop.delete("cart:0")


if __name__ == "__main__":
    client = redis.Redis(decode_responses=True)
    grow(client) if sys.argv[1:] == ["grow"] else shapes(client)
