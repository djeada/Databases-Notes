"""Figures for the note on MySQL."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = ROOT / "notes/12_database_engines/02_mysql.md"
TABLE = 4647 * 16 / 1024  # megabytes of order_items


def commit():
    fig, ax = canvas(9.4, 3.9, x=(-15, 118), y=(-4, 48))
    for y, name in ((34, "binary log"), (14, "redo log")):
        ax.plot([-2, 112], [y + 4, y + 4], color=C.light, lw=1.2, zorder=0)
        ax.text(-3, y + 4, name, ha="right", va="center", fontsize=10.5, weight="bold")
    box(ax, 4, 14, 21, 8, "1  change,\n“prepared”", C.blue, 9.5)
    box(ax, 41, 34, 21, 8, "2  rows before\nand after", C.orange, 9.5)
    box(ax, 78, 14, 21, 8, "3  “committed”", C.blue, 9.5)
    for x, y in ((25, 14), (62, 34)):
        ax.add_patch(plt.Rectangle((x, y + 1.5), 6, 5, facecolor="white", edgecolor=C.red, ls="--", zorder=2))
        ax.text(x + 3, y + 4, "wait", ha="center", va="center", fontsize=8.5, color=C.red, zorder=3)
    arrow(ax, (31, 20.5), (41, 35))
    arrow(ax, (68, 36), (78, 21.5))
    arrow(ax, (99, 18), (106, 18), color=C.green)
    ax.text(107, 18, "answer", va="center", fontsize=9.5, color=C.green)
    ax.plot([68, 68], [6, 46], color=C.ink, lw=1.2, ls=":")
    arrow(ax, (66.5, 7), (4, 7), color=C.red)
    arrow(ax, (69.5, 7), (112, 7), color=C.green)
    ax.text(35, 1.5, "a crash here: the order is undone", ha="center", fontsize=10)
    ax.text(91, 1.5, "a crash here: the order is completed", ha="center", fontsize=10)
    save(fig, __file__, "commit")


def pool():
    rows = re.findall(r"^ +(\d+) MB +([\d.]+) +([\d.]+)$", NOTE.read_text(), re.MULTILINE)
    size, everything, recent = (np.array([float(row[i]) for row in rows]) for i in range(3))
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 3.9))
    m = np.linspace(8, 140, 300)
    left.plot(m, 100 * np.clip(1 - m / TABLE, 0, None), color=C.gray, lw=1.3, ls="--")
    left.plot(size, everything, "o-", color=C.orange)
    left.plot(size, recent, "o-", color=C.blue)
    left.text(38, 66, "all years", fontsize=10)
    left.text(16, 4, "last month", fontsize=10)
    left.text(24, 30, "1 − M/S", fontsize=10, color=C.gray)
    left.set(xlabel="buffer pool (MB)", ylim=(-3, 100), xlim=(5, 140))
    left.set_xticks([16, 32, 64, 128])
    left.set_title("Misses per 100 lookups")

    share = np.logspace(-2, 2, 200)
    for disk, color, name, x, y in (
        (100, C.blue, "SSD, 100 µs", 4, 7),
        (8000, C.red, "hard disk, 8 ms", 0.13, 700),
    ):
        right.plot(share, 10 + share / 100 * disk, color=color)
        right.text(x, y, name, fontsize=10)
    for misses in (1, everything[2], everything[0]):
        right.plot(misses, 10 + misses / 100 * 100, "o", color=C.ink, ms=5, zorder=4)
    right.set(xscale="log", yscale="log", xlabel="misses per 100 lookups", ylim=(5, 12000), xlim=(0.01, 100))
    right.set_xticks([0.01, 0.1, 1, 10, 100], ["0.01", "0.1", "1", "10", "100"])
    right.set_yticks([10, 100, 1000, 10000], ["10", "100", "1,000", "10,000"])
    right.set_title("Average time of a lookup (µs)")
    fig.tight_layout(w_pad=3)
    save(fig, __file__, "pool")


if __name__ == "__main__":
    use_style()
    commit()
    pool()
