"""Figures for the note on synchronous replication. The numbers come from the output in the note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = (ROOT / "notes/09_database_replication/04_synchronous_vs_asynchronous_replication.md").read_text()


def journey():
    fig, ax = canvas(9, 3.9, (-13, 104), (-2, 46))
    primary, standby = 32, 10
    for level, name in ((primary, "primary"), (standby, "standby")):
        ax.plot([0, 103], [level, level], color=C.gray, lw=1.2)
        ax.text(-2, level, name, ha="right", va="center", fontsize=11, weight="bold", color=C.ink)
    box(ax, 4, primary - 3.5, 11, 7, "disk $f_1$", C.blue, 10)
    for x, width, text in ((34, 11, "memory"), (45, 11, "disk $f_2$"), (56, 11, "replay $a$")):
        box(ax, x, standby - 3.5, width, 7, text, C.orange, 10)
    arrow(ax, (15.5, primary - 1), (33.5, standby + 2.5), color=C.gray)
    ax.text(19, 19.5, "$r/2$", fontsize=10, color=C.ink)
    for start, end, text in ((45, 65, "remote_write"), (56, 77, "on"), (67, 92, "remote_apply")):
        arrow(ax, (start, standby + 4), (end, primary - 0.8), color=C.green)
        ax.plot(end, primary, "o", color=C.green, ms=7)
        ax.text(end, primary + 4, text, ha="center", fontsize=10, color=C.ink)
    ax.plot(15, primary, "o", color=C.green, ms=7)
    ax.text(17, primary + 5.5, "local", ha="center", fontsize=10, color=C.ink)
    ax.text(1, primary + 5.5, "COMMIT", ha="center", fontsize=10, color=C.ink)
    save(fig, __file__, "journey")


def commit():
    rows = re.findall(r"^ +(\d+) ms +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+)$", NOTE, re.MULTILINE)
    rows = [[float(cell) for cell in row] for row in rows]
    trip = [row[0] for row in rows]
    fig, ax = plt.subplots(figsize=(7.2, 3.9))
    for column, name, color, marker, size in (
        (5, "remote_apply", C.violet, "o", 10),
        (4, "on", C.blue, "o", 7),
        (3, "remote_write", C.aqua, "o", 4),
        (2, "local", C.orange, "o", 6),
    ):
        ax.plot(trip, [row[column] for row in rows], marker=marker, color=color, ms=size, label=name)
    ax.set(xlabel="round trip between the servers (ms)", ylabel="commit time (ms)", ylim=(-3, 92))
    ax.legend(loc="upper left")
    ax.set_title("A commit that waits takes one round trip")
    save(fig, __file__, "commit")


def burst():
    rows = re.findall(r"^ +([\d.]+) +(\d+) +(\d+) +(\d+) +(\d+)$", NOTE, re.MULTILINE)
    rows = [[float(cell) for cell in row] for row in rows]
    second = [row[0] for row in rows]
    fig, axes = plt.subplots(1, 2, figsize=(8.8, 3.6), sharey=True)
    for ax, column, color, title in (
        (axes[0], 2, C.red, "asynchronous: orders that a crash destroys"),
        (axes[1], 4, C.blue, "synchronous: customers who wait"),
    ):
        ax.fill_between(second, [row[column] for row in rows], color=color, alpha=0.18, lw=0)
        ax.plot(second, [row[column] for row in rows], "o-", color=color, ms=4)
        ax.axvline(1, color=C.gray, lw=1, ls=":")
        ax.set_title(title, fontsize=10.5)
        ax.set(xlabel="seconds", ylim=(0, None), xlim=(0, 5))
    axes[0].text(1.08, 80, "import\nstarts", fontsize=9, color=C.gray, va="top")
    fig.tight_layout()
    save(fig, __file__, "burst")


if __name__ == "__main__":
    use_style()
    journey()
    commit()
    burst()
