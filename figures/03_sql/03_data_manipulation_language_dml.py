"""Figures for the note on changing rows."""

from cells import C, Table, link, page, step, words
from dbviz import save, use_style

LINES = [(101, 1, 10), (101, 2, 20), (102, 1, 10), (103, 1, 20)]


def subquery():
    """The column of the subquery that comes from the outer row."""
    fig, ax = page(113, 13.5)
    carol = [(3, "Carol", "carol@example.com")]
    inner = Table(ax, 48, 1.6, ("customer_id", "name", "email"), carol, "inside: customers", {0: C.orange})
    words(ax, inner.x + inner.width + 1.5, 2.6, "no column order_id here,", 9, C.gray)
    words(ax, inner.x + inner.width + 1.5, 3.6, "so look outside", 9, C.gray)
    columns = ("order_id", "line_number", "product_id")
    outer = Table(ax, 1, 8, columns, LINES, "outside: order_items", {(row, 0): C.blue for row in range(4)})
    found = Table(
        ax,
        48,
        8,
        ("the subquery returns",),
        [(row[0],) for row in LINES],
        "",
        dict.fromkeys(range(4), C.blue),
    )
    tests = [(f"{row[0]} IN ({row[0]})", "true", "deleted") for row in LINES]
    fill = {(row, column): C.red for row in range(4) for column in (1, 2)}
    Table(ax, 79, 8, ("the condition", "", ""), tests, "", fill)
    for row in range(4):
        step(ax, (outer.x + outer.width + 0.5, 9.5 + row), (47.5, 9.5 + row))
        step(ax, (found.x + found.width + 0.5, 9.5 + row), (78.5, 9.5 + row))
    ax.annotate(
        "",
        (54, 7.8),
        (54, 3.9),
        arrowprops={"arrowstyle": "-|>", "color": C.orange, "lw": 1.6},
    )
    words(ax, 55.5, 5.9, "one row for Carol, so one answer for each line", 9)
    save(fig, __file__, "subquery")


def upsert():
    """Two delivered books meet the table."""
    fig, ax = page(125, 8.4)
    delivered = [(10, 1500, 3), (60, 2200, 6)]
    columns = ("product_id", "price_cents", "stock")
    parcel = Table(ax, 1, 2, columns, delivered, "the parcel (excluded)", {0: C.blue, 1: C.orange})
    before = [(10, 1700, 5), (20, 2500, 8), (30, 1800, 0)]
    old = Table(ax, 46, 2, columns, before, "products before", {0: C.blue})
    after = [(10, 1700, "5 + 3 = 8"), (20, 2500, 8), (30, 1800, 0), (60, 2200, 6)]
    new = Table(
        ax, 86, 2, columns, after, "products after", {(0, 2): C.blue, 3: C.orange}, widths=(12, 12, 13)
    )
    link(ax, parcel.right(0), old.left(0), C.blue, 2)
    words(ax, 39.5, 2.6, "same key", 9, ha="center")
    link(ax, parcel.right(1), (44, 7.6), C.orange, 2)
    ax.plot([44, 78], [7.6, 7.6], color=C.orange, lw=2, zorder=5)
    link(ax, (78, 7.6), new.left(3), C.orange, 2)
    words(ax, 61, 7, "no row with this key", 9, ha="center")
    link(ax, old.right(0), new.left(0), C.blue, 2)
    save(fig, __file__, "upsert")


if __name__ == "__main__":
    use_style()
    subquery()
    upsert()
