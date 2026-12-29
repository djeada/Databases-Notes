"""Figures for the note on the unit of work."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, sessions, use_style


def order():
    did = (
        ("take 1 copy of book 20", C.blue),
        ("take 2 copies of book 10", C.blue),
        ("line 1: book 20", C.orange),
        ("line 2: book 10", C.orange),
        ("the order 104 itself", C.aqua),
    )
    sent = (
        ("UPDATE products, book 10", C.blue, 1),
        ("UPDATE products, book 20", C.blue, 0),
        ("INSERT INTO orders, 104", C.aqua, 4),
        ("INSERT INTO order_items, line 1", C.orange, 2),
        ("INSERT INTO order_items, line 2", C.orange, 3),
    )
    fig, ax = canvas(8.8, 3.6, x=(0, 114), y=(0, 46))
    ax.text(20, 43.5, "What the program does", ha="center", fontsize=11, weight="bold", color=C.ink)
    ax.text(90, 43.5, "What the session sends", ha="center", fontsize=11, weight="bold", color=C.ink)
    level = [33 - 8 * i for i in range(5)]
    for y, (text, color) in zip(level, did):
        box(ax, 2, y, 36, 6, text, color, 9.5)
    for y, (text, color, source) in zip(level, sent):
        box(ax, 68, y, 44, 6, text, color, 9.5)
        arrow(ax, (38.4, level[source] + 3), (67.6, y + 3), color=color)
    save(fig, __file__, "order")


def version():
    fig, ax = plt.subplots(figsize=(9.6, 2.7))
    alice = [
        (2, 16, "read\nversion 1", "work"),
        (24, 45, "UPDATE to version 2\nwhere version = 1", "work"),
        (45, 53, "COMMIT", "commit"),
    ]
    bob = [
        (8, 22, "read\nversion 1", "work"),
        (22, 54, "his program calculates", "idle"),
        (54, 73, "where version = 1:\nno row", "error"),
        (74, 84, "read\nversion 2", "work"),
        (84, 100, "UPDATE to 3\nand COMMIT", "commit"),
    ]
    sessions(ax, {"Alice": alice, "Bob": bob}, 102, [(73.5, "Bob starts again")])
    save(fig, __file__, "version")


if __name__ == "__main__":
    use_style()
    order()
    version()
