"""Figures for the reading evenings: what the first version cannot say, and the model after the questions."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, step, words
from dbviz import C, save, use_style
from entities import ANY, MAYBE, ONE, SOME, Entity, end, relate


def first():
    fig, ax = page(114, 9.4)
    lines = [(1, "Alice"), (1, "Carol"), (1, "Bob"), (1, "Carol")]
    fill = {(1, 1): C.orange, (3, 1): C.orange}
    table = Table(ax, 26, 2, ("evening_id", "name"), lines, "first_signups", fill, gone=[2])
    Table(
        ax,
        58,
        2,
        ("evening_id", "title", "evening_date"),
        [(1, "An Evening with SQL", "2025-02-07")],
        "first_evenings",
    )
    left, right = table.x - 0.8, table.x + table.width + 0.8
    words(ax, 1, 5.5, "One Carol who clicked", 9.5, C.orange)
    words(ax, 1, 6.5, "twice, or two people?", 9.5, C.orange)
    step(ax, (20, 5.8), (left, 4.6), color=C.orange)
    step(ax, (20, 6.2), (left, 6.5), color=C.orange)
    words(ax, 55, 6, "Bob has cancelled. After the DELETE", 9.5, C.red)
    words(ax, 55, 7, "nobody knows that he ever signed up.", 9.5, C.red)
    step(ax, (54, 6), (right, 5.5), color=C.red)
    words(ax, 105, 2.5, "chairs?", 9.5, C.violet)
    words(ax, 105, 3.5, "room?", 9.5, C.violet)
    words(ax, 26, 8.6, "And to which address do we write if the author falls ill?", 9.5, C.violet)
    save(fig, __file__, "first")


def model():
    fig, ax = page(98, 12.2)
    customer = Entity(ax, 1, 1, "customer", ["name", "e-mail address"], C.orange, 18)
    signup = Entity(ax, 40, 1, "sign-up", ["time of cancelling", "has come?"], C.blue, 20)
    evening = Entity(ax, 81, 1, "evening", ["title", "beginning"], C.aqua, 16)
    chair = Entity(ax, 40, 8.6, "chair", ["number"], C.violet, 20)
    relate(ax, customer.right(), signup.left(), ONE, ANY, "makes")
    relate(ax, signup.right(), evening.left(), ANY, ONE, "is for")
    relate(ax, signup.bottom(), chair.top(), MAYBE, MAYBE, "gets")
    x, y = evening.bottom()
    ax.plot((x, x, chair.right()[0]), (y, 9.25, 9.25), color=C.gray, lw=1.5)
    end(ax, (x, y), (0, 1), ONE, C.gray)
    end(ax, chair.right(), (1, 0), SOME, C.gray)
    words(ax, 74, 8.5, "has", 9, ha="center")
    save(fig, __file__, "model")


if __name__ == "__main__":
    use_style()
    first()
    model()
