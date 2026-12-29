"""Figures for denormalization: pages with and without a copy, and how a stored total goes wrong."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, use_style

NOTE = ROOT / "notes/02_database_design/03_denormalization.md"


def pages():
    """Read from the output in the note."""
    found = NOTE.read_text().split("python -m copies\n")[1].splitlines()[1:4]
    rows = [re.fullmatch(r"(.+?) {2,}([\d,]+) +([\d,]+)", line).groups() for line in found]
    fig, ax = plt.subplots(figsize=(8, 2.9))
    for y, (question, *numbers) in enumerate(reversed(rows)):
        joined, copied = (int(number.replace(",", "")) for number in numbers)
        ax.plot((copied, joined), (y, y), color=C.light, lw=3, zorder=1)
        for value, color, side in ((copied, C.orange, "right"), (joined, C.blue, "left")):
            ax.plot(value, y, "o", color=color, ms=11)
            ax.text(
                value * (0.72 if side == "right" else 1.4),
                y,
                f"{value:,}",
                ha=side,
                va="center",
                fontsize=10.5,
            )
    ax.set_yticks(range(3), [row[0] for row in reversed(rows)])
    ax.tick_params(axis="y", length=0, labelsize=11, labelcolor=C.ink)
    ax.set(xscale="log", xlim=(1, 200_000), ylim=(-0.5, 2.6), xlabel="pages of 8 kB")
    ax.set_xticks([1, 10, 100, 1000, 10_000, 100_000], ["1", "10", "100", "1,000", "10,000", "100,000"])
    ax.plot([], [], "o", color=C.orange, ms=9, label="with a copy")
    ax.plot([], [], "o", color=C.blue, ms=9, label="every fact once")
    ax.legend(loc="upper center", bbox_to_anchor=(0.42, 1.2), ncols=2)
    save(fig, __file__, "pages")


def race():
    """Two sessions add a line each and calculate the total from what they can see."""
    lanes = {
        "A": [
            (2, 18, "adds a line\nof 2,500", "work"),
            (38, 56, "adds up:\n2,400 + 2,500", "work"),
            (68, 80, "commit\n4,900", "commit"),
        ],
        "B": [
            (20, 36, "adds a line\nof 1,800", "work"),
            (50, 67, "adds up:\n2,400 + 1,800", "work"),
            (67.6, 80, "waits for\nthe row", "wait"),
            (81, 97, "writes 4,200\nand commits", "commit"),
        ],
    }
    fig, ax = plt.subplots(figsize=(9, 2.5))
    sessions(ax, lanes, 100)
    ax.text(99, 0, "real total:\n6,700", ha="right", va="center", fontsize=10, color=C.red, weight="bold")
    save(fig, __file__, "race")


if __name__ == "__main__":
    use_style()
    pages()
    race()
