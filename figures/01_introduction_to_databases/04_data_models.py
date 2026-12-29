"""Figures for the way from sentences to tables, and for the same facts as trees."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / part) for part in ("tools", "figures/03_sql", "figures/02_database_design")]
from cells import page, words
from dbviz import C, plt, save, tint, use_style
from entities import ANY, MAYBE, ONE, SOME, Entity, end, relate
from matplotlib.patches import FancyBboxPatch

NOTE = ROOT / "notes/01_introduction_to_databases/04_data_models.md"


def drawing():
    """The model of the shop as the owner would draw it, and the same with the tables that are needed."""
    fig, ax = page(118, 20)
    words(ax, 1, 0.7, "What the owner has told us", 10.5, weight="bold")
    wishes = Entity(ax, 1, 2, "settings", ["language"], C.gray, 14)
    customer = Entity(ax, 36, 2, "customer", ["name", "e-mail address"], C.orange, 18)
    order = Entity(ax, 73, 2, "order", ["date", "status"], C.blue, 14)
    book = Entity(ax, 101, 2, "book", ["title", "price", "stock"], C.aqua, 14)
    relate(ax, wishes.right(), customer.left(), MAYBE, ONE, "has")
    relate(ax, customer.right(), order.left(), ONE, ANY, "places")
    relate(ax, order.right(), book.left(), ANY, SOME, "lists")

    words(ax, 1, 8.7, "The tables that hold it", 10.5, weight="bold")
    wishes = Entity(ax, 1, 10, "settings", ["customer_id", "language"], C.gray, 15, ["customer_id"])
    customer = Entity(
        ax, 25, 10, "customers", ["customer_id", "name", "email"], C.orange, 15, ["customer_id"]
    )
    columns = ["order_id", "customer_id", "order_date", "status"]
    order = Entity(ax, 50, 10, "orders", columns, C.blue, 15, ["order_id"])
    columns = ["order_id", "line_number", "product_id", "quantity", "unit_price_cents"]
    item = Entity(ax, 75, 10, "order_items", columns, C.violet, 18, columns[:2])
    book = Entity(
        ax, 103, 10, "products", ["product_id", "title", "price_cents", "stock"], C.aqua, 14, ["product_id"]
    )
    relate(ax, wishes.right(), customer.left(), MAYBE, ONE)
    relate(ax, customer.right(), order.left(), ONE, ANY)
    relate(ax, order.right(), item.left(), ONE, ANY)
    relate(ax, item.right(), book.left(), ANY, ONE)

    x = 1
    marks = [
        (ONE, "exactly one", 17),
        (MAYBE, "none or one", 17),
        (ANY, "none or many", 17),
        (SOME, "one or many", 15),
    ]
    for mark, meaning, width in marks:
        ax.plot((x, x + 7), (18.8, 18.8), color=C.gray, lw=1.5)
        ax.plot((x + 7, x + 7), (18.2, 19.4), color=C.gray, lw=3)
        end(ax, (x + 7, 18.8), (-1, 0), mark, C.gray)
        words(ax, x + 8.5, 18.8, meaning, 9.5)
        x += width + 9
    save(fig, __file__, "drawing")


def branch(ax, x, y, text, color, parent=None):
    """A node of a tree. Returns the point from which its children hang."""
    width = len(text) + 2.6
    look = {"facecolor": tint(color, 0.18), "edgecolor": color, "lw": 1.2, "zorder": 3}
    ax.add_patch(FancyBboxPatch((x, y - 0.55), width, 1.1, boxstyle="round,pad=0,rounding_size=0.3", **look))
    words(ax, x + width / 2, y, text, 9, ha="center")
    if parent:
        ax.plot((parent[0], parent[0], x), (parent[1], y, y), color="#b5b5b5", lw=1.2, zorder=1)
    return x + 2, y + 0.55


def trees():
    """The three orders below the customers, and the same orders below the books."""
    fig, ax = page(96, 14.8)
    words(ax, 1, 0.6, "Customers on top", 10.5, weight="bold")
    words(ax, 52, 0.6, "Books on top", 10.5, weight="bold")
    customers = {
        "Alice": {
            "order 101": ["Database Basics, 2 copies", "SQL Practice, 1 copy"],
            "order 102": ["Database Basics, 1 copy"],
        },
        "Bob": {"order 103": ["SQL Practice, 2 copies"]},
        "Carol": {},
    }
    y = 2
    for name, orders in customers.items():
        top = branch(ax, 1, y, name, C.orange)
        for order, books in orders.items():
            y += 1.3
            middle = branch(ax, 6, y, order, C.blue, top)
            for book in books:
                y += 1.3
                branch(ax, 11, y, book, C.aqua if "Basics" in book else C.violet, middle)
        y += 1.3
    books = {
        "Database Basics": ["order 101, Alice, 2 copies", "order 102, Alice, 1 copy"],
        "SQL Practice": ["order 101, Alice, 1 copy", "order 103, Bob, 2 copies"],
        "History of Computing": [],
    }
    y = 2
    for title, sales in books.items():
        top = branch(ax, 52, y, title, {"D": C.aqua, "S": C.violet, "H": C.yellow}[title[0]])
        for sale in sales:
            y += 1.3
            branch(ax, 57, y, sale, C.orange if "Alice" in sale else C.blue, top)
        y += 1.3
    save(fig, __file__, "trees")


def paths():
    """How many records are met, read from the output in the note."""
    rows = re.findall(
        r"^(tree, \S+ on top|every record once) +([\d,]+) +([\d,]+)$", NOTE.read_text(), re.MULTILINE
    )
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.5), sharey=True)
    for column, (ax, title) in enumerate(zip(axes, ("What is in this order?", "Who has bought this book?"))):
        for y, (name, *numbers) in enumerate(reversed(rows)):
            value = int(numbers[column].replace(",", ""))
            ax.plot((1, value), (y, y), color=C.light, lw=2)
            ax.plot(value, y, "o", color=C.green if name.startswith("every") else C.blue, ms=10)
            ax.text(value * 1.8, y, f"{value:,}", va="center", fontsize=10)
        ax.set(xscale="log", xlim=(1, 2e8), ylim=(-0.5, 2.5), xlabel="records on the way")
        ax.set_xticks([1, 100, 10_000, 1_000_000], ["1", "100", "10,000", "1,000,000"])
        ax.set_title(title)
    axes[0].set_yticks(range(3), [row[0] for row in reversed(rows)])
    axes[0].tick_params(axis="y", length=0, labelsize=10.5, labelcolor=C.ink)
    fig.tight_layout()
    save(fig, __file__, "paths")


if __name__ == "__main__":
    use_style()
    drawing()
    trees()
    paths()
