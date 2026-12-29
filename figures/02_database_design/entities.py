"""Draw entities and the lines between them, on a page of figures/03_sql/cells.py.

    fig, ax = page(80, 10)
    customer = Entity(ax, 1, 2, "customer", ["name", "email"])
    order = Entity(ax, 40, 2, "order", ["order_id", "date"], C.orange)
    relate(ax, customer.right(), order.left(), ONE, ANY, "places")

The marks at the end of a line say how many there can be: ONE, MAYBE (0 or 1), ANY (0 or more), SOME (1 or more).
"""

import sys
from pathlib import Path

from matplotlib.patches import Ellipse, Rectangle

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import CHAR, ROW, words
from dbviz import C, tint

ONE, MAYBE, ANY, SOME = "one", "maybe", "any", "some"


class Entity:
    """A box with a name and what is known about the thing. Attributes in `keys` are bold."""

    def __init__(self, ax, x, y, name, attributes=(), color=C.blue, width=None, keys=()):
        self.x, self.y = x, y
        self.width = width or max(len(text) for text in (name, *attributes)) + 4
        self.height = 1.3 + len(attributes) + (0.2 if attributes else 0)
        ax.add_patch(
            Rectangle((x, y), self.width, self.height, facecolor="white", edgecolor=color, lw=1.4, zorder=3)
        )
        ax.add_patch(
            Rectangle((x, y), self.width, 1.3, facecolor=tint(color, 0.22), edgecolor=color, lw=1.4, zorder=3)
        )
        words(ax, x + self.width / 2, y + 0.65, name, 10, weight="bold", ha="center")
        for row, text in enumerate(attributes):
            words(ax, x + 1.2, y + 1.95 + row, text, 9, weight="bold" if text in keys else "normal")

    def left(self, row=0.65):
        return self.x, self.y + row

    def right(self, row=0.65):
        return self.x + self.width, self.y + row

    def top(self, share=0.5):
        return self.x + share * self.width, self.y

    def bottom(self, share=0.5):
        return self.x + share * self.width, self.y + self.height


def end(ax, point, toward, number, color):
    """The mark at one end of a line. toward is the direction away from the entity, along one axis."""
    unit = [part * step for part, step in zip(toward, (1, CHAR / ROW))]  # one character, in both directions
    side = (0, CHAR / ROW) if toward[0] else (1, 0)

    def at(along, across=0):
        return [p + along * u + across * s for p, u, s in zip(point, unit, side)]

    def line(a, b):
        ax.plot(*zip(a, b), color=color, lw=1.5, zorder=5, solid_capstyle="round")

    if number in (ANY, SOME):
        for across in (-1.3, 1.3):
            line(at(2.6), at(0, across))
    else:
        line(at(1.5, -1.2), at(1.5, 1.2))
    if number in (ANY, MAYBE):
        middle = at(3.5 if number == ANY else 2.9)
        size = (1.7, 1.7 * CHAR / ROW)
        ax.add_patch(Ellipse(middle, *size, facecolor="white", edgecolor=color, lw=1.5, zorder=6))
    else:
        far = 3.3 if number == SOME else 2.5
        line(at(far, -1.2), at(far, 1.2))


def relate(ax, start, stop, at_start, at_stop, text="", color=C.gray, dy=-0.75):
    """A straight line between two entities, horizontal or vertical, with a mark at each end."""
    ax.plot(*zip(start, stop), color=color, lw=1.5, zorder=2)
    way = [(b > a) - (b < a) for a, b in zip(start, stop)]
    end(ax, start, way, at_start, color)
    end(ax, stop, [-part for part in way], at_stop, color)
    middle = [(a + b) / 2 for a, b in zip(start, stop)]
    if way[0]:
        words(ax, middle[0], middle[1] + dy, text, 9, C.ink, ha="center")
    else:
        words(ax, middle[0] + 1.8, middle[1], text, 9, C.ink)
