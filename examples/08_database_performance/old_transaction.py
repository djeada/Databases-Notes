"""Sell the bestseller 10,000 times, with and without an old open transaction beside it.

python -m old_transaction          # needs PostgreSQL with the big shop of examples/big_shop.py
"""

import os

import psycopg

URL = os.environ.get("DATABASE_URL", "dbname=shop")
READ = "EXPLAIN (ANALYZE, FORMAT JSON) SELECT stock FROM products WHERE product_id = 1090"


def sell(db):
    """Pages that a customer's look at the stock needs, after 0, 2,000, ... 10,000 sales."""
    db.execute("VACUUM FULL products")
    db.execute("VACUUM ANALYZE products")
    db.execute("UPDATE products SET stock = 100000 WHERE product_id = 1090")
    counts = []
    for sales in range(10_001):
        if sales % 2000 == 0:
            plan = db.execute(READ).fetchone()[0][0]["Plan"]
            counts.append(plan["Shared Hit Blocks"] + plan["Shared Read Blocks"])
        db.execute("UPDATE products SET stock = stock - 1 WHERE product_id = 1090")
    (size,) = db.execute("SELECT pg_relation_size('products') / 8192").fetchone()
    return counts, size


def main():
    db = psycopg.connect(URL, autocommit=True)
    db.execute("ALTER TABLE products SET (autovacuum_enabled = off)")
    print("sales            0   2000   4000   6000   8000  10000   table")
    counts, size = sell(db)
    print("alone      " + "".join(f"{n:>7}" for n in counts) + f"{size:>6} pages")
    with psycopg.connect(URL) as other:
        other.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        other.execute("SELECT 1 FROM customers LIMIT 1")  # it does not even look at the products
        counts, size = sell(db)
        print("with an old" + "".join(f"{n:>7}" for n in counts) + f"{size:>6} pages")
    db.execute("ALTER TABLE products RESET (autovacuum_enabled)")
    db.execute("VACUUM FULL products")


if __name__ == "__main__":
    main()
