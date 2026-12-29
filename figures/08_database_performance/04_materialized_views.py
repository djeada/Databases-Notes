"""Figures for the note on materialized views."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = (ROOT / "notes/08_database_performance/04_materialized_views.md").read_text()


def grain():
    pages = {
        name: (int(rows), int(size))
        for name, rows, size in re.findall(r"^ (\w+) +\| +(\d+) \| +(\d+)$", NOTE, re.MULTILINE)
    }
    tables = tuple(pages["orders"][i] + pages["order_items"][i] for i in (0, 1))
    bars = [
        ("day", pages["daily_sales"], C.blue),
        ("month and book", pages["sales_by_month_and_book"], C.blue),
        ("day and book", pages["sales_by_day_and_book"], C.blue),
        ("day and customer", pages["sales_by_day_and_customer"], C.blue),
        ("the tables themselves", tables, C.gray),
    ]
    fig, ax = plt.subplots(figsize=(7.6, 2.9))
    for level, (name, (rows, size), color) in enumerate(reversed(bars)):
        ax.barh(level, size, 0.6, color=color)
        ax.text(size * 1.12, level, f"{size:,} pages, {rows:,} rows", va="center", fontsize=9.5, color=C.ink)
    ax.set_yticks(range(len(bars)), [name for name, *_ in reversed(bars)])
    ax.set(xscale="log", xlim=(1, 600_000))
    ax.set_xticks([1, 10, 100, 1000, 10_000], ["1", "10", "100", "1,000", "10,000"])
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.set_title("Pages to read for a sum over everything")
    save(fig, __file__, "grain")


def age():
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
    for ax, name, title in zip(axes, ("plain", "concurrently"), ("Plain refresh", "Refresh concurrently")):
        line = re.search(rf"^{name} +((?:[\d.]+ +)*[\d.]+)$", NOTE.partition("(a dot:")[2], re.MULTILINE)[1]
        ages = [np.nan if value == "." else float(value) for value in line.split()]
        seconds = np.arange(len(ages)) / 2
        for start in np.flatnonzero(np.isnan(ages)):
            ax.axvspan(seconds[start] - 0.25, seconds[start] + 0.25, color=C.red, alpha=0.25, lw=0)
        ax.plot(seconds, ages, "o-", color=C.blue, ms=4)
        ax.set(xlabel="seconds since the start", xlim=(0, seconds[-1] + 0.1), ylim=(0, 6.4))
        ax.set_title(title)
        for moment in range(0, 10, 4):
            ax.axvline(moment, color=C.gray, lw=1, ls=":")
        gaps = seconds[np.isnan(ages) & (seconds > 4)]
        if gaps.size:
            middle = np.mean(gaps[gaps < 8])
            ax.text(middle, 5.6, "readers\nwait", color=C.red, fontsize=9.5, va="center", ha="center")
    axes[0].set_ylabel("age of the answer, seconds")
    axes[1].text(0.15, 6, "dotted: a refresh begins", color=C.gray, fontsize=9.5, va="center")
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "age")


if __name__ == "__main__":
    use_style()
    grain()
    age()
