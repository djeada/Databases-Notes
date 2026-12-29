"""Figures for the note on indexes: where matching rows lie, and when an index stops paying."""

import csv
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style
from run_examples import big_shop

NOTE = (ROOT / "notes/05_storage_and_indexing/05_indexing.md").read_text()
PAGES, ORDERS = 6384, 1_000_000


def places():
    with open(big_shop() / "orders.csv", newline="") as file:
        rows = list(csv.reader(file))[1:]
    customer = np.array([int(row[1]) for row in rows])
    date = np.array([row[2] for row in rows])
    status = np.array([row[3] for row in rows])
    page = np.arange(ORDERS) // 157  # the rows were loaded in the order of the file, 157 per page
    strips = [
        ("Alice", customer == 1, C.blue),
        ("December 2025", date >= "2025-12-01", C.aqua),
        ("open", status == "open", C.aqua),
        ("customer 47461", customer == 47461, C.orange),
        ("cancelled", status == "cancelled", C.orange),
    ]
    fig, ax = plt.subplots(figsize=(8.8, 3.5))
    for row, (name, mask, color) in enumerate(strips):
        touched = np.unique(page[mask])
        ax.barh(-row, PAGES, 0.62, color="#f3f3f3", edgecolor=C.light, lw=0.8, zorder=1)
        # the darkness is the share of touched pages among 16 neighbors
        share = np.bincount(touched // 16, minlength=PAGES // 16) / 16
        if mask.sum() < 100:
            ax.vlines(touched, -row - 0.31, -row + 0.31, color=color, lw=1.6, zorder=3)
        else:
            image = np.array([[(*tint(color, s),) for s in share]])
            ax.imshow(image, extent=(0, PAGES, -row - 0.31, -row + 0.31), aspect="auto", zorder=2)
        ax.text(-90, -row, name, ha="right", va="center")
        ax.text(PAGES + 90, -row, f"{mask.sum():,}", ha="left", va="center")
        ax.text(PAGES + 1000, -row, f"{len(touched):,}", ha="left", va="center", weight="bold")
    for x, text in ((PAGES + 90, "rows"), (PAGES + 1000, "pages")):
        ax.text(x, 0.62, text, color=C.gray, fontsize=10, ha="left")
    ax.set(xlim=(0, PAGES), ylim=(-len(strips) + 0.55, 0.45))
    ax.set_xlabel("page of the table orders, in the order in which the rows arrived")
    ax.set_xticks(range(0, 6001, 1000), [f"{x:,}" for x in range(0, 6001, 1000)])
    ax.set_yticks([])
    ax.grid(visible=False)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_title("Which pages hold the matching rows?", pad=24)
    save(fig, __file__, "places")


def table(column):
    """The rows, index scan and bitmap scan columns that break_even.py printed in the note."""
    body = NOTE.split(f"$ python -m break_even {column}\n")[1].split("```")[0]
    lines = re.findall(r"^ *(\d+) +([\d,]+) +([\d,]+) +([\d,]+) +[\d,]+ ", body, re.MULTILINE)
    end = re.search(r"reads the whole table from k = [\d,]+ on \(([\d,]+) rows", body)[1]
    numbers = np.array([[int(x.replace(",", "")) for x in line[1:]] for line in lines]).T
    return *numbers, int(end.replace(",", ""))


def break_even():
    fig, ax = plt.subplots(figsize=(8, 4.8))
    r = np.logspace(0.6, 6, 300)
    formula = PAGES * (1 - np.exp(-r / PAGES))
    rows, index, bitmap, _ = table("customer_id")
    ax.plot(rows, index, color=C.red, marker="o", ms=5)
    ax.plot(r, formula, color=C.orange, lw=1.6)
    ax.plot(rows, bitmap, "o", color=C.orange, ms=6)
    rows, index, _, _ = table("order_date")
    ax.plot(rows, index, color=C.aqua, marker="o", ms=5)
    ax.axhline(PAGES, color=C.ink, lw=1.2, ls="--")
    ax.text(4.4, PAGES * 1.13, "the whole table: 6,384 pages", fontsize=10)
    ax.text(7.5e4, 2.6e5, "scattered rows,\none by one", ha="right", fontsize=10)
    ax.text(1.35e4, 1900, "scattered rows,\nbitmap scan", ha="left", fontsize=10)
    ax.text(8e4, 190, "rows side by side\n(order_date)", ha="left", fontsize=10)
    ax.axvline(PAGES, color=C.gray, lw=1, ls=":")
    ax.text(PAGES * 0.88, 4e5, "one row per page\nof the table", ha="right", fontsize=9, color=C.gray)
    ax.set(xscale="log", yscale="log", xlim=(4, 1.3e6), ylim=(3, 1.6e6))
    ax.set_xticks([10, 100, 1e3, 1e4, 1e5, 1e6], ["10", "100", "1,000", "10,000", "100,000", "1,000,000"])
    ax.set_yticks([10, 100, 1e3, 1e4, 1e5, 1e6], ["10", "100", "1,000", "10,000", "100,000", "1,000,000"])
    ax.minorticks_off()
    ax.set(xlabel="matching rows of 1,000,000", ylabel="pages read")
    ax.set_title("What the rows cost")
    save(fig, __file__, "break_even")


if __name__ == "__main__":
    use_style()
    places()
    break_even()
