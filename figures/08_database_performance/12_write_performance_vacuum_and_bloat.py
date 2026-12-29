"""Figures for the note on writing, vacuum and bloat."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/08_database_performance/12_write_performance_vacuum_and_bloat.md"
ROW = 52 / 2**20  # megabytes of one order with its entry in the page's directory


def space():
    line = r"^ +(\d+) MB \| +(\d+) \| +(\d+) \| +\S+ \wB$"
    states = np.array(re.findall(line, NOTE.read_text(), re.MULTILINE), dtype=float)[:6]
    names = [
        "at first",
        "update\nof all rows",
        "vacuum",
        "update\nof all rows",
        "update again,\nno vacuum",
        "vacuum\nfull",
    ]
    size, live, dead = states[:, 0], states[:, 1] * ROW, states[:, 2] * ROW
    free = np.maximum(size - live - dead, 0)
    fig, ax = plt.subplots(figsize=(8, 3.9))
    x = np.arange(6)
    ax.bar(x, live, 0.62, color=C.blue, label="live rows")
    ax.bar(x, dead, 0.62, bottom=live, color=C.red, label="dead rows")
    ax.bar(
        x,
        free,
        0.62,
        bottom=live + dead,
        facecolor=tint(C.gray, 0.12),
        edgecolor=C.gray,
        ls="--",
        label="free",
    )
    for place, height in zip(x, size):
        ax.text(place, height + 3, f"{height:.0f} MB", ha="center", fontsize=10, color=C.ink)
    ax.set_xticks(x, names)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="x", visible=False)
    ax.set(ylim=(0, 172), ylabel="file of the table, MB")
    ax.legend(loc="upper left", ncols=3)
    ax.set_title("A million orders after each step")
    save(fig, __file__, "space")


def old():
    text = NOTE.read_text()
    alone, beside = (
        [int(n) for n in re.search(rf"^{name} +([\d ]+) pages$", text, re.MULTILINE)[1].split()][:6]
        for name in ("alone", "with an old")
    )
    sales = np.arange(0, 10_001, 2000)
    fig, ax = plt.subplots(figsize=(7.2, 3.7))
    ax.plot(sales, beside, "o-", color=C.red)
    ax.plot(sales, alone, "o-", color=C.blue)
    ax.text(6300, 82, "an old transaction is open", ha="right", color=C.ink)
    ax.text(10_000, 10, "nothing else is open", ha="right", color=C.ink)
    ax.set(xlabel="sales of this book since the last vacuum", ylabel="pages read", ylim=(0, 108))
    ax.set_xticks(sales, [f"{n:,}" for n in sales])
    ax.set_title("One look at the stock of one book, by primary key")
    save(fig, __file__, "old")


if __name__ == "__main__":
    use_style()
    space()
    old()
