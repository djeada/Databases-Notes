"""Three pages of the shop, one of them with the classic fault, and a test that finds it.

python -m search_page
"""

import os

import psycopg

ORDERS = {"title": "title", "cheapest": "price_cents"}


def search_wrong(db, word):
    return db.execute(f"SELECT title FROM products WHERE title ILIKE '%{word}%'").fetchall()


def search_right(db, word):
    return db.execute("SELECT title FROM products WHERE title ILIKE %s", [f"%{word}%"]).fetchall()


def list_products(db, order):
    return db.execute(f"SELECT title FROM products ORDER BY {ORDERS[order]}").fetchall()


def report_wrong(db, name):
    query = "SELECT customer_id FROM customers"
    if name:
        query += f" WHERE name = '{name}'"
    return db.execute(query).fetchall()


def main():
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as db:
        for page in (search_wrong, search_right, report_wrong):
            try:
                page(db, "O'Brien")
                print(f"{page.__name__:<14}treats the name as a name")
            except psycopg.errors.SyntaxError as error:
                print(f"{page.__name__:<14}{error.diag.message_primary}")


if __name__ == "__main__":
    main()
