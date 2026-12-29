"""Figure for the note on transaction control."""

from cells import C, Table, page, words
from dbviz import save, tint, use_style
from matplotlib.patches import Rectangle

ONE, TWO, FOUR = "1: 3 x book 10", "2: 4 x book 20", "4: 6 x book 30"


def savepoint():
    """What is in the table after each statement of the transaction."""
    steps = [
        ("INSERT\nline 1", [ONE], C.blue, 0, ""),
        ("INSERT\nline 2", [ONE, TWO], C.blue, 1, ""),
        ("INSERT\nline 3", [ONE, TWO, "3: no book 99"], C.red, 2, "error"),
        ("INSERT\nline 4", [ONE, TWO, "refused"], C.red, 2, "transaction\nhas failed"),
        ("ROLLBACK TO\nSAVEPOINT", [ONE, TWO], C.orange, None, ""),
        ("INSERT\nline 4", [ONE, TWO, FOUR], C.blue, 2, ""),
        ("COMMIT", [ONE, TWO, FOUR], C.green, "all", "visible\nfor everybody"),
    ]
    fig, ax = page(128, 10.5)
    ax.add_patch(Rectangle((37.2, 0.5), 34.6, 9.6, facecolor=tint(C.red, 0.07), zorder=0))
    for x, text, color in ((36, "SAVEPOINT before_line_3", C.orange),):
        ax.plot([x, x], [0.5, 10.1], color=color, lw=2, ls="--", zorder=1)
        words(ax, x - 1, 9.6, text, 9, color, ha="right")
    words(ax, 54.5, 9.6, "taken back", 9, C.red, ha="center")
    for i, (name, rows, color, new, note) in enumerate(steps):
        x = 1 + 18 * i
        words(ax, x + 7.5, 1.7, name, 9, ha="center", weight="bold")
        fill = {0: color, 1: color, 2: color} if new == "all" else {new: color}
        Table(ax, x, 3, ("parcels",), [(row,) for row in rows], "", fill, widths=(15,))
        words(ax, x + 7.5, 8, note, 8.5, color, ha="center")
    save(fig, __file__, "savepoint")


if __name__ == "__main__":
    use_style()
    savepoint()
