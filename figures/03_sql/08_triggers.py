"""Figures for the note on triggers."""

import re
from pathlib import Path

from cells import C, Table, page, step, words
from dbviz import plt, save, use_style

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/08_triggers.md"


def rows():
    """Three rows are updated, one of them passes WHEN."""
    fig, ax = page(112, 7.4)
    changed = [(10, 1500, 1800), (20, 2500, 2500), (30, 1800, 1800)]
    left = Table(ax, 1, 2.4, ("product_id", "old", "new"), changed, "UPDATE 3", {0: C.orange})
    right = Table(
        ax, 71, 2.4, ("product_id", "old_cents", "new_cents"), changed[:1], "price_changes", {0: C.orange}
    )
    start, end = left.x + left.width + 1.5, right.x - 1.5
    step(ax, (start, left.right(0)[1]), (end, left.right(0)[1]), "1500 <> 1800, the trigger runs")
    for r, text in ((1, "2500 <> 2500 is false"), (2, "1800 <> 1800 is false")):
        words(ax, start + 1, left.right(r)[1], text, 9, C.gray)
    save(fig, __file__, "rows")


def cost():
    """Time of the UPDATE and of its trigger, read from the two plans in the note."""
    text = NOTE.read_text()
    update = [
        float(t) for t in re.findall(r"^ Update on products \(actual time=\S+?\.\.(\S+) ", text, re.MULTILINE)
    ]
    trigger = [float(t) for t in re.findall(r"^ Trigger \w+: time=(\S+) calls", text, re.MULTILINE)]
    fig, ax = plt.subplots(figsize=(8, 1.9))
    labels = ("FOR EACH ROW\n100,000 calls", "FOR EACH STATEMENT\n1 call")
    ax.barh([1, 0], update, 0.55, color=C.blue, label="the UPDATE itself")
    ax.barh([1, 0], trigger, 0.55, left=update, color=C.orange, label="its trigger")
    ax.set_yticks([1, 0], labels)
    ax.set_xlabel("milliseconds")
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), frameon=False)
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    rows()
    cost()
