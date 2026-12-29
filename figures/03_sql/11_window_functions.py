"""Figures for the note on window functions."""

import re
from pathlib import Path

from cells import C, Table, page, step, words
from dbviz import plt, save, use_style

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/11_window_functions.md"
SALES = [
    (101, "Alice", "2025-01-10", 5500),
    (102, "Alice", "2025-01-12", 1500),
    (103, "Bob", "2025-01-12", 5000),
    (104, "Carol", "2025-01-13", 2500),
    (105, "Bob", "2025-01-15", 3300),
    (106, "Alice", "2025-01-15", 2500),
]


def partition():
    """The rows that order 102 and order 103 see."""
    fig, ax = page(112, 9)
    for x, current, color in ((1, 1, C.blue), (60, 2, C.orange)):
        name = SALES[current][1]
        rows = [(order, who, cents) for order, who, _, cents in SALES]
        seen = [i for i, row in enumerate(SALES) if row[1] == name]
        words(ax, x, 0.7, f"what order {SALES[current][0]} sees", 10, weight="bold")
        table = Table(ax, x, 1.8, ("order_id", "name", "cents"), rows, "", dict.fromkeys(seen, color))
        table.frame(ax, [current], color)
        total = sum(SALES[i][3] for i in seen)
        y = table.right(current)[1]
        step(ax, (table.x + table.width + 1, y), (table.x + table.width + 9, y))
        words(ax, table.x + table.width + 10, y, str(total), 11, color, weight="bold")
        parts = " + ".join(str(SALES[i][3]) for i in seen)
        words(ax, table.x + table.width + 10, y + 1, parts, 8.8, C.gray)
    save(fig, __file__, "partition")


def frames():
    """The default frame and a frame of rows, for order 102."""
    fig, ax = page(112, 9)
    rows = [(order, date, cents) for order, _, date, cents in SALES]
    for x, title, seen in ((1, "RANGE, the default", (0, 1, 2)), (60, "ROWS", (0, 1))):
        words(ax, x, 0.7, title, 10, weight="bold")
        color = C.red if len(seen) == 3 else C.green
        table = Table(ax, x, 1.8, ("order_id", "order_date", "cents"), rows, "", dict.fromkeys(seen, color))
        table.frame(ax, seen, color)
        right = table.x + table.width
        y = table.right(1)[1]
        words(ax, right + 1.5, y, "current row", 9, weight="bold")
        words(ax, right + 14, y, f"sum {sum(rows[i][2] for i in seen)}", 11, color, weight="bold")
        if len(seen) == 3:
            words(ax, right + 1.5, table.right(2)[1], "same date, so it counts too", 9, C.gray)
        else:
            words(ax, right + 1.5, table.right(2)[1], "not reached yet", 9, C.gray)
    save(fig, __file__, "frames")


def latest():
    """Rows read and time of the three plans in the note."""
    text = NOTE.read_text()
    plans = re.findall(r"^ +QUERY PLAN\n.*?Execution Time: ([\d.]+) ms", text, re.MULTILINE | re.DOTALL)
    parts = text.split("QUERY PLAN\n")[1:]
    read = []
    for part in parts:
        scans = re.findall(
            r"Scan.* on orders.*\(actual rows=([\d.]+) loops=(\d+)\)", part.split("Execution Time")[0]
        )
        read.append(sum(float(rows) * int(loops) for rows, loops in scans))
    read[2] = float(re.search(r"Nested Loop \(actual rows=([\d.]+)", parts[2])[1])  # 0.96 is rounded
    labels = ("join with max(order_date)", "ROW_NUMBER", "LATERAL, one visit each")
    fig, axes = plt.subplots(1, 2, figsize=(9, 2), sharey=True)
    for ax, title, values, form in (
        (axes[0], "Rows read from orders", read, "{:,.0f}"),
        (axes[1], "Milliseconds", [float(t) for t in plans], "{:,.0f}"),
    ):
        ax.barh([3, 2, 1], values, 0.6, color=[C.gray, C.orange, C.blue])
        ax.set(title=title, xlim=(0, 1.25 * max(values)))
        ax.set_yticks([3, 2, 1], labels)
        ax.xaxis.set_major_locator(plt.MaxNLocator(3))
        ax.xaxis.set_major_formatter("{x:,.0f}")
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
        for y, value in zip((3, 2, 1), values):
            ax.text(value + 0.02 * max(values), y, form.format(value), va="center", fontsize=9.5)
    fig.tight_layout()
    save(fig, __file__, "latest")


if __name__ == "__main__":
    use_style()
    partition()
    frames()
    latest()
