"""Figures for the note on heaps and clustered tables, drawn from the orders of the big shop."""

import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style
from run_examples import big_shop

ROWS = 157  # orders on a page of PostgreSQL, see the note on database pages
CUSTOMER = 4


def read_orders():
    with open(big_shop() / "orders.csv", newline="") as file:
        return np.array([int(row["customer_id"]) for row in csv.DictReader(file)])


def page_map(customers):
    pages = -(-len(customers) // ROWS)
    arrival = np.unique(np.flatnonzero(customers == CUSTOMER) // ROWS)
    place = np.flatnonzero(np.sort(customers, kind="stable") == CUSTOMER)
    sorted_pages = np.unique(place // ROWS)
    wide = 91
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.1))
    for ax, hit, title in (
        (axes[0], arrival, "Arranged by arrival (heap)"),
        (axes[1], sorted_pages, "Arranged by customer"),
    ):
        assert pages % wide == 0  # 70 full lines of 91 pages
        lines = pages // wide
        ax.add_patch(plt.Rectangle((0, 0), wide, -lines, facecolor=tint(C.blue, 0.22), lw=0))
        ax.vlines(range(1, wide), 0, -lines, color="white", lw=0.7)
        ax.hlines(range(-lines + 1, 0), 0, wide, color="white", lw=0.7)
        for page in hit:
            corner = (page % wide, -(page // wide) - 1)
            ax.add_patch(plt.Rectangle(corner, 1, 1, facecolor=C.red, edgecolor=C.red, lw=0.6, zorder=3))
        ax.set_title(title)
        ax.text(0, -pages // wide - 2.5, f"{len(hit)} of {pages:,} pages", fontsize=11, va="top", color=C.ink)
        ax.set(xlim=(-1, wide + 1), ylim=(-lines - 8, 1))
        ax.axis("off")
    spot = sorted_pages[1]
    axes[1].annotate(
        "all orders of customer 4",
        (spot % wide + 2.5, -(spot // wide) - 0.8),
        (30, -14),
        fontsize=10.5,
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 3},
        arrowprops={"arrowstyle": "-|>", "color": C.ink},
    )
    fig.subplots_adjust(wspace=0.08)
    save(fig, __file__, "map")
    print(
        f"customer {CUSTOMER}: {np.sum(customers == CUSTOMER)} orders, {len(arrival)} and {len(sorted_pages)} pages"
    )


def pages_touched(customers):
    total = -(-len(customers) // ROWS)
    order = np.argsort(customers, kind="stable")
    places, starts = customers[order], np.flatnonzero(np.diff(customers[order], prepend=-1))
    by_count = defaultdict(list)  # one point for each number of orders is enough for the picture
    for start, end in zip(starts, [*starts[1:], len(customers)]):
        by_count[end - start].append((start, end))
    counts, heap, arranged = [], [], []
    shown = 0
    for count, spans in sorted(by_count.items()):
        if count < shown * 1.03:
            continue
        shown = count
        for start, end in spans[:2]:
            counts.append(count)
            heap.append(len(np.unique(order[start:end] // ROWS)))
            arranged.append((end - 1) // ROWS - start // ROWS + 1)
    assert places[0] == 1
    fig, ax = plt.subplots(figsize=(7.8, 4.5))
    k = np.logspace(0, 5, 300)
    ax.plot(k, total * (1 - (1 - 1 / total) ** k), color=C.ink, lw=1.3, zorder=3)
    ax.plot(counts, heap, "o", color=C.blue, ms=4, mec="none", alpha=0.8, zorder=2)
    ax.plot(counts, arranged, "o", color=C.orange, ms=4, mec="none", alpha=0.8, zorder=2)
    ax.axhline(total, color=C.gray, lw=1, ls=":")
    ax.text(1.2, total * 1.13, "the whole table: 6,370 pages", fontsize=9.5, color=C.gray)
    at = 360
    ax.annotate(
        "customer 4:\n360 orders, 344 pages",
        (at, 344),
        (25, 1500),
        fontsize=9.5,
        ha="center",
        arrowprops={"arrowstyle": "-|>", "color": C.ink},
    )
    ax.text(13000, 1700, "formula for\na heap", fontsize=9.5)
    ax.text(900, 330, "heap", color=C.blue, weight="bold")
    ax.text(900, 2.6, "arranged by customer", color=C.orange, weight="bold")
    ax.set(xscale="log", yscale="log", xlim=(1, 1e5), ylim=(0.8, 1.3e4))
    ax.set_xticks([1, 10, 100, 1000, 10000, 100000], ["1", "10", "100", "1,000", "10,000", "100,000"])
    ax.set_yticks([1, 10, 100, 1000, 10000], ["1", "10", "100", "1,000", "10,000"])
    ax.set(xlabel="orders of one customer")
    ax.set_title("Pages of the table that hold them")
    save(fig, __file__, "pages")


if __name__ == "__main__":
    use_style()
    orders = read_orders()
    page_map(orders)
    pages_touched(orders)
