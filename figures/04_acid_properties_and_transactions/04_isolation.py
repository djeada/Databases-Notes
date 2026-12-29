"""Figures for the note on isolation: which version each level sees, and how often a report is torn."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/04_acid_properties_and_transactions/04_isolation.md"
RATE = 40


def snapshots():
    """The clerk changes the price from 1500 to 1600. Alice looks before, during and after."""
    fig, ax = plt.subplots(figsize=(8.8, 4.1))
    change, commit, looks = 38, 66, (22, 52, 82)
    for y, start, end, text, color, style in (
        (47, 12, commit, "1500", C.blue, "-"),
        (38, change, commit, "1600, not committed", C.orange, "--"),
        (38, commit, 100, "1600", C.orange, "-"),
    ):
        fill = "white" if style == "--" else tint(color, 0.22)
        ax.add_patch(
            plt.Rectangle((start, y), end - start, 6, facecolor=fill, edgecolor=color, lw=1.3, ls=style)
        )
        ax.text(
            (start + end) / 2 if y < 40 else 30,
            y + 3,
            text,
            ha="center",
            va="center",
            fontsize=9.5,
            color=C.ink,
        )
    ax.text(9, 45.5, "versions\nof the row", ha="right", va="center", fontsize=10, weight="bold", color=C.ink)
    for x, text in ((change, "UPDATE"), (commit, "COMMIT")):
        ax.plot([x, x], [37, 55], color=C.gray, lw=1, ls=":")
        ax.text(x, 56, text, ha="center", fontsize=9, color=C.gray)
    for number, x in enumerate(looks):
        ax.plot([x, x], [2, 36], color=tint(C.gray, 0.4), lw=1.2, zorder=0)
        ax.text(
            x,
            32.5,
            ["first look", "second look", "third look"][number],
            ha="center",
            fontsize=9,
            color=C.gray,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
        )
    for y, level, seen in (
        (23, "READ\nUNCOMMITTED", (1500, 1600, 1600)),
        (13, "READ\nCOMMITTED", (1500, 1500, 1600)),
        (3, "REPEATABLE\nREAD", (1500, 1500, 1500)),
    ):
        ax.text(9, y + 3, level, ha="right", va="center", fontsize=9, color=C.ink)
        for x, price in zip(looks, seen):
            color = C.blue if price == 1500 else C.orange
            early = price == 1600 and x < commit
            ax.add_patch(
                plt.Rectangle(
                    (x - 6, y),
                    12,
                    6,
                    facecolor=C.red if early else tint(color, 0.22),
                    edgecolor=C.red if early else color,
                    lw=1.2,
                    zorder=3,
                )
            )
            ax.text(
                x,
                y + 3,
                price,
                ha="center",
                va="center",
                fontsize=9.5,
                color="white" if early else C.ink,
                zorder=4,
            )
    ax.set(xlim=(-7, 101), ylim=(1, 59))
    ax.axis("off")
    save(fig, __file__, "snapshots")


def report():
    rows = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE.read_text(), re.MULTILINE)
    pause, _, committed, repeatable = np.array(rows, dtype=float).T
    fig, ax = plt.subplots(figsize=(7.2, 3.8))
    x = np.linspace(0, 105, 200)
    ax.plot(x, 100 * (1 - np.exp(-RATE * x / 1000)), color=C.blue)
    ax.plot(pause, committed, "o", color=C.orange, zorder=5)
    ax.plot(pause, repeatable, "s", color=C.green, zorder=5, clip_on=False)
    ax.text(44, 71, "$1-e^{-\\lambda T}$ with 40 orders per second", color=C.ink, fontsize=10)
    ax.text(29, 57, "READ COMMITTED, measured", color=C.ink, fontsize=10)
    ax.text(52, 5, "REPEATABLE READ, measured", color=C.ink, fontsize=10)
    ax.set(xlim=(0, 105), ylim=(0, 104), xlabel="pause between the two queries (ms)")
    ax.set_title("Wrong reports (%)")
    save(fig, __file__, "report")


if __name__ == "__main__":
    use_style()
    snapshots()
    report()
