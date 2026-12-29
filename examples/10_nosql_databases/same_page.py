"""Three jobs of the bookshop, done with tables in PostgreSQL and with documents in MongoDB.

python -m same_page        # needs the big shop in both, see load_shop.py; it makes the indexes it needs

Counts what each server touches: the rows or documents, the pages in its cache, and the bytes of the
answer (in PostgreSQL the text of all columns, in MongoDB the BSON documents).
"""

import os

import bson
import psycopg
from pymongo import MongoClient

ALICE, BOOK = 1, 20
shop = MongoClient(os.environ["MONGODB_URL"]).shop
tables = psycopg.connect("host=127.0.0.1 user=shop dbname=shop", autocommit=True)

ORDERS = """SELECT order_id, order_date, status, title, quantity, unit_price_cents
    FROM orders JOIN order_items USING (order_id) JOIN products USING (product_id)
    WHERE customer_id = %s"""
SOLD = "SELECT sum(quantity) FROM order_items WHERE product_id = %s"


def scans(plan):
    """Rows that the scans of a plan have fetched from the tables."""
    rows = plan["Actual Rows"] * plan["Actual Loops"] if "Relation Name" in plan else 0
    return rows + sum(scans(child) for child in plan.get("Plans", []))


def in_tables(query, *parameters):
    answer = tables.execute(query, parameters).fetchall()
    explain = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {query}"
    plan = tables.execute(explain, parameters).fetchone()[0][0]["Plan"]
    size = sum(len(str(value)) for row in answer for value in row)
    return round(scans(plan)), plan["Shared Hit Blocks"] + plan["Shared Read Blocks"], size


def pages():
    cache = shop.client.admin.command("serverStatus")["wiredTiger"]["cache"]
    return cache["pages requested from the cache"]


def in_documents(pipeline):
    shop.orders.aggregate(pipeline).to_list()
    before = pages()
    idle = pages() - before
    answer = shop.orders.aggregate(pipeline).to_list()
    touched = pages() - before - 2 * idle
    explain = {"aggregate": "orders", "pipeline": pipeline, "cursor": {}}
    plan = shop.command("explain", explain, verbosity="executionStats")
    stats = plan.get("executionStats") or plan["stages"][0]["$cursor"]["executionStats"]
    return stats["totalDocsExamined"], touched, sum(len(bson.encode(document)) for document in answer)


def show(job, left, right):
    print(f"{job:<26}", *(f"{n:>9,}" if n is not None else " " * 9 for n in (*left, *right)))


tables.execute("CREATE INDEX ON orders (customer_id)")
tables.execute("CREATE INDEX ON order_items (product_id)")
tables.execute("VACUUM ANALYZE")
shop.orders.create_index("customer.id")
shop.orders.create_index("items.product_id")

print(f"{'':<26}{'PostgreSQL':>29}{'MongoDB':>30}")
print(f"{'':<26}", *(f"{name:>9}" for name in ("rows", "pages", "bytes", "documents", "pages", "bytes")))
show("all orders of Alice", in_tables(ORDERS, ALICE), in_documents([{"$match": {"customer.id": ALICE}}]))
sold = [
    {"$match": {"items.product_id": BOOK}},
    {"$unwind": "$items"},
    {"$match": {"items.product_id": BOOK}},
    {"$group": {"_id": None, "copies": {"$sum": "$items.quantity"}}},
]
show("copies sold of one book", in_tables(SOLD, BOOK), in_documents(sold))
renamed = tables.execute(
    "UPDATE products SET title = 'SQL in Practice' WHERE product_id = %s", [BOOK]
).rowcount
shop.products.update_one({"_id": BOOK}, {"$set": {"title": "SQL in Practice"}})
copies = shop.orders.update_many(
    {"items.product_id": BOOK},
    {"$set": {"items.$[book].title": "SQL in Practice"}},
    array_filters=[{"book.product_id": BOOK}],
).modified_count
show("a new title for this book", (renamed, None, None), (1 + copies, None, None))
