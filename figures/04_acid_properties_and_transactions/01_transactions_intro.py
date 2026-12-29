"""Figures for the introduction to transactions."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, box, canvas, plt, save, use_style

NOTE = ROOT / "notes/04_acid_properties_and_transactions/01_transactions_intro.md"


def views():
    """What other sessions see during a purchase, with and without a transaction."""
    fig, ax = canvas(9.6, 3.3, x=(-37, 112), y=(-5, 47))
    steps = [(3, "take a copy\nfrom the stock"), (32, "write\nthe order"), (61, "write the\norder item")]
    ax.text(-37, 40, "The program", fontsize=10.5, weight="bold", color=C.ink, va="center")
    for x, text in steps:
        box(ax, x, 35, 19, 10, text, C.blue, 9)
    box(ax, 84, 35, 12, 10, "COMMIT", C.green, 9)
    ends = [x + 19 for x, _ in steps]
    before, after = ("5 and 3", C.green), ("4 and 4", C.green)
    gone, empty = ("4 and 3\na copy has vanished", C.red), ("4 and 3\nan order without books", C.red)
    rows = (
        (17, "Others see,\nwithout a transaction", [0, *ends, 112], [before, gone, empty, after]),
        (1, "Others see,\nwith a transaction", [0, 96, 112], [before, after]),
    )
    for y, label, edges, states in rows:
        ax.text(-37, y + 5, label, fontsize=10.5, weight="bold", color=C.ink, va="center")
        for start, end, (text, color) in zip(edges, edges[1:], states):
            box(ax, start, y, end - start, 10, text, color, 8.5)
    for x in ends:
        ax.plot([x, x], [27.5, 34.5], color=C.gray, lw=1, ls=":")
    ax.plot([96, 96], [11.5, 34.5], color=C.gray, lw=1, ls=":", zorder=1)
    ax.annotate("", (112, -2.5), (0, -2.5), arrowprops={"arrowstyle": "->", "color": C.gray})
    ax.text(112, -3.4, "time", ha="right", va="top", fontsize=9, color=C.gray)
    save(fig, __file__, "views")


def batches():
    """Measured times of the import and the formula with r and c from the first and last line."""
    lines = re.findall(r"^ +([\d,]+) +([\d,]+) +([\d,]+) +([\d.]+)$", NOTE.read_text(), re.MULTILINE)
    size, commits, _, seconds = np.array([[float(v.replace(",", "")) for v in line] for line in lines]).T
    rows = size[0] * commits[0]
    r = seconds[-1] / rows
    c = seconds[0] / rows - r
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    b = np.logspace(0, 4, 200)
    ax.fill_between(b, 0, rows * r, color=C.blue, alpha=0.14, lw=0)
    ax.fill_between(b, rows * r, rows * (r + c / b), color=C.orange, alpha=0.2, lw=0)
    ax.plot(b, rows * (r + c / b), color=C.ink, lw=1.5)
    ax.plot(size, seconds, "o", color=C.ink, zorder=5)
    for x, y in zip(size, seconds):
        ax.annotate(f"{y:.2f} s", (x, y), (7, 7), textcoords="offset points", fontsize=9.5)
    ax.text(3, 0.24, "the rows themselves", fontsize=10, color=C.ink)
    ax.text(1.2, 0.8, "the commits", fontsize=10, color=C.ink)
    ax.set(xscale="log", xlim=(0.9, 2e4), ylim=(0, 3.3), xlabel="rows per transaction")
    ax.set_xticks([1, 10, 100, 1000, 10_000], ["1", "10", "100", "1,000", "10,000"])
    ax.set_title("Seconds for importing 10,000 rows")
    save(fig, __file__, "batches")


if __name__ == "__main__":
    use_style()
    views()
    batches()
