"""Figure for the note on querying: the documents of the small shop on their way through a pipeline."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, canvas, plt, save, tint, use_style

COLORS = {"Database Basics": C.blue, "SQL Practice": C.orange}


def card(ax, x, y, height, title, lines, width=17, faded=False):
    """A document with a heading and one colored strip per line."""
    edge = C.light if faded else C.gray
    ink = "#a8a8a8" if faded else C.ink
    ax.add_patch(plt.Rectangle((x, y - height), width, height, fc="white", ec=edge, lw=1.2, zorder=2))
    ax.text(x + 1, y - 1.9, title, fontsize=8.8, weight="bold", va="center", color=ink, zorder=3)
    for row, (book, text) in enumerate(lines):
        top = y - 3.9 - 3.7 * row
        color = tint(COLORS[book], 0.1 if faded else 0.28)
        ax.add_patch(plt.Rectangle((x + 0.7, top - 3), width - 1.4, 3, fc=color, ec="none", zorder=3))
        ax.text(x + 1.3, top - 1.6, text, fontsize=8.3, va="center", color=ink, zorder=4)


def pipeline():
    fig, ax = canvas(10.4, 3.9, (0, 107), (0, 40))
    stages = ["orders", "$match", "$unwind", "$group", "$sort"]
    left = [0, 22, 44, 66, 88]
    counts = [3, 2, 3, 2, 2]
    for x, name, count in zip(left, stages, counts):
        ax.text(x + 8.5, 38.5, name, ha="center", weight="bold", fontsize=11.5, color=C.ink, parse_math=False)
        ax.text(x + 8.5, 1, f"{count} documents", ha="center", fontsize=9.5, color=C.gray)
    for x in left[:-1]:
        arrow(ax, (x + 17.8, 20), (x + 21.2, 20))
    basics, practice = "Database Basics", "SQL Practice"
    two, one, bob = (basics, "Basics  2 × 1500"), (practice, "SQL  1 × 2500"), (practice, "SQL  2 × 2500")
    card(ax, 0, 35.5, 11.6, "101 completed", [two, one])
    card(ax, 0, 22, 7.9, "102 open", [(basics, "Basics  1 × 1500")], faded=True)
    card(ax, 0, 12.2, 7.9, "103 completed", [bob])
    card(ax, 22, 35.5, 11.6, "101 completed", [two, one])
    card(ax, 22, 12.2, 7.9, "103 completed", [bob])
    card(ax, 44, 35.5, 7.9, "101 completed", [two])
    card(ax, 44, 25.7, 7.9, "101 completed", [one])
    card(ax, 44, 12.2, 7.9, "103 completed", [bob])
    sums = {"basics": (basics, "2 copies  3000"), "practice": (practice, "3 copies  7500")}
    card(ax, 66, 30.5, 7.9, basics, [sums["basics"]])
    card(ax, 66, 18, 7.9, practice, [sums["practice"]])
    card(ax, 88, 30.5, 7.9, practice, [sums["practice"]])
    card(ax, 88, 18, 7.9, basics, [sums["basics"]])
    save(fig, __file__, "pipeline")


if __name__ == "__main__":
    use_style()
    pipeline()
