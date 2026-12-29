"""Figures for the note on schema migrations."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, tint, use_style


def chain():
    fig, ax = canvas(9.0, 3.9, x=(0, 122), y=(-5, 46))
    steps = (
        "0001\nthe shop as it is",
        "0002\ntelephone\nnumbers",
        "0003\nphone becomes\nmobile",
        "0004\ncities",
    )
    x = [20, 47, 74, 101]
    for i, (left, text) in enumerate(zip(x, steps)):
        box(ax, left, 33, 20, 12, text, C.gray, 9, fill="#f2f2f2")
        if i:
            arrow(ax, (x[i - 1] + 20, 39), (left, 39))
    rows = (("laptop", 3, C.blue), ("test server", 2, C.orange), ("the shop", 1, C.aqua))
    for level, (name, position, color) in enumerate(rows):
        y = 24 - 11.5 * level
        ax.text(16, y, name, ha="right", va="center", fontsize=10.5, weight="bold", color=C.ink)
        middle = [left + 10 for left in x]
        ax.plot([middle[0], middle[position]], [y, y], color=color, lw=2.4, zorder=1)
        for i, place in enumerate(middle):
            done = i <= position
            ax.plot(
                place,
                y,
                "o",
                ms=12,
                color=color if done else "white",
                mec=color if done else C.light,
                zorder=3,
            )
        if position < 3:
            arrow(ax, (middle[position] + 3, y), (middle[3] - 3, y), color=C.light)
            ax.text(
                (middle[position] + middle[3]) / 2,
                y + 2.3,
                "still to do",
                ha="center",
                fontsize=9,
                color=C.gray,
            )
        ax.text(
            middle[position],
            y - 3.6,
            f"alembic_version: 000{position + 1}",
            ha="center",
            va="center",
            fontsize=8.5,
        )
    save(fig, __file__, "chain")


def table(ax, x, y, header, cells, color=C.blue):
    for i, text in enumerate([header, *cells]):
        fill = "#f2f2f2" if not i else (tint(color, 0.25) if text else tint(C.red, 0.2))
        ax.add_patch(plt.Rectangle((x, y - 5 * (i + 1)), 14, 5, facecolor=fill, edgecolor=C.gray, lw=0.9))
        ax.text(x + 7, y - 5 * i - 2.6, text or "empty", ha="center", va="center", fontsize=9,
                color=C.gray if not i else (C.ink if text else C.red), weight="bold" if not i else "normal")  # fmt: skip


def rename():
    numbers = ("555-011", "555-012", "555-013")
    empty = ("", "", "")
    fig, ax = canvas(9.0, 3.9, x=(0, 118), y=(0, 53))
    table(ax, 4, 37, "phone", numbers)
    ax.text(56, 50, "generated: add a column, drop the other", ha="center", fontsize=10, color=C.ink)
    table(ax, 49, 47.5, "mobile", empty)
    table(ax, 94, 47.5, "phone", empty)
    ax.text(56, 1, "by hand: rename the column", ha="center", fontsize=10, color=C.ink)
    table(ax, 49, 24.5, "mobile", numbers)
    table(ax, 94, 24.5, "phone", numbers)
    arrow(ax, (18.6, 28), (48.4, 37.5), "upgrade", offset=(-3, 2.4))
    arrow(ax, (18.6, 26), (48.4, 14.5), "upgrade", offset=(-3, -2.6))
    arrow(ax, (63.6, 37.5), (93.4, 37.5), "downgrade", offset=(0, 1.8))
    arrow(ax, (63.6, 14.5), (93.4, 14.5), "downgrade", offset=(0, 1.8))
    save(fig, __file__, "rename")


if __name__ == "__main__":
    use_style()
    chain()
    rename()
