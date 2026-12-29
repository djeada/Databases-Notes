"""Figures for the note on two-phase locking: all mixes of two transactions, the phases, the price."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "examples/07_concurrency_control"))
from dbviz import C, plt, save, tint, use_style
from schedules import COUNT, MOVE, correct, mixes, permitted

NOTE = ROOT / "notes/07_concurrency_control/03_two_phase_locking.md"


def counted(mix):
    """The number of copies that the count finds in this mix, when three are moved."""
    copies, total = {"storeroom": 5, "shelf": 5}, 0
    for who, operation, item in mix:
        if operation == "w":
            copies[item] += -3 if item == "storeroom" else 3
        elif who == 1:
            total += copies[item]
    return total


def all_mixes():
    groups = {"wrong": [], "correct, but blocked": [], "let through": []}
    for mix in mixes(MOVE, COUNT):
        name = "wrong" if not correct(mix) else list(groups)[2 if permitted(mix, True) else 1]
        groups[name].append(mix)
        assert correct(mix) == (counted(mix) == 10)
    fig, ax = plt.subplots(figsize=(9.4, 3.7))
    for column, (name, members) in enumerate(groups.items()):
        color = [C.red, C.gray, C.green][column]
        left = column * 8.6
        ax.text(left, 1.05, f"{len(members)} {name}", fontsize=10.5, weight="bold", color=color)
        for row, mix in enumerate(sorted(members, key=counted)):
            for place, (who, operation, item) in enumerate(mix):
                own = [C.blue, C.orange][who]
                ax.add_patch(
                    plt.Rectangle(
                        (left + place, -row), 0.92, 0.78, facecolor=tint(own, 0.22), edgecolor=own, lw=1.1
                    )
                )
                label = f"{operation}{'12'[item == 'shelf']}"
                ax.text(
                    left + place + 0.46,
                    -row + 0.38,
                    label,
                    ha="center",
                    va="center",
                    fontsize=9.5,
                    color=C.ink,
                )
            ax.text(left + 6.15, -row + 0.38, f"= {counted(mix)}", va="center", fontsize=10, color=color)
    y = -5.75
    for x, own, text in (
        (0, C.blue, "Alice moves three copies"),
        (8.6, C.orange, "Bob counts"),
    ):
        ax.add_patch(plt.Rectangle((x, y), 0.6, 0.55, facecolor=tint(own, 0.22), edgecolor=own, lw=1.1))
        ax.text(x + 0.85, y + 0.27, text, va="center", fontsize=9.5, color=C.ink)
    ax.text(
        13.2,
        y + 0.27,
        "r read, w write, 1 storeroom, 2 shelf, = result of the count",
        va="center",
        fontsize=9.5,
        color=C.gray,
    )
    ax.set(xlim=(-0.1, 27.2), ylim=(-6, 1.6))
    ax.axis("off")
    save(fig, __file__, "mixes")


def phases():
    fig, axes = plt.subplots(1, 4, figsize=(10, 2.7), sharey=True)
    for ax, title, times, locks in (
        (axes[0], "a lock per step", [0, 1, 2, 2, 3, 4, 4, 5, 6, 10], [0, 1, 0, 0, 1, 0, 0, 1, 0, 0]),
        (axes[1], "two phases", [0, 1, 3, 5, 7, 8, 9, 10], [0, 1, 2, 3, 2, 1, 0, 0]),
        (axes[2], "strict", [0, 1, 3, 5, 9, 10], [0, 1, 2, 3, 0, 0]),
        (axes[3], "conservative", [0, 0.4, 9, 10], [0, 3, 0, 0]),
    ):
        color = C.red if title == "a lock per step" else C.blue
        ax.step(times, locks, where="post", color=color, lw=2)
        ax.fill_between(times, locks, step="post", color=tint(color), lw=0)
        ax.axvline(9, color=C.green, lw=1.3, ls="--")
        ax.set_title(title, fontsize=11)
        ax.set(xlim=(0, 10.4), ylim=(0, 3.9), xticks=[], yticks=[0, 1, 2, 3])
        ax.grid(axis="x", visible=False)
        ax.set_xlabel("time", fontsize=9)
    for ax, x in ((axes[1], 5), (axes[2], 5), (axes[3], 0.4)):
        ax.plot(x, 3, "o", color=C.ink, ms=6, zorder=5, clip_on=False)
        ax.text(x + 0.2, 3.32, "lock point", fontsize=9, color=C.ink, ha="center" if x > 1 else "left")
    axes[0].text(8.8, 3.3, "commit", fontsize=9, color=C.green, ha="right")
    axes[0].set_ylabel("locks held")
    fig.tight_layout()
    save(fig, __file__, "phases")


def price():
    rows = re.findall(
        r"^(no locks|a sh.*?|shared locks.*?|a snapshot) +(\d+) +(\d+) +(\d+) +(\d+)$",
        NOTE.read_text(),
        re.MULTILINE,
    )
    assert len(rows) == 4
    names = [
        row[0].replace(" until the end", "\nuntil the end").replace(" per portion", "\nper portion")
        for row in rows
    ]
    counts, wrong, moves = (np.array([int(row[i]) for row in rows]) for i in (1, 2, 3))
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3), sharey=True)
    y = np.arange(4)[::-1]
    share = 100 * wrong / counts
    left.barh(y, share, 0.6, color=C.red)
    right.barh(y, moves, 0.6, color=C.blue)
    left.set_yticks(y, names)
    left.set_title("Wrong counts (%)")
    right.set_title("Copies moved in 3 seconds")
    for ax, values in ((left, share), (right, moves)):
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
        ax.set_xlim(0, max(values) * 1.18)
        for level, value in zip(y, values):
            ax.text(value + max(values) * 0.015, level, f"{value:,.0f}", va="center", fontsize=9.5)
    fig.tight_layout()
    save(fig, __file__, "price")


if __name__ == "__main__":
    use_style()
    all_mixes()
    phases()
    price()
