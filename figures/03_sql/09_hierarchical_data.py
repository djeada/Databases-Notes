"""Figures for the note on trees."""

import re
from pathlib import Path

from cells import C, Table, page, step, words
from dbviz import plt, save, tint, use_style
from matplotlib.patches import Rectangle

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/09_hierarchical_data.md"
NAMES = {1: "Books", 2: "Computing", 3: "Fiction", 4: "Databases", 5: "Programming", 6: "SQL"}
PARENT = {2: 1, 3: 1, 4: 2, 5: 2, 6: 4}
PATH = {1: "/1/", 2: "/1/2/", 3: "/1/3/", 4: "/1/2/4/", 5: "/1/2/5/", 6: "/1/2/4/6/"}
INTERVAL = {1: (1, 12), 2: (2, 9), 3: (10, 11), 4: (3, 6), 5: (7, 8), 6: (4, 5)}
ROUND = (C.blue, C.orange, C.green)


def node_box(ax, x, y, width, height, text, color):
    """A box around the point x, y."""
    corner = (x - width / 2, y - height / 2)
    ax.add_patch(
        Rectangle(corner, width, height, facecolor=tint(color, 0.3), edgecolor=color, lw=1.1, zorder=2)
    )
    words(ax, x, y, text, 8.8, ha="center")


def tree(ax, x, y, width, height, label, color):
    """Draw the six categories; label and color are functions of the node."""
    place = {1: (1.75, 0), 2: (1, 1), 3: (2.5, 1), 4: (0.5, 2), 5: (1.5, 2), 6: (0.5, 3)}
    place = {node: (x + width * a, y + height * b) for node, (a, b) in place.items()}
    for node, parent in PARENT.items():
        (x1, y1), (x2, y2) = place[parent], place[node]
        ax.plot([x1, x2], [y1 + 0.8, y2 - 0.8], color=C.gray, lw=1.1, zorder=1)
    for node, (a, b) in place.items():
        node_box(ax, a, b, 0.92 * width, 1.8, label(node), color(node))


def rounds():
    """The rounds of the recursive query."""
    fig, ax = page(116, 14.2)
    colors = {2: ROUND[0], 4: ROUND[1], 5: ROUND[1], 6: ROUND[2]}
    tree(ax, 0, 2, 16, 3.4, lambda n: f"{n}  {NAMES[n]}", lambda n: colors.get(n, C.light))
    found = ([(2, "Computing", 0)], [(4, "Databases", 1), (5, "Programming", 1)], [(6, "SQL", 2)], [])
    titles = (
        "round 0: the start",
        "round 1: children of 2",
        "round 2: children of 4, 5",
        "round 3: children of 6",
    )
    y = 1.4
    for i, (rows, title) in enumerate(zip(found, titles)):
        words(ax, 52, y + 0.5, title, 9.5, weight="bold")
        if rows:
            Table(ax, 80, y, ("category_id", "name", "depth"), rows, "", dict.fromkeys(range(2), ROUND[i]))
            step(ax, (54, y + 1.2), (54, y + 2.9), "")
        else:
            words(ax, 80, y + 0.5, "nothing, so the query ends", 9.5, C.red)
        y += len(rows) + 2.4 if i != 0 else 3.4
    save(fig, __file__, "rounds")


def shapes():
    """The tree with paths, with intervals, and as a list of pairs."""
    fig, ax = page(128, 15.6)
    words(ax, 1, 0.8, "a path in every node", 10, weight="bold")
    tree(
        ax,
        0,
        3,
        13.5,
        3.4,
        lambda n: f"{NAMES[n]}\n{PATH[n]}",
        lambda n: C.blue if n in (2, 4, 5, 6) else C.light,
    )
    words(ax, 46, 0.8, "two numbers in every node", 10, weight="bold")
    level = {1: 0, 2: 1, 3: 1, 4: 2, 5: 2, 6: 3}
    scale = 3.6
    for node, (left, right) in INTERVAL.items():
        a, b = 43.5 + scale * left, 43.5 + scale * right
        y = 3 + 3.2 * level[node]
        color = C.blue if node in (2, 4, 5, 6) else C.gray
        node_box(ax, (a + b) / 2, y, b - a + 0.9 * scale, 1.1, "", color)
        words(ax, (a + b) / 2, y - 1.1, NAMES[node], 8.5, ha="center")
        for x, number in ((a, left), (b, right)):
            words(ax, x, y, str(number), 9, ha="center")
    words(ax, 97, 0.8, "all pairs in a table", 10, weight="bold")
    for k, node in enumerate(range(1, 7)):
        way, pairs = node, []
        while way:
            pairs.append((way, node))
            way = PARENT.get(way)
        for j, pair in enumerate(reversed(pairs)):
            blue = pair[0] == 2
            node_box(
                ax,
                100.2 + 7.2 * j,
                3 + 1.75 * k,
                6.4,
                1.4,
                f"{pair[0]}, {pair[1]}",
                C.blue if blue else C.light,
            )
    words(ax, 1, 15.2, "blue: what is read to find everything below Computing", 9, C.gray)
    save(fig, __file__, "shapes")


def cost():
    """Rows written, read from the table in the note."""
    lines = re.findall(
        r"^(parent|path|interval|pairs) +[\d.]+ +([\d,]+) +([\d,]+) ", NOTE.read_text(), re.MULTILINE
    )
    labels = [name for name, _, _ in lines]
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.3), sharey=True)
    for ax, title, column in zip(axes, ("To add one leaf", "To move a branch of 1,365 nodes"), (1, 2)):
        values = [int(line[column].replace(",", "")) for line in lines]
        positions = range(len(values), 0, -1)
        ax.barh(positions, values, 0.6, color=C.blue, left=0)
        ax.set(xscale="log", xlim=(0.7, 1.5e6), title=title, xlabel="rows written")
        ax.set_yticks(list(positions), labels)
        ax.set_xticks([1, 100, 10_000], ["1", "100", "10,000"])
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
        for y, value in zip(positions, values):
            ax.text(value * 1.25, y, f"{value:,}", va="center", fontsize=9.5)
    fig.tight_layout()
    save(fig, __file__, "cost")


if __name__ == "__main__":
    use_style()
    rounds()
    shapes()
    cost()
