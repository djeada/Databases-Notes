"""Figure for the note on ORM tools: which columns does a save write?"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/14_orm/02_popular_orm_tools.md").read_text()
OLD, NEW = "SQL Practice", "SQL Practice, Second Edition"
WIDTHS = (35, 8, 9)


def row(ax, x, y, values, written=None, wrong=(), color=C.blue):
    """One state of the book. The written columns are tinted, a wrong value is red."""
    left = x
    for column, (value, width) in enumerate(zip(values, WIDTHS)):
        fill = "white"
        if written and column in written:
            fill = tint(C.red, 0.3) if column in wrong else tint(color, 0.25)
        ax.add_patch(plt.Rectangle((left, y), width, 6, facecolor=fill, edgecolor=C.gray, lw=1))
        ink = C.red if column in wrong else C.ink
        bold = "bold" if column in wrong else "normal"
        ax.text(left + width / 2, y + 3, value, ha="center", va="center", fontsize=9, color=ink, weight=bold)
        left += width


def columns():
    after = re.findall(r"^\('SQL Practice, Second Edition', (\d+)\)$", NOTE, re.MULTILINE)
    django, sqlalchemy = after[0], after[2]
    fig, ax = canvas(9.4, 4.1, x=(0, 128), y=(0, 52))
    middle = 37.5
    row(ax, middle, 42, (OLD, "2500", "359"))
    for x, name in zip((17.5, 39, 47.5), ("title", "price", "stock")):
        ax.text(middle + x, 49.3, name, ha="center", fontsize=9, color=C.gray)
    ax.text(middle - 2, 45, "the office reads the book", ha="right", va="center", fontsize=10)
    row(ax, middle, 27, (OLD, "2500", "358"), written=(2,), color=C.orange)
    ax.text(middle - 2, 30, "Bob buys a copy", ha="right", va="center", fontsize=10)
    arrow(ax, (64, 42), (64, 33.4))
    row(ax, 4, 8, (NEW, "2500", django), written=(0, 1, 2), wrong=(2,))
    row(ax, 72, 8, (NEW, "2500", sqlalchemy), written=(0,))
    arrow(ax, (53, 27), (33, 14.4))
    arrow(ax, (75, 27), (95, 14.4))
    ax.text(30, 5, "all columns are written:\nBob's purchase is gone", ha="center", va="top", fontsize=10)
    ax.text(
        88.5,
        5,
        "only the changed column is written:\nboth changes are there",
        ha="center",
        va="top",
        fontsize=10,
    )
    ax.text(39, 21, "the office saves", ha="right", va="center", fontsize=10)
    ax.text(89, 21, "the office saves", ha="left", va="center", fontsize=10)
    save(fig, __file__, "columns")


if __name__ == "__main__":
    use_style()
    columns()
