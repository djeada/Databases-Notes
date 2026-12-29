"""Figure for the note on the families: order 101 as four databases see it."""

import sys
from pathlib import Path

from matplotlib.patches import Ellipse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, tint, use_style


def frame(ax, x, y, title, subtitle):
    ax.add_patch(plt.Rectangle((x, y), 48, 30, fc="white", ec=C.light, lw=1.2))
    ax.text(x + 2, y + 26.6, title, fontsize=12, weight="bold", va="center", color=C.ink)
    ax.text(x + 46, y + 26.6, subtitle, fontsize=9, va="center", ha="right", color=C.gray)


def cell(ax, x, y, width, text, color=C.gray, height=4.4, **more):
    face = "white" if color == C.gray else tint(color, 0.2)
    ax.add_patch(plt.Rectangle((x, y), width, height, fc=face, ec=color, lw=1.1, zorder=2))
    ax.text(
        x + width / 2,
        y + height / 2,
        text,
        ha="center",
        va="center",
        fontsize=9,
        color=C.ink,
        zorder=3,
        **more,
    )


def families():
    fig, ax = canvas(10, 6.2, (0, 100), (0, 63))
    frame(ax, 0, 32, "Key-value", "a name and a box")
    cell(ax, 4, 43, 13, "order:101", C.blue)
    arrow(ax, (17.6, 45.2), (22.4, 45.2))
    ax.add_patch(plt.Rectangle((23, 38.5), 21, 13.4, fc=C.light, ec=C.gray, lw=1.1, hatch="///", alpha=0.6))
    ax.text(33.5, 45.2, "bytes", ha="center", va="center", fontsize=10, color=C.ink, backgroundcolor="white")

    frame(ax, 51, 32, "Document", "a form that can be read")
    ax.add_patch(plt.Rectangle((55, 34.4), 40, 21, fc="none", ec=C.gray, lw=1.1))
    lines = ("_id: 101", 'customer: "Alice"', "items:")
    for row, line in enumerate(lines):
        ax.text(57, 53.2 - 3.2 * row, line, family="monospace", fontsize=9, va="center", color=C.ink)
    for row, line in enumerate(("Database Basics, quantity: 2", "SQL Practice, quantity: 1")):
        cell(ax, 59, 40.2 - 4.4 * row, 33, line, C.orange, height=3.8)

    frame(ax, 0, 0, "Wide-column", "short lists, sorted")
    ax.text(4, 21.6, "partition of customer 1", fontsize=9, color=C.gray, va="center")
    ax.text(4, 9, "partition of customer 2", fontsize=9, color=C.gray, va="center")
    for y, row, color in (
        (15.6, ("2025-01-12", "102", "open", "1500"), C.gray),
        (11.2, ("2025-01-10", "101", "completed", "5500"), C.green),
        (2.8, ("2025-01-12", "103", "completed", "5000"), C.gray),
    ):
        x = 4
        for text, width in zip(row, (13, 7, 12, 8)):
            cell(ax, x, y, width, text, color)
            x += width

    frame(ax, 51, 0, "Graph", "the lines are the data")
    nodes = {"Alice": (58, 18), "101": (74, 18), "102": (66, 6), "Basics": (90, 9), "SQL": (90, 20)}
    lines = (("Alice", "101"), ("Alice", "102"), ("101", "Basics"), ("101", "SQL"), ("102", "Basics"))
    for start, end in lines:
        chosen = "102" not in (start, end)
        (x1, y1), (x2, y2) = nodes[start], nodes[end]
        first, last = [(x1 + share * (x2 - x1), y1 + share * (y2 - y1)) for share in (0.3, 0.7)]
        arrow(ax, first, last, color=C.violet if chosen else C.gray)
    for name, (x, y) in nodes.items():
        color = C.gray if name == "102" else C.violet
        ax.add_patch(Ellipse((x, y), 9.4, 6, fc="white", ec=color, lw=1.6, zorder=3))
        ax.text(x, y, name, ha="center", va="center", fontsize=9, color=C.ink, zorder=4)
    save(fig, __file__, "families")


if __name__ == "__main__":
    use_style()
    families()
