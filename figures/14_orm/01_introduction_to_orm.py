"""Figures for the introduction to object-relational mapping."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, tint, use_style

ROW, PAD = 4.6, 1.0


def table(ax, x, y, name, widths, header, rows, colors):
    """A small table with its upper left corner at x, y. colors: {(row, column): color}"""
    ax.text(x, y + 1.0, name, fontsize=9.5, weight="bold", color=C.ink, va="bottom")
    for level, cells in enumerate([header, *rows]):
        left = x
        for column, (cell, width) in enumerate(zip(cells, widths)):
            color = colors.get((level - 1, column)) if level else None
            ax.add_patch(
                plt.Rectangle(
                    (left, y - (level + 1) * ROW),
                    width,
                    ROW,
                    facecolor=tint(color, 0.25) if color else ("#f2f2f2" if not level else "white"),
                    edgecolor=C.light,
                    lw=0.9,
                )
            )
            ax.text(
                left + PAD,
                y - (level + 0.52) * ROW,
                cell,
                fontsize=7.6 if not level else 8.6,
                va="center",
                color=C.gray if not level else C.ink,
            )
            left += width


def worlds():
    fig, ax = canvas(9.6, 4.7, x=(0, 128), y=(-3, 60))
    ax.text(0, 58.5, "Rows, tied together by equal numbers", fontsize=11.5, weight="bold", color=C.ink)
    ax.text(74, 58.5, "Objects that point to each other", fontsize=11.5, weight="bold", color=C.ink)
    table(
        ax, 0, 49, "orders", (12, 15, 17), ("order_id", "customer_id", "order_date"),
        [("101", "1", "2025-01-10")], {(0, 0): C.blue, (0, 1): C.orange},
    )  # fmt: skip
    table(ax, 48, 49, "customers", (7, 9), ("id", "name"), [("1", "Alice")], {(0, 0): C.orange})
    table(
        ax, 0, 32, "order_items", (12, 9, 14, 12), ("order_id", "line", "product_id", "quantity"),
        [("101", "1", "10", "2"), ("101", "2", "20", "1")],
        {(0, 0): C.blue, (1, 0): C.blue, (0, 2): C.aqua, (1, 2): C.violet},
    )  # fmt: skip
    table(
        ax, 0, 11.5, "products", (14, 24), ("product_id", "title"),
        [("10", "Database Basics"), ("20", "SQL Practice")], {(0, 0): C.aqua, (1, 0): C.violet},
    )  # fmt: skip
    ax.plot([69.5, 69.5], [1, 60], color=C.light, lw=1)

    box(ax, 74, 38, 19, 11, "Order\n2025-01-10", C.blue, 9)
    box(ax, 108, 38, 19, 11, "Customer\nAlice", C.orange, 9)
    box(ax, 74, 20, 19, 9, "OrderItem\n2 copies", C.blue, 9)
    box(ax, 74, 5, 19, 9, "OrderItem\n1 copy", C.blue, 9)
    box(ax, 106, 20, 21, 9, "Product\nDatabase Basics", C.aqua, 9)
    box(ax, 106, 5, 21, 9, "Product\nSQL Practice", C.violet, 9)
    arrow(ax, (93, 43.5), (108, 43.5), ".customer", offset=(0, 1.8))
    arrow(ax, (83.5, 38), (83.5, 29), ".items[0]", offset=(6.2, 0.4))
    ax.plot([74, 71.6, 71.6], [41, 41, 9.5], color=C.gray, lw=1.4, zorder=1)
    arrow(ax, (71.6, 9.5), (74, 9.5))
    ax.text(72.6, 17, ".items[1]", fontsize=9, va="center", color=C.ink)
    arrow(ax, (93, 24.5), (106, 24.5), ".product", offset=(0, 1.8))
    arrow(ax, (93, 9.5), (106, 9.5), ".product", offset=(0, 1.8))
    save(fig, __file__, "worlds")


def stale():
    fig, ax = plt.subplots(figsize=(8, 3.3))
    ax.plot([0, 3, 3, 10], [8, 8, 1, 1], color=C.blue, lw=2.4)
    ax.plot([0.9, 7.5, 7.5, 10], [7.85, 7.85, 1.15, 1.15], color=C.orange, lw=2.4)
    ax.fill_between([3, 7.5], 1.15, 7.85, color=tint(C.red, 0.08), lw=0)
    ax.text(5.25, 4.5, "stale", ha="center", va="center", color=C.red, fontsize=12)
    ax.text(5.25, 7.25, "in the object: 8", ha="center", va="center", color=C.ink)
    ax.text(5.25, 1.75, "in the database: 1", ha="center", va="center", color=C.ink)
    for x, text in (
        (0.9, "get: the\nobject is made"),
        (3, "another program\nsells 7 copies"),
        (5.25, "select finds the row,\nthe object stays as it is"),
        (7.5, "refresh"),
    ):
        ax.plot([x, x], [0, 9.0], color=C.gray, lw=1, ls=":", zorder=0)
        ax.text(x, 9.2, text, ha="center", va="bottom", fontsize=9, color=C.ink)
    ax.set(xlim=(0, 10), ylim=(0, 9.0), ylabel="stock of book 20", xlabel="time")
    ax.set_xticks([])
    ax.set_yticks([0, 1, 4, 8])
    ax.grid(visible=False)
    save(fig, __file__, "stale")


if __name__ == "__main__":
    use_style()
    worlds()
    stale()
