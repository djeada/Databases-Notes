"""Figures for the note on crash recovery."""

import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from dbviz import C, canvas, plt, save, tint, use_style

NOTE = ROOT / "notes/11_security_best_practices/07_crash_recovery_in_databases.md"


def log():
    """The records of the replayed log with their true lengths, as pg_waldump prints them."""
    records = re.findall(r"^(\w+) +(\d+) bytes, tx (\d+), lsn: (\S+), (\S+)", NOTE.read_text(), re.MULTILINE)
    emil, dora = sorted({int(r[2]) for r in records} - {0})
    fig, ax = canvas(9.6, 2.7, x=(-10, 1230), y=(-26, 40))
    names = {0: ("checkpoint", C.gray), emil: ("Emil", C.orange), dora: ("Dora", C.blue)}
    left, spans = 0, {}
    index = 0
    for kind, size, transaction, _, what in records:
        name, color = names[int(transaction)]
        index = 0 if kind == "Heap" else index + 1
        label = {"Heap": "row", "Btree": ("", "number", "address")[min(index, 2)]}.get(kind, "")
        color = C.green if what == "COMMIT" else color
        size = int(size)
        ax.add_patch(plt.Rectangle((left, 0), size, 14, facecolor=tint(color, 0.35), edgecolor=color, lw=1.2))
        small = size < 100
        ax.text(
            left + size / 2,
            7,
            label,
            ha="center",
            va="center",
            fontsize=7 if small else 8.5,
            color=C.ink,
            rotation=90 if small else 0,
        )
        if what == "COMMIT":
            ax.annotate(
                "COMMIT",
                (left + size / 2, 14),
                (left + size / 2, 27),
                ha="center",
                fontsize=9.5,
                color=C.ink,
                arrowprops={"arrowstyle": "-", "color": C.gray},
            )
        else:
            start, _ = spans.get(name, (left, None))
            spans[name] = (start, left + size)
        left += size
    for name, (start, end) in spans.items():
        ax.text((start + end) / 2, 19, name, ha="center", fontsize=10.5, weight="bold", color=C.ink)
    for x, text, side in ((0, "redo starts here", "left"), (left, "end of the log", "right")):
        ax.annotate(
            text,
            (x, -1),
            (x, -17),
            ha=side,
            fontsize=9.5,
            color=C.ink,
            arrowprops={"arrowstyle": "-|>", "color": C.gray},
        )
    ax.annotate("", (left - 175, -8), (210, -8), arrowprops={"arrowstyle": "-|>", "color": C.ink, "lw": 1.6})
    ax.text(
        left / 2, -16.5, f"every record is repeated, {left:,} bytes", ha="center", fontsize=9.5, color=C.ink
    )
    save(fig, __file__, "log")


def recovery_time():
    """How much log can pile up, and how long it takes to replay it."""
    fig, (left, right) = plt.subplots(1, 2, figsize=(9.4, 3.8))
    interval, rate = 5, 1.5 * 60 / 1000  # minutes, GB per minute
    time = np.linspace(0, 30, 3001)
    complete = np.floor((time - 0.9 * interval) / interval + 1e-9)  # the last checkpoint that is complete
    left.plot(time, (time - np.maximum(complete, 0) * interval) * rate, color=C.blue)
    left.axhline(1.9 * interval * rate, color=C.red, lw=1.2, ls="--")
    left.text(0.3, 1.9 * interval * rate + 0.02, "worst case: 1.9 intervals", fontsize=9.5, color=C.ink)
    left.set(xlim=(0, 30), ylim=(0, 1), xlabel="minutes", ylabel="GB")
    left.set_title("Log to replay after a crash")
    rows = re.findall(r"^ +[\d,]+ +([\d,]+) MB +([\d.]+)$", NOTE.read_text(), re.MULTILINE)
    size, seconds = np.array([[float(v.replace(",", "")) for v in row] for row in rows]).T
    slope = (size @ seconds) / (size @ size)
    x = np.array([0, 1000])
    right.plot(x, slope * x, color=C.gray, lw=1.2, ls="--")
    right.plot(size, seconds, "o", color=C.orange)
    right.text(330, slope * 330 - 0.75, f"{1 / slope:.0f} MB per second", fontsize=9.5, color=C.ink)
    right.set(xlim=(0, 1000), ylim=(0, 6), xlabel="log to replay (MB)", ylabel="seconds")
    right.set_title("Measured recovery")
    fig.tight_layout()
    save(fig, __file__, "time")


if __name__ == "__main__":
    use_style()
    log()
    recovery_time()
