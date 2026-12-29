"""Figures for the note on auditing: the chain of hashes, and where a deleted address remains."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/11_security_best_practices/10_auditing_compliance_and_data_governance.md"


def chain():
    text = NOTE.read_text()
    hashes = [h[:6] for h in re.findall(r"^ +[1-9] \| ([0-9a-f]{12})$", text, re.MULTILINE)]
    last = re.search(r"^ +0 \| ([0-9a-f]{12})$", text, re.MULTILINE)[1][:6]
    fig, ax = canvas(9.2, 3.9, x=(0, 112), y=(0, 45))
    states = [
        ("as written", hashes, None),
        ("entry 1 changed", hashes, 0),
        ("calculated anew", ["new"] * (len(hashes) - 1) + [last], None),
    ]
    for row, (name, values, changed) in enumerate(states):
        y = 31 - 13.5 * row
        ax.text(0, y + 3.8, name, weight="bold", fontsize=10.5, va="center")
        for i, value in enumerate(values):
            forged = i == 0 and row > 0
            color = C.orange if forged else C.blue
            box(ax, 22 + 17 * i, y, 13, 7.6, f"entry {i + 1}\n{value}", color=color, size=9)
            if i:
                arrow(ax, (22 + 17 * i - 4, y + 3.8), (22 + 17 * i, y + 3.8))
        if changed is not None:
            ax.text(28.5, y - 2.2, "does not fit its hash", ha="center", fontsize=9, color=C.red)
        good = values[-1] == hashes[-1]
        ax.text(
            90,
            y + 3.8,
            f"{'=' if good else '\N{NOT EQUAL TO}'}  {hashes[-1]} on paper",
            va="center",
            fontsize=10,
            color=C.green if good else C.red,
            weight="bold",
        )
    save(fig, __file__, "chain")


def remains():
    output = re.search(r"\$ python -m what_remains\n(.*?)\n```", NOTE.read_text(), re.DOTALL)[1].split("\n")
    states = re.split(r" {2,}", output[0].strip())
    fig, ax = canvas(8.6, 4.0, x=(0, 105), y=(0, 50))
    for column, state in enumerate(states):
        ax.text(38 + 14 * column, 47, state, ha="center", va="center", fontsize=9.5, color=C.gray)
    for row, line in enumerate(output[1:]):
        name, *cells = re.split(r" {2,}", line.strip())
        y = 38 - 6.2 * row
        ax.text(0, y + 2.6, name, va="center", fontsize=10)
        for column, cell in enumerate(cells):
            color = C.red if cell == "found" else C.green
            x = 31.4 + 14 * column
            ax.add_patch(plt.Rectangle((x, y), 13.2, 5.2, facecolor=tint(color, 0.24), lw=0))
            word = "found" if cell == "found" else "gone"
            ax.text(x + 6.6, y + 2.5, word, ha="center", va="center", fontsize=9)
    save(fig, __file__, "remains")


if __name__ == "__main__":
    use_style()
    chain()
    remains()
