"""Figure for the note on CRUD: a long update as another connection sees it."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, use_style

NOTE = ROOT / "notes/10_nosql_databases/04_crud_in_sql_vs_nosql.md"


def half():
    block = NOTE.read_text().partition("$ python -m half_done\n")[2].partition("```")[0]
    seen = [[int(n) for n in line.split()] for line in re.findall(r"^ +\d[\d ]+$", block, re.MULTILINE)]
    many, together, postgres = ([count / counts[-1] * 100 for count in counts] for counts in seen)
    assert together == postgres
    share = range(0, 101, 10)
    fig, ax = plt.subplots(figsize=(7.4, 3.6))
    ax.plot(share, many, "o-", color=C.orange)
    # the last count comes after the commit, all others before it
    ax.plot([*share[:-1], 100, 100], [*postgres[:-1], 0, 100], color=C.blue)
    ax.plot(share, postgres, "o", color=C.blue, zorder=3)
    ax.text(44, 52, "MongoDB, updateMany", color=C.ink, ha="right", fontsize=10.5)
    ax.text(
        98,
        12,
        "PostgreSQL, and MongoDB\nin a transaction",
        color=C.ink,
        ha="right",
        va="center",
        fontsize=10.5,
    )
    ax.set(xlabel="time (percent of the duration of the command)", ylim=(-3, 104))
    ax.set_title("Books with the new price (percent)")
    save(fig, __file__, "half")


if __name__ == "__main__":
    use_style()
    half()
