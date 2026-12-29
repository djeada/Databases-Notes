"""Figure for the introduction: the order page made from four tables or from one document."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, tint, use_style


def strip(ax, x, y, width, text, color, size=9):
    ax.add_patch(plt.Rectangle((x, y), width, 3.6, fc=tint(color, 0.22), ec=color, lw=1.1, zorder=3))
    ax.text(x + width / 2, y + 1.8, text, ha="center", va="center", fontsize=size, color=C.ink, zorder=4)


def page():
    fig, ax = canvas(10, 4, (0, 100), (0, 40))
    tables = (
        ("orders", 31.5, C.blue, ("101, 2025-01-10",)),
        ("customers", 23.5, C.green, ("1, Alice",)),
        ("order_items", 12, C.orange, ("101, 10, 2", "101, 20, 1")),
        ("products", 0.5, C.violet, ("10, Database Basics", "20, SQL Practice")),
    )
    for name, y, color, rows in tables:
        ax.text(
            13, y + 1.8 * len(rows), name, ha="right", va="center", fontsize=10.5, weight="bold", color=C.ink
        )
        for number, row in enumerate(rows):
            height = y + 3.6 * (len(rows) - 1 - number)
            strip(ax, 14.5, height, 19, row, color)
            arrow(ax, (34, height + 1.8), (40.5, 18 + 0.25 * (height - 16)))
    ax.add_patch(plt.Rectangle((41, 10), 11, 16, fc="white", ec=C.ink, lw=1.4))
    ax.text(46.5, 18, "order\npage", ha="center", va="center", fontsize=11, weight="bold", color=C.ink)
    arrow(ax, (62.4, 18), (52.6, 18))
    ax.add_patch(plt.Rectangle((63, 4), 35, 29, fc="white", ec=C.ink, lw=1.4))
    ax.text(80.5, 35.2, "one document", ha="center", fontsize=10.5, weight="bold", color=C.ink)
    strip(ax, 65, 27.6, 31, "order 101, 2025-01-10", C.blue)
    strip(ax, 65, 22.6, 31, "Alice", C.green)
    for y, title, quantity in ((14, "Database Basics", "2"), (6.6, "SQL Practice", "1")):
        ax.add_patch(plt.Rectangle((65, y), 31, 6, fc="none", ec=C.gray, lw=1))
        strip(ax, 66.2, y + 1.2, 21, title, C.violet)
        strip(ax, 88.2, y + 1.2, 6.6, quantity, C.orange)
    save(fig, __file__, "page")


if __name__ == "__main__":
    use_style()
    page()
