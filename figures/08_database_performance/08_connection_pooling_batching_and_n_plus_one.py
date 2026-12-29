"""Figures for the note on pools, batches and round trips."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = (ROOT / "notes/08_database_performance/08_connection_pooling_batching_and_n_plus_one.md").read_text()


def trips():
    rows = re.findall(r"^(\w+) +(\d+) +([\d.]+) ms +([\d.]+) ms +([\d.]+) ms$", NOTE, re.MULTILINE)
    r = np.linspace(0, 11, 100)
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    labels = {
        "one_by_one": (C.blue, "one by one: 101 round trips", (6.6, 820), "right"),
        "two_queries": (C.orange, "two queries, or one join", (11, 60), "right"),
    }
    for name, n, near, one, ten in rows:
        if name not in labels:
            continue
        color, text, place, side = labels[name]
        ax.plot(r, int(n) * r + float(near), color=color, lw=1.6)
        ax.plot([0, 1, 10], [float(near), float(one), float(ten)], "o", color=color)
        ax.text(*place, text, ha=side, color=C.ink)
    ax.text(6.2, 480, "line: $n\\cdot r+w$\npoints: measured", ha="left", fontsize=10, color=C.gray)
    ax.set(
        xlim=(-0.2, 11.2),
        ylim=(-30, 1200),
        xlabel="round trip $r$ to the database, ms",
        ylabel="time for the page, ms",
    )
    ax.set_yticks([0, 250, 500, 750, 1000], ["0", "250", "500", "750", "1,000"])
    ax.set_title("The distance counts once for each query")
    save(fig, __file__, "trips")


def batches():
    rows = re.findall(r"^(\d+) per statement +(\d+) +([\d.]+)$", NOTE, re.MULTILINE)
    size, _, seconds = np.array(rows, dtype=float).T
    copy = float(re.search(r"^COPY +\d+ +([\d.]+)$", NOTE, re.MULTILINE)[1])
    total = size[-1]
    per_row = seconds[3] / total
    per_trip = seconds[0] / total - per_row
    b = np.logspace(0, np.log10(total), 100)
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    ax.plot(b, total / b * per_trip + total * per_row, color=C.blue, lw=1.6)
    ax.plot(size, seconds, "o", color=C.blue)
    ax.axhline(copy, color=C.orange, lw=1.6)
    ax.text(total, copy * 1.2, "COPY", ha="right", color=C.ink)
    ax.text(
        16, 1.0, "journeys dominate:\nten times the batch,\na tenth of the time", color=C.ink, fontsize=10
    )
    ax.text(total, 0.115, "the rows themselves", ha="right", color=C.ink, fontsize=10)
    ax.set(
        xscale="log",
        yscale="log",
        ylim=(0.005, 12),
        xlabel="rows in one INSERT",
        ylabel="seconds for 5,000 rows",
    )
    ax.set_xticks([1, 10, 100, 1000, 5000], ["1", "10", "100", "1,000", "5,000"])
    ax.set_yticks([0.01, 0.1, 1, 10], ["0.01", "0.1", "1", "10"])
    ax.minorticks_off()
    ax.set_title("Batches, at 1 ms for a round trip")
    save(fig, __file__, "batches")


def pool():
    rows = re.findall(r"^ +(\d+) +([\d,]+) +([\d.]+) ms +(\d+)$", NOTE, re.MULTILINE)
    n = np.array([int(row[0]) for row in rows])
    speed = np.array([int(row[1].replace(",", "")) for row in rows])
    latency = np.array([float(row[2]) for row in rows])
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.4))
    left.plot(n, speed, "o-", color=C.blue)
    left.set(ylim=(0, max(speed) * 1.15), xlabel="connections")
    left.set_yticks(range(0, 7000, 2000), [f"{v:,}" for v in range(0, 7000, 2000)])
    left.set_title("Sales per second")
    right.plot(n, latency, "o-", color=C.orange)
    right.set(ylim=(0, max(latency) * 1.15), xlabel="connections")
    right.set_title("Time of one sale, ms")
    for ax in (left, right):
        ax.set_xticks([1, 8, 16, 32, 64, 90])
    fig.tight_layout(w_pad=3)
    save(fig, __file__, "pool")


if __name__ == "__main__":
    use_style()
    trips()
    batches()
    pool()
