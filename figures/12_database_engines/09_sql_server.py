"""Figures for the note on Microsoft SQL Server."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/09_sql_server.md"


def reader():
    fig, axes = plt.subplots(1, 2, figsize=(10, 2.5), sharey=True)
    for ax, waits in zip(axes, (True, False), strict=True):
        for y, name in ((1, "Bob"), (0, "Alice")):
            ax.text(-0.3, y, name, ha="right", va="center", fontsize=10.5, weight="bold")
            ax.plot([0, 10], [y, y], color=C.light, lw=1.2, zorder=0)
        ax.add_patch(plt.Rectangle((1, 0.78), 6, 0.44, facecolor=tint(C.orange, 0.35), edgecolor=C.orange))
        ax.text(4, 1, "price 2,500 → 2,700", ha="center", va="center", fontsize=9.5)
        ax.text(7, 1.3, "COMMIT", ha="center", fontsize=9.5)
        ax.text(3, -0.38, "reads", ha="center", fontsize=9.5)
        end = 7 if waits else 3.35
        color = C.red if waits else C.green
        ax.add_patch(plt.Rectangle((3, -0.2), end - 3, 0.4, facecolor=tint(color, 0.35), edgecolor=color))
        if waits:
            ax.text(5, 0, "waits", ha="center", va="center", fontsize=10)
            arrow(ax, (7, 0.76), (7, 0.24), color=C.gray)
        ax.text(end + 0.25, 0, "2,700" if waits else "2,500", va="center", fontsize=11, weight="bold")
        ax.set(xlim=(-1.2, 10), ylim=(-0.55, 1.55))
        ax.set_title("With locks (the default)" if waits else "With READ_COMMITTED_SNAPSHOT")
        ax.axis("off")
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "reader")


def plans():
    text = NOTE.read_text()

    def after(name):
        return int(re.search(rf"\| {name} \|\n\+-+\+\n\| +(\d+) \|", text)[1])

    lines = [int(n) for n in re.findall(r"^\| +(?:160|1090) \| +(\d+) \|$", text, re.MULTILINE)]
    by_index = [after("rare_book_by_index"), after("bestseller_by_index")]
    table = after("bestseller_by_table")
    fig, ax = plt.subplots(figsize=(8.4, 3.7))
    n = np.logspace(1.5, 5.6, 100)
    ax.plot(n, 4 * n, color=C.blue)
    ax.axhline(table, color=C.orange)
    ax.plot(lines, by_index, "o", color=C.blue, zorder=4)
    ax.plot(lines[1], table, "o", color=C.orange, zorder=4)
    ax.plot([table / 4] * 2, [60, table], color=C.gray, lw=1, ls=":")
    ax.text(table / 4 * 1.12, 85, f"{round(table / 4, -1):,.0f} lines", fontsize=9.5, color=C.gray)
    ax.annotate(
        "",
        (lines[1], by_index[1] * 0.82),
        (lines[1], table * 1.25),
        arrowprops={"arrowstyle": "<->", "color": C.red},
    )
    ax.text(lines[1] * 1.15, 45_000, f"{by_index[1] / table:.0f} times", color=C.red, fontsize=10.5)
    ax.text(lines[0] * 0.8, by_index[0] * 1.05, "rare book", ha="right", fontsize=10)
    ax.text(lines[1] * 0.8, by_index[1] * 1.05, "bestseller", ha="right", fontsize=10)
    ax.text(9500, 7300, "through the index:\n4 pages per line", fontsize=10, color=C.blue)
    ax.text(35, table * 1.2, "the whole table", fontsize=10, color=C.orange)
    ax.set(xscale="log", yscale="log", xlabel="order lines of the book", ylabel="pages touched")
    ax.set(ylim=(60, 2_000_000), xlim=(30, 500_000))
    fig.tight_layout()
    save(fig, __file__, "plans")


if __name__ == "__main__":
    use_style()
    reader()
    plans()
