"""Figures for the introduction to databases."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, words
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/01_introduction_to_databases/01_databases_intro.md"
FILE = ("order_id", "order_date", "customer", "email", "title", "price", "copies")
LINES = [
    (101, "2025-01-10", "Alice", "alice@example.com", "Database Basics", "15.00", 2),
    (101, "2025-01-10", "Alice", "alice@example.com", "SQL Practice", "25.00", 1),
    (102, "2025-01-12", "Alice", "alice@new.example", "Database Basics", "15.00", 1),
    (103, "2025-01-12", "Bob", "bob@example.com", "SQL Practice", "25.00", 1),
    (104, "2025-01-13", "Carol", "carol@example.com", "History of Computing", "18.00", 1),
]


def clerks():
    """How many of the orders are found afterwards, read from the output in the note."""
    rows = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE.read_text(), re.MULTILINE)
    people, taken, in_file, in_sqlite = zip(*(map(int, row) for row in rows))
    fig, ax = plt.subplots(figsize=(6.8, 3.6))
    ax.plot(people, taken, color=C.light, lw=7, solid_capstyle="round")
    ax.plot(people, in_sqlite, "o-", color=C.blue)
    ax.plot(people, in_file, "o-", color=C.red)
    ax.text(6.9, 158, "taken, and found in SQLite", ha="right", color=C.ink)
    ax.text(10, in_file[-1] + 9, "found in the file", ha="right", color=C.ink)
    ax.set(xlabel="clerks at work, 20 orders each", ylim=(0, 215), xlim=(0.6, 10.4))
    ax.set_xticks(people)
    ax.set_title("Orders taken, and orders that are left")
    save(fig, __file__, "clerks")


def file():
    """The file on Monday afternoon: what is repeated, what contradicts itself, what is gone."""
    fig, ax = page(118, 8.6)
    fill = {(0, 3): C.orange, (1, 3): C.orange, (2, 3): C.red}
    fill |= {(row, column): C.aqua for row in (0, 2) for column in (4, 5)}
    fill |= {(row, column): C.violet for row in (1, 3) for column in (4, 5)}
    table = Table(ax, 1, 1.2, FILE, LINES, "orders.csv on Monday afternoon", fill, gone=[4])
    x = table.x + table.width + 1.5
    words(ax, x, 3.2, "one customer,", 9.5)
    words(ax, x, 4.2, "two addresses", 9.5)
    words(ax, x, 6.7, "the only line with this", 9.5, C.red)
    words(ax, x, 7.7, "book and with Carol", 9.5, C.red)
    save(fig, __file__, "file")


def tables():
    """The columns of the file, sorted by the thing that they describe, and the tables made of them."""
    fig, ax = page(116, 20.2)
    kind = [C.blue, C.blue, C.orange, C.orange, C.aqua, C.aqua, C.blue]
    fill = {(row, column): color for row in range(4) for column, color in enumerate(kind)}
    lines = [
        (*line[:3], f"{line[2].lower()}@example.com", *line[4:6], copies)
        for line, copies in zip(LINES, (2, 1, 1, 2))
    ]
    Table(ax, 1, 1.2, FILE, lines, "one line of the file speaks of an order, a customer and a book", fill)
    people = [(i, name, f"{name.lower()}@example.com") for i, name in enumerate(("Alice", "Bob", "Carol"), 1)]
    books = [(10, "Database Basics", 1500), (20, "SQL Practice", 2500), (30, "History of Computing", 1800)]
    orders = [(101, 1, "2025-01-10"), (102, 1, "2025-01-12"), (103, 2, "2025-01-12")]
    items = [(101, 10, 2), (101, 20, 1), (102, 10, 1), (103, 20, 2)]
    y = 9
    orange, aqua = dict.fromkeys(range(3), C.orange), dict.fromkeys(range(3), C.aqua)
    a = Table(ax, 1, y, ("customer_id", "name", "email"), people, "customers", orange)
    fill = {(row, column): C.orange if column == 1 else C.blue for row in range(3) for column in range(3)}
    b = Table(ax, a.x + a.width + 6, y, ("order_id", "customer_id", "order_date"), orders, "orders", fill)
    fill = {(row, column): C.aqua if column == 1 else C.blue for row in range(4) for column in range(3)}
    Table(ax, b.x + b.width + 6, y, ("order_id", "product_id", "copies"), items, "order_items", fill)
    Table(ax, 1, y + 6.4, ("product_id", "title", "price_cents"), books, "products", aqua)
    save(fig, __file__, "tables")


if __name__ == "__main__":
    use_style()
    clerks()
    file()
    tables()
