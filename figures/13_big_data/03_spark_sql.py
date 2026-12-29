"""Figures for the note on Spark SQL."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = (ROOT / "notes/13_big_data/03_spark_sql.md").read_text()


def joins():
    shuffled, copied = NOTE.split("\n--- limit ")[1:3]
    moved = [
        sum(
            int(row.split()[-1].replace(",", ""))
            for row in re.findall(r"^ +\d+ .*\d$", part.split("```")[0], re.MULTILINE)
        )
        for part in (shuffled, copied)
    ]
    fig, ax = canvas(7.8, 3.7, x=(-0.5, 104), y=(0, 48))
    for left, title in ((0, "shuffle join"), (56, "broadcast join")):
        ax.text(left, 45.5, title, fontsize=11.5, weight="bold", color=C.ink)
    for side in (0, 1):
        x = 25 * side
        box(ax, x, 31, 13, 8, "order\nlines", C.blue, 9.5)
        box(ax, x + 14.5, 31, 7, 8, "books", C.orange, 9)
        box(ax, x + 1, 8, 20, 8, "books with\n" + ("even hash" if side == 0 else "odd hash"), C.gray, 9.5)
        for target in (0, 1):
            arrow(ax, (x + 6 + target, 30.6), (25 * target + 8 + 3 * side, 16.6), color=C.blue)
            arrow(ax, (x + 17.5 + target, 30.6), (25 * target + 15 + 2 * side, 16.6), color=C.orange, lw=0.8)
    ax.text(23, 2.5, f"{moved[0] / 1e6:.1f} MB moved", ha="center", fontsize=10.5, color=C.ink)
    for side in (0, 1):
        x = 56 + 33 * side
        box(ax, x, 31, 13, 8, "order\nlines", C.blue, 9.5)
        box(ax, 57 + 25 * side, 8, 20, 8, "lines with\ntheir titles", C.gray, 9.5)
        arrow(ax, (x + 6.5, 30.6), (62.5 + 33 * side, 16.6), color=C.blue)
        arrow(ax, (77.5 + 3 * side, 30.6), (70 + 18 * side, 16.6), color=C.orange, lw=0.8)
    box(ax, 74.5, 31, 9, 8, "books", C.orange, 9.5)
    ax.text(79, 2.5, f"{moved[1] / 1e3:.0f} kB moved", ha="center", fontsize=10.5, color=C.ink)
    save(fig, __file__, "joins")


def pays():
    start = float(re.search(r"Spark needs ([\d.]+) s", NOTE)[1])
    rows = np.array(re.findall(r"^ +([\d.]+) +([\d.]+) s +([\d.]+) s$", NOTE, re.MULTILINE), float)
    n, duck, spark = rows[:, 0] * 1e6, rows[:, 1], rows[:, 2]
    a, b = (2 * (times[2] - times[1]) / (n[2] - n[1]) for times in (duck, spark))
    crossing = start / (a / 64 - b / 640)
    print(
        f"a = {a * 1e9:.1f} ns, b = {b * 1e9:.1f} ns, equal at {crossing / 1e9:.0f} billion rows, {crossing * a / 64:.0f} s"
    )
    x = np.logspace(6, 12.3, 300)
    fig, ax = plt.subplots(figsize=(7.4, 4.5))
    ax.loglog(n, duck, "o", color=C.blue, label="DuckDB, 2 cores (measured)")
    ax.loglog(n, start + spark, "s", color=C.orange, ms=6, label="Spark, 2 cores, with its start (measured)")
    ax.loglog(x, a * x / 64, color=C.blue, lw=1.8, label="DuckDB, one server with 64 cores (calculated)")
    ax.loglog(x, start + b * x / 640, color=C.orange, lw=1.8, label="Spark, ten such servers (calculated)")
    ax.plot(crossing, crossing * a / 64, "o", ms=11, mfc="none", mec=C.ink, mew=1.3)
    ax.annotate(
        f"{crossing / 1e9:.0f} billion rows,\n{crossing * a / 64:.0f} s each",
        (crossing, crossing * a / 64), (crossing * 2.2, 1.1), fontsize=10, color=C.ink,
        arrowprops={"arrowstyle": "-", "color": C.gray, "lw": 1, "shrinkB": 7},
    )  # fmt: skip
    ax.set_yticks([0.01, 1, 60, 3600], ["0.01 s", "1 s", "1 min", "1 h"])
    ax.minorticks_off()
    ax.set_xticks([1e6, 1e8, 1e10, 1e12], ["1 million", "100 million", "10 billion", "1,000 billion"])
    ax.set(xlim=(1e6, 2e12), ylim=(0.008, 5000), xlabel="rows")
    ax.legend(loc="upper left", fontsize=9.5)
    save(fig, __file__, "pays")


if __name__ == "__main__":
    use_style()
    joins()
    pays()
