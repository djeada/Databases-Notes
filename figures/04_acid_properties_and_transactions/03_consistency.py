"""Figures for the note on consistency."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/04_acid_properties_and_transactions/03_consistency.md"


def states():
    """All states of product 10: copies sold to the right, stock upwards."""
    fig, ax = plt.subplots(figsize=(6.6, 5.2))
    for sold in range(10):
        for stock in range(-2, 9):
            valid = sold + stock == 8 and stock >= 0
            color = C.green if valid else C.red if stock < 0 else C.light
            ax.plot(sold, stock, "o", color=color, ms=11 if valid else 6, zorder=3)
    ax.plot([0, 8], [8, 0], color=C.green, lw=1.2, zorder=2)
    ax.axhspan(-2.6, -0.5, color=tint(C.red, 0.13), zorder=0)
    ax.text(0.0, -1.5, "forbidden by CHECK (stock >= 0)", fontsize=10, va="center", color=C.ink)
    for start, end in (((3, 5), (3, 4)), ((3, 4), (4, 4))):
        ax.annotate(
            "",
            end,
            start,
            zorder=5,
            arrowprops={"arrowstyle": "-|>", "color": C.blue, "lw": 2.2, "shrinkA": 5, "shrinkB": 5},
        )
    ax.text(2.85, 4.42, "take a copy", ha="right", fontsize=9.5, color=C.ink)
    ax.text(2.85, 3.72, "write the order", ha="right", fontsize=9.5, color=C.ink)
    ax.text(3.25, 5.25, "before the purchase", fontsize=9.5, color=C.ink)
    ax.text(4.25, 4.25, "after it", fontsize=9.5, color=C.ink)
    ax.text(1.25, 7.25, "valid states: stock + sold = 8", fontsize=10, color=C.ink)
    ax.text(9.25, 0.05, "two buyers,\none last copy", fontsize=9.5, va="center", color=C.ink)
    ax.plot(9, 0, "o", color=C.orange, ms=9, zorder=4)
    ax.set(xlim=(-0.6, 11.2), ylim=(-2.6, 8.6), xlabel="copies in orders", ylabel="copies on the shelf")
    ax.set_xticks(range(10))
    ax.set_yticks(range(-2, 9))
    ax.grid(visible=False)
    save(fig, __file__, "states")


def price():
    """What each kind of rule adds to the time of the import."""
    lines = re.findall(r"^([a-zA-Z, ]+?) +(\d\.\d\d) +(-?\d\.\d\d)$", NOTE.read_text(), re.MULTILINE)
    names = [
        "the rows alone",
        "NOT NULL and CHECK",
        "primary key",
        "reference to products",
        "reference to orders",
    ]
    fig, ax = plt.subplots(figsize=(8, 2.9))
    colors = [C.gray, C.blue, C.blue, C.orange, C.orange]
    left = 0
    for level, ((_, total, more), name, color) in enumerate(zip(lines, names, colors)):
        ax.barh(-level, float(more), 0.62, left=left, color=color)
        ax.text(
            float(total) + 0.05,
            -level,
            f"+{float(more):.2f} s" if level else f"{more} s",
            va="center",
            fontsize=9.5,
        )
        if level:
            ax.plot([left, left], [-level + 1.31, -level - 0.31], color=C.gray, lw=0.8)
        left = float(total)
    ax.set_yticks([-i for i in range(5)], names)
    ax.tick_params(axis="y", length=0, labelcolor=C.ink)
    ax.grid(axis="y", visible=False)
    ax.set(xlim=(0, left * 1.14), xlabel="seconds for 300,000 order lines, one kind of rule after the other")
    save(fig, __file__, "price")


if __name__ == "__main__":
    use_style()
    states()
    price()
