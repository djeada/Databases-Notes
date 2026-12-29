"""Which indexes does a day in the bookshop need?

    python -m choose_indexes reads                    # adds the best index, the next best, ...
    python -m choose_indexes reads customer day       # adds these indexes in this order
    python -m choose_indexes writes customer day      # what each of them costs per order

Creates all candidates and tries out each combination by dropping the others in a transaction
that is rolled back. Needs PostgreSQL with the big shop of examples/big_shop.py.
"""

import os
import sys

import psycopg

# name: (times a day, query, example values)
CUSTOMERS = [1, 2, 3, 2158, 47461, 11, 222, 3333, 44444, 30000]
QUESTIONS = {
    "account page": (
        20_000,
        "SELECT * FROM orders WHERE customer_id = {} ORDER BY order_date DESC LIMIT 20",
        CUSTOMERS,
    ),
    "one order": (
        30_000,
        "SELECT * FROM orders JOIN order_items USING (order_id) WHERE order_id = {}",
        range(90_000, 1_000_000, 90_000),
    ),
    "sold copies": (
        3_000,
        "SELECT sum(quantity) FROM order_items WHERE product_id = {}",
        range(20, 5_000, 500),
    ),
    "packing list": (
        2_000,
        "SELECT order_id, customer_id FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 50",
        [None],
    ),
    "one day": (
        200,
        "SELECT status, count(*) FROM orders WHERE order_date = DATE '2025-12-01' + {} GROUP BY status",
        range(0, 30, 3),
    ),
    "cancellations": (
        10,
        "SELECT count(*) FROM orders WHERE status = 'cancelled' AND order_date >= DATE '2025-12-01'",
        [None],
    ),
    "year report": (
        1,
        """SELECT date_trunc('month', order_date), sum(quantity * unit_price_cents)
           FROM orders JOIN order_items USING (order_id) WHERE order_date >= '2025-01-01' GROUP BY 1""",
        [None],
    ),
}
CANDIDATES = {
    "customer": "orders (customer_id)",
    "customer_date": "orders (customer_id, order_date)",
    "day": "orders (order_date)",
    "status": "orders (status)",
    "status_date": "orders (status, order_date)",
    "open_date": "orders (order_date) WHERE status = 'open'",
    "product": "order_items (product_id)",
    "product_quantity": "order_items (product_id, quantity)",
}
ORDERS = 50  # written by "writes"


def pages(db, query):
    plan = db.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]["Plan"]
    return plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]


def measure(db, chosen):
    """Average pages for each question, if only the chosen indexes existed."""
    others = [name for name in CANDIDATES if name not in chosen]
    with db.transaction(force_rollback=True):
        if others:
            db.execute("DROP INDEX " + ", ".join(others))
        return {
            name: sum(pages(db, query.format(value)) for value in values) / len(values)
            for name, (_, query, values) in QUESTIONS.items()
        }


def per_day(result):
    return sum(QUESTIONS[name][0] * number for name, number in result.items())


def best_first(db):
    """Add the index that saves the most pages, then the best one beside it, until little is saved."""
    chosen, result = [], measure(db, [])
    yield "no index", result
    while len(chosen) < len(CANDIDATES):
        trials = {name: measure(db, [*chosen, name]) for name in CANDIDATES if name not in chosen}
        best = min(trials, key=lambda name: per_day(trials[name]))
        if per_day(trials[best]) > per_day(result) - 1_000:
            return
        chosen.append(best)
        result = trials[best]
        yield "+ " + best, result


def reads(db, names):
    if names:
        steps = [("no index", measure(db, []))]
        steps += [("+ " + name, measure(db, names[: i + 1])) for i, name in enumerate(names)]
    else:
        steps = list(best_first(db))
    print(f"{'pages for one':18}{'a day':>7}", *(f"{label:>19}" for label, _ in steps), sep="")
    for name, (times, *_) in QUESTIONS.items():
        print(f"{name:18}{times:>7,}", *(f"{result[name]:>19,.0f}" for _, result in steps), sep="")
    print(f"{'pages in a day':25}", *(f"{per_day(result):>19,.0f}" for _, result in steps), sep="")


def order(number):
    """The statements that write one order: the order, two lines, and later the word "completed"."""
    customer, product = 1 + number * 7919 % 50_000, 10 * (1 + number * 37 % 499)
    order_id = 1_000_000 + number
    yield f"INSERT INTO orders VALUES ({order_id}, {customer}, '2026-01-01', 'open')"
    yield f"INSERT INTO order_items VALUES ({order_id}, 1, {product}, 1, 1000), ({order_id}, 2, {product + 10}, 1, 1000)"
    yield f"UPDATE orders SET status = 'completed' WHERE order_id = {order_id}"


def pages_for_orders(db, chosen):
    """Pages visited and pages changed for each order, if only the chosen indexes existed."""
    visited = changed = 0
    db.execute("VACUUM orders, order_items")  # removes what the last round has left behind
    with db.transaction(force_rollback=True):
        others = [name for name in CANDIDATES if name not in chosen]
        db.execute("DROP INDEX " + ", ".join(others))
        for n in range(ORDERS):
            for statement in order(n + 1):
                db.execute("CHECKPOINT")  # so that every page that is changed goes into the log
                query = "EXPLAIN (ANALYZE, BUFFERS, WAL, FORMAT JSON) " + statement
                plan = db.execute(query).fetchone()[0][0]["Plan"]
                visited += plan["Shared Hit Blocks"] + plan["Shared Read Blocks"]
                changed += plan["WAL FPI"]  # full page images in the log
    return visited / ORDERS, changed / ORDERS


def writes(db, names):
    pages_for_orders(db, [])  # a round that does not count, to find the end of the tables
    print("indexes besides the primary keys   pages visited   pages changed")
    for number in range(len(names) + 1):
        visited, changed = pages_for_orders(db, names[:number])
        label = "+ " + names[number - 1] if number else "none"
        print(f"{label:35}{visited:>13.1f}{changed:>16.1f}")


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        for name, definition in CANDIDATES.items():
            connection.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {definition}")
        connection.execute("VACUUM orders, order_items")
        connection.execute("SET max_parallel_workers_per_gather = 0")  # the same count in every run
        {"reads": reads, "writes": writes}[sys.argv[1]](connection, sys.argv[2:])
        connection.execute("DROP INDEX " + ", ".join(CANDIDATES))
