"""Figures for the note on row stores and column stores."""

import re
import sys
from pathlib import Path

import numpy as np
from matplotlib.colors import ListedColormap

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/05_storage_and_indexing/02_row_based_vs_column_based_databases.md").read_text()
ROWS, WIDE = 157, 96


def page():
    """157 lines of an order as bytes, by rows on a page of PostgreSQL and by columns."""
    kind = np.ones(8192, int)  # 1 other bytes, 2 the quantity, 0 nothing
    for row in range(1, ROWS + 1):
        start = 8192 - 48 * row + 24 + 12  # after the header of the row and three numbers
        kind[start : start + 4] = 2
    colors = ListedColormap(["white", tint(C.blue, 0.25), C.orange])
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.6, 4.3), width_ratios=(1, 1))
    height = -(-8192 // WIDE)
    options = {"cmap": colors, "vmin": 0, "vmax": 2, "interpolation": "nearest", "aspect": "auto"}
    left.imshow(np.append(kind, np.zeros(-8192 % WIDE, int)).reshape(-1, WIDE), **options)
    left.hlines(np.arange(0.5, height - 1), -0.5, WIDE - 0.5, color="white", lw=0.5)
    left.set_title(f"Row store: {ROWS} lines on 8,192 bytes")
    names = ("order_id", "line_number", "product_id", "quantity", "unit_price_cents")
    right.imshow(np.zeros((height, WIDE), int), **options)
    for number, name in enumerate(names):
        top, tall = 3 + number * 10, 4 * ROWS / WIDE
        color = C.orange if name == "quantity" else tint(C.blue, 0.25)
        right.add_patch(plt.Rectangle((-0.5, top), WIDE, tall, facecolor=color, lw=0))
        ink = "white" if name == "quantity" else C.ink
        right.text(
            WIDE / 2, top + tall / 2, f"{name}: 628 bytes", ha="center", va="center", fontsize=9.5, color=ink
        )
    right.add_patch(plt.Rectangle((-0.5, 62), 39, 2, facecolor=C.orange, lw=0))
    right.text(42, 63, "the quantities, packed: 39 bytes", va="center", fontsize=9.5)
    right.set_title("Column store: the same lines")
    for ax in (left, right):
        ax.grid(visible=False)
        ax.set(xticks=[], yticks=[])
        ax.spines[["left", "bottom"]].set_visible(False)
    left.set_xlabel("orange: the quantity, 4 of every 52 bytes")
    fig.tight_layout()
    save(fig, __file__, "page")


def read():
    pages = int(re.search(r"Buffers: shared hit=(\d+)\n\(4 rows\)", NOTE)[1])
    whole = sum(map(int, re.search(r"Buffers: shared hit=(\d+) read=(\d+)", NOTE).groups()))
    rows = {"PostgreSQL": [8.192 * whole, 8.192 * whole, 8.192 * pages]}
    for name in ("SQLite", "DuckDB", "Parquet"):
        values = [
            float(v.replace(",", ""))
            for v in re.search(rf"^{name}((?: +[\d,]+){{5}})$", NOTE, re.MULTILINE)[1].split()
        ]
        rows[name] = [values[0], values[2], values[3]]
    fig, ax = plt.subplots(figsize=(8.6, 3.5))
    series = (
        ("sum of one column", C.orange, "o"),
        ("sums of all columns", C.gray, "s"),
        ("one order", C.blue, "D"),
    )
    for y, values in zip(range(3, -1, -1), rows.values()):
        ax.plot([min(values), max(values)], [y, y], color=C.light, lw=2, zorder=1)
        for value, (_, color, marker) in zip(values, series):
            same = marker == "s" and value == values[0]
            ax.plot(value, y, marker, color=color, mec="white", ms=13 if same else 9, zorder=2 if same else 3)
            if not same:
                size = f"{value / 1000:.1f} MB" if value > 999 else f"{value:.0f} kB"
                near = [other for other in values if other != value and 0.6 < other / value < 1.7]
                side = "center" if not near else "right" if near[0] > value else "left"
                ax.text(
                    value * {"right": 1.12, "center": 1, "left": 0.9}[side],
                    y + 0.24,
                    size,
                    ha=side,
                    fontsize=9,
                )
    for name, color, marker in series:
        ax.plot([], [], marker, color=color, label=name, mec="white", ms=9)
    ax.legend(loc="lower center", bbox_to_anchor=(0.45, 1.0), ncols=3, handletextpad=0.2)
    ax.set_yticks(range(3, -1, -1), rows)
    ax.set(xscale="log", xlim=(15, 3e5), ylim=(-0.5, 3.6), xlabel="bytes read")
    ax.set_xticks([100, 1000, 10000, 100000], ["100 kB", "1 MB", "10 MB", "100 MB"])
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0, labelcolor=C.ink, labelsize=11)
    ax.spines["left"].set_visible(False)
    save(fig, __file__, "bytes")


if __name__ == "__main__":
    use_style()
    page()
    read()
