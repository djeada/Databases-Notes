"""Figures for the note on the way from a table to its files."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/05_storage_and_indexing/01_how_tables_and_indexes_are_stored_on_disk.md").read_text()
POSTGRES = [
    (name, kind, float(size))
    for name, kind, size in re.findall(r"^ (\w+) +\| (table|index) \| +\d+ \| +([\d.]+)$", NOTE, re.MULTILINE)
]
MYSQL = re.findall(r"^\| (\w+) +\| (\w+) +\| +([\d.]+) \|$", NOTE, re.MULTILINE)
SQLITE = re.findall(r"^│ (\w+) +│ (table|index) │ \w+ +│ +\d+ │ +([\d.]+) │$", NOTE, re.MULTILINE)


def strip(ax, y, parts, label, right):
    """A bar of width 100 from (share, color, text, ink) with labels on both sides."""
    x, total = 0, sum(part[0] for part in parts)
    for share, color, text, ink in parts:
        width = 100 * share / total
        ax.add_patch(plt.Rectangle((x, y), width, 0.72, facecolor=color, edgecolor="white", lw=1))
        ax.text(x + width / 2, y + 0.36, text, ha="center", va="center", fontsize=9, color=ink)
        x += width
    ax.text(-1.5, y + 0.36, label, ha="right", va="center", fontsize=10)
    ax.text(101.5, y + 0.36, right, va="center", fontsize=9.5, color=C.gray)


def funnel(ax, start, end, y):
    ax.fill([start, end, 100, 0], [y, y, y - 1.08, y - 1.08], color=C.light, alpha=0.4, lw=0, zorder=0)


def zoom():
    page, item = map(int, re.search(r"^ \((\d+),(\d+)\) \| +769903", NOTE, re.MULTILINE).groups())
    offset, length = map(int, re.search(r"^ +(\d+) \| +(46)$", NOTE, re.MULTILINE).groups())
    pages = int(re.search(r"^ +(\d+)  16406$", NOTE, re.MULTILINE)[1]) / 8192
    fig, ax = plt.subplots(figsize=(10, 4.9))
    pale, mark = tint(C.blue, 0.25), C.ink

    names = {
        "order_items": "order_items",
        "orders": "orders",
        "order_items_pkey": "order_items\npkey",
        "orders_pkey": "orders\npkey",
    }
    parts, before = [], 0
    for name, kind, size in POSTGRES:
        if name == "orders":
            before = sum(part[0] for part in parts)
        color = mark if name == "orders" else tint(C.blue if kind == "table" else C.orange, 0.35)
        parts.append((size, color, names.get(name, ""), "white" if name == "orders" else C.ink))
    total = sum(part[0] for part in parts)
    strip(ax, 0, parts, "files of\nthe shop", f"{total:.0f} MB")
    funnel(ax, 100 * before / total, 100 * (before + 52.3) / total, 0)

    strip(ax, -1.8, [(1, pale, "", mark)], "file 16406\norders", f"{pages:,.0f} pages")
    x = 100 * page / pages
    ax.add_patch(plt.Rectangle((x - 0.15, -1.8), 0.4, 0.72, facecolor=mark))
    ax.text(
        x,
        -1.03,
        f"page {page:,}, at byte {page * 8192:,}",
        ha="center",
        va="bottom",
        fontsize=9.5,
        weight="bold",
    )
    funnel(ax, x - 0.15, x + 0.25, -1.8)

    strip(ax, -3.6, [(1, pale, "", mark)], f"page\n{page:,}", "8,192 bytes")
    x, wide = 100 * offset / 8192, 100 * length / 8192
    ax.add_patch(plt.Rectangle((x, -3.6), wide, 0.72, facecolor=mark))
    ax.text(
        x,
        -2.83,
        f"item {item}, at byte {offset:,} of the page",
        ha="center",
        va="bottom",
        fontsize=9.5,
        weight="bold",
    )
    funnel(ax, x, x + wide, -3.6)

    parts = [
        (24, tint(C.gray, 0.3), "header of the row", C.ink),
        (4, tint(C.blue, 0.5), "769903", C.ink),
        (4, tint(C.orange, 0.5), "1", C.ink),
        (4, tint(C.aqua, 0.5), "22 June", C.ink),
        (10, tint(C.violet, 0.45), "completed", C.ink),
    ]
    strip(ax, -5.4, parts, f"item\n{item}", f"{length} bytes")
    for x, name in ((26, "order"), (30, "customer"), (34, "date"), (41, "status")):
        ax.text(100 * x / length, -5.5, name, ha="center", va="top", fontsize=9, color=C.gray)
    ax.set(xlim=(-13, 115), ylim=(-6, 0.9))
    ax.axis("off")
    save(fig, __file__, "zoom")


def engines():
    rows = {
        "PostgreSQL": [(name, kind, size) for name, kind, size in POSTGRES],
        "MySQL": [
            (table, "table" if index == "PRIMARY" else "index", float(size)) for table, index, size in MYSQL
        ],
        "SQLite": [(name, kind, float(size)) for name, kind, size in SQLITE],
    }
    fig, ax = plt.subplots(figsize=(8.4, 2.9))
    for y, (engine, trees) in zip((2, 1, 0), rows.items()):
        x = 0
        for kind, color in (("table", C.blue), ("index", C.orange)):
            for name, _, size in sorted((t for t in trees if t[1] == kind), key=lambda t: -t[2]):
                ax.barh(y, size, 0.58, left=x, color=tint(color, 0.55), edgecolor="white")
                short = (
                    "order_items"
                    if name.startswith("order_items")
                    else "orders"
                    if name.startswith("orders")
                    else ""
                )
                if size > 20:
                    ax.text(
                        x + size / 2, y, f"{short}\n{int(size + 0.5)}", ha="center", va="center", fontsize=8.5
                    )
                x += size
        ax.text(x + 2, y, f"{x:.0f} MB", va="center", fontsize=10.5, weight="bold")
        assert len(trees) >= 6
    ax.text(0, 2.5, "tables", color=C.blue, fontsize=10.5, weight="bold")
    ax.text(153, 2.5, "indexes", color=C.orange, fontsize=10.5, weight="bold")
    ax.set_yticks((2, 1, 0), rows)
    ax.set(xlim=(0, 245), ylim=(-0.45, 2.8), xticks=[])
    ax.spines[["bottom", "left"]].set_visible(False)
    ax.tick_params(axis="y", length=0, labelcolor=C.ink)
    ax.grid(visible=False)
    save(fig, __file__, "engines")


if __name__ == "__main__":
    use_style()
    zoom()
    engines()
