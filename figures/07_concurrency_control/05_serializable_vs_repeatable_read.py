"""Figures for the note on isolation levels: which accidents pass at which level, and the circle of arrows."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, box, plt, save, tint, use_style

NOTE = ROOT / "notes/07_concurrency_control/05_serializable_vs_repeatable_read.md"
COLUMNS = ["dirty read", "changed row", "phantom", "lost update", "write skew"]


def levels():
    """The three tables of the note as one grid."""
    tables = re.findall(r"\$ python -m anomalies\n +dirty read.*\n((?:.+\n)+?)```", NOTE.read_text())
    assert len(tables) == 3
    colors = {"yes": C.red, "no": C.green, "waited": C.blue, "refused": C.orange}
    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    y = 0
    for engine, table in zip(["PostgreSQL", "MySQL", "SQLite"], tables):
        ax.text(-2.05, y + 0.42, engine, fontsize=11, weight="bold", color=C.ink, va="center")
        y -= 0.95
        for line in table.splitlines():
            level, *cells = re.split(r" {2,}", line.strip())
            assert len(cells) == 5
            ax.text(
                -0.08,
                y + 0.42,
                level.strip("()").capitalize(),
                ha="right",
                va="center",
                fontsize=9.5,
                color=C.ink,
            )
            for x, cell in enumerate(cells):
                color = colors[cell]
                fill = color if cell == "yes" else tint(color, 0.2)
                ax.add_patch(plt.Rectangle((x + 0.03, y + 0.04), 0.94, 0.8, facecolor=fill, edgecolor="none"))
                text = "white" if cell == "yes" else C.ink
                ax.text(x + 0.5, y + 0.43, cell, ha="center", va="center", fontsize=9.5, color=text)
            y -= 0.88
        y -= 0.25
    for x, name in enumerate(COLUMNS):
        ax.text(x + 0.5, 0.45, name, ha="center", va="center", fontsize=10, color=C.ink)
    ax.set(xlim=(-2.1, 5.05), ylim=(y + 0.9, 0.95))
    ax.axis("off")
    save(fig, __file__, "levels")


def arrows():
    """Each of the two has read before the other has written."""
    fig, ax = plt.subplots(figsize=(8, 2.9))
    for y, name, color, order in ((20, "Alice", C.blue, 105), (0, "Bob", C.orange, 106)):
        ax.text(1, y + 4, name, fontsize=11, weight="bold", va="center", color=C.ink)
        box(ax, 11, y, 23, 8, "counts:\n1 open order", color, size=9.5)
        box(ax, 62, y, 20, 8, f"adds order {order}", color, size=9.5)
        ax.plot([34, 62], [y + 4] * 2, color=color, lw=1.2)
    style = {"arrowstyle": "-|>", "color": C.red, "lw": 1.8, "shrinkA": 2, "shrinkB": 2}
    ax.annotate("", (61.5, 6.5), (34.5, 21.5), arrowprops=style)
    ax.annotate("", (61.5, 21.5), (34.5, 6.5), arrowprops=style)
    for y, text in (
        (16.6, "Bob did not see 105: he is before Alice"),
        (11.4, "Alice did not see 106: she is before Bob"),
    ):
        ax.text(56, y, text, fontsize=9, va="center", color=C.red)
    ax.set(xlim=(0, 104), ylim=(-1, 29))
    ax.axis("off")
    save(fig, __file__, "arrows")


if __name__ == "__main__":
    use_style()
    levels()
    arrows()
