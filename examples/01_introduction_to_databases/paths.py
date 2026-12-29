"""Count the records that a program meets on its way to the answer, in four arrangements of the big shop.

python -m paths
"""

import itertools
import os
from pathlib import Path

import duckdb

ORDER, BOOK = 500_000, 20
FILES = Path(os.environ.get("BIG_SHOP", "."))


def file(name):
    return f"read_csv('{next(FILES.rglob(name + '.csv'))}')"


db = duckdb.connect()
LINES = db.execute(
    f"""SELECT c.customer_id, o.order_id, i.product_id FROM {file("customers")} AS c
        LEFT JOIN {file("orders")} AS o USING (customer_id) LEFT JOIN {file("order_items")} AS i USING (order_id)
        ORDER BY 1, 2, 3"""
).fetchall()


def customers_on_top(order=None):
    """Customer, below it the orders, below these the books. Without an order: walk through everything."""
    met = 0
    for _, orders in itertools.groupby(LINES, key=lambda line: line[0]):
        met += 1
        for number, lines in itertools.groupby(orders, key=lambda line: line[1]):
            met += 0 if number is None else 1
            found = number == order
            if found or order is None:
                met += sum(book is not None for *_, book in lines)
            if found and order is not None:
                return met
    return met


def books_on_top(book=None):
    """Book, below it a record for each sale, with the order and the customer copied into it."""
    met = 0
    sales = sorted((line[2], line[1]) for line in LINES if line[2] is not None)
    for number, group in itertools.groupby(sales, key=lambda sale: sale[0]):
        if book in (None, number):
            met += 1 + sum(1 for _ in group)
    return met


def linked(order=None, book=None):
    """Every record once. From an order to its lines and their books, or from a book to lines, orders, customers."""
    if order is not None:
        return 1 + 2 * sum(number == order for _, number, _ in LINES)
    return 1 + 3 * sum(product == book for *_, product in LINES)


if __name__ == "__main__":
    print(f"{'':<24}{f'what is in order {ORDER:,}?':>28}{f'who has bought book {BOOK}?':>26}")
    print(f"{'tree, customers on top':<24}{customers_on_top(ORDER):>28,}{customers_on_top():>26,}")
    print(f"{'tree, books on top':<24}{books_on_top():>28,}{books_on_top(BOOK):>26,}")
    print(f"{'every record once':<24}{linked(order=ORDER):>28,}{linked(book=BOOK):>26,}")
