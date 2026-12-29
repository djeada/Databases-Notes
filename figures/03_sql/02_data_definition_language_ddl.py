"""Figures for the note on data definition."""

import re
from pathlib import Path

from cells import C, Table, page, words
from dbviz import box, save, tint, use_style
from matplotlib.patches import Rectangle

NOTE = Path(__file__).resolve().parents[2] / "notes/03_sql/02_data_definition_language_ddl.md"


def rules():
    """The seven rows of the note and the answers of PostgreSQL."""
    text = NOTE.read_text()
    block = re.search(r"```sql\n(INSERT INTO deliveries .*?)```\n```text\n(.*?)```", text, re.DOTALL)
    rows = []
    for line in block[1].strip().split("\n"):
        values = re.search(r"VALUES \((.*)\);", line)[1].split(", ")
        values = [None if v == "NULL" else v.strip("'") if "'" in v else int(v) for v in values]
        rows.append(values if len(values) == 5 else [*values, "(0)"])
    answers = re.findall(r"^(INSERT|ERROR: .*)", block[2], re.MULTILINE)
    cells = {
        "deliveries_product_id_fkey": (1,),
        "damaged_among_copies": (3, 4),
        "one_parcel_a_day": (0, 1, 2),
        "arrived": (2,),
        "damaged": (4,),
    }
    fill, notes = {}, []
    for number, answer in enumerate(answers):
        if answer == "INSERT":
            fill[number] = C.green
            notes.append(("accepted", C.green))
            continue
        name = re.findall(r'"(\w+)"', answer)[0 if "not-null" in answer else -1]
        fill |= {(number, column): C.red for column in cells[name]}
        notes.append((f"NOT NULL of {name}" if "not-null" in answer else name, C.ink))
    fig, ax = page(84, 9)
    columns = ("supplier_id", "product_id", "arrived", "copies", "damaged")
    table = Table(ax, 1, 0.5, columns, rows, "", fill)
    words(ax, table.x + table.width + 3, 1, "answer of the database", 9, C.gray)
    for row, (note, color) in enumerate(notes):
        x, y = table.right(row)
        words(ax, x + 3, y, note, 9.5, color)
    save(fig, __file__, "rules")


def commit():
    """What the ROLLBACK covers in the two databases."""
    fig, ax = page(124, 13)
    steps = ["UPDATE products\nSET price_cents = 0", "CREATE TABLE\nremarks", "ROLLBACK"]
    for y, name, spans in ((1.2, "PostgreSQL", [(15, 102)]), (7.6, "MySQL", [(15, 45)])):
        words(ax, 1, y + 2, name, 11, weight="bold")
        for start, end in spans:
            style = {"facecolor": tint(C.blue, 0.07), "edgecolor": C.blue, "linestyle": "--"}
            ax.add_patch(Rectangle((start, y - 0.2), end - start, 4.4, linewidth=1.2, **style))
            words(ax, start + 1, y + 0.45, "one transaction", 8.5, C.blue)
        for i, text in enumerate(steps):
            x = 17 + i * 30
            harmless = name == "MySQL" and i == 2
            box(ax, x, y + 1, 24, 2.6, text, C.gray if harmless else C.blue, 9, fill="white")
    box(ax, 42.5, 8.6, 4, 2.6, "", C.green, 8, fill=C.green)
    words(ax, 44.5, 9.9, "COMMIT", 7.5, "white", ha="center", rotation=90, weight="bold")
    words(ax, 89, 12.4, "nothing left to roll back", 8.5, C.gray, ha="center")
    for y, value, color in ((1.2, 1500, C.green), (7.6, 0, C.red)):
        Table(ax, 109, y + 0.9, ("price_cents",), [(value,)], "", {0: color})
    save(fig, __file__, "commit")


if __name__ == "__main__":
    use_style()
    rules()
    commit()
