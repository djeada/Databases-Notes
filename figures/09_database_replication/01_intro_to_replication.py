"""Figures for the introduction to replication. The numbers come from the output in the note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, tint, use_style

NOTE = (ROOT / "notes/09_database_replication/01_intro_to_replication.md").read_text()


def lag():
    rows = re.findall(r"^ +(\d+) +([\d,]+) +([\d,]+) +([\d,]+) +([\d.]+)(?:   .*)?$", NOTE, re.MULTILINE)
    seconds = [int(row[0]) for row in rows]
    megabytes = [sum(int(part.replace(",", "")) for part in row[1:4]) / 1e6 for row in rows]
    age = [float(row[4]) for row in rows]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(7.6, 4.6), sharex=True)
    for ax, values, color, title in (
        (top, megabytes, C.blue, "Log that the standby has not replayed yet (MB)"),
        (bottom, age, C.orange, "Age of the last commit that it has replayed (seconds)"),
    ):
        ax.axvspan(6, 16, color=tint(C.red, 0.1), lw=0)
        ax.axvspan(22, 30, color=tint(C.gray, 0.12), lw=0)
        ax.plot(seconds, values, "o-", color=color, ms=5)
        ax.set_title(title, fontsize=11)
        ax.set_ylim(0, max(values) * 1.12)
    top.text(11, 53, "replay stopped", ha="center", fontsize=10, color=C.ink)
    top.text(26, 53, "nobody writes", ha="center", fontsize=10, color=C.ink)
    bottom.set(xlabel="seconds", xlim=(2, 30))
    fig.tight_layout()
    save(fig, __file__, "lag")


def reading():
    rows = re.findall(r"^ +([\d.]+) +(\d+) +(\d+)$", NOTE, re.MULTILINE)
    total = int(re.search(r"^orders out of (\d+)", NOTE, re.MULTILINE)[1])
    rows = [(float(a), 100 * int(b) / total, 100 * int(c) / total) for a, b, c in rows if float(a) <= 5]
    pause, near, far = zip(*rows)
    fig, ax = plt.subplots(figsize=(7.4, 3.9))
    ax.axvline(2, color=C.gray, lw=1, ls=":")
    ax.text(2.06, 107, "the road takes 2 ms", fontsize=9, color=C.gray, va="center")
    ax.plot(pause, near, "o-", color=C.blue)
    ax.plot(pause, far, "o-", color=C.orange)
    ax.text(0.27, 42, "standby next door", fontsize=10, color=C.ink)
    ax.text(2.75, 62, "standby 400 km away", fontsize=10, color=C.ink)
    ax.set(ylim=(0, 113), xlim=(-0.05, 5.1), xlabel="pause between writing and reading (ms)")
    ax.set_yticks(range(0, 101, 25), [f"{level}%" for level in range(0, 101, 25)])
    ax.set_title("Orders that the standby does not know yet")
    save(fig, __file__, "reading")


if __name__ == "__main__":
    use_style()
    lag()
    reading()
