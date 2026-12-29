"""Figures for the note on pagination."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = ROOT / "notes/08_database_performance/09_pagination_and_large_result_sets.md"


def shift():
    fig, ax = canvas(9, 3.1, x=(-14, 101), y=(0, 34))
    before = list(range(1_000_000, 999_990, -1))
    after = [1_000_002, 1_000_001, *before[:8]]
    width, gap = 9.2, 0.8
    seen_twice = {999_997, 999_996}
    for y, row, label in ((21, before, "page 1\nis read"), (5, after, "page 2\nis read")):
        ax.text(-2, y + 3, label, ha="right", va="center", fontsize=10, weight="bold", color=C.ink)
        for place, number in enumerate(row):
            window = place < 5 if y > 10 else place >= 5
            color = C.green if number > 1_000_000 else C.blue if window else C.gray
            if window and number in seen_twice:
                color = C.red
            fill = {} if window or number > 1_000_000 else {"fill": "white"}
            box(ax, place * (width + gap), y, width, 6, f"{number}", color=color, size=8.2, **fill)
    for place in range(10):
        ax.text(place * (width + gap) + width / 2, 29.2, place + 1, ha="center", fontsize=9, color=C.gray)
    ax.text(-2, 30, "position", ha="right", va="center", fontsize=9, color=C.gray)
    for place in (3, 4):
        center = width / 2
        x = place * (width + gap) + center
        arrow(ax, (x, 20.6), (x + 2 * (width + gap), 11.5), color=C.red)
    ax.text(width + gap / 2, 1.6, "two new orders", ha="center", fontsize=9.5, color=C.green)
    ax.text(
        5.5 * (width + gap) + width / 2, 1.6, "shown a second time", ha="center", fontsize=9.5, color=C.red
    )
    save(fig, __file__, "shift")


def rows():
    lines = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE.read_text(), re.MULTILINE)
    page, by_position, _, by_key, _ = np.array(lines, dtype=int).T
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.plot(page, by_position, "o-", color=C.blue)
    ax.plot(page, by_key, "o-", color=C.orange)
    ax.text(700, 90_000, "by position:\nskip and count", ha="right", color=C.ink)
    ax.text(20_000, 90, "from the last row seen", ha="right", color=C.ink)
    ax.set(xscale="log", yscale="log", ylim=(20, 2e6), xlabel="page number", ylabel="rows read for 50 rows")
    ax.set_xticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1,000", "10,000"])
    ax.set_yticks([100, 1000, 10000, 100000, 1000000], ["100", "1,000", "10,000", "100,000", "1,000,000"])
    ax.minorticks_off()
    ax.set_title("The deeper the page, the more is counted")
    save(fig, __file__, "rows")


if __name__ == "__main__":
    use_style()
    shift()
    rows()
