"""Figure for the note on primary and standby: two histories of one shop."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, save, use_style


def fork():
    fig, ax = canvas(9, 3.7, (-9, 104), (0, 42))
    first, second = 30, 10
    for level, name in ((first, "server 1"), (second, "server 2")):
        ax.text(-1, level, name, ha="right", va="center", fontsize=11, weight="bold", color=C.ink)
    ax.plot([0, 33], [first, first], color=C.blue, lw=2.5)
    ax.plot([56, 79], [first, first], color=C.blue, lw=2.5)
    ax.plot([0, 42], [second, second], color=C.blue, lw=2.5)
    ax.plot([42, 101], [second, second], color=C.orange, lw=2.5)
    ax.plot([88, 101], [first, first], color=C.orange, lw=2.5)
    ax.text(44.5, first, "no power", ha="center", va="center", fontsize=9, color=C.gray)
    ax.plot([19, 19], [3, 38], color=C.gray, lw=1, ls=":")
    ax.text(19, 39.5, "cable fails", ha="center", fontsize=9, color=C.ink)
    for x, level, text, color in (
        (4, first, "104\nAlice", C.blue),
        (4, second, "104\nAlice", C.blue),
        (22, first, "105\nAlice", C.red),
        (62, first, "106\nCarol", C.red),
        (54, second, "106\nBob", C.orange),
    ):
        box(ax, x, level - 4, 9, 8, text, color, 9)
    ax.plot(33, first, "x", color=C.red, ms=10, mew=2.5)
    ax.text(33, first + 5, "crash", ha="center", fontsize=9, color=C.ink)
    ax.plot(42, second, "o", color=C.orange, ms=8)
    ax.text(42, second - 6.2, "promoted", ha="center", fontsize=9, color=C.ink)
    ax.text(56, first + 5, "starts again", ha="center", fontsize=9, color=C.ink)
    ax.plot([79, 79], [first - 3, first + 3], color=C.red, lw=2.5)
    ax.text(73, 20.5, "105 and Carol's\n106 are lost", ha="center", va="center", fontsize=9, color=C.red)
    arrow(ax, (84, second + 0.8), (87.5, first - 0.8), color=C.orange)
    ax.text(88.5, 20, "pg_rewind", fontsize=10, color=C.ink, va="center")
    ax.text(8, 20, "timeline 1", color=C.blue, fontsize=10, ha="center", va="center", weight="bold")
    ax.text(68, second - 6.2, "timeline 2", color=C.orange, fontsize=10, ha="center", weight="bold")
    save(fig, __file__, "fork")


if __name__ == "__main__":
    use_style()
    fork()
