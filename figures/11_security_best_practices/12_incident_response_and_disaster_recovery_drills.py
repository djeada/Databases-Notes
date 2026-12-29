"""Figures for the note on drills."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

PHASES = [
    ("notice", 7),
    ("decide", 15),
    ("restore", 54),
    ("check", 10),
    ("switch\nover", 5),
]  # as in the note


def clock():
    """The minutes of the example, with the part of the machine in another color."""
    total = sum(minutes for _, minutes in PHASES)
    fig, ax = canvas(9.4, 2.5, x=(-3, 97), y=(0, 26))
    left = 0
    for name, minutes in PHASES:
        color = C.blue if name == "restore" else C.orange
        ax.add_patch(
            plt.Rectangle((left, 9), minutes, 7, facecolor=tint(color, 0.35), edgecolor=color, lw=1.2)
        )
        ax.text(left + minutes / 2, 17.2, name, ha="center", va="bottom", fontsize=9.5, color=C.ink)
        ax.text(left + minutes / 2, 12.5, str(minutes), ha="center", va="center", fontsize=9.5, color=C.ink)
        left += minutes
    for minute, text in ((0, "10:02"), (total, "11:33")):
        ax.plot([minute, minute], [6.5, 9], color=C.gray, lw=1.2)
        ax.text(minute, 2.7, text, ha="center", fontsize=9.5, color=C.ink)
    ax.plot([60, 60], [6, 19], color=C.red, lw=1.6, ls="--")
    ax.text(60, 20.3, "promised", ha="center", fontsize=9.5, color=C.red)
    ax.text(60, 2.7, "11:02", ha="center", fontsize=9.5, color=C.ink)
    save(fig, __file__, "clock")


def proof():
    """The failure rate that a series of successful drills cannot rule out."""
    drills = np.logspace(0, 3, 400)
    rate = 1 - 0.05 ** (1 / drills)
    fig, ax = plt.subplots(figsize=(7, 3.9))
    ax.plot(drills, 100 * rate, color=C.blue)
    ax.fill_between(drills, 100 * rate, 0.1, color=tint(C.blue), lw=0)
    for number, text in (
        (1, "one drill"),
        (12, "a year of monthly drills"),
        (365, "a year of nightly drills"),
    ):
        value = 100 * (1 - 0.05 ** (1 / number))
        ax.plot(number, value, "o", color=C.orange, ms=8)
        side = "right" if number > 100 else "left"
        shift = (0.86, 0.42) if number > 100 else (1.25, 1.02) if number > 1 else (1.2, 0.33)
        ax.text(
            number * shift[0],
            value * shift[1],
            f"{text}: {value:.2g}%",
            ha=side,
            va="center",
            fontsize=10,
            color=C.ink,
        )
    ax.set(xscale="log", yscale="log", xlim=(0.9, 1000), ylim=(0.1, 130))
    ax.set_xticks([1, 10, 100, 1000], ["1", "10", "100", "1,000"])
    ax.set_yticks([0.1, 1, 10, 100], ["0.1%", "1%", "10%", "100%"])
    ax.set(xlabel="successful drills in a row", ylabel="possible failure rate")
    ax.set_title("What successful drills do not rule out")
    save(fig, __file__, "proof")


if __name__ == "__main__":
    use_style()
    clock()
    proof()
