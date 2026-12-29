"""Figures for the note on billion-row tables."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, use_style

NOTE = (ROOT / "notes/08_database_performance/06_working_with_billion_row_table.md").read_text()
UNIT = {"ms": 0.001, "s": 1, "min": 60}


def growth():
    lines = [
        ("index on the customer", C.orange, "build an index", 1.0),
        ("change order_id to BIGINT", C.red, "change the type of the key", 1.6),
        ("count all orders", C.blue, "count all orders", 1.0),
        ("add a column with a default", C.violet, "add a column", 1.5),
        ("find one order", C.green, "find one order", 0.75),
    ]
    fig, ax = plt.subplots(figsize=(7.6, 4.2))
    for name, color, label, shift in lines:
        found = re.search(rf"^{name} +(.*)$", NOTE, re.MULTILINE)[1]
        times = [float(n) * UNIT[unit] for n, unit in re.findall(r"([\d.]+) (ms|s|min)", found)]
        ax.plot([1e6, 1e7], times[:2], "o-", color=color)
        ax.plot([1e7, 1e9], times[1:], "--", color=color, lw=1.6)
        ax.text(1.25e9, times[2] * shift, label, color=color, va="center")
    ax.set(xscale="log", yscale="log", xlim=(7e5, 3e10), ylim=(1e-4, 6e3))
    ax.set_xticks([1e6, 1e7, 1e8, 1e9], ["1 million", "10 million", "100 million", "1 billion"])
    ax.set_yticks(
        [1e-3, 1e-2, 0.1, 1, 10, 60, 600], ["1 ms", "10 ms", "0.1 s", "1 s", "10 s", "1 min", "10 min"]
    )
    ax.minorticks_off()
    ax.set_xlabel("orders in the table (dashed: calculated)")
    ax.set_title("Time for five operations")
    save(fig, __file__, "growth")


def archive():
    copied = re.search(r"^INSERT 0 (\d+)\nB> UPDATE", NOTE, re.MULTILINE)[1]
    late = re.search(r"^B> UPDATE.*\nUPDATE (\d+)", NOTE, re.MULTILINE)[1]
    deleted = re.search(r"^DELETE (\d+)\nA> COMMIT", NOTE, re.MULTILINE)[1]
    fig, ax = plt.subplots(figsize=(9, 2.7))
    program = [
        (2, 24, f"copies {int(copied):,}\nfinished orders", "work"),
        (24, 56, "transaction still open", "idle"),
        (56, 80, f"deletes {int(deleted):,}\nfinished orders", "error"),
        (80, 91, "COMMIT", "commit"),
    ]
    clerk = [(30, 52, f"completes the last\n{late} open orders", "work")]
    sessions(ax, {"A": program, "B": clerk}, 100, [(68, f"{late} were never copied")])
    save(fig, __file__, "archive")


if __name__ == "__main__":
    use_style()
    growth()
    archive()
