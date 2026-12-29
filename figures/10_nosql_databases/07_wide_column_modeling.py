"""Figures for the note on wide-column modeling."""

import csv
import datetime
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, mpl, plt, save, tint, use_style
from run_examples import big_shop

NOTE = (ROOT / "notes/10_nosql_databases/07_wide_column_modeling.md").read_text()
BOOK, VIEWS_PER_ORDER = "1090", 100


def layout():
    fig, ax = canvas(8.8, 3.9, (0, 100), (0, 46))
    rows = {
        "Alice, 1": ["2025-06-22  769903", "2025-01-10  606432", "2024-09-19  481985", "…"],
        "Bob, 2": ["newest order", "older order", "…"],
        "Carol, 3": ["newest order", "older order", "…"],
    }
    places = {"Alice, 1": (36.5, 0), "Bob, 2": (69, 1), "Carol, 3": (4, 2)}
    for x, name in ((2, "server 1"), (34.5, "server 2"), (67, "server 3")):
        box(ax, x, 1, 31, 33, "", C.gray, fill="#fafafa")
        ax.text(x + 15.5, 2.6, name, ha="center", fontsize=10, color=C.gray)
    for name, (x, _) in places.items():
        mine = name.startswith("Alice")
        color = C.blue if mine else C.gray
        ax.text(x + 0.5, 31, f"partition: {name}", fontsize=10, weight="bold", color=C.ink, va="center")
        for number, text in enumerate(rows[name]):
            fill = tint(C.orange, 0.3) if mine and number < 2 else tint(color, 0.08)
            box(
                ax,
                x,
                24.6 - 5.4 * number,
                27,
                4.4,
                text,
                C.orange if mine and number < 2 else color,
                9.5,
                fill=fill,
            )
    ax.text(50, 44, "… WHERE customer_id = 1 LIMIT 2", ha="center", va="center", fontsize=11, color=C.ink)
    arrow(ax, (50, 42), (50, 34.4), "hash of 1 → server 2", C.orange, (12, 0.2), 10)
    ax.annotate(
        "",
        (35.5, 8.6),
        (35.5, 28.5),
        arrowprops={"arrowstyle": "-|>", "color": C.blue, "lw": 1.3, "shrinkA": 0, "shrinkB": 0},
    )
    save(fig, __file__, "layout")


def growth():
    size, rows = re.search(r"Partition: '1090'.*size: ([\d.]+) MiB, rows: (\d+)", NOTE).groups()
    per_row = float(size) * 2**20 / int(rows)
    shop = big_shop()
    with open(shop / "orders.csv", newline="") as file:
        dates = {row["order_id"]: row["order_date"] for row in csv.DictReader(file)}
    first = datetime.date(2023, 1, 1)
    days = np.zeros(1096)
    with open(shop / "order_items.csv", newline="") as file:
        for row in csv.DictReader(file):
            if row["product_id"] == BOOK:
                days[(datetime.date.fromisoformat(dates[row["order_id"]]) - first).days] += 1
    megabytes = days * VIEWS_PER_ORDER * per_row / 1e6
    calendar = [first + datetime.timedelta(day) for day in range(1096)]
    bucket, total = [], 0
    for day, amount in zip(calendar, megabytes):
        total = amount if day.day == 1 else total + amount
        bucket.append(total)
    fig, ax = plt.subplots(figsize=(7.8, 4))
    ax.plot(calendar, np.cumsum(megabytes), color=C.red)
    ax.fill_between(calendar, bucket, color=tint(C.blue, 0.35))
    ax.plot(calendar, bucket, color=C.blue, lw=1.4)
    ax.axhline(100, color=C.gray, ls="--", lw=1.2)
    ax.text(calendar[8], 108, "rule of thumb: 100 MB", fontsize=9.5, color=C.gray)
    ax.text(calendar[690], 400, "PRIMARY KEY ((product_id), …)", fontsize=10, color=C.red, ha="right")
    ax.text(calendar[1080], 43, "((product_id, month), …)", fontsize=10, color=C.blue, ha="right")
    ax.set(ylabel="MB in one partition", ylim=(0, 560), xlim=(calendar[0], calendar[-1]))
    ax.xaxis.set_major_locator(mpl.dates.YearLocator())
    ax.xaxis.set_major_formatter(mpl.dates.DateFormatter("%Y"))
    ax.set_title("Views of the bestseller: the partition that is being written")
    save(fig, __file__, "growth")
    print(
        f"{per_row:.1f} bytes per row, {sum(megabytes):.0f} MB in all, {max(bucket):.1f} MB in the largest month"
    )


if __name__ == "__main__":
    use_style()
    layout()
    growth()
