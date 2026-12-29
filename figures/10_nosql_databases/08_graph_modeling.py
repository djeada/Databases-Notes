"""Figures for the note on graph modeling."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/10_nosql_databases/08_graph_modeling.md").read_text()


def shop():
    nodes = {
        "Alice": (7, 23, C.blue, 6),
        "Bob": (93, 23, C.blue, 6),
        "102": (28, 35, C.gray, 5),
        "101": (28, 13, C.gray, 5),
        "103": (76, 13, C.gray, 5),
        "Database\nBasics": (52, 32, C.orange, 7.5),
        "SQL\nPractice": (52, 9, C.orange, 7.5),
    }
    lines = [
        ("Alice", "102", "PLACED", False),
        ("Alice", "101", "PLACED", True),
        ("Bob", "103", "PLACED", True),
        ("102", "Database\nBasics", "CONTAINS", False),
        ("101", "Database\nBasics", "CONTAINS", False),
        ("101", "SQL\nPractice", "CONTAINS", True),
        ("103", "SQL\nPractice", "CONTAINS", True),
    ]
    fig, ax = canvas(8.8, 3.9, (0, 100), (0, 44.3))
    ax.set_aspect("equal")
    for start, end, text, on_path in lines:
        (x1, y1, _, r1), (x2, y2, _, r2) = nodes[start], nodes[end]
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        color = C.red if on_path else C.gray
        ax.annotate(
            "",
            (x2 - ux * (r2 + 0.4), y2 - uy * (r2 + 0.4)),
            (x1 + ux * r1, y1 + uy * r1),
            arrowprops={
                "arrowstyle": "-|>",
                "color": color,
                "lw": 2.4 if on_path else 1.3,
                "shrinkA": 0,
                "shrinkB": 0,
            },
        )
        middle = (r1 + length - r2) / 2
        side = -1 if ux > 0 else 1
        angle = np.degrees(np.arctan2(uy * -side, ux * -side))
        ax.text(
            x1 + ux * middle + side * uy * 1.7,
            y1 + uy * middle - side * ux * 1.7,
            text,
            ha="center",
            va="center",
            rotation=angle,
            rotation_mode="anchor",
            fontsize=8,
            color=color,
        )
    for name, (x, y, color, radius) in nodes.items():
        ax.add_patch(
            plt.Circle((x, y), radius, facecolor=tint(color, 0.16), edgecolor=color, lw=1.6, zorder=3)
        )
        ax.text(x, y, name, ha="center", va="center", fontsize=9.5, color=C.ink, zorder=4)
    save(fig, __file__, "shop")


def paths():
    counted = [
        [int(part.replace(",", "")) for part in row]
        for row in re.findall(r"^ +(\d)  +([\d,]+)  +([\d,]+)$", NOTE, re.MULTILINE)
    ]
    timed = re.findall(r"^ +(\d)  +[\d,]+  +([\d.]+)  +([\d.]+)$", NOTE, re.MULTILINE)
    steps, number, people = zip(*counted)
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.2, 3.9))
    left.plot(steps, number, "o-", color=C.red)
    left.plot(steps, people, "o-", color=C.blue)
    left.text(5.85, 7e5, "paths with so many steps", color=C.red, ha="right", fontsize=10)
    left.text(6.1, 1.35e4, "people within\nso many steps", color=C.blue, ha="right", va="top", fontsize=10)
    left.set(yscale="log", xlabel="steps from Alice", ylim=(3, 2e6), xlim=(0.8, 6.3))
    left.set_title("Paths multiply, people run out")
    taken = {"Neo4j": (C.green, 1), "PostgreSQL": (C.violet, 2)}
    for name, (color, column) in taken.items():
        right.plot(
            [int(row[0]) for row in timed],
            [float(row[column]) for row in timed],
            "o-",
            color=color,
            label=name,
        )
    right.set(yscale="log", xlabel="at most so many steps", ylabel="milliseconds", xlim=(0.8, 6.3))
    right.set_title("Time for “who is within k steps?”")
    right.legend(loc="upper left")
    for ax in (left, right):
        ax.set_xticks(steps)
    fig.tight_layout(w_pad=3)
    save(fig, __file__, "paths")


if __name__ == "__main__":
    use_style()
    shop()
    paths()
