"""Figures for the note on data locality."""

import re
import sys
from pathlib import Path

import matplotlib as mpl
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/08_database_performance/10_partitioning_sharding_and_data_locality.md").read_text()


def matrix():
    table = NOTE.partition("(rows in the answer)")[2].partition("the whole table")[0]
    rows = re.findall(r"^(\S.*?)  +([\d,]+) +([\d,]+) +([\d,]+) +([\d,]+)$", table, re.MULTILINE)
    pages = np.array([[int(cell.replace(",", "")) for cell in row[1:]] for row in rows])
    colors = mpl.colors.LinearSegmentedColormap.from_list("", [tint(C.blue, 0.06), C.blue, C.ink])
    fig, ax = plt.subplots(figsize=(8, 3.7))
    ax.imshow(np.log(pages), cmap=colors, aspect="auto", vmin=np.log(4), vmax=np.log(40_000))
    for (y, x), value in np.ndenumerate(pages):
        ax.text(x, y, f"{value:,}", ha="center", va="center", color="white" if value > 150 else C.ink)
    ax.set_xticks(range(4), ["one order", "one customer", "one book", "one month"])
    ax.set_yticks(range(len(rows)), [row[0] for row in rows])
    ax.set_xticks(np.arange(0.5, 3), minor=True)
    ax.set_yticks(np.arange(0.5, len(rows) - 1), minor=True)
    ax.grid(visible=False, which="major")
    ax.grid(visible=True, which="minor", color="white", lw=3)
    ax.xaxis.tick_top()
    ax.tick_params(which="both", length=0)
    ax.spines[:].set_visible(False)
    ax.set_title("Pages read", pad=12)
    save(fig, __file__, "matrix")


def travel():
    small, large = 3.6, 50
    servers = np.arange(1, 21)
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for sent, color, text, at in (
        ((servers - 1) * small, C.orange, "copy the customers\nto every server", (15.2, 69)),
        ((servers - 1) / servers * (small + large), C.blue, "divide both tables anew", (17.5, 45)),
        (0 * servers, C.green, "both already divided by the customer", (13.5, 4.5)),
    ):
        ax.plot(servers, sent, "o-", color=color, ms=4)
        ax.text(*at, text, color=color, ha="center", va="center")
    ax.set(xlabel="servers", ylabel="megabytes sent", xlim=(0.5, 20.5), ylim=(-2, 82))
    ax.set_xticks([1, 4, 8, 12, 16, 20])
    ax.set_title("One join of orders and customers")
    save(fig, __file__, "travel")


if __name__ == "__main__":
    use_style()
    matrix()
    travel()
