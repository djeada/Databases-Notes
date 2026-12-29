"""Figures for the note on covering, partial and expression indexes."""

import csv
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, plt, save, tint, use_style
from run_examples import big_shop

NOTE = (ROOT / "notes/05_storage_and_indexing/08_covering_partial_and_expression_indexes.md").read_text()


def totals():
    """The pages of each plan (hit and read together), in the order of the text."""
    for plan in re.findall(r"QUERY PLAN\n-+\n(.*?)```", NOTE, re.DOTALL):
        line = re.search(r"Buffers: shared (.*)", plan)[1]
        yield sum(int(n) for n in re.findall(r"(?:hit|read)=(\d+)", line))


def covering():
    names = [
        "index on the product",
        "INCLUDE two columns",
        "three key columns",
        "after 1% changes",
        "after VACUUM",
    ]
    pages = list(totals())[:5]
    sizes = {name: int(mb) for name, mb in re.findall(r"^ (\w+) +\| +\d+ \| (\d+) MB$", NOTE, re.MULTILINE)}
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.6, 3.2), width_ratios=[1.5, 1])
    y = -np.arange(5)
    colors = [C.gray, C.orange, C.blue, C.red, C.blue]
    left.barh(y, pages, 0.6, color=colors)
    for level, value in zip(y, pages):
        left.text(value * 1.15, level, f"{value:,}", va="center")
    left.set(xscale="log", xlim=(1, 40000), xlabel="pages read (each step is ten times as many)")
    left.set_xticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1,000", "10,000"])
    left.minorticks_off()
    left.set_yticks(y, names, color=C.ink)
    left.set_title("One sum over 9,287 rows")
    values = [sizes["items_product"], sizes["items_include"], sizes["items_key"]]
    right.barh(y[:3], values, 0.6, color=colors[:3])
    for level, value in zip(y, values):
        right.text(value + 1, level, f"{value} MB", va="center")
    right.set(xlim=(0, 70), ylim=left.get_ylim(), xlabel="size in MB")
    right.set_yticks([])
    right.set_title("Size of the index")
    for ax in (left, right):
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
    fig.tight_layout()
    save(fig, __file__, "covering")


def partial():
    with open(big_shop() / "orders.csv", newline="") as file:
        is_open = np.array([row["status"] == "open" for row in csv.DictReader(file)])
    entries, total = np.flatnonzero(is_open), len(is_open)
    fig, ax = plt.subplots(figsize=(8.8, 2.7))
    ax.barh(0, total, 0.5, color="#f3f3f3", edgecolor=C.light, zorder=1)
    # one stripe for 1,000 entries: pale with a single open order, dark if nearly all are open
    share = np.bincount(entries // 1000, minlength=total // 1000) / 1000
    image = np.array([[tint(C.blue, 0.4 + 0.6 * part if part else 0.05) for part in share]])
    ax.imshow(image, extent=(0, total, -0.25, 0.25), aspect="auto", interpolation="nearest", zorder=2)
    fifth = entries[4]
    ax.plot([0, 0, fifth, fifth], [0.3, 0.42, 0.42, 0.3], color=C.red, lw=1.3, clip_on=False)
    ax.text(0, 0.5, f"{fifth + 1:,} entries until the fifth open order", fontsize=10, ha="left")
    ax.barh(-1.05, len(entries), 0.5, color=C.blue, zorder=2)
    ax.text(
        len(entries) + 12000, -1.05, f"{len(entries):,} entries, all of them open", va="center", fontsize=10
    )
    arrow(ax, (total * 0.9, -0.95), (total * 0.985, -0.32), color=C.gray)
    ax.text(
        total * 0.89,
        -1.05,
        "nearly all open orders\nare from the last days",
        ha="right",
        va="center",
        fontsize=10,
    )
    ax.text(-15000, 0, "orders_date", ha="right", va="center")
    ax.text(-15000, -1.05, "orders_open", ha="right", va="center")
    ax.set(xlim=(0, total), ylim=(-1.4, 0.75))
    ax.axis("off")
    save(fig, __file__, "partial")


if __name__ == "__main__":
    use_style()
    covering()
    partial()
