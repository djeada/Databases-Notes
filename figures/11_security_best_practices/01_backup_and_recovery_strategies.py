"""Figures for the note on backups."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, arrow, box, canvas, plt, save, use_style

NOTE = ROOT / "notes/11_security_best_practices/01_backup_and_recovery_strategies.md"


def number(pattern):
    return int(re.search(pattern, NOTE.read_text(), re.MULTILINE)[1])


def timeline():
    """What is copied when, and what the recovery takes from it."""
    full, day = number(r"^(\d+)\tbackup/sunday"), number(r"^(\d+)\tbackup/monday")
    deleted = number(r"^DELETE (\d+)")
    fig, ax = canvas(9.6, 4.5, x=(0, 100), y=(1, 48))
    accident = 80
    ax.plot([4, accident], [38, 38], color=C.blue, lw=3, solid_capstyle="butt")
    ax.annotate("", (98, 38), (accident, 38), arrowprops={"arrowstyle": "-|>", "color": C.blue, "lw": 3})
    ax.text(4, 45.5, "the shop", fontsize=11, weight="bold", color=C.ink)
    for x, text in ((12, "Sunday"), (46, "Monday"), (71, "Alice's\norder"), (89, "Bob's\norder")):
        ax.plot(x, 38, "o", color=C.blue, ms=7)
        ax.text(x, 40.5, text, ha="center", fontsize=9.5, color=C.ink)
    ax.plot(accident, 38, "X", color=C.red, ms=13)
    ax.text(accident, 40.5, "DELETE", ha="center", fontsize=10.5, weight="bold", color=C.red)
    # the copies
    box(ax, 3, 21, 18, 8, f"full backup\n{full} MB", C.green)
    box(ax, 37, 21, 18, 8, f"incremental\n{day} MB", C.green)
    for x in (12, 46):
        arrow(ax, (x, 37), (x, 29.3), color=C.green)
    for x in [22.5, 26.5, 30.5, *np.arange(56.5, 96, 4)]:
        unused = x < 37 or x > accident
        ax.add_patch(
            plt.Rectangle(
                (x, 23), 3.2, 4, facecolor="white" if unused else "#fbe3cf", edgecolor=C.orange, lw=1.2
            )
        )
    ax.text(75, 29.5, "archived log, one file per 16 MB", ha="center", fontsize=9.5, color=C.ink)
    # the recovery
    ax.text(4, 14, "the restored server", fontsize=11, weight="bold", color=C.ink)
    ax.plot([46, accident - 1.5], [9, 9], color=C.ink, lw=3)
    ax.plot(46, 9, "o", color=C.ink, ms=8)
    ax.plot([accident - 1.5] * 2, [6.5, 11.5], color=C.ink, lw=3)
    arrow(ax, (18, 20.7), (44.6, 10.2), color=C.ink)
    arrow(ax, (46, 20.7), (46, 10.8), color=C.ink)
    ax.text(26, 9, "combine both", ha="center", fontsize=9.5, color=C.ink)
    ax.text(62, 5, "replay the log", ha="center", fontsize=9.5, color=C.ink)
    ax.text(accident - 1.5, 3, "stop here", ha="center", fontsize=9.5, weight="bold", color=C.ink)
    arrow(ax, (accident + 0.5, 10.5), (96, 36.3), color=C.ink)
    ax.text(91.5, 9, f"{deleted:,} rows\nback to the shop", ha="center", fontsize=9.5, color=C.ink)
    save(fig, __file__, "timeline")


def restore_time():
    """The formula of the note for a week, with and without incremental backups."""
    copy, replay, part = 500_000 / 200 / 60, 130_000 / 180 / 60, 25_000 / 200 / 60  # minutes
    days = np.linspace(0, 7, 1401)[:-1]
    fig, ax = plt.subplots(figsize=(7.2, 4))
    ax.plot(days, copy + replay * days, color=C.orange)
    whole = np.floor(days + 1e-9)
    ax.plot(days, copy + part * whole + replay * (days - whole), color=C.blue)
    ax.axhline(copy, color=C.gray, lw=1.2, ls="--")
    ax.text(3.55, copy + replay * 3.55 + 9, "full backup and log", ha="right", fontsize=10, color=C.ink)
    ax.text(6.95, 73, "with a small backup every day", ha="right", fontsize=10, color=C.ink)
    ax.text(
        6.95, copy - 9, f"copying the full backup, {copy:.0f} minutes", ha="right", fontsize=10, color=C.ink
    )
    ax.set(xlim=(0, 7), ylim=(0, 140), xlabel="days since the full backup", ylabel="minutes")
    ax.set_title("Time to restore 500 GB")
    save(fig, __file__, "time")


if __name__ == "__main__":
    use_style()
    timeline()
    restore_time()
