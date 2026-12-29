"""Figures for the note on query optimization."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/08_database_performance/01_query_optimization_techniques.md"
PAGES = {  # how the statements begin in the two tables of the note
    "account page": ["SELECT order_id, order_date"],
    "dashboard": ["SELECT count(*)"],
    "report": ["SELECT p.title, sum"],
    "order lines": ["SELECT i.line_number"],
    "product page": ["SELECT title, price"],
}


def totals():
    """Two dictionaries with the total milliseconds of each page, before and after."""
    line = r"^ +\d+ \| +[\d.]+ \| +(\d+) \| +[\d.]+ \| +\d+ \| (.*)$"
    rows = re.findall(line, NOTE.read_text(), re.MULTILINE)
    assert len(rows) == 10
    return [
        {
            name: next(int(ms) for ms, query in part if query.startswith(tuple(starts)))
            for name, starts in PAGES.items()
        }
        for part in (rows[:5], rows[5:])
    ]


def gain(before):
    total = sum(before.values())
    k = np.logspace(0, 3, 200)
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    for name, color, lift in (
        ("account page", C.blue, 0.12),
        ("dashboard", C.orange, 0.13),
        ("report", C.aqua, -0.24),
    ):
        s = before[name] / total
        faster = 1 / (1 - s + s / k)
        ax.plot(k, faster, color=color)
        ax.text(1000, faster[-1] + lift, f"{name}, {s:.0%} of the time", ha="right", color=C.ink, fontsize=10)
    ax.set(
        xscale="log", xlim=(1, 1050), ylim=(0.6, 5.4), xlabel="this statement alone becomes ... times faster"
    )
    ax.set_xticks([1, 10, 100, 1000], ["1", "10", "100", "1,000"])
    ax.set_ylabel("everything becomes ... times faster")
    ax.set_title("The share of a statement limits the gain")
    save(fig, __file__, "gain")


def before_after(before, after):
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    y = np.arange(len(PAGES))[::-1]
    ax.barh(y + 0.19, before.values(), 0.36, color=C.blue, label="before")
    ax.barh(y - 0.19, after.values(), 0.36, color=C.orange, label="with the index and the range of dates")
    for level, old, new in zip(y, before.values(), after.values()):
        ax.text(old + 60, level + 0.19, f"{old:,}", va="center", fontsize=9, color=C.ink)
        ax.text(new + 60, level - 0.19, f"{new:,}", va="center", fontsize=9, color=C.ink)
    ax.set_yticks(y, PAGES)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.set(xlim=(0, max(before.values()) * 1.12), xlabel="milliseconds of the server in one busy minute")
    ax.set_xticks(range(0, 6000, 1000), [f"{ms:,}" for ms in range(0, 6000, 1000)])
    ax.legend(loc="lower right")
    ax.set_title("Where the time goes")
    save(fig, __file__, "before_after")


if __name__ == "__main__":
    use_style()
    old, new = totals()
    gain(old)
    before_after(old, new)
