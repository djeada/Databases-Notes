"""Figures for the note on lock modes: what InnoDB locks, and how long a line in front of a row gets."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, box, canvas, plt, save, use_style

NOTE = ROOT / "notes/07_concurrency_control/01_shared_vs_exclusive_locks.md"


def footprint():
    fig, ax = canvas(8.8, 3.7, x=(0, 118), y=(-3, 45))
    entries = ["order 101\n10 January", "order 102\n12 January", "order 103\n12 January"]
    lanes = [
        ("MySQL\nno index on the date", {0, 1, 2, 3, 4, 5, 6}),
        ("MySQL\nindex on the date", {0, 1, 2}),
        ("PostgreSQL\nwith or without index", {1}),
    ]
    for row, (name, locked) in enumerate(lanes):
        y = 28 - 14 * row
        ax.text(27, y + 4.5, name, ha="right", va="center", fontsize=10.5, color=C.ink)
        x = 30
        for place in range(7):
            is_gap = place % 2 == 0
            color = C.red if place in locked else C.light
            if is_gap:
                ax.fill_between([x, x + 7], y + 3.2, y + 5.8, color=color, alpha=0.75, lw=0, zorder=1)
                x += 7
            else:
                fill = "#fbdada" if place in locked else "white"
                edge = C.red if place in locked else "#b5b5b5"
                box(ax, x, y, 20, 9, entries[place // 2], edge, size=9.5, fill=fill)
                x += 20
    ax.text(33.5, 40.5, "gap", ha="center", fontsize=9, color=C.gray)
    ax.text(114.5, 40.5, "gap", ha="center", fontsize=9, color=C.gray)
    ax.text(
        74,
        43,
        "UPDATE orders SET status = 'cancelled' WHERE order_date = '2025-01-10'",
        ha="center",
        fontsize=9.5,
        family="monospace",
        color=C.ink,
    )
    ax.text(74, -2.5, "red: locked for everybody else", ha="center", fontsize=9.5, color=C.red)
    save(fig, __file__, "footprint")


def queue():
    rows = re.findall(r"^ +(\d+) +(\d+)% +([\d.]+) +([\d.]+)$", NOTE.read_text(), re.MULTILINE)
    rate, use, wait, _ = np.array(rows, dtype=float).T
    hold = np.mean(use / 100 / rate)
    fig, ax = plt.subplots(figsize=(7.4, 4))
    x = np.linspace(0, 0.985 / hold, 400)
    ax.plot(x, 1000 * x * hold * hold / (2 * (1 - x * hold)), color=C.blue)
    ax.plot(rate, wait, "o", color=C.orange, zorder=5)
    limit = 1 / hold
    ax.axvline(limit, color=C.red, lw=1.2, ls="--")
    ax.text(
        limit + 2,
        30,
        f"more than {limit:.0f}\nper second\ncannot be served",
        color=C.ink,
        fontsize=9.5,
        va="center",
    )
    ax.text(rate[1], wait[1] + 2.5, "measured", color=C.ink, ha="center", fontsize=10)
    ax.text(rate[-1] - 13, 27, "formula", color=C.ink, ha="right", fontsize=10)
    top = max(45, 1.1 * wait.max())
    ax.set(xlim=(0, limit * 1.24), ylim=(0, top), xlabel="customers per second who want the same row")
    ax.set_title("Average time in line for the lock (ms)")
    save(fig, __file__, "queue")


if __name__ == "__main__":
    use_style()
    footprint()
    queue()
