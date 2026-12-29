"""Figures for the note on atomicity."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, box, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/04_acid_properties_and_transactions/02_atomicity.md"


def rollback():
    """The two measured tables: first PostgreSQL, then MySQL."""
    lines = re.findall(r"^ +([\d,]+) +([\d.]+) s +([\d.]+) s$", NOTE.read_text(), re.MULTILINE)
    data = np.array([[float(v.replace(",", "")) for v in line] for line in lines])
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True)
    for ax, part, name in zip(axes, np.split(data, 2), ("PostgreSQL", "MySQL with InnoDB")):
        rows = part[:, 0] / 1000
        ax.plot(rows, part[:, 1], "o-", color=C.blue)
        ax.plot(rows, part[:, 2], "o-", color=C.orange)
        for column, label in ((1, "UPDATE"), (2, "ROLLBACK")):
            ax.annotate(
                f"{label}\n{part[-1, column]:.3g} s",
                (rows[-1], part[-1, column]),
                (8, 0),
                textcoords="offset points",
                va="center" if part[-1, column] > 0.1 else "bottom",
                fontsize=9.5,
            )
        ax.set(xlim=(0, 640), ylim=(-0.05, 3), xlabel="rows changed (thousands)")
        ax.set_xticks([0, 100, 200, 300, 400, 500])
        ax.set_title(name)
    axes[0].set_ylabel("seconds")
    fig.tight_layout()
    save(fig, __file__, "rollback")


def outbox():
    """The steps of the three programs and what a crash in each interval does."""
    fig, ax = canvas(9.6, 3.9, x=(-22, 118), y=(-6, 56))
    write, commit = ("write the\norder", C.blue), ("COMMIT", C.green)
    mail = ("send the\nmail", C.violet)
    rows = (
        (42, "Mail first", [write, mail, commit], (1, "mail without\nan order", C.red)),
        (22, "Commit first", [write, commit, mail], (1, "order without\na mail", C.red)),
        (
            2,
            "Outbox",
            [("write order\nand message", C.blue), commit, mail, ("mark as sent,\nCOMMIT", C.green)],
            (2, "mail comes\ntwice", C.orange),
        ),
    )
    for y, name, steps, (gap, harm, color) in rows:
        ax.text(-22, y + 5, name, fontsize=11, weight="bold", color=C.ink, va="center")
        ax.plot([0, 118], [y + 5, y + 5], color=C.light, lw=1, zorder=0)
        for i, (text, kind) in enumerate(steps):
            box(ax, i * 34, y, 16, 10, text, kind, 8.5)
        ax.add_patch(plt.Rectangle((gap * 34 + 16, y), 18, 10, facecolor=tint(color, 0.3), zorder=1))
        ax.text(gap * 34 + 25, y + 5, harm, ha="center", va="center", fontsize=9, color=C.ink)
    ax.text(0, -4.5, "colored: what a crash in this interval causes", fontsize=9, color=C.gray)
    save(fig, __file__, "outbox")


if __name__ == "__main__":
    use_style()
    rollback()
    outbox()
