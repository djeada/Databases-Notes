"""Figures for the overview of the kinds of databases."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, step, words
from dbviz import C, plt, save, tint, use_style
from matplotlib.patches import Ellipse, FancyBboxPatch, Rectangle

NOTE = ROOT / "notes/01_introduction_to_databases/02_types_of_databases.md"
DOCUMENT = """{ _id: 101, date: "2025-01-10",
  customer: { id: 1, name: "Alice" },
  items: [
    { product_id: 10, quantity: 2,
      title: "Database Basics" },
    { product_id: 20, quantity: 1,
      title: "SQL Practice" } ] }"""


def frame(ax, x, y, width, height, color):
    style = {"facecolor": tint(color, 0.12), "edgecolor": color, "linewidth": 1.3, "zorder": 2}
    ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle="round,pad=0,rounding_size=0.6", **style))


def shapes():
    """Order 101 in five arrangements."""
    fig, ax = page(120, 24)

    words(ax, 1, 0.8, "Tables: every fact once, tied together by numbers", 10, weight="bold")
    customers = [(1, "Alice")]
    blue = {(0, 1): C.orange}
    Table(ax, 1, 2.8, ("order_id", "customer_id", "order_date"), [(101, 1, "2025-01-10")], "orders", blue)
    Table(ax, 38, 2.8, ("customer_id", "name"), customers, "customers", {(0, 0): C.orange})
    fill = {(0, 1): C.aqua, (1, 1): C.violet}
    Table(ax, 1, 7, ("order_id", "product_id", "quantity"), [(101, 10, 2), (101, 20, 1)], "order_items", fill)
    books = [(10, "Database Basics"), (20, "SQL Practice")]
    Table(ax, 36, 7, ("product_id", "title"), books, "products", {(0, 0): C.aqua, (1, 0): C.violet})

    words(ax, 68, 0.8, "A document: the whole order in one piece", 10, weight="bold")
    frame(ax, 68, 2, 44, 8.6, C.orange)
    ax.text(70, 6.3, DOCUMENT, fontsize=8.5, family="monospace", va="center", linespacing=1.55, color=C.ink)

    words(ax, 1, 13.6, "Key and value: a name and what belongs to it", 10, weight="bold")
    frame(ax, 1, 15, 13, 1.8, C.violet)
    words(ax, 7.5, 15.9, "order:101", ha="center")
    step(ax, (14.4, 15.9), (18.6, 15.9))
    frame(ax, 19, 15, 16, 1.8, C.violet)
    words(ax, 27, 15.9, "10x2 20x1", ha="center")

    words(ax, 1, 18.6, "Columns: the same tables, turned by 90 degrees", 10, weight="bold")
    columns = {"order_id": (101, 101, 102, 103), "product_id": (10, 20, 10, 20), "quantity": (2, 1, 1, 2)}
    for row, (name, values) in enumerate(columns.items()):
        words(ax, 12, 20.4 + 1.25 * row, name, 9, C.gray, ha="right")
        for place, value in enumerate(values):
            look = {"facecolor": tint(C.blue, 0.3 if place < 2 else 0.06), "edgecolor": "#c4c4c4"}
            ax.add_patch(
                Rectangle((13 + 6 * place, 19.9 + 1.25 * row), 6, 1, linewidth=0.8, zorder=3, **look)
            )
            words(ax, 16 + 6 * place, 20.4 + 1.25 * row, str(value), 9, ha="center")

    words(ax, 68, 13.6, "A graph: things and the arrows between them", 10, weight="bold")
    places = {
        "Alice": (73.5, 18.4),
        "order 101": (89.5, 18.4),
        "Database Basics": (110, 16),
        "SQL Practice": (110, 20.8),
    }
    colors = [C.orange, C.blue, C.aqua, C.violet]
    for (name, (x, y)), color in zip(places.items(), colors):
        width = 10 if color in colors[:2] else 17
        ax.add_patch(
            Ellipse((x, y), width, 2.6, facecolor=tint(color, 0.16), edgecolor=color, lw=1.3, zorder=3)
        )
        words(ax, x, y, name, 9, ha="center")
    step(ax, (78.7, 18.4), (84.3, 18.4), "placed")
    step(ax, (94, 17.7), (101.4, 16.4), "2 copies", dy=-1.1)
    step(ax, (94, 19.1), (101.4, 20.4), "1 copy", dy=1.3)
    save(fig, __file__, "shapes")


def times():
    """The three questions in the three databases, read from the output in the note."""
    rows = re.findall(r"^(PostgreSQL|DuckDB|Redis) +(\w+ \w+) +([\d,.]+) ms$", NOTE.read_text(), re.MULTILINE)
    colors = {"PostgreSQL": C.blue, "DuckDB": C.orange, "Redis": C.violet}
    questions = {"one order": 2, "one change": 1, "all orders": 0}
    fig, ax = plt.subplots(figsize=(8, 2.9))
    for name, question, value in rows:
        x, y = float(value.replace(",", "")), questions[question]
        ax.plot(x, y, "o", color=colors[name], ms=10)
        above = name != "Redis"
        ax.text(
            x, y + (0.2 if above else -0.2), name, ha="center", va="bottom" if above else "top", fontsize=9.5
        )
    ax.set(
        xscale="log", xlim=(0.03, 30_000), ylim=(-0.45, 2.65), xlabel="time for one question (milliseconds)"
    )
    ax.set_xticks([0.1, 1, 10, 100, 1000, 10_000], ["0.1", "1", "10", "100", "1,000", "10,000"])
    ax.set_yticks(list(questions.values()), list(questions))
    ax.tick_params(axis="y", length=0, labelsize=11, labelcolor=C.ink)
    ax.set_title("No database is the first in every line")
    save(fig, __file__, "times")


if __name__ == "__main__":
    use_style()
    shapes()
    times()
