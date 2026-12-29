"""Figures for the note on document modeling."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/10_nosql_databases/05_document_modeling.md"


def output(command):
    return NOTE.read_text().partition(f"$ {command}\n")[2].partition("```")[0]


def numbers(line):
    return [int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", line)]


def jobs():
    lines = output("python -m same_page").strip().split("\n")[2:]
    names = ["all orders of Alice", "copies sold\nof one book", "a new title\nfor this book"]
    rows = [numbers(line)[0] for line in lines]
    documents = [numbers(line)[3 if len(numbers(line)) > 2 else 1] for line in lines]
    fig, ax = plt.subplots(figsize=(7.6, 3.4))
    y = np.arange(3)[::-1]
    for shift, values, color, label in (
        (0.19, rows, C.blue, "rows in PostgreSQL"),
        (-0.19, documents, C.orange, "documents in MongoDB"),
    ):
        ax.barh(y + shift, [value - 0.5 for value in values], 0.34, left=0.5, color=color, label=label)
        for level, value in zip(y + shift, values):
            ax.text(value * 1.12, level, f"{value:,}", va="center", fontsize=10, color=C.ink)
    ax.set(xscale="log", xlim=(0.5, 60_000), yticks=y)
    ax.set_yticklabels(names)
    ax.set_xticks([1, 10, 100, 1000, 10_000], ["1", "10", "100", "1,000", "10,000"])
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.set_title("Fetched or changed")
    ax.legend(loc="upper right", bbox_to_anchor=(1, 1.02))
    save(fig, __file__, "jobs")


def growth():
    found = re.findall(
        r"^ *([\d,]+)  (product|their own) +[\d,]+ +[\d,]+ +([\d,]+) ",
        output("python -m growing_document"),
        re.MULTILINE,
    )
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    for place, color in (("product", C.red), ("their own", C.blue)):
        points = [(numbers(count)[0], numbers(size)[0]) for count, name, size in found if name == place]
        ax.plot(*zip(*points), "o-", color=color)
    ax.text(16_000, 7_500, "inside the product", ha="right", color=C.ink)
    ax.text(9_000, 128, "in their own collection", ha="center", color=C.ink)
    ax.axvline(79_565, color=C.gray, lw=1.2, ls="--")
    ax.text(72_000, 75, "16 MB: full", ha="right", fontsize=9.5, color=C.gray)
    ax.set(xscale="log", yscale="log", ylim=(60, 40_000), xlim=(7, 130_000), xlabel="reviews of the book")
    ax.set_xticks([10, 100, 1000, 10_000, 100_000], ["10", "100", "1,000", "10,000", "100,000"])
    ax.set_yticks([100, 1000, 10_000], ["100 KB", "1 MB", "10 MB"])
    ax.set_title("Written to the data files for one more review")
    save(fig, __file__, "growth")


if __name__ == "__main__":
    use_style()
    jobs()
    growth()
