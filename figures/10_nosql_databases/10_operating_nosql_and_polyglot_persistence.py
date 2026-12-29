"""Figures for the note on several databases side by side."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, use_style

NOTE = ROOT / "notes/10_nosql_databases/10_operating_nosql_and_polyglot_persistence.md"


def race():
    fig, ax = canvas(8.4, 3.7, (0, 100), (0, 44))
    lanes = {"PostgreSQL": 40, "program A": 29, "program B": 18, "MongoDB": 7}
    for name, y in lanes.items():
        ax.plot([16, 99], [y, y], color=C.light, lw=1.5, zorder=1)
        ax.text(14, y, name, ha="right", va="center", fontsize=11, weight="bold", color=C.ink)
    for x, start, end, price, color in (
        (24, "program A", "PostgreSQL", 16, C.blue),
        (42, "program B", "PostgreSQL", 17, C.orange),
        (54, "program B", "MongoDB", 17, C.orange),
        (72, "program A", "MongoDB", 16, C.blue),
    ):
        ax.plot([x], [lanes[start]], "o", color=color, ms=7, zorder=4)
        tip = lanes[end] + (2.4 if lanes[end] < lanes[start] else -2.4)
        arrow(ax, (x, lanes[start]), (x, tip), color=color)
        ax.text(
            x,
            lanes[end],
            str(price),
            ha="center",
            va="center",
            fontsize=10.5,
            color="white",
            weight="bold",
            zorder=5,
            bbox={"boxstyle": "round,pad=0.35", "fc": color, "ec": color},
        )
    ax.annotate(
        "", (71, 30.6), (25.5, 30.6), arrowprops={"arrowstyle": "-", "color": C.blue, "lw": 1.3, "ls": ":"}
    )
    ax.text(57, 32.4, "A is held up", ha="center", fontsize=10, color=C.gray)
    ax.text(
        88,
        40,
        "17 euros",
        ha="center",
        va="center",
        fontsize=12,
        weight="bold",
        color=C.orange,
        backgroundcolor="white",
    )
    ax.text(
        88,
        7,
        "16 euros",
        ha="center",
        va="center",
        fontsize=12,
        weight="bold",
        color=C.blue,
        backgroundcolor="white",
    )
    ax.annotate("", (99, 1), (16, 1), arrowprops={"arrowstyle": "->", "color": C.gray})
    ax.text(97, 2, "time", ha="right", fontsize=9.5, color=C.gray)
    save(fig, __file__, "race")


def waiting():
    output = NOTE.read_text().partition("$ python -m two_stores pause\n")[2].partition("```")[0]
    counts = [int(n) for n in re.findall(r"\d+", output.partition(":")[2])]
    seconds = [0.5 * n + 0.1 for n in range(len(counts))]
    fig, ax = plt.subplots(figsize=(7.6, 3.4))
    ax.axvspan(3, 7, color=C.gray, alpha=0.13, lw=0)
    ax.plot([3, 7, 9], [0, 800, 0], color=C.gray, lw=1.4, ls="--")
    ax.plot(seconds, counts, "o-", color=C.blue)
    ax.text(5, 905, "the relay stands still", ha="center", color=C.gray)
    ax.text(3.9, 420, "+200 per second", ha="right", color=C.ink)
    ax.text(8.45, 420, "−400 per second", ha="left", color=C.ink)
    ax.set(xlabel="seconds", xlim=(0, 12), ylim=(-20, 1000), xticks=range(0, 13, 1))
    ax.set_title("Changes waiting in the outbox")
    save(fig, __file__, "waiting")


if __name__ == "__main__":
    use_style()
    race()
    waiting()
