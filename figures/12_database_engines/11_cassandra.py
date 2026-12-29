"""Figures for the note on Cassandra."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import BLUES, C, arrow, box, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/12_database_engines/11_cassandra.md").read_text()


def compaction():
    rows = re.findall(r"^ +(\d+)  ((?:\d+\.\d ?)+)$", NOTE, re.MULTILINE)
    shades = {0.6: BLUES(0.2), 2.3: BLUES(0.5), 9.1: BLUES(0.85)}
    fig, ax = plt.subplots(figsize=(8, 3.9))
    for flush, sizes in rows:
        base = 0
        for size in map(float, sizes.split()):
            ax.bar(int(flush), size, 0.74, base, color=shades[size], edgecolor="white", linewidth=1.5)
            base += size
    for size, text in ((0.6, "flushed"), (2.3, "four flushes merged"), (9.1, "all sixteen merged")):
        ax.bar(0, 0, color=shades[size], label=text)
    for flush, text in ((4, "merge"), (8, "merge"), (12, "merge"), (16, "two merges\nin a row")):
        top = sum(map(float, dict(rows)[str(flush)].split()))
        ax.annotate(
            text,
            (flush, top + 0.15),
            (flush, top + 1.5),
            ha="center",
            fontsize=9,
            color=C.ink,
            arrowprops={"arrowstyle": "-|>", "color": C.gray, "lw": 1},
        )
    ax.set_xticks(range(1, 17))
    ax.set(xlim=(0.4, 16.6), ylim=(0, 12.4), xlabel="after flush number", ylabel="MB")
    ax.grid(axis="x", visible=False)
    ax.set_title("The files on disk, one block for each file")
    ax.legend(loc="upper left", fontsize=9.5)
    save(fig, __file__, "compaction")


def cells():
    """The four files that hold parts of one row, and what a read puts together."""
    lines = re.findall(r"^nb-(\d)-big-Data.db:  (.*)$", NOTE, re.MULTILINE)
    fig, ax = canvas(8.6, 3.5, (0, 100), (0, 41))
    names, left = ("price_cents", "stock", "title"), {"price_cents": 14, "stock": 32, "title": 44}
    width = {"price_cents": 16, "stock": 10, "title": 20}
    for name in names:
        ax.text(left[name] + width[name] / 2, 38.5, name, ha="center", fontsize=10, color=C.gray)
    for row, (number, text) in enumerate(reversed(lines)):
        y = 30.5 - 8 * row
        ax.text(12, y + 2.75, f"file {number}", ha="right", va="center", fontsize=10, color=C.ink)
        values = dict(re.findall(r"\[(\w+)=(.*?) ts=", text))
        for name in names:
            if name in values:
                newest = row == 0 or name != "price_cents"
                color = C.green if newest else C.gray
                box(ax, left[name], y, width[name], 5.5, values[name], color, 10)
            else:
                box(ax, left[name], y, width[name], 5.5, "", C.light, fill="white")
    arrow(ax, (66, 21), (75, 21), "merge", C.gray, (0, 2.2), 10)
    for y, text in ((25.5, "price_cents 2800"), (18.2, "stock 1"), (10.9, "title SQL Practice")):
        box(ax, 77, y, 22, 5.5, text, C.green, 10, fill=tint(C.green, 0.12))
    ax.text(88, 33.3, "what a read returns", ha="center", fontsize=10, color=C.gray)
    save(fig, __file__, "cells")


if __name__ == "__main__":
    use_style()
    compaction()
    cells()
