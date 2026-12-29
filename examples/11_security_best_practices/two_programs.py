"""The old and the new program of the shop at the same table. Can both still work?

    python -m two_programs

The old one knows only the day of an order, the new one only its time. Each writes an order, reads
the one of the other, and looks at an order from long ago.
"""

import os

import psycopg

COLUMN = {"old": "order_date", "new": "ordered_at"}


def work(db, column):
    number = db.execute("SELECT max(order_id) + 1 FROM orders").fetchone()[0]
    db.execute(f"INSERT INTO orders (order_id, customer_id, {column}) VALUES (%s, 1, now())", [number])
    latest = db.execute(f"SELECT order_id, {column} FROM orders ORDER BY order_id DESC LIMIT 2").fetchall()
    ancient = db.execute(f"SELECT order_id, {column} FROM orders WHERE order_id = 1").fetchall()
    missing = [str(order) for order, value in latest + ancient if value is None]
    return f"works, but finds nothing in order {', '.join(missing)}" if missing else "works"


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as shop:
        for name, known in COLUMN.items():
            try:
                print(f"{name} program:", work(shop, known))
            except psycopg.Error as error:
                print(f"{name} program:", str(error).splitlines()[0])
