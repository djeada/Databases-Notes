"""Figures for the note on double booking."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, use_style

NOTE = ROOT / "notes/07_concurrency_control/04_double_booking_problem.md"


def race():
    fig, ax = plt.subplots(figsize=(8.6, 2.6))
    alice = [
        (2, 17, "SELECT\nstock is 1", "work"),
        (17, 40, "program calculates", "idle"),
        (40, 56, "UPDATE\nstock = 0", "work"),
        (56, 68, "COMMIT", "commit"),
    ]
    bob = [
        (9, 24, "SELECT\nstock is 1", "work"),
        (24, 47, "program calculates", "idle"),
        (47, 68, "waits for the lock", "wait"),
        (68, 84, "UPDATE\nstock = 0", "work"),
        (84, 96, "COMMIT", "commit"),
    ]
    sessions(ax, {"Alice": alice, "Bob": bob}, 100, [(68, "Alice's lock is released")])
    save(fig, __file__, "race")


def gap():
    fig, ax = plt.subplots(figsize=(7.4, 4.2))
    w = np.logspace(-3, 3, 300)
    for rate, color, label, x in (
        (20, C.violet, "20 customers\nper second", 0.024),
        (1, C.orange, "one per\nsecond", 0.48),
        (1 / 30, C.blue, "one in\n30 seconds", 14.5),
    ):
        ax.plot(w, 1 - np.exp(-rate * w), color=color)
        ax.text(x * 0.88, 0.42, label, color=C.ink, ha="right", va="center", fontsize=10)
    for rate, x in ((20, 0.05), (1 / 30, 0.05), (1 / 30, 60)):
        ax.plot(x, 1 - np.exp(-rate * x), "o", color=C.ink, zorder=5, ms=6)
    for x, text in ((0.05, "50 ms in the program"), (60, "a minute for the card")):
        ax.axvline(x, color=C.gray, lw=1, ls=":", zorder=1)
        ax.text(x, 1.035, text, fontsize=9, color=C.gray, ha="center")
    ax.set(
        xscale="log", ylim=(0, 1.02), xlim=(1e-3, 1e3), xlabel="time between reading and writing (seconds)"
    )
    ax.set_xticks([1e-3, 1e-2, 1e-1, 1, 10, 100, 1000], ["0.001", "0.01", "0.1", "1", "10", "100", "1,000"])
    ax.set_title("Chance that another customer reads the old stock", pad=22)
    save(fig, __file__, "gap")


def methods():
    rows = re.findall(r"^(\w+) +(\d+) +(\d+) +(\d+) +([\d.]+)$", NOTE.read_text(), re.MULTILINE)
    names = [row[0] for row in rows]
    sold, tries = ([int(row[i]) for row in rows] for i in (1, 3))
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.1), sharey=True)
    y = np.arange(len(rows))[::-1]
    left.barh(y, sold, 0.6, color=[C.red if s > 100 else C.blue for s in sold])
    left.axvline(100, color=C.ink, lw=1.2, ls="--")
    left.text(103, y[-1] - 0.02, "copies in stock", fontsize=9, va="center")
    left.set_yticks(y, names)
    left.set_title("Orders confirmed")
    right.barh(y, tries, 0.6, color=C.blue)
    right.set_title("Attempts of 200 customers")
    for ax, values in ((left, sold), (right, tries)):
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlim(0, max(values) * 1.18)
        for level, value in zip(y, values):
            if ax is right or value > 100:
                ax.text(value + max(values) * 0.015, level, f"{value:,}", va="center", fontsize=9)
    fig.tight_layout()
    save(fig, __file__, "methods")


if __name__ == "__main__":
    use_style()
    race()
    gap()
    methods()
