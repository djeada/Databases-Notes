"""Figures for the note on stored routines."""

import re
from pathlib import Path

from cells import C, Table, page, words
from dbviz import plt, save, use_style

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/07_stored_procedures_and_functions.md"
LINES = [(101, 1, 3000), (101, 2, 2500), (102, 1, 1500), (103, 1, 5000)]


def names():
    """Which lines pass the condition for the call with 101."""
    fig, ax = page(112, 10)
    for x, title, condition, total in (
        (1, "WHERE order_id = order_id", lambda order: f"{order} = {order}", 12000),
        (59, "WHERE order_id = p_order_id", lambda order: f"{order} = 101", 5500),
    ):
        rows = [(*line, condition(line[0])) for line in LINES]
        gone = [r for r, line in enumerate(LINES) if total == 5500 and line[0] != 101]
        fill = {(r, 3): C.green if total == 5500 else C.red for r in range(4)}
        columns = ("order_id", "line", "cents", "the condition")
        table = Table(ax, x, 2.6, columns, rows, "", fill, gone, widths=(11, 8, 10, 15))
        words(ax, x, 1.5, title, 10, weight="bold")
        color = C.green if total == 5500 else C.red
        words(ax, table.edges[3] - 0.8, 8.6, str(total), 10.5, color, ha="right", weight="bold")
        words(ax, table.edges[1] + 7, 8.6, "sum", 9, C.gray, ha="right")
    save(fig, __file__, "names")


def calls():
    """Pages for the sum of all orders and calls for one search, both from the note."""
    text = NOTE.read_text()
    pages = [int(n) for n in re.findall(r"^ Aggregate .*\n +Buffers: shared hit=(\d+)$", text, re.MULTILINE)]
    counts = [int(n) for n in re.findall(r"^ this_customer \| +(\d+)$", text, re.MULTILINE)]
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.1))
    panels = (
        ("Pages read to add up all orders", ("function per row", "join"), pages),
        ("Calls of this_customer() in one search", ("VOLATILE (default)", "STABLE"), counts),
    )
    for ax, (title, labels, values) in zip(axes, panels):
        ax.barh([1, 0], values, 0.6, color=[C.red, C.blue])
        ax.set(xscale="log", xlim=(1, 6e6), title=title)
        ax.set_yticks([1, 0], labels)
        ax.set_xticks([1, 100, 10_000, 1_000_000], ["1", "100", "10,000", "1,000,000"])
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
        for y, value in zip((1, 0), values):
            ax.text(value * 1.25, y, f"{value:,}", va="center", fontsize=9.5)
    fig.tight_layout()
    save(fig, __file__, "calls")


if __name__ == "__main__":
    use_style()
    names()
    calls()
