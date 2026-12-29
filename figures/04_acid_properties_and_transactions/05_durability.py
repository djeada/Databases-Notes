"""Figures for the note on durability."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/04_acid_properties_and_transactions/05_durability.md"


def group():
    """Commits per second with a trip to the disk for every group of commits."""
    text = NOTE.read_text()
    rows = re.findall(r"^on +(\d+) +([\d.]+) +([\d,]+)$", text, re.MULTILINE)
    clients, share, speed = np.array([[float(v.replace(",", "")) for v in row] for row in rows]).T
    trips = speed / share
    fig, ax = plt.subplots(figsize=(7.4, 4))
    x = np.arange(len(clients))
    ax.bar(x, speed, 0.62, color=C.blue, label="commits per second")
    ax.bar(x, trips, 0.62, color=C.orange, label="trips to the disk per second")
    for i in x:
        ax.text(i, speed[i] + 350, f"{share[i]:.0f} per trip", ha="center", fontsize=9, color=C.ink)
    ax.set_xticks(x, [f"{c:.0f}" for c in clients])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
    ax.grid(axis="x", visible=False)
    ax.set(xlabel="connections that commit at the same time")
    ax.set_title("Many commits share one trip to the disk")
    ax.legend(loc="upper left")
    save(fig, __file__, "group")


def lost():
    """The milliseconds of confirmed orders that each of the crashes took away."""
    line = re.search(r"^off +(\d+) +([\d,]+) +([\d,]+)   ([\d ]+)$", NOTE.read_text(), re.MULTILINE)
    windows = np.sort([float(v) for v in line[4].split()])
    fig, ax = plt.subplots(figsize=(7.8, 3.7))
    y = np.arange(len(windows))
    ax.barh(y, windows, 0.7, color=C.red)
    mean = windows.mean()
    for value, text in ((mean, f"average\n{mean:.0f} ms"), (600, "guaranteed limit\n600 ms")):
        ax.axvline(value, color=C.ink, lw=1.2, ls="--")
        ax.text(
            value - 8 if value > 500 else value + 8,
            1.2,
            text,
            fontsize=9.5,
            ha="right" if value > 500 else "left",
        )
    ax.set_yticks([])
    ax.grid(axis="y", visible=False)
    ax.set(
        xlim=(0, 625),
        ylabel="20 crashes, sorted",
        xlabel="confirmed orders of the last ... milliseconds are gone",
    )
    ax.set_title("synchronous_commit = off: what a crash takes away")
    save(fig, __file__, "lost")


if __name__ == "__main__":
    use_style()
    group()
    lost()
