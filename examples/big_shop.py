#!/usr/bin/env python3
"""Write the big bookshop: the tables of shop.sql with a million orders, as CSV files.

    python examples/big_shop.py folder      # customers.csv, products.csv, orders.csv, order_items.csv

The random numbers have a fixed seed, so everybody gets the same shop.

    customers     50,000   the first three are Alice, Bob and Carol
    products         500   product_id 10, 20, ..., 5000; a few sell very well, most hardly
    orders     1,000,000   from 2023-01-01 to 2025-12-31, order_id grows with the date;
                           about 3% cancelled, and only orders of the last days are open;
                           some customers order far more often than others, 4% never
    order_items            one to five lines per order, about 1.8 on average
"""

import csv
import datetime
import itertools
import random
import sys
from pathlib import Path

CUSTOMERS, PRODUCTS, ORDERS = 50_000, 500, 1_000_000
FIRST_DAY, DAYS = datetime.date(2023, 1, 1), 1096
FIRST = [
    "Ada",
    "Ali",
    "Amir",
    "Ana",
    "Anna",
    "Ben",
    "Chen",
    "Clara",
    "David",
    "Elena",
    "Emil",
    "Emma",
    "Farah",
    "Felix",
    "Hana",
    "Hugo",
    "Ida",
    "Ines",
    "Ivan",
    "Jan",
    "Jonas",
    "Julia",
    "Kofi",
    "Lara",
    "Lea",
    "Leo",
    "Lina",
    "Luca",
    "Maja",
    "Marco",
    "Maria",
    "Mia",
    "Milan",
    "Nadia",
    "Nils",
    "Noah",
    "Nora",
    "Olga",
    "Omar",
    "Otto",
    "Paul",
    "Priya",
    "Rosa",
    "Sami",
    "Sara",
    "Sofia",
    "Tom",
    "Vera",
    "Yuki",
    "Zoe",
]
LAST = [
    "Adams",
    "Ahmed",
    "Bauer",
    "Becker",
    "Berg",
    "Brown",
    "Costa",
    "Diaz",
    "Fischer",
    "Garcia",
    "Haas",
    "Hansen",
    "Ito",
    "Jansen",
    "Jones",
    "Keller",
    "Khan",
    "Klein",
    "Koch",
    "Kowalski",
    "Kim",
    "Lang",
    "Lee",
    "Lopez",
    "Meyer",
    "Moreau",
    "Nguyen",
    "Novak",
    "Okafor",
    "Olsen",
    "Patel",
    "Perez",
    "Rossi",
    "Roth",
    "Santos",
    "Sato",
    "Schmidt",
    "Silva",
    "Singh",
    "Smith",
    "Sommer",
    "Tanaka",
    "Vogel",
    "Wagner",
    "Walker",
    "Weber",
    "Wolf",
    "Wong",
    "Young",
    "Ziegler",
]
TOPIC = [
    "Databases",
    "SQL",
    "Networks",
    "Algorithms",
    "History",
    "Gardening",
    "Cooking",
    "Chess",
    "Astronomy",
    "Statistics",
]
KIND = [
    "Basics",
    "Practice",
    "Handbook",
    "Workbook",
    "Stories",
    "Puzzles",
    "Atlas",
    "Reader",
    "Notebook",
    "Primer",
]
EDITION = ["", " for Beginners", " in Depth", " Made Simple", ", Second Edition"]


def write(folder, name, header, rows):
    with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(header)
        out.writerows(rows)


def running_sum(weights):
    return list(itertools.accumulate(weights))


def customers(rng):
    yield from ((1, "Alice", "alice@example.com"), (2, "Bob", "bob@example.com"))
    yield 3, "Carol", "carol@example.com"
    for number in range(4, CUSTOMERS + 1):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        yield number, f"{first} {last}", f"{first}.{last}.{number}@example.com".lower()


def products(rng):
    titles = [f"{t} {k}{e}" for e in EDITION for k in KIND for t in TOPIC]
    fixed = {10: ("Database Basics", 1500), 20: ("SQL Practice", 2500), 30: ("History of Computing", 1800)}
    titles.remove("SQL Practice")
    titles.append("Compilers Primer")
    for number, title in enumerate(titles, 1):
        price = 100 * rng.randint(8, 60) - rng.choice((0, 1, 10))
        title, price = fixed.get(number * 10, (title, price))
        yield number * 10, title, price, rng.randint(0, 400)


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2025)
    write(folder, "customers", ("customer_id", "name", "email"), customers(rng))
    goods = list(products(rng))
    write(folder, "products", ("product_id", "title", "price_cents", "stock"), goods)

    days = [FIRST_DAY + datetime.timedelta(d) for d in range(DAYS)]
    # the shop grows, and it sells more before Christmas
    weights = [1 + d / DAYS + (1.5 if day.month == 12 and day.day < 24 else 0) for d, day in enumerate(days)]
    dates = sorted(rng.choices(range(DAYS), cum_weights=running_sum(weights), k=ORDERS))
    keenness = [0 if rng.random() < 0.04 else rng.paretovariate(1.6) for _ in range(CUSTOMERS)]
    keenness[:3] = [1, 1, 1]
    buyers = rng.choices(range(1, CUSTOMERS + 1), cum_weights=running_sum(keenness), k=ORDERS)

    def orders():
        for number, (day, buyer) in enumerate(zip(dates, buyers), 1):
            age = DAYS - day  # 1 on the last day
            status = "cancelled" if rng.random() < 0.03 else "completed"
            if rng.random() < 0.9 ** (age - 1) or rng.random() < 0.0002:
                status = "open"
            yield number, buyer, days[day].isoformat(), status

    write(folder, "orders", ("order_id", "customer_id", "order_date", "status"), orders())

    popularity = running_sum(1 / (rank + 3) for rank in range(PRODUCTS))
    ranking = rng.sample(goods, PRODUCTS)
    lines = rng.choices((1, 2, 3, 4, 5), (50, 28, 14, 6, 2), k=ORDERS)
    picks = iter(rng.choices(ranking, cum_weights=popularity, k=sum(lines) * 2))

    def items():
        for order, count in enumerate(lines, 1):
            seen = set()
            while len(seen) < count:
                product = next(picks)
                if product[0] in seen:
                    continue
                seen.add(product[0])
                quantity = 1 if rng.random() < 0.85 else rng.randint(2, 6)
                yield order, len(seen), product[0], quantity, product[2]

    header = ("order_id", "line_number", "product_id", "quantity", "unit_price_cents")
    write(folder, "order_items", header, items())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
