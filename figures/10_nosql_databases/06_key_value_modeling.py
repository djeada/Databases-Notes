"""Figures for the note on key-value modeling."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, plt, save, sessions, tint, use_style

NOTE = (ROOT / "notes/10_nosql_databases/06_key_value_modeling.md").read_text()


def shapes():
    rows = re.findall(r"^(json_\w+|one_hash|key_per_book) +(\d+) +(\d+) +(\d+)$", NOTE, re.MULTILINE)
    names = {
        "json_lines": "JSON, a list\nof lines",
        "json_short": "short JSON",
        "one_hash": "one hash",
        "key_per_book": "one key\nper book",
    }
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.6, 3.7), width_ratios=(1, 1.05))
    y = np.arange(len(rows))[::-1]
    plain, expiring = (np.array([int(row[i]) for row in rows]) for i in (2, 3))
    left.barh(y, plain, 0.6, color=C.blue)
    left.barh(y, expiring - plain, 0.6, left=plain, color=tint(C.blue, 0.4))
    for level, a, b in zip(y, plain, expiring):
        left.text(a - 5, level, a, ha="right", va="center", fontsize=9, color="white")
        left.text(b + 5, level, b, ha="left", va="center", fontsize=9, color=C.ink)
    left.set_yticks(y, [names[row[0]] for row in rows])
    left.tick_params(axis="y", length=0)
    left.grid(axis="y", visible=False)
    left.set_xlim(0, 410)
    left.set_title("Bytes for a cart of five books")
    left.set_xlabel("dark: without expiry, light: added by an expiry")

    points = re.findall(r"^ *(\d+) +([\d,]+) +[\d.]+  (listpack|hashtable)$", NOTE, re.MULTILINE)
    for kind, color, label, place in (
        ("listpack", C.blue, "plain list of bytes", (480, 130)),
        ("hashtable", C.orange, "hash table", (700, 90_000)),
    ):
        x, size = zip(*((int(n), int(s.replace(",", ""))) for n, s, k in points if k == kind))
        right.plot(x, size, "o-", color=color)
        right.text(*place, label, ha="right", fontsize=10, color=color)
    right.annotate(
        "one field more:\n512 → 513",
        (513, 7500),
        (1100, 2300),
        fontsize=9.5,
        color=C.ink,
        arrowprops={"arrowstyle": "-", "color": C.gray, "lw": 1},
    )
    right.plot([512, 513], [2683, 22016], color=C.red, ls=":", zorder=1)
    right.set(xscale="log", yscale="log", xlim=(3.5, 9000), ylim=(30, 400_000), xlabel="fields in the hash")
    right.set_xticks([5, 50, 500, 5000], ["5", "50", "500", "5,000"])
    right.set_yticks([100, 1000, 10_000, 100_000], ["100", "1,000", "10,000", "100,000"])
    right.minorticks_off()
    right.set_title("Bytes for one hash")
    fig.tight_layout(w_pad=2.5)
    save(fig, __file__, "shapes")


def lock():
    fig, ax = plt.subplots(figsize=(8.8, 2.7))
    a = [
        (2, 14, "gets the\nlock", "work"),
        (14, 58, "held up, does nothing", "wait"),
        (58, 80, "writes the report", "error"),
        (80, 98, "DELEX … IFEQ A\nanswers 0", "work"),
    ]
    b = [(40, 52, "gets the\nlock", "work"), (52, 98, "writes the report", "work")]
    sessions(ax, {"Server A": a, "Server B": b}, 102, [(34, "A's lock expires"), (58, "A wakes up")])
    save(fig, __file__, "lock")


if __name__ == "__main__":
    use_style()
    shapes()
    lock()
