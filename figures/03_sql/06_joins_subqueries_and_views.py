"""Figures for the note on joins."""

from cells import C, Table, page, step, words
from dbviz import save, tint, use_style
from matplotlib.patches import Rectangle

PEOPLE = [("Alice", 1), ("Bob", 2), ("Carol", 3)]
ORDERS = [(101, 1, "completed"), (102, 1, "open"), (103, 2, "completed")]


def pairs():
    """The join as the cells of a grid in which the condition is true."""
    fig, ax = page(112, 9.6)
    color = {"Alice": C.blue, "Bob": C.orange, "Carol": C.red}
    left, top, wide, high = 15, 3.4, 11, 1.7
    words(ax, left - 1, 2.7, "customers", 9.5, weight="bold", ha="right")
    words(ax, left + 1.5 * wide, 1.4, "orders", 9.5, weight="bold", ha="center")
    for i, (name, number) in enumerate(PEOPLE):
        y = top + high * i
        words(ax, left - 1, y + high / 2, f"{name}, {number}", 9.5, ha="right")
        for j, (order, buyer, _) in enumerate(ORDERS):
            fits = number == buyer
            face = tint(color[name], 0.35) if fits else "#f4f4f4"
            place = (left + wide * j, y)
            ax.add_patch(Rectangle(place, wide, high, facecolor=face, edgecolor="white", linewidth=2))
            text = f"{number} = {buyer}"
            words(ax, place[0] + wide / 2, y + high / 2, text, 9, C.ink if fits else "#a8a8a8", ha="center")
    for j, (order, buyer, _) in enumerate(ORDERS):
        words(ax, left + wide * (j + 0.5), 2.7, f"{order}, buyer {buyer}", 8.5, C.gray, ha="center")
    step(ax, (left + 3 * wide + 1.5, 5.5), (left + 3 * wide + 8.5, 5.5), "ON")
    rows = [("Alice", 101), ("Alice", 102), ("Bob", 103)]
    fill = {0: C.blue, 1: C.blue, 2: C.orange}
    Table(ax, 59, 2.7, ("name", "order_id"), rows, "JOIN", fill)
    Table(ax, 85, 2.7, ("name", "order_id"), [*rows, ("Carol", None)], "LEFT JOIN", fill | {3: C.red})
    words(ax, 85, 8.5, "in no pair, so filled up", 8.5, C.gray)
    save(fig, __file__, "pairs")


def where():
    """The same condition in WHERE and in ON."""
    fig, ax = page(112, 16)
    columns = ("name", "order_id", "status")
    joined = [
        ("Alice", 101, "completed"),
        ("Alice", 102, "open"),
        ("Bob", 103, "completed"),
        ("Carol", None, None),
    ]
    words(ax, 1, 0.8, "The condition in WHERE", 10.5, weight="bold")
    first = Table(ax, 1, 2.6, columns, joined, "all customers with their orders")
    second = Table(ax, 42, 2.6, columns, joined, "WHERE o.status = 'open'", {1: C.green}, [0, 2, 3])
    third = Table(ax, 83, 2.6, columns, joined[1:2], "result", {0: C.green})
    words(ax, 1, 9.2, "The condition in ON", 10.5, weight="bold")
    matched = Table(ax, 1, 11, columns, joined[:3], "pairs that fit", {1: C.green}, [0, 2])
    kept = [joined[1], ("Bob", None, None), ("Carol", None, None)]
    last = Table(ax, 83, 11, columns, kept, "result", {0: C.green, 1: C.red, 2: C.red})
    for a, b, y in ((first, second, 5), (second, third, 5), (matched, last, 13)):
        step(ax, (a.x + a.width + 1, y), (b.x - 1, y))
    middle = (matched.x + matched.width + last.x) / 2
    words(ax, middle, 12.4, "customers without a pair are added", 9, ha="center")
    save(fig, __file__, "where")


def twice():
    """Two lines times two payments."""
    fig, ax = page(118, 11.5)
    lines = Table(
        ax, 1, 1.8, ("line", "cents"), [(1, 3000), (2, 2500)], "lines of order 101", {0: C.blue, 1: C.blue}
    )
    paid = Table(
        ax,
        1,
        7,
        ("payment", "cents"),
        [(1, 4000), (2, 1500)],
        "payments of order 101",
        {0: C.orange, 1: C.orange},
    )
    rows = [(1, 3000, 1, 4000), (1, 3000, 2, 1500), (2, 2500, 1, 4000), (2, 2500, 2, 1500)]
    fill = {(r, c): C.blue if c < 2 else C.orange for r in range(4) for c in range(4)}
    joined = Table(
        ax,
        36,
        2.8,
        ("line", "cents", "payment", "cents"),
        rows,
        "the join: every line with every payment",
        fill,
    )
    total = joined.bottom + 0.9
    words(ax, joined.edges[2] - 0.8, total, "11000", 10, C.red, ha="right", weight="bold")
    words(ax, joined.edges[4] - 0.8, total, "11000", 10, C.red, ha="right", weight="bold")
    words(ax, 35, total, "SUM", 9, C.gray, ha="right")
    for table in (lines, paid):
        step(ax, (table.x + table.width + 1, table.y + 2), (35, 5.3))
    good = Table(
        ax,
        92,
        4.3,
        ("bought", "paid"),
        [(5500, 5500)],
        "add up first, then join",
        {(0, 0): C.blue, (0, 1): C.orange},
    )
    ax.plot([84, 84], [1, 10.5], color=C.light, lw=1.2)
    words(ax, good.x, 7.4, "one row per order", 9, C.gray)
    words(ax, good.x, 8.4, "on both sides", 9, C.gray)
    save(fig, __file__, "twice")


if __name__ == "__main__":
    use_style()
    pairs()
    where()
    twice()
