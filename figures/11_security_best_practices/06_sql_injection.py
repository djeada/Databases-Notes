"""Figure for the note on SQL injection: what the server takes for a command and what for a text."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/11_security_best_practices/06_sql_injection.md"
KINDS = {"command": (C.blue, 0.22), "text": (C.green, 0.2), "comment": (C.gray, 0.16)}


def reading(query):
    """The kind of each character, as PostgreSQL divides a query with simple texts and comments."""
    kinds = []
    for token in re.finditer(r"'(?:[^']|'')*'|--.*|[^'-]+|-", query):
        kind = {"'": "text", "--": "comment"}.get(
            token[0][0] if token[0][0] == "'" else token[0][:2], "command"
        )
        kinds += [kind] * len(token[0])
    return kinds


def draw(ax, x, y, query, kinds, visitor=None):
    """One character per unit of width. The part that came from the visitor gets a line below."""
    for i, (letter, kind) in enumerate(zip(query, kinds)):
        color, share = KINDS[kind]
        ax.add_patch(plt.Rectangle((x + i, y), 1.02, 2.2, color=tint(color, share), lw=0, zorder=1))
        ax.text(x + i + 0.5, y + 1.05, letter, family="monospace", ha="center", va="center", fontsize=9.5)
    if visitor:
        start = x + query.index(visitor)
        ax.plot([start + 0.1, start + len(visitor) - 0.1], [y - 0.5] * 2, color=C.orange, lw=3)


def main():
    queries = re.findall(r"^statement: (SELECT product_id.*)$", NOTE.read_text(), re.MULTILINE)
    bound = re.findall(r"^Parameters: \$1 = '(.*)'$", NOTE.read_text(), re.MULTILINE)[-1].replace("''", "'")
    fig, ax = canvas(9.2, 4.0, x=(0, 82), y=(0, 26))
    for y, title, query in (
        (19.4, "Carol's search", queries[0]),
        (12.4, "The stranger's search", queries[1]),
    ):
        tail = query[query.index("WHERE") :]
        ax.text(0, y + 3.3, title, weight="bold", fontsize=11, va="center")
        draw(ax, 0, y, tail, reading(tail), tail[tail.index("%") + 1 : tail.rindex("%")])
    ax.text(0, 8.7, "The same search with a parameter", weight="bold", fontsize=11, va="center")
    command = "WHERE title ILIKE $1"
    draw(ax, 0, 5.4, command, ["command"] * len(command))
    ax.text(len(command) + 1.5, 6.4, "first message: the command", fontsize=9, va="center", color=C.gray)
    draw(ax, 0, 1.6, bound, ["text"] * len(bound), bound[1:-1])
    ax.text(len(bound) + 1.5, 2.6, "second message", fontsize=9, va="center", color=C.gray)
    x = 10
    for name, (color, share) in KINDS.items():
        ax.add_patch(plt.Rectangle((x, 24.2), 2.2, 1.5, color=tint(color, share), lw=0))
        ax.text(x + 2.9, 24.95, f"read as {name}", fontsize=9, va="center")
        x += 17.5
    ax.plot([x, x + 2.2], [24.95] * 2, color=C.orange, lw=3)
    ax.text(x + 2.9, 24.95, "from the visitor", fontsize=9, va="center")
    save(fig, __file__, "reading")


if __name__ == "__main__":
    use_style()
    main()
