"""Figure for the note on privileges."""

import re
from pathlib import Path

from cells import C, Table, link, page, words
from dbviz import box, save, use_style

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/04_data_control_language_dcl.md"


def paths():
    """The ways to the table and what is left of them after each statement."""
    answers = re.findall(r"^ may_read\n-+\n ([tf])$", NOTE.read_text(), re.MULTILINE)[:3]
    fig, ax = page(118, 10)
    box(ax, 1, 4.2, 9, 2, "Emil", C.blue, 11)
    for y, name, color in (
        (1.2, "his own grant", C.blue),
        (5.2, "accounting", C.orange),
        (9, "PUBLIC", C.violet),
    ):
        box(ax, 19, y - 0.8, 14, 1.6, name, color, 9.5)
        link(ax, (10, 5.2), (19, y), color, 2)
        link(ax, (33, y), (42, 5.2), color, 2)
    box(ax, 42, 4.2, 9, 2, "orders", C.gray, 11)
    steps = [
        ("both grants", ("open", "open", "-"), "yes"),
        ("REVOKE ... FROM emil", ("-", "open", "-"), answers[0]),
        ("REVOKE accounting FROM emil", ("-", "-", "-"), answers[1]),
        ("GRANT ... TO PUBLIC", ("-", "-", "open"), "yes"),
        ("REVOKE ... FROM emil", ("-", "-", "open"), answers[2]),
    ]
    rows = [(name, *ways, {"t": "yes", "f": "no"}.get(end, end)) for name, ways, end in steps]
    fill = {(r, 4): C.green if row[4] == "yes" else C.red for r, row in enumerate(rows)}
    colors = (C.blue, C.orange, C.violet)
    for r, row in enumerate(rows):
        fill |= {(r, c + 1): colors[c] for c in range(3) if row[c + 1] == "open"}
    columns = ("after the statement", "own", "accounting", "PUBLIC", "may read")
    Table(ax, 56, 2.2, columns, rows, "", fill, widths=(27, 7, 10.5, 8, 9))
    words(ax, 56, 1.3, "Which ways are open?", 9.5, weight="bold")
    save(fig, __file__, "paths")


if __name__ == "__main__":
    use_style()
    paths()
