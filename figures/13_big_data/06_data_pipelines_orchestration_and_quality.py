"""Figures for the note on data pipelines."""

import csv
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, tint, use_style
from run_examples import big_shop


def watermark():
    fig, ax = plt.subplots(figsize=(9.2, 3.5))
    lanes = {
        "A": [
            (4, 22, "writes 999998\nwith its time", "work"),
            (22, 52, "looks for the tape", "idle"),
            (52, 63, "COMMIT", "commit"),
        ],
        "B": [(17, 34, "writes 999999\nand commits", "work")],
        "the job": [
            (38, 50, "first run\nsees only B", "work"),
            (76, 92, "second run\nmisses 999998", "work"),
        ],
    }
    sessions(ax, lanes, 100)
    ax.plot([26, 26], [-2.33, 0.5], color=C.red, lw=1.4, ls="--", zorder=1)
    ax.text(26.6, 0.5, "watermark = time of 999999", fontsize=9, color=C.red, va="center")
    ax.annotate("", (100, -2.42), (26, -2.42), arrowprops={"arrowstyle": "-|>", "color": C.green, "lw": 1.4})
    ax.text(
        60, -2.5, "the second run looks only at these times", fontsize=9, color=C.green, ha="center", va="top"
    )
    ax.plot([13, 13], [-0.29, -2.33], color=C.blue, lw=1.2, ls=":", zorder=1)
    ax.text(12.4, -1.62, "time of\n999998", fontsize=9, color=C.blue, ha="right", va="center")
    save(fig, __file__, "watermark")


def band():
    with open(big_shop() / "orders.csv", newline="") as file:
        count = Counter(row["order_date"] for row in csv.DictReader(file))
    days = [date(2025, 1, 1) + timedelta(n) for n in range(365)]
    orders = {date.fromisoformat(day): number for day, number in count.items()}
    values = np.array([orders[day] for day in days])
    usual = np.array([np.mean([orders[day - timedelta(7 * n)] for n in range(1, 5)]) for day in days])
    wrong = np.abs(values - usual) > 0.3 * usual
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.fill_between(
        days, 0.7 * usual, 1.3 * usual, color=tint(C.gray, 0.22), lw=0, label="allowed: 30% around the usual"
    )
    ax.plot(days, values, ".", color=C.blue, ms=4.5, label="a day")
    chosen = [day for day, alarm in zip(days, wrong) if alarm]
    ax.plot(chosen, values[wrong], "o", color=C.red, ms=5, label=f"false alarm ({wrong.sum()})")
    months = [date(2025, month, 1) for month in range(1, 13)]
    ax.set_xticks(months, [f"{month:%b}" for month in months], ha="left")
    ax.set(ylim=(0, 2900), xlim=(date(2024, 12, 28), date(2026, 1, 3)))
    ax.set_yticks([0, 1000, 2000], ["0", "1,000", "2,000"])
    ax.set_title("Orders per day in 2025", pad=28)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 0.97), ncols=3, handletextpad=0.4)
    save(fig, __file__, "band")


if __name__ == "__main__":
    use_style()
    watermark()
    band()
