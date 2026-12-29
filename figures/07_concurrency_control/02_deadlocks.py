"""Figures for the note on deadlocks: the circle of waiting, and how its chance grows with the basket."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, tint, use_style

NOTE = ROOT / "notes/07_concurrency_control/02_deadlocks.md"


def graph(ax, center, people, arrows, title, color):
    """People as dots on a circle; an arrow leads to the one who is waited for."""
    x0, y0 = center
    angles = np.linspace(np.pi, -np.pi, len(people), endpoint=False)
    places = [(x0 + 1.15 * np.cos(a), y0 + 1.0 * np.sin(a)) for a in angles]
    for (x, y), name in zip(places, people):
        ax.add_patch(plt.Circle((x, y), 0.42, facecolor=tint(color), edgecolor=color, lw=1.3, zorder=3))
        ax.text(x, y, name, ha="center", va="center", fontsize=9.5, color=C.ink, zorder=4)
    for a, b in arrows:
        style = {"arrowstyle": "-|>", "color": color, "lw": 1.5, "shrinkA": 15, "shrinkB": 15}
        ax.annotate(
            "", places[b], places[a], arrowprops=style | {"connectionstyle": "arc3,rad=-0.28"}, zorder=2
        )
    ax.text(x0, 1.75, title, ha="center", fontsize=10, color=C.ink)


def circle():
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(8.8, 4.9), height_ratios=[1, 1.05])
    alice = [
        (3, 20, "UPDATE\nbook 10", "work"),
        (20, 34, "", "idle"),
        (34, 78, "waits for book 20", "wait"),
        (78, 92, "UPDATE\nbook 20", "work"),
    ]
    bob = [
        (12, 29, "UPDATE\nbook 20", "work"),
        (29, 46, "", "idle"),
        (46, 67, "waits for book 10", "wait"),
        (67, 78, "error", "error"),
    ]
    sessions(
        top, {"Alice": alice, "Bob": bob}, 100, [(46, "the circle is closed"), (78, "Bob's locks are gone")]
    )
    graph(bottom, (1.6, 0), ["Bob", "Alice"], [(0, 1)], "an ordinary wait", C.blue)
    graph(bottom, (6.2, 0), ["Bob", "Alice"], [(0, 1), (1, 0)], "a deadlock of two", C.red)
    graph(
        bottom, (10.8, 0), ["Bob", "Alice", "Carol"], [(0, 1), (1, 2), (2, 0)], "a deadlock of three", C.red
    )
    bottom.set(xlim=(-0.6, 13), ylim=(-1.5, 2.1), aspect="equal")
    bottom.axis("off")
    fig.tight_layout(h_pad=0.5)
    save(fig, __file__, "circle")


def size():
    rows = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE.read_text(), re.MULTILINE)
    books, orders, measured, _, by_number = np.array(rows, dtype=float).T
    assert not by_number.any()
    fig, ax = plt.subplots(figsize=(7.2, 4.1))
    x = np.linspace(1.8, 11, 100)
    ax.plot(x, 1000 * 20 * x**4 / (12 * 500**2), color=C.blue)
    seen = measured > 0
    ax.plot(books[seen], 1000 * (measured / orders)[seen], "o", color=C.orange, zorder=5)
    ax.text(3.3, 0.33, "estimate,\nfourth power of the books", color=C.ink, fontsize=10, va="center")
    ax.text(7.3, 120, "measured", color=C.ink, fontsize=10, ha="right", va="center")
    ax.set(xscale="log", yscale="log", xlim=(1.8, 11), ylim=(0.02, 400), xlabel="books in the basket")
    ax.set_xticks([2, 3, 4, 6, 8, 10], ["2", "3", "4", "6", "8", "10"])
    ax.set_xticks([], minor=True)
    ax.set_yticks([0.1, 1, 10, 100], ["0.1", "1", "10", "100"])
    ax.set_title("Deadlocks per 1,000 orders")
    save(fig, __file__, "size")


if __name__ == "__main__":
    use_style()
    circle()
    size()
