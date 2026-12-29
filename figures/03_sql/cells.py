"""Draw tables as rows of cells, for the figures of the SQL notes.

Coordinates: one unit to the right is about one character, one unit down is one row.
"""

import sys
from pathlib import Path

from matplotlib.patches import Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from dbviz import C, plt, tint

CHAR, ROW = 0.078, 0.27  # inches


def page(width, height):
    fig = plt.figure(figsize=(width * CHAR, height * ROW))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set(xlim=(0, width), ylim=(height, 0))
    ax.axis("off")
    return fig, ax


def words(ax, x, y, text, size=9.5, color=C.ink, ha="left", va="center", **options):
    ax.text(x, y, text, fontsize=size, color=color, ha=ha, va=va, zorder=6, **options)


class Table:
    """A table with its header, drawn with the upper left corner at x, y.

    fill    {row or (row, column): color} for the cells behind the text, columns are counted from 0
    gone    rows that are crossed out and pale
    pale    columns that are not used
    """

    def __init__(self, ax, x, y, columns, rows, title="", fill=(), gone=(), pale=(), widths=None):
        self.x, self.y, self.columns, self.rows = x, y, columns, rows
        fill = dict(fill)
        if title:
            words(ax, x, y - 0.55, title, 9.5, weight="bold")
        text = [["NULL" if v is None else str(v) for v in row] for row in rows]
        self.widths = widths or [
            max([len(c), *(len(row[i]) for row in text)]) + 1.8 for i, c in enumerate(columns)
        ]
        self.width = sum(self.widths)
        self.edges = [x + sum(self.widths[:i]) for i in range(len(columns) + 1)]
        self.bottom = y + 1 + len(rows)
        for i, name in enumerate(columns):
            self.cell(ax, i, y, "#efefef")
            words(
                ax,
                (self.edges[i] + self.edges[i + 1]) / 2,
                y + 0.5,
                name,
                8.5,
                C.light if i in pale else C.gray,
                ha="center",
            )
        for r, row in enumerate(text):
            for i, value in enumerate(row):
                color = fill.get((r, i), fill.get(r))
                self.cell(ax, i, y + 1 + r, tint(color, 0.22) if color and r not in gone else "white")
                number = isinstance(rows[r][i], (int, float))
                missing = rows[r][i] is None
                where = self.edges[i + 1] - 0.8 if number else self.edges[i] + 0.8
                ink = "#b8b8b8" if r in gone or i in pale else C.red if missing else C.ink
                words(
                    ax,
                    where,
                    y + 1.5 + r,
                    value,
                    9,
                    ink,
                    ha="right" if number else "left",
                    style="italic" if missing else "normal",
                )
            if r in gone:
                ax.plot([x + 0.3, x + self.width - 0.3], [y + 1.5 + r] * 2, color=C.red, lw=1.3, zorder=7)

    def cell(self, ax, column, y, color):
        ax.add_patch(
            Rectangle(
                (self.edges[column], y),
                self.widths[column],
                1,
                facecolor=color,
                edgecolor="#c4c4c4",
                linewidth=0.8,
                zorder=3,
            )
        )

    def right(self, row):
        return self.x + self.width, self.y + 1.5 + row

    def left(self, row):
        return self.x, self.y + 1.5 + row

    def frame(self, ax, rows, color, **options):
        """A frame around some neighboring rows."""
        ax.add_patch(
            Rectangle(
                (self.x, self.y + 1 + min(rows)),
                self.width,
                len(rows),
                fill=False,
                edgecolor=color,
                linewidth=2,
                zorder=8,
                **options,
            )
        )


def link(ax, start, end, color=C.gray, lw=1.5, **options):
    """A smooth line between two points to the left and right of each other."""
    middle = (start[0] + end[0]) / 2
    path = plt.matplotlib.path.Path([start, (middle, start[1]), (middle, end[1]), end], [1, 4, 4, 4])
    ax.add_patch(
        plt.matplotlib.patches.PathPatch(path, fill=False, edgecolor=color, linewidth=lw, zorder=5, **options)
    )


def step(ax, start, end, text="", color=C.gray, dy=-0.6, size=9):
    """A straight arrow with a label above it."""
    ax.annotate(
        "",
        end,
        start,
        zorder=5,
        arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.4, "shrinkA": 0, "shrinkB": 0},
    )
    if text:
        words(ax, (start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + dy, text, size, ha="center")
