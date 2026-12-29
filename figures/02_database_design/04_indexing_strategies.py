"""Figure for the note on indexes in the design: the work for each question as the shop grows."""

import csv
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style
from run_examples import big_shop

SIZES = [1_000, 3_000, 10_000, 30_000, 100_000, 300_000, 1_000_000]
QUESTIONS = [
    (
        "sold copies",
        C.orange,
        "SELECT sum(quantity) FROM order_items WHERE product_id = {}",
        range(20, 5_000, 500),
    ),
    (
        "orders of a customer",
        C.blue,
        "SELECT * FROM orders WHERE customer_id = {} ORDER BY order_date DESC LIMIT 20",
        range(500, 50_000, 5_000),
    ),
    (
        "oldest open orders",
        C.aqua,
        "SELECT * FROM orders WHERE status = 'open' ORDER BY order_date LIMIT 50",
        [None],
    ),
    ("one order", C.gray, "SELECT * FROM orders WHERE order_id = {}", range(50, 1_000, 100)),
]
INDEXES = """
    CREATE INDEX orders_customer_date ON orders (customer_id, order_date);
    CREATE INDEX items_product ON order_items (product_id, quantity);
    CREATE INDEX orders_open ON orders (order_date) WHERE status = 'open';"""


def steps(db, query, values):
    """Average number of virtual machine steps for the query, counted in groups for long ones."""
    total = 0
    for value in values:
        for group in (1_000, 1):
            count = 0

            def tick():
                nonlocal count
                count += 1

            db.set_progress_handler(tick, group)
            db.execute(query.format(value)).fetchall()
            db.set_progress_handler(None, 0)
            if count > 100:
                break
        total += count * group
    return total / len(values)


def grow():
    """The same shop with its first 1,000 to 1,000,000 orders, without and with the three indexes."""
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT, status TEXT);
        CREATE TABLE order_items (order_id INTEGER, line_number INTEGER, product_id INTEGER,
            quantity INTEGER, unit_price_cents INTEGER, PRIMARY KEY (order_id, line_number));""")
    curves = {(name, state): [] for name, *_ in QUESTIONS for state in (0, 1)}
    with (
        open(big_shop() / "orders.csv", newline="") as orders,
        open(big_shop() / "order_items.csv", newline="") as items,
    ):
        orders, items = csv.reader(orders), csv.reader(items)
        next(orders), next(items)
        waiting = next(items)
        done = 0
        for size in SIZES:
            db.executescript(
                "DROP INDEX IF EXISTS orders_customer_date; DROP INDEX IF EXISTS items_product; DROP INDEX IF EXISTS orders_open;"
            )
            db.executemany(
                "INSERT INTO orders VALUES (?, ?, ?, ?)", (next(orders) for _ in range(size - done))
            )
            done = size
            lines = []
            while waiting and int(waiting[0]) <= size:
                lines.append(waiting)
                waiting = next(items, None)
            db.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", lines)
            for state in (0, 1):
                if state:
                    db.executescript(INDEXES)
                for name, _, query, values in QUESTIONS:
                    curves[name, state].append(steps(db, query, values))
    return curves


def growth():
    curves = grow()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4), sharey=True)
    for state, (ax, title) in enumerate(
        zip(axes, ("with the keys alone", "with three more indexes"), strict=True)
    ):
        for name, color, *_ in QUESTIONS:
            ys = curves[name, state]
            style = "o--" if name == "oldest open orders" else "o-"  # lies on another line on the left
            ax.plot(SIZES, ys, style, color=color, ms=4, lw=2, label=name)
        ax.set(xscale="log", yscale="log", title=title, xlabel="orders in the shop", ylim=(4, 1.5e7))
        ax.set_xticks([1e3, 1e4, 1e5, 1e6], ["1,000", "10,000", "100,000", "1,000,000"])
        ax.set_yticks([10, 1e3, 1e5, 1e7], ["10", "1,000", "100,000", "10,000,000"])
        ax.minorticks_off()
    axes[0].set_ylabel("steps for one question")
    axes[1].legend(loc="upper left", frameon=False, fontsize=10)
    fig.tight_layout()
    save(fig, __file__, "growth")


if __name__ == "__main__":
    use_style()
    growth()
