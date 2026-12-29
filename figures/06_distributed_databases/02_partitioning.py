"""Figures for the note on partitioning."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/06_distributed_databases/02_partitioning.md").read_text()


def pruning():
    pages = [
        int(n) for n in re.findall(r"^ orders_20\d\d +\| +\d+ \| +(\d+) \| +\d+ MB$", NOTE, re.MULTILINE)
    ]
    total = sum(pages)
    fig, ax = canvas(8.6, 3.3, x=(-46, 101), y=(0, 40))
    december = f"{pages[2]:,} of {total:,} pages"
    questions = [
        ("order_date in December 2025", (0, 0, 1), december),
        ("extract(year FROM order_date) = 2025", (1, 1, 1), f"all {total:,} pages"),
        ("customer_id = 1", (0.02, 0.02, 0.02), "16 pages, in every part and its index"),
    ]
    for row, (question, read, text) in enumerate(questions):
        y, x = 27 - 12 * row, 0
        ax.text(-2, y + 3, question, ha="right", va="center", fontsize=9.5, color=C.ink)
        for part, (size, share) in enumerate(zip(pages, read)):
            width = 100 * size / total
            ax.add_patch(plt.Rectangle((x, y), width - 1, 6, facecolor="#f3f3f3", edgecolor=C.light))
            if share == 1:
                ax.add_patch(plt.Rectangle((x, y), width - 1, 6, facecolor=C.blue))
            elif share:
                for place in np.linspace(0.12, 0.88, (3, 2, 2)[part]):
                    ax.add_patch(plt.Rectangle((x + place * width, y), 0.7, 6, facecolor=C.orange))
            if row == 0:
                ax.text(x + width / 2, y + 7.8, 2023 + part, ha="center", fontsize=10, color=C.gray)
            x += width
        ax.text(0, y - 2.4, text, ha="left", va="center", fontsize=9, color=C.gray)
    ax.set_title("What three questions read", x=0.31)
    save(fig, __file__, "pruning")


def parts():
    rows = re.findall(r"^([a-z]+) +([\d,]+) +([\d,]+) +([\d,]+) +([\d,]+)$", NOTE, re.MULTILINE)
    names = [row[0] for row in rows]
    k, december, alice = (np.array([int(row[i].replace(",", "")) for row in rows]) for i in (1, 2, 3))
    fig, ax = plt.subplots(figsize=(7.4, 4.4))
    ax.plot(k, december, "o-", color=C.blue)
    ax.plot(k, alice, "o", color=C.orange)
    line = np.geomspace(12, 1096, 50)
    ax.plot(line, 2 * line + 7, color=C.orange, lw=1.4, ls="--")
    ax.set(xscale="log", yscale="log", ylim=(6, 12000), xlim=(0.8, 1500))
    ax.set_xlabel("number of parts")
    ax.set_xticks(k, [f"{n:,}\n{name}" for n, name in zip(k, names)])
    ax.minorticks_off()
    ax.set_yticks([10, 100, 1000, 10000], ["10", "100", "1,000", "10,000"])
    ax.text(1.3, 7600, "orders of December 2025", color=C.ink, fontsize=10)
    ax.text(1.25, 8.6, "Alice's seven orders", color=C.ink, fontsize=10)
    ax.text(66, 90, "2 pages in each part + 7", color=C.gray, fontsize=9)
    ax.set_title("Pages read")
    save(fig, __file__, "parts")


def key():
    found = re.findall(r"^ +([2-8]) ((?: +[\d,]+)+)$", NOTE, re.MULTILINE)
    counts = {int(n): [int(c.replace(",", "")) for c in row.split()] for n, row in found}
    fig, axes = plt.subplots(1, 4, figsize=(9, 2.7), sharey=True, width_ratios=[4, 5, 6, 7])
    for ax, n in zip(axes, (4, 5, 6, 7)):
        even = n % 2 == 0
        shares = [100 * c / sum(counts[n]) for c in counts[n]]
        ax.bar(range(n), shares, 0.75, color=C.red if even else C.blue)
        ax.axhline(100 / n, color=C.ink, lw=1, ls=":")
        ax.set_xticks(range(n), [f"p{i}" for i in range(n)])
        ax.grid(axis="x", visible=False)
        ax.set_title(f"{n} parts", fontsize=11)
        ax.set_facecolor(tint(C.red, 0.03) if even else "white")
    axes[0].set_ylabel("% of the customers")
    fig.tight_layout()
    save(fig, __file__, "key")


if __name__ == "__main__":
    use_style()
    pruning()
    parts()
    key()
