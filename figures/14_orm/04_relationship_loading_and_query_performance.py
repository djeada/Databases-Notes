"""Figures for the note on relationship loading. The numbers come from the note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/14_orm/04_relationship_loading_and_query_performance.md").read_text()


def page():
    rows = re.findall(r"^(lazy|all joined|all select-in|mixed) +(\d+) +(\d+) +(\d+)$", NOTE, re.MULTILINE)
    names = [row[0] for row in rows]
    y = range(len(rows), 0, -1)
    fig, axes = plt.subplots(1, 3, figsize=(9, 2.7), sharey=True)
    titles = ("Statements", "Rows sent", "Values sent")
    for column, (ax, title, color) in enumerate(zip(axes, titles, (C.blue, C.orange, C.aqua)), 1):
        numbers = [int(row[column]) for row in rows]
        ax.barh(y, numbers, 0.6, color=color)
        for level, number in zip(y, numbers):
            ax.text(number + max(numbers) * 0.03, level, str(number), va="center", fontsize=10, color=C.ink)
        ax.set(xlim=(0, max(numbers) * 1.22), title=title)
        ax.set_xticks([])
        ax.grid(visible=False)
        ax.spines["bottom"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(list(y), names)
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "page")


def product():
    found = re.findall(r"^\w+ +(\d+) orders, (\d+) reviews: ([\d,]+) rows$", NOTE, re.MULTILINE)
    orders, reviews = found[0][:2]
    joined, separate = (int(row[2].replace(",", "")) for row in found)
    fig, (left, right) = plt.subplots(1, 2, figsize=(9, 3.6), width_ratios=(1.25, 1))
    for i in range(4):
        left.add_patch(plt.Rectangle((0, 3 - i), 1.7, 0.86, facecolor=tint(C.blue, 0.25), edgecolor=C.blue))
        left.text(0.85, 3.43 - i, f"order {i + 1}", ha="center", va="center", fontsize=9.5)
        for j in range(3):
            left.add_patch(
                plt.Rectangle(
                    (2.1 + 1.8 * j, 3 - i), 1.65, 0.86, facecolor=tint(C.red, 0.14), edgecolor=C.light
                )
            )
            left.text(2.92 + 1.8 * j, 3.43 - i, f"{i + 1} and {j + 1}", ha="center", va="center", fontsize=9)
    for j in range(3):
        left.add_patch(
            plt.Rectangle(
                (2.1 + 1.8 * j, 4.15), 1.65, 0.86, facecolor=tint(C.orange, 0.25), edgecolor=C.orange
            )
        )
        left.text(2.92 + 1.8 * j, 4.58, f"review {j + 1}", ha="center", va="center", fontsize=9.5)
    left.text(
        4.8,
        -0.35,
        "joined: $4\\cdot 3=12$ rows    separate: $4+3=7$ rows",
        ha="center",
        va="center",
        fontsize=10.5,
    )
    left.set(xlim=(-0.1, 7.6), ylim=(-0.7, 5.1))
    left.axis("off")
    right.bar([0, 1], [joined, separate], 0.55, color=[C.red, C.blue])
    for x, value in enumerate((joined, separate)):
        right.text(x, value + joined * 0.02, f"{value:,}", ha="center", va="bottom", fontsize=11)
    right.set_xticks([0, 1], ["joined", "select-in"])
    right.set_yticks([])
    right.grid(visible=False)
    right.spines["left"].set_visible(False)
    right.set(ylim=(0, joined * 1.12), xlim=(-0.6, 1.6))
    right.set_title(f"Rows for {orders} orders, {reviews} reviews")
    fig.tight_layout(w_pad=3)
    save(fig, __file__, "product")


if __name__ == "__main__":
    use_style()
    page()
    product()
