"""Figures for the note on the inside of a B-tree."""

import re
import sys
from bisect import bisect_right, insort
from hashlib import md5
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/05_storage_and_indexing/06_btree_internals_and_page_splits.md").read_text()
USABLE = 8192 - 24 - 16


def path():
    """The four pages of the search, each as a strip with one cell for every entry."""
    root = re.findall(r"^ \((\d+),1\) +\| [0-9a-f ]{23} \| +(\d+)$", NOTE, re.MULTILINE)
    child, inner_key = next((int(p), int(k)) for p, k in reversed(root) if int(k) <= 500000)
    leaf, leaf_key = map(int, re.search(r"^ \((\d+),1\) \| +(\d+)$", NOTE, re.MULTILINE).groups())
    page, item = map(int, re.search(r"^ \((\d+),(\d+)\) +\| +500000$", NOTE, re.MULTILINE).groups())
    strips = [  # label, entries, chosen one, text, color
        (
            "root\npage 412",
            10,
            next(i for i, (p, _) in enumerate(root) if int(p) == child) + 1,
            f"from {inner_key:,}",
            C.blue,
        ),
        (f"inner page\n{child:,}", 285, (leaf_key - inner_key) // 366, f"from {leaf_key:,}", C.blue),
        (f"leaf\n{leaf:,}", 366, 500000 - leaf_key, f"500,000 lies at ({page},{item})", C.blue),
        (f"table page\n{page:,}", 157, item - 1, "order 500,000", C.orange),
    ]
    fig, ax = plt.subplots(figsize=(9.6, 4.6))
    for row, (label, count, chosen, text, color) in enumerate(strips):
        y, width = -row * 1.6, 100 / count
        ax.add_patch(plt.Rectangle((0, y), 100, 0.62, facecolor=tint(color, 0.3), edgecolor=color, lw=1.2))
        ax.vlines(np.arange(1, count) * width, y, y + 0.62, color="white", lw=min(1.5, width * 2.4))
        x = chosen * width
        ax.add_patch(plt.Rectangle((x, y), max(width, 0.4), 0.62, facecolor=C.ink, zorder=3))
        ax.text(-1.5, y + 0.31, label, ha="right", va="center", fontsize=10)
        ax.text(101.5, y + 0.31, f"{count} {'rows' if row == 3 else 'entries'}", va="center", fontsize=10)
        ax.text(x + width / 2, y + 0.7, text, ha="center", va="bottom", fontsize=9.5, weight="bold")
        if row < 3:
            below = y - 1.6 + 0.62
            ax.fill([x, x + width, 100, 0], [y, y, below, below], color=C.light, alpha=0.35, lw=0, zorder=0)
    ax.set(xlim=(-16, 116), ylim=(-4.9, 1.1))
    ax.axis("off")
    save(fig, __file__, "path")


def levels():
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    rows = np.logspace(2, 9.3, 2000)
    for number, (name, entry, color) in enumerate(
        (
            ("text, 200 letters", 220, C.violet),
            ("e-mail, 30 letters", 44, C.aqua),
            ("UUID, 16 bytes", 28, C.orange),
            ("integer, 4 or 8 bytes", 20, C.blue),
        )
    ):
        leaf, inner = int(0.9 * USABLE / entry), int(0.7 * USABLE / entry)
        height, pages = np.ones_like(rows), rows / leaf
        while (pages > 1).any():
            height += pages > 1
            pages = pages / inner
        shift = (1.5 - number) * 0.07  # so that lines on the same level stay visible
        ax.plot(rows, height + shift, color=color)
        at = {0: 7, 1: 5}.get(number, 4)
        ax.text(
            2.4e9,
            at + {2: 0.08, 3: -0.26}.get(number, shift),
            name,
            color=color,
            va="center",
            fontsize=10,
            weight="bold",
        )
    for count, height, color, name, side in (
        (1_000_000, 3, C.blue, "orders_pkey", -1),
        (500, 2, C.blue, "products_pkey", -1),
        (50_000, 3, C.aqua, "customers_email_key", 1),
    ):
        shift = -0.105 if color == C.blue else 0.035
        ax.plot(count, height + shift, "o", color=color, mec="white", mew=1.2, ms=9, zorder=5)
        ax.text(
            count,
            height + 0.33 * side - 0.05,
            name,
            ha="center" if count > 500 else "left",
            va="center",
            fontsize=9,
            color=C.ink,
        )
    ax.set(xscale="log", xlim=(1e2, 2e9), ylim=(0.6, 7.4), xlabel="rows")
    ax.set_xticks(
        [1e2, 1e3, 1e4, 1e5, 1e6, 1e7, 1e8, 1e9],
        ["100", "1,000", "10,000", "100,000", "1 M", "10 M", "100 M", "1 billion"],
    )
    ax.set_title("Levels of the tree")
    save(fig, __file__, "levels")


def simulate(last, capacity=291):
    """The fill of the leaves of a tree that gets the same random keys as examples/.../index_fill.py.

    A full page is split in the middle, only the last page of the tree keeps 90% on the left."""
    firsts, pages, points, due = [""], [[]], [], 1000
    for count in range(1, last + 1):
        key = md5(str(count).encode()).hexdigest()
        at = bisect_right(firsts, key) - 1
        page, is_last = pages[at], at == len(pages) - 1
        insort(page, key)
        if len(page) > capacity - (not is_last):  # all others also hold the limit of their keys
            keep = round(0.9 * capacity) if is_last else len(page) // 2
            pages.insert(at + 1, page[keep:])
            firsts.insert(at + 1, page[keep])
            del page[keep:]
        if count >= due:
            points.append((count, 100 * (count / len(pages) + 1) * 28 / USABLE))
            due *= 1.03
    return zip(*points)


def fill():
    found = re.findall(r"^ +(\d+) +\d+ +([\d.]+)% +\d+ +([\d.]+)%$", NOTE, re.MULTILINE)
    rows, scattered, growing = zip(*[(int(a), float(b), float(c)) for a, b, c in found])
    fig, ax = plt.subplots(figsize=(8, 4.3))
    ax.plot(*simulate(2_000_000), color=tint(C.orange, 0.6), lw=1.6, zorder=2)
    ax.plot(rows, scattered, "o", color=C.orange, mec="white", zorder=4)
    ax.plot(rows, growing, "o-", color=C.blue, mec="white", lw=1.6, zorder=3)
    ax.axhline(100 * np.log(2), color=C.ink, lw=1.1, ls="--", zorder=1)
    ax.text(2.1e6, 100 * np.log(2), "ln 2 = 69%", va="center", fontsize=10)
    ax.text(2.1e6, 90, "growing keys", va="center", fontsize=10, color=C.blue, weight="bold")
    ax.text(2.1e6, 75.5, "random keys", va="center", fontsize=10, color=C.orange, weight="bold")
    ax.text(
        1100,
        46,
        "dots: measured in PostgreSQL     line: simulation with the same keys",
        fontsize=9,
        color=C.gray,
    )
    ax.set(xscale="log", xlim=(1000, 2e6), ylim=(44, 100), xlabel="rows")
    ax.set_xticks([1e3, 1e4, 1e5, 1e6], ["1,000", "10,000", "100,000", "1 million"])
    ax.set_yticks(range(50, 101, 10), [f"{n}%" for n in range(50, 101, 10)])
    ax.set_title("How full the leaves of the index are")
    save(fig, __file__, "fill")


if __name__ == "__main__":
    use_style()
    path()
    levels()
    fill()
