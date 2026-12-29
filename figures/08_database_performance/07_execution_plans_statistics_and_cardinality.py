"""Figures for the note on plans, statistics and cardinality."""

import csv
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style
from run_examples import big_shop

NOTE = ROOT / "notes/08_database_performance/07_execution_plans_statistics_and_cardinality.md"


def share():
    every, still_open = Counter(), Counter()
    with open(big_shop() / "orders.csv", newline="") as file:
        for row in csv.DictReader(file):
            if row["order_date"] >= "2025-12-01":
                day = int(row["order_date"][-2:])
                every[day] += 1
                still_open[day] += row["status"] == "open"
    days = np.arange(1, 32)
    fig, ax = plt.subplots(figsize=(8, 3.9))
    total = np.array([every[d] for d in days])
    ax.bar(days, total, 0.75, color=C.light, label="all orders of the day")
    ax.bar(days, [still_open[d] for d in days], 0.75, color=C.blue, label="still open")
    ax.step(
        [0.5, *(days + 0.5)],
        [0.014966 * total[0], *(0.014966 * total)],
        color=C.orange,
        lw=2,
        label="open as the planner sees it, 1.5% of each day",
    )
    ax.set(xlim=(0.3, 31.7), ylim=(0, 2750), xlabel="December 2025", ylabel="orders")
    ax.set_xticks([1, 5, 10, 15, 20, 25, 31])
    ax.set_yticks([0, 500, 1000, 1500, 2000], ["0", "500", "1,000", "1,500", "2,000"])
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncols=3, fontsize=8.8, columnspacing=1.2, handlelength=1.4)
    ax.set_title("New orders are open, old ones are not")
    save(fig, __file__, "share")


def join():
    rows = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE.read_text(), re.MULTILINE)
    n, loop, _, hashed, _ = np.array(rows, dtype=float).T
    fig, ax = plt.subplots(figsize=(7.4, 4.1))
    ax.plot(n, loop, "o-", color=C.blue, ms=5)
    ax.plot(n, hashed, "o-", color=C.orange, ms=5)
    ax.text(5000, 5000, "nested loop", ha="right", fontsize=11, color=C.ink)
    ax.text(20000, 1000, "hash join", ha="right", fontsize=11, color=C.ink)
    for x, text, side in ((103, "expected:\n103 rows", "right"), (5993, "in truth:\n5,993 rows", "right")):
        ax.axvline(x, color=C.gray, lw=1.2, ls="--", zorder=1)
        ax.text(x * 0.92, 8600, text, ha=side, va="top", fontsize=9.5, color=C.gray)
    ax.set(xscale="log", ylim=(0, 9000), xlim=(27, 23000), xlabel="orders that need a customer's name")
    ax.set_xticks([30, 100, 300, 1000, 3000, 10000], ["30", "100", "300", "1,000", "3,000", "10,000"])
    ax.minorticks_off()
    ax.set_yticks([0, 2000, 4000, 6000, 8000], ["0", "2,000", "4,000", "6,000", "8,000"])
    ax.set_ylabel("cost of the join")
    ax.set_title("Below 300 rows one method wins, above it the other")
    save(fig, __file__, "join")


if __name__ == "__main__":
    use_style()
    share()
    join()
