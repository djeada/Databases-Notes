"""Figures for data integrity: one moment on two days, and what a deletion takes with it."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "figures/03_sql")]
from cells import Table, page, words
from dbviz import C, plt, save, tint, use_style


def zones():
    """The same hours on the clocks of New York and Berlin. Hour 0 is midnight in Berlin."""
    fig, ax = plt.subplots(figsize=(8.6, 2.6))
    click = 2.5
    for y, city, midnight in ((1, "New York", 6), (0, "Berlin", 0)):
        for left, right, day, share in (
            (-12, midnight, "10 January", 0.12),
            (midnight, 18, "11 January", 0.4),
        ):
            ax.barh(
                y, right - left, left=left, height=0.42, color=tint(C.blue, share), edgecolor=C.blue, lw=1
            )
            middle = {(1, 6): -7, (0, 0): -6}[y, midnight] if left == -12 else (midnight + 18) / 2 + 2
            ax.text(middle, y, day, ha="center", va="center", fontsize=11)
        ax.text(-12.6, y, city, ha="right", va="center", fontsize=11, weight="bold")
        for hour in range(-12, 19, 6):
            ax.text(
                hour,
                y - 0.34,
                f"{(hour - midnight) % 24}:00",
                ha="center",
                va="center",
                fontsize=9,
                color=C.gray,
            )
    ax.plot((click, click), (-0.21, 1.42), color=C.orange, lw=2.5)
    ax.text(click, 1.52, "Alice clicks", ha="center", va="bottom", color=C.orange, weight="bold", fontsize=11)
    for y, text in ((1, "20:30 "), (0, " 2:30")):
        ax.text(
            click + (-0.3 if y else 0.3),
            y,
            text,
            ha="right" if y else "left",
            va="center",
            fontsize=10.5,
            weight="bold",
        )
    ax.set(xlim=(-17, 18.8), ylim=(-0.5, 1.85))
    ax.axis("off")
    save(fig, __file__, "zones")


def deleting():
    """The three answers of a foreign key."""
    fig, ax = page(101, 12.6)
    people = [(1, "Alice"), (2, "Bob"), (3, "Carol")]
    Table(ax, 1, 2, ("customer_id", "name"), people, "customers", {0: C.blue}, gone=[2])
    Table(ax, 27, 2, ("customer_id", "language"), [(1, "en"), (3, "de")], "settings", {0: C.blue}, gone=[1])
    Table(
        ax,
        56,
        2,
        ("review_id", "stars", "customer_id"),
        [(1, 5, 1), (2, 4, None)],
        "reviews",
        {(0, 2): C.blue},
    )
    Table(ax, 1, 9, ("order_id", "customer_id", "order_date"), [(101, 1, "2025-01-10"), (102, 1, "2025-01-12")], "orders", {(0, 1): C.blue, (1, 1): C.blue})  # fmt: skip
    words(ax, 27, 6.2, "CASCADE", 9.5, C.red, weight="bold")
    words(ax, 27, 7.1, "goes with Carol", 9.5)
    words(ax, 56, 6.2, "SET NULL", 9.5, C.red, weight="bold")
    words(ax, 56, 7.1, "stays, and has forgotten her", 9.5)
    words(ax, 42, 10, "no instruction", 9.5, C.green, weight="bold")
    words(ax, 42, 10.9, "Alice has orders, so she cannot be deleted", 9.5)
    save(fig, __file__, "deleting")


if __name__ == "__main__":
    use_style()
    zones()
    deleting()
