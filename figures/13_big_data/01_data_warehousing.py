"""Figures for the note on data warehousing."""

import re
import sys
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, plt, save, tint, use_style

NOTE = (ROOT / "notes/13_big_data/01_data_warehousing.md").read_text()


def past():
    rows = re.findall(r"^ (\d{4}) \| under 30 euros \| +(\d+)$", NOTE, re.MULTILINE)
    before, after = ([int(value) / 1e6 for _, value in part] for part in (rows[:3], rows[3:6]))
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    x = np.arange(3)
    for shift, values, color, label in (
        (-0.2, before, C.blue, "printed on 31 December"),
        (0.2, after, C.red, "printed in January, after the price rise"),
    ):
        ax.bar(x + shift, values, 0.37, color=color, label=label)
        for place, value in zip(x + shift, values):
            ax.text(place, value + 0.12, f"{value:.2f}", ha="center", fontsize=10)
    ax.set_xticks(x, [year for year, _ in rows[:3]])
    ax.grid(axis="x", visible=False)
    ax.set(ylim=(0, 9), ylabel="million euros")
    ax.set_title("Turnover with books under 30 euros", pad=30)
    ax.legend(loc="lower left", bbox_to_anchor=(-0.02, 0.98), ncols=2, columnspacing=1.5)
    save(fig, __file__, "past")


def versions():
    rows = re.findall(
        r"^ +(\d+) \| Gardening Handbook in Depth \| +(\d+) \| ([^|]+?) +\| \[(.{10}),(.{10})?\)",
        NOTE,
        re.MULTILINE,
    )
    sales = re.findall(r"^ (\d{4}-\d\d-\d\d) \| +(\d+) \| +(\d+) \| [^|]+$", NOTE, re.MULTILINE)
    start, turn, end = date(2025, 12, 12), date(2026, 1, 1), date(2026, 1, 12)
    at = {}
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for (key, cents, group, first, _), color, left, right in zip(
        rows, (C.blue, C.orange), (start, turn), (turn, end), strict=True
    ):
        a, b = left.toordinal(), right.toordinal()
        at[key] = color
        text = f"product_key {key}\n{int(cents) / 100:.2f} euros, {group}"
        box(ax, a + 0.06, 0, b - a - 0.12, 9, text, color)
        ax.text(a + 0.2, -1.4, f"valid from {first}", fontsize=9, color=C.gray, va="center")
    for number, (day, order, key) in enumerate(sorted(sales, key=lambda row: row[1])):
        x = date.fromisoformat(day).toordinal() + 0.5
        x += {"2025-12-20": (-2.5, 2.5)}.get(day, (1.6, 1.6))[number % 2]
        box(ax, x - 2.3, 18, 4.6, 6.5, f"order {order}\n{day}", at[key], size=9, fill="white")
        arrow(ax, (x, 18), (x, 9.2), color=at[key])
    ax.text(start.toordinal(), 26.8, "fact_sales", fontsize=11, weight="bold", va="center")
    ax.text(start.toordinal(), 11.2, "dim_product", fontsize=11, weight="bold", va="center")
    ax.axvline(turn.toordinal(), ymin=0.02, ymax=0.93, color=C.gray, lw=1, ls=":")
    ax.text(turn.toordinal(), 27, "New Year's Day: prices rise", ha="center", fontsize=9.5, color=C.gray)
    ax.set(xlim=(start.toordinal(), end.toordinal() + 0.2), ylim=(-2.5, 28))
    ax.axis("off")
    save(fig, __file__, "versions")


def layouts():
    names = ("the shop's tables", "the star")
    rows = [
        [float(v) for v in re.search(rf"^{name} +([\d.]+) +([\d.]+)$", NOTE, re.MULTILINE).groups()]
        for name in names
    ]
    fig, ax = plt.subplots(figsize=(8, 2.9))
    labels, values = [], []
    for column, how in enumerate(("by rows", "by columns")):
        for name, row in zip(names, rows):
            labels.append(f"{name}, {how}")
            values.append(row[column])
    y = np.arange(4)[::-1]
    ax.barh(y, values, 0.62, color=[tint(C.blue, 0.45), C.blue, tint(C.orange, 0.5), C.orange])
    for place, value in zip(y, values):
        ax.text(value + 2, place, f"{value:g} MB", va="center", fontsize=10)
    ax.set_yticks(y, labels)
    ax.tick_params(axis="y", length=0, labelcolor=C.ink)
    ax.grid(axis="y", visible=False)
    ax.set(xlim=(0, 165), xlabel="megabytes read for the same report")
    save(fig, __file__, "layouts")


if __name__ == "__main__":
    use_style()
    past()
    versions()
    layouts()
