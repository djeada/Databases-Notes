"""Figures for normalization: what each column is a fact about, the rules in the data, and a bad cut."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, words
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/02_database_design/02_normalization.md"
ALICE, BOB = (1, "Alice", "alice@example.com"), (2, "Bob", "bob@example.com")
BASICS, PRACTICE = (10, "Database Basics"), (20, "SQL Practice")


def facts():
    """The bad table with one color for each thing that a column is a fact about, and the four good ones."""
    fig, ax = page(113, 18.2)
    columns = ("order_id", "order_date", "customer_id", "name", "email", "product_id", "title", "copies")
    kinds = (C.blue, C.blue, C.orange, C.orange, C.orange, C.aqua, C.aqua, C.violet)
    rows = [
        (101, "2025-01-10", *ALICE, *BASICS, 2),
        (101, "2025-01-10", *ALICE, *PRACTICE, 1),
        (102, "2025-01-12", *ALICE, *BASICS, 1),
        (103, "2025-01-12", *BOB, *PRACTICE, 2),
    ]
    table = Table(
        ax, 1, 2.6, columns, rows, "", {(r, c): kind for r in range(4) for c, kind in enumerate(kinds)}
    )
    words(ax, 1, 0.7, "sales", 9.5, weight="bold")
    for text, first, last, color in [
        ("about the order", 0, 1, C.blue),
        ("about the customer", 2, 4, C.orange),
        ("about the book", 5, 6, C.aqua),
        ("about both", 7, 7, C.violet),
    ]:
        left, right = table.edges[first], table.edges[last + 1]
        ax.plot((left + 0.4, right - 0.4), (2.25, 2.25), color=color, lw=2.5)
        words(ax, (left + right) / 2, 1.6, text, 9.5, ha="center")
    repeated = [
        (1, 0),
        (1, 1),
        (1, 2),
        (1, 3),
        (1, 4),
        (2, 2),
        (2, 3),
        (2, 4),
        (2, 5),
        (2, 6),
        (3, 5),
        (3, 6),
    ]
    for row, column in repeated:
        x = (table.edges[column], table.edges[column + 1])
        ax.fill_between(x, 3.6 + row, 4.6 + row, color=kinds[column], alpha=0.28, lw=0, zorder=4)

    def small(x, title, names, content, color, keys=(), y=9.8):
        fill = {
            (r, c): keys.get(c, color) if keys else color
            for r in range(len(content))
            for c in range(len(names))
        }
        return Table(ax, x, y, names, content, title, fill).width

    x = 1
    x += small(x, "purchases", ("order_id", "order_date", "customer_id"),
                     [(101, "2025-01-10", 1), (102, "2025-01-12", 1), (103, "2025-01-12", 2)], C.blue, {2: C.orange})  # fmt: skip
    x += 4
    small(x, "books", ("product_id", "title"), [BASICS, PRACTICE], C.aqua, y=14.8)
    x += 4 + small(x, "people", ("customer_id", "name", "email"), [ALICE, BOB], C.orange)
    lines = [(101, 10, 2), (101, 20, 1), (102, 10, 1), (103, 20, 2)]
    small(x, "lines", ("order_id", "product_id", "copies"), lines, C.violet, {0: C.blue, 1: C.aqua})
    save(fig, __file__, "facts")


def rules():
    """The grid of the program, read from the output in the note."""
    lines = NOTE.read_text().split("python -m dependencies\n")[1].splitlines()[:9]
    names = lines[0].split()[1:]
    fig, ax = plt.subplots(figsize=(6.6, 4.1))
    for row, line in enumerate(lines[1:]):
        marks = [line[12 + 10 * k : 22 + 10 * k].strip() for k in range(8)]
        for column, mark in enumerate(marks):
            if mark == "=":
                ax.plot(column, row, "o", color=C.blue, ms=13)
            elif mark == "x":
                ax.plot(column, row, "o", mfc="white", mec=C.red, mew=2, ms=12)
            else:
                ax.plot(column, row, "." if mark else "", color="#bdbdbd", ms=5)
    ax.annotate(
        "holds in all the data,\nand is no rule",
        (5.18, 6.05),
        (6.0, 4.2),
        fontsize=9.5,
        ha="center",
        arrowprops={"arrowstyle": "-|>", "color": C.gray},
    )
    ax.set_xticks(range(8), names)
    ax.set_yticks(range(8), names)
    ax.set(xlim=(-0.6, 7.6), ylim=(7.6, -0.6), ylabel="these values ...")
    ax.set_xlabel("... determine these")
    ax.xaxis.set_label_position("top")
    ax.xaxis.tick_top()
    ax.tick_params(length=0, labelsize=10.5, labelcolor=C.ink)
    ax.plot([], [], "o", color=C.blue, ms=11, label="in 4 lines and in 1.8 million")
    ax.plot([], [], "o", mfc="white", mec=C.red, mew=2, ms=10, label="only in the 4 lines")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.02), ncols=2)
    ax.spines[:].set_visible(False)
    save(fig, __file__, "rules")


def surplus():
    """Alice's orders and purchases: joined by the customer, and joined by the order."""
    fig, ax = page(112, 9.6)
    orders = [("order 101", 3.2), ("order 102", 6.4)]
    bought = [("Basics, 2 copies", 2.2), ("SQL Practice, 1 copy", 4.8), ("Basics, 1 copy", 7.4)]
    real = {(0, 0), (0, 1), (1, 2)}
    for x, title, pairs in [
        (1, "tied together by the customer: 6 pairs", {(o, b) for o in range(2) for b in range(3)}),
        (62, "tied together by the order: 3 pairs", real),
    ]:
        words(ax, x, 0.7, title, 10, weight="bold")
        for order, item in sorted(pairs):
            wrong = (order, item) not in real
            style = {
                "color": C.red if wrong else C.green,
                "lw": 1.6 if wrong else 2.4,
                "ls": "--" if wrong else "-",
            }
            ax.plot((x + 12, x + 27), (orders[order][1], bought[item][1]), zorder=2, **style)
        for text, y in orders:
            words(ax, x + 11, y, text, 9.5, ha="right")
        for text, y in bought:
            words(ax, x + 28, y, text, 9.5)
    ax.plot((1, 6), (9.1, 9.1), color=C.green, lw=2.4)
    words(ax, 7, 9.1, "has happened", 9.5)
    ax.plot((23, 28), (9.1, 9.1), color=C.red, lw=1.6, ls="--")
    words(ax, 29, 9.1, "never happened", 9.5)
    save(fig, __file__, "surplus")


if __name__ == "__main__":
    use_style()
    facts()
    rules()
    surplus()
