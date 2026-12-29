"""Figures for the note on several primaries. The measured points come from the output in the note."""

import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = (ROOT / "notes/09_database_replication/03_multi_master_replication.md").read_text()


def crossing():
    fig, ax = canvas(8.4, 3.5, (-12, 100), (0, 42))
    berlin, lisbon = 31, 10
    for level, name in ((berlin, "Berlin"), (lisbon, "Lisbon")):
        ax.plot([0, 98], [level, level], color=C.gray, lw=1.5)
        ax.text(-2, level, name, ha="right", va="center", fontsize=11, weight="bold", color=C.ink)
    for x, level, price, color in (
        (4, berlin, "2500", C.gray),
        (4, lisbon, "2500", C.gray),
        (24, berlin, "2400", C.blue),
        (30, lisbon, "2600", C.orange),
        (72, berlin, "2600", C.orange),
        (66, lisbon, "2400", C.blue),
    ):
        box(ax, x, level - 3.5, 12, 7, price, color, 11)
    arrow(ax, (36.5, berlin - 1), (65.5, lisbon + 2), color=C.blue)
    arrow(ax, (42.5, lisbon + 1), (71.5, berlin - 2), color=C.orange)
    ax.text(30, berlin + 6, "Berlin sets a price", ha="center", fontsize=9, color=C.ink)
    ax.text(36, lisbon - 7, "Lisbon sets a price", ha="center", fontsize=9, color=C.ink)
    ax.text(78, berlin + 6, "the other price arrives", ha="center", fontsize=9, color=C.ink)
    ax.text(72, lisbon - 7, "the other price arrives", ha="center", fontsize=9, color=C.ink)
    save(fig, __file__, "crossing")


def conflicts():
    rows = re.findall(r"^ +(\d+) +([\d,]+) +([\d.]+)% +([\d.]+)%$", NOTE, re.MULTILINE)
    delay = [int(row[0]) for row in rows]
    found = [float(row[3]) for row in rows]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    curve = range(251)
    ax.plot(curve, [100 * (1 - math.exp(-2 * d / 1000)) for d in curve], color=C.gray, lw=2)
    ax.plot(delay, found, "o", color=C.red, ms=8)
    ax.text(150, 19, r"formula: $1-e^{-\lambda d/N}$", fontsize=10, color=C.ink)
    ax.text(delay[-1] - 8, found[-1] + 2.5, "measured", ha="right", fontsize=10, color=C.red)
    ax.set(xlim=(0, 250), ylim=(0, 45), xlabel="time from one site to the other (ms)")
    ax.set_yticks(range(0, 41, 10), [f"{level}%" for level in range(0, 41, 10)])
    ax.set_title("Titles that end up with two different prices")
    save(fig, __file__, "conflicts")


def majority():
    p, hours, sizes = 0.99, 8766, range(1, 8)
    down = []
    for n in sizes:
        up = sum(math.comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n // 2 + 1, n + 1))
        down.append((1 - up) * hours)
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.bar(sizes, down, color=[C.blue if n % 2 else C.gray for n in sizes], width=0.62, bottom=1e-4)
    for n, value in zip(sizes, down):
        if value >= 1:
            text = f"{value:.0f} h" if value >= 10 else f"{value:.1f} h"
        else:
            text = f"{value * 60:.0f} min" if value * 60 >= 1 else f"{value * 3600:.0f} s"
        ax.text(n, value * 1.35, text, ha="center", fontsize=10, color=C.ink)
    ax.set(yscale="log", ylim=(1e-3, 1500), xlabel="servers in the group", ylabel="hours per year")
    ax.set_title("Time without a majority, if each server is up 99% of the time")
    save(fig, __file__, "majority")


if __name__ == "__main__":
    use_style()
    crossing()
    conflicts()
    majority()
