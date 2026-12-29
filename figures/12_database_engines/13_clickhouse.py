"""Figures for the note on ClickHouse. All numbers are read from the note's output."""

import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/12_database_engines/13_clickhouse.md"
GRANULE, ACROSS = 8192, 32


def granules():
    text = NOTE.read_text()
    reads = re.findall(r"WHERE product_id = 20;\n(?:.*\n)*?read: ([\d,]+) rows, ([\d.]+ .B)", text)
    everything = math.ceil(int(reads[0][0].replace(",", "")) / GRANULE)
    fig, axes = plt.subplots(1, 2, figsize=(10, 2.7))
    names = ("Sorted by order number", "Sorted by book")
    for ax, (rows, size), name in zip(axes, reads, names, strict=True):
        needed = math.ceil(int(rows.replace(",", "")) / GRANULE)
        for place in range(everything):
            read = place < needed
            ax.add_patch(
                plt.Rectangle(
                    (place % ACROSS, -(place // ACROSS)),
                    0.84,
                    0.84,
                    facecolor=C.orange if read else tint(C.gray, 0.25),
                )
            )
        ax.set(xlim=(-0.2, ACROSS + 0.2), ylim=(-(everything // ACROSS) - 1.6, 1.1), aspect="equal")
        ax.text(0, -(everything // ACROSS) - 1, f"{needed} of {everything} granules, {size}", fontsize=10.5)
        ax.set_title(name)
        ax.axis("off")
    fig.tight_layout(w_pad=2)
    save(fig, __file__, "granules")


def columns():
    rows = re.findall(
        r"^│ (order_items|sales) +│ (\w+) +│ +(\d+) │ +(\d+) │$", NOTE.read_text(), re.MULTILINE
    )
    colors = {
        "order_id": C.blue,
        "product_id": C.orange,
        "unit_price_cents": C.aqua,
        "quantity": C.violet,
        "line_number": C.gray,
        "order_date": C.green,
    }
    fig, ax = plt.subplots(figsize=(9, 2.9))
    for y, (table, name) in enumerate((("order_items", "sorted by order"), ("sales", "sorted by book"))):
        sizes = {column: int(packed) / 1000 for owner, column, _, packed in rows if owner == table}
        left = 0
        for column, color in colors.items():
            size = sizes.get(column, 0)
            if not size:
                continue
            ax.barh(-y, size, left=left, height=0.56, color=tint(color, 0.55), edgecolor="white")
            if size > 0.5:
                label = column.replace("_", "\n", 1).replace("price_cents", "price")
                ax.text(left + size / 2, -y, label, ha="center", va="center", fontsize=8.2)
            left += size
        ax.text(left + 0.2, -y, f"{left:.1f} MB", va="center", fontsize=10.5, weight="bold")
        ax.text(-0.2, -y, name, va="center", ha="right", fontsize=10.5)
    ax.annotate(
        "product and price:\n0.07 MB together",
        (7.33, -0.72),
        (8.6, -0.5),
        fontsize=9.5,
        va="center",
        color=C.ink,
        arrowprops={"arrowstyle": "-", "color": C.gray},
    )
    ax.set(xlim=(0, 19.5), ylim=(-1.4, 0.5), xlabel="compressed size (MB)", yticks=[])
    ax.grid(visible=False)
    fig.tight_layout()
    save(fig, __file__, "columns")


if __name__ == "__main__":
    use_style()
    granules()
    columns()
