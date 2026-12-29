"""Figures for the note on the order of columns in an index."""

import csv
import datetime
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style
from run_examples import big_shop

NOTE = ROOT / "notes/05_storage_and_indexing/07_composite_indexes_and_column_order.md"
CUSTOMERS = 25
YEAR = datetime.date(2025, 1, 1), datetime.date(2025, 12, 31)


def plane():
    with open(big_shop() / "orders.csv", newline="") as file:
        rows = [
            (int(row["customer_id"]), datetime.date.fromisoformat(row["order_date"]))
            for row in csv.DictReader(file)
            if int(row["customer_id"]) <= CUSTOMERS
        ]
    customer, date = np.array([c for c, _ in rows]), np.array([d for _, d in rows])
    year = (date >= YEAR[0]) & (date <= YEAR[1])
    wanted = year & (customer == 1)
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.4), sharey=True)
    for ax, read, title, color, box in (
        (axes[0], wanted, "customer_id, order_date", C.blue, (0.5, 1.5)),
        (axes[1], year, "order_date, customer_id", C.orange, (0.5, CUSTOMERS + 0.5)),
    ):
        ax.fill_between(box, YEAR[0], YEAR[1], color=tint(color, 0.22), zorder=1, lw=0)
        ax.scatter(customer[~read], date[~read], s=9, color="#b5b5b5", zorder=2, lw=0)
        extra = read & ~wanted
        ax.scatter(customer[extra], date[extra], s=9, color=color, zorder=3, lw=0)
        ax.scatter(customer[wanted], date[wanted], s=48, color=C.blue, edgecolor="white", zorder=4)
        ax.set_title(f"Index ({title})")
        ax.set(xlabel="customer_id", xlim=(0, CUSTOMERS + 1))
        ax.set_xticks([1, 5, 10, 15, 20, 25])
        ax.grid(visible=False)
    axes[0].annotate("", (1, datetime.date(2025, 12, 20)), (1, datetime.date(2023, 1, 5)), zorder=5,
                     arrowprops={"arrowstyle": "-|>", "color": C.ink, "lw": 1.2})  # fmt: skip
    axes[1].annotate("", (CUSTOMERS + 0.4, datetime.date(2025, 1, 25)), (0.6, datetime.date(2025, 1, 25)),
                     zorder=5, arrowprops={"arrowstyle": "-|>", "color": C.ink, "lw": 1.2})  # fmt: skip
    low, high = datetime.date(2022, 12, 1), datetime.date(2026, 2, 1)
    axes[0].set_ylim(low, high)
    axes[0].set_yticks([datetime.date(y, 1, 1) for y in (2023, 2024, 2025, 2026)], [2023, 2024, 2025, 2026])
    fig.tight_layout()
    save(fig, __file__, "plane")


def pages():
    """The total number of pages of each plan, read from the note in the order of the text."""
    plans = re.findall(r"QUERY PLAN\n-+\n(.*?)```", NOTE.read_text(), re.DOTALL)
    totals = []
    for plan in plans:
        line = re.search(r"Buffers: shared (.*)", plan)[1]
        totals.append(sum(int(n) for n in re.findall(r"(?:hit|read)=(\d+)", line)))
    good_year, bad_year, _, bad_status, good_status, *_ = totals
    bad_newest, good_newest = totals[8], totals[9]
    rows = [
        ("Alice's orders of 2025", good_year, bad_year),
        ("cancelled orders\nsince January 2025", good_status, bad_status),
        ("the library's\nnewest twenty", good_newest, bad_newest),
    ]
    fig, ax = plt.subplots(figsize=(8, 2.9))
    for row, (_, good, bad) in enumerate(rows):
        ax.plot([good, bad], [-row, -row], color=C.light, lw=3, zorder=1)
        ax.plot(good, -row, "o", color=C.blue, ms=10, zorder=2)
        ax.plot(bad, -row, "o", color=C.orange, ms=10, zorder=2)
        ax.text(good / 1.25, -row, f"{good:,}", ha="right", va="center")
        ax.text(bad * 1.25, -row, f"{bad:,}", ha="left", va="center")
    ax.text(rows[0][1], 0.42, "the right index", color=C.blue, ha="center", fontsize=10)
    ax.text(rows[0][2], 0.42, "the other index", color=C.orange, ha="center", fontsize=10)
    ax.set(xscale="log", xlim=(2, 12000), ylim=(-2.5, 0.75), xlabel="pages read")
    ax.set_xticks([10, 100, 1000, 10000], ["10", "100", "1,000", "10,000"])
    ax.minorticks_off()
    ax.set_yticks([0, -1, -2], [row[0] for row in rows], color=C.ink)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.set_title("What the right index saves")
    save(fig, __file__, "pages")


if __name__ == "__main__":
    use_style()
    plane()
    pages()
