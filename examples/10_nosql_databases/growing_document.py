"""What does one more review cost, inside the product and in a collection of its own?

python -m growing_document

For a product with more and more reviews: its size, what the server writes to its data files after one
more review, and how long it takes to write the review and to read the page with the three newest ones.
The server is asked for a checkpoint after each review, so that no two of them share one. The numbers
are medians of 7 reviews; what an idle server writes at a checkpoint is subtracted.
"""

import os
import random
import statistics
import time

import bson
from pymongo import MongoClient

client = MongoClient(os.environ["MONGODB_URL"])
db = client.reviews
rng = random.Random(1)
WORDS = [
    "a",
    "clear",
    "book",
    "with",
    "small",
    "examples",
    "I",
    "liked",
    "the",
    "chapters",
    "about",
    "indexes",
]


def review(number):
    text = " ".join(rng.choices(WORDS, k=36))[:160]
    return {"customer_id": number, "stars": rng.randint(1, 5), "text": text.ljust(160, ".")}


def written():
    """Bytes in the journal and in the data files since the start of the server."""
    status = client.admin.command("serverStatus")["wiredTiger"]
    return status["log"]["log bytes of payload data"], status["block-manager"]["bytes written"]


def checkpoint():
    client.admin.command("fsync")


def milliseconds(action):
    begin = time.perf_counter()
    action()
    return 1000 * (time.perf_counter() - begin)


def cost(count, add, page):
    """Medians: journal bytes, data file bytes, milliseconds to write and to read."""
    checkpoint()
    results = []
    for number in range(count, count + 7):
        before = written()
        checkpoint()
        idle = written()
        new = review(number)
        writing = milliseconds(lambda new=new: add(new))
        journal = written()[0] - idle[0]
        checkpoint()
        files = written()[1] - idle[1] - (idle[1] - before[1])
        results.append((journal, files, writing, milliseconds(page)))
    return [statistics.median(column) for column in zip(*results)]


def inside(count):
    product = {"_id": 10, "title": "Database Basics", "reviews": [review(n) for n in range(count)]}
    db.products.insert_one(product)
    numbers = cost(
        count,
        lambda new: db.products.update_one({"_id": 10}, {"$push": {"reviews": new}}),
        lambda: db.products.find_one({"_id": 10}, {"reviews": {"$slice": -3}}),
    )
    return len(bson.encode(product)), numbers


def outside(count):
    db.products.insert_one({"_id": 10, "title": "Database Basics"})
    db.reviews.create_index([("product_id", 1), ("_id", -1)])
    db.reviews.insert_many([{"product_id": 10} | review(n) for n in range(count)])
    numbers = cost(
        count,
        lambda new: db.reviews.insert_one({"product_id": 10} | new),
        lambda: (
            db.products.find_one({"_id": 10}),
            list(db.reviews.find({"product_id": 10}).sort("_id", -1).limit(3)),
        ),
    )
    return len(bson.encode(db.reviews.find_one())), numbers


if __name__ == "__main__":
    print("            place of                 journal  data files   write    read")
    print("reviews  the reviews  document bytes   bytes          KB      ms      ms")
    for count in (10, 1_000, 10_000, 60_000):
        for name, place in (("product", inside), ("their own", outside)):
            client.drop_database("reviews")
            size, (journal, files, writing, reading) = place(count)
            print(
                f"{count:>7,}  {name:<11}{size:>16,}{journal:>8,.0f}{files / 1024:>12,.0f}"
                f"{writing:>8.1f}{reading:>8.1f}"
            )
