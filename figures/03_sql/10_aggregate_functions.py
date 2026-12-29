"""Figures for the note on aggregate functions."""

from cells import C, Table, page, step, words
from dbviz import plt, save, tint, use_style

JANUARY = [
    (101, "Alice", 5500),
    (102, "Alice", 1500),
    (103, "Bob", 5000),
    (104, "Carol", 2500),
    (105, "Bob", 3300),
    (106, "Alice", 2500),
    (107, "Carol", 4500),
]
COLOR = {"Alice": C.blue, "Bob": C.orange, "Carol": C.green}
VALID = [row for row in JANUARY if row[0] != 107]


def groups():
    """WHERE, GROUP BY and HAVING applied to the orders of January."""
    fig, ax = page(122, 12.6)
    columns = ("order_id", "name", "cents")
    first = Table(ax, 1, 3.4, columns, JANUARY, "", {i: COLOR[row[1]] for i, row in enumerate(JANUARY)}, [6])
    y, parts = 2.2, []
    for name, color in COLOR.items():
        rows = [row for row in VALID if row[1] == name]
        parts.append(Table(ax, 43, y, columns, rows, "", dict.fromkeys(range(len(rows)), color)))
        y += len(rows) + 1.7
    sums = []
    for name in COLOR:
        cents = [row[2] for row in VALID if row[1] == name]
        sums.append((name, len(cents), sum(cents)))
    fill = {i: COLOR[row[0]] for i, row in enumerate(sums)}
    last = Table(ax, 91, 4.9, ("name", "orders", "cents"), sums, "", fill, [2])
    for x, title, text in (
        (first.x, "WHERE", "tests every row"),
        (parts[0].x, "GROUP BY", "collects the rows of each customer"),
        (last.x, "SELECT and HAVING", "one row per group, then a test"),
    ):
        words(ax, x, 0.6, title, 10, weight="bold")
        words(ax, x, 1.5, text, 8.8, C.gray)
    step(ax, (first.x + first.width + 2, 7), (parts[0].x - 2, 7))
    for part, row in zip(parts, range(3)):
        middle = (part.y + 1 + part.bottom) / 2
        step(ax, (part.x + part.width + 1.5, middle), (last.x - 1.5, last.left(row)[1]))
    save(fig, __file__, "groups")


def average():
    """The orders as areas: width is the number of orders, height their average."""
    fig, ax = plt.subplots(figsize=(7.6, 3.1))
    x, heights = 0, []
    for name, color in COLOR.items():
        cents = [row[2] for row in VALID if row[1] == name]
        height = sum(cents) / len(cents)
        heights.append(height)
        ax.bar(x, height, len(cents), align="edge", color=tint(color, 0.35), edgecolor="white", linewidth=2)
        label = f"{name}\naverage {height:.0f}\nsum {sum(cents)}"
        ax.text(x + len(cents) / 2, height / 2, label, ha="center", va="center", fontsize=9.5)
        x += len(cents)
    true, false = sum(row[2] for row in VALID) / x, sum(heights) / len(heights)
    for value, color, text, va in (
        (true, C.ink, f"all orders: {true:.0f}", "bottom"),
        (false, C.red, f"average of averages: {false:.0f}", "top"),
    ):
        ax.axhline(value, color=color, lw=1.6, xmax=1)
        ax.text(6.08, value, text, color=color, va=va, fontsize=9.5)
    ax.set(xlim=(0, 6), ylim=(0, 4600), xlabel="number of orders", ylabel="average order, cents")
    ax.grid(visible=False)
    save(fig, __file__, "average")


if __name__ == "__main__":
    use_style()
    groups()
    average()
