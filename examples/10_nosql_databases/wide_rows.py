"""Write CSV files for Cassandra from the big shop, which has to be in the folder big_shop.

python -m wide_rows

orders_by_customer.csv    the orders of customers 1 to 5,000, with the titles of their books
orders_by_day.csv         the orders of all customers in the last week of 2025
views_by_book.csv         100,000 invented visits to the page of book 1090, the bestseller
"""

import datetime
import random
import uuid

import duckdb

BESTSELLER, VIEWS = 1090, 100_000


def write_orders(shop):
    shop.execute("""
        COPY (
            SELECT customer_id, order_date, order_id, status, sum(quantity * unit_price_cents) AS total_cents,
                   '[' || string_agg('''' || title || '''', ', ' ORDER BY line_number) || ']' AS books
            FROM orders JOIN order_items USING (order_id) JOIN products USING (product_id)
            WHERE customer_id <= 5000
            GROUP BY ALL ORDER BY order_id
        ) TO 'orders_by_customer.csv' (HEADER)""")
    shop.execute("""
        COPY (SELECT order_date, order_id, customer_id, status FROM orders WHERE order_date >= '2025-12-25')
        TO 'orders_by_day.csv' (HEADER)""")


def write_views():
    dice, when = random.Random(1), datetime.datetime(2025, 12, 1)
    with open("views_by_book.csv", "w") as file:
        print("product_id,viewed_at,session_id,customer_id,came_from", file=file)
        for _ in range(VIEWS):
            when += datetime.timedelta(milliseconds=dice.expovariate(1 / 5000))
            session = uuid.UUID(int=dice.getrandbits(128), version=4)
            origin = dice.choice(("search", "start page", "newsletter"))
            time = when.isoformat(sep=" ", timespec="milliseconds")
            print(f"{BESTSELLER},{time}+0000,{session},{dice.randint(1, 50_000)},{origin}", file=file)


def main():
    shop = duckdb.connect()
    for table in ("orders", "order_items", "products"):
        shop.execute(f"CREATE VIEW {table} AS FROM 'big_shop/{table}.csv'")
    write_orders(shop)
    write_views()
    for name in ("orders_by_customer", "orders_by_day", "views_by_book"):
        (rows,) = shop.execute(f"SELECT count(*) FROM '{name}.csv'").fetchone()
        print(f"{name}.csv: {rows:,} rows")
    sales, best = shop.execute(f"""
        SELECT sum(n), max(n) FROM (
            SELECT count(*) AS n FROM order_items JOIN orders USING (order_id)
            WHERE product_id = {BESTSELLER} GROUP BY date_trunc('month', order_date))""").fetchone()
    print(f"book {BESTSELLER} was ordered {sales:,} times in 36 months, {best:,} times in the best one")


if __name__ == "__main__":
    main()
