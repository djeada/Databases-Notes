"""Figures for the note on hash, GIN, GiST and BRIN indexes."""

import csv
import datetime
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style
from run_examples import big_shop

NOTE = (ROOT / "notes/05_storage_and_indexing/10_specialized_index_structures.md").read_text()
ROWS_PER_PAGE, PAGES_PER_RANGE = 157, 128


def brin():
    with open(big_shop() / "orders.csv", newline="") as file:
        rows = [
            (datetime.date.fromisoformat(r["order_date"]), int(r["customer_id"]))
            for r in csv.DictReader(file)
        ]
    step = ROWS_PER_PAGE * PAGES_PER_RANGE
    day = datetime.date(2025, 6, 1)
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.9))
    for ax, column, wanted, title, text in (
        (axes[0], 0, day, "order_date", "1 June 2025"),
        (axes[1], 1, 20000, "customer_id", "customer 20000"),
    ):
        read = 0
        for number, first in enumerate(range(0, len(rows), step)):
            values = [row[column] for row in rows[first : first + step]]
            low, high = min(values), max(values)
            hit = low <= wanted <= high
            read += hit
            left = number * PAGES_PER_RANGE
            ax.fill_between(
                [left + 12, left + PAGES_PER_RANGE - 12], low, high, color=C.orange if hit else C.blue, lw=0
            )
        ax.axhline(wanted, color=C.ink, lw=1.2, ls="--")
        ax.set_title(f"{title}: {read} of {number + 1} ranges to read")
        ax.set(xlabel="page of the table", xlim=(0, (number + 1) * PAGES_PER_RANGE))
        ax.set_xticks(range(0, 6001, 2000), [f"{x:,}" for x in range(0, 6001, 2000)])
        above = datetime.timedelta(days=22) if column == 0 else 900
        box = {"facecolor": "white", "edgecolor": "none", "alpha": 0.85 if column else 0, "pad": 1.5}
        ax.text(150, wanted + above, text, fontsize=10, va="bottom", bbox=box)
    axes[0].set_yticks([datetime.date(y, 1, 1) for y in (2023, 2024, 2025, 2026)], [2023, 2024, 2025, 2026])
    axes[1].set_yticks(range(0, 50001, 10000), [f"{y:,}" for y in range(0, 50001, 10000)])
    fig.tight_layout()
    save(fig, __file__, "brin")


def sizes():
    """Sizes in MB as the note shows them."""
    found = {
        name: float(number) / (1024 if unit == "kB" else 1)
        for name, number, unit in re.findall(r"^ (\w+) +\|(?: +\d+ \|)? +(\d+) (kB|MB)", NOTE, re.MULTILINE)
    }
    pairs = [
        ("BRIN\non the date", "date_brin", "date_btree"),
        ("GIN\non the baskets", "baskets_products", "items_product_order"),
        ("hash\non the email", "email_hash", "email_btree"),
        ("hash\non the order number", "order_id_hash", "orders_pkey"),
    ]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    for row, (_, special, btree) in enumerate(pairs):
        for name, color, level in ((special, C.blue, -row + 0.19), (btree, C.gray, -row - 0.19)):
            size = found[name]
            ax.barh(level, size, 0.34, color=color)
            label = (
                f"{size * 1024:.0f} kB" if size < 0.1 else f"{size:.1f} MB" if size < 10 else f"{size:.0f} MB"
            )
            ax.text(size * 1.12, level, label, va="center", fontsize=10)
    ax.text(0.075, 0.19, "special index", color=C.blue, va="center", fontsize=10)
    ax.text(21, -0.19, "B-tree", color=C.gray, va="center", fontsize=10)
    ax.set(xscale="log", xlim=(0.01, 120), xlabel="size of the index")
    ax.set_xticks([0.01, 0.1, 1, 10, 100], ["10 kB", "100 kB", "1 MB", "10 MB", "100 MB"])
    ax.minorticks_off()
    ax.set_yticks([-row for row in range(4)], [pair[0] for pair in pairs], color=C.ink)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.set_title("The same rows in two kinds of index")
    save(fig, __file__, "sizes")


if __name__ == "__main__":
    use_style()
    brin()
    sizes()
