"""Figures for the note on migrations. The times come from the note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = (ROOT / "notes/11_security_best_practices/04_database_migration.md").read_text()


def longest(statement):
    """Seconds that the writer and the reader have waited."""
    line = re.search(rf"^{re.escape(statement)} +[\d.]+ +([\d.]+) +([\d.]+)", NOTE, re.MULTILINE)
    return [float(number) for number in line.groups()]


def waits():
    postgres = {
        "ADD ordered_at TIMESTAMPTZ": "new column",
        "ADD CHECK (order_date > '2000-01-01')": "new check",
        "ADD FOREIGN KEY (customer_id) REFERENCES customers": "new foreign key",
        "ALTER order_date TYPE TIMESTAMPTZ": "new type",
    }
    mysql = {
        "ADD ordered_at DATETIME": "new column",
        "MODIFY ordered_at DATETIME NOT NULL DEFAULT (CURRENT_TIMESTAMP), LOCK=NONE": "NOT NULL, in place",
        "MODIFY order_date DATETIME NOT NULL": "new type, by copy",
    }
    heights = (len(postgres), len(mysql))
    fig, axes = plt.subplots(2, 1, figsize=(8.4, 4.4), height_ratios=heights, sharex=False)
    for ax, title, changes in zip(axes, ("PostgreSQL", "MySQL"), (postgres, mysql)):
        times = [longest(statement) for statement in changes]
        most = max(map(max, times))
        for row, (writer, reader) in enumerate(times):
            for place, value, color in ((row - 0.2, writer, C.blue), (row + 0.2, reader, C.orange)):
                ax.barh(place, value, 0.36, color=color)
                ax.text(value + most * 0.012, place, f"{value:.2f}", va="center", fontsize=9, color=C.ink)
        ax.set_yticks(range(len(changes)), changes.values())
        ax.set(ylim=(len(changes) - 0.45, -0.55), xlim=(0, most * 1.1))
        ax.set_title(title, loc="left", fontsize=11)
        ax.grid(axis="y", visible=False)
        ax.tick_params(axis="y", length=0)
    axes[1].set_xlabel("longest wait in seconds")
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for color in (C.blue, C.orange)]
    axes[0].legend(handles, ["writer", "reader"], loc="upper right", frameon=False)
    fig.tight_layout(h_pad=1.2)
    save(fig, __file__, "waits")


def steps():
    names = (
        "before",
        "column and\ntrigger",
        "fill the\nold rows",
        "NOT NULL",
        "new program,\nbit by bit",
        "drop the\nold column",
    )
    fig, ax = canvas(9.2, 3.9, x=(-17, 91), y=(0, 46))
    for number, name in enumerate(names):
        ax.text(7.5 + 15 * number, 42.5, name, ha="center", va="center", fontsize=9.5, color=C.ink)
        if number:
            ax.plot([15 * number] * 2, [1, 39], color=C.light, lw=1, zorder=0)
    lanes = (
        ("order_date", 32, C.gray, [(0, 75, "")]),
        ("ordered_at", 25, C.aqua, [(15, 30, "gaps"), (30, 45, "filling"), (45, 90, "complete")]),
        ("trigger", 18, C.gray, [(15, 75, "keeps both columns equal")]),
        ("old program", 11, C.blue, [(0, 60, "works"), (60, 75, "can return")]),
        ("new program", 4, C.orange, [(60, 90, "works")]),
    )
    for name, y, color, bars in lanes:
        ax.text(-1.5, y, name, ha="right", va="center", fontsize=10, color=C.ink, weight="bold")
        for start, end, text in bars:
            weak = text in ("gaps", "filling", "can return")
            style = {"linestyle": "--"} if weak else {}
            face = tint(color, 0.06 if weak else 0.25)
            ax.add_patch(
                plt.Rectangle(
                    (start + 0.4, y - 2.3), end - start - 0.8, 4.6, facecolor=face, edgecolor=color, **style
                )
            )
            ax.text((start + min(end, 75)) / 2, y, text, ha="center", va="center", fontsize=9, color=C.ink)
    ax.plot([75, 75], [1, 39], color=C.red, lw=1.8)
    ax.text(76, 32, "no way back", va="center", fontsize=9.5, color=C.red)
    save(fig, __file__, "steps")


def switch():
    found = re.findall(r"^ +(\d+) ms  (.*)$", NOTE, re.MULTILINE)
    times = [int(time) for time, _ in found]
    names = ("close the old server", "wait for the end of the log", "set the sequences")
    names += ("count the orders", "prepare the way back", "open the new server")
    colors = (C.red, C.blue, C.aqua, C.orange, C.gray, C.green)
    fig, ax = plt.subplots(figsize=(8.6, 2.9))
    start, last = 0, times[-1]
    for row, (end, name, color) in enumerate(zip(times, names, colors)):
        ax.barh(row, max(end - start, last * 0.004), 0.6, left=start, color=color)
        ax.text(end + last * 0.015, row, f"{end - start} ms", va="center", fontsize=9, color=C.ink)
        start = end
    ax.set_yticks(range(len(names)), names)
    ax.set(
        ylim=(len(names) - 0.4, -0.6),
        xlim=(0, last * 1.12),
        xlabel="milliseconds since the beginning of the switch",
    )
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", length=0)
    fig.tight_layout()
    save(fig, __file__, "switch")


if __name__ == "__main__":
    use_style()
    waits()
    steps()
    switch()
