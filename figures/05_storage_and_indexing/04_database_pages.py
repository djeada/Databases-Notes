"""Figures for the note on database pages."""

import re
import sys
from pathlib import Path

import numpy as np
from matplotlib.colors import ListedColormap

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/05_storage_and_indexing/04_database_pages.md").read_text()
POINTER, HEADER, DATA, PADDING = C.orange, C.violet, C.blue, C.light


def page_map():
    """Every byte of page 0 of the table orders, in lines of 96, and one row enlarged."""
    lower, upper = map(int, re.search(r"^ +(\d+) \| +(\d+) \| +8192 \| +8192$", NOTE, re.MULTILINE).groups())
    row, length = map(int, re.search(r"^ +1 \| +(\d+) \| +(\d+) \| +24", NOTE, re.MULTILINE).groups())
    step = 8192 - row
    kind = np.zeros(8192, int)  # 0 free, 1 page header, 2 pointer, 3 row header, 4 data, 5 padding
    kind[:24], kind[24:lower] = 1, 2
    for start in range(upper, 8192, step):
        kind[start : start + 24], kind[start + 24 : start + length], kind[start + length : start + step] = (
            3,
            4,
            5,
        )
    wide = 96
    grid = np.append(kind, np.full(-8192 % wide, 6)).reshape(-1, wide)
    colors = ["#f3d34a", C.ink, POINTER, tint(HEADER, 0.55), tint(DATA, 0.75), PADDING, "white"]
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4.7), width_ratios=(1, 1.25))
    left.imshow(
        grid, cmap=ListedColormap(colors), vmin=-0.5, vmax=6.5, interpolation="nearest", aspect="auto"
    )
    left.set_title("The 8,192 bytes of page 0")
    left.set_xlabel("96 bytes in each line")
    left.grid(visible=False)
    left.set(xticks=[], yticks=[0, 20, 40, 60, 80], yticklabels=[f"{96 * n:,}" for n in (0, 20, 40, 60, 80)])

    left.hlines(np.arange(0.5, len(grid) - 1), -0.5, wide - 0.5, color="white", lw=0.6)
    free = (upper % wide - 2, upper // wide)
    left.annotate(
        "4 free bytes",
        free,
        (62, 17),
        fontsize=9.5,
        ha="center",
        bbox={"facecolor": "white", "edgecolor": "none", "pad": 2},
        arrowprops={"arrowstyle": "-|>", "color": C.ink},
    )

    right.axis("off")
    right.set(xlim=(0, 52), ylim=(0, 10))
    right.set_title("One order takes 52 bytes")
    parts = [
        ("pointer", 4, POINTER, 0.85),
        ("header of the row", 24, HEADER, 0.55),
        ("order_id", 4, DATA, 0.75),
        ("customer_id", 4, DATA, 0.75),
        ("order_date", 4, DATA, 0.75),
        ("status", 10, DATA, 0.75),
        ("padding", 2, C.gray, 0.3),
    ]
    x = 0
    for number, (name, size, color, share) in enumerate(parts):
        for n in range(size):
            right.add_patch(
                plt.Rectangle((x + n, 6.7), 1, 1.3, facecolor=tint(color, share), edgecolor="white", lw=0.8)
            )
        middle, level = x + size / 2, 0.9 + 0.85 * (number - 2)
        if number < 2:
            right.text(middle, 6.3, f"{name}\n{size}", ha="center", va="top", fontsize=9.5, color=C.ink)
        else:  # the leftmost value has the lowest label, so no line crosses a text
            right.plot([middle, middle], [6.6, level], color=C.gray, lw=0.8)
            right.text(middle + 0.5, level, f"{name}  {size}", va="center", fontsize=9.5)
        x += size
    save(fig, __file__, "map")


def engines():
    """Bytes of one order. The totals agree with the numbers of rows per page in the note."""
    pages = float(re.search(r"│ +7916 │ +1000000 │ +4096 │ +([\d.]+) │", NOTE)[1])
    record = float(re.search(r"│ +7916 .*│ +([\d.]+) │$", NOTE, re.MULTILINE)[1])
    total = (4096 - 8) / pages
    rows = [  # name, values, versions, structure and padding
        ("PostgreSQL\n8 kB pages", 21, 18, 13),
        ("MySQL (InnoDB)\n16 kB pages", 20, 13, 6),
        ("SQLite\n4 kB pages", record - 5 + 3, 0, total - record - 3 + 5),
    ]
    fig, ax = plt.subplots(figsize=(8, 2.9))
    for y, (_, *sizes) in zip((2, 1, 0), rows):
        x = 0
        for size, color, ink in zip(sizes, (C.blue, C.violet, "#a8a8a8"), ("white", "white", C.ink)):
            ax.barh(y, size, 0.58, left=x, color=color, edgecolor="white")
            if size:
                ax.text(x + size / 2, y, f"{size:.0f}", ha="center", va="center", color=ink, fontsize=10)
            x += size
        ax.text(x + 0.7, y, f"{x:.0f} bytes", va="center", fontsize=10.5, weight="bold")
    for x, name, color in (
        (0, "the four values", C.blue),
        (15, "who wrote it, previous version", C.violet),
        (40, "lengths, pointers, padding", "#777777"),
    ):
        ax.text(x, 2.62, name, color=color, fontsize=10, weight="bold")
    ax.set_yticks((2, 1, 0), [row[0] for row in rows])
    ax.set(xlim=(0, 62), ylim=(-0.45, 2.9), xticks=[])
    ax.spines[["bottom", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0, labelcolor=C.ink)
    ax.grid(visible=False)
    save(fig, __file__, "engines")


def sizes():
    rows = re.findall(r"^ +(\d+) +(\d+) +(\d+) +(\d) +(\d+)$", NOTE, re.MULTILINE)
    page = [int(r[0]) for r in rows]
    names = ["512"] + [f"{p // 1024}k" + "\n(default)" * (p == 4096) for p in page[1:]]
    x = np.arange(len(rows))
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.4, 3.2))
    for ax, values, title in (
        (left, [int(r[3]) for r in rows], "Reads for one order"),
        (right, [int(r[4]) / 1024 for r in rows], "Kilobytes for one order"),
    ):
        colors = [C.blue if n == 4096 else tint(C.blue, 0.45) for n in page]
        ax.bar(x, values, 0.7, color=colors)
        for n, value in enumerate(values):
            ax.text(n, value + max(values) * 0.02, f"{value:.0f}", ha="center", fontsize=9.5)
        ax.set_title(title)
        ax.set_xticks(x, names)
        ax.set(xlabel="size of a page in bytes", yticks=[], ylim=(0, max(values) * 1.12))
        ax.spines["left"].set_visible(False)
        ax.grid(visible=False)
        ax.tick_params(axis="x", length=0)
    fig.tight_layout()
    save(fig, __file__, "size")


if __name__ == "__main__":
    use_style()
    page_map()
    engines()
    sizes()
