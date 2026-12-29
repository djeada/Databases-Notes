"""Figure for the glossary: the words that belong to a table, at the places that they mean."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, step, words
from dbviz import C, save, use_style

ORDERS = [
    (101, 1, "2025-01-10", "completed"),
    (102, 1, "2025-01-12", "open"),
    (103, 2, "2025-01-12", "completed"),
]


def anatomy():
    fig, ax = page(112, 13.5)
    fill = {1: C.blue, (2, 3): C.violet}
    fill |= {(row, 0): C.orange for row in range(3)} | {(row, 1): C.aqua for row in range(3)}
    columns = ("order_id", "customer_id", "order_date", "status")
    Table(ax, 22, 4, columns, ORDERS, "orders", fill)
    people = [(1, "Alice", None), (2, "Bob", "555 0100"), (3, "Carol", "")]
    fill = {(row, 0): C.orange for row in range(3)} | {(0, 2): C.yellow}
    Table(ax, 76, 4, ("customer_id", "name", "phone"), people, "customers", fill)

    def label(text, x, y, target, ha="center"):
        words(ax, x, y, text, 10.5, weight="bold", ha=ha)
        shift = {"center": 0, "right": 0.8, "left": -0.8}[ha]
        start = (x + shift, y + (0.55 if y < target[1] else -0.55) * (ha == "center"))
        step(ax, start, target)

    label("table", 16, 3.45, (21.2, 3.45), "right")
    label("row, or record", 16, 6.5, (21.2, 6.5), "right")
    label("primary key", 26, 10.6, (26.5, 8.2))
    label("foreign key", 41, 10.6, (39, 8.2))
    label("value", 62, 10.6, (58.5, 8.2))
    label("column, or field", 50, 1.2, (49, 3.8))
    label("NULL", 104.5, 1.2, (104.5, 5.05))
    label("empty text, not NULL", 101, 10.6, (102, 8.2))
    words(
        ax, 1, 12.6, "The definitions of all tables together, with their rules, are the schema.", 9.5, C.gray
    )
    save(fig, __file__, "anatomy")


if __name__ == "__main__":
    use_style()
    anatomy()
