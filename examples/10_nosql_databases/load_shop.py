"""Load the big bookshop into MongoDB, as documents or as tables.

python -m big_shop csv                  # first write the CSV files, see examples/big_shop.py
python -m load_shop csv documents       # collections orders (with their lines), products, customers
python -m load_shop csv tables          # collections order_rows, item_rows, products, customers
python -m load_shop csv documents 2025  # only the orders of one year
"""

import csv
import datetime
import itertools
import os
import sys
from pathlib import Path

from pymongo import MongoClient


def rows(folder, table):
    with open(Path(folder) / f"{table}.csv", newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            yield {key: int(value) if value.isdigit() else value for key, value in row.items()}


def insert(collection, documents, size=10_000):
    collection.drop()
    documents = iter(documents)
    while batch := list(itertools.islice(documents, size)):
        collection.insert_many(batch, ordered=False)
    print(f"{collection.name:<12}{collection.estimated_document_count():>10,}")


def orders(folder, year):
    """The orders of the year, or all of them, each with its lines."""
    lines = itertools.groupby(rows(folder, "order_items"), key=lambda line: line["order_id"])
    for order, (number, items) in zip(rows(folder, "orders"), lines):
        assert order["order_id"] == number
        if order["order_date"].startswith(year):
            order["order_date"] = datetime.datetime.fromisoformat(order["order_date"])
            yield order, items


def main(folder, form, year=""):
    db = MongoClient(os.environ["MONGODB_URL"], w=1).shop
    names = {row["customer_id"]: row["name"] for row in rows(folder, "customers")}
    titles = {row["product_id"]: row["title"] for row in rows(folder, "products")}
    insert(db.customers, ({"_id": row.pop("customer_id"), **row} for row in rows(folder, "customers")))
    insert(db.products, ({"_id": row.pop("product_id"), **row} for row in rows(folder, "products")))
    if form == "documents":
        insert(
            db.orders,
            (
                {
                    "_id": order["order_id"],
                    "customer": {"id": order["customer_id"], "name": names[order["customer_id"]]},
                    "order_date": order["order_date"],
                    "status": order["status"],
                    "items": [
                        {
                            "product_id": item["product_id"],
                            "title": titles[item["product_id"]],
                            "quantity": item["quantity"],
                            "unit_price_cents": item["unit_price_cents"],
                        }
                        for item in items
                    ],
                }
                for order, items in orders(folder, year)
            ),
        )
    else:
        insert(db.order_rows, ({"_id": order.pop("order_id"), **order} for order, _ in orders(folder, year)))
        insert(db.item_rows, (dict(item) for _, items in orders(folder, year) for item in items))


if __name__ == "__main__":
    main(*sys.argv[1:])
