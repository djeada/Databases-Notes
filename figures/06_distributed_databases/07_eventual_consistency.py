"""Figures for the note on eventual consistency."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/06_distributed_databases/07_eventual_consistency.md").read_text()


def old():
    rows = re.findall(r"^ *(\d+) +([\d.]+)% +[\d.]+% +([\d.]+)% +[\d.]+%$", NOTE, re.MULTILINE)
    times, one, two = (np.array(column, float) for column in zip(*rows))
    t = np.linspace(0, 70, 200)
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    for points, curve, color in ((one, 2 / 3 * np.exp(-t / 10), C.blue), (two, np.exp(-t / 5) / 3, C.orange)):
        ax.plot(t, 100 * curve, color=color, lw=2)
        ax.plot(times[points > 0], points[points > 0], "o", ms=8, color=color, mec="white", mew=1.2)
    ax.text(37, 3.0, "one server is asked", color=C.blue)
    ax.text(1.5, 0.022, "two servers are asked,\nthe newer answer counts", color=C.orange, ha="left")
    ax.set_yscale("log")
    ax.set_yticks([0.01, 0.1, 1, 10, 100], ["0.01%", "0.1%", "1%", "10%", "100%"])
    ax.set(xlim=(-1, 70), ylim=(0.008, 110), xlabel="ms after the change", ylabel="old answers")
    ax.minorticks_off()
    save(fig, __file__, "old")


def vectors():
    fig, ax = plt.subplots(figsize=(9.6, 3.9))
    for y, name in ((1, "Berlin"), (0, "Lisbon")):
        ax.plot([0, 10.4], [y, y], color=C.gray, lw=1.3, alpha=0.6, zorder=1)
        ax.text(-0.15, y, name, ha="right", va="center", fontsize=11)

    def version(x, y, vector, books, color, dy):
        ax.plot(x, y, "o", ms=11, color=color, mec="white", mew=1.5, zorder=5)
        ax.text(x, y + dy, vector, ha="center", va="center", fontsize=10.5, color=color, weight="bold")
        ax.text(x, y + dy * 1.75, books, ha="center", va="center", fontsize=9.5)

    def message(x0, y0, x1, y1, color):
        style = {"arrowstyle": "-|>", "color": color, "lw": 1.8, "shrinkA": 6, "shrinkB": 4}
        ax.annotate("", (x1, y1), (x0, y0), arrowprops=style, zorder=3)

    version(1, 1, "[1, 0, 0]", "books 10, 30", C.blue, 0.2)
    version(1.6, 0, "[0, 1, 0]", "books 20, 30", C.orange, -0.2)
    message(1, 1, 4.1, 0, C.blue)
    message(1.6, 0, 3.6, 1, C.orange)
    for x, y, side in ((3.6, 1, 1), (4.1, 0, -1)):
        ax.plot([x, 6.3 if y else 8.0], [y, y], color=tint(C.red, 0.5), lw=8, solid_capstyle="butt", zorder=2)
        ax.text(x + 0.05, y + side * 0.2, "keeps both baskets", color=C.red, fontsize=10, va="center")
    version(6.3, 1, "[2, 1, 0]", "has seen both: books 20, 30", C.aqua, 0.2)
    message(6.3, 1, 8.0, 0, C.aqua)
    version(8.0, 0, "[2, 1, 0]", "replaces both", C.aqua, -0.2)
    ax.text(10.4, -0.62, "time", ha="right", color=C.gray, fontsize=10)
    ax.set(xlim=(-0.1, 10.5), ylim=(-0.7, 1.6))
    ax.axis("off")
    save(fig, __file__, "vectors")


if __name__ == "__main__":
    use_style()
    old()
    vectors()
