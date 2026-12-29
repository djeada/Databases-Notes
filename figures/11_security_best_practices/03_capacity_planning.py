"""Figures for the note on capacity planning."""

import datetime
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = (ROOT / "notes/11_security_best_practices/03_capacity_planning.md").read_text()
FIRST = datetime.date(2023, 1, 1)
YEARS = [datetime.date(year, 1, 1) for year in range(2023, 2030)]


def models(last):
    days = np.arange((last - FIRST).days)
    dates = [FIRST + datetime.timedelta(int(day)) for day in days]
    season = np.array([date.month == 12 and date.day <= 23 for date in dates])
    a, b, c = map(
        float, re.search(r"^same number: +(\S+) \+ (\S+) \* day, and (\S+)", NOTE, re.MULTILINE).groups()
    )
    d, e, f = map(
        float, re.search(r"^same percentage: (\S+) \* (\S+) \^ day, and (\S+)", NOTE, re.MULTILINE).groups()
    )
    return dates, a + b * days + c * season, d * e**days * np.where(season, f, 1)


def monthly(dates, values):
    months = {}
    for date, value in zip(dates, values):
        months.setdefault((date.year, date.month), []).append(value)
    return [datetime.date(*month, 15) for month in months], [np.mean(v) for v in months.values()]


def orders():
    dates, line, curve = models(YEARS[-1])
    table = re.findall(r"^ (202\d) \| ([\d ]+)$", NOTE, re.MULTILINE)
    middle, real = [], []
    for year, numbers in table:
        for month, count in enumerate(numbers.split(), 1):
            start, end = (datetime.date(int(year) + m // 12, m % 12 + 1, 1) for m in (month - 1, month))
            middle.append(datetime.date(int(year), month, 15))
            real.append(int(count) / (end - start).days)
    fig, ax = plt.subplots(figsize=(8, 3.8))
    for values, color, text, at in (
        (curve, C.orange, "same percentage\neach year", (datetime.date(2029, 1, 10), 3650)),
        (line, C.blue, "same number\neach year", (datetime.date(2029, 1, 10), 2300)),
    ):
        ax.plot(*monthly(dates, values), color=color, lw=1.8)
        ax.text(*at, text, color=color, va="center")
    ax.plot(middle, real, "o", color=C.ink, ms=4, zorder=3)
    ax.text(datetime.date(2024, 7, 1), 520, "what happened", color=C.ink, ha="center")
    ax.axvline(YEARS[3], color=C.gray, lw=1, ls=":")
    ax.text(datetime.date(2026, 1, 15), 200, "today", color=C.gray)
    ax.set_xticks(YEARS, [str(day.year) for day in YEARS])
    ax.set_yticks(range(0, 4001, 1000), ["0", "1,000", "2,000", "3,000", "4,000"])
    ax.set(xlim=(YEARS[0], datetime.date(2029, 12, 1)), ylim=(0, 4100), ylabel="orders per day")
    ax.set_title("Two ideas about the growth of the shop")
    save(fig, __file__, "orders")


def disk():
    now, each = map(int, re.search(r"^(\d+) MB now, (\d+) bytes per order", NOTE, re.MULTILINE).groups())
    dates, line, curve = models(datetime.date(2028, 10, 1))
    today = dates.index(YEARS[3])
    fig, ax = plt.subplots(figsize=(8, 3.8))
    past = now + (np.cumsum(line)[:today] - np.sum(line[:today])) * each / 1e6
    ax.plot(dates[:today], past, color=C.ink)
    for values, extra, color, text, at in (
        (line, 100, C.red, "100 bytes more\nper order", (datetime.date(2026, 1, 20), 450)),
        (curve, 0, C.orange, "same percentage", (datetime.date(2028, 10, 20), 585)),
        (line, 0, C.blue, "same number", (datetime.date(2028, 10, 20), 533)),
    ):
        future = now + np.cumsum(values[today:]) * (each + extra) / 1e6
        ax.plot(dates[today:], future, color=color)
        ax.text(*at, text, color=color, va="center")
    for limit, text in ((400, "80 percent"), (500, "full")):
        ax.axhline(limit, color=C.gray, lw=1.2, ls="--")
        ax.text(datetime.date(2023, 1, 20), limit + 8, f"{limit} MB: {text}", color=C.gray)
    ax.set_xticks(YEARS, [str(day.year) for day in YEARS])
    ax.set(xlim=(YEARS[0], datetime.date(2029, 11, 1)), ylim=(0, 640), ylabel="megabytes")
    ax.set_title("Size of the database")
    save(fig, __file__, "disk")


def queue():
    table = {
        name: [
            float(value.strip("%")) for value in re.search(rf"^{name} +(.*)$", NOTE, re.MULTILINE)[1].split()
        ]
        for name in ("busy", "one clerk, times vary", "one clerk, always the same", "four clerks")
    }
    busy = np.linspace(0, 0.965, 300)
    fig, ax = plt.subplots(figsize=(7.4, 4))
    ax.plot(100 * busy, 1 / (1 - busy), color=C.gray, lw=1.6)
    for name, color, at in (
        ("one clerk, times vary", C.red, (72, 9.5)),
        ("one clerk, always the same", C.orange, (58, 5.2)),
        ("four clerks", C.blue, (88, 0.85)),
    ):
        ax.plot(table["busy"], table[name], "o-" if color != C.red else "o", color=color)
        ax.text(*at, name, color=color, ha="center", va="center")
    ax.text(83, 15.5, r"$1/(1-U)$", color=C.gray, ha="center", fontsize=13)
    ax.axvline(100, color=C.ink, lw=1.4)
    ax.text(101, 11, "the wall", rotation=90, va="center", color=C.ink)
    ax.set(xlim=(0, 105), ylim=(0, 23), ylabel="time in the shop, in units of $S$")
    ax.set_xticks(range(0, 101, 20), [f"{x}%" for x in range(0, 101, 20)])
    ax.set_xlabel("how busy the clerks are")
    ax.set_title("Waiting grows long before the counter is full")
    save(fig, __file__, "queue")


if __name__ == "__main__":
    use_style()
    orders()
    disk()
    queue()
