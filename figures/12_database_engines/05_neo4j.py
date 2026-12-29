"""Figures for the note on Neo4j."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/12_database_engines/05_neo4j.md").read_text()


def hits():
    _, scan, seek, no_label, bestseller, order = map(int, re.findall(r"Total database accesses: (\d+)", NOTE))
    bars = [
        ("name, with an index", seek, C.green),
        ("from an order to the bestseller", order, C.green),
        ("name, without an index", scan, C.orange),
        ("from the bestseller to its orders", bestseller, C.orange),
        ("number, but no label", no_label, C.red),
    ]
    fig, ax = plt.subplots(figsize=(7.8, 3.1))
    for row, (text, number, color) in enumerate(bars):
        ax.barh(-row, number, 0.62, color=color)
        ax.text(number * 1.25, -row, f"{number:,}", va="center", fontsize=10, color=C.ink)
    ax.set_yticks([-row for row in range(len(bars))], [text for text, _, _ in bars])
    ax.set(xscale="log", xlim=(1, 3e7), xlabel="db hits (each line is ten times the one before)")
    ax.grid(axis="y", visible=False)
    ax.set_title("What a query touches", loc="left")
    save(fig, __file__, "hits")


def walk():
    fig, ax = canvas(9, 3.7, (0, 100), (0, 41))
    ax.text(
        23,
        39,
        "PostgreSQL: one search for each order",
        ha="center",
        fontsize=11,
        weight="bold",
        color=C.ink,
    )
    box(ax, 1, 14.5, 11, 6, "order\n769903", C.blue, 10)
    levels = [(20, 1, "root"), (27.5, 3, "inner"), (35, 5, "leaves")]
    for x, count, name in levels:
        for number in range(count):
            y = 17.5 + (number - (count - 1) / 2) * 5.6
            used = number == {1: 0, 3: 1, 5: 2}[count]
            box(
                ax,
                x,
                y - 1.9,
                4.4,
                3.8,
                "",
                C.orange if used else C.gray,
                fill=tint(C.orange, 0.35) if used else "white",
            )
        ax.text(x + 2.2, 1.2, name, ha="center", fontsize=9, color=C.gray)
    box(ax, 43, 14.5, 9, 6, "4 lines", C.orange, 10, fill=tint(C.orange, 0.35))
    ax.text(47.5, 11.2, "table", ha="center", fontsize=9, color=C.gray)
    for start, end in ((12, 20), (24.4, 27.5), (31.9, 35), (39.4, 43)):
        arrow(ax, (start, 17.5), (end, 17.5), color=C.orange)
    ax.plot([58, 58], [1, 40], color=C.light, lw=1.2)
    ax.text(80, 39, "Neo4j: the order knows its books", ha="center", fontsize=11, weight="bold", color=C.ink)
    ax.add_patch(plt.Circle((66, 17.5), 4.6, facecolor=tint(C.blue, 0.16), edgecolor=C.blue, lw=1.6))
    ax.text(66, 17.5, "order\n769903", ha="center", va="center", fontsize=9.5, color=C.ink)
    for number in range(4):
        y = 31 - 9 * number
        box(ax, 85, y - 2.6, 12, 5.2, "book", C.orange, 10)
        dx, dy = 85 - 66, y - 17.5
        length = (dx**2 + dy**2) ** 0.5
        arrow(ax, (66 + 4.6 * dx / length, 17.5 + 4.6 * dy / length), (85, y), color=C.orange)
    save(fig, __file__, "walk")


if __name__ == "__main__":
    use_style()
    hits()
    walk()
