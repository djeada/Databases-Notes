"""Figures for the note on access control: who sees which rows, and how long guessing takes."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/11_security_best_practices/08_identity_authentication_and_access_control.md"
YEAR = 365.25 * 86400


def seen(text, statement):
    """The order numbers in each answer to this statement."""
    answers = text.split(f"> {statement}\n")[1:]
    return [re.findall(r"^ +(10\d) \|", answer.split("row")[0], re.MULTILINE) for answer in answers]


def rows():
    text = NOTE.read_text()
    everything = ["101", "102", "103"]
    owner = [everything[: int(n)] for n in re.findall(r"seen_by_the_owner\n-+\n +(\d)", text)]
    table = next(answer for answer in seen(text, "SELECT * FROM orders;") if answer)
    view = seen(text, "SELECT * FROM order_dates;")
    backup = everything[: int(re.search(r"grep -c 2025\n(\d)", text)[1])]
    lines = [
        ("administrator", [everything] * 2),
        ("backup, with BYPASSRLS", [backup] * 2),
        ("owner of the table", owner),
        ("website as Alice, table", [table] * 2),
        ("website as Alice, view", view),
    ]
    fig, ax = canvas(8.4, 3.3, x=(0, 100), y=(0, 40))
    for x, title in ((34, "the policy alone"), (70, "with FORCE and security_invoker")):
        ax.text(x, 37, title, fontsize=10.5, weight="bold", va="center")
    for number, (name, states) in enumerate(lines):
        y = 28 - 6.6 * number
        ax.text(0, y + 2.4, name, fontsize=10, va="center")
        for x, orders in zip((34, 70), states):
            for i, order in enumerate(everything):
                foreign = order == "103" and name.startswith("website")
                color = C.red if foreign else C.blue
                shown = order in orders
                ax.add_patch(
                    plt.Rectangle(
                        (x + 8.4 * i, y),
                        7.6,
                        4.8,
                        facecolor=tint(color, 0.3 if foreign else 0.2) if shown else "white",
                        edgecolor=color if shown else C.light,
                        ls="-" if shown else "--",
                    )
                )
                ink = C.ink if shown else C.light
                ax.text(x + 8.4 * i + 3.8, y + 2.3, order, ha="center", va="center", fontsize=9.5, color=ink)
    save(fig, __file__, "rows")


def seconds(value, unit):
    sizes = {"seconds": 1, "minutes": 60, "hours": 3600, "days": 86400, "years": YEAR}
    return float(value.replace(",", "")) * sizes[unit]


def guess():
    cell = r"([\d.,e+]+) (seconds|minutes|hours|days|years)"
    found = re.findall(rf"^(\S.*?) {{2,}}{cell} +{cell}$", NOTE.read_text(), re.MULTILINE)
    fig, ax = plt.subplots(figsize=(8.4, 3.5))
    for level, (name, *cells) in enumerate(reversed(found)):
        md5, scram = seconds(*cells[:2]), seconds(*cells[2:])
        ax.plot([md5, scram], [level, level], color=C.light, lw=3, zorder=1)
        ax.plot(md5, level, "o", color=C.red, ms=9, label="md5" if level == 0 else None)
        ax.plot(scram, level, "o", color=C.blue, ms=9, label="scram-sha-256" if level == 0 else None)
    ax.set_yticks(range(len(found)), [row[0] for row in reversed(found)])
    ax.set(xscale="log", xlim=(0.1, 1e34), ylim=(-0.6, len(found) - 0.4))
    marks = [
        (1, "second"),
        (3600, "hour"),
        (YEAR, "year"),
        (1000 * YEAR, "1,000\nyears"),
        (13.8e9 * YEAR, "age of the\nuniverse"),
    ]
    ax.set_xticks([m[0] for m in marks], [m[1] for m in marks])
    ax.minorticks_off()
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    ax.set_title("Time to find a password from its stored hash, on one core")
    ax.legend(loc="center right", bbox_to_anchor=(1, 0.62))
    save(fig, __file__, "guess")


if __name__ == "__main__":
    use_style()
    rows()
    guess()
