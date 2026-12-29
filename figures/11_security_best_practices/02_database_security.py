"""Figure for the entry page on security: which doors stand between a person and the addresses?"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, box, canvas, save, use_style

DOORS = [
    "parameters in\nthe search page",
    "login and\nnetwork",
    "roles and\npolicies",
    "encryption in\nthe program",
]
PEOPLE = {
    "stranger on the internet": (0, 2, 3),
    "somebody in the network": (1, 2, 3),
    "employee with the report login": (2, 3),
    "administrator": (3,),
    "finder of last night's dump": (3,),
}


def main():
    fig, ax = canvas(9.4, 3.8, x=(0, 122), y=(0, 50))
    for i, door in enumerate(DOORS):
        ax.text(50 + 17 * i, 46, door, ha="center", va="center", fontsize=9.5, color=C.gray)
    ax.text(116, 46, "the\naddresses", ha="center", va="center", fontsize=9.5, weight="bold")
    for row, (person, doors) in enumerate(PEOPLE.items()):
        y = 36 - 8.3 * row
        ax.text(0, y, person, va="center", fontsize=10.5)
        ax.annotate(
            "", (113, y), (40, y), arrowprops={"arrowstyle": "-|>", "color": C.red, "lw": 1.5}, zorder=1
        )
        for i in doors:
            box(ax, 45.5 + 17 * i, y - 2.7, 9, 5.4, "door", color=C.blue, size=9)
        ax.plot(116, y, "o", color=C.orange, ms=9)
    save(fig, __file__, "doors")


if __name__ == "__main__":
    use_style()
    main()
