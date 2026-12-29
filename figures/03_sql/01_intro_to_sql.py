"""Figures for the introduction to SQL."""

from cells import C, Table, link, page, step, words
from dbviz import save, tint, use_style
from matplotlib.patches import Rectangle

BOOKS = [
    (10, "Database Basics", 1500, 5),
    (20, "SQL Practice", 2500, 8),
    (30, "History of Computing", 1800, 0),
]


def shop():
    """The four tables with a line from every reference to the row that it names."""
    fig, ax = page(132, 13.6)
    owner = [C.blue, C.blue, C.orange]
    people = [(1, "Alice"), (2, "Bob"), (3, "Carol")]
    customers = Table(ax, 1, 1.6, ("customer_id", "name"), people, "customers", {0: C.blue, 1: C.orange})
    days = [
        (101, 1, "2025-01-10", "completed"),
        (102, 1, "2025-01-12", "open"),
        (103, 2, "2025-01-12", "completed"),
    ]
    columns = ("order_id", "customer_id", "order_date", "status")
    orders = Table(ax, 27, 1.6, columns, days, "orders", dict(enumerate(owner)))
    lines = [(101, 1, 10, 2, 1500), (101, 2, 20, 1, 2500), (102, 1, 10, 1, 1500), (103, 1, 20, 2, 2500)]
    columns = ("order_id", "line_number", "product_id", "quantity", "unit_price_cents")
    colors = {0: C.blue, 1: C.blue, 2: C.blue, 3: C.orange}
    items = Table(ax, 75, 4.6, columns, lines, "order_items", colors, widths=(9.6, 11.4, 11, 9.4, 14.8))
    books = Table(ax, 13, 9.2, ("product_id", "title", "price_cents", "stock"), BOOKS, "products")
    for order, customer in enumerate((0, 0, 1)):
        link(ax, customers.right(customer), orders.left(order), owner[order])
    for item, (order, product) in enumerate(((0, 0), (0, 1), (1, 0), (2, 1))):
        link(ax, orders.right(order), items.left(item), owner[order])
        link(ax, books.right(product), items.left(item), C.gray, 1.1, linestyle=":")
    save(fig, __file__, "shop")


def steps():
    """The first query, one clause after the other."""
    fig, ax = page(125, 13.6)
    columns = ("title", "price_cents", "stock")
    rows = [row[1:] for row in BOOKS]
    first = Table(ax, 1, 3, columns, rows, "1. FROM products")
    second = Table(ax, 47, 3, columns, rows, "2. WHERE stock > 0", {(0, 2): C.green, (1, 2): C.green}, [2])
    short = [row[:2] for row in rows]
    third = Table(ax, 93, 3, columns[:2], short[:2], "3. SELECT title, price_cents")
    Table(ax, 93, 10, columns[:2], [short[1], short[0]], "4. ORDER BY price_cents DESC")
    step(ax, (first.x + first.width + 0.8, 5.5), (46.2, 5.5))
    step(ax, (second.x + second.width + 0.8, 5.5), (92.2, 5.5))
    step(ax, (106, third.bottom + 0.3), (106, 9))
    words(ax, 47, 8.1, "The row with stock 0 fails the condition", 9, C.gray)
    words(ax, 47, 9.1, "and takes no part in what follows.", 9, C.gray)
    save(fig, __file__, "steps")


def unknown():
    """The truth tables of AND, OR and NOT with the third value."""
    fig, ax = page(88, 7)
    names = ["true", "false", "NULL"]
    color = {"true": C.green, "false": C.gray, "NULL": C.red}

    def both(a, b):
        return "false" if "false" in (a, b) else "NULL" if "NULL" in (a, b) else "true"

    def either(a, b):
        return "true" if "true" in (a, b) else "NULL" if "NULL" in (a, b) else "false"

    for x, title, rule in ((12, "AND", both), (56, "OR", either)):
        words(ax, x - 1, 1.2, title, 11, weight="bold", ha="right")
        for i, a in enumerate(names):
            words(ax, x + 4.5 + 9 * i, 1.2, a, 9.5, C.gray, ha="center")
            words(ax, x - 1, 2.75 + 1.5 * i, a, 9.5, C.gray, ha="right")
            for j, b in enumerate(names):
                value = rule(a, b)
                place = (x + 9 * j, 2 + 1.5 * i)
                style = {"facecolor": tint(color[value], 0.25), "edgecolor": "white", "linewidth": 2}
                ax.add_patch(Rectangle(place, 9, 1.5, **style))
                words(ax, place[0] + 4.5, place[1] + 0.75, value, 9.5, ha="center")
    save(fig, __file__, "unknown")


if __name__ == "__main__":
    use_style()
    shop()
    steps()
    unknown()
