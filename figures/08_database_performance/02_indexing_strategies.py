"""Figures for the note on choosing indexes for a workload, drawn from the output in the note."""

import itertools
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = ROOT / "notes/08_database_performance/02_indexing_strategies.md"
ORDERS_A_DAY = 1_800
QUESTIONS = {
    "account page": C.blue,
    "sold copies": C.orange,
    "packing list": C.aqua,
    "one day": C.violet,
    "one order": C.gray,
}


def numbers(line):
    return [float(n.replace(",", "")) for n in re.findall(r"[\d,.]+", line)]


def reads():
    """The names of the steps, and for each question the times a day and the pages after each step."""
    block = re.search(
        r"^pages for one +a day +(.*)\n((?:.*\n)*?)pages in a day (.*)$", NOTE.read_text(), re.MULTILINE
    )
    steps = re.split(r"\s{2,}|\s(?=\+)", block[1].strip())
    table = {line[:18].strip(): numbers(line[18:]) for line in block[2].splitlines()}
    return steps, {name: (row[0], row[1:]) for name, row in table.items()}, numbers(block[3])


def day(steps, table):
    fig, ax = plt.subplots(figsize=(8.6, 3.5))
    ys = range(len(steps))
    left = [0.0] * len(steps)
    for name, color in QUESTIONS.items():
        times, row = table[name]
        width = [times * pages / 1e6 for pages in row]
        ax.barh(ys, width, 0.62, left=left, color=tint(color, 0.85), label=name)
        left = [a + b for a, b in zip(left, width, strict=True)]
    for y, total in enumerate(left):
        ax.text(
            total + 2,
            y,
            f"{total:.0f} million" if total > 2 else f"{total:.1f} million",
            va="center",
            fontsize=10,
        )
    ax.set_yticks(ys, steps)
    ax.invert_yaxis()
    ax.set(xlim=(0, 205), xlabel="pages read on a day, in millions")
    ax.grid(visible=False, axis="y")
    ax.legend(loc="lower right", frameon=False, fontsize=10)
    save(fig, __file__, "day")


def balance(steps, totals):
    """Saved: the difference of the daily totals. Spent: visited pages and twice the changed ones."""
    writes = re.search(r"^indexes besides.*\n((?:.*\n)*?)```", NOTE.read_text(), re.MULTILINE)[1].splitlines()
    cost = [numbers(line[35:]) for line in writes]
    saved = [a - b for a, b in itertools.pairwise(totals)]
    spent = [
        ORDERS_A_DAY * (now[0] - before[0] + 2 * (now[1] - before[1]))
        for before, now in itertools.pairwise(cost)
    ]
    for step, plus, minus in zip(steps[1:], saved, spent, strict=True):
        print(
            f"{step:20} saved {plus:>13,.0f}  spent {minus:>8,.0f}  ratio {plus / minus:>9,.1f}  limit {plus / minus * ORDERS_A_DAY:,.0f}"
        )
    fig, ax = plt.subplots(figsize=(8.6, 3.3))
    for y, (plus, minus) in enumerate(zip(saved, spent, strict=True)):
        ax.plot([plus, minus], [y, y], color=C.gray if plus > minus else C.red, lw=2, zorder=1)
    ax.scatter(saved, range(len(saved)), s=70, color=C.blue, zorder=3, label="saved by the questions")
    ax.scatter(spent, range(len(spent)), s=70, color=C.orange, zorder=3, label="spent for 1,800 orders")
    ax.set_yticks(range(len(saved)), steps[1:])
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set(xlim=(1e3, 4e8), xlabel="pages a day", ylim=(len(saved) - 0.5, -0.6))
    ax.grid(visible=False, axis="y")
    ax.legend(loc="lower right", frameon=False, fontsize=10)
    save(fig, __file__, "balance")


if __name__ == "__main__":
    use_style()
    labels, questions, sums = reads()
    day(labels, questions)
    balance(labels, sums)
