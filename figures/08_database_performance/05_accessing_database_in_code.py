"""Figures for the note on database access in programs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, sessions, use_style


def lock():
    """Three sales of one book, with and without the payment of 2 s inside the transaction."""
    names = ("Alice", "Bob", "Carol")
    inside, outside = {}, {}
    for row, name in enumerate(names):
        start = 2 * row
        inside[name] = [(0, start, "waits for the lock", "wait")] if row else []
        inside[name].append((start, start + 2, "transaction with payment", "work"))
        start = 0.1 * row
        outside[name] = [
            (start, start + 0.1, "", "commit"),
            (start + 0.1, start + 2.1, "payment, no lock", "idle"),
            (start + 2.1, start + 2.2, "", "commit"),
        ]
    fig, axes = plt.subplots(2, 1, figsize=(8, 4.8))
    sessions(axes[0], inside, 6.2)
    axes[0].set_title("Payment inside the transaction: the third sale ends after 6 s")
    sessions(axes[1], outside, 6.2)
    axes[1].text(2.7, -0.5, "green: two transactions for each sale,", va="center", color=C.ink, fontsize=10)
    axes[1].text(2.7, -1.5, "drawn longer than they are", va="center", color=C.ink, fontsize=10)
    axes[1].set_title("Payment between two transactions: the third sale ends after little more than 2 s")
    fig.tight_layout(h_pad=1.5)
    save(fig, __file__, "lock")


def lost():
    """Who knows what when the answer to COMMIT is lost."""
    fig, ax = canvas(7.6, 4.2, y=(0, 54))
    lanes = {"Alice": (12, C.blue), "Shop program": (48, C.orange), "Database": (86, C.aqua)}
    for name, (x, color) in lanes.items():
        ax.plot([x, x], [2, 47], color=C.light, lw=1.5, zorder=0)
        box(ax, x - 11, 47, 22, 6, name, color)
    alice, shop, database = 12, 48, 86
    arrow(ax, (alice, 43), (shop, 43), "Buy")
    arrow(ax, (shop, 40), (database, 40), "BEGIN, INSERT, UPDATE ...")
    arrow(ax, (shop, 35), (database, 35), "COMMIT")
    box(ax, database - 11, 27.5, 22, 5, "order 1 is stored", C.green, 9)
    ax.plot([database, 70], [25, 25], color=C.red, lw=1.4)
    ax.plot(70, 25, "x", color=C.red, ms=10, mew=2.5)
    ax.text(67.5, 25, "answer lost", ha="right", va="center", fontsize=9, color=C.ink)
    arrow(ax, (shop, 20), (alice, 20), "Something went wrong", C.red)
    arrow(ax, (alice, 14), (shop, 14), "Buy")
    arrow(ax, (shop, 11), (database, 11), "BEGIN ... COMMIT")
    box(ax, database - 11, 3, 22, 5, "order 2 is stored", C.green, 9)
    save(fig, __file__, "lost")


if __name__ == "__main__":
    use_style()
    lock()
    lost()
