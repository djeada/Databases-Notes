"""Figure for the note on MongoDB: what one index changes for a million orders."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/12_database_engines/04_mongodb.md"


def lookups():
    text = NOTE.read_text()
    documents = [int(n) for n in re.findall(r"keys, (\d+) documents, 7 returned", text)[:2]]
    table = re.findall(r"^with(?:out)? index +([\d.,]+) +([\d.,]+) ms", text, re.MULTILINE)
    rates, sales = zip(*[[float(n.replace(",", "")) for n in row] for row in table])
    panels = (
        ("documents examined\nfor one lookup", documents, "{:,.0f}"),
        ("lookups per second\nby four clients", rates, "{:,.0f}"),
        ("one sale in the\nmeantime", sales, "{:.0f} ms"),
    )
    fig, axes = plt.subplots(1, 3, figsize=(9.4, 2.3), sharey=True)
    for ax, (title, values, form) in zip(axes, panels):
        ax.barh([1, 0], values, 0.6, color=[C.red, C.blue])
        for y, value in zip((1, 0), values):
            ax.text(value + 0.03 * max(values), y, form.format(value), va="center", fontsize=11, color=C.ink)
        ax.set_title(title, fontsize=11)
        ax.set(xlim=(0, 1.42 * max(values)), ylim=(-0.5, 1.5), xticks=[], yticks=[1, 0])
        ax.set_yticklabels(["without index", "with index"])
        ax.tick_params(axis="y", length=0)
        ax.grid(visible=False)
        ax.spines["bottom"].set_visible(False)
    save(fig, __file__, "lookups")


if __name__ == "__main__":
    use_style()
    lookups()
