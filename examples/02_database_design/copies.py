"""Three questions to the big shop, first with normalized tables and then with something stored twice.

python -m copies        # counts the pages of 8 kB that PostgreSQL has to look at
"""

import os

import psycopg

ORDER, BOOK, DAY = 769903, 1090, "2025-12-16"
QUESTIONS = {
    "the page of one order": (
        f"""SELECT o.order_date, c.name, p.title, i.quantity FROM orders AS o JOIN customers AS c USING (customer_id)
            JOIN order_items AS i USING (order_id) JOIN products AS p USING (product_id) WHERE o.order_id = {ORDER}""",
        f"SELECT order_date, name, title, quantity FROM flat WHERE order_id = {ORDER}",
    ),
    "the ten largest orders": (
        """SELECT order_id, sum(quantity * unit_price_cents) AS total FROM order_items
           GROUP BY order_id ORDER BY total DESC LIMIT 10""",
        "SELECT order_id, total_cents FROM orders ORDER BY total_cents DESC LIMIT 10",
    ),
    "one book on one day": (
        f"""SELECT sum(quantity) FROM order_items JOIN orders USING (order_id)
            WHERE product_id = {BOOK} AND order_date = '{DAY}'""",
        f"SELECT sum(quantity) FROM flat WHERE product_id = {BOOK} AND order_date = '{DAY}'",
    ),
}
COPIES = """
    CREATE TABLE flat AS SELECT * FROM orders JOIN customers USING (customer_id) JOIN order_items USING (order_id)
        JOIN products USING (product_id) ORDER BY order_id, line_number;
    ALTER TABLE flat ADD PRIMARY KEY (order_id, line_number);
    CREATE INDEX ON flat (product_id, order_date) INCLUDE (quantity);

    ALTER TABLE orders ADD COLUMN total_cents INTEGER NOT NULL DEFAULT 0;
    UPDATE orders SET total_cents = lines.total
        FROM (SELECT order_id, sum(quantity * unit_price_cents) AS total FROM order_items GROUP BY 1) AS lines
        WHERE lines.order_id = orders.order_id;
    CREATE INDEX ON orders (total_cents);"""


def pages(db, question):
    plan = db.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + question).fetchone()[0][0]["Plan"]
    return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]


def megabytes(db, *tables):
    return sum(db.execute("SELECT pg_table_size(%s::regclass)", (t,)).fetchone()[0] for t in tables) / 2**20


def main():
    db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
    db.execute("SET max_parallel_workers_per_gather = 0")
    db.execute("CREATE INDEX ON order_items (product_id)")
    db.execute("VACUUM ANALYZE")
    before = {name: pages(db, first) for name, (first, _) in QUESTIONS.items()}
    small = megabytes(db, "orders", "order_items", "customers", "products")
    db.execute(COPIES)
    db.execute("VACUUM ANALYZE")
    print(f"{'pages for':<26}{'every fact once':>16}{'with a copy':>14}")
    for name, (_, second) in QUESTIONS.items():
        print(f"{name:<26}{before[name]:>16,}{pages(db, second):>14,}")
    large = megabytes(db, "flat")
    title = f"SET title = title || ', 2nd edition' WHERE product_id = {BOOK}"
    once, often = (db.execute(f"UPDATE {table} {title}").rowcount for table in ("products", "flat"))
    print(f"\n{'rows for a new title':<26}{once:>16,}{often:>14,}")
    print(f"{'megabytes of the tables':<26}{small:>16,.0f}{large:>14,.0f}")


if __name__ == "__main__":
    main()
