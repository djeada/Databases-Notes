"""Try the same actions with every login of the shop and show which of them are allowed.

python -m who_may

Every attempt is rolled back.
"""

import os

import psycopg

LOGINS = ["web", "reports", "backup", "migrate", "shop"]
SALE = """INSERT INTO orders VALUES (999, 1, '2026-01-06', 'open');
    INSERT INTO order_items VALUES (999, 1, 10, 1, 1500);
    UPDATE products SET stock = stock - 1 WHERE product_id = 10"""
ACTIONS = {
    "sell a book": SALE,
    "read the email addresses": "SELECT email FROM customers",
    "read the daily sales": "SELECT * FROM reporting.daily_sales",
    "read the stock and the prices": "SELECT * FROM products",
    "change a price": "UPDATE products SET price_cents = 1 WHERE product_id = 10",
    "delete an order line": "DELETE FROM order_items WHERE order_id = 101",
    "add a column": "ALTER TABLE orders ADD COLUMN remark TEXT",
    "drop a table": "DROP TABLE order_items CASCADE",
    "read a file of the server": "SELECT pg_read_file('postmaster.pid')",
}


def allowed(login, action):
    with psycopg.connect(os.environ["DATABASE_URL"], user=login) as db:
        try:
            db.execute(action)
            return True
        except psycopg.errors.InsufficientPrivilege:
            return False
        finally:
            db.rollback()


def main():
    print(f"{'':<31}" + "".join(f"{login:<9}" for login in LOGINS))
    for name, action in ACTIONS.items():
        print(f"{name:<31}" + "".join(f"{'yes' if allowed(login, action) else '-':<9}" for login in LOGINS))


if __name__ == "__main__":
    main()
